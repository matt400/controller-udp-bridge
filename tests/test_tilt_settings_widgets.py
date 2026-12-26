"""Receiver: Segmented.value with nothing checked; tilt settings are saved with a debounce.
    python3 tests/test_tilt_settings_widgets.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *

from chk import check, fails


# 3 + 4. widgets (need Qt)
try:
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:
    print("SKIP  widgets (no PySide6)")
    sys.exit(1 if fails else 0)
app = QApplication.instance() or QApplication([])
from rx_qt_widgets import Segmented
seg = Segmented([("a", "A"), ("b", "B")])
check(seg.value() == "a", "Segmented.value: nothing checked -> first option, no StopIteration")
seg.set("b")
check(seg.value() == "b", "Segmented.value: the checked option")

import rx_qt_gstick as QG
sec = QG.TiltSection()
live, saved = [], []
sec.changed.connect(live.append)
sec.committed.connect(lambda slot, cfg: saved.append((slot, cfg)))
for _v in (5, 6, 7, 8, 9):                                        # a slider drag: many steps in a row
    sec.sl["deadzone"].slider.setValue(sec.sl["deadzone"].slider.value() + 1)
check(len(live) == 5 and not saved, "tilt: every step reaches the engine, nothing is written yet")
QTest.qWait(QG.SAVE_DELAY_MS + 150)
check(len(saved) == 1 and saved[0][1] is live[-1], "tilt: one write with the last value after the drag")
sec.sl["deadzone"].slider.setValue(sec.sl["deadzone"].slider.value() + 1)
sec.set_slot(1)
check(len(saved) == 2 and saved[1][0] == 0, "tilt: switching pads flushes the edit to the pad it was made on")

sec.cal_note.setText("Środek ustawiony.")
sec.set_slot(0)
check(sec.cal_note.text() == "", "tilt: the calibration note does not follow to another pad")

# an edit around a centre calibration, with the real store behind the section
from rx_gstick_io import runner
runner.init()
runner.store.file = os.path.join(TMP, "gyrostick.json")
sec.changed.connect(lambda cfg: runner.set_config(sec.slot, cfg, save=False))
sec.committed.connect(lambda slot, cfg: runner.set_config(slot, cfg))
CENTER = (0.0, 0.5, 0.8)
smooth = sec.sl["smoothing"].slider


def calibrated():
    """The thread collects a finished calibration."""
    engine = runner.engines[0]
    engine._cal, engine.cal_result = None, (True, CENTER)
    runner._finish_calibration(0, engine)


sec.set_slot(0)
smooth.setValue(smooth.value() + 1)
want = sec.cfg.smoothing
calibrated()
QTest.qWait(QG.SAVE_DELAY_MS + 150)
check(runner.config(0).center == CENTER and runner.config(0).smoothing == want, "tilt: an edit during the calibration keeps the new center")
runner.set_config(0, QG.replace(runner.config(0), center=None)); sec.refresh(); runner.cal_result(0, clear=True); sec._msg_until = 0.0
smooth.setValue(smooth.value() + 1)
want = sec.cfg.smoothing
calibrated()
sec.tick()
check(runner.config(0).center == CENTER and sec.cfg.center == CENTER and sec.cfg.smoothing == want,
      "tilt: showing the result keeps both the center and the waiting edit")
sec.cal_reset.click(); sec.flush()
check(runner.config(0).center is None, "tilt: clearing the center is saved")

# another pad takes the slot
stored = QG.replace(QG.G.Config(), enabled=True, deadzone=7.0)
runner.store.set("aa:aa:aa:aa:aa:09", stored)
smooth.setValue(smooth.value() + 1)
want, old_key = sec.cfg.smoothing, sec.key
S.pad_id[0] = "aa:aa:aa:aa:aa:09"
smooth.setValue(smooth.value() + 1); sec.flush()
check(runner.store.get("aa:aa:aa:aa:aa:09") == stored and sec.cfg == stored, "tilt: the new pad's settings are loaded, not overwritten")
check(runner.store.get(old_key).smoothing == want, "tilt: the waiting edit goes to the pad it was made for")

# a write that fails is shown until one succeeds
import rx_gstick_io
real_write = rx_gstick_io.write_json


def disk_full(*_a, **_k):
    raise OSError("disk full")


rx_gstick_io.write_json = disk_full
smooth.setValue(smooth.value() + 1); sec.flush()
check("disk full" in sec.save_note.text() and not sec.save_note.isHidden(), "tilt: a failed save is shown")
rx_gstick_io.write_json = real_write
smooth.setValue(smooth.value() + 1); sec.flush()
check(sec.save_note.isHidden(), "tilt: the note goes with the next good save")
rx_gstick_io.write_json = disk_full
calibrated(); sec.tick()
check("disk full" in sec.save_note.text(), "tilt: a center that could not be saved is shown too")
rx_gstick_io.write_json = real_write

sys.exit(1 if fails else 0)
