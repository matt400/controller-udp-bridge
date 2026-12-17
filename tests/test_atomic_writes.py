"""Receiver: regressions from the tenth review - a new DSU client gets the pad state at once, settings files written
atomically with fsync (no .tmp file after an error), shared validators for settings and console.
    python3 tests/test_atomic_writes.py receiver"""
import contextlib, json, os, socket, struct, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import fileio
import rx_console
import rx_dsu
import rx_settings
from rx_console import ConsoleConfig

from chk import check, fails, raises



def dsu_request(body):
    """A DSU client packet with a correct CRC32 (computed with the CRC field zeroed, as clients do)."""
    import zlib
    raw = struct.pack("<4sHHII", b"DSUC", 1001, len(body), 0, 1) + body
    return raw[:8] + struct.pack("<I", zlib.crc32(raw)) + raw[12:]

# ---------- DSU: a new subscriber gets the pad state at once, even when it does not change ----------
probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); probe.bind(("127.0.0.1", 0))
C.DSU_PORT = probe.getsockname()[1]; probe.close()
C.DSU_TX_INTERVAL = 30.0          # without the fix an unchanged state would arrive only after this many seconds
C.DSU_HZ = 0
S.alive[0] = True
rx_dsu.start()


def subscribe(cli):
    body = struct.pack("<I", 0x100002) + bytes(8)
    cli.sendto(dsu_request(body), ("127.0.0.1", C.DSU_PORT))


def data_packets(cli, wait):
    cli.settimeout(wait)
    got = []
    try:
        while True:
            pkt, _a = cli.recvfrom(4096)
            got += [pkt[k:k + 100] for k in range(0, len(pkt), 100) if struct.unpack_from("<I", pkt, k + 16)[0] == 0x100002]
            cli.settimeout(0.05)
    except TimeoutError:
        pass
    return got

a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); a.bind(("127.0.0.1", 0))
subscribe(a)
check(len(data_packets(a, 1.0)) >= 1, "first DSU client gets the pad state")
time.sleep(0.3)                   # the pad state does not change (same "ver")
b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); b.bind(("127.0.0.1", 0))
t0 = time.monotonic()
subscribe(b)
pk = data_packets(b, 1.0)
check(len(pk) >= 1 and pk[0][20] == 0 and pk[0][21] == 2, "second DSU client gets the state at once, not after dsu_tx_interval")
check(time.monotonic() - t0 < 2.0, "without waiting for a refresh")
S.stop.set(); rx_dsu.close(); S.stop.clear(); a.close(); b.close()
S.alive[0] = False


# ---------- atomic write: fsync, no .tmp after an error, the old file untouched ----------
path = os.path.join(TMP, "atomic.json")
steps = []
real_fsync, real_replace = os.fsync, os.replace
os.fsync = lambda fd: steps.append(("fsync", os.fstat(fd).st_size)) or real_fsync(fd)
os.replace = lambda src, dst: steps.append(("replace", os.path.getsize(src))) or real_replace(src, dst)
fileio.write_json(path, {"a": "ą"}, ensure_ascii=False)
os.fsync, os.replace = real_fsync, real_replace
size = os.path.getsize(path)
check(size > 0 and steps == [("fsync", size), ("replace", size)], f"write_json does fsync of the whole content before replacing the file: {steps}")
check(json.load(open(path, encoding="utf-8")) == {"a": "ą"}, "and the file holds it")

def boom(*_a):
    raise OSError("disk full")
os.replace = boom
raises(OSError, lambda: fileio.write_json(path, {"a": 2}), "write error is passed on")
os.replace = real_replace
left = [n for n in os.listdir(TMP) if n.startswith("atomic.json") and n != "atomic.json"]
check(not left, f"a failed write removes the temporary file: {left}")
check(json.load(open(path, encoding="utf-8")) == {"a": "ą"}, "a failed write keeps the previous file")

sp = os.path.join(TMP, "settings_h10.json")
rx_settings.save(rx_settings.defaults(), sp)
check(rx_settings.load(sp) == rx_settings.defaults(), "settings.json: write and read through the shared atomic write")
cp = os.path.join(TMP, "console_h10.json")
rx_console.save(ConsoleConfig(), cp)
check(ConsoleConfig.from_dict(json.load(open(cp, encoding="utf-8")))[0] == ConsoleConfig(), "console.json as before")
os.replace = boom
try:
    for name, save in ((sp, lambda: rx_settings.save(rx_settings.defaults(mouse_sens=2.0), sp)),
                       (cp, lambda: rx_console.save(ConsoleConfig(double_click_ms=250), cp))):
        before = open(name, "rb").read()
        with contextlib.suppress(OSError):
            save()
        check(open(name, "rb").read() == before, f"{os.path.basename(name)}: an interrupted save keeps the previous file")
finally:
    os.replace = real_replace


# ---------- console: shared validators, a wrong type from a manual edit does not stop the start ----------
check(rx_console._choice is rx_settings._choice and rx_console._bool is rx_settings._bool, "one set of validators")
cfg, fixed = ConsoleConfig.from_dict({"version": ConsoleConfig().version, "toggle_button": ["r2"], "startup_mode": {"x": 1},
                                      "double_click_ms": "250", "auto_on_master": "", "tv_scale": [200]})
check(fixed and cfg.toggle_button == "r2" and cfg.startup_mode == "extend" and cfg.double_click_ms == 400
      and cfg.auto_on_master is True and cfg.tv_scale == 200, "wrong types in console.json -> default values")
check(ConsoleConfig.from_dict({"double_click_ms": 250.0})[0].double_click_ms == 250, "a number from JSON as int")

if fails:
    print("FAIL", len(fails), "failures")
    sys.exit(1)
print("ALL OK")
