"""Window: leaving the Test view from the pad in the Console layout also leaves the Console shell's Test screen
(L1 + R1 held, and Options + Create), so the pad controls the window again."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_qt
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); win.activateWindow(); pump(150)
win.set_ui_mode("console"); win.activateWindow(); pump(200)


def enter_test() -> None:
    win.cshell.open_home("test"); pump(60)
    check(win.view == "test" and win.cshell.home_mode == "test", "the Test screen is open")


enter_test()
for t in (100.0, 100.8, 101.6):
    win._exit_hold(t, True)
check(win.view != "test", "L1 + R1 held 1.5 s leaves the Test view")
check(win.cshell.home_mode == "remap", "the Console shell leaves its Test screen too")

enter_test()
win._test_escaped()
check(win.view != "test" and win.cshell.home_mode == "remap", "Options + Create leaves the Console shell's Test screen too")

from PySide6.QtCore import Qt

S.alive[0] = False
enter_test()
QTest.keyClick(win.cshell, Qt.Key.Key_Escape)
check(win.view != "test" and win.cshell.home_mode == "remap", "no pad to hold the buttons: Escape leaves the Test screen")
enter_test()
QTest.mouseClick(win.cshell.bar, Qt.MouseButton.LeftButton)
check(win.view != "test" and win.cshell.home_mode == "remap", "... and so does a click on the bar")
sys.exit(1 if fails else 0)
