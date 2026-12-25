"""Window, Console layout: a button pressed for something else (binding, the Test view, pairing, another window) and still held
afterwards does not act on the window; messages reach the footer; pairing keeps the pads locked when the window loses focus."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import pairing
import rx_console, rx_pairing, rx_qt, rx_qt_cshell, rx_qt_tv
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)
CROSS, L1, R1 = BIT[304], BIT[310], BIT[311]

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
rx_qt.WARM_DELAY_MS = 3_600_000
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); win.activateWindow(); pump(150)
win.set_ui_mode("console"); win.activateWindow(); pump(200)
win.live_timer.stop()                    # the test makes the 30 Hz steps itself
sh, nav = win.cshell, win.nav
check(nav.target() is win, "the pad controls the window")


def step(mask: int = 0) -> None:
    state(0, mask=mask)
    win.live_tick()


# ---------- binding by pressing ----------
win.part = "circle"
step(); sh.start_listen(); win.live_tick()
step(CROSS)
check(sh.listen is None and win.ed.target_of("circle") == "cross", "the press is bound")
for _ in range(3):
    win.live_tick()
check(sh.step == rx_qt_cshell.PICK, "the same press, still held, does not open the next assignment")
step(); step(CROSS)
check(sh.step == rx_qt_cshell.TARGET, "a new press does")
sh.end_assign(); step()

# ---------- picking the console mode button in the settings ----------
import rx_qt_cdlg, rx_qt_cpages as pages
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings"))
sh.cat_list.sel = 1 + pages.SETTINGS_PAGES.index("Tryb konsoli"); sh._show_cat()
sh.focus, sh.row_list.sel = "rows", next(i for i, r in enumerate(sh.row_list.rows) if r.kind == "pick")
form = rx_qt_cdlg.model(win)
step(); step(CROSS)
check(rx_console.ctl.capturing(), "cross on the row waits for a button")
step(); step(R1); win.live_tick()
check(form.toggle_button == "r1", "R1 is taken as the button")
check(pages.TABS[sh.tab] == "settings" and sh.focus == "rows", "... and does not also go to the next tab, which would drop the choice")
check(rx_qt_cdlg.dirty(win), "a picked button is an unsaved change")
step(); step(CROSS); step()
rx_qt_cdlg.stop(win)
check(not rx_console.ctl.capturing(), "leaving the settings ends the pick")
sh.open_home("remap"); step()

# ---------- leaving the Test view with L1 + R1 ----------
sh.open_home("test"); win.live_tick()
before = win.ed.quick_vpad()
step(L1 | R1)
win.exit_hold = time.monotonic() - 9
win.live_tick()
check(win.view != "test", "L1 + R1 held leaves the Test view")
win.live_tick()
check(win.ed.quick_vpad() == before, "R1, still held, does not change (and save) the virtual pad kind")
step()

# ---------- pairing ----------
sh.open_tabs()
now = time.monotonic()
session = rx_pairing._Session(pairing.new_session(), pairing.new_nonce(), pairing.Party(), now, now, now, peer=("127.0.0.1", 1),
                              state=rx_pairing.Status(rx_pairing.ARMED))
rx_pairing._cur = session
rx_pairing._block(session)
win.sync_block()                         # what every activation change does
check(S.states[0].blocked, "the window losing or getting the focus does not give the pad back to the game during pairing")
step(CROSS)
rx_pairing._unblock(session); rx_pairing._cur = None
check(not S.states[0].blocked, "the end of the session does")
win.live_tick()
check(sh.focus == "cats", "the last press of the sequence, still held, does not act on the window")
step()
pump(round(rx_qt_tv.PAIR_SETTLE_S * 1000) + 50)      # the pads navigate again a moment after a pairing
win.live_tick()

# ---------- another window in front, a hidden window ----------
target = nav.target
nav.target = lambda: None
step(CROSS)
nav.target = target
win.live_tick()
check(sh.focus == "cats", "a button held since another window was in front is no press")
step()
win.hide(); state(0, mask=CROSS); win.show(); win.live_timer.stop(); win.activateWindow(); pump(60)
nav.target = lambda: win
win.live_tick()
check(sh.focus == "cats", "a button held while the hidden window appears is no press")
step(); step(CROSS)
check(sh.focus == "rows", "after a release the pad works again")
nav.target = target
step()

# ---------- messages ----------
sh.open_home("remap")
win.note("saved", "ok"); sh._footer()
check(sh.footer.note == "saved", "a message of the window (Save, an update) shows in the Console footer")
sh._flash("own", "ok")
check(sh.footer.note == "own", "the shell's own message shows on the home screen too")
sh.flash, win.note_until = None, 0.0
sh._footer()
check(sh.footer.note == "", "and goes away")
check(rx_qt_cshell._sentence("SIEĆ I SERWER DSU") == "Sieć i serwer DSU", "a heading as a sentence keeps the abbreviations")
check(rx_qt_cshell._sentence("AKCJE: PS + PRZYCISK") == "Akcje: PS + przycisk", "also in the middle")

# ---------- the Settings icon in full screen ----------
win.set_ui_mode("pc"); win.set_fullscreen(True); pump(60)
QTest.mouseClick(win.settings_btn, Qt.MouseButton.LeftButton); pump(60)
check(win.settings_dlg is not None and not win.settings_dlg.embedded, "in full screen the settings are a window of their own")
check(not win.settings_btn.isChecked(), "so the icon does not stay lit")
win.settings_dlg.close()
sys.exit(1 if fails else 0)
