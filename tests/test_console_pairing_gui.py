"""Window: the Console layout shows a card over the shell while a pairing session runs (sequence as pills, pressed ones dimmed),
hides it when the session ends and reports the outcome in the footer; Escape or a click cancels."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import pairing, rx_buttons as B, rx_console, rx_pairing, rx_qt, rx_qt_cpages as pages, rx_qt_cpair
from rx_i18n import _
from proto import PK_XBOX, T_IDENT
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
both = rx_qt_cpair.describe(armed, (rx_pairing.DUALSENSE, rx_pairing.XBOX, rx_pairing.NINTENDO), names).steps[0][0].splitlines()
check(both == [screen.steps[0][0], f"Xbox {xbox.steps[0][0]}", f"Switch {rx_pairing.seq_label(rx_pairing.NINTENDO, seq[0])}"],
      f"pads of several kinds: each kind's name of the button (A is another button on a Switch pad): {both}")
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

# pairing again with a key set: the agreed key counts as none until the receiver's own sequence, which only this card shows
S.pad_kind[0], S.pad_kind[1] = (PK_XBOX, 0), None
win.activateWindow(); pump(30)
rx_pairing.active = lambda: shown["st"].phase in rx_pairing.RUNNING
C.KEY, C.KEY_PENDING = b"k" * 32, True
shown["st"] = rx_pairing.Status(rx_pairing.CONFIRM, seq, 0, peer="192.168.1.5")
win.nav.tick(1.0)
sh.pair_poll()
check(win.nav.target() is win and win.ui_mode == "console" and sh.pair_card.isVisible(), "the receiver's sequence stays on the screen")
check(sh.pair_card.screen_.steps[0][0] == rx_pairing.seq_label(rx_pairing.XBOX, seq[0]), "named as on the connected pad")

# the press that ends the pairing is no navigation, also when its state arrives after the outcome
C.KEY_PENDING = False
acts: list[str] = []
win.nav.act = lambda root, name: acts.append(name)
shown["st"] = rx_pairing.Status(rx_pairing.FAILED, seq, 0, peer="192.168.1.5")
win.nav.tick(1.03)
state(0, mask=BIT[B.BUTTON_CODES["cross"]])
for t in (1.06, 1.1, 1.5):
    win.nav.tick(t)
check(acts == [], f"the wrong press does not work the window: {acts}")
state(0); win.nav.tick(1.6)
state(0, mask=BIT[B.BUTTON_CODES["cross"]]); win.nav.tick(1.7)
check(acts == ["cross"], f"the next press does: {acts}")
state(0); win.nav.tick(1.8)
sh.pair_poll()

# the Pair row stays selected: another try is one press away
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings"))
sh.cat_list.select([icon for icon, _name in pages.SETTINGS_PAGES].index("net")); sh._show_cat(); sh.focus = "rows"
sh.row_list.select(next(i for i, r in enumerate(sh.row_list.rows) if r.text == _("Połączenie z nadajnikiem")))
for phase in (rx_pairing.HELLO, rx_pairing.ARMED, rx_pairing.FAILED):
    shown["st"] = rx_pairing.Status(phase, seq if phase == rx_pairing.ARMED else (), 0, peer="192.168.1.5")
    win.settings_model()._pair_state()
    sh.refresh(2.0); sh.pair_poll()
check(sh.row_list.current().text == _("Połączenie z nadajnikiem"), f"after a pairing the Pair row is selected: {sh.row_list.current().text}")

C.KEY = b""
shown["st"] = rx_pairing.Status()
win.nav.tick(2.5)
check(win.ui_mode == "pc", "without a key and no pairing the window goes to the PC layout")
