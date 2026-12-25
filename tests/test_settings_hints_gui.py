"""Window: the settings page shows only options - the explanations are tooltips (a ``note`` in a section), the line at the
bottom says so; three columns at 1280 px; a pair of fields stacks in a narrow column; a list shows its value on the right;
Tab walks the embedded page and the pad's D-pad walks the window form (full screen)."""
import os, sys, time, warnings
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

C.cfg["tray"] = False
import rx_qt
from proto import T_IDENT
from rx_buttons import BIT, BUTTON_CODES
from rx_i18n import _
from rx_qt_console_util import Columns
from rx_qt_widgets import Combo, group, note, pair, plain_tip
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)
app = QApplication.instance() or QApplication([])

# ---------- note(): the tooltip of the row before it, or of the whole section ----------
a, b = QLabel("row a"), QLabel("row b")
g = group("T", note("about the section"), a, note("about a"), note("more about a"), b)
check(g.toolTip() == plain_tip("about the section"), "a note that comes first is the tooltip of the section")
check(a.toolTip() == plain_tip("about a\n\nmore about a"), "notes after a row are its tooltip, joined")
check(b.toolTip() == "", "a row without a note has no tooltip")
check(not [lb for lb in g.findChildren(QLabel) if "about" in lb.text() and lb.isVisibleTo(g)], "a note is not drawn as a line")
c1, c2 = QLabel("c1"), QLabel("c2")
g2 = group("T", pair(c1, c2), note("about both"))
check(c1.toolTip() == c2.toolTip() == plain_tip("about both"), "a note after a pair explains both fields")

# ---------- pair(): side by side, stacked when narrow, height follows ----------
host = QWidget()
f1, f2 = QLabel("x" * 12), QLabel("y" * 12)
lay = pair(f1, f2)
host.setLayout(lay)
host.resize(600, 200); host.show(); pump()
check(f1.geometry().top() == f2.geometry().top() and f1.geometry().right() < f2.geometry().left(), "a wide pair is a row")
need = lay.minimumSize().width()
host.resize(need - 1 + 12, 200); pump()
check(f2.geometry().top() > f1.geometry().top() and f1.geometry().left() == f2.geometry().left(),
      "a pair that does not fit goes one under the other")
check(lay.heightForWidth(need - 1) > lay.heightForWidth(600), "the stacked pair asks for more height")
check(lay.minimumSize().width() <= max(f1.minimumSizeHint().width(), f2.minimumSizeHint().width()),
      "the pair's minimum width is that of one field, so a section stays narrow")

# ---------- the page ----------
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.open_settings(); pump(200)
dlg = win.settings_dlg
check(dlg.embedded and dlg.hint.text() == _("Opisy opcji: najedź na wiersz, aby zobaczyć wyjaśnienie."),
      "the hint line about option descriptions is in the bottom row")
dlg._status("saved", "ok"); check(not dlg.hint.isVisibleTo(dlg), "a status message takes the hint line's place")
dlg._status("", ""); check(dlg.hint.isVisibleTo(dlg), "an empty status gives it back")

# a list shows its value on the left (the real, styled one: its box is a flat colour)
dlg.tabs.setCurrentIndex(0); pump(100)
cb = dlg.tv_scale
cb.set_data(200)
pump(60)
img = cb.grab().toImage()
bg = img.pixelColor(4, img.height() // 2)
inked = lambda x0, x1: sum(1 for x in range(x0, x1) for y in range(8, img.height() - 8) if img.pixelColor(x, y) != bg)
mid = img.width() // 2
text_w = cb.fontMetrics().horizontalAdvance(cb.currentText())
check(inked(8, 8 + text_w + 8) > 0 and inked(8 + text_w + 16, img.width() - 30) == 0, "a list shows its value at the left edge of the box")

# the explanations moved to tooltips: none of the former visible lines is left in the section tabs
tips = [w.toolTip() for w in dlg.findChildren(QWidget) if w.toolTip()]
for text in (_("Zmiana języka działa po restarcie receivera."), _("0 ms wyłącza daną poprawkę.")):
    check(any(text in t for t in tips), f"the description is a tooltip: {text[:40]}")
    check(not [lb for lb in dlg.findChildren(QLabel) if lb.text() == text and lb.isVisibleTo(dlg)], f"... and no longer a visible line: {text[:40]}")

# three columns at 1280 px wherever there are three sections to place
for i in range(dlg.tabs.count()):
    dlg.tabs.setCurrentIndex(i); pump(60)
    for cols in (c for c in dlg.findChildren(Columns) if c.isVisible()):
        if len(cols._items) >= 3:
            check(len(cols._cols) == 3, f"tab {i}: {len(cols._items)} sections in three columns at 1280 px ({len(cols._cols)})")

# ---------- keyboard: Tab walks the page and stays in it ----------
dlg.tabs.setCurrentIndex(0); pump()
seen: list[QWidget] = []
dlg.setFocus(); win.activateWindow(); pump()
for _i in range(80):
    dlg.focusNextChild(); pump(5)
    fw = QApplication.focusWidget()
    if fw is not None and fw not in seen:
        seen.append(fw)
check(len(seen) >= 10, f"Tab reaches many controls of the first tab ({len(seen)})")
check(all(dlg.isAncestorOf(w) or win.isAncestorOf(w) or w.window() is win for w in seen), "Tab never leaves the window")
check(any(isinstance(w, Combo) for w in seen), "Tab reaches the lists")

# ---------- pad: in full screen the settings are a window and the D-pad moves the focus ----------
win.set_fullscreen(True); pump(100)
win.open_settings(); pump(150)
w2 = win.settings_dlg
check(w2 is not None and not w2.embedded, "full screen: the settings form is a window")
w2.activateWindow(); w2.tabs.setCurrentIndex(0); pump(100)
press_t = [time.monotonic()]
def press(name: str) -> None:
    """Press and release a pad button through PadNav, as the window does every 33 ms."""
    t = press_t[0] = press_t[0] + 1.0
    if name.startswith("dpad_"):
        state(0, hat={"dpad_up": (0, -1), "dpad_down": (0, 1), "dpad_left": (-1, 0), "dpad_right": (1, 0)}[name])
    else:
        state(0, mask=BIT[BUTTON_CODES[name]])
    win.nav.tick(t); state(0); win.nav.tick(t + 0.05); pump(10)
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    QApplication.setActiveWindow(w2)
pump()
check(any(lb.text() == _("Zmiana języka działa po restarcie receivera.") and not lb.isHidden() for lb in w2.findChildren(QLabel)),
      "the window form (no hovering with a pad) keeps the descriptions as visible lines")
check(not w2.hint.text(), "... and its bottom row does not ask to hover over a row")
before = QApplication.focusWidget()
press("dpad_down"); press("dpad_down")
after = QApplication.focusWidget()
check(after is not None and after is not before and w2.isAncestorOf(after), "D-pad down moves the focus inside the settings window")
win.set_fullscreen(False); pump(100)

print("FAILED" if fails else "SETTINGS HINTS GUI OK")
sys.exit(1 if fails else 0)
