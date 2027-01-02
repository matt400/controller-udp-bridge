"""Settings window: the options of the General section, on the pages they belong to - fields show the running options, Save applies the live ones at once, asks for a restart for
the sockets and window options, and a bad address stays in the tab.
    python3 tests/test_general_settings_gui.py receiver"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
import rx_audio, rx_console, rx_general, rx_qt, rx_settings, rx_shortcuts, rx_update
from rx_console import Console, ConsoleConfig
from chk import check, fails

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
C.SETTINGS_PATH = os.path.join(TMP, "settings.json")
pump = lambda ms=40: QTest.qWait(ms)
rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
rx_settings._listeners.clear()
rx_settings.on_change(rx_general.on_change)
rx_general._running = None
rx_settings.apply(rx_settings.defaults(general=rx_general.from_cfg(C.cfg)))

win = rx_qt.create_window(os.path.join(TMP, "ui.ini")); win.resize(1180, 760); win.show(); pump(150)
restarts = []
win.restart = lambda admin=False: restarts.append(admin)
win.open_settings(); pump()
dlg = win.settings_dlg
dlg.saved.disconnect(); dlg.saved.connect(lambda: restarts.append("saved"))

# ---------- the tab shows what is running ----------
g = rx_settings.cur.general
check(dlg.g_channel.currentData() == g.update_channel == "stable" and dlg.g_in_port.value() == g.in_port
      and dlg.g_in_bind.text() == g.in_bind and dlg.g_ps_hold_s.value() == g.ps_hold_s and dlg.g_confirm.isChecked() == g.confirm,
      "the fields show the running options")
check(dlg._collect_general() == g, "reading the untouched tab gives back the same section")
share = dlg.g_ps_share
check(all("Zrzut ekranu" in t and "Game Bar" in t for t in (share.itemText(share.findData("capture")), rx_shortcuts.SHARE_ACTION["capture"])),
      "PS + Share through Game Bar takes a screenshot (Win+Alt+PrtScr): called that here and in the shortcut list, not a recording")

# ---------- live options: no restart ----------
dlg.g_channel.set_data("main")
dlg.g_ps_hold_s.setValue(2.0)
dlg.g_stale.setValue(2.5)
dlg.g_dsu_allow.setText("192.168.1.30, 192.168.1.31")
dlg.g_dsu_clients.setValue(2)
dlg.g_low_notify.setChecked(False)
dlg.save_btn.click()                      # the status line is read right away: a timer of the window may rewrite it later
status = dlg.count_note.text()
pump()
check(restarts == [], f"live options only: no restart asked ({restarts})")
check(rx_settings.cur.general.update_channel == "main" and rx_update.channel() == "main", "the update channel counts at once")
check(C.PS_HOLD_S == 2.0 and C.STALE_S == 2.5 and C.DSU_MAX_CLIENTS == 2 and C.LOW_BATT_NOTIFY is False
      and frozenset({"192.168.1.30", "192.168.1.31"}) == C.DSU_ALLOW, "the other live options are in C.* at once")
saved = json.load(open(C.SETTINGS_PATH))["general"]
check(saved["update_channel"] == "main" and saved["dsu_allow"] == ["192.168.1.30", "192.168.1.31"], "settings.json has the section")
check("Zapisano" in status, status)

# ---------- a bad address stays in the tab, nothing is saved ----------
before = json.load(open(C.SETTINGS_PATH))
dlg.reload(); pump()
check(dlg.g_channel.currentData() == "main" and dlg.g_dsu_allow.text() == "192.168.1.30, 192.168.1.31", "reopening shows what was saved")
dlg.tabs.setCurrentIndex(0)
dlg.g_dsu_bind.setText("nie-adres")
dlg.save_btn.click()
status = dlg.status.text()
pump()
check(dlg.tabs.page(dlg.tabs.currentIndex()) is dlg.net_page and dlg.net_fold.is_open() and "IPv4" in status, status)
check(json.load(open(C.SETTINGS_PATH)) == before and restarts == [], "a bad address: nothing saved, no restart")

# ---------- options that need a restart ----------
dlg.reload(); pump()
dlg.g_in_port.setValue(6000)
dlg.g_topmost.setChecked(True)
old_port = C.IN_PORT
dlg.save_btn.click(); pump()
check(restarts == ["saved"], f"a new port / window option asks for a restart ({restarts})")
check(old_port == C.IN_PORT and C.cfg["gui_topmost"] is False, "the running receiver keeps its sockets and window until the restart")
check(json.load(open(C.SETTINGS_PATH))["general"]["in_port"] == 6000, "but the port is saved")

rx_settings._listeners.clear()
print("FAILED" if fails else "GENERAL SETTINGS GUI OK")
sys.exit(1 if fails else 0)
