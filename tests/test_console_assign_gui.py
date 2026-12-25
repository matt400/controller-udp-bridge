"""Window: the Console remap has two steps - the stick / D-pad walk the pad's buttons by direction and cross picks one (step 1), then
point at what it should act as with a live preview on the pad; cross confirms, circle cancels, square = no change, triangle = disabled."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_qt, rx_qt_tv
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

check(rx_qt_tv.stick_dirs(128, 128) == set(), "a centred stick is no direction")
check(rx_qt_tv.stick_dirs(250, 128) == {"stick_right"} and rx_qt_tv.stick_dirs(0, 128) == {"stick_left"}, "left / right")
check(rx_qt_tv.stick_dirs(128, 0) == {"stick_up"} and rx_qt_tv.stick_dirs(128, 255) == {"stick_down"}, "up / down")
check(rx_qt_tv.stick_dirs(128 + 40, 128) == set(), "a small push stays a dead zone")

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
check(sh.pane == "home" and sh.home_mode == "remap", "the assignment screen")
win.part = "cross"
src = sh._src()
check(sh.step == 1 and sh.bar_text(0.0)[0] == "pick", "step 1 at the start: the bar asks which button")
check(win.ed.target_of(src) == src, "no remap at the start")
before = win.part
sh.pad_input("stick_right")
check(win.part != before, "the stick walks to another pad button")
moved = win.part
sh.pad_input("dpad_left")
check(win.part != moved, "and the D-pad walks on by direction")
win.part = "cross"
win.pad.set_selected("cross")

# step 2: point at the target, the preview shows, nothing changes until it is confirmed
sh.pad_input("cross")
check(sh.step == 2 and sh.cand == src and win.pad.assign == (src, src), "cross opens step 2 on what the button acts as now")
check(sh.bar_text(0.0)[0] == "target", "the bar is the target row")
sh.pad_input("dpad_left")
check(sh.cand not in ("", src) and win.pad.assign == (src, sh.cand), "a direction moves the candidate and the pad shows the preview")
check(win.ed.target_of(src) == src, "the profile is not touched while pointing")
sh.pad_input("circle")
check(sh.step == 1 and win.pad.assign is None and win.ed.target_of(src) == src, "circle cancels: step 1, no preview, no change")
sh.pad_input("cross"); sh.pad_input("dpad_left")
want = sh.cand
sh.pad_input("cross")
check(sh.step == 1 and win.ed.target_of(src) == want, f"cross confirms: the button acts as {want}")
sh.pad_input("cross"); sh.pad_input("triangle")
check(sh.cand == "" and sh.bar_text(0.0)[2] == "wyłączony", "triangle in step 2 picks 'disabled'")
sh.pad_input("cross")
check(win.ed.target_of(src) is None, "confirmed: the button is disabled")
sh.pad_input("cross"); sh.pad_input("square")
check(sh.cand == src, "square in step 2 = no change")
sh.pad_input("cross")
check(win.ed.target_of(src) == src, "confirmed: the remap is gone")
sh.pad_input("cross"); sh.pad_input("dpad_left"); sh.pad_input("cross")
sh.pad_input("square")
check(win.ed.target_of(src) == src, "square in step 1 takes the remap of the selected button back")
sh.pad_input("cross"); sh.pad_input("dpad_left"); sh.pad_input("cross")
win.part = "square"
sh.pad_input("cross"); sh.pad_input("dpad_right"); sh.pad_input("cross")
check(len(win.ed.prof["buttons"]) >= 2, "two remaps made")
sh.pad_input("triangle")
check(not win.ed.prof["buttons"], "triangle in step 1 restores all of them")

# the listening is the shortcut of step 2
sh.pad_input("cross")
sh.pad_input("l1")
check(sh.listen is not None and sh.bar_text(0.0)[0] == "listen", "L1 in step 2 starts the 'press the button' listening")
sh.finish_listen(None)
check(sh.listen is None and sh.step == 1 and win.pad.assign is None, "a cancelled listening ends the step too")
sh.pad_input("cross")
sh.open_tabs()
check(sh.step == 1 and win.pad.assign is None, "leaving the home screen drops a half-made choice")
check(sh.header.step == 0 or sh.header.step == 1, "the header shows the step")

# the keyboard while the shell listens for a pad button: Escape cancels, the arrows do not move the choice away
from PySide6.QtCore import Qt

sh.open_home("remap")
win.part = "cross"
sh.pad_input("cross"); sh.pad_input("l1")
QTest.keyClick(sh, Qt.Key.Key_Up)
check(sh.listen is not None and win.part == "cross", "listening: an arrow key changes nothing")
QTest.keyClick(sh, Qt.Key.Key_Escape)
check(sh.listen is None and not win.listening and sh.pane == "home", "listening: Escape cancels it and stays on the screen")

# L2 / R2 while a target is being chosen: the choice was for the pad that is left
feed(T_IDENT, 1, b"bb:bb:bb:bb:bb:0b"); S.alive[1] = True; state(1)
win.slow_tick()
sh.pad_input("cross"); sh.pad_input("triangle")
sh.pad_input("r2")
check(win.ed.slot == 1 and sh.step == 1 and win.pad.assign is None, "R2 in step 2 drops the half-made choice")
sh.pad_input("cross"); sh.pad_input("circle")
check(not win.ed.prof["buttons"], "nothing was changed on the other pad")

# the mouse: a click on the pad selects in step 1, points at the target in step 2 and is no answer to the listening
win.pad.part_clicked.emit("cross")
check(win.part == "cross" and sh.step == 1, "a click in step 1 selects the button")
sh.pad_input("cross")
win.pad.part_clicked.emit("triangle")
check(win.part == "cross" and win.pad.assign == ("cross", "triangle"), "a click in step 2 points at the target, the source stays")
sh.pad_input("cross")
check(win.ed.prof["buttons"] == {"cross": "triangle"}, f"confirmed: the chosen button got it: {win.ed.prof['buttons']}")
win.ed.clear_button("cross"); win.on_edit()
S.alive[win.ed.slot] = True
sh.start_listen()
win.pad.part_clicked.emit("square")
check(sh.listen is not None and win.part == "cross", "a click while listening changes nothing")
sh.finish_listen(None)

# more remaps than fit beside the pad: the rest is counted, the one in focus stays on the list
rows = [("#fff", str(k), k == 8) for k in range(9)]
shown, hidden = sh.changes.fitting(rows, 6)
check(len(shown) == 5 and hidden == 4 and shown[-1][2], "nine remaps in six places: four rows, the focused one, then '+4'")
check(sh.changes.fitting(rows[:6], 6) == (rows[:6], 0), "six fit: all of them are listed")
sys.exit(1 if fails else 0)
