"""Window: a calibration started from the Console layout's pad rows shows the card with a progress bar, ends by itself with the
result in the footer (drift: the dead zones are saved), and is cancelled by circle / Escape or when the pad leaves."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_drift, rx_profiles as P, rx_qt, rx_qt_ccal, rx_qt_cpages as pages, rx_state as S
from proto import T_IDENT
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell

texts = [r.text for r in pages._pad_rows(win, 0)]
check("Zmierz dryf gałek" in texts and "Skalibruj żyroskop" in texts, f"the pad rows offer the calibrations: {texts}")

saved: list[dict[str, float]] = []
P.set_drift = lambda slot, vals: (saved.append(dict(vals)) or (True, ""))      # type: ignore[assignment]
flow = rx_qt_ccal.CalFlow()
check(flow.start(rx_qt_ccal.DRIFT, 0, 0.0) == "", "a drift run starts on a connected pad")
screen, outcome = flow.poll(0.5)
check(screen is not None and outcome is None and screen.progress is not None and 0 < screen.progress < 1, "a progress bar while measuring")
flow.poll(rx_drift.SETTLE_S + 0.01)                        # settle -> measure
S.probe[0] = [(0, 0, 0, 0)] * 20 + [(1, 0, 0, 0)]          # a still pad with a tiny offset
screen, outcome = flow.poll(rx_drift.SETTLE_S + rx_drift.MEASURE_S + 0.1)
check(screen is None and outcome is not None and outcome[1] in ("ok", "bad"), f"the run ends with an outcome: {outcome}")
check(not flow.active(), "nothing runs after the outcome")

flow = rx_qt_ccal.CalFlow()
flow.start(rx_qt_ccal.DRIFT, 0, 0.0)
flow.cancel()
check(not flow.active() and flow.poll(1.0) == (None, None), "cancel ends the run without an outcome")

S.alive[0] = False
check(rx_qt_ccal.CalFlow().start(rx_qt_ccal.DRIFT, 0) != "", "a disconnected pad cannot be calibrated")
S.alive[0] = True

sh.calibrate(rx_qt_ccal.DRIFT, 0); pump(50)
check(sh.pair_card.isVisible() and sh.cal.active(), "the shell shows the card for a run")
sh.pad_input("dpad_down")
check(sh.cal.active(), "other buttons do nothing during a run")
sh.pad_input("circle")
check(not sh.cal.active() and sh.flash is not None, "circle cancels with a message")
sh.pair_poll()
check(not sh.pair_card.isVisible(), "the card hides after cancelling")

# the card names the pad button that cancels; a pairing has none (the pad's buttons are its answer)
import rx_drift as D
from proto import CAL_MOVED, CAL_OK, CALF_STORED

sh.calibrate(rx_qt_ccal.DRIFT, 0)
check(sh.pair_card.screen_.cancel == "○", "a calibration card tells that circle cancels")
sh.pad_input("circle")
check(rx_qt_ccal.Screen("", "", "", ()).cancel == "", "a pairing card offers no pad button")


def answer(status: int, at: float) -> None:
    S.gyro_cal[0] = (status, CALF_STORED if status == CAL_OK else 0, (0, 0, 0), (0, 0, 0), 0, at)


# a cancelled gyro run goes on in the sender: its answer is not taken for the next run's
S.sender_info[0] = (1,) * 8
flow = rx_qt_ccal.CalFlow()
check(flow.start(rx_qt_ccal.GYRO, 0, 100.0) == "", "a gyro run starts")
flow.cancel()
check(flow.start(rx_qt_ccal.GYRO, 0, 101.0) != "" and not flow.active(), "no new run while the sender finishes the cancelled one")
check(flow.start(rx_qt_ccal.DRIFT, 0, 101.0) == "", "... a drift measurement can start")
flow.cancel()
answer(CAL_MOVED, 103.0)
check(flow.start(rx_qt_ccal.GYRO, 0, 103.1) != "", "the answer's repeats are still coming")
check(flow.start(rx_qt_ccal.GYRO, 0, 103.5) == "", "after the old answer a new run starts")
flow.cancel()
check(flow.start(rx_qt_ccal.GYRO, 0, 103.5 + rx_qt_ccal.GYRO_S + rx_qt_ccal.GYRO_WAIT_S + 0.1) == "", "no answer at all: a new run after the timeout")
flow.cancel()
sh.calibrate(rx_qt_ccal.GYRO, 0)
sh.pad_input("circle")
check("może" in sh.flash[0], "cancelling a gyro run says that the sender may still finish it")

# a result in the Test view does not hide the state after a newer calibration from the Console rows
panel = win.test_panel
panel.cal_note = ("old result", "bad")
sh.cal.dropped.clear()
sh.calibrate(rx_qt_ccal.GYRO, 0)
answer(CAL_OK, time.monotonic() + 0.01)
sh.cal.poll(time.monotonic() + 0.02)
check(panel.calibration_status()[0] != "old result", "the older result is gone from the Test view")

# the Test screen shows the newer of the two layouts' measurements
key = S.profile_key(0)
sh.cal.measured[key] = {"left": 0.02, "right": 0.02}
newer = D.StickDrift(0.07, (0.0, 0.0), 0.1)


class DoneRun:
    """A drift measurement that has just ended."""
    phase = "done"
    tick = staticmethod(lambda now: D.DriftResult(newer, newer, False, 9))
    progress = staticmethod(lambda now: 1.0)
    cancel = staticmethod(lambda: None)


panel.run = DoneRun()
panel._drift_tick(time.monotonic())
sh.test_side.refresh("L1 + R1")
check(sh.test_side.scope.drift == {"left": 0.07, "right": 0.07}, "a drift measured later in the Test view replaces the Console's older one")

# another pad takes the slot: the first pad's measurement is neither shown nor saved for it
key = S.profile_key(0)
sh.cal.measured[key] = {"left": 0.1, "right": 0.1}
stick = D.StickDrift(0.1, (0.0, 0.0), 0.13)
panel.result = D.DriftResult(stick, stick, False, 9)
panel.scope.set_drift({"left": 0.1, "right": 0.1})
saved.clear()
feed(T_IDENT, 0, b"cc:cc:cc:cc:cc:0c")
panel.apply_drift()
check(not saved and panel.result is None, "the result of the pad that left is not applied to the new one")
sh.test_side.refresh("L1 + R1")
check(sh.test_side.scope.drift == {}, "... and its drift is not shown on the Test screen")
sys.exit(1 if fails else 0)
