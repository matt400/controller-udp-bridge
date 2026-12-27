"""Window: the side panel fits the window (Test with the self-test, the Gyro tab), the pad details do not repeat the battery,
and the rows of the profile editor share one height."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, S, TMP, state
from PySide6.QtCore import QAbstractAnimation, QPoint
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")

import rx_audio
import rx_console
import rx_qt
import rx_qt_tokens as T
from chk import check, qwait_for
from rx_console import Console, ConsoleConfig
from rx_qt_style import px
from rx_qt_widgets import ROW_MIN_H, Columns, Combo, SliderRow, ToggleRow, setting_row

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
pump = lambda ms=60: QTest.qWait(ms)


def settle(ms: int = 60) -> None:
    """Wait until the side panel has finished its slide (its content moves until then) and the layout followed the last frame."""
    pump(ms)                                 # the queued events first: they may start the slide
    assert qwait_for(lambda: win.right_col.slide.state() != QAbstractAnimation.State.Running, 20), "the panel's slide does not end"
    pump()


def right_edge(w) -> int:
    """The x of the widget's right edge in window coordinates."""
    return w.mapTo(win, QPoint(w.width(), 0)).x()


win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1180, 720)
win.show()
win.activateWindow()
pump(150)
S.alive[0] = True
S.want[0].set()
state(0, batt=80)
win.slow_tick()
pump()

# ---------- the pad details: no second battery ----------
card = win.cards[0]
check(not hasattr(card, "bar") and not hasattr(card, "pct"), "the details card has no battery bar of its own (the tile shows it)")
check(card.lat_box is not None and card.btn_row is not card.lat_box, "two latency metrics, side by side")

# ---------- the Test view in a small window: the panel is inside the window, the self-test in one column ----------
win.seg.buttons["test"].click()
settle(200)
panel = win.right_col
check(right_edge(panel) <= win.width(), f"the Test panel ends inside the window ({right_edge(panel)} <= {win.width()})")
cols = win.test_panel.findChild(Columns)
check(cols is not None and not cols.side_by_side, "a narrow panel stacks the checks and the self-test")
box = win.test_panel.selftest
check(right_edge(box.start_btn) <= right_edge(panel) and right_edge(box.window_seg) <= right_edge(panel),
      "the self-test buttons are inside the panel")

# ---------- a wide window: two columns ----------
win.resize(1700, 760)
settle(250)
win.open_panel("test")
settle(250)
check(cols is not None and cols.side_by_side, "a wide window: the checks and the self-test are side by side")
check(right_edge(win.right_col) <= win.width(), "the wide Test panel is inside the window")

# ---------- a narrow window: the panel keeps its place, its right part can be scrolled to ----------
win.resize(800, 640)
win.set_view("test")
settle(400)
switch, area = win.test_panel.block, win.split.widget(0)
check(right_edge(switch) > win.width(), "the Test panel does not fit an 800 px window")
bar = area.horizontalScrollBar()
check(bar.isVisible(), "so the user gets a horizontal scroll bar")
bar.setValue(bar.maximum())
settle()
check(right_edge(switch) <= win.width(), "the output lock's switch can be scrolled into view")
win.set_view("out")
settle()
check(not area.horizontalScrollBar().isVisible(), "the pad view fits: no horizontal scroll bar")

# ---------- the Gyro tab in a small window ----------
win.resize(1180, 720)
win.seg.buttons["out"].click()
settle(200)
win.open_panel("edit")
win.tabs.setCurrentWidget(win.gyro_page)
settle(250)
check(right_edge(win.right_col) <= win.width(), "the Gyro panel ends inside the window")
check(win.right_col.width() == px(T.PC.editor), "no room for two columns: the normal editor width, not a squeezed wide one")

# ---------- the editor rows have one height ----------
check(setting_row("x", Combo()).minimumHeight() >= px(ROW_MIN_H), "a list row has the common minimum height")
check(ToggleRow("x").minimumHeight() >= px(ROW_MIN_H), "a switch row has it too")
check(SliderRow("x", 0, 10, 1, inline=True).minimumHeight() >= px(ROW_MIN_H), "and a slider row")

print("PANEL FIT GUI OK")
