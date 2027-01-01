"""Settings window: what it shows and saves follows the running receiver - pairing becomes possible while it is open, a master
claimed on the pad survives a later Save, timers go on after hide / show, a failed save is retried in full, a restored backup is
not overwritten, and values nobody touched are saved unchanged.
    python3 tests/test_settings_live_gui.py receiver"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from dataclasses import replace
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
import rx_audio, rx_console, rx_hm_update, rx_i18n, rx_master, rx_pairing, rx_qt, rx_settings
from proto import T_IDENT
from chk import check, fails, qwait_for

A, B = "aa:aa:aa:aa:aa:01", "bb:bb:bb:bb:bb:02"
pump = lambda ms=60: QTest.qWait(ms)
rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
F.pulse = lambda *_a, **_k: None
rx_qt.WARM_DELAY_MS = 3_600_000
restarts = []
rx_qt.MainWindow.restart = lambda self, *_a, **_k: restarts.append(1)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini")); win.show(); pump()
win.open_settings(); pump()
d = win.settings_dlg

# ---------- the pairing block follows the sender ----------
check(not d.pair_btn.isEnabled() and "offline" in d.pair_row.desc.text(), "no sender: pairing cannot start, with the reason")
feed(T_IDENT, 0, A.encode()); feed(T_IDENT, 1, B.encode()); state(0); state(1)
S.peer, S.peer_since, S.last_pkt = ("10.0.0.2", 5005), time.monotonic() - 60, time.monotonic()
check(rx_pairing.refusal() is None, "the sender is there now")
qwait_for(lambda: d.pair_btn.isEnabled(), 3.0)
check(d.pair_btn.isEnabled() and "offline" not in d.pair_row.desc.text(), "the open page allows pairing without being reopened")
key, C.KEY = C.KEY, b""
win.close_settings(); win.open_settings()
check("HMAC" in d.sec_now.text(), "opening the page again re-checks the findings")
C.KEY = key
qwait_for(lambda: "HMAC" not in d.sec_now.text(), 3.0)
check("HMAC" not in d.sec_now.text(), "a finding that is gone disappears while the page is open")

# ---------- a master claimed on the pad after a Save ----------
d.master_pad.set_data(A); d.master_pad.changed.emit(A); d._save()
check(rx_settings.cur.master.pad == A, "the picked master is saved")
rx_master.set_master(1)
d.sens.slider.setValue(d.sens.slider.value() + 1); d._save()
check(rx_settings.cur.master.pad == B, "a later Save of the mouse keeps the master claimed on the pad")

# ---------- hide / show ----------
gate, refresh = threading.Event(), rx_hm_update.refresh
rx_hm_update.refresh = lambda *_a: gate.wait(20)
d._hm_check()
check(d._hm_timer.isActive() and not d.vpad_check.isEnabled(), "a check runs")
d.hide(); pump()
check(not (d._hm_timer.isActive() or d.sender_cfg.timer.isActive() or d._safety_timer.isActive()), "hidden: no timer runs")
d.show(); pump()
check(d._hm_timer.isActive() and d.sender_cfg.timer.isActive() and d._safety_timer.isActive(), "shown again: they go on")
gate.set()
qwait_for(lambda: d.vpad_check.isEnabled(), 5.0)
check(d.vpad_check.isEnabled() and not d._hm_timer.isActive(), "the check is over: the button is back")
rx_hm_update.refresh = refresh

# ---------- values between two slider steps, a pad count above the running slots ----------
rx_settings.apply(replace(rx_settings.cur, mouse=replace(rx_settings.cur.mouse, sens=0.42),
                          ui=replace(rx_settings.cur.ui, pads_mode="fixed", pads_count=C.NUM_PADS + 2)))
d.reload(); d._save()
check(rx_settings.cur.mouse.sens == 0.42 and "0,42" in d.sens.val.text(), f"an untouched slider keeps the value: {rx_settings.cur.mouse.sens}")
check(rx_settings.cur.ui.pads_count == C.NUM_PADS + 2, "the pad count is not lowered to the running slots")
d.sens.slider.setValue(d.sens.slider.value() + 1)
check(abs(d.sens.value() - 0.45) < 1e-9, "a moved slider is on its steps again")

# ---------- a language change whose console.json write failed ----------
d.reload()
d.lang.set_data("en" if rx_i18n.lang == "pl" else "pl")
d.auto_on.setChecked(not d.auto_on.isChecked())        # console.json is written only when the console mode changed
save, restarts[:] = rx_console.save, []


def locked(*_a):
    raise OSError("locked")


rx_console.save = locked
d._save()
check(not restarts and "locked" in d.status.text(), "the write failed: no restart, the error is shown")
rx_console.save = save
d._save()
check(len(restarts) == 1, "Save again asks for the restart the new language still needs")

# ---------- the profile editor shows the main settings a profile inherits ----------
d.vib_level.slider.setValue(d.vib_level.slider.minimum() + 3); d._save()
row = win.rumble_page.fb_rows["vib"]
check(row.row.value() == rx_settings.cur.haptics.get(S.profile_key(0)).vib == 3, f"a saved main intensity shows as the inherited one: {row.row.value()}")

# ---------- a restored backup waits for its restart ----------
d.lang.set_data(rx_i18n.lang); d._save()
d.restarting = True
d.reload()
check(not d.save_btn.isEnabled(), "reopened before the restart: Save stays disabled")
before = open(C.SETTINGS_PATH, encoding="utf-8").read()
d.low_pct.setValue(d.low_pct.value() + 5); d._save()
check(open(C.SETTINGS_PATH, encoding="utf-8").read() == before, "and saving (the Console layout's Options) writes nothing over the restored files")
import rx_backup
rx_backup.restore = lambda *_a: check(False, "a second Restore before the restart does nothing")
d._restore("x")

d.hide()
sys.exit(1 if fails else 0)
