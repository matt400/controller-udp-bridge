import sys, os, time, json
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_i18n; rx_i18n.set_lang("en")              # assertions on the English window texts
import rx_editor, rx_profiles as P, rx_status as ST
from proto import T_CMD

from chk import ok
base = S.profile_key(0)
ed = rx_editor.Editor(0)
assert ed.key == base and not ed.modified() and ed.status()[0] == "ok"

# ---------- buttons, sticks, gyro: changes, and default values disappear ----------
ed.set_button("cross", "circle"); ed.set_button("l3", None)
assert ed.prof["buttons"] == {"cross": "circle", "l3": None} and ed.target_of("cross") == "circle" and ed.target_of("l3") is None
ed.set_button("cross", "cross"); assert "cross" not in ed.prof["buttons"] and ed.target_of("cross") == "cross"
ed.set_stick("right", src="left", inv_x=True); assert ed.prof["sticks"]["right"]["src"] == "left"
ed.set_stick("right", src="right", inv_x=False); assert ed.prof["sticks"] == {}
ed.set_tuning("left", dz=0.12, curve=1.5); ed.set_tuning("r2", dz=30)
assert ed.tuning("left") == {"dz": 0.12, "outer": 1.0, "curve": 1.5, "anti": 0.0} and ed.tuning("r2") == {"dz": 30, "max": 255}
ed.set_tuning("r2", dz=0); assert "r2" not in ed.prof["tuning"]
ed.set_gyro(mode="stick", hold="l2", sens=1.75); assert ed.gyro()["hold"] == "l2"
ed.set_gyro(mode="off", hold="always", sens=1.0); assert ed.prof["gyro"] == {}
ed.set_gyro(mode="mouse")
texts = [t for t, _ in ed.changes()]
assert texts == ["L3 (stick press) → disabled", "Left stick response: deadzone 12%, curve 1.50", "Gyro: mouse, always, sensitivity 1×"], texts
for _, undo in ed.changes()[:2]: undo()
assert [t for t, _ in ed.changes()] == ["Gyro: mouse, always, sensitivity 1×"]
ed.reset_all(); assert ed.changes() == []
ok("editor: button / stick / trigger / gyro changes, defaults disappear, change list and undo")

# ---------- the pad card counts what the editor lists ----------
for edit in (lambda: ed.set_stick_target("left", "right"), lambda: ed.set_stick_target("right", "left"),
             lambda: ed.set_stick("left", inv_x=True), lambda: ed.set_gyro(sens=2.0), lambda: ed.set_gyro(mode="mouse")):
    edit(); ed.apply(False)
    assert S.profile_changes(0) == len(ed.changes()) == sum(ed.change_counts().values()), (S.profile_changes(0), ed.changes())
ed.reset_all(); ed.apply(False); assert S.profile_changes(0) == 0
ok("the number of changes on the pad card = the editor's list (sticks per physical stick, a gyro that is off = none)")

# ---------- status, live apply, save, revert ----------
ed.set_button("cross", "circle")
assert ed.modified() and ed.status()[0] == "warn" and "not saved" in ed.status()[1]
assert ed.apply(False) == (True, "Applied (not saved)") and S.remap_maps[0]["buttons"] == {"cross": "circle"}
assert not store.in_file(base) and ed.status()[0] == "warn"
okk, msg = ed.apply(True); assert okk and "Saved" in msg and store.in_file(base)
assert json.load(open(C.REMAP_PATH))["profiles"][base]["buttons"] == {"cross": "circle"}
assert not ed.modified() and ed.status() == ("ok", "✓ Matches saved profile")
ed.set_button("square", "triangle"); ed.apply(False); ed.revert()
assert ed.prof["buttons"] == {"cross": "circle"} and not ed.modified()
ed.apply(False); assert S.remap_maps[0]["buttons"] == {"cross": "circle"}
ed.revert(); ed.set_button("square", "triangle")
assert ed.modified(), "a change made after a revert is an unsaved change again"
ed.sync(); assert ed.target_of("square") == "triangle", "the window's periodic refresh keeps unsaved changes"
store.save(base, {"buttons": {"cross": "square"}})                    # the pad shortcut saved the profile meanwhile
assert ed.sync() is False and ed.target_of("square") == "triangle", "also when the saved profile changed behind the window's back"
ed.revert(); assert ed.prof["buttons"] == {"cross": "square"}, "revert: to what is saved now"
store.save(base, {"buttons": {"cross": "circle"}})
assert ed.sync() is True and ed.prof["buttons"] == {"cross": "circle"}, "an unedited profile follows the saved one"
ed.apply(False)
ok("editor: status, live apply, save to file, revert")

