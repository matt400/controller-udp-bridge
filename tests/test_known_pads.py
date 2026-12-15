"""Receiver: a pad's profiles can be edited and chosen while the pad is not connected (the known pads, rx_known).

  - a pad that identified itself is remembered (pads.json) with its kind; a pad that only has profiles in remap.json is known too
  - a pad that left is shown in a free slot: the editor works on its profiles there, the pad does not have to be connected
  - the slot of a pad that is coming up never shows another pad's profile
  - when the pad connects (in any slot) it gets the profile that was edited, and the profile chosen by hand for it
  - an unreadable pads.json is ignored
    python3 tests/test_known_pads.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_editor, rx_known as K, rx_pairing, rx_profiles as P
from proto import PK_DS4, T_IDENT, T_PADKIND
from chk import check

A, B_ = "aa:aa:aa:aa:aa:01", "bb:bb:bb:bb:bb:02"


def connect(slot, mac, family=0, vendor=0):
    feed(T_IDENT, slot, mac.encode())
    feed(T_PADKIND, slot, family, 0, vendor, 0, 0)
    S.alive[slot] = True


def leave(slot):
    PI.clear_slot(slot, forget_id=True)
    S.alive[slot] = False
    S.want[slot].clear()                 # the virtual pad is gone too (rx_net after the grace time)


# ---------- a connected pad is remembered ----------
check(K.pads() == [], "nothing is known on a fresh install")
connect(0, A, PK_DS4, 0x054C)
check([p.mac for p in K.pads()] == [A], "a pad that identified itself is known")
check(K.pads()[0].family == PK_DS4 and K.pads()[0].vendor == 0x054C, "with the kind its padkind packet gave")
check(K.flush() and os.path.exists(K.path()), "the file is written by flush, not by the packet")
K.reset()
check([p.mac for p in K.pads()] == [A] and K.pads()[0].family == PK_DS4, "and read back from pads.json")

# ---------- a pad that only has profiles is known (an installation from before pads.json) ----------
store.save(B_, {"buttons": {"cross": "circle"}})
check({p.mac for p in K.pads()} == {A, B_}, "the pads of remap.json profiles are known without a migration")
check(all(not p.mac.startswith("slot") for p in K.pads()), "an unnamed 'slotN' pad is not a known pad")
store.delete(B_)

# ---------- the pad leaves: its profile is edited offline in a free slot ----------
leave(0)
check(S.profile_key(0).startswith("slot"), "an empty slot has no pad identity")
check(K.refresh_ghosts() == {}, "no pad moved")
check(S.ghost[0] == A and S.profile_key(0) == A, "the pad that left is shown in the free slot, keyed by its MAC")
check(rx_pairing.layout(0) == rx_pairing.DS4, "drawn as the kind of pad it is")
check(K.shown(0) and K.identity(0) == A, "the strip shows it")

ed = rx_editor.Editor(0)
check(ed.base == A and not S.alive[0], "the editor is on its profile, with no pad connected")
ed.set_button("cross", "square")
ok_, _msg = ed.apply(True)
check(ok_ and store.in_file(A), "saved under the pad's MAC")
check(store.get(A)["buttons"] == {"cross": "square"}, "the stored profile is the edited one")

ed.new_game("g.exe", copy_current=False)
ed.set_button("circle", "triangle")
ed.apply(True)
ed.select(A)
check(S.active[0] == A, "back on the pad profile")
check(P.use(0, A + "@g.exe"), "a game profile can be activated offline")
check(K.active(A) == A + "@g.exe", "the choice is kept for the pad")
K.flush(); K.reset()
check(K.active(A) == A + "@g.exe", "and survives a restart")

# ---------- a slot with a pad coming up never shows the offline pad ----------
S.want[0].set()                          # a pad is announced in this slot
check(S.profile_key(0).startswith("slot"), "the first packets of a new pad do not run through the offline pad's profile")
K.refresh_ghosts()
check(S.ghost[0] is None, "its slot gives the offline pad up")
S.want[0].clear()

# ---------- the pad connects again, in another slot ----------
K.refresh_ghosts()
check(S.ghost[1] == A and S.ghost[0] is None, "the offline pad took the other free slot while slot 0 was in use")
S.override[0] = None
connect(0, A, PK_DS4, 0x054C)
check(S.active[0] == A + "@g.exe", "it gets the profile chosen for it")
check(S.remap_maps[0]["buttons"] == {"circle": "triangle"}, "and the edited game profile is in force")
moved = K.refresh_ghosts()
check(moved == {1: 0} and S.ghost[1] is None, "the window is told where the offline pad went")
check(S.profile_key(1).startswith("slot"), "the old slot is empty again")

# ---------- the manual choice does not stick to a window change, but is applied again on the next connection ----------
S.set_game("explorer.exe")
check(S.active[0] == A, "a window change clears the manual choice in memory")
leave(0)
connect(0, A)
check(S.active[0] == A + "@g.exe", "the stored choice is applied again on the next connection")

K.refresh_ghosts()                       # the window's next pass
leave(0)
K.refresh_ghosts()
check(S.ghost[0] == A, "the pad that left is shown in its own slot")
connect(0, A)
K.refresh_ghosts()
check(S.ghost[0] is None and S.active[0] == A + "@g.exe", "the window's pass after the connection keeps the chosen profile")

# ---------- a pad whose state comes before its ident (the link is back after an outage) in a slot showing another offline pad ----------
leave(0)
K.set_active(A, "")
store.save(A, {"buttons": {"cross": "square"}, "vpad": "x360"})
K.refresh_ghosts()
slot = S.ghost.index(A)
S.use_profile(slot, A)
check(S.vpad_kind[slot] == "x360", "the offline pad's profile is in force in its slot")
state(slot, mask=BIT[rx_buttons.BUTTON_CODES["cross"]])
check(S.active[slot] == f"slot{slot}" and S.states[slot].mask == S.states[slot].raw[0], "the state does not run through the offline pad's remap")
check(S.vpad_kind[slot] is None, "nor does the virtual pad take the kind its profile asks for")
leave(slot)
store.delete(A)

# ---------- a broken file ----------
K.reset()
with open(K.path(), "w") as f:
    f.write("[1, 2")
check(isinstance(K.pads(), list), "an unreadable pads.json is ignored")
K.reset()
with open(K.path(), "w") as f:
    f.write('{"pads": {"cc:cc:cc:cc:cc:03": {"family": "x", "active": 5}, "bad": 1, "dd@x.exe": {}}}')
check([p.mac for p in K.pads() if p.mac.startswith(("cc", "bad", "dd"))] == ["cc:cc:cc:cc:cc:03"], "bad entries are dropped")
check(K.pads()[0].family == 0 and K.active("cc:cc:cc:cc:cc:03") == "", "bad values fall back to the defaults")
print("done")
