"""Window: the Console layout - the mode switch, the settings link, the pad navigation, the bind-by-pressing and the exits."""
import os
import sys
import time
from dataclasses import replace

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import BIT, C, F, S, TMP, state, feed
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")

import rx_audio
import rx_cnav
import rx_qt_cpages as pages
import rx_console
import rx_diag
import rx_qt
import rx_settings
from chk import check, qwait_for
from proto import T_IDENT
from rx_console import Console, ConsoleConfig

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
rx_diag.init(C.NUM_PADS)
pump = lambda ms=40: QTest.qWait(ms)

for i, mac in enumerate(("a0:5a:5c:8e:12:41", "a0:5a:5c:3b:77:c2")):
    feed(T_IDENT, i, mac.encode())
    S.alive[i] = True
    state(i, batt=80)
rx_qt.WARM_DELAY_MS = 3_600_000       # no settings form built in the background: it would stall the timed steps below
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720)
win.show()
win.slow_tick()
pump(150)
sh = win.cshell


def ui(**kw):
    rx_settings.apply(replace(rx_settings.cur, ui=replace(rx_settings.cur.ui, **kw)))


# ---------- mode switch: the selection survives, the layout is the one asked for ----------
check(win.ui_mode == "pc", "starts in the PC layout")
win.part = "triangle"
win.set_ui_mode("console", animate=False)
check(win.ui_mode == "console" and win.mode_stack.currentWidget() is sh, "console layout shown")
win.set_ui_mode("pc", animate=False)
check(win.ui_mode == "pc" and win.part == "triangle", "back to PC: the selected pad part is kept")
lay = win.pad_lay
at = lay.indexOf(win.pad)
check(at == lay.indexOf(win.profile_bar) + 1 and lay.stretch(at) == 1,
      "back to PC: the pad drawing is under the profile bar and stretches (not on top, at its size hint)")
win.set_ui_mode("console", animate=False)
win.set_ui_mode("pc", animate=False)
check(lay.indexOf(win.pad) == at and lay.count() == len({lay.itemAt(k).widget() for k in range(lay.count())}),
      "a second round trip: the same place, the drawing is in the layout once")

# ---------- console mode (TV) drives the layout through ui.console_view ----------
ui(console_view="console")
win.console_mode_changed(True)
check(win.ui_mode == "console", "console_view=console: the console mode switches the layout")
win.console_mode_changed(False)
check(win.ui_mode == "pc", "console mode off: back to the previous layout")
ui(console_view="pc")
win.console_mode_changed(True)
check(win.ui_mode == "pc", "console_view=pc: the layout stays")
win.console_mode_changed(False)
ui(console_view="keep")
win.set_ui_mode("console", animate=False)
win.console_mode_changed(True)
win.console_mode_changed(False)
check(win.ui_mode == "console", "console_view=keep: the layout is never changed by the console mode")
ui(console_view="console")

# ---------- tabs: L1 / R1 ----------
sh.open_tabs()
t0 = sh.tab
sh.pad_input("r1")
check(sh.tab == (t0 + 1) % len(pages.TABS), "R1: next tab")
sh.pad_input("l1")
check(sh.tab == t0, "L1: previous tab")
check(sh.source == "pad", "a pad press sets the input source to the pad")
sh.set_source("mouse")
check(sh.source == "mouse", "the mouse takes the focus back")

# ---------- pads: L2 / R2 ----------
slot0 = win.ed.slot
sh.pad_input("r2")
check(win.ed.slot != slot0, "R2: another pad")
sh.pad_input("l2")
check(win.ed.slot == slot0, "L2: back to the first pad")

# ---------- bind by pressing ----------
sh.open_home("remap")
win.part = "cross"
state(0, mask=0, batt=80)
now = time.monotonic()
sh.start_listen()
check(win.listening and sh.listen is not None, "cross starts the listening")
state(0, mask=BIT[304], batt=80)
sh.tick(now + 0.1)
check(sh.listen is None and not win.listening, "a press ends the listening and unlocks the output")
check(win.ed.target_of(sh._src()) is not None, "the pressed button was bound")
state(0, mask=0, batt=80)
sh.start_listen()
sh.finish_listen(None)
check(not win.listening and sh.listen is None, "cancel: no longer listening, output unlocked")
state(0, mask=0, batt=80)

# ---------- Options held cancels, 5 s of silence cancels (pure logic in test_cnav, here the shell wiring) ----------
sh.start_listen()
sh.listen.started = time.monotonic() - rx_cnav.LISTEN_IDLE_S - 1
sh.tick(time.monotonic())
check(sh.listen is None and not win.listening, "no press for 5 s: the listening is cancelled")

# ---------- exit to PC: PS + Options held ----------
win.set_ui_mode("console", animate=False)
nav = win.nav
check(nav.back.need == rx_cnav.PC_BACK, "the return shortcut is PS + Options")
win.set_ui_mode("pc", animate=False)
check(win.ui_mode == "pc", "the PC layout can be restored at any time")
win.close()

# ---------- settings.json round trip of ui.console_view ----------
import json
path = os.path.join(TMP, "cv_settings.json")
rx_settings.save(replace(rx_settings.defaults(), ui=replace(rx_settings.defaults().ui, console_view="keep")), path)
check(rx_settings.load(path).ui.console_view == "keep", "console_view survives a save / load")
json.dump({"ui": {"console_view": "nonsense"}}, open(path, "w"))
check(rx_settings.load(path).ui.console_view == "console", "a bad console_view falls back to the default")

