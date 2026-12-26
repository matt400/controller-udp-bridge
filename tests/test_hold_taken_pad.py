"""Receiver: a hold (long PS, the master claim, a dangerous master action) that runs out after the pad was taken by the Test view, the
output block or the on-screen keyboard does nothing - the timer fires before the pad's next packet resets its shortcuts.
    python3 tests/test_hold_taken_pad.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_testmode as TM
import rx_timers
from fakeclock import FakeClock
from chk import check, fails

clock = FakeClock()
clock.install(rx_timers)
C.PS_HOLD_ACTION = "gamebar"
PS, R3 = BIT[316], BIT[318]
done, claimed = [], []
rx_master._do = lambda i, action: done.append(action)
rx_master.set_master = lambda i: claimed.append(i) or (True, "")
rx_master._action_for = lambda b: "shutdown" if b == "triangle" else None

takers = {
    "the Test view": (lambda: TM.set_active(True), lambda: TM.set_active(False)),
    "the output block": (lambda: S.set_blocked(0, True), lambda: S.set_blocked(0, False)),
    "the keyboard": (lambda: S.set_osk(0, True, time.monotonic() + 60), lambda: S.set_osk(0, False)),
}


def hold(mask, take=None):
    """Hold PS (+ a button) on pad 0, let it be taken, then let the time run out; -> what ran."""
    state(0); state(0, mask=PS)
    if mask:
        state(0, mask=PS | mask)
    if take:
        take()
    calls.clear(); done.clear(); claimed.clear()
    clock.advance(C.PS_HOLD_S + rx_master.CLAIM_S + rx_master.HOLD_S + 0.1)
    return [c for c in calls if c[0] == "k"], list(done), list(claimed)


state(0)
check(hold(0)[0] and hold(BIT[307])[1] == ["shutdown"] and hold(R3)[2] == [0], "a free pad: every hold runs")
for name, (take, give) in takers.items():
    for what, mask in (("long PS", 0), ("master action", BIT[307]), ("master claim", R3)):
        ran = hold(mask, take)
        check(ran == ([], [], []), f"{name} took the pad: no {what} ({ran})")
        state(0)
        give()
        state(0)
check(hold(0)[0], "given back: the long PS works again")

sys.exit(1 if fails else 0)
