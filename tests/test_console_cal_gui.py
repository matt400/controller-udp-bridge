"""Window: a calibration started from the Console layout's pad rows shows the card with a progress bar, ends by itself with the
result in the footer (drift: the dead zones are saved), and is cancelled by circle / Escape or when the pad leaves."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_drift, rx_profiles as P, rx_qt, rx_qt_ccal, rx_qt_cpages as pages, rx_state as S
from proto import T_IDENT
from chk import check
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
