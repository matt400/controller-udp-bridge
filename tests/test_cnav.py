"""Receiver: the Console layout's pad logic - hold timers (leave the Test view, back to PC) and remap by pressing.
    python3 tests/test_cnav.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_cnav as N

from chk import check, fails

fs = frozenset

# ---------- Hold: fires once after the time, a release re-arms it ----------
h = N.Hold(N.TEST_EXIT, N.TEST_EXIT_S)
check(not h.update(fs({"l1"}), 0.0), "Hold: one of two inputs does not start it")
check(h.progress(0.0) == 0.0, "Hold: no progress while an input is missing")
check(not h.update(fs({"l1", "r1"}), 1.0), "Hold: both down, not long enough")
check(abs(h.progress(1.75) - 0.5) < 1e-9, "Hold: progress is the passed part")
check(h.update(fs({"l1", "r1"}), 2.5), "Hold: fires after 1.5 s")
check(not h.update(fs({"l1", "r1"}), 4.0) and h.progress(4.0) == 1.0, "Hold: fires once per press")
h.update(fs(), 5.0)
check(not h.update(fs({"l1", "r1"}), 5.1) and h.update(fs({"l1", "r1"}), 6.7), "Hold: after a release it works again")
h = N.Hold(N.PC_BACK, N.PC_BACK_S)
h.update(fs({"ps", "options"}), 0.0)
h.reset()
check(h.progress(0.5) == 0.0 and not h.update(fs({"ps", "options"}), 1.0), "Hold: reset forgets a hold in progress")

# ---------- Listen ----------
L = lambda held=(), t=0.0: N.Listen("cross", t, set(held))
l = L()
check(l.feed(fs(), 0.1) == (N.WAIT, None), "Listen: nothing pressed waits")
check(l.feed(fs({"circle"}), 0.2) == (N.BIND, "circle"), "Listen: the first pressed input binds")
l = L(held={"cross"})
check(l.feed(fs({"cross"}), 0.1) == (N.WAIT, None), "Listen: the button held at the start (the one that opened it) is ignored")
check(l.feed(fs(), 0.2) == (N.WAIT, None) and l.feed(fs({"cross"}), 0.3) == (N.BIND, "cross"),
      "Listen: after its release the same button can be chosen")
l = L()
check(l.feed(fs({"dpad_up", "r1"}), 0.1) == (N.BIND, "r1"), "Listen: several at once - the first in input order")
# Options: a tap binds, a hold cancels, the ring follows the hold
l = L()
check(l.feed(fs({"options"}), 0.0) == (N.WAIT, None) and l.ring(0.6) == 0.5, "Listen: Options starts the cancel ring")
check(l.feed(fs({"options"}), 1.0) == (N.WAIT, None), "Listen: Options held but not 1.2 s yet")
check(l.feed(fs({"options"}), 1.2) == (N.CANCEL, None), "Listen: Options held 1.2 s cancels")
l = L()
l.feed(fs({"options"}), 0.0)
check(l.feed(fs(), 0.3) == (N.BIND, "options"), "Listen: a short Options tap binds Options")
check(l.ring(0.4) == 0.0, "Listen: the ring is gone after the release")
l = L()
l.feed(fs({"options"}), 0.0)
check(l.feed(fs({"options", "l1"}), 0.2) == (N.BIND, "l1"), "Listen: another button pressed with Options held binds that one")
# idle timeout
l = L()
check(l.feed(fs(), 4.9) == (N.WAIT, None) and abs(l.idle_left(4.0) - 1.0) < 1e-9, "Listen: 5 s idle not yet")
check(l.feed(fs(), 5.0) == (N.CANCEL, None), "Listen: 5 s without a press cancels")
l = L(t=10.0)
l.feed(fs({"options"}), 13.0)
check(l.feed(fs({"options"}), 13.5) == (N.WAIT, None) and l.idle_left(13.5) == 4.5, "Listen: the Options press renews the idle time")


# ---------- nearest: the walk over the pad's buttons follows the drawing ----------
P = {"c": (0.0, 0.0), "r": (100.0, 0.0), "rr": (200.0, 10.0), "l": (-100.0, 0.0), "u": (0.0, -100.0), "d": (0.0, 100.0), "far": (60.0, 400.0)}
check(N.nearest(P, "c", 1, 0) == "r", "nearest: right goes to the nearest one on the right")
check(N.nearest(P, "r", 1, 0) == "rr", "nearest: and on from there")
check(N.nearest(P, "c", -1, 0) == "l" and N.nearest(P, "c", 0, -1) == "u" and N.nearest(P, "c", 0, 1) == "d", "nearest: all four directions")
check(N.nearest(P, "rr", 1, 0) is None, "nearest: nothing further right stays where it is")
check(N.nearest({"a": (0.0, 0.0), "b": (10.0, 500.0)}, "a", 1, 0) is None, "nearest: a point far off to the side is not 'right'")
check(N.nearest({"a": (0.0, 0.0), "straight": (200.0, 0.0), "diag": (110.0, 90.0)}, "a", 1, 0) == "straight", "nearest: a straight neighbour beats a nearer diagonal one")

import sys as _s
_s.exit(1 if fails else 0)
