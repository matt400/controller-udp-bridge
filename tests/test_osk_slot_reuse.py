"""Receiver: a pad that leaves while the on-screen keyboard holds its slot does not leak that hold into the next pad of the slot,
and neither does a Test view opened and closed while the slot is empty.

The network thread remembers per slot whether the keyboard held the pad when the shortcuts last looked (rx_padin._osk_seen). A pad
that disconnected while held left it set, so the next pad's first button change looked like "the keyboard just gave the pad back"
and restarted the shortcut and master state "keep held" instead of "fresh": a pad switched on by holding PS (the usual way) then
counted that PS as a new press, and holding it ran the long-PS action (Game Bar / Big Picture).
    python3 tests/test_osk_slot_reuse.py receiver"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from rxenv import BIT, PI, S, feed, state
import rx_hotkeys as H
import rx_master
from chk import check, fails
from proto import T_BYE, T_IDENT

PS = BIT[316]

feed(T_IDENT, 0, b"a0:5a:5c:8e:12:41")
state(0)
S.set_osk(0, True, time.monotonic() + 60)      # the keyboard holds the pad ...
state(0, mask=BIT[304])                          # ... and the shortcuts saw that hold (a button change)
check(PI._osk_seen[0], "the shortcuts saw the keyboard's hold")

feed(T_BYE, 0)                                   # the pad leaves while held
check(not S.states[0].osk, "a leaving pad is released by the keyboard")

S.ignore_until[0] = 0.0                          # the next pad connects (no wait for the post-bye mute)
feed(T_IDENT, 0, b"a0:5a:5c:3b:77:c2")
state(0, mask=PS)                                # switched on by holding PS: its first state already has PS down
h = H.slots[0]
check(h.down and h.used and h.timer is None, "PS held since the pad was switched on is not a new press (no long-PS action)")
check(not PI._osk_seen[0], "the shortcuts start from the new pad's keyboard state, not the old pad's hold")
check(not rx_master.slots[0].fresh and rx_master.slots[0].prev == frozenset({"ps"}),
      "the master combinations start from the held PS as after a connection")


# ---------- the Test view opened and closed while the slot has no pad ----------
import rx_testmode
feed(T_BYE, 0)
rx_testmode.set_active(True)
rx_testmode.set_active(False)                    # a boundary the empty slot never saw
S.ignore_until[0] = 0.0
feed(T_IDENT, 0, b"a0:5a:5c:8e:12:41")
state(0, mask=PS)
h = H.slots[0]
check(h.down and h.used and h.timer is None, "a Test view boundary while the slot was empty: the held PS is still not a new press")

# ---------- an escape combination held from the first state is not a press that leaves the Test view ----------
from rx_testmode import ESCAPE_MASK
feed(T_BYE, 0)
rx_testmode.set_active(True)
S.ignore_until[0] = 0.0
feed(T_IDENT, 0, b"a0:5a:5c:8e:12:41")
state(0, mask=ESCAPE_MASK)
check(rx_testmode.active and not rx_testmode.escaped, "Options + Create held since the pad connected does not leave the Test view")
rx_testmode.set_active(False)

print("OSK SLOT REUSE OK" if not fails else f"OSK SLOT REUSE FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
