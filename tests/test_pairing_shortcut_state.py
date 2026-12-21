"""Receiver: a PS button held when a pairing session starts is not a shortcut in progress after it: no PS tap in the game, no hold action.
    python3 tests/test_pairing_shortcut_state.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import pairing, rx_pairing
from chk import check, fails

PS, CROSS = BIT[316], BIT[304]
state(0); state(0, mask=PS)
check(H.slots[0].down, "PS is held")
now = time.monotonic()
s = rx_pairing._Session(pairing.new_session(), pairing.new_nonce(), pairing.Party(), now, now, now, peer=("127.0.0.1", 1))
rx_pairing._block(s)
check(H.slots[0].timer is None and rx_pairing.holds(0) is False, "its hold timer is stopped")
S.states[0].raw = (CROSS, 0, 0, 0, 0)       # the sequence: rx_padin keeps it from the shortcuts, so PS's release was never seen
rx_pairing._unblock(s)
state(0)
check(not H.slots[0].down and not H.slots[0].out, "after pairing the first packet sends no late PS tap to the game")
state(0, mask=PS)
check(H.slots[0].down, "and a new PS press works")
sys.exit(1 if fails else 0)
