"""Window: the Console layout in a small window (800 x 560 is the smallest that can be chosen) - the tab bar keeps clear of the L1 / R1
pills and one click picks one tab, the pad's name keeps clear of the remap steps, the pairing sequence stays on its card;
explanations and status lines longer than a line are readable, not cut."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import pairing
import rx_console, rx_diag, rx_pairing, rx_qt, rx_qt_cdlg, rx_qt_cpages as pages, rx_qt_cpair, rx_qt_cshell, rx_qt_tokens as T
from proto import T_IDENT
from chk import check, fails

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
rx_diag.init(C.NUM_PADS)
rx_qt.WARM_DELAY_MS = 3_600_000
for i in range(2):
    feed(T_IDENT, i, b"bb:bb:bb:bb:bb:0" + str(i).encode()); S.alive[i] = True; state(i)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.show(); win.set_ui_mode("console", animate=False); win.slow_tick()
sh = win.cshell
bar = sh.tabbar


def size(w: int, h: int) -> None:
    win.resize(w, h)
    QTest.qWait(60)


# ---------- the tab bar ----------
for w in (800, 960, 1280):
    size(w, 560)
    for i in range(1, len(pages.TABS)):
        sh.open_tabs(); sh.set_tab(i)
        bar.grab()
        x0, x1 = bar._spans[i]
        if not bar._l1_end < x0 < x1 < bar._r1_start:
            check(False, f"{w} px: the tab {pages.TABS[i]} is under a shoulder pill ({x0:.0f}..{x1:.0f})")
    check(True, f"{w} px: every selected tab was looked at")

size(800, 560)
sh.set_tab(pages.TABS.index("settings")); bar.grab()
win.settings_model().setProperty("cdirty", True)
QTest.mouseClick(bar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(bar._r1_start) + 10, 10))
check(pages.TABS[sh.tab] == "settings" and rx_qt_cdlg.dirty(win), "one click on R1 asks about the unsaved changes, it does not drop them")
QTest.mouseClick(bar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(bar._r1_start) + 10, 10))
check(pages.TABS[sh.tab] == "diag", f"the second one goes to the next tab only ({pages.TABS[sh.tab]})")

# ---------- the names in the left column (any width: the column is as wide on a TV) ----------
real_text = rx_qt_cshell._text
cut: list[str] = []


def measured(p, r, s, size_, colour=T.FG, bold=False, align=Qt.AlignmentFlag.AlignLeft):
    if QFontMetricsF(rx_qt_cshell.font(size_, bold)).horizontalAdvance(s) > r.width():
        cut.append(s)
    real_text(p, r, s, size_, colour, bold, align)


rx_qt_cshell._text = measured
size(1280, 720)
for tab in ("pads", "settings", "keys", "log"):
    sh.set_tab(pages.TABS.index(tab)); sh.cat_list.grab()
check(not cut, f"a long name goes on two lines instead of being cut: {cut}")
rx_qt_cshell._text = real_text

# ---------- the header of the home screen ----------
drawn: list[tuple[QRectF, str]] = []


def text(p, r, s, size_, colour=T.FG, bold=False, align=Qt.AlignmentFlag.AlignLeft):
    wide = QFontMetricsF(rx_qt_cshell.font(size_, bold)).horizontalAdvance(s)
    drawn.append((QRectF(r.right() - wide, 0, wide, 1) if align == Qt.AlignmentFlag.AlignRight else QRectF(r.x(), 0, wide, 1), s))
    real_text(p, r, s, size_, colour, bold, align)


sh.open_home("remap")
check("Przyciski" in sh.header.title, "the title is right at once")
rx_qt_cshell._text = text
for w in (800, 1000, 1280):
    size(w, 560)
    sh.header.set_step(1)
    drawn.clear()
    sh.header.grab()
    name = next(r for r, s in drawn if "P1" in s)
    check(not any(r.intersects(name) for r, s in drawn if s and r is not name), f"{w} px: nothing is drawn over the pad's name")
moved = []
title, right = sh.header.title, sh.header.right
sh.header.set_texts(title, "LT   P1  ·  1 z 2  ·  Xbox Wireless  ·  80%   RT")
for w in range(900, 1300):
    sh.header.resize(w, sh.header.height())
    places = []
    for step in (1, 2):
        sh.header.set_step(step)
        drawn.clear()
        sh.header.grab()
        places.append(next(r.x() for r, s in drawn if s == ("1" if step == 1 else "✓")))
    if abs(places[0] - places[1]) > 1:
        moved.append((w, places))
check(not moved, f"the steps stay in their place when one is done: {moved}")
sh.header.set_texts(title, right)
sh.header.resize(sh.header.parentWidget().width(), sh.header.height())
rx_qt_cshell._text = real_text

# ---------- the pairing sequence ----------
size(800, 560)
st = rx_pairing.Status(phase=rx_pairing.ARMED, sequence=pairing.SAS_BITS, presses=0)
sh.pair_card.show_screen(rx_qt_cpair.describe(st, ("dualsense",), pages.glyphs(sh.kind())))
img = sh.pair_card.grab().toImage()
check(all(img.pixelColor(40, y) == QColor(T.BG) for y in range(img.height())), "the sequence does not spill over the edge of its card")
sh.pair_card.hide()

# ---------- long texts ----------
size(1280, 720)
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings"))
area = QRectF(0, 0, sh.desc.width() - rx_qt_cshell.px(70), sh.desc.height() - rx_qt_cshell.px(8))
cut = []
for i, name in enumerate(pages.SETTINGS_PAGES):
    for row in rx_qt_cdlg.rows(win, i):
        sh.desc.setText(row.desc)
        if row.desc and not sh.desc.fitting(area)[1]:
            cut.append(f"{name}: {row.text}")
check(not cut, f"every explanation fits its card on a 1280 px screen {cut}")
dlg = win.settings_model()
dlg.sec_now.setText("• one\n• two\n• three")
dlg.sec_now.show()                       # hidden while there is nothing to say
infos = [r.text for r in rx_qt_cdlg.rows(win, [icon for icon, _name in pages.SETTINGS_PAGES].index("net")) if r.kind == "info"]
check(infos[:3] == ["• one", "• two", "• three"], f"each finding is a row of its own {infos}")
lst = rx_qt_cshell.RowList()
lst.resize(600, rx_qt_cshell.px(62))


def last_ink(words: int) -> int:
    """The lowest painted line of an info row with that many words."""
    lst.set_rows([pages.Row("info", "word " * words)])
    shot = lst.grab().toImage()
    back = shot.pixelColor(shot.width() - 1, shot.height() - 1)
    return max(y for y in range(shot.height()) for x in range(0, shot.width(), 2) if shot.pixelColor(x, y) != back)


check(last_ink(18) > last_ink(3) + 4, "a long line of text goes on a second line")
win.close()
sys.exit(1 if fails else 0)