# ---------- game profiles ----------
assert ed.new_game("nonsense name with / slash")[0] is False
okk, msg = ed.new_game("EldenRing"); key = base + "@eldenring.exe"
assert okk and ed.key == key and "save it" in msg and store.has(key) and not store.in_file(key)
assert ed.prof["buttons"] == {"cross": "circle"}, "copy of the current settings"
assert ed.status()[0] == "warn" and "not saved" in ed.status()[1]
assert S.active[0] == key, "the chosen profile acts on the pad at once"
ed.set_gyro(mode="stick"); ed.apply(True); assert store.in_file(key) and ed.status()[0] == "ok"
ed.select(base); ed.new_game("eldenring")
assert "already exists" in ed.new_game("eldenring")[1], "and the message does not claim it was created"
assert ed.key == key and ed.gyro()["mode"] == "stick", "a game that has a profile: it is opened, not overwritten"
okk, _ = ed.new_game("doom.exe", copy_current=False); assert okk and ed.prof["buttons"] == {}
assert ed.status() == ("warn", "● Game profile not saved yet"), "an empty game profile has to be saved too"
assert [n for _, n, _ in ed.profiles()] == ["Default", "doom.exe", "eldenring.exe"]
assert [u for _, _, u in ed.profiles()] == [False, True, False]
ed.select(base); assert ed.key == base and ed.prof["buttons"] == {"cross": "circle"} and S.active[0] == base
assert ed.info().startswith("In use right now.")
S.set_game("eldenring.exe")                                           # the game in the foreground takes over the profile
assert S.active[0] == key and ed.info().startswith("Used when no game profile matches") and "eldenring.exe" in ed.info()
ed.select(key); assert ed.info().startswith("In use right now.")
S.set_game(None); assert S.active[0] == base, "a window change clears the manual profile choice"
assert ed.info().startswith("Used automatically while eldenring.exe is the active window"), ed.info()
C.GAME_PROFILES = False
assert ed.info().startswith("Used only when chosen by hand"), ed.info()
C.GAME_PROFILES = True
P.use(0, key)
path_, store.path = store.path, os.path.join(store.path, "x", "remap.json")
assert P.delete(0, key)[0] is False and store.has(key) and S.active[0] == key, "a failed delete keeps the profile and the manual choice"
store.path = path_
assert ed.delete_current() == (True, "Profile deleted") and not store.has(key) and ed.key == base
assert S.override[0] != key and S.active[0] == base, "the deleted profile is not kept as the manual choice"
assert ed.delete_current()[0] is False, "the pad profile is not removed"
ed.select("doom.exe"); assert ed.key == base, "non-existent key -> the profile in use"
ok("editor: new game profile (copy / empty), list, choice, removal")

# ---------- pad key change (the id arrived) ----------
ed.set_button("square", "triangle")
S.pad_id[0] = "aa:bb:cc:dd:ee:01"
assert ed.sync() is True and ed.base == "aa:bb:cc:dd:ee:01" and ed.key == "aa:bb:cc:dd:ee:01" and ed.prof["buttons"] == {}
assert ed.sync() is False
S.pad_id[0] = None
ok("editor: pad key change after the id arrives")

# ---------- rx_profiles ----------
assert P.game_key(0, "  Doom ") == S.profile_key(0) + "@doom.exe" and P.game_key(0, "a/b") is None and P.game_key(0, "") is None
assert P.game_key(0, "doom.exe/../x.exe") is None and P.game_key(0, "doom.exe@x.exe") is None, "the whole name has to be a file name"
S.alive[0] = False; assert P.power_off(0) is False
S.alive[0] = True; sent.clear(); assert P.power_off(0) is True and sum(1 for x in sent if x[0] == T_CMD) == 3
key_, C.KEY = C.KEY, b""; sent.clear()
assert P.power_off(0) is False and not sent, "without an HMAC key the sender would refuse it: not sent"
C.KEY = key_
state(0, mask=BIT[304], batt=50); lv = P.live(0)
assert lv["pressed"] == ["cross"] and lv["connected"] and lv["active"] == S.active[0]
P.apply(0, base, {"buttons": {"cross": "circle"}}); lv = P.live(0)
assert lv["pressed"] == ["cross"] and lv["pressed_out"] == ["circle"], "what is pressed and what the game sees"
ok("rx_profiles: keys, game names, power, live state")

# ---------- rx_status ----------
now = time.monotonic(); S.alive[0] = True; S.alive[1] = False
S.info[0] = (1.2, 540, 500, now); S.link_loss = 0.0; S.pps[0] = 250.0
assert ST.link_text(0, now) == "ping 1.2 ms  ·  pad 540 Hz  ·  loss 0.0%  ·  250 pkt/s"
assert ST.link_text(0, now) == "ping 1.2 ms  ·  pad 540 Hz  ·  loss 0.0%  ·  250 pkt/s" and ST.link_level(0, now) == "ok"
assert ST.ping_text(0, now) == "ping 1.2 ms" and ST.ping_text(1, now) == "—"
assert ST.link_text(1, now) == ""
for ping, level in ((5.0, "ok"), (5.1, "warn"), (20.0, "warn"), (20.1, "bad")):
    S.info[0] = (ping, 540, 500, now); assert ST.link_level(0, now) == level, (ping, level)
S.info[0] = (1.2, 540, 500, now - 2.9); assert "ping" in ST.link_text(0, now)
S.info[0] = (25.0, 540, 500, now - 3.1); assert ST.link_level(0, now) == "ok" and "ping" not in ST.link_text(0, now)
for loss, level in ((1.0, "ok"), (1.1, "warn"), (5.0, "warn"), (5.1, "bad")):
    S.link_loss = loss; assert ST.link_level(0, now) == level, (loss, level)
S.link_loss = None
assert "loss" not in ST.link_text(0, now)
assert [ST.battery_level(*a) for a in ((10, True, 15), (15, False, 15), (16, False, 15), (30, False, 15), (31, False, 15))] \
    == ["charge", "bad", "warn", "warn", "ok"]
S.batt_info[0] = (15, 0); assert ST.is_low(0, 15)
S.batt_info[0] = (16, 0); assert not ST.is_low(0, 15)
S.batt_info[0] = (10, 1); assert not ST.is_low(0, 15)           # it loads
S.batt_info[0] = (255, 0); assert not ST.is_low(0, 255)         # unknown, whatever the threshold
S.alive[1] = False; S.batt_info[1] = (5, 0); assert not ST.is_low(1, 15)
ok("rx_status: link lines, levels, battery")
