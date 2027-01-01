"""The Console mode page of the settings: the screens, the situations, the mode button picked on the pad, Try, Save and Undo."""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
import rx_audio, rx_console, rx_display as D, rx_qt
from rx_console import Console, ConsoleConfig
from chk import check, fails, ok, qwait_for
pump = lambda ms=40: QTest.qWait(ms)
BTN = lambda n: BIT[n]
TV, SPK = "LG TV (NVIDIA High Definition Audio)", "Speakers (Realtek)"

screens = [D.Monitor("MON", "Dell", True, 0, 0, 2560, 1440), D.Monitor("TV", "LG TV", True, 2560, 0, 3840, 2160),
           D.Monitor("SIDE", "AOC", True, 6400, 0, 1920, 1080)]
D.list_monitors = lambda: list(screens)
devices = [("1", SPK), ("2", TV)]
rx_audio.list_outputs = lambda: list(devices)
import rx_settings as _R
from dataclasses import replace as _replace
_R.apply(_replace(_R.cur, master=_replace(_R.cur.master, pad="00:00:00:00:00:ff")))   # no auto-ON from the first pad
running = ConsoleConfig("share", 300, timeout_s=45, tv_screen="TV", off_sound="Old headphones", startup_sound=SPK)
rx_console.ctl = ctl = Console(running)
tests = []
ctl.test = lambda cfg: tests.append(cfg)                       # no worker thread and no system commands

win = rx_qt.create_window(os.path.join(TMP, "ui.ini")); win.resize(1280, 900); win.show(); pump(100)
win.open_settings(); pump(100)
dlg = win.settings_dlg
assert dlg is not None and dlg.isVisible()
listed = lambda: qwait_for(lambda: not dlg._audio_timer.isActive())
items = lambda combo: [combo.itemText(i) for i in range(combo.count())]
pick = lambda combo, key: (combo.setCurrentIndex(combo.findData(key)), combo.activated.emit(combo.currentIndex()))
assert listed()
on, off, lost, start = (dlg.scenes[k] for k in ("on", "off", "lost", "start"))

# ---------- what is running ----------
check(dlg.collect() == running and dlg.changes() == 0, f"the page shows the running configuration and nothing waits: {dlg.collect()}")
check(dlg.count_note.text() == "Brak niezapisanych zmian" and dlg.status.isHidden(), "the bar says so")
check("Wykryte ekrany: 3" in dlg.screens_note.text() and dlg.cards.buttons["TV"].isChecked(), dlg.screens_note.text())
check(items(on.play) == ["Tylko Dell (1)", "Tylko LG TV (2)", "Tylko AOC (3)"] and on.play.currentData() == "TV", f"{items(on.play)}")
check(items(off.sound) == ["Z ekranu, na którym grasz", "Ten sam, co przed trybem konsoli", "Speakers", "LG TV (2)", "Nie zmieniaj",
                           "Old headphones (niedostępne)"], f"the sounds, a stored absent one too: {items(off.sound)}")
check(start.sound.currentText() == "Speakers" and "prev" not in [start.sound.itemData(i) for i in range(start.sound.count())],
      "at a start there is nothing from before to go back to")
check(dlg.pick.value() == "share" and dlg.timeout.currentText() == "45 s", "a waiting time of its own is on the list")
ok("the running configuration")

# ---------- the play screen: one choice in two places ----------
dlg.cards.buttons["SIDE"].click()
check(on.play.currentData() == "SIDE" and dlg.collect().tv_screen == "SIDE", "a card changes the first situation")
check(on.map.shown().screens[2][4:6] == (True, True), f"its map: that screen is lit, with the sound: {on.map.shown()}")
check("AOC (3)" in lost.summary["picture"][1].text() and not lost.summary["picture"][0].isHidden(), "a lost pad: the picture stays there")
pick(on.play, "TV")
check(dlg.cards.buttons["TV"].isChecked() and dlg.changes() == 0, "and the list moves the card; back to the start: no change")

