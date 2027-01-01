"""Receiver window: the saved console-mode sounds survive a save made before the device list has arrived.

The list is read in a thread (a TV waking up takes seconds); until then the lists were empty and Save cleared the devices.
    python3 tests/test_audio_devices_gui.py receiver"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid
from chk import check, fails, qwait_for

app = QApplication([])
import rx_audio, rx_console
from rx_qt_console import ConsoleSettings

arrived = threading.Event()
def slow_list():
    arrived.wait(5)
    return [("1", "TV (HDMI)"), ("2", "Speakers"), ("3", "Headphones")]
rx_audio.list_outputs = slow_list
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig(off_sound="TV (HDMI)", startup_sound="Old amplifier"))

for embedded in (False, True):
    arrived.clear()
    dlg = ConsoleSettings(embedded=embedded)
    dlg.reload()
    cfg = dlg.collect()
    check((cfg.off_sound, cfg.startup_sound) == ("TV (HDMI)", "Old amplifier"), f"embedded={embedded}: a quick save keeps both devices")
    off = dlg.scenes["off"].sound                       # the user already changed one while the list was on its way
    off.setCurrentIndex(off.findData("keep")); off.activated.emit(off.currentIndex())
    arrived.set()
    check(qwait_for(lambda c=off: c.findData("Headphones") >= 0), "the list arrives")
    cfg = dlg.collect()
    check((cfg.off_sound, cfg.startup_sound) == ("keep", "Old amplifier"), "it keeps the choice made meanwhile and the absent device")
    refresh = dlg.sender_cfg.timer
    check(refresh.isActive(), "the Sender page refreshes on a timer")
    dlg.deleteLater()                         # loaded, but never shown: no hideEvent stops that timer
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    check(not isValid(refresh), "the timer goes with the window: it must not touch the deleted widgets")
sys.exit(1 if fails else 0)
