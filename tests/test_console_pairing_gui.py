"""Window: the Console layout shows a card over the shell while a pairing session runs (sequence as pills, pressed ones dimmed),
hides it when the session ends and reports the outcome in the footer; Escape or a click cancels."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import pairing, rx_console, rx_pairing, rx_qt, rx_qt_cpair
from proto import T_IDENT
from chk import check
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell

seq = tuple(pairing.SAS_BITS[:4])
names = {"cross": "✕", "circle": "○", "triangle": "△", "square": "□", "l1": "L1", "r1": "R1"}
armed = rx_pairing.Status(rx_pairing.ARMED, seq, 1, peer="192.168.1.5")
screen = rx_qt_cpair.describe(armed, (rx_pairing.DUALSENSE,), names)
check(len(screen.steps) == 4 and [d for _l, d in screen.steps] == [True, False, False, False], "the sequence pills; the pressed one is dimmed")
check(screen.steps[0][0] == names[rx_qt_cpair.PAIR_ICONS[seq[0]]], "a PlayStation pad shows its own button names")
xbox = rx_qt_cpair.describe(armed, (rx_pairing.XBOX,), names)
check(xbox.steps[0][0] == rx_pairing.seq_label(rx_pairing.XBOX, seq[0]), "an Xbox pad shows its A / B / X / Y labels")
check(not rx_qt_cpair.describe(rx_pairing.Status(rx_pairing.ARM), (rx_pairing.DUALSENSE,), names).steps, "no pills before the sequence is known")

shown = {"st": rx_pairing.Status()}
rx_pairing.status = lambda: shown["st"]
sh.pair_poll()
check(not sh.pair_card.isVisible(), "no card while idle")
shown["st"] = armed
sh.pair_poll(); pump(50)
check(sh.pair_card.isVisible(), "the card shows while a session runs")
img = sh.pair_card.grab().toImage()
check(len({img.pixel(x, y) for x in range(0, img.width(), 9) for y in range(0, img.height(), 9)}) > 5, "the card paints")
cancelled: list[int] = []
rx_pairing.cancel = lambda: cancelled.append(1)
sh.pad_input("dpad_down"); sh.pad_input("circle")
check(cancelled == [1], "Escape cancels; other keys do not move the list behind the card")
QTest.mouseClick(sh.pair_card, Qt.MouseButton.LeftButton); pump(20)
check(cancelled == [1, 1], "a click cancels")
shown["st"] = rx_pairing.Status(rx_pairing.DONE, fingerprint="ab12", peer="192.168.1.5")
sh.pair_poll()
check(not sh.pair_card.isVisible(), "the card hides when the session ends")
check(sh.flash is not None and sh.flash[1] == "ok", "the outcome is kept for the footer")
