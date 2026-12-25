"""Window: the settings of the Console layout are the settings window's controls as big rows - every option of every page has
a row, a row changes the option like a click in the window, Options saves through the window's own Save, and a text box
is a text row that edits it."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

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
    ctl = rx_qt_cdlg.controls(dlg.tabs.page(i))
    rows = rx_qt_cdlg.rows(win, i)
    acting = [r for r in rows if r.kind in ("toggle", "value", "button", "pick", "text")]
    check(len(acting) == len(ctl) and ctl, f"{name}: {len(ctl)} controls -> {len(acting)} rows")
    check(all(r.text for r in acting), f"{name}: every row has a caption")

def find(index: int, text: str):
    """The row of page ``index`` whose caption starts with ``text``."""
    return next(r for r in rx_qt_cdlg.rows(win, index) if r.text.startswith(text))

# ---------- texts around a control name its row, they are no rows of their own ----------
from rx_settings import MASTER_ACTIONS
for name in ("Tryb konsoli", "Master", "Wake-on-LAN"):
    check(not any(r.text == "+" for r in rx_qt_cdlg.rows(win, pages.SETTINGS_PAGES.index(name))), f"{name}: no row called +")
master = rx_qt_cdlg.rows(win, pages.SETTINGS_PAGES.index("Master"))
captions = [r.text for r in master if r.kind == "value"]
infos = [r.text for r in master if r.kind == "info"]
check(all(sum(c.startswith(text) for c in captions) == 1 for text, _hold in MASTER_ACTIONS.values()), f"the master actions are captions: {captions}")
check(not any(i.startswith(text) for i in infos for text, _hold in MASTER_ACTIONS.values()), "and not lines of text as well")
action = dict(zip(captions, (r for r in master if r.kind == "value"), strict=True))
check((action["Zamknij grę  (przytrzymaj)"].value, action["Zamknij grę  (przytrzymaj)"].desc) == ("Trójkąt", ""),
      f"a list of button icons shows the name of the chosen button, as its value: {action['Zamknij grę  (przytrzymaj)']}")
find(pages.SETTINGS_PAGES.index("Wake-on-LAN"), "Kombinacja na padzie")
screens = [r for r in rx_qt_cdlg.rows(win, pages.SETTINGS_PAGES.index("Tryb konsoli")) if r.text.startswith("Ekran trybu konsoli")]
check([r.kind for r in screens] == ["value"], "the console screen's caption is on its row, not a line after it")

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
check(texts and all(r.field is not None and r.act is not None for r in texts), "a text box is a text row that edits its box")
check(texts[0].value == (texts[0].field.text() or texts[0].field.placeholderText() or "—"), f"its text in the chip: {texts[0].value!r}")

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

# ---------- the pick button: the caption, the chosen value in one row ----------
console_page = pages.SETTINGS_PAGES.index("Tryb konsoli")
picks = [r for r in rx_qt_cdlg.rows(win, console_page) if r.kind == "pick"]
check(len(picks) == 1 and picks[0].text.startswith("Przycisk pada") and picks[0].value not in ("", "—"),
      "the toggle button is one row: its caption and the chosen button")
check(not any(r.kind == "info" and r.text == picks[0].value for r in rx_qt_cdlg.rows(win, console_page)),
      "the chosen button is not repeated as a line of text")

# ---------- unsaved changes: flagged, warned about, and kept until the second press ----------
sh.set_tab(pages.TABS.index("settings")); pump(100)
check(not rx_qt_cdlg.dirty(win), "a freshly loaded Settings tab has nothing unsaved")
check(sh.footer.badge == "", "no warning in the footer then")
find(tab, "Czułość").adj(1)
sh.refresh(time.monotonic())
check(rx_qt_cdlg.dirty(win) and sh.footer.badge, "changing a value flags it and the footer says so")
sh.focus = "cats"
sh.pad_input("r1")
check(pages.TABS[sh.tab] == "settings" and sh.flash is not None, "the first tab key with unsaved changes stays and warns")
sh.pad_input("r1")
check(pages.TABS[sh.tab] != "settings" and not rx_qt_cdlg.dirty(win), "the same key again leaves and drops the change")
sh.set_tab(pages.TABS.index("settings")); pump(100)
find(tab, "Czułość").adj(1)
sh.focus = "rows"
sh.pad_input("options"); pump(100)
check(not rx_qt_cdlg.dirty(win), "saving clears the flag")

# ---------- a button that edits options counts as an unsaved change, choosing which pad to show does not ----------
for name, text in (("Mysz", "Domyślne"), ("Tryb konsoli", "Przywróć domyślną listę"), ("Lightbar", "Kolor domyślny"),
                   ("Nadajnik", "Wszystko z pliku")):
    rx_qt_cdlg.begin(win)
    find(pages.SETTINGS_PAGES.index(name), text).act()
    check(rx_qt_cdlg.dirty(win), f"{name}: {text!r} leaves unsaved changes")
rx_qt_cdlg.begin(win)
find(pages.SETTINGS_PAGES.index("Lightbar"), "Ustawienia domyślne").act()
check(not rx_qt_cdlg.dirty(win), "showing another pad's settings changes nothing")
rx_qt_cdlg.begin(win)

# ---------- "View and window" is saved at once: Options on another page must not put the old values back ----------
ui0 = rx_settings.cur.ui
view_rows = lambda: pages.categories(win, "settings")[0].rows()
for k in (0, 1, -1):                 # the console view, the pad strip, the language (each press rebuilds the rows)
    view_rows()[k].adj(1)
picked = rx_settings.cur.ui
check((picked.console_view, picked.pads_mode, picked.lang) == ("pc", "fixed", "en"), "the rows change the preferences")
rx_qt_cdlg.save(win); pump(100)
check(rx_settings.cur.ui == picked, f"saving the settings keeps them: {rx_settings.cur.ui}")
rx_settings.apply(rx_settings.Settings(ui=ui0)); rx_qt_cdlg.begin(win)

# ---------- backups: only the pressed Restore waits for its second press, and what an action says is in the footer ----------
import rx_backup
rx_settings.save(rx_settings.cur, C.SETTINGS_PATH)
for _n in range(2):
    rx_backup.create("manual")
real_restore, rx_backup.restore = rx_backup.restore, lambda *_a: (False, "disk full")
sh.cat_list.sel = 1 + pages.SETTINGS_PAGES.index("Kopie")
rx_qt_cdlg.begin(win); sh._show_cat(); sh.focus = "rows"
at = [i for i, r in enumerate(sh.row_list.rows) if r.confirm]
sh.row_list.select(at[1]); sh.pad_input("cross")
check([i for i in at if sh.row_list.rows[i].ident() == sh.row_list.armed] == [at[1]], "one Restore row of the two is armed")
sh.pad_input("cross")
check(sh.footer.note == "disk full", f"a failed restore is said in the footer: {sh.footer.note!r}")
rx_backup.restore = real_restore
sh.row_list.select(next(i for i, r in enumerate(sh.row_list.rows) if r.text == "Zrób kopię teraz")); sh.pad_input("cross")
check(sh.footer.note == "✓ Kopia zapisana.", f"a backup made too: {sh.footer.note!r}")
real_save, rx_qt_cdlg.save = rx_qt_cdlg.save, lambda _w: ("no access", "bad")
sh.save_settings()
rx_qt_cdlg.save = lambda _w: ("", "")          # the next Save works and restarts the receiver
sh.save_settings()
check(sh.flash is None and "no access" not in sh.footer.note, "a Save that restarts takes the error of the failed one off the footer")
rx_qt_cdlg.save = real_save

# ---------- the rows list: whole rows, a path line, a hint for the selected row ----------
sh.cat_list.sel = 1 + console_page
sh.focus = "rows"
sh._show_cat()
rl = sh.row_list
check(rl.visible_rows() >= 4, "a few rows fit the list")
rl.sel = next(i for i, r in enumerate(rl.rows) if r.kind == "toggle")
sh._desc()
check(sh.desc.text(), "the card under the list says something about the selected row")
check(sh.crumb.isVisible() and sh.crumb.path.startswith(names[1 + console_page]), "the path line names the category")
glyph = {k: k for k in ("cross", "circle", "square", "l1", "r1", "l2", "r2")}
check(sh._tab_hints(glyph)[0][1] == "Przełącz", "the first hint of a toggle row is Toggle")
rl.sel = next(i for i, r in enumerate(rl.rows) if r.kind == "value")
check(sh._tab_hints(glyph)[0][1] == "Zmień", "the first hint of a value row is Change")
sh.focus = "cats"
sh.set_source("pad")
sh._sync_dim()
check(rl.dim, "the rows show no selection while the pad works the category list")

print("FAILED" if fails else "CDLG GUI OK")
sys.exit(1 if fails else 0)