# ---------- the situations ----------
check(off.picks.isHidden() and not off.choice.isHidden() and lost.choice.isHidden() and dlg.timeout_row.isHidden(),
      "only the choices that count are there")
check(off.map.shown() == start.map.shown() and all(s[4] for s in off.map.shown().screens), "the layout from before the mode: every screen that is lit now")
off.picture.buttons["pick"].click()
check(not off.picks.isHidden() and dlg.collect().off_screens == ("MON",), f"chosen screens start from one that is not the play screen: {dlg.collect()}")
off.picks.buttons["SIDE"].click()
check(dlg.collect().off_screens == ("MON", "SIDE") and [s[4] for s in off.map.shown().screens] == [True, False, True], "two screens, drawn so")
pick(off.sound, TV)
check([s[5] for s in off.map.shown().screens] == [False, True, False], "the output of the TV: the waves are on the TV")
dlg.pad_lost.buttons["off"].click()
check(lost.map.shown() == off.map.shown() and not dlg.timeout_row.isHidden() and dlg.film.isHidden(), "as when switched off: the same result")
dlg.pad_lost.buttons["own"].click()
check(not lost.choice.isHidden() and lost.summary["picture"][0].isHidden() and dlg.collect().lost_screens == ("MON",), "own choice")
pick(dlg.timeout, 300)
lost.picks.buttons["TV"].click(); lost.picks.buttons["MON"].click()
pick(lost.sound, "keep")
cfg = dlg.collect()
check((cfg.pad_lost, cfg.timeout_s, cfg.lost_picture, cfg.lost_screens, cfg.lost_sound) == ("own", 300, "pick", ("TV",), "keep"), f"{cfg}")
dlg._count_changes()
n = dlg.changes()
check(n >= 7 and str(n) in dlg.count_note.text(), f"the bar counts the changes: {dlg.count_note.text()}")
ok("the situations")

# ---------- a TV that is switched on / a new output: read again by themselves ----------
before = dlg.collect()
screens.append(D.Monitor("NEW", "Sony", True, 8320, 0, 1920, 1080)); devices.append(("3", "Headphones (USB)"))
dlg._watch_screens(); assert listed()
check("Wykryte ekrany: 4" in dlg.screens_note.text() and "Headphones" in items(off.sound) and dlg.collect() == before,
      f"the new ones are listed, the choices stay: {items(off.sound)}")
del screens[-1]; dlg._watch_screens(); assert listed()

# ---------- no pycaw / COM error: a message, not an exception ----------
def broken(): raise ImportError("No module named 'pycaw'")
rx_audio.list_outputs = broken; dlg.refresh()
check("pycaw" in dlg.status.text() and dlg.status.property("level") == "bad" and dlg.count_note.isHidden(), dlg.status.text())
check(dlg.collect() == before, "the chosen outputs stay despite the error")
rx_audio.list_outputs = lambda: list(devices); dlg.refresh()
check(dlg.status.text() == "" and not dlg.count_note.isHidden(), "the message goes away with a good listing")
dlg._status("Nie udało się zapisać x", "bad"); dlg.refresh()
check("zapisać" in dlg.status.text(), "a late listing does not wipe an unrelated message")
dlg._status("")
ok("refresh and errors")

# ---------- choosing a button on the pad ----------
other = dlg.pick.buttons[""]
other.click(); pump()
check(ctl._capture is not None and "Naciśnij" in other.text(), "the last tile waits for a press")
state(0, mask=BTN(316)); pump(80)                           # PS (captured, not counted as a click)
check(dlg.toggle_button == "ps" and other.text() == "Inny: PS" and other.isChecked() and ctl._capture is None, f"{other.text()}")
check(not ctl._jobs.qsize(), "capture does not switch the mode")
state(0, mask=0)
other.click(); other.click(); pump()                  # a second click cancels
check(ctl._capture is None and dlg.toggle_button == "ps", "a second click ends the waiting")
other.click(); pump(); dlg.hide(); pump()
check(ctl._capture is None, "closing the page cancels the capture")
dlg.show(); dlg.pick.buttons["l2"].click()
check(dlg.toggle_button == "l2" and other.text() == "Inny: wybierz na padzie", "a tile with a button picks it at once")
ok("the mode button")

