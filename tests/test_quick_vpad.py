"""Receiver: the quick virtual pad switch - Xbox / PlayStation / like the physical pad, one action away.

  - S.quick_vpad saves the choice into the profile in use and the slot's virtual pad kind follows at once
  - a pad profile loses the entry for "like the pad"; a game profile keeps an explicit "auto" that beats the pad profile's kind
  - PS + D-pad up / down is that switch while the touchpad is not the mouse (it stays the mouse sensitivity while it is)
  - the master can reserve it; the editor of a window that was open on the profile follows the change
    python3 tests/test_quick_vpad.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_buttons as B, rx_editor, rx_master, rx_mouse as M, rx_settings, rx_timers
from fakeclock import FakeClock
from proto import T_IDENT
from chk import check

feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0e"); state(0)
base = S.profile_key(0)
check(base == "aa:aa:aa:aa:aa:0e", "the pad has its identity")

# ---------- the model ----------
ok, _msg = S.quick_vpad(0, "x360")
check(ok and S.vpad_kind[0] == "x360", "Xbox: the slot asks for an Xbox 360 pad at once")
check(store.in_file(base) and store.get_saved(base)["vpad"] == "x360", "and the profile is saved")
check(S.quick_vpad(0, "ds5")[0] and S.vpad_kind[0] == "ds5", "PlayStation: a DualSense whatever pad is held")
check(S.quick_vpad(0, "auto")[0] and S.vpad_kind[0] is None, "like the pad: the slot follows the physical pad again")
check("vpad" not in store.get(base), "a pad profile has no entry for it (and an empty profile is not kept in the file)")

S.quick_vpad(0, "x360")
store.save(base + "@g.exe", {})
S.set_game("g.exe")
check(S.active[0] == base + "@g.exe" and S.vpad_kind[0] == "x360", "a game profile without its own value inherits the kind")
S.quick_vpad(0, "auto")
check(store.get(base + "@g.exe")["vpad"] == "auto" and S.vpad_kind[0] is None, "the game profile follows the pad on its own entry")
S.set_game("explorer.exe")
check(S.vpad_kind[0] == "x360", "outside the game the pad profile's kind is back")
S.quick_vpad(0, "auto")

# ---------- the editor follows a change made behind its back ----------
ed = rx_editor.Editor(0)
check(ed.quick_vpad() == "auto", "the editor starts on the pad profile: like the pad")
S.quick_vpad(0, "x360")
check(ed.sync() and ed.quick_vpad() == "x360", "an unedited editor picks up the change of the shortcut")
ed.set_button("cross", "circle"); ed.apply()
S.quick_vpad(0, "auto")
check(not store.get_saved(base)["buttons"] and store.get(base)["buttons"] == {"cross": "circle"},
      "the switch saves the kind only: an unsaved remap stays live and unsaved")
check(ed.sync() and ed.quick_vpad() == "auto" and ed.prof["buttons"] == {"cross": "circle"} and ed.modified(),
      "an editor with unsaved edits takes over the kind and keeps the edits")
S.quick_vpad(0, "x360")
ed.apply()
check(S.vpad_kind[0] == "x360" and store.get(base)["vpad"] == "x360", "an edit applied before the next refresh does not undo the switch")
S.quick_vpad(0, "auto"); ed.sync()
ed.revert(); ed.apply()
check(ed.quick_vpad() == "auto" and not ed.prof["buttons"], "reverting goes back to the stored profile")
S.quick_vpad(0, "x360")
check(ed.sync() and ed.quick_vpad() == "x360", "and the editor follows the shortcut again")
S.quick_vpad(0, "auto"); ed.sync()
ed.set_vpad_kind("x360"); ed.apply()                # an unsaved kind: the saved profile has none, so the switch does not change it
S.quick_vpad(0, "auto")
check(ed.sync() and ed.quick_vpad() == "auto", "the shortcut takes back an unsaved kind: the editor follows")
ed.set_button("cross", "circle"); ed.apply()
check(S.vpad_kind[0] is None, "...and its next edit does not bring that kind back")
ed.revert(); ed.apply()
write, B.write_json = B.write_json, lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
saved_ok, _msg = S.quick_vpad(0, "x360")
B.write_json = write
check(not saved_ok and ed.sync() and ed.quick_vpad() == "x360" and ed.modified(), "a failed write: the editor shows the kind in use, as unsaved")
ed.revert(); ed.apply()
check(S.vpad_kind[0] is None, "reverting that goes back to the pad's kind")
ed.set_vpad_kind("auto")
check("vpad" not in ed.prof, "in a pad profile 'auto' is no entry")
ed.new_game("h.exe", copy_current=False)
ed.set_vpad_kind("auto")
check(ed.prof["vpad"] == "auto" and ed.quick_vpad() == "auto", "in a game profile it is an explicit entry")
ed.set_vpad_kind(None)
check("vpad" not in ed.prof, "and None means inherit")
check(all(B.normalize_profile({"vpad": k})["vpad"] == k for k in ("auto", "ds5", "ds4", "x360")), "all of them survive remap.json")
S.set_game(None); S.reload_profile(0)

# ---------- the pad shortcut ----------
clock = FakeClock(); clock.install(rx_timers)
PS = BIT[316]
S.override[0] = None; S.reload_profile(0)
S.mouse_mode[0] = False
state(0); state(0, mask=PS); state(0, mask=PS, hat=(0, -1)); clock.advance(0.05)
check(S.vpad_kind[0] == "x360" and S.states[0].hy == 0, "PS + up (touchpad mouse off): Xbox 360, the D-pad does not reach the game")
state(0, mask=PS, hat=(0, 0)); state(0, mask=PS, hat=(0, 1)); clock.advance(0.05)
check(S.vpad_kind[0] is None, "PS + down: like the pad again")
sens = M.sens[0]
state(0, mask=PS, hat=(0, 0)); state(0, mask=PS, hat=(0, -1)); clock.advance(0.05)
check(S.vpad_kind[0] == "x360" and M.sens[0] == sens, "up again: Xbox, the mouse sensitivity is left alone")
S.mouse_mode[0] = True
state(0, mask=PS, hat=(0, 0)); state(0, mask=PS, hat=(0, 1)); clock.advance(0.05)
check(S.vpad_kind[0] == "x360", "touchpad mouse on: down is the sensitivity, the kind stays")
check(M.sens[0] < sens, "...and the sensitivity went down")
state(0, mask=PS, hat=(0, 0)); state(0, mask=PS, hat=(0, -1)); clock.advance(0.05)
check(M.sens[0] >= sens - 1e-6, "touchpad mouse on: up is the sensitivity too")
kinds, real_pulse = [], F.pulse
F.pulse = lambda i, kind, force=False: kinds.append(kind)
M.sens[0] = H.SENS_MAX
H._sens(0, H.SENS_STEP)
M.sens[0], F.pulse = sens, real_pulse
check(kinds == ["up"], f"up at the end of the range still feels like up: {kinds}")
state(0, mask=0)

# ---------- the master can reserve it ----------
check("vpad" in rx_settings.MASTER_FEATURES and "vpad" not in rx_master.KEY_FEATURES, "a master feature that needs no key (like the profile switch)")
from dataclasses import replace
S.mouse_mode[0] = False
S.quick_vpad(0, "auto")
rx_settings.apply(replace(rx_settings.cur, master=replace(rx_settings.cur.master, pad="cc:cc:cc:cc:cc:09", only_master=("vpad",),
                                                          when_absent="nobody")))
S.mouse_mode[0] = False                            # a settings change hands the mouse to the master again (mouse_follows_master)
state(0, mask=PS); state(0, mask=PS, hat=(0, -1)); clock.advance(0.05)
check(S.vpad_kind[0] is None, "reserved for another pad: this pad's shortcut does nothing")
state(0, mask=0)
rx_settings.apply(replace(rx_settings.cur, master=replace(rx_settings.cur.master, pad="", only_master=())))
S.mouse_mode[0] = False
state(0, mask=PS); state(0, mask=PS, hat=(0, -1)); clock.advance(0.05)
check(S.vpad_kind[0] == "x360", "no longer reserved: the same shortcut works")
print("done")
