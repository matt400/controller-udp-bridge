"""Sender: seeded random packets through the receive path and the real handlers - no exception may escape.

    python3 tests/test_fuzz_sender_tx.py sender          (FUZZ_SEED / FUZZ_ROUNDS: the weekly deep run uses many more)

Net._handle is what on_readable runs for every datagram from the PC (on_readable now catches what escapes, so the test
calls _handle directly: a bug must show here). Random bytes, every known (type, length) with a random body - without a key
(v2) and with one (v3, correctly signed, so the handlers behind the codec see hostile field values: feedback, triggers,
LEDs, haptics / speaker, scfg, the settings change, the self-test) - and random pairing packets.
"""
import hmac, os, random, sys, tempfile, traceback
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import C
TMP = tempfile.mkdtemp()
C.WOL_FILE, C.REMOTE_CFG_FILE, C.PAIR_FILE = (os.path.join(TMP, n) for n in ("wol.json", "remote_cfg.json", "paired.json"))
import pairing
import sender_net as net
import sender_pairing
import sender_remotecfg
import sender_selftest
import sender_supervisor as sup
import sender_wol as wol
from chk import check, fails
from proto import BY_SIZE, HDR, HEADER_LEN, MAC_LEN, TOKEN, VER, VER3, VER_SHIFT, Codec

SEED = int(os.environ.get("FUZZ_SEED", "20261208"))
ROUNDS = int(os.environ.get("FUZZ_ROUNDS", "40"))
rng = random.Random(SEED)
KEY = b"fuzz-sender-key-0123456789abcdef"

link = net.Net()
h = link.handlers
h.feedback, h.triggers, h.leds = sup.dispatch_feedback, sup.dispatch_triggers, sup.dispatch_leds
h.haptics, h.speaker = sup.dispatch_haptics, sup.dispatch_speaker
h.command = lambda i, cmd, arg: None                     # update / power-off would act on the test machine
h.bt = lambda *a: None                                   # BlueZ: the real system's
h.scfg = wol.apply_scfg
h.cfg = sender_remotecfg.on_packet
h.selftest = sender_selftest.on_command
h.pairing = sender_pairing.on_packet
sender_selftest.bind(lambda *a: None, link.clock.ns, lambda: None, lambda i: None)
net.link.emit = lambda *a: None                          # handlers that answer send nothing anywhere
link.emit = lambda *a: None


def blob(n):
    return bytes(rng.getrandbits(8) for _ in range(n))


def run(what, data):
    """One datagram through the receive path; an exception is a finding (printed with the input)."""
    try:
        link._handle(data)
        return True
    except Exception:  # noqa: BLE001 - the point of the test
        print(f"FAIL {what}: {data!r:.120}\n{traceback.format_exc()}")
        return False


def signed(wire, idx, body):
    """A v3 packet with a valid HMAC (and a token the codec has no clock to check) around a random body."""
    msg = HDR.pack(VER3 << VER_SHIFT | wire, idx, rng.randrange(65536)) + body + TOKEN.pack(rng.getrandbits(32))
    return msg + hmac.digest(KEY, msg, "sha256")[:MAC_LEN]


bad = 0
for key in (b"", KEY):
    C.KEY = key
    link.codec = Codec(key)
    for _ in range(ROUNDS * 30):                         # noise, any length and version
        bad += not run("noise", blob(rng.randrange(1, 1100)))
    for (wire, size) in BY_SIZE:
        for _ in range(ROUNDS * 3):                      # a known type and length, a hostile body
            idx = rng.choice((0, 1, 7, 254, 255, rng.randrange(256)))
            body = blob(size)
            data = signed(wire, idx, body) if key else HDR.pack(VER << VER_SHIFT | wire, idx, rng.randrange(65536)) + body
            bad += not run(f"type {wire} len {size} key {bool(key)}", data)
for op, body in pairing.BODY.items():                    # pairing: no codec, with or without a key
    for _ in range(ROUNDS * 3):
        n = body.size if rng.random() < 0.7 else rng.randrange(0, body.size + 8)
        bad += not run(f"pairing op {op}", HDR.pack(pairing.PAIR_VER << VER_SHIFT | op, 255, rng.randrange(65536)) + blob(n))
sender_pairing.reset()
check(bad == 0, f"no exception escaped the sender's receive path (seed {SEED}, rounds {ROUNDS}, {len(BY_SIZE)} types)")
check(HDR.size == HEADER_LEN, "the header size the test builds packets with")
sys.exit(1 if fails else 0)
