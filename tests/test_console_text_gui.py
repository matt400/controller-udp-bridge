"""Window: a text row of the Console settings opens the typing card - the keyboard's keys type into a line, Enter writes it back into
the settings box, circle / Esc leaves the box as it was, the pad belongs to the card meanwhile (no navigation, the game gets nothing)."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_qt, rx_qt_cdlg, rx_qt_cpages as pages
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings")); pump(150)
general = pages.SETTINGS_PAGES.index("Ogólne")
sh.cat_list.sel = 1 + general
sh._show_cat(); sh.focus = "rows"; pump(100)
idx = next(i for i, r in enumerate(sh.row_list.rows) if r.kind == "text")
sh.row_list.sel = idx
row = sh.row_list.rows[idx]
check(row.edit is not None, "the text row can be edited")
card = sh.text_card
check(not card.active(), "no card before cross")
sh.pad_input("cross"); pump(60)
check(card.active() and win.listening, "cross on a text row opens the card and takes the pad")
check(card.line.text == row.raw, "the card starts from the text of the box")

# the keys: a click types it (the pad's cursors use the same path), Backspace deletes
for ch in "ab":
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, card.key_centre(ch).toPoint()); pump(20)
check(card.line.text.endswith("ab"), "clicking keys types them")
card._apply([("key", "backspace")], 0.0)
check(card.line.text.endswith("a"), "backspace deletes")
QTest.keyClick(card, Qt.Key.Key_Z)
check(card.line.text.endswith("az"), "a real keyboard types too")

# Esc leaves the box as it was
before = next(r for r in rx_qt_cdlg.rows(win, general) if r.kind == "text").raw
QTest.keyClick(card, Qt.Key.Key_Escape); pump(40)
check(not card.active() and not win.listening, "Esc closes the card and gives the pad back")
check(next(r for r in rx_qt_cdlg.rows(win, general) if r.kind == "text").raw == before, "and the box is unchanged")

# Enter writes the line back
sh.pad_input("cross"); pump(40)
card.line.text = "10.1.2.3"
QTest.keyClick(card, Qt.Key.Key_Return); pump(60)
now = next(r for r in rx_qt_cdlg.rows(win, general) if r.kind == "text")
check(not card.active() and now.raw == "10.1.2.3", "Enter writes the typed line into the settings box")
check(sh.flash is not None, "the footer says it changed and how to save")

# the pad types: the first sample only records what is held, then cross types the key under the grid cursor (g)
sh.pad_input("cross"); pump(40)
card.line.text = ""
card.tick(1.0, 0)
state(0, mask=BIT[304]); card.tick(1.1, 0)
state(0); card.tick(1.2, 0)
check(card.line.text == "g", "cross types the key under the cursor with the pad")
state(0, mask=BIT[308]); card.tick(1.3, 0)
check(card.line.text == "", "square deletes with the pad")
state(0); card.tick(1.4, 0)
state(0, mask=BIT[305]); card.tick(1.5, 0); pump(20)
check(not card.active() and not win.listening, "circle closes the card with the pad")
sh.pad_input("cross"); pump(40)

# the card is scaled by the token and fits the window
sh.pad_input("cross"); pump(40)
b = card._board()
check(b.right() <= card.width() and b.bottom() <= card.height(), f"the keyboard fits the screen ({b.width():.0f} x {b.height():.0f})")
check(sh.footer.hints and sh.footer.hints[2][1] == "Enter", "the footer shows the keyboard's buttons")
# leaving the layout closes it
win.set_ui_mode("pc"); pump(100)
check(not card.active() and not win.listening, "switching to the PC layout closes the card and gives the pad back")

import sys as _s
_s.exit(1 if fails else 0)
