"""Receiver: what must happen again although it looks the same. After a player swap the player LEDs are sent anew to both pads, a
second failed Bluetooth scan reaches the log, a rescue with a broken git says why, a rollback that failed is not
tried again on a version that turned out healthy, and an update that cannot count its commits still notes the probation.
    python3 tests/test_repeat_state_after_change.py receiver"""
import os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import contextlib, io
import gitupdate, rx_bt as BT, rx_events as ev, rx_feedback as FB, rx_rescue, rx_swap, rx_update as U
from proto import BT_SCAN_START, UPD_DONE
from chk import check, fails, wait_for

# ---------- the swap ----------
FB.leds_sent[0] = ((1, 2, 3), time.monotonic())
FB.leds_sent[1] = ((4, 5, 6), time.monotonic())
rx_swap._exchange_feedback(0, 1)
check(FB.leds_sent[:2] == [None, None], "a swap: the LEDs of both pads are sent again")

# ---------- the scan ----------
ev.clear()
FAILED = max(BT.RESULT_TEXT)
BT.supported = lambda now=None: True
S.peer = ("192.168.1.5", 5005)
N.send_repeat = lambda *_a, **_k: None


class Scan:
    op, result, mac = BT_SCAN_START, FAILED, ""


for _ in range(2):
    BT.scan(True)
    BT._log_result(Scan)
    BT._log_result(Scan)              # the state repeats every second
check(len(ev.since(0)) == 2, f"two failed scans: two entries ({len(ev.since(0))})")

# ---------- the rescue ----------
root = os.path.join(TMP, "repo")
os.makedirs(os.path.join(root, ".git"))
gitupdate.begin_probation(root, "a" * 40, "b" * 40)
rx_rescue._find_git = lambda _g: "git"
rx_rescue._git = lambda *_a: subprocess.CompletedProcess([], 128, "", "fatal: broken")
text = io.StringIO()
with contextlib.redirect_stdout(text):
    done = rx_rescue.roll_back(root, "test")
check(not done and "fatal: broken" in text.getvalue(), f"the reason is printed: {text.getvalue().strip()}")

# ---------- a rollback that fails at the second start ----------
gitupdate.HEALTHY_S = 0.0
real_rollback, gitupdate.rollback = gitupdate.rollback, lambda *_a: "git is broken"
gitupdate.note_boot(root)
U.mark_up("net")
U.startup_check(["net"], S.stop, root)
check(wait_for(lambda: gitupdate.update_state(root) == {}), "the version that stayed is healthy: the note is gone")
gitupdate.rollback = real_rollback

# ---------- the update ----------
gitupdate.clear_update_state(root)
gitupdate.git_update = lambda *_a, **_k: gitupdate.PullResult(UPD_DONE, "", "a" * 40, "b" * 40, [])


def slow(*_a, **_k):
    raise subprocess.TimeoutExpired("git", 1)


gitupdate.git = slow
U._backup = lambda *_a: "backup"
U.rx_security.code_exposed = lambda *_a: False
try:
    r = U.update(root, "git", pip=False)
    check(r.ok and r.changed and gitupdate.update_state(root).get("state") == gitupdate.PROBATION, f"probation noted: {r.text}")
except subprocess.TimeoutExpired:
    check(False, "a timeout of the commit count ended the update without a probation")
sys.exit(1 if fails else 0)
