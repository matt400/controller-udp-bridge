"""Window: the settings of the Console layout are the settings window's controls as big rows - every option of every page has
a row, a row changes the option like a click in the window, Options saves through the window's own Save, and a text box
shows as a line."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

C.cfg["tray"] = False
import rx_console, rx_qt, rx_qt_cdlg, rx_qt_cpages as pages, rx_settings
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())      # the running console configuration
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings")); pump(150)
check(sh.settings_loaded, "opening the Settings tab loads the options")
check(win.settings_model_or_none() is not None and win.settings_model_or_none().isHidden(), "the model window exists and is never shown")
names = [c.name for c in sh.cats]
check(len(names) == 1 + len(pages.SETTINGS_PAGES), f"a category for the view and for each of the {len(pages.SETTINGS_PAGES)} pages")

# ---------- no option is left out ----------
dlg = rx_qt_cdlg.model(win)
for i, name in enumerate(pages.SETTINGS_PAGES):
    ctl = [w for w in rx_qt_cdlg.controls(dlg.tabs.page(i)) if not isinstance(w, (QLineEdit, QPlainTextEdit))]
    rows = rx_qt_cdlg.rows(win, i)
    acting = [r for r in rows if r.kind in ("toggle", "value", "button")]
    check(len(acting) == len(ctl) and ctl, f"{name}: {len(ctl)} controls -> {len(acting)} rows")
    check(all(r.text for r in acting), f"{name}: every row has a caption")

def find(index: int, text: str):
    """The row of page ``index`` whose caption starts with ``text``."""
    return next(r for r in rx_qt_cdlg.rows(win, index) if r.text.startswith(text))

# ---------- a row works like the control ----------
tab = pages.SETTINGS_PAGES.index("Mysz")
row = find(tab, "Czułość")
before = dlg.sens.value()
row.adj(1)
check(dlg.sens.value() > before, "a slider row moves the slider")
check(find(tab, "Czułość").value != row.value, "the row shows the new value")
auto = find(pages.SETTINGS_PAGES.index("Tryb konsoli"), "Włącz po połączeniu")
was = dlg.auto_on.isChecked()
auto.act()
check(dlg.auto_on.isChecked() != was, "a toggle row flips the switch")
dbl = find(pages.SETTINGS_PAGES.index("Tryb konsoli"), "Odstęp")
before = dlg.dbl.value()
dbl.adj(1)
check(dlg.dbl.value() > before and "ms" in find(pages.SETTINGS_PAGES.index("Tryb konsoli"), "Odstęp").value, "a number row steps the number and shows its unit")
combo_rows = [r for r in rx_qt_cdlg.rows(win, pages.SETTINGS_PAGES.index("Ogólne")) if r.kind == "value"]
check(combo_rows and combo_rows[0].adj is not None, "a list row can be stepped")
first = combo_rows[0].value
combo_rows[0].adj(1)
after = next(r for r in rx_qt_cdlg.rows(win, pages.SETTINGS_PAGES.index("Ogólne")) if r.kind == "value")
check(after.value != first, "stepping a list row picks the next item")
general = pages.SETTINGS_PAGES.index("Ogólne")
texts = [r for r in rx_qt_cdlg.rows(win, general) if r.kind == "text"]
check(texts and all(r.edit is not None for r in texts), "a text box is a text row that can be typed with the pad")
r0 = texts[0]
r0.edit("10.0.0.5")
again = next(r for r in rx_qt_cdlg.rows(win, general) if r.kind == "text")
check(again.raw == "10.0.0.5" and again.value == "10.0.0.5", "what is typed is written back into the settings box")
r0.edit("")
cleared = next(r for r in rx_qt_cdlg.rows(win, general) if r.kind == "text")
check(cleared.raw == "" and cleared.value != "", "an empty box shows its placeholder (or a dash), not nothing")

# ---------- the explanation under the list is the control's tooltip ----------
check(any(r.desc for r in rx_qt_cdlg.rows(win, tab)), "rows carry the explanation of their option")

# ---------- Options saves through the window's Save ----------
auto.act()                      # back to the running console configuration: saving then needs no restart
dlg.dbl.setValue(rx_console.ctl.cfg.double_click_ms)
mouse_sens = dlg.sens.value()
sh.focus = "rows"
sh.pad_input("options"); pump(100)
check(abs(rx_settings.cur.mouse.sens - mouse_sens) < 1e-6, "Options saved the edited value into the running settings")
check(sh.flash is not None, "the result of Save shows in the footer")

# ---------- leaving drops the edit, coming back reloads ----------
row = find(tab, "Czułość"); row.adj(1)
sh.set_tab(0); pump(50)
check(not sh.settings_loaded, "leaving the Settings tab ends its scope")
sh.set_tab(pages.TABS.index("settings")); pump(100)
check(abs(dlg.sens.value() - rx_settings.cur.mouse.sens) < 1e-6, "coming back shows the saved value, not the dropped edit")

print("FAILED" if fails else "CDLG GUI OK")
sys.exit(1 if fails else 0)
