"""Window: Settings built anew in the other form (page / own window) while something still waits for the old one.

Switching full screen and opening Settings again deletes the old form. The end of the console mode test and a late list of
audio outputs must not touch the deleted form, and the restart after restoring a backup must still come.
    python3 tests/test_settings_replaced_gui.py receiver"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from shiboken6 import isValid
import rx_audio, rx_backup, rx_console, rx_qt, rx_qt_console_safety
from rx_console import Console, ConsoleConfig
from chk import check, fails, qwait_for

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
rx_console.ctl.test = lambda cfg: None
rx_console.TEST_S = -4.8                       # the button comes back TEST_S + 5 = 0.2 s after the click
errors = []
sys.excepthook = lambda *e: errors.append(e[1])
threading.excepthook = lambda a: errors.append(a.exc_value)

win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.show()
QTest.qWait(40)


def replaced(dlg):
    """Open Settings in the other form; whether the old one is really gone."""
    win.set_fullscreen(not win.fullscreen())
    win.open_settings()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return not isValid(dlg)


# ---------- the console mode test ----------
win.open_settings()
dlg = win.settings_dlg
dlg._test()
check(not dlg.test_btn.isEnabled(), "the button waits for the end of the test")
check(qwait_for(dlg.test_btn.isEnabled), "and comes back")
dlg._test()
check(replaced(dlg), "the old form is deleted during the test")
QTest.qWait(350)
check(not errors, f"the end of the test does not touch it: {errors}")

# ---------- a late list of audio outputs ----------
gate, done = threading.Event(), threading.Event()


def slow_outputs():
    gate.wait(5)
    return [("1", "Speakers")]


rx_audio.list_outputs = slow_outputs
dlg = win.settings_dlg
dlg.refresh_async()
worker = next(t for t in threading.enumerate() if t.name == "audio outputs")
check(replaced(dlg), "the old form is deleted while the outputs are listed")
gate.set()
worker.join(5)
check(not errors, f"the listing thread ends quietly: {errors}")

# ---------- a restored backup ----------
restarts = []
win.restart = lambda *a, **k: restarts.append(1)
rx_qt_console_safety.RESTORE_RESTART_MS = 200
rx_backup.restore = lambda *a: (True, "restored")
old = win.settings_dlg
win.settings_dlg = None
old.deleteLater()
win._warming = None
win.open_settings()                             # a form wired to the restart above
dlg = win.settings_dlg
dlg._restore("x")
check(not replaced(dlg), "the form that waits for the restart is kept")
check(qwait_for(lambda: restarts), "the receiver restarts although Settings was opened again")
check(not errors, f"no errors: {errors}")
print("SETTINGS REPLACED", "OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
