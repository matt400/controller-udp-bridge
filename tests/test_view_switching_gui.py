"""Window: moving between the views, the side panel and the layouts - the editor opened from Test / Details, the Console layout
and back, a panel opened on a hidden page, the settings page across full screen, a resized Test panel, a minimised window."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, S, TMP, state
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")

import rx_audio
import rx_console
import rx_diag
import rx_qt
import rx_qt_tokens as T
from chk import check, fails
from rx_console import Console, ConsoleConfig
from rx_qt_style import px
from proto import PK_XBOX

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda *a, **k: None
pump = lambda ms=60: QTest.qWait(ms)
rx_diag.init(C.NUM_PADS)              # the Details view has a page per record

win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.settings.setValue("window_mode", "size")
win.settings.setValue("window_size", "1280x720")
win.resize(1280, 720)
win.show()
win.activateWindow()
pump(150)
S.alive[0] = True
S.want[0].set()
state(0, batt=80)
win.slow_tick()
pump()


def on_edge() -> bool:
    """Whether the side panel lies inside the work area, on its right edge."""
    return win.right_col.isVisible() and win.right_col.geometry().right() + 1 == win.work.width()


# ---------- the editor opened from the Test view and from the Details ----------
win.set_view("test")
pump()
win.profile_bar.edit_btn.click()
pump()
check(win.view == win.edit_view and win.panel_page == "edit", "Edit in the Test view leaves the test and opens the editor")
win.right_col.close_btn.click()
pump()
check(not win.right_col.isVisible() and win.panel_page is None, "and the editor closes")
win.set_view("test")
win.on_create("fromtest.exe", True)
check(win.view == win.edit_view and win.panel_page == "edit", "so does a profile created in the Test view")
win.close_panel()
win.set_view("details")
win.on_part("cross")
check(win.view == win.edit_view and win.pad.isVisible() and not win.details_view.isVisible() and win.part == "cross",
      "a remap chip in the Details brings the pad back")
win.close_panel()

# ---------- the Console layout and back ----------
win.set_view("details")
win.set_ui_mode("console", animate=False)
win.set_fullscreen(True)
pump()
check(win.pad.isVisible(), "the pad is drawn in the Console layout entered from the Details, also after F11")
win.set_fullscreen(False)
win.set_ui_mode("pc", animate=False)
pump()
check(win.pad.isVisible() and not win.details_view.isVisible() and win.view != "details", "back: the pad alone, not pad + Details")

check(win.part is None, "nothing is selected in the PC layout")
win.set_ui_mode("console", animate=False)
check(win.part is not None, "the Console layout has a cursor")
win.set_view("test")
win.set_view("out")
win.set_ui_mode("pc", animate=False)
check(win.part is None and win.pad.selected is None and win.panel_page is None, "its cursor is not a selection of the PC layout")

win.on_part("cross")
win.set_ui_mode("console", animate=False)
win.part = "r1"                        # moved with the pad (the shell writes it there)
win.set_ui_mode("pc", animate=False)
check(win.pad.selected == "r1" and win.part_page.name == "r1", "the editor follows the part selected in the Console layout")
win.close_panel()
win.open_editor()
check(win.pad.selected is None and win.part_page.name is None, "Edit after closing the panel: no part marked, none in the editor")
win.close_panel()

# ---------- a panel opened while its page is hidden ----------
win.diag_btn.setChecked(True)
pump()
win.open_panel("edit")
pump()
win.diag_btn.setChecked(False)
pump()
check(on_edge(), f"a panel opened behind the Diagnostics is in its place: {win.right_col.geometry()} in {win.work.size()}")
win.close_panel()

# ---------- Settings from the tray menu while the window is hidden ----------
win.hide()
win._tray_settings()
pump()
check(win.isVisible() and win.settings_dlg.isVisible(), "the settings are a page of the window: the window comes up with them")
low = win.settings_dlg.low_pct
low.setValue(33)
win._tray_settings()
pump()
check(low.value() == 33, "asked for again while the page is open: its unsaved edits stay")
win.close_settings()
win.open_settings()
pump()
check(low.value() != 33, "closed and opened: the values in force")
win.close_settings()

# ---------- the settings page, full screen, the settings again ----------
win.open_settings()
pump()
check(win.main_stack.currentWidget() is win.settings_dlg, "the settings page is open")
win.set_fullscreen(True)
win.open_settings()
pump()
check(win.main_stack.currentWidget() is win.work, "the page replaced by a window leaves the pad view, not the Diagnostics")
win.settings_dlg.close()
win.set_fullscreen(False)
pump(300)

# ---------- the bar under the pad after a change of scale ----------
win.set_view("test")
win.resize(900, 650)
pump()
check(bool(win.home_bar._compact), "a narrow window: the bar has two rows")
two_rows = lambda: 2 * px(T.PC.footer) + px(T.PC.gap)
win.home_bar.setFixedWidth(win.home_bar.width())        # full screen changes the scale before the width follows
win.set_fullscreen(True)
check(win.home_bar.height() == two_rows(), f"full screen: two rows high, not squashed into one ({win.home_bar.height()} / {two_rows()})")
check(win.fs_btn.toolTip() == "Wyjdź z pełnego ekranu (F11)", "the full screen button offers the way back")
win.home_bar.setMinimumWidth(0)
win.home_bar.setMaximumWidth(16777215)
win.set_fullscreen(False)
pump(300)

# ---------- the Test panel's width follows the window ----------
win.resize(1100, 700)
pump()
check(win.right_col.width() == px(T.PC.editor) and on_edge(), "a small window: the Test panel is as narrow as the editor")
win.resize(1900, 900)
pump()
check(win.right_col.width() == px(T.PC.editor_wide) and on_edge(), "a big one: it widens without reopening")
win.resize(1100, 700)
pump()
check(win.right_col.width() == px(T.PC.editor) and on_edge(), "and narrows again")
win.set_view("out")

# ---------- a minimised window comes back ----------
win.showMinimized()
pump()
win.bring_to_front()
pump(400)
check(not win.isMinimized() and win.isVisible(), "bringing a minimised window to the front restores it")

# ---------- the sender's address in its tooltip ----------
S.sender_online = lambda now=None: True
S.peer = ("192.168.1.5", 5005)
win.slow_tick()
S.peer = ("192.168.1.9", 5005)
win.slow_tick()
check("192.168.1.9" in win.sender.toolTip(), "a sender that changed its address")

# ---------- the way out of the test, the Details before the first measurement ----------
win.set_view("test")
check("dowolnym" in win.test_exit.toolTip(), "no master set: any pad ends the test, and the hint says so")
win.set_view("details")
page = win.details_view.pages[0]
page.refresh(0.0)
check(all(w.isHidden() for row in page.legend_rows.values() for w in row), "no measurement: no empty legend rows")

# the connection pills at the larger scale of full screen
narrow = page.pills.width()
win.apply_scale(1.35)
check(page.pills.width() == round(narrow * 1.35), "the pills grow with the scale, so none is dropped")
sh = win.cshell
check([w.maximumHeight() for w in (sh.footer, sh.strip, sh.bar)] == [px(T.CONSOLE.footer), px(T.CONSOLE.pad_strip), px(62)],
      "the Console layout's fixed heights grow with it: the tiles' lines do not run into each other")
win.apply_scale(1.0)
narrow = [w.maximumWidth() for w in (sh.cat_list, sh.changes, sh.test_side, win.rail)]
win.apply_scale(1.35)
check([w.maximumWidth() for w in (sh.cat_list, sh.changes, sh.test_side, win.rail)] == [round(w * 1.35) for w in narrow],
      "... and the widths of its columns and of the editor's section list grow with it, so no text is cut")
win.apply_scale(1.0)

# ---------- an offline pad, a pad without its address yet ----------
import rx_known
import rx_master
import rx_profiles as P
import rx_qt_cpages as pages
import rx_settings

rx_known.remember("aa:bb:cc:dd:ee:02")
win.slow_tick()
check(S.ghost[1] == "aa:bb:cc:dd:ee:02", "the known pad stands in the free slot")
win.select_pad(1)
page = win.details_view.pages[1]
page.refresh(0.0)
check(page.mac.text() == "AA:BB:CC:DD:EE:02" and any(f.value == "AA:BB:CC:DD:EE:02" for f in page.grid._sig),
      "the Details of an offline pad show its address")
win.select_pad(0)
win.set_view("out")
check(S.pad_id[0] is None and not rx_master.is_master(0), "the connected pad has not sent its address yet")
win.toast.hide_note()
win.cards[0].toggle_master()
check(win.note_text == ("Pad 1 nie przysłał jeszcze identyfikatora (MAC) - spróbuj za chwilę", "bad") and win.toast.isVisible(),
      "the crown says why this pad cannot be the master")

# ---------- a chip of a stick's press ----------
win.ed.set_stick_click("left", "cross")
win.on_edit()
chip = next(c for c in win.chips.chips if c.src == "l3")
win.chips.picked.emit(chip.src)
check(win.part == "left_stick" and win.pad._focus() == "l3" and win.part_page.stack.currentIndex() == 2,
      "the chip of L3 selects the left stick, like a click on it")
win.revert()
win.close_panel()

# ---------- Console rows whose save fails ----------
def refused(*_a, **_k):
    return False, "disk full"


real = rx_settings.update, P.set_drift
rx_settings.update, P.set_drift = refused, refused
win.note_text = None
pages._set_ui(win, pads_mode="fixed")
check(win.note_text == ("disk full", "bad"), "a window preference that could not be saved")
win.note_text = None
pages._clear_drift(win, 0)
check(win.note_text == ("disk full", "bad"), "a drift correction that could not be removed")
rx_settings.update, P.set_drift = real

# ---------- the pad's kind arrives after its id ----------
win.ed.set_button("cross", "circle")
win.on_edit()
S.pad_kind[win.ed.slot] = (PK_XBOX, 0)
win.live_tick()
check([c.text for c in win.chips.chips] == ["A → B"], "the remap chips take the names of the pad's kind")
S.pad_kind[win.ed.slot] = None
win.live_tick()
win.revert()

# ---------- the first click of a delete belongs to the profile it was made on ----------
win.on_create("one.exe", False)
win.on_create("two.exe", False)
remove = win.profile_bar.remove
remove.click()
win.on_profile(next(k for k, _n, _u in win.ed.profiles() if k.endswith("@one.exe")))
remove.click()
check(any(k.endswith("@one.exe") for k, _n, _u in win.ed.profiles()), "another profile chosen: Delete asks again")
remove.click()
check(not any(k.endswith("@one.exe") for k, _n, _u in win.ed.profiles()), "the second click deletes it")
win.ed.set_button("cross", "circle")
win.on_edit()
win.changes_page.reset.click()
win.on_profile(next(k for k, _n, _u in win.ed.profiles() if k.endswith("@two.exe")))
win.ed.set_button("l1", "r1")
win.on_edit()
win.changes_page.reset.click()
check(bool(win.ed.changes()), "... Delete all too")
win.changes_page.reset.disarm()

# ---------- another pad picked in the Details and in the Diagnostics ----------
S.alive[1] = True
S.want[1].set()
state(1, batt=70)
win.slow_tick()
win.slow_timer.stop()                  # what is on screen before the next slow pass
win.details_view.pages[1].name.setText("")       # as built: the page is filled only by a refresh
win.set_view("details")
win.select_pad(1)
check("2" in win.details_view.pages[1].name.text(), "the Details of a pad shown for the first time are filled at once")
win.set_view("out")
win.select_pad(0)
win.diag_btn.setChecked(True)
win.select_pad(1)
check(win.cards[1].lat.text() != "", "so is the latency on its card in the Diagnostics")
win.diag_btn.setChecked(False)
win.select_pad(0)
win.slow_timer.start()

# started in full screen: the button's hint
win.settings.setValue("fullscreen", True)
win.settings.sync()
again = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
check(again.fs_btn.toolTip() == "Wyjdź z pełnego ekranu (F11)", "started in full screen: the button offers the way back")
sys.exit(1 if fails else 0)
