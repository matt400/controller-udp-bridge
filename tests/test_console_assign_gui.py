"""Window: on the Console layout's assignment row D-pad left / right is the ‹ › (what the focused input acts as, then "disabled",
then round again) and the left stick walks the pad's parts; the row says so."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_buttons as B, rx_console, rx_qt, rx_qt_tv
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
sh.pad_input("dpad_down"); sh.pad_input("dpad_up")
win.part = "cross"
src = sh._src()
check(win.ed.target_of(src) == src, "no remap at the start")
sh.pad_input("dpad_right")
nxt = B.INPUTS[(B.INPUTS.index(src) + 1) % len(B.INPUTS)]
check(win.ed.target_of(src) == nxt, f"D-pad right: the next input ({nxt})")
sh.pad_input("dpad_left"); sh.pad_input("dpad_left")
check(win.ed.target_of(src) is None, "D-pad left goes back past the start, to 'disabled'")
for _i in range(len(B.INPUTS) + 1):
    sh.pad_input("dpad_right")
    if win.ed.target_of(src) is None:
        break
check(win.ed.target_of(src) is None, "the round passes through 'disabled'")
sh.pad_input("dpad_right")
check(win.ed.target_of(src) == B.INPUTS[0], "and starts over")
before = win.part
sh.pad_input("stick_right")
check(win.part != before, "the stick walks to another pad button")
mode, a, b, ring = sh.bar_text(0.0)
check(mode == "remap", "the bar is the assignment row")
