"""Receiver: stick inversion over the full range; a PS button held while a pad is enabled does not act on release.
    python3 tests/test_buttons_edges.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_buttons as B

from chk import check, fails


# ---------- stick inversion: full deflection in both directions ----------
inv = {"left": {"src": "left", "inv_x": True, "inv_y": True}}
check(B.apply_sticks(inv, 255, 0, 128, 128)[:2] == (0, 255), "inverted stick: 255 -> 0 and 0 -> 255 (was 255 -> 1)")
one = {"left": {"src": "left", "inv_x": True, "inv_y": False}}
check(B.apply_sticks(one, 255, 0, 255, 0) == (0, 0, 255, 0), "only the inverted axis of the inverted stick is mirrored")
check(B.apply_sticks(inv, 128, 128, 128, 128)[:2] == (128, 128), "inverted stick: the centre stays the centre")
check(all(abs(B._inv(B._inv(v)) - v) <= 1 for v in range(256)), "double inversion gives the value back (±1)")

# ---------- PS held while the pad powers on ----------
PS = BIT[316]
H.reset(1); PI._digital[1] = None
calls.clear()
C.PS_HOLD_ACTION = "gamebar"
state(1, mask=PS)                                   # first state after connecting: PS held since power-on
state(1, mask=PS | BIT[304]); state(1, mask=PS)     # another button meanwhile does not make that PS a new press
time.sleep(C.PS_HOLD_S + 0.15)
check(not any(c[0] == "k" for c in calls), "PS held since connecting does not open Game Bar")
state(1, mask=0); time.sleep(0.02)
check(not S.states[1].mask & PS, "releasing PS from the pad power-on does not send PS to the game")
time.sleep(0.1)
state(1, mask=PS); state(1, mask=0)
check(S.states[1].mask & PS, "the next short PS works normally (a pulse for the game)")
time.sleep(0.15); state(1)

# ---------- a write that fails: the profile does not look saved, a deleted one comes back ----------
key = "slot0"
store.save(key, {"buttons": {"cross": "circle"}})
old, real_write = store.get_saved(key), B.write_json


def locked(*_a, **_k):
    raise PermissionError(13, "locked")


B.write_json = locked
good, _msg = store.save(key, {"buttons": {"cross": "square"}})
check(not good and store.get_saved(key) == old and store.get(key)["buttons"] == {"cross": "square"},
      "failed save: the saved profile is still the old one, the new one stays in use")
good, _msg = store.save("slot1", {"buttons": {"l1": "r1"}})
check(not good and not store.in_file("slot1"), "failed first save: the profile is not in the file")
good, _msg = store.delete(key)
check(not good and store.get_saved(key) == old and store.get(key)["buttons"] == {"cross": "square"}, "failed delete: nothing is gone")
B.write_json = real_write
check(store.delete(key)[0] and not store.has(key), "the next delete works")

# ---------- the empty test for the file is not the number of changes ----------
quiet = {"gyro": {"mode": "off", "sens": 2.0}}
check(B.profile_size(B.normalize_profile(quiet)) == 0 and store.save(key, quiet)[0] and B.RemapStore(C.REMAP_PATH).in_file(key),
      "a gyro that is off counts as no change, its settings are saved and loaded all the same")
store.delete(key)

sys.exit(1 if fails else 0)
