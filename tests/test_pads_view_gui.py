"""Window: which pad tiles are visible (dynamic / fixed count), vertical settings tabs, the gyro aim preview."""
import sys, os, json
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
import rx_known as K
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
import rx_audio, rx_console, rx_qt, rx_settings
from proto import T_IDENT
from rx_console import Console, ConsoleConfig
from rx_settings import UiConfig
from rx_shape import GYRO_DPS_FULL
from chk import ok
import itertools
pump = lambda ms=40: QTest.qWait(ms)


def ui(**kw):
    rx_settings.apply(replace(rx_settings.cur, ui=replace(rx_settings.cur.ui, **kw)))


# ---------- UiConfig.slots: czysta logika ----------
dyn, fix = UiConfig(pads_mode="dynamic", pads_count=2), UiConfig(pads_mode="fixed", pads_count=2)
assert dyn.slots([True, False, True, False]) == [0, 2] and dyn.slots([False] * 4) == []
assert fix.slots([False] * 4) == [0, 1], "fixed: the first N slots, disconnected ones too"
assert fix.slots([False, False, False, True]) == [0, 1, 3], "a connected pad beyond N is visible too"
assert UiConfig(pads_mode="fixed", pads_count=4).slots([False] * 4) == [0, 1, 2, 3]
ok("UiConfig.slots: dynamic = only connected, fixed = the first N + connected beyond N")

# ---------- validation and saving settings.json ----------
path = os.path.join(TMP, "ui_settings.json")
json.dump({"ui": {"pads_mode": "fixed", "pads_count": 3}}, open(path, "w"))
loaded = rx_settings.load(path).ui
assert (loaded.pads_mode, loaded.pads_count) == ("fixed", 3)
json.dump({"ui": {"pads_mode": "zawsze", "pads_count": 9}}, open(path, "w"))
bad = rx_settings.load(path).ui
assert (bad.pads_mode, bad.pads_count) == ("dynamic", 2), "bad value -> default"
rx_settings.save(replace(rx_settings.defaults(), ui=UiConfig(pads_mode="fixed", pads_count=4)), path)
assert json.load(open(path))["ui"] == {"lang": "pl", "pads_mode": "fixed", "pads_count": 4, "console_view": "console"}
ok("settings.json: pad mode and count (write, read, bad value = default)")

# ---------- window: tiles ----------
rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:01"); state(0)
ini = os.path.join(TMP, "ui.ini")
win = rx_qt.create_window(ini); win.resize(1180, 760); win.show(); pump(120)
ui(pads_mode="dynamic"); win.slow_tick(); pump()
t0, t1 = win.strip.tiles[:2]
assert t0.isVisible() and not t1.isVisible(), "dynamic: disconnected pad 2 hidden"
assert not win.strip.empty.isVisible()
feed(T_IDENT, 1, b"bb:bb:bb:bb:bb:02"); state(1); win.slow_tick(); pump()
assert t0.isVisible() and t1.isVisible(), "connected pad 2 shows up"
S.want[0].clear(); S.alive[0] = False; S.want[1].clear(); S.alive[1] = False
win.slow_tick(); pump()
assert t0.isVisible() and t1.isVisible() and not t0.data.online, "pads that left stay as offline tiles (their profiles can be edited)"
for i in (0, 1):
    PI.clear_slot(i, forget_id=True)
os.remove(K.path()); K.reset()                   # a fresh install: no pad has ever been seen
win.slow_tick(); pump()
assert not t0.isVisible() and not t1.isVisible() and win.strip.empty.isVisible(), "no pad: a message instead of tiles"
ui(pads_mode="fixed", pads_count=2); win.slow_tick(); pump()
assert t0.isVisible() and t1.isVisible() and not win.strip.empty.isVisible(), "fixed count: tiles visible without pads"
assert not t0.data.online and t0.data.kind, "a tile of a pad that is not there is drawn dashed, not as online"
ui(pads_mode="fixed", pads_count=1); win.slow_tick(); pump()
assert t0.isVisible() and not t1.isVisible()
ok("pad strip: dynamic only connected, fixed count always, a message when empty")

