"""Window: messages that must match what happened. A sender that got no update command is not said to be downloading, a stuck update
does not keep its progress label, a failed accessibility save is shown, equal ports are refused, the rail counts the game
rumble on its own page, a Console row that became unavailable is repainted, and a late log entry does not scroll the view.
    python3 tests/test_window_messages_gui.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
import rx_events as ev, rx_profiles as P, rx_qt, rx_qt_cpages, rx_qt_update, rx_update
from proto import UPD_NONE
from chk import check, fails

C.cfg["tray"] = False
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.show()
QTest.qWait(40)

# ---------- the update ----------
sent = []
N.send_cmd = lambda *a: sent.append(a)
rx_qt_update.threading.Thread = lambda **_k: type("T", (), {"start": lambda self: None})()


def update(key, online):
    C.KEY = key
    S.last_pkt = time.monotonic() if online else 0.0
    S.sender_online = lambda now=None: online
    S.sender_build = ("abc1234", 1, UPD_NONE, time.monotonic())
    sent.clear()
    win.update_btn.setEnabled(True)
    win.start_update()
    win._update_finished(rx_update.Result(True, False, "x"))
    return win.note_text[0]


text = update(b"", True)
check(not sent and "bez klucza" in text, f"no key: {text}")
text = update(b"k", False)
check(not sent and "niepołączony" in text, f"offline: {text}")
win.update_btn.setEnabled(True)
win.start_update()
win._upd_pct, win._upd_seen = 20, time.monotonic() - 10_000
win._update_stuck(win._upd_run)
check("%" not in win.update_btn.toolTip(), f"stuck: the tooltip says why ({win.update_btn.toolTip()})")

# ---------- accessibility ----------
panel = win.access_page
real, P.set_access = P.set_access, lambda *_a: (False, "disk full")
panel.cfg = {"on": True}
panel._clear()
check(panel.msg.text() == "disk full", f"a failed save is shown: {panel.msg.text()}")
P.set_access = real

# ---------- the ports ----------
win.open_settings()
dlg = win.settings_dlg
dlg.g_dsu_port.setValue(dlg.g_in_port.value())
dlg._save()
check(dlg.status.property("level") == "bad" and "różne" in dlg.status.text(), f"equal ports are refused: {dlg.status.text()}")
win.close_settings()

# ---------- the rail ----------
win.ed.set_feedback("vib", 3)
by = win.ed.change_counts()
check((by["part"], by["rumble"]) == (0, 1) and sum(by.values()) == len(win.ed.changes()), f"a feedback override: on the rumble page {by}")
win.ed.revert()

# ---------- a Console row ----------
Row = rx_qt_cpages.Row
check(Row("button", "x", act=print).sig() != Row("button", "x").sig(), "a button that became unavailable is drawn again")

# ---------- the log ----------
ev.clear()
for k in range(300):
    ev.info(f"line {k}")
win.show_log(True)
log = win.log_panel
QTest.qWait(40)
log.tick()
bar = log.view.verticalScrollBar()
bar.setValue(10)
log._last = (time.time() + 100, 0)          # the next entry is older than the newest one shown
ev.info("late")
log.tick()
QTest.qWait(20)
check(bar.maximum() > 20 and bar.value() == 10, f"a late entry: the view stays where the user reads ({bar.value()} of {bar.maximum()})")
sys.exit(1 if fails else 0)
