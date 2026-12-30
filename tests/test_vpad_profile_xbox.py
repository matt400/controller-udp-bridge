"""Receiver: a profile can make the virtual pad an Xbox 360 pad, for games that read only XInput pads (A Way Out).

A virtual DualSense has no XInput, so such a game only sees it through Steam Input, which builds its own Xbox pad - and the
receiver's remap is then at Steam's mercy. With "vpad": "x360" in the game's profile the slot is re-plugged as an Xbox 360
pad when the game comes to the front, kept while the player alt-tabs to the desktop, and given back when the game exits or
another game comes up.
"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_buttons as B, rx_editor, rx_games, rx_vpad, rx_hm_state
from proto import T_BYE, T_IDENT
from proto import PK_DS4, PK_DUALSENSE, PK_XBOX
from chk import check, wait_for

# ---------- the profile field ----------
check(B.normalize_profile({"vpad": "x360"})["vpad"] == "x360", "the Xbox pad survives normalising (remap.json)")
check("vpad" not in B.normalize_profile({"vpad": "nonsense"}), "an unknown value is dropped")
check(B.profile_size(B.normalize_profile({"vpad": "x360"})) == 1, "and counts as a change")

# ---------- the virtual pad follows the profile in use ----------
pads = []


class Pad(FakePad):
    def __init__(self, *a):
        super().__init__(*a)
        pads.append(self)


fake_hm(Pad)
rx_vpad.init()
threading.Thread(target=rx_vpad.slot_thread, args=(0,), daemon=True).start()
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0d"); state(0)
check(wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "a DualSense first")

ed = rx_editor.Editor(0)
check(ed.new_game("awayout.exe", copy_current=False)[0], "a profile for the game")
ed.set_vpad_kind("x360")
check([t for t, _ in ed.changes()] == ["Wirtualny pad: {kind}".format(kind="Xbox 360")], "it is listed as a change")
ed.apply(True)
key = S.profile_key(0) + "@awayout.exe"
ed.select(S.profile_key(0))                     # the editor back on the pad profile, as the window has it out of the game
S.set_game("explorer.exe")
check(wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "outside the game: still the DualSense")

S.set_game("awayout.exe")
check(S.active[0] == key and wait_for(lambda: rx_vpad.kinds[0] == "x360"), "the game in front: re-plugged as an Xbox 360 pad")
state(0, sticks=(220, 60, 128, 128))
check(wait_for(lambda: pads[-1].reports and abs(rx_hm_state.STATE.unpack_from(pads[-1].reports[-1])[0] - rx_hm_state.STICK[220]) < 1e-6),
      "the Xbox pad gets the pad's state")

S.set_game("explorer.exe")                      # alt-tab to the desktop
check(S.active[0] != key and rx_vpad.kinds[0] == "x360" and bool(S.vpad_kind[0]), "alt-tab to the desktop keeps the Xbox pad")
rx_games.release_closed()                       # the game still runs (the stub's process list fails: unknown = kept)
check(bool(S.vpad_kind[0]), "a game that may still run keeps it")
S.release_vpad(lambda exe: True)
check(bool(S.vpad_kind[0]), "a running game keeps it")
time.sleep(0.05)                                # the slot thread is idle again: only the release itself may wake it
S.release_vpad(lambda exe: exe != "awayout.exe")
check(not bool(S.vpad_kind[0]) and wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "the game exited: back to the DualSense")

S.set_game("awayout.exe")
check(wait_for(lambda: rx_vpad.kinds[0] == "x360"), "the game again: Xbox")
S.set_game("eldenring.exe")                     # another game, without the option
check(not bool(S.vpad_kind[0]) and wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "another game comes to the front: its own pad kind")

# ---------- a pad profile with the option: always Xbox, its game profiles too ----------
ed.select(S.profile_key(0))
ed.set_vpad_kind("x360")
ed.apply(True)
check(wait_for(lambda: rx_vpad.kinds[0] == "x360"), "a pad profile with the option: Xbox")
S.set_game("explorer.exe")
ed.set_vpad_kind(None); ed.apply(True)
check(S.vpad_kind[0] is None, "taken out of the pad profile on the desktop: gone at once (only a game's kind is kept over an alt-tab)")
ed.set_vpad_kind("x360"); ed.apply(True)
S.set_game("awayout.exe")
ed.select(key); ed.set_vpad_kind(None); ed.apply(True)
check(bool(S.vpad_kind[0]), "a game profile without the option inherits it from the pad profile")
ed.select(S.profile_key(0)); ed.set_vpad_kind(None); ed.apply(True)
S.set_game("explorer.exe"); S.set_game("eldenring.exe")
check(not bool(S.vpad_kind[0]) and wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "the option off everywhere: the DualSense")

# ---------- a profile can fix any kind, not only Xbox ----------
check(all(B.normalize_profile({"vpad": k})["vpad"] == k for k in ("ds5", "ds4", "x360")), "the three kinds survive normalising")
check(rx_vpad.PROFILE_FAMILY == {"ds5": PK_DUALSENSE, "ds4": PK_DS4, "x360": PK_XBOX}, "each kind has its pad family")
S.pad_kind[0] = (PK_XBOX, 0)
check(rx_vpad.virtual_family(0) == PK_XBOX, "no option: the virtual pad mirrors the physical Xbox pad")
for kind, fam in (("ds5", PK_DUALSENSE), ("ds4", PK_DS4)):
    S.vpad_kind[0] = kind
    check(rx_vpad.virtual_family(0) == fam, f"the profile asks for {kind}: that family whatever pad is held")
S.vpad_kind[0] = None

# ---------- the profile of a game that does not run, opened in the receiver's window ----------
S.pad_kind[0] = None
rx_vpad.last_family[0] = PK_DUALSENSE
W.running_exes = lambda: {"python.exe", "explorer.exe"}


def poll(exe):
    FG[0] = exe
    rx_games._procs[:] = [0.0, None]
    rx_games.poll_once()


ed.select(key); ed.set_vpad_kind("x360"); ed.apply(True); ed.select(S.profile_key(0))
poll("python.exe")
S.vpad_kind[0], S.vpad_game[0] = None, None
ed.select(key); poll("python.exe")
check(S.vpad_kind[0] == "x360", "the profile chosen in the window is tried on the pad, its game need not run")
ed.select(S.profile_key(0)); poll("python.exe")
check(S.vpad_kind[0] is None, "back on the pad profile: the virtual pad follows the pad again")
ed.select(key); poll("explorer.exe")
check(S.vpad_kind[0] is None, "the same after a switch to the desktop")

# ---------- the placeholder left by a pad whose profile asks for an Xbox pad ----------
ed.select(S.profile_key(0)); ed.set_vpad_kind("x360"); ed.apply(True)
check(wait_for(lambda: rx_vpad.kinds[0] == "x360"), "the pad profile asks for Xbox")
threading.Thread(target=rx_vpad.slot_thread, args=(1,), daemon=True).start()
feed(T_IDENT, 1, b"aa:aa:aa:aa:aa:0e"); state(1)
check(wait_for(lambda: S.plugged[1]), "a second pad")
made = len(pads)
feed(T_BYE, 0); time.sleep(0.2)
rx_known.refresh_ghosts(); time.sleep(0.2)
S.ignore_until[0] = 0.0
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0d"); state(0); time.sleep(0.2)
check(len(pads) == made and rx_vpad.kinds[0] == "x360" and S.vpad_kind[0] == "x360",
      f"player 1 leaves and comes back: its virtual pad is never re-plugged behind player 2 ({len(pads) - made} new)")
S.stop.set(); S.slots_touched()
