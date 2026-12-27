"""Window: the profile UX - the status line of the pad tiles, the section rail with change counts, the pad details in the
Diagnostics, the toast (switch with undo, offer of a game profile) and the create-then-edit flow."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, FG, S, TMP, state, store
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
C.GAME_PROFILES = True

import rx_audio
import rx_autonote
import rx_console
import rx_games
import rx_profsrc
import rx_qt
from chk import check, qwait_for
from rx_console import Console, ConsoleConfig

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
pump = lambda ms=60: QTest.qWait(ms)

win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720)
win.show()
win.activateWindow()
pump(150)
S.alive[0] = True
S.want[0].set()
state(0, batt=80)
win.slow_tick()
pump()

# ---------- the tile's status line and its explanation ----------
tile = win.strip.tiles[0]
check(tile.data.src.kind == rx_profsrc.PAD and tile.data.src.state == rx_profsrc.WAITING,
      "a pad whose sender has not answered: its own profile, waiting")
check("nadajnik" in tile.toolTip(), "the tooltip tells why the dot is amber")
S.sender_info[0] = (1, 0, "")
win.slow_tick()
check(tile.data.src.state == rx_profsrc.APPLIED and "nadajnik" not in tile.toolTip(), "the sender answered: applied, no waiting note")
check(tile.grab().width() > 0, "the tile paints")

# ---------- a game switches the profile: the tile and the toast ----------
exe = "eldenring.exe"
store.save(S.game_key(S.profile_key(0), exe), {"buttons": {"cross": "circle"}})
rx_autonote.reset()
FG[0] = "explorer.exe"
rx_games.poll_once()
FG[0] = exe
rx_games.poll_once()
win.slow_tick()
pump()
check(tile.data.src.kind == rx_profsrc.GAME and tile.data.src.exe == exe, "the tile shows the game profile, chosen automatically")
check(win.toast.isVisible() and win.toast.tag == f"switch:0:{exe}", "the switch toast is up")
win.toast.buttons[0][1].click()
pump()
check(S.active[0] == S.profile_key(0) and win.toast.tag == "note" and exe in win.toast.text.text(),
      "Undo: back on the pad profile, a message says what it did")
FG[0] = "python.exe"                # on Windows the notice is read with the receiver's own window in front ...
rx_games.poll_once()
FG[0] = exe                         # ... and the undo has to hold when the game comes back
rx_games.poll_once()
win.slow_tick()
check(tile.data.src.kind == rx_profsrc.PAD and tile.data.src.undone and "cofnięty" in tile.toolTip(),
      "back in the game: still the pad profile, the tooltip says why")
S.auto_off.clear()
win.toast.hide_note()

# ---------- the line above the profile list, with this window over the running game ----------
base, own = S.profile_key(0), S.game_key(S.profile_key(0), exe)
rx_games.W.running_exes = lambda: {exe, "bare.exe", "python.exe"}
FG[0] = "explorer.exe"
rx_games.poll_once()
win.close_panel(); win.ed.select(base); win.slow_tick()
bar = win.profile_bar
check("Brak gry" in bar.now.text() and not bar.offer.isVisible(), f"desktop: no game ({bar.now.text()})")
FG[0] = exe
rx_games.poll_once(); win.slow_tick()
FG[0] = "python.exe"
rx_games.poll_once(); win.slow_tick(); pump()
check(S.active[0] == own and exe in bar.now.text() and bar.now.property("level") == "ok",
      f"this window over the game: its profile is still in use and the line says so ({bar.now.text()})")
check(win.ed.key == own and bar.state.property("level") == "ok", "the list shows the game's profile by itself")
FG[0] = "explorer.exe"
rx_games.poll_once(); win.slow_tick()
check(win.ed.key == base and S.active[0] == base, "the desktop: the list goes back to the pad's profile")
win.open_editor()
FG[0] = exe
rx_games.poll_once(); win.slow_tick()
check(win.ed.key == base and bar.state.property("level") == "warn", "an open editor keeps its profile, the pill says it is not in use")
win.close_panel()
FG[0] = "bare.exe"
rx_games.poll_once()
FG[0] = "python.exe"
rx_games.poll_once(); win.slow_tick(); pump()
check("bare.exe" in bar.now.text() and bar.offer.isVisible() and bar.now.property("level") == "warn", "a game without a profile: the button")
bar.offer.click(); pump(200)
check(win.ed.key == S.game_key(base, "bare.exe") and S.active[0] == win.ed.key, "the button makes the profile and it is in use at once")
check(not bar.offer.isVisible() and bar.now.property("level") == "ok", f"the line follows ({bar.now.text()})")
win.on_delete(); win.close_panel(); rx_games.recent.clear(); rx_autonote.reset(); win.toast.hide_note()
FG[0] = "explorer.exe"
rx_games.poll_once(); win.ed.select(base); win.slow_tick()

# ---------- two things at once: the switch first, the offer after it ----------
S.alive[1] = True
S.want[1].set()
S.sender_info[1] = (1, 0, "")
state(1, batt=70)
rx_autonote.reset()
FG[0] = "explorer.exe"
rx_games.poll_once()
FG[0] = exe
rx_games.poll_once()
win.slow_tick()
pump()
check(win.toast.tag == f"switch:0:{exe}", "the switch toast comes first")
win.slow_tick()
check(win.toast.tag == f"switch:0:{exe}", "a notice that is up is not replaced")
win.toast.hide_note()
win.slow_tick()
pump()
check(win.toast.tag == f"offer:1:{exe}", "then the offer for the pad that has no profile")
win.toast.hide_note()
S.alive[1] = False
S.want[1].clear()

# ---------- a game without a profile: the offer creates it and opens the editor ----------
FG[0] = "explorer.exe"
rx_games.poll_once()
FG[0] = "newgame.exe"
rx_games.poll_once()
win.slow_tick()
pump()
check(win.toast.isVisible() and win.toast.tag == "offer:0:newgame.exe", "a game without a profile: the offer")
win.toast.buttons[0][1].click()
pump(300)
check(win.ed.key == S.game_key(S.profile_key(0), "newgame.exe"), "the new profile is the one in the editor")
check(win.panel_page == "edit" and win.right_col.isVisible(), "creating a profile opens the editor at once")
win.close_panel()
win.diag_btn.setChecked(True)
win.on_create("fromdiag.exe", True)
pump(300)
check(not win.diag_btn.isChecked() and win.right_col.isVisible(), "... also when the Diagnostics were open")
win.on_delete()
win.on_profile(S.game_key(S.profile_key(0), "newgame.exe"))
win.open_editor()

# ---------- the toast waits while the window is not in front ----------
rx_autonote.reset()
rx_autonote._queue.append(rx_autonote.Note(rx_autonote.SWITCHED, 0, exe, __import__("time").monotonic()))
win.toast.hide_note()
win.isActiveWindow = lambda: False          # type: ignore[method-assign]
win.slow_tick()
check(not win.toast.isVisible() and len(rx_autonote._queue) == 1, "behind a game: nothing shown, the note kept")
del win.isActiveWindow
win.slow_tick()
check(win.toast.isVisible() and win.toast.tag == f"switch:0:{exe}", "back in front: the kept note is shown")

# ---------- the Console layout covers the notice: it waits for the PC layout ----------
win.toast.hide_note()
rx_autonote._queue.append(rx_autonote.Note(rx_autonote.SUGGEST, 0, "waits.exe", 0.0, S.profile_key(0)))
win.set_ui_mode("console", animate=False)
win.slow_tick()
check(len(rx_autonote._queue) == 1 and not win.toast.tag, "Console layout: the offer is kept")
win.set_ui_mode("pc", animate=False)
win.slow_tick()
check(win.toast.isVisible() and win.toast.tag == "offer:0:waits.exe", "back in the PC layout: the offer is shown")

# ---------- a message while the editor (with the status line) is closed ----------
win.close_panel()
win.on_create("", True)
check(win.toast.isVisible() and win.toast.text.text() == win.note_text[0], "the refusal is shown as a notice")
check([n.exe for n in rx_autonote._queue] == ["waits.exe"], "the offer it covered goes back to the queue")
win.toast.hide_note()
rx_autonote.reset()
win.open_panel("edit")
win.note("x", "ok")
check(not win.toast.isVisible() and win.status.text() == "x", "with the editor open the status line is enough")

# ---------- the section rail counts the changes of each section ----------
win.open_panel("edit")
win.ed.set_slot(0)
win.ed.select(S.profile_key(0))
win.ed.set_button("square", "triangle")
win.on_edit()
pump()
by = win.ed.change_counts()
check(sum(by.values()) == len(win.ed.changes()), f"counts add up to the list of changes: {by}")
check(win.rail.counts[4] == len(win.ed.changes()) and win.rail.counts[0] == by["part"], "the rail shows the counts")
win.rail.picked.emit(2)
pump(250)
check(win.tabs.currentWidget() is win.gyro_page and win.rail.current == 2, "a click on the rail changes the page")
check(not win.tabs.tabBar().isVisible(), "the old tab pills are hidden")
check(win.rail.grab().width() > 0, "the rail paints")

# ---------- the new-profile form stays inside the window ----------
bar = win.profile_bar


def settled() -> None:
    """Wait until the "new profile" button stops moving: the bar may re-arrange its rows a few events after a resize."""
    seen: list[object] = []

    def still() -> bool:
        seen.append(bar.add.mapTo(bar.form_host, bar.add.rect().bottomLeft()))
        return len(seen) > 10 and len(set(map(str, seen[-10:]))) == 1

    pump()
    check(qwait_for(still, 20), "the layout settles after the resize")


for size in ((1180, 760), (1920, 1040), (1000, 700)):
    win.resize(*size); settled()
    bar._open_new(); pump()
    inside = bar.form_host.rect().contains(bar.form.geometry())
    under = bar.form.y() >= bar.add.mapTo(bar.form_host, bar.add.rect().bottomLeft()).y()
    check(inside and under, f"{size}: the form is under its button, inside the window: {bar.form.geometry().getRect()}")
    bar.close_new()

# ---------- the pad details live in the Diagnostics ----------
win.show_diag(False)
win.diag_btn.setChecked(False)
win.select_pad(0)
win._tile_clicked(0)
pump()
check(win.diag_btn.isChecked() and win.main_stack.currentIndex() == 1, "a click on the selected tile opens the Diagnostics")
check(win.details_stack.isVisibleTo(win.diag_page) and win.details_stack.currentIndex() == 0, "the pad's card is in them")
win._tile_clicked(0)
pump()
check(not win.diag_btn.isChecked() and win.main_stack.currentIndex() == 0, "another click closes them")
check(win.right_stack.count() == 2, "the side panel has only the editor and the Test view")

# ---------- a countdown in the notice ----------
win.toast.can_animate = lambda: True
win.toast.show_note("note", "20 s", [], 6)
win.toast.anim.stop()
win.toast.fx.setOpacity(1.0)
win.toast.show_note("note", "19 s", [], 6)
check(win.toast.text.text() == "19 s" and win.toast.fx.opacity() == 1.0 and win.toast.anim.state().name == "Stopped",
      "a new text of the notice on screen replaces the old one without blinking")
win.toast.hide_note()
print("PROFILE UX GUI OK")
