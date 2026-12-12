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
from chk import check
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
