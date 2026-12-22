"""Window: errors found by reading the window code. A log entry that quotes the network is never shown as an HTML tooltip (an <img>
on a network share would hand over the user's NTLM hash), a pad that connects while another window has the focus is still
drawn, a tilt calibration is loaded for each pad, settings the sender holds from another computer can be given back to
sender.toml, a mouse click on a Console row acts at once, and a confirmation or a calibration does not outlive its page.
    python3 tests/test_window_edges_gui.py receiver"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from dataclasses import replace
from PySide6.QtCore import Qt
from PySide6.QtGui import Qt as QtGui
from PySide6.QtTest import QTest
import rx_events as ev, rx_hm, rx_hm_update, rx_qt, rx_qt_log, rx_qt_pad, rx_sender_cfg, rx_settings
from chk import check, fails, qwait_for
from rx_gstick_io import runner
from rx_qt_gstick import TiltSection
from rx_qt_sendercfg import SenderCfgPanel

C.cfg["tray"] = False
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.show()
QTest.qWait(40)

# ---------- the log tooltip ----------
EVIL = '<img src="file:///nx/poc.png">'
ev.clear()
ev.info("Aktualizacja: " + EVIL)
model = rx_qt_log.LogModel()
model.reset(ev.since(0))
tip = model.data(model.index(0), Qt.ItemDataRole.ToolTipRole)
check("<img" not in tip and "nx/poc.png" in tip and QtGui.mightBeRichText(tip), "a log entry with <img>: the tooltip shows it as text")
check(EVIL in model.data(model.index(0), Qt.ItemDataRole.DisplayRole), "the copied line keeps the original text")


# ---------- a pad drawn while the window is in the background ----------
class Background:
    """The top-level window of a view when another program has the focus."""

    @staticmethod
    def isActiveWindow():
        return False


view = rx_qt_pad.PadView()
view.show()
view.set_pad(0, "dualsense")
view.tick(100.0)
view.window = lambda: Background
view.set_pad(1, "xbox")
for k in range(40):
    view.tick(101.0 + k * 0.033)
stopped = view.t
check(view.t - view._appeared >= rx_qt_pad.APPEAR_S, "the fade-in ends although the window has no focus: the pad is visible")
view.tick(200.0)
check(view.t == stopped, "after it nothing is animated in the background")

# ---------- a tilt calibration on two pads ----------
S.pad_id[:2] = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"        # the settings are kept per pad
tilt = TiltSection()
FLAT, TILTED = (0.0, 1.0, 0.0), (0.0, 0.8, 0.6)


def calibrated(slot, center):
    """What the engine thread does at the end of a calibration."""
    runner.set_config(slot, replace(runner.config(slot), center=center))
    runner.cal_msg[slot] = True


runner.calibrate(0)
tilt.tick()
calibrated(0, FLAT)
tilt.tick()
check(tilt.cfg.center == FLAT, "pad 1: the panel holds the new center")
tilt.set_slot(1)
calibrated(1, TILTED)
tilt.tick()
check(tilt.cfg.center == TILTED, f"pad 2 right after it: the panel holds pad 2's center ({tilt.cfg.center})")
runner.cal_msg[1] = None                      # calibrated again within the few seconds the note is shown
tilt.tick()
calibrated(1, FLAT)
tilt.tick()
check(tilt.cfg.center == FLAT, "the same pad calibrated twice in a row: the second center")

# ---------- settings the sender holds from another computer ----------
panel = SenderCfgPanel()
KEYS = ("stick_deadzone", "tap_max_move")
S.sender_cfg.clear()
for name, value, base in ((KEYS[0], 9, 3), (KEYS[1], 77, 40)):
    S.sender_cfg[name] = rx_sender_cfg.Row(value, base, True, 0, 0.0)
S.sender_cfg_gen += 1
resets = []
rx_sender_cfg.reset = resets.append
panel.load(rx_settings.SenderConfig())
row = panel.rows[KEYS[0]]
check(row.value() == 9 and row.reset.isVisibleTo(row.widget), "a value set from another computer is shown and can be reset")
row.reset.click()
check(row.value() == 3 and not row.reset.isVisibleTo(row.widget), "after the click: the sender.toml value")
panel.edited(KEYS[0], 5)
panel.send_dropped()
check(resets == [] and panel.collect().values == {KEYS[0]: 5}, "a new choice after the reset wins")
panel.reset_all_btn.click()
panel.send_dropped()
check(sorted(resets) == sorted(KEYS) and not panel.collect().values, f"everything back to sender.toml: {resets}")
panel.send_dropped()
check(len(resets) == len(KEYS), "sent once")
panel.stop()

# ---------- the HIDMaestro check that takes long before its download starts ----------
dlg = win._new_settings(True)
gate = threading.Event()
rx_hm.need_dotnet = lambda: True
rx_hm.recheck_dotnet = lambda: gate.wait(5) and False
rx_hm_update.refresh = lambda: None
dlg.vpad_check.click()
dlg._vpad_state()
check(dlg._hm_timer.isActive() and not dlg.vpad_check.isEnabled(), "still checking: the state goes on being refreshed")
gate.set()
check(qwait_for(lambda: not dlg._hm_busy), "the check ends")
dlg._vpad_state()
check(not dlg._hm_timer.isActive() and dlg.vpad_check.isEnabled(), "the refreshing stops with it")

# ---------- the Console layout ----------
S.alive[0] = True
win.set_ui_mode("console", animate=False)
shell = win.cshell
shell.open_tabs()
shell.set_tab(rx_qt.ConsoleShell.__init__.__globals__["pages"].TABS.index("system"))
shell.refresh(time.monotonic())
acted = []
i = next(k for k, r in enumerate(shell.row_list.rows) if "F11" in r.text)
shell.row_list.rows[i].act = lambda: acted.append(1)
QTest.mouseClick(shell.row_list, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, shell.row_list.row_rect(i).center().toPoint())
check(acted == [1], "the first mouse click on a row after a change of the tab acts")
shell.row_list.armed = "Wyłącz pad"
shell._show_cat()
check(shell.row_list.armed is None, "a waiting confirmation ends with its category")
check(shell.cal.start("drift", 0) == "" and shell.cal.active(), "a drift measurement started from the Console layout")
win.set_ui_mode("pc", animate=False)
check(not shell.cal.active(), "leaving the layout ends it")
sys.exit(1 if fails else 0)
