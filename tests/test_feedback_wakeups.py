"""Receiver: a repeated game report does not wake the feedback thread, a change does.
    python3 tests/test_feedback_wakeups.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *

from proto import FB_LEGACY
from chk import check, fails


# feedback: a repeated game report does not wake the thread, a change does
F.fb[0].large = 0; F.fb[0].small = 0; F.fb[0].seen = False; F.fb[0].has_rgb = False
F.fb_event.clear()
F.game(0, large=100, small=0)
check(F.fb_event.is_set(), "feedback: the first report wakes the thread")
F.fb_event.clear()
F.game(0, large=100, small=0)
check(not F.fb_event.is_set(), "feedback: an unchanged report does not wake the thread")
F.game(0, large=50, small=0)
check(F.fb_event.is_set(), "feedback: a changed motor value wakes the thread")
F.game(0, rgb=(1, 2, 3))                     # the colour is known: the next report repeats it
F.fb_event.clear()
F.game(0, rgb=(1, 2, 3))
check(F.fb_event.is_set(), "feedback: a repeated report without motors during rumble wakes the thread (gap timer)")
F.fb_event.clear()
F.fb[0].large = 0; F.fb[0].small = 0
F.game(0, rgb=(1, 2, 3))
check(not F.fb_event.is_set(), "feedback: the same colour with no rumble does not wake the thread")
F.game(0, rgb=(9, 2, 3))
check(F.fb_event.is_set(), "feedback: a new colour wakes the thread")
F.fb_event.clear()
F.game(0, power=0x35)
check(F.fb_event.is_set(), "feedback: a new motor power byte wakes the thread (it goes out in trig3)")
F.fb_event.clear()
F.game(0, power=0x35)
check(not F.fb_event.is_set(), "feedback: the same power byte does not")
F.game(0, large=50, small=0)
F.fb_event.clear()
F.game(0, large=50, small=0, legacy=True)   # the same motors, now through the legacy emulation
check(F.fb_event.is_set(), "feedback: switching to the legacy rumble emulation wakes the thread")
out: list[tuple[int, ...]] = []
F.fb_sent[0] = None
F._tick_pad(0, time.monotonic(), lambda i, v: out.append(tuple(v)), None)     # what the feedback thread sends for this pad
check(out and out[-1][:2] == (0, 50) and out[-1][5] == FB_LEGACY, f"feedback: the legacy flag goes to the sender: {out}")

# a DualSense report without any motor flag ends a rumble at once (SDL stops that way); it is no sample of the motor interval
F.reset(0)
now = time.monotonic()
F.game(0, large=50, small=9, legacy=True)
F.fb_event.clear()
F.game(0, rgb=(1, 2, 3), stop=True)
check(F.fb_event.is_set() and not F.fb[0].rumbling and F.fb[0].legacy, "feedback: a report that ends the rumble stops the motors, the rumble mode stays")
for _unused in range(5):
    F.game(0, rgb=(1, 2, 3), stop=True)
F.fb_event.clear()
F.game(0, rgb=(1, 2, 3), stop=True)
check(not F.fb_event.is_set(), "feedback: repeated at rest it does not wake the thread")
check(F.fb[0].dt == 0.0 and F.fb[0].t >= now, "feedback: such reports do not teach the motor interval (the next rumble would expire too soon)")

# refresh: while rumbling the same value goes again every RUMBLE_REFRESH_S (the sender's rumble timeout), at rest every IDLE_REFRESH_S
F.reset(0)
F.game(0, large=50, small=0)                # one report: the game's interval is not known, the rumble lasts the full STALE
out.clear()
t0 = time.monotonic()
# 0.01 on both sides of a limit: (t0 + limit) - t0 can round to just below the limit
for dt_s in (0.0, F.RUMBLE_REFRESH_S - 0.01, F.RUMBLE_REFRESH_S + 0.01):
    F._tick_pad(0, t0 + dt_s, lambda i, v: out.append(tuple(v)), None)
check(len(out) == 2 and out[0] == out[1] and out[1][:2] == (0, 50), f"rumbling: refreshed after RUMBLE_REFRESH_S, not before: {out}")
F.game(0, large=0, small=0)
out.clear()
t0 = time.monotonic()
for dt_s in (0.0, F.RUMBLE_REFRESH_S, F.IDLE_REFRESH_S - 0.01, F.IDLE_REFRESH_S + 0.01):
    F._tick_pad(0, t0 + dt_s, lambda i, v: out.append(tuple(v)), None)
check(len(out) == 2 and out[1][:2] == (0, 0), f"at rest: refreshed only after IDLE_REFRESH_S: {out}")

sys.exit(1 if fails else 0)
