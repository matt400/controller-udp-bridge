"""Sender: small state errors of one pad. A released D-pad button must not cancel the opposite one still held, the motion loop
starts from the axes the pad already has (evdev reports changes only), a pad that disconnects with the mute button down
leaves no button pressed on the PC, a damaged save time in gyro_cal.json still fits the calres packet, a startup calibration
without samples is not blamed on movement, and the audio tick survives the loss of its timerfd.
    python3 tests/test_pad_state_edges_tx.py sender"""
import asyncio, contextlib, io, json, os, sys, tempfile, types
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import sender_config; sender_config.init(["127.0.0.1"])
from evdev import ecodes as ec
from sender_config import C
import sender_bluez as bluez, sender_calib as calib, sender_control as control, sender_motion as motion, sender_net as net, sender_tick as tick
from proto import CAL_FEW, CAL_MOVED, CAL_OK, MUTE_BIT, T_CALRES, Codec
from sender_ctrl import Ctrl

MAC = "aa:bb:cc:dd:ee:ff"
REST = {0: 10, 1: -20, 2: 8192, 3: 30, 4: -40, 5: 50}       # a still pad: gravity on one axis, the gyro's bias


class Dev:
    """An Xbox-like pad whose D-pad is four buttons; its motion axes rest at REST."""
    path, name, uniq, phys = "/dev/input/event99", "pad", MAC, ""
    info = types.SimpleNamespace(vendor=0x045E, product=0x02EA, bustype=3)

    def capabilities(self):
        return {ec.EV_KEY: [ec.BTN_A, ec.BTN_B, ec.BTN_DPAD_UP, ec.BTN_DPAD_DOWN, ec.BTN_DPAD_LEFT, ec.BTN_DPAD_RIGHT],
                ec.EV_ABS: [(ec.ABS_X, 0), (ec.ABS_Y, 0)]}

    def absinfo(self, code):
        return types.SimpleNamespace(min=0, max=255, value=REST.get(code, 0))

    def active_keys(self):
        return []


def pad():
    return Ctrl(0, MAC, Dev(), Dev(), None)


# ---------- the D-pad made of buttons ----------
for first, second, axis, want in ((ec.BTN_DPAD_RIGHT, ec.BTN_DPAD_LEFT, 0, -1), (ec.BTN_DPAD_UP, ec.BTN_DPAD_DOWN, 1, 1)):
    c = pad()
    c.apply_key(first, 1)
    c.apply_key(second, 1)
    c.apply_key(first, 0)
    check(c.hat[axis] == want, f"rolling the thumb over: the direction still held stays (hat {c.hat})")
    c.apply_key(second, 0)
    check(c.hat == [0, 0], "both released = centred")

# ---------- the motion loop's first sample ----------
C.CAL_S = 0
stream = motion._MotionStream(pad())
check(stream.sample == [REST[k] for k in range(6)], f"a pad lying still: the loop starts from its real axes ({stream.sample})")

# ---------- neutral with the mute button down ----------
sent = []
real_emit, net.emit = net.emit, lambda *a: sent.append(a)
c = pad()
c.mute_down = True
c.send_neutral()
masks = [v for v in sent[0][2:] if isinstance(v, int) and v & MUTE_BIT and v < 1 << 16]
check(not c.mute_down and not masks, "a pad that disconnects with mute down leaves no button pressed on the PC")

# ---------- gyro_cal.json with an impossible save time ----------
codec = Codec()
for t in (-5, 1 << 40):
    C.GYRO_CAL_FILE = tempfile.mktemp()
    with open(C.GYRO_CAL_FILE, "w") as f:
        json.dump({MAC: {"bias": [1, 2, 3], "t": t}}, f)
    calib._saved = None
    sent.clear()
    calib.report(pad(), CAL_OK)
    packet = next((a for a in sent if a[0] == T_CALRES), None)
    check(packet is not None and codec.pack(*packet), f"save time {t}: the calibration can still be reported")

# ---------- why the startup calibration was skipped ----------
for status, word in ((CAL_FEW, "no data"), (CAL_MOVED, "moving")):
    log = io.StringIO()
    c = pad()
    with contextlib.redirect_stdout(log):
        calib.startup_done(c, (status, None))
    check(word in log.getvalue(), f"calibration skipped, status {status}: the log says '{word}' ({log.getvalue().strip()!r})")
net.emit = real_emit


# ---------- the audio tick loses its timerfd ----------
async def lost_timerfd():
    calls = []
    t = tick.TickTimer(lambda: calls.append(1)).arm(asyncio.get_running_loop().time() + 60)
    if t._fd < 0:
        print("SKIP  no timerfd")
        return
    real = os.readv

    def broken(_fd, _buffers):
        raise OSError(9, "bad file descriptor")
    os.readv = broken
    try:
        t._fire()
    finally:
        os.readv = real
    check(calls == [1] and t._fd < 0, "the tick is delivered although the timerfd failed, the next one uses call_at")
asyncio.run(lost_timerfd())


# ---------- a helper that ends exactly when its time is up ----------
class Gone:
    """A process that ended between the timeout and the kill."""
    returncode = 0

    async def communicate(self):
        await asyncio.sleep(10)

    def kill(self):
        raise ProcessLookupError

    async def wait(self):
        return 0


async def helper_race():
    async def spawn(*_a, **_k):
        return Gone()
    real, asyncio.create_subprocess_exec = asyncio.create_subprocess_exec, spawn
    control.DISCONNECT_TIMEOUT_S = 0.01
    try:
        check((await bluez.run_cmd("true", timeout=0.01))[2] == "timed out", "busctl ended at the timeout: reported as timed out, no exception")
    finally:
        asyncio.create_subprocess_exec = real
asyncio.run(helper_race())
sys.exit(1 if fails else 0)
