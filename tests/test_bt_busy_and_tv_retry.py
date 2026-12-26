"""Receiver: a stale Bluetooth busy state is dropped; apply_tv retries after a WinAPI error.
    python3 tests/test_bt_busy_and_tv_retry.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
import rx_bt as BT
import rx_display as D

from chk import check, fails


# a sender that went silent in the middle of an operation does not keep the buttons locked
old = BT.status
BT.status = BT.Status(1, 0, 0, 0, BT.BT_PAIR, BT.BTR_RUNNING, "aa:bb:cc:dd:ee:ff", 100.0)
check(BT.any_busy(101.0) and BT.busy_op("aa:bb:cc:dd:ee:ff", 101.0) == BT.BT_PAIR, "bt: a fresh running operation is busy")
check(not BT.any_busy(100.0 + BT.STALE_S + 1) and BT.busy_op("aa:bb:cc:dd:ee:ff", 100.0 + BT.STALE_S + 1) is None,
      "bt: a stale running operation is not busy")
BT.status = old

# apply_tv retries active_sources() after an OSError instead of aborting the TV switch
calls = {"n": 0}
def flaky():
    calls["n"] += 1
    if calls["n"] < 3:
        raise OSError("DisplayConfigGetDeviceInfo(source name) failed")
    return [("adapter", 1, r"\\.\DISPLAY2")]
real_sleep = time.sleep
orig = (D.active_sources, D.set_resolution, D.set_scale, D.time.sleep)
D.active_sources, D.set_resolution, D.set_scale = flaky, (lambda dev, w, h: f"{w}x{h}"), (lambda a, s, p: f"scale {p}%")
D.time.sleep = lambda _s: None
try:
    out = D.apply_tv(1920, 1080, 100, settle_s=5.0)
    check(calls["n"] == 3 and "1920x1080" in out, "apply_tv: survives transient OSError from active_sources")
    D.active_sources = lambda: (_ for _ in ()).throw(OSError("boom"))
    D.time.sleep = lambda _s: real_sleep(0.01)
    try:
        D.apply_tv(1920, 1080, 0, settle_s=0.05)
        check(False, "apply_tv: a permanent OSError still ends in an error")
    except RuntimeError as e:
        check("kept failing" in str(e), "apply_tv: a permanent OSError still ends in an error")
    # a resolution the TV does not have does not cost the scaling
    scaled = []
    D.active_sources = lambda: [("adapter", 1, "TV")]
    D.set_resolution = lambda *_a: (_ for _ in ()).throw(ValueError("no 2560x1440 mode"))
    D.set_scale = lambda _a, _s, p: scaled.append(p) or f"scale {p}%"
    try:
        D.apply_tv(2560, 1440, 200)
        check(False, "apply_tv: the failed resolution is still an error")
    except OSError as e:
        check(scaled == [200] and "no 2560x1440" in str(e), f"apply_tv: scaling set, the failed resolution still an error ({e})")
    D.set_scale = lambda *_a: (_ for _ in ()).throw(ValueError("scale 500% not supported"))
    try:
        D.apply_tv(2560, 1440, 500)
    except (ValueError, OSError) as e:
        check("no 2560x1440" in str(e) and "500%" in str(e), f"apply_tv: a scale the screen does not have hides no other failure ({e})")
finally:
    D.active_sources, D.set_resolution, D.set_scale, D.time.sleep = orig

# a command sent again: the state still carrying the result of the first try is not its answer
MAC = "01:02:03:04:05:06"
logged = []
BT.ev.warn = BT.ev.info = logged.append
S.peer = ("192.0.2.1", 5005)
BT.reset()


def bt_state(result, t=None):
    BT._on_state((1, 0, 0, 0, 0, 1, BT.BT_CONNECT, result, BT.mac_bytes(MAC)), time.monotonic() if t is None else t)


bt_state(BT.BTR_RUNNING); bt_state(BT.BTR_TIMEOUT)
first = len(logged)
BT.connect(MAC); bt_state(BT.BTR_TIMEOUT)
check(len(logged) == first and BT.pending is not None, f"bt: the old result right after the second click is not taken for its answer {logged[first:]}")
bt_state(BT.BTR_RUNNING); bt_state(BT.BTR_TIMEOUT)
check(len(logged) == first + 1 and BT.pending is None, "bt: the second try's own result is logged")
BT.connect(MAC); bt_state(BT.BTR_OK)
check(len(logged) == first + 2 and BT.pending is None, "bt: another result counts at once (the running state was lost)")
BT.connect(MAC); bt_state(BT.BTR_OK, time.monotonic() + BT.PENDING_S + 0.1)
check(len(logged) == first + 3 and BT.pending is None, "bt: the same result is taken when no running state came for PENDING_S")

sys.exit(1 if fails else 0)