# ---------- settings: vertical tabs and pad mode ----------
win.show(); pump(100)
win.open_settings(); dlg = win.settings_dlg; pump()
tabs = dlg.tabs
assert tabs.count() == 11 and tabs.tabText(2) == "Pady i gracze"
btns = tabs._buttons
assert len({b.x() for b in btns}) == 1 and all(a.y() < b.y() for a, b in itertools.pairwise(btns)), "tabs one under another on the left"
left_edge = lambda w: w.mapTo(tabs, w.rect().topLeft()).x()
assert left_edge(btns[0]) < left_edge(tabs._stack), "tabs left of the content"
assert all(not b.text().startswith(" ") and b.text() for b in btns)
tabs.setCurrentIndex(2); pump()
assert tabs.currentIndex() == 2 and btns[2].isChecked() and not btns[0].isChecked()
assert dlg.size().width() > 860 or dlg.minimumWidth() >= 720, "the settings window is wider than before"
ui(pads_mode="dynamic", pads_count=2); dlg.reload(); pump()
assert dlg.pads_mode.currentData() == "dynamic" and not dlg.pads_count.isEnabled()
dlg.pads_mode.set_data("fixed"); dlg._pads_view_state()
assert dlg.pads_count.isEnabled(), "the pad count asked only in fixed mode"
dlg.pads_count.setValue(2)
dlg.save_btn.click(); pump()
assert (rx_settings.cur.ui.pads_mode, rx_settings.cur.ui.pads_count) == ("fixed", 2) and rx_settings.cur.ui.lang == "pl"
assert json.load(open(C.SETTINGS_PATH))["ui"]["pads_mode"] == "fixed", "saved to settings.json"
win.close_settings(); win.slow_tick(); pump()
assert win.strip.tiles[1].isVisible(), "the change works at once, without a restart"
ok("settings: vertical tabs on the left, pad mode saved and applied at once")

# ---------- gyro aim preview ----------
win = rx_qt.create_window(os.path.join(TMP, "ui2.ini")); win.resize(1180, 760); win.show(); pump(120)
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:01")
win.ed.sync(); win.refresh_all()        # follow the pad id that arrived meanwhile (else the edits below land on its old profile key)
win.open_panel("edit"); win.tabs.setCurrentIndex(2); pump()      # Gyro tab
win.gyro_page.aim_cat.set_open(False)
def set_gyro(**patch):
    """Edit the gyro settings and send them to the store at once: an edit left only in the editor is thrown away when the window's
    periodic sync reloads it, and the preview then sees the mode "off"."""
    win.ed.sync()
    win.ed.set_gyro(**patch)
    win.do_apply(False)


set_gyro(mode="stick", sens=1.0, anti=0.2); win.refresh_all()
state(0, gyro=(0, int(-30 * C.GYRO_RES), 0)); win.live_tick(); pump()      # 30 deg/s: above the tremor fading
assert not win.gyro_preview.isVisible(), "section folded - no preview"
win.gyro_page.aim_cat.set_open(True); win.live_tick(); pump()
gp = win.gyro_preview
assert gp.isVisible() and gp.parent() is win.pad, "the preview above the pad drawing, like the tilt preview"
assert (gp.pos().x() + gp.width()) <= win.pad.width() and gp.pos().y() == gp.gap
smp = gp.view.sample
assert smp.stick_mode and smp.anti == 0.2 and smp.out is not None, smp
assert abs(smp.rate[0] - 30 / GYRO_DPS_FULL) < 1e-6 and abs(smp.rate[1]) < 1e-6, f"30 deg/s at sens 1.0, to the right only: {smp}"
assert "Rotation" in gp.numbers.text() or "Obrót" in gp.numbers.text()
assert "Prawa gałka" in gp.numbers.text() or "Right stick" in gp.numbers.text()
set_gyro(mode="mouse"); win.refresh_all(); win.live_tick(); pump()
assert gp.view.sample.out is None and ("Kursor" in gp.numbers.text() or "Cursor" in gp.numbers.text())
set_gyro(mode="off"); win.refresh_all(); win.live_tick(); pump()
assert not gp.isVisible(), "gyro off: no preview over the pad (the sections start open, a preview of nothing would only cover the pad)"
tilt_cat = win.gyro_page.tilt.cats[0]
tilt_cat.set_open(True); win.live_tick(); pump()
assert not win.tilt_preview.isVisible(), "tilt off: no preview either"
win.gyro_page.tilt.on.setChecked(True)
set_gyro(mode="stick"); win.refresh_all(); win.live_tick(); pump()
tp = win.tilt_preview
assert tp.isVisible() and tp.y_offset == gp.height() + gp.gap and tp.pos().y() >= gp.pos().y() + gp.height(), \
    "both previews open: tilt below aim, they do not overlap"
win.gyro_page.aim_cat.set_open(False); win.live_tick(); pump()
assert not gp.isVisible() and tp.isVisible() and tp.y_offset == 0 and tp.pos().y() == tp.gap
win.close_panel(); win.live_tick(); pump()
assert not tp.isVisible() and tp._slot is None, "the editor closed: no preview left over the pad, the tilt engine is let go"
win.open_panel("edit"); win.live_tick(); pump()
assert tp.isVisible(), "the editor opened again on the Gyro tab: the preview is back"
win.set_ui_mode("console", animate=False); win.live_tick(); pump()
assert not tp.isVisible() and not gp.isVisible(), "the Console layout borrows the pad drawing without the previews"
win.set_ui_mode("pc", animate=False); win.live_tick(); pump()
win.tabs.setCurrentIndex(0); win.live_tick(); pump()
assert not tp.isVisible() and not gp.isVisible(), "another tab - no previews"
ok("gyro preview: only with the section unfolded, stick / mouse / off modes, the two previews do not overlap")
print("PADS VIEW GUI OK")