# ---------- Undo ----------
dlg.undo_btn.click(); pump(); assert listed()
check(dlg.collect() == running and dlg.changes() == 0, "Undo brings back the running values")

# ---------- the list of programs ----------
check(dlg.apps_edit.isHidden() and "19" in dlg.apps_row.desc.text(), dlg.apps_row.desc.text())
dlg.apps_btn.click()
check(not dlg.apps_edit.isHidden(), "the list opens under its row")
dlg.apps.setPlainText("")
check("zawsze" in dlg.apps_row.desc.text() and dlg.collect().allowed_apps == (), "an empty list: always")
dlg.undo_btn.click(); pump(); assert listed()

# ---------- Try: values from the window, not saved yet ----------
dlg.dbl.setValue(500)
dlg.test_btn.click(); pump()
check(tests and tests[-1].double_click_ms == 500 and tests[-1].tv_screen == "TV", "Try uses the values from the page")
check(not dlg.test_btn.isEnabled() and "LG TV (2)" in dlg.test_btn.text(), dlg.test_btn.text())
check(not os.path.exists(C.CONSOLE_PATH), "and saves nothing")
dlg._test_over()
check(dlg.test_btn.isEnabled() and dlg.test_btn.text() == "Wypróbuj na 10 s", dlg.test_btn.text())

# ---------- Save: in effect at once ----------
S.restart = False
dlg.pick.buttons["r2"].click()
dlg.tv_res.set_data("3840x2160"); dlg.tv_scale.set_data(150)
dlg.minimize.buttons[""].click(); dlg.keyboard.click()
start.picture.buttons["pick"].click()
dlg.save_btn.click(); pump()
saved = json.load(open(C.CONSOLE_PATH))
want = {"toggle_button": "r2", "double_click_ms": 500, "tv_width": 3840, "tv_height": 2160, "tv_scale": 150, "minimize": False,
        "minimize_target": "receiver", "keyboard": False, "startup_mode": "pick", "startup_screens": ["MON"], "tv_screen": "TV",
        "off_sound": "Old headphones", "version": rx_console.CONFIG_VERSION}
check({k: saved[k] for k in want} == want, f"console.json: {saved}")
check(ctl.cfg == rx_console.load(C.CONSOLE_PATH) and ctl._trigger and S.restart is False, "the running mode has it already, no restart")
check(dlg.changes() == 0 and dlg.count_note.text() == "Zapisano", dlg.count_note.text())
ok("Save")

# ---------- cannot save: a message, nothing in effect ----------
dlg.dbl.setValue(450)
orig = rx_console.save
def deny(cfg, path): raise PermissionError("access denied")
rx_console.save = deny
dlg.save_btn.click(); pump()
rx_console.save = orig
check("Nie udało się zapisać" in dlg.status.text() and ctl.cfg.double_click_ms == 500 and dlg.changes() == 1, dlg.status.text())
dlg.save_btn.click(); pump()
check(dlg.status.text() == "" and ctl.cfg.double_click_ms == 450, "the next Save works: the old error is gone")

# ---------- the numbers on the real screens ----------
from rx_qt_scenes import Screen
qs = QApplication.screens()[0].geometry()
dlg.screens = [Screen("X", 7, "Offscreen", "", (qs.x(), qs.y(), 100, 100))]
dlg.identify.click(); pump()
check(len(dlg._badges) == 1 and dlg._badges[0].isVisible() and dlg.identify.text() == "Numery są na ekranach…", f"{dlg._badges}")
check(qwait_for(lambda: dlg.identify.text() == "Pokaż numery na ekranach", 5), "they go away after a moment")
dlg._load_screens_now()

# ---------- the link to the sender's idle power-off ----------
dlg.idle_note.linked.emit()
check(dlg.tabs.tabText(dlg.tabs.currentIndex()) == "Nadajnik", "the link opens the Sender page")
print("CONSOLE MODE PAGE OK" if not fails else "FAILED")
sys.exit(1 if fails else 0)
