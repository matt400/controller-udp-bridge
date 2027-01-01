"""Window: the settings of the Console layout are the settings window's controls as big rows - every option of every page has
a row, a row changes the option like a click in the window, Options saves through the window's own Save, and a text box
is a text row that edits it."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_display, rx_qt, rx_qt_cdlg, rx_qt_cpages as pages, rx_settings
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

rx_display.list_monitors = lambda: [rx_display.Monitor("M", "Dell", True, 0, 0, 1920, 1080), rx_display.Monitor("T", "LG TV", True, 1920, 0, 3840, 2160)]
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())      # the running console configuration
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings")); pump(150)
check(sh.settings_loaded, "opening the Settings tab loads the options")
check(win.settings_model_or_none() is not None and win.settings_model_or_none().isHidden(), "the model window exists and is never shown")
dlg_pages = lambda: win.settings_model().tabs.count()
names = [c.name for c in sh.cats]
check(names == [name for _icon, name in pages.SETTINGS_PAGES] and len(names) == dlg_pages(), f"a category for each page of the window: {names}")
PAGE = {icon: i for i, (icon, _name) in enumerate(pages.SETTINGS_PAGES)}

# ---------- no option is left out ----------
dlg = rx_qt_cdlg.model(win)
for i, name in enumerate(names):
    ctl = rx_qt_cdlg.controls(dlg.tabs.page(i))
    rows = rx_qt_cdlg.rows(win, i)
    acting = [r for r in rows if r.kind in ("toggle", "value", "button", "scene", "text") and r.key != "test"]       # Try is added to the page
    check(len(acting) == len(ctl) and ctl, f"{name}: {len(ctl)} controls -> {len(acting)} rows")
    check(all(r.text for r in acting), f"{name}: every row has a caption")

def find(index: int, text: str):
    """The row of page ``index`` whose caption starts with ``text``."""
    return next(r for r in rx_qt_cdlg.rows(win, index) if r.text.startswith(text))

# ---------- texts around a control name its row, they are no rows of their own ----------
master = rx_qt_cdlg.rows(win, PAGE["master"])
captions = [r.text for r in master if r.kind == "value"]
for text in ("[PS] + … pauzuje grę", "[PS] + … zamyka grę", "Przytrzymanie [PS]"):
    check(text in captions and not any(r.text == text for r in master if r.kind != "value"), f"{text}: one row with a caption")
quits = next(r for r in master if r.text == "[PS] + … zamyka grę")
check(quits.value == "[triangle]" and quits.desc, f"a choice of pad buttons shows the chosen one, to be drawn: {quits.value}")
console = PAGE["console"]
check(not any(r.text.startswith("Zaawansowane") for i in PAGE.values() for r in rx_qt_cdlg.rows(win, i)), "what is folded in the window is left out")

# ---------- the situations of the console mode ----------
scene = lambda key: next(r for r in rx_qt_cdlg.rows(win, console) if r.kind == "scene" and r.key == f"scene {key}")
check([r.key for r in rx_qt_cdlg.rows(win, console) if r.kind == "scene"] == ["scene on", "scene off", "scene lost", "scene start"], "four situations")
off = scene("off")
check(off.look is not None and len(off.result) == 2 and off.value == "picture", f"a situation has its map and its result in words: {off.result}")
said = off.result
off.adj(1)
check(scene("off").result[0] != said[0] and scene("off").result[1] == said[1], f"left / right change the picture: {scene('off').result}")
scene("off").act()
check(scene("off").value == "sound", "cross goes over to the sound")
said = scene("off").result
scene("off").adj(1)
check(scene("off").result[1] != said[1] and scene("off").result[0] == said[0], f"then left / right change the sound: {scene('off').result}")
scene("off").act()
check(scene("lost").options and dlg.pad_lost.value() == "stay", "a lost pad: three options, nothing changes by default")
wait = "Poczekaj, czy pad nie wróci"
texts = lambda: [r.text for r in rx_qt_cdlg.rows(win, console)]
check(wait not in texts(), "and nothing to wait for then")
scene("lost").adj(-1)
check(dlg.pad_lost.value() == "own" and {"Obraz po rozłączeniu pada", "Dźwięk po rozłączeniu pada", wait} <= set(texts()), f"own choice: {texts()}")
idents = [r.ident() for r in rx_qt_cdlg.rows(win, console) if r.focusable()]
check(len(idents) == len(set(idents)), f"every row keeps its own selection: {idents}")

# ---------- a row works like the control ----------
tab = PAGE["touch"]
row = find(tab, "Szybkość kursora")
before = dlg.sens.value()
row.adj(1)
check(dlg.sens.value() > before, "a slider row moves the slider")
check(find(tab, "Szybkość kursora").value != row.value, "the row shows the new value")
auto = find(console, "Włącz, gdy połączy się")
was = dlg.auto_on.isChecked()
auto.act()
check(dlg.auto_on.isChecked() != was, "a toggle row flips the switch")
hold = find(PAGE["wake"], "Jak długo trzymać")
before = dlg.wol_hold.value()
hold.adj(1)
check(dlg.wol_hold.value() > before and find(PAGE["wake"], "Jak długo trzymać").value.endswith(" s"), "a number row steps the number and shows its unit")
combo_rows = [r for r in rx_qt_cdlg.rows(win, PAGE["upd"]) if r.kind == "value"]
check(combo_rows and combo_rows[0].adj is not None, "a list row can be stepped")
first = combo_rows[0].value
combo_rows[0].adj(1)
after = next(r for r in rx_qt_cdlg.rows(win, PAGE["upd"]) if r.kind == "value")
check(after.value != first, "stepping a list row picks the next item")
boxes = [r for r in rx_qt_cdlg.rows(win, console) if r.kind == "text"]
check(len(boxes) == 1 and boxes[0].field is dlg.apps and boxes[0].act is not None, "a text box is a text row that edits its box")
check(boxes[0].value == str(len(dlg.collect().allowed_apps)), f"a list: the number of its entries in the chip: {boxes[0].value!r}")

# ---------- the explanation under the list is the control's tooltip ----------
check(any(r.desc for r in rx_qt_cdlg.rows(win, tab)), "rows carry the explanation of their option")

# ---------- Options saves through the window's Save ----------
auto.act()                      # back to the running console configuration: saving then needs no restart
dlg.dbl.setValue(rx_console.ctl.cfg.double_click_ms)
dlg._load_console(rx_console.ctl.cfg)
mouse_sens = dlg.sens.value()
sh.focus = "rows"
sh.pad_input("options"); pump(100)
check(abs(rx_settings.cur.mouse.sens - mouse_sens) < 1e-6, "Options saved the edited value into the running settings")
check(sh.flash is not None, "the result of Save shows in the footer")

# ---------- leaving drops the edit, coming back reloads ----------
row = find(tab, "Szybkość kursora"); row.adj(1)
sh.set_tab(0); pump(50)
check(not sh.settings_loaded, "leaving the Settings tab ends its scope")
sh.set_tab(pages.TABS.index("settings")); pump(100)
check(abs(dlg.sens.value() - rx_settings.cur.mouse.sens) < 1e-6, "coming back shows the saved value, not the dropped edit")

# ---------- the mode button: left / right go through the buttons, cross waits for a press ----------
pick = find(console, "Przycisk na padzie")
was = dlg.toggle_button
pick.adj(1)
check(dlg.toggle_button != was and find(console, "Przycisk na padzie").act is not None, f"{was} -> {dlg.toggle_button}")
rx_qt_cdlg.begin(win)

# ---------- unsaved changes: flagged, warned about, and kept until the second press ----------
sh.set_tab(pages.TABS.index("settings")); pump(100)
check(not rx_qt_cdlg.dirty(win), "a freshly loaded Settings tab has nothing unsaved")
check(sh.footer.badge == "", "no warning in the footer then")
find(tab, "Szybkość kursora").adj(1)
sh.refresh(time.monotonic())
check(rx_qt_cdlg.dirty(win) and sh.footer.badge, "changing a value flags it and the footer says so")
sh.focus = "cats"
sh.pad_input("r1")
check(pages.TABS[sh.tab] == "settings" and sh.flash is not None, "the first tab key with unsaved changes stays and warns")
sh.pad_input("r1")
check(pages.TABS[sh.tab] != "settings" and not rx_qt_cdlg.dirty(win), "the same key again leaves and drops the change")
sh.set_tab(pages.TABS.index("settings")); pump(100)
find(tab, "Szybkość kursora").adj(1)
sh.focus = "rows"
sh.pad_input("options"); pump(100)
check(not rx_qt_cdlg.dirty(win), "saving clears the flag")

# ---------- a button that edits options counts as an unsaved change, choosing which pad to show does not ----------
for name, text in (("console", "Przywróć domyślną listę"), ("sender", "Ustawienia początkowe")):
    rx_qt_cdlg.begin(win)
    find(PAGE[name], text).act()
    check(rx_qt_cdlg.dirty(win), f"{name}: {text!r} leaves unsaved changes")
rx_qt_cdlg.begin(win)
find(PAGE["light"], "Te ustawienia dotyczą").adj(1)
check(dlg._light_key != "*", "another pad's settings are shown")
check(not rx_qt_cdlg.dirty(win), "showing another pad's settings changes nothing")
rx_qt_cdlg.begin(win)

# ---------- backups: only the pressed Restore waits for its second press, and what an action says is in the footer ----------
import rx_backup
rx_settings.save(rx_settings.cur, C.SETTINGS_PATH)
for _n in range(2):
    rx_backup.create("manual")
real_restore, rx_backup.restore = rx_backup.restore, lambda *_a: (False, "disk full")
sh.cat_list.sel = PAGE["upd"]
rx_qt_cdlg.begin(win); sh._show_cat(); sh.focus = "rows"
at = [i for i, r in enumerate(sh.row_list.rows) if r.confirm]
sh.row_list.select(at[1]); sh.pad_input("cross")
check([i for i in at if sh.row_list.rows[i].ident() == sh.row_list.armed] == [at[1]], "one Restore row of the two is armed")
sh.pad_input("cross")
check(sh.footer.note == "disk full", f"a failed restore is said in the footer: {sh.footer.note!r}")
rx_backup.restore = real_restore
sh.row_list.select(next(i for i, r in enumerate(sh.row_list.rows) if r.text == "Nowa kopia")); sh.pad_input("cross")
check(sh.footer.note == "✓ Kopia zapisana.", f"a backup made too: {sh.footer.note!r}")
real_save, rx_qt_cdlg.save = rx_qt_cdlg.save, lambda _w: ("no access", "bad")
sh.save_settings()
rx_qt_cdlg.save = lambda _w: ("", "")          # the next Save works and restarts the receiver
sh.save_settings()
check(sh.flash is None and "no access" not in sh.footer.note, "a Save that restarts takes the error of the failed one off the footer")
rx_qt_cdlg.save = real_save

# ---------- the rows list: whole rows, a path line, a hint for the selected row ----------
sh.cat_list.sel = console
sh.focus = "rows"
sh._show_cat()
rl = sh.row_list
check(rl.visible_rows() >= 4, "a few rows fit the list")
rl.sel = next(i for i, r in enumerate(rl.rows) if r.kind == "toggle")
sh._desc()
check(sh.desc.text(), "the card under the list says something about the selected row")
check(not sh.crumb.isVisible(), "no path line: the category column names the page")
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