# ---------- the "View and window" page: value rows change the preferences ----------
import rx_qt_cpages as pg
C.SETTINGS_PATH = os.path.join(TMP, "cv_ui_settings.json")
rows = pg._window_rows(win)
check(rows[0].kind == "value" and rows[0].adj is not None, "the window page has ‹ value › rows")
rows[0].adj(1)
check(rx_settings.cur.ui.console_view == "pc", "› changes console_view to the next choice")
pg._window_rows(win)[0].adj(-1)
check(rx_settings.cur.ui.console_view == "console", "‹ goes back")
pg._window_rows(win)[1].adj(1)
check(rx_settings.cur.ui.pads_mode == "fixed" and any(r.text for r in pg._window_rows(win) if r.value.isdigit()), "fixed pad strip shows the count row")
pg._window_rows(win)[1].adj(1)
check(os.path.exists(C.SETTINGS_PATH), "the change is saved to settings.json")

# ---------- quick presses: each one starts from the value the previous one set ----------
ui(pads_mode="fixed", pads_count=2)
win.set_ui_mode("console", animate=False)
sh.open_tabs()
sh.set_tab(pages.TABS.index("settings"))
sh.pad_input("cross")
for _k in range(len(sh.row_list.rows)):
    if sh.row_list.current().text != "Liczba padów":
        sh.pad_input("dpad_down")
for _k in range(3):
    sh.pad_input("dpad_right")
check(rx_settings.cur.ui.pads_count == 5 and sh.row_list.current().value == "5",
      f"three quick presses are three steps, shown at once: {rx_settings.cur.ui.pads_count} / {sh.row_list.current().value}")
ui(pads_mode="dynamic")
win.set_ui_mode("pc", animate=False)

# ---------- no pad: the home bar says so ----------
S.alive[win.ed.slot] = False
check(sh.bar_text(time.monotonic())[0] != "empty", "a pad that is not connected is still edited: no empty state")
pid, S.pad_id[win.ed.slot] = S.pad_id[win.ed.slot], None
check(sh.bar_text(time.monotonic())[0] == "empty", "no pad at all in the slot: the bar shows the empty state")
S.pad_id[win.ed.slot], S.alive[win.ed.slot] = pid, True

# ---------- the Pad tab is the pad view; the circle on the home screen is "Settings"; the sender pill lives in the footer ----------
win.set_ui_mode("console", animate=False)
sh.open_home("remap")
check(any(glyph == sh.footer.hints[1][0] and lab == "Ustawienia" for glyph, lab in sh.footer.hints), "home: the circle button is labelled Settings")
check(win.stage_box.isHidden(), "console layout: the PC sender pill is off the drawing")
check(sh.footer.sender[0].startswith("Nadajnik") and sh.footer.sender[1] != "bad", "the footer shows the sender as online")
sh.open_tabs()
sh.set_tab(pages.TABS.index("pads"))
sh.pad_input("l1")
check(sh.pane == "home" and sh.home_mode == "remap", "L1 onto the Pad tab opens the pad view")
sh.pad_input("circle")
check(sh.pane == "tabs" and pages.TABS[sh.tab] == "pads", "the circle from the pad view returns to the tab it came from")
sh.pad_input("l1")
check(sh.pane == "home", "the Pad tab is entered again from the tabs screen")
check(not sh.cats or pages.TABS[sh.tab] != "pad", "the Pad tab is never left selected on the tabs screen")
sh.pad_input("circle")
win.set_ui_mode("pc", animate=False)
check(not win.stage_box.isHidden(), "back in the PC layout the sender pill is back")
win.set_ui_mode("console", animate=False)

# ---------- the settings form is built in an idle moment, never while a game is in front ----------
import rx_games
win._settings_model = None
real_in_game = rx_games.in_game
rx_games.in_game = lambda: True
sh._warm()
check(win.settings_model_or_none() is None, "a game in front: the settings form is not built")
QTest.qWait(150)
check(win.settings_model_or_none() is None and win._warming is None, "... and no part of it is started either")
rx_games.in_game = real_in_game
sh._warm()
check(win._warming is not None and win.settings_model_or_none() is None, "idle: the form is started, a tab at a time")
check(qwait_for(lambda: win.settings_model_or_none() is not None, 15), "idle: the settings form is built before the first visit to the tab")
check(win.settings_model_or_none().built(), "... completely")

# ---------- shortcuts, metrics and Bluetooth devices are drawn as cards (not plain text lines) ----------
import rx_diag as _rd
import rx_shortcuts as _sc
kr = pages._shortcut_rows(_sc.groups()[0])
check(all(r.kind == "keys" and r.keys and not r.focusable() for r in kr[:len(_sc.groups()[0].items)]), "shortcuts are key rows, not selectable")
check(pages.key_name("ps") == "PS" and pages.key_name("+") == "+", "a key token is shown by its short name, other tokens as they are")
_rd.net.rtt.add(2.5)
head = pages._diag_net()[1]
check(head.kind == "info" and head.big and head.value is not None and head.text.count(":") == 0, "a metric head carries the big value apart from its title")
sh.open_tabs()
sh.set_tab(pages.TABS.index("keys"))
sh.pad_input("cross")
sh.resize(1280, 720)
img = sh.grab().toImage()
check(len({img.pixel(x, y) for x in range(0, img.width(), 9) for y in range(0, img.height(), 6)}) > 8, "the shortcut cards paint")
sh.set_tab(pages.TABS.index("diag"))
img = sh.grab().toImage()
check(len({img.pixel(x, y) for x in range(0, img.width(), 9) for y in range(0, img.height(), 6)}) > 8, "the metric cards paint")
