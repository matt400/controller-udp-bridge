"""On-screen keyboard window (rx_qt_osk): never takes the focus, shows for a field with a pad, follows it, hides, draws."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication
import rx_console, rx_osk, rx_osk_focus, rx_qt_osk

app = QApplication.instance() or QApplication([])
W.focus_window = lambda: 1
W.send_text = lambda t: None
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
rx_console.ctl.on = True
beat = [time.monotonic()]
kb = rx_osk.Keyboard(generation=lambda: 1, heartbeat=lambda: beat[0], dismiss=lambda: None)
win = rx_qt_osk.KeyboardWindow(kb)

flags = win.windowFlags()
check(bool(flags & Qt.WindowType.WindowDoesNotAcceptFocus) and bool(flags & Qt.WindowType.Tool)
      and bool(flags & Qt.WindowType.WindowStaysOnTopHint), "a tool window, on top, that does not accept the focus")
check(win.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating) and win.focusPolicy() == Qt.FocusPolicy.NoFocus,
      "shown without activating, no focus")
check(not win.isVisible() and not win.timer.isActive(), "starts hidden and idle")

screen = QGuiApplication.primaryScreen().availableGeometry()
win.bridge.target.emit((True, 1, None, False))
app.processEvents()
check(not win.isVisible() and win.timer.isActive(), "a field but no pad connected: stays hidden, the timer waits for one")

state(0)
beat[0] = time.monotonic()
win.tick()
check(win.isVisible() and S.states[0].osk, "a pad connected: shown, the pad held")
check(screen.contains(win.geometry()), f"within the work area: {win.geometry()} in {screen}")

field = (100, 100, 400, 130)
win.bridge.target.emit((True, 1, field, False))
app.processEvents()
check(win.y() == 140, f"under the field: {win.geometry()}")
win.bridge.target.emit((True, 1, (100, 300, 400, 330), False))
app.processEvents()
check(win.y() == 340, f"the field moved: the window follows it ({win.y()})")

img = win.grab()
check(not img.isNull() and img.width() == win.width(), "draws (keys, cursors, hint)")
kb.input.left, kb.input.right = (0, 0), (0, 0)
check(not win.grab().isNull(), "draws both stick cursors on one key")

win.bridge.target.emit((False, 2, None, False))
app.processEvents()
check(not win.isVisible(), "the focus left the field: hidden")
state(0)
win.tick()
check(not S.states[0].osk and not win.timer.isActive(), "inputs up: the pad goes back, the timer stops")

win.bridge.target.emit((True, 3, None, True))
beat[0] = time.monotonic()
win.tick()
check(win.isVisible() and S.states[0].osk, "a password field shows it too")
win.close()
check(not S.states[0].osk and not win.timer.isActive(), "closing the window gives the pad back")

rx_osk_focus.watch = None
check(rx_qt_osk.install() is None, "no focus thread (not Windows / no UIA): no keyboard window")

sys.exit(1 if fails else 0)
