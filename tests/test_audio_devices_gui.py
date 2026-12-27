"""Receiver window: the saved console-mode audio devices survive a save made before the device list has arrived.

The list is read in a thread (a TV waking up takes seconds); until then the lists were empty and Save cleared both devices.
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
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig(audio_tv="TV (HDMI)", audio_pc="Old amplifier"))

for embedded in (False, True):
    arrived.clear()
    dlg = ConsoleSettings(embedded=embedded)
    dlg.reload()
    cfg = dlg.collect()
    check((cfg.audio_tv, cfg.audio_pc) == ("TV (HDMI)", "Old amplifier"), f"embedded={embedded}: a quick save keeps both devices")
    dlg.tv.set_data("")                       # the user already changed one while the list was on its way
    arrived.set()
    check(qwait_for(lambda tv=dlg.tv: tv.count() == 4), "the list arrives")
    cfg = dlg.collect()
    check((cfg.audio_tv, cfg.audio_pc) == ("", "Old amplifier"), "it keeps the choice made meanwhile and the absent device")
    refresh = dlg.sender_cfg.timer
    check(refresh.isActive(), "the Sender tab refreshes on a timer")
    dlg.deleteLater()                         # loaded, but never shown: no hideEvent stops that timer
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    check(not isValid(refresh), "the timer goes with the window: it must not touch the deleted widgets")
sys.exit(1 if fails else 0)
