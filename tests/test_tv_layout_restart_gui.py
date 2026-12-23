"""Window: the layout borrowed by the console mode (the TV) is given back also after a restart - when the mode ends if it was
restored, at once if it ended while the receiver was not running.
    python3 tests/test_tv_layout_restart_gui.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
import rx_console, rx_qt
from chk import check, fails

C.cfg["tray"] = False
C.KEY = b"layout"                                   # without a key the Console layout is switched off
INI = os.path.join(TMP, "ui.ini")


def window():
    win = rx_qt.create_window(INI)
    win.show()
    QTest.qWait(30)
    return win


def end(win):
    win.save_settings()
    win.slow_timer.stop()
    win.hide()


win = window()
win.console_mode_changed(True)
check(win.ui_mode == "console", "the TV is on: the Console layout")
end(win)

os.environ[rx_console.RESTART_ENV] = "1"           # the receiver restarted with the mode on (the worker has not switched yet)
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
win = window()
check(win.ui_mode == "console", "after the restart: still the Console layout")
win.console_mode_changed(True)
win.console_mode_changed(False)
check(win.ui_mode == "pc", "the TV is off: back to the PC layout")

win.console_mode_changed(True)
end(win)
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())       # a fresh start, the mode off
win = window()
check(win.ui_mode == "pc", "the mode ended without the window: the PC layout at the start")
win.set_ui_mode("console")
end(win)
win = window()
check(win.ui_mode == "console", "a layout chosen by hand is kept")
end(win)
sys.exit(1 if fails else 0)
