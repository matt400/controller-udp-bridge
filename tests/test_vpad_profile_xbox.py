"""Receiver: a profile can make the virtual pad an Xbox 360 pad, for games that read only XInput pads (A Way Out).

A virtual DualSense has no XInput, so such a game only sees it through Steam Input, which builds its own Xbox pad - and the
receiver's remap is then at Steam's mercy. With "vpad": "x360" in the game's profile the slot is re-plugged as an Xbox 360
pad when the game comes to the front, kept while the player alt-tabs to the desktop, and given back when the game exits or
another game comes up.
"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_buttons as B, rx_editor, rx_games, rx_vpad
from proto import T_IDENT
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
ed.set_xbox_pad(True)
check([t for t, _ in ed.changes()] == ["Wirtualny pad: Xbox 360"], "it is listed as a change")
ed.apply(True)
key = S.profile_key(0) + "@awayout.exe"
ed.select(S.profile_key(0))                     # the editor back on the pad profile, as the window has it out of the game
S.set_game("explorer.exe")
check(wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "outside the game: still the DualSense")

S.set_game("awayout.exe")
check(S.active[0] == key and wait_for(lambda: rx_vpad.kinds[0] == "x360"), "the game in front: re-plugged as an Xbox 360 pad")
state(0, sticks=(220, 60, 128, 128))
check(wait_for(lambda: S.plugged[0] and pads[-1].reports), "the Xbox pad gets reports")

S.set_game("explorer.exe")                      # alt-tab to the desktop
check(S.active[0] != key and rx_vpad.kinds[0] == "x360" and S.vpad_x360[0], "alt-tab to the desktop keeps the Xbox pad")
rx_games.release_closed()                       # the game still runs (the stub's process list fails: unknown = kept)
check(S.vpad_x360[0], "a game that may still run keeps it")
S.release_vpad(lambda exe: True)
check(S.vpad_x360[0], "a running game keeps it")
S.release_vpad(lambda exe: exe != "awayout.exe")
check(not S.vpad_x360[0] and wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "the game exited: back to the DualSense")

S.set_game("awayout.exe")
check(wait_for(lambda: rx_vpad.kinds[0] == "x360"), "the game again: Xbox")
S.set_game("eldenring.exe")                     # another game, without the option
check(not S.vpad_x360[0] and wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "another game comes to the front: its own pad kind")

# ---------- a pad profile with the option: always Xbox, its game profiles too ----------
ed.select(S.profile_key(0))
ed.set_xbox_pad(True)
ed.apply(True)
check(wait_for(lambda: rx_vpad.kinds[0] == "x360"), "a pad profile with the option: Xbox")
S.set_game("awayout.exe")
ed.select(key); ed.set_xbox_pad(False); ed.apply(True)
check(S.vpad_x360[0], "a game profile without the option inherits it from the pad profile")
ed.select(S.profile_key(0)); ed.set_xbox_pad(False); ed.apply(True)
S.set_game("explorer.exe"); S.set_game("eldenring.exe")
check(not S.vpad_x360[0] and wait_for(lambda: rx_vpad.kinds[0] == "ds5"), "the option off everywhere: the DualSense")
S.stop.set(); S.slots_touched()
