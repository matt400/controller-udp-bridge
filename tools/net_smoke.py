"""The receiver's network side end to end, without a window or virtual pads: ``python tools/net_smoke.py [--soak SECONDS]``.

A fake sender on 127.0.0.1 sends pings, an ident and pad states to the real receive loop (rx_net), and a DSU client on
127.0.0.1 subscribes to the real DSU server (rx_dsu); the script checks that the pad state arrives, that pongs come back
and that the DSU stream carries the pad. On Windows it runs against the real WinAPI (sockets, timers, thread priority) -
a step of the ``windows-imports`` CI job; elsewhere ctypes.windll is stubbed the way tests/rxenv.py does it.

``--soak SECONDS`` keeps the stream going (250 states/s, pings, DSU) and samples the process every few seconds: memory
(RSS), open handles / file descriptors, threads and the delivery latency of a state. It fails when any of them keeps
growing (the last third of the run against the first third) - the weekly soak job.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import socket
import statistics
import struct
import sys
import tempfile
import threading
import time
import types
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "common"), str(ROOT / "receiver")]
if os.name != "nt":                                  # the WinAPI the receiver imports: a stub outside Windows

    class _Stub:
        def __getattr__(self, name: str) -> Any:
            return _Stub()

        def __call__(self, *args: Any, **kwargs: Any) -> int:
            return 1

    ctypes.windll = types.SimpleNamespace(kernel32=_Stub(), user32=_Stub(), winmm=_Stub(), shcore=_Stub())  # type: ignore[attr-defined]

TMP = tempfile.mkdtemp()
GROWTH_LIMIT = 1.25          # the last third of a soak may be at most this much above the first third (memory, handles)
LATENCY_LIMIT_MS = 50.0      # the median delivery time of a state on localhost
STATE_WAIT_S = 0.5           # the soak gives up waiting for one state after this (a lost one on a lossy link)
SMOKE_LX = 77                # the stick value the smoke check sends
EVENT_DATA = 0x100002        # DSU: a data subscription / a data packet


def _setup() -> tuple[Any, Any, Any]:
    """Configure and start the receiver's network side on free localhost ports; return (rx_net, rx_state, the DSU port)."""
    import rx_config
    rx_config.init(["--pads", "2", "--remap-file", os.path.join(TMP, "remap.json")])
    from rx_config import C
    C.IN_PORT, C.IN_BIND, C.DSU_PORT, C.DSU_BIND = 0, "127.0.0.1", 0, "127.0.0.1"
    C.PAIR_FILE, C.SETTINGS_PATH = os.path.join(TMP, "paired.json"), os.path.join(TMP, "settings.json")
    C.KEY, C.KEY_FIXED = b"", False
    import rx_buttons
    import rx_dsu
    import rx_feedback
    import rx_hotkeys
    import rx_master
    import rx_mouse
    import rx_net
    import rx_state as rs
    import rx_testmode
    rs.init(rx_buttons.RemapStore(os.path.join(TMP, "remap.json")))
    rx_mouse.init(C.NUM_PADS)
    rx_hotkeys.init(C.NUM_PADS)
    rx_feedback.init()
    rx_master.init(C.NUM_PADS)
    rx_testmode.init(C.NUM_PADS)
    rx_net.init()
    rx_dsu.start()
    rs.start_thread("net", rx_net.net_loop)
    return rx_net, rs, rx_dsu.dsu.getsockname()[1] if rx_dsu.dsu else 0


def _dsu_request(event: int, body: bytes = b"") -> bytes:
    """A DSU client packet with the CRC32 computed over it with the CRC field zeroed."""
    payload = struct.pack("<I", event) + body
    raw = struct.pack("<4sHHII", b"DSUC", 1001, len(payload), 0, 1) + payload
    return raw[:8] + struct.pack("<I", zlib.crc32(raw)) + raw[12:]


class FakeSender:
    """The sender's side of the protocol, as far as the receiver needs it (v2, no key)."""

    def __init__(self, port: int) -> None:
        """Open a socket connected to the receiver's pad port; nothing is sent yet."""
        from proto import Codec
        self.codec = Codec()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.connect(("127.0.0.1", port))
        self.sock.settimeout(0.05)
        self.pongs = 0

    def send(self, ptype: int, idx: int, *vals: Any) -> None:
        """Pack and send one packet (v2)."""
        pkt = self.codec.pack(ptype, idx, *vals)
        if pkt is not None:
            self.sock.send(pkt)

    def state(self, lx: int) -> None:
        """A pad state of slot 0 with the left stick X at `lx` (the value the checks look for)."""
        from proto import T_STATE
        self.send(T_STATE, 0, lx, 128, 0, 128, 128, 0, 0, 0, 0, 80, 0, 0, 0, 8192, 0, 0, 0)

    def drain(self) -> None:
        """Count the pongs (and drop the rest: feedback, scfg) the receiver sent back."""
        from proto import T_PONG2
        while True:
            try:
                data = self.sock.recv(2048)
            except (TimeoutError, BlockingIOError, OSError):
                return
            p = self.codec.parse(data)
            if p is not None and p[0] == T_PONG2:
                self.pongs += 1


