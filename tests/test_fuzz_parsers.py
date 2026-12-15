"""Receiver: seeded random packets through the network parsers and handlers - no exception may escape.

    python3 tests/test_fuzz_parsers.py receiver

Every receive path that a host on the LAN can reach: the packet dispatch of the network thread (rx_net._dispatch) with and
without a key - random bytes, and, without a key, every known (type, length) with a random body, so the handlers behind
the codec see hostile field values - the pairing parser and the window's pairing handler, and the DSU request handler.
net_loop now catches what escapes a packet (and keeps running), so the test calls the paths directly: a bug must show here.
"""
import os, random, struct, sys, time, traceback
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import pairing, proto, rx_dsu, rx_pairing, rx_report, rx_settings as R, rx_xbox
from proto import BY_SIZE, HEADER_LEN, VER, VER3, VER_SHIFT, Codec, SeqFilter

SEED = int(os.environ.get("FUZZ_SEED", "20261206"))
ROUNDS = int(os.environ.get("FUZZ_ROUNDS", "40"))
rng = random.Random(SEED)
ADDR = ("192.168.1.20", 40000)
S.peer = None                                         # nothing is sent anywhere
N.send_peer = lambda pkt: None
link, debug = N.LinkStats(C.NUM_PADS), N._DebugStats()

R.apply(R.Settings(log=R.LogConfig(sender=True)))     # off by default: T_EVENT would stop before its parser


def blob(n):
    return bytes(rng.getrandbits(8) for _ in range(n))


def run(what, fn, *args):
    """Call fn; an exception is a finding (printed with the input that caused it)."""
    try:
        fn(*args)
        return True
    except Exception:  # noqa: BLE001 - the point of the test
        print(f"FAIL {what}: {args[0]!r:.120}\n{traceback.format_exc()}")
        return False


def dispatch(data):
    N._dispatch(data, ADDR, time.perf_counter_ns(), time.monotonic(), link, debug)


bad = 0
for key in (b"", b"fuzz-key-0123456789"):
    C.KEY, N.codec = key, Codec(key, token=lambda: 0, now_ms=lambda: 0)
    for _ in range(ROUNDS * 50):                     # pure noise, any length and version
        bad += not run("noise", dispatch, blob(rng.randrange(1, 1500)))     # net_loop drops empty ones
    for _ in range(ROUNDS * 20):                     # a valid-looking header (v2 / v3 / pairing) on a random body
        ver = rng.choice((VER, VER3, pairing.PAIR_VER))
        bad += not run("header", dispatch, bytes([ver << VER_SHIFT | rng.randrange(16)]) + blob(rng.randrange(2, 1200)))
check(not bad, f"random datagrams through the dispatch, with and without a key ({bad} exceptions)")

reached = set()
real_handle = PI.handle


def counted_handle(t, i, *a, **k):
    reached.add(t)
    return real_handle(t, i, *a, **k)


def reports():
    """Every report built from the live state: the virtual pads' and the DSU server's."""
    for i in range(C.NUM_PADS):
        out = S.output(i)
        for build in (rx_report.build_ds5_report, rx_report.build_report, rx_xbox.build_state):
            build(out, 0, False)
        rx_dsu.build_data_packet(i, out, 0)


PI.handle = counted_handle
bad = 0
C.KEY, N.codec = b"", Codec()                        # no key: every known length reaches its handler with a random body
for (wire, size) in sorted(BY_SIZE):
    for _ in range(ROUNDS):
        idx = rng.choice((0, 1, 0, 1, C.NUM_PADS, 254, 255, rng.randrange(256)))
        S.seen, S.ignore_until[:] = SeqFilter(1.0), [0.0] * C.NUM_PADS      # a random number / the second after a bye must not hide a handler
        pkt = bytes([VER << VER_SHIFT | wire, idx]) + blob(HEADER_LEN - 2) + blob(size)
        bad += not run(f"type {BY_SIZE[(wire, size)]:#x}", dispatch, pkt)
        bad += not run(f"reports after {pkt!r:.80}", lambda _p: reports(), pkt)
PI.handle = real_handle
check(reached == N.RX_TYPES - {proto.T_PING}, f"every per-pad type reached its handler (missing: {[hex(t) for t in N.RX_TYPES - {proto.T_PING} - reached]})")
C.KEY = TEST_KEY
check(not bad, f"every packet type with a random body and pad index reaches its handler without an exception ({bad})")

bad = 0
PARTY = pairing.Party()
for op, body in pairing.BODY.items():
    for _ in range(ROUNDS * 5):
        n = body.size if rng.random() < 0.7 else rng.randrange(0, body.size + 8)
        pkt = bytes([pairing.PAIR_VER << VER_SHIFT | op]) + blob(HEADER_LEN - 1) + blob(n)
        bad += not run("pairing.parse", pairing.parse, pkt)
        bad += not run("rx_pairing.on_packet", rx_pairing.on_packet, pkt)
        if n == body.size and n >= pairing.SESSION_LEN:          # for the running session: the body gets past the id check
            now = time.monotonic()
            rx_pairing._cur = rx_pairing._Session(blob(pairing.SESSION_LEN), blob(pairing.NONCE_LEN), PARTY, now, now, now, peer=ADDR)
            live = pkt[:HEADER_LEN] + rx_pairing._cur.session + pkt[HEADER_LEN + pairing.SESSION_LEN:]
            bad += not run("rx_pairing.on_packet (live session)", rx_pairing.on_packet, live, ADDR)
            rx_pairing.reset()
check(not bad, f"pairing packets: the parser and the window's handler ({bad})")


class Sink:
    def sendto(self, data, addr):
        return len(data)


bad = 0
C.DSU_MAX_CLIENTS = 2
for _ in range(ROUNDS * 50):
    event = rng.choice((rx_dsu.EVENT_VERSION, rx_dsu.EVENT_INFO, rx_dsu.EVENT_DATA, rng.getrandbits(32)))
    hdr = b"DSUC" + blob(rx_dsu.CLIENT_HDR_LEN - 8) + struct.pack("<I", event)
    data = hdr + blob(rng.randrange(0, 40))
    bad += not run("dsu request", rx_dsu._handle_request, Sink(), data, (f"10.0.0.{rng.randrange(256)}", rng.randrange(65536)))
rx_dsu.dsu_clients.clear()
check(not bad, f"DSU requests (version, slot info with any slot numbers, subscriptions) ({bad})")
print(f"fuzz seed {SEED}, rounds {ROUNDS}, {len(BY_SIZE)} packet types")
sys.exit(1 if fails else 0)
