"""Window: the PC editor's rows - the switch and its row (toggle by click, no signal while loading), the inline slider, the profile
bar that takes two rows in a narrow stage, and the editor panel that gets wide on the Gyro tab without growing the window."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_qt
from proto import T_IDENT
import rx_qt_tokens as T
from rx_qt_style import px
from rx_qt_widgets import SliderRow, Switch, ToggleRow, setting_row, Combo
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:09"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))      # also creates the QApplication the widgets need
win.resize(1280, 720)
win.show()
pump(150)
win.activateWindow()

# ---------- the switch row ----------
row = ToggleRow("Odwróć X", "a description")
seen: list[bool] = []
row.toggled.connect(seen.append)
row.show()
check(not row.isChecked() and row.toolTip(), "a new row is off and carries its description as the tooltip")
QTest.mouseClick(row, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(5, row.height() // 2))
check(row.isChecked() and seen == [True], "a click on the caption turns the switch on and emits once")
row.blockSignals(True)
row.setChecked(False)
row.blockSignals(False)
check(not row.isChecked() and seen == [True], "loading a value with signals blocked does not emit (as a QCheckBox)")
row.setEnabled(False)
QTest.mouseClick(row, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(5, row.height() // 2))
check(not row.isChecked(), "a disabled row ignores clicks")
sw = Switch()
check(sw.sizeHint().width() == px(Switch.W) and sw.focusPolicy() == Qt.FocusPolicy.TabFocus, "the switch is a fixed pill that takes the keyboard focus")

# ---------- rows ----------
combo = Combo([("a", "A"), ("b", "B")])
r = setting_row("Działa jak", combo, "tip")
check(r.objectName() == "row" and r.toolTip() and combo.minimumWidth() >= px(140), "setting_row: a row with the control on the right and a tooltip")
sl = SliderRow("Siła", 0, 100, 1, "%", inline=True)
sl.set(40)
check(sl.objectName() == "row" and sl.val.text() == "40%" and sl.value() == 40, "inline slider: its own row, the value text on the right")
got: list[float] = []
sl.changed.connect(got.append)
sl.slider.setValue(55)
check(got == [55], "inline slider emits only on a user move")

# ---------- the editor panel and the bar in a narrow stage ----------
bar = win.home_bar
check(not bar._compact and bar.height() == px(T.PC.footer), "wide stage: the bar is one row")
win.open_panel("edit")
win.tabs.setCurrentWidget(win.part_page)
pump(100)
check(win.right_col.width() == px(T.PC.editor), "editor tab: the narrow panel")
check(not win.right_col.title.isVisibleTo(win.right_col) and win.right_col.close_btn.isVisibleTo(win.right_col),
      "the editor has no title, but keeps the close button")
win.tabs.setCurrentWidget(win.gyro_page)
pump(150)
check(win.right_col.width() == px(T.PC.editor), "Gyro tab in a 1280 px window: no room for two columns, the normal width")
check(win.width() == 1280, "the panel does not make the window grow")
check(bar._compact and bar.height() > px(T.PC.footer), "narrow stage: the bar takes two rows")
check(all(w.isVisibleTo(bar) for w in bar._parts) and bar.width() >= bar.minimumSizeHint().width(),
      "both rows are fully there (profile, chips, view switch)")
win.resize(1500, 720)
pump(150)
win.open_panel("edit")
pump(150)
check(win.right_col.width() == px(T.PC.editor_wide), "Gyro tab in a 1500 px window: the wide panel with two columns")
win.resize(1280, 720)
pump(150)
win.open_panel("edit")
pump(150)
win.tabs.setCurrentWidget(win.part_page)
pump(150)
check(win.right_col.width() == px(T.PC.editor), "back to the narrow panel")
check(bar._compact, "the section rail makes the panel wider: at 1280 px the bar keeps its two rows")
win.resize(1500, 720)
pump(150)
check(not bar._compact, "a wider window: one row again")
win.resize(1280, 720)
pump(150)
import sys as _s
_s.exit(1 if fails else 0)