def _wait(cond: Any, what: str, again: Any = None, timeout: float = 5.0) -> None:
    """Wait for cond(); call again() every 0.2 s meanwhile (a lossy link - tc netem in CI - may drop the first copy)."""
    end, resend = time.monotonic() + timeout, time.monotonic() + 0.2
    while time.monotonic() < end:
        if cond():
            return
        if again is not None and time.monotonic() >= resend:
            resend = time.monotonic() + 0.2
            again()
        time.sleep(0.02)
    raise AssertionError(what)


def _process_sample() -> dict[str, float]:
    """Memory, handles / descriptors and threads of this process now (whatever the platform offers)."""
    out: dict[str, float] = {"threads": threading.active_count()}
    if os.name == "nt":
        k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        me = ctypes.c_void_p(-1)      # GetCurrentProcess(): the pseudo handle, full pointer width (a plain int is passed as 32 bits)
        handles = ctypes.c_ulong()
        k32.GetProcessHandleCount(me, ctypes.byref(handles))
        out["handles"] = handles.value

        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
                (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                               "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                               "PagefileUsage", "PeakPagefileUsage")]
        c = Counters()
        c.cb = ctypes.sizeof(c)
        ctypes.windll.psapi.GetProcessMemoryInfo(me, ctypes.byref(c), c.cb)  # type: ignore[attr-defined]
        out["rss_kb"] = c.WorkingSetSize / 1024
    elif os.path.isdir("/proc/self"):
        out["handles"] = len(os.listdir("/proc/self/fd"))
        with open("/proc/self/status", encoding="ascii") as f:
            out["rss_kb"] = next(float(line.split()[1]) for line in f if line.startswith("VmRSS:"))
    return out


def smoke(rx_net: Any, rs: Any, dsu_port: int) -> FakeSender:
    """The functional checks: pongs, the pad state, the DSU stream."""
    from proto import T_IDENT, T_PING
    port = rx_net.in_sock.getsockname()[1]
    tx = FakeSender(port)
    def ping() -> None:
        tx.send(T_PING, 255, time.perf_counter_ns())

    def ident_and_state() -> None:
        tx.send(T_IDENT, 0, b"aa:bb:cc:dd:ee:01")
        tx.state(SMOKE_LX)

    ping()
    _wait(lambda: (tx.drain(), tx.pongs)[1] > 0, "a pong for the ping", ping)
    ident_and_state()
    _wait(lambda: rs.alive[0] and rs.states[0].rawst[0] == SMOKE_LX, "the pad state reached the receiver", ident_and_state)
    dsu = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dsu.bind(("127.0.0.1", 0))
    dsu.settimeout(0.5)
    data = b""
    for _ in range(10):                              # the subscription and the state again until a data packet comes
        dsu.sendto(_dsu_request(EVENT_DATA, bytes(8)), ("127.0.0.1", dsu_port))
        tx.state(78 + _ % 2)
        try:
            data = dsu.recv(2048)
            break
        except TimeoutError:
            continue
    if data[:4] != b"DSUS" or struct.unpack_from("<I", data, 16)[0] != EVENT_DATA:
        raise AssertionError(f"a DSU data packet for the subscription, not {data[:20]!r}")
    print("OK   pong, pad state and the DSU stream over localhost")
    return tx


def soak(tx: FakeSender, rs: Any, seconds: float) -> None:
    """Keep the stream going for `seconds`, sample the process, fail on steady growth or slow delivery."""
    from proto import T_PING
    samples: list[dict[str, float]] = []
    lat: list[float] = []
    end, next_sample, lx = time.monotonic() + seconds, 0.0, 0
    while time.monotonic() < end:
        lx = lx % 200 + 1
        t0 = time.perf_counter()
        tx.state(lx)
        while rs.states[0].rawst[0] != lx and time.perf_counter() - t0 < STATE_WAIT_S:
            time.sleep(0.0005)
        lat.append((time.perf_counter() - t0) * 1000)
        if lx % 50 == 0:
            tx.send(T_PING, 255, time.perf_counter_ns())
            tx.drain()
        if time.monotonic() >= next_sample:
            next_sample = time.monotonic() + max(1.0, seconds / 30)
            samples.append(_process_sample())
        time.sleep(0.004)
    third = max(1, len(samples) // 3)
    for key in samples[0]:
        first = statistics.median(s[key] for s in samples[:third])
        last = statistics.median(s[key] for s in samples[-third:])
        print(f"     {key}: {first:.0f} -> {last:.0f}")
        if last > first * GROWTH_LIMIT + 8:
            raise AssertionError(f"{key} keeps growing: {first:.0f} -> {last:.0f}")
    med, p99 = statistics.median(lat), statistics.quantiles(lat, n=100)[98]
    print(f"     state delivery: median {med:.2f} ms, p99 {p99:.2f} ms over {len(lat)} states")
    if med > LATENCY_LIMIT_MS:
        raise AssertionError(f"the median delivery {med:.1f} ms is over {LATENCY_LIMIT_MS} ms")
    print(f"OK   soak {seconds:.0f} s: no steady growth of memory, handles or threads; stable delivery")


def main() -> int:
    """Run the smoke test (and the soak); 0 = everything passed."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--soak", type=float, default=0.0, help="keep the stream going this many seconds and watch for leaks")
    args = ap.parse_args()
    rx_net, rs, dsu_port = _setup()
    try:
        tx = smoke(rx_net, rs, dsu_port)
        if args.soak:
            soak(tx, rs, args.soak)
    except AssertionError as e:
        print(f"FAIL {e}")
        return 1
    finally:
        rs.stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
