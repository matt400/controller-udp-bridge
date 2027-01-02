"""The tray menu: console mode can be switched off without a pad, and only while it is on.
    python3 tests/test_tray_console_gui.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtWidgets import QSystemTrayIcon
import rx_console, rx_qt
from chk import check, fails

QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: True)
C.cfg["tray"] = True
rx_console.ctl = ctl = rx_console.Console(rx_console.ConsoleConfig())
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
menu = win._tray_menu
off = next(a for a in menu.actions() if a.text() == "Wyłącz tryb konsoli (TV)")
for on in (False, True, False):
    ctl.on = on
    menu.aboutToShow.emit()
    check(off.isVisible() is on, f"mode {'on' if on else 'off'}: the entry is {'there' if on else 'hidden'}")
ctl.on = True
applied = []
ctl._apply = lambda on, *a, **k: applied.append(on)
off.trigger()
check(not applied and ctl._jobs.qsize() == 1, "the switch is queued: it must not block the window")
ctl._jobs.get()()
check(applied == [False], "the entry switches the mode off")
win.tray.hide()
sys.exit(1 if fails else 0)
