"""Window: the settings form is built in the background a tab at a time, so opening Settings is instant.

Covers: a lazy form builds in the same order as an eager one (same tabs, same Tab order), the window warms the form it
will need after startup, opening uses it, opening before it is done finishes it, a layout change drops a half-built form
for the wrong use, and nothing is built while a game is in front.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, TMP
from PySide6.QtGui import QHideEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")

import rx_audio
import rx_console
import rx_diag
import rx_games
import rx_qt
from chk import ok, qwait_for
from rx_console import Console, ConsoleConfig
from rx_qt_console import ConsoleSettings

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
rx_diag.init(C.NUM_PADS)
rx_qt.WARM_DELAY_MS = 50

app = QApplication.instance() or QApplication([])
eager = ConsoleSettings(None, embedded=True)
lazy = ConsoleSettings(None, embedded=True, lazy=True)
assert not lazy.built() and lazy.tabs.count() == 0, "a lazy form starts empty"
steps = 0
while lazy.build_next():
    steps += 1
assert lazy.built() and steps >= 12, f"one step per tab and the button row ({steps + 1})"
assert [lazy.tabs.tabText(i) for i in range(lazy.tabs.count())] == [eager.tabs.tabText(i) for i in range(eager.tabs.count())], \
    "the same tabs in the same order"
lazy.reload()
assert lazy.save_btn.isEnabled() and lazy.status.text() == "", "a finished lazy form reloads like an eager one"
ok("a lazy form builds step by step into the same tabs")

win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720)
win.show()
assert qwait_for(lambda: win.settings_dlg is not None, 15), "after startup the settings page is built in the background"
dlg = win.settings_dlg
assert dlg.built() and dlg.embedded and win._warming is None, "a complete page form, nothing left warming"
t = time.perf_counter()
win.open_settings()
QTest.qWait(0)
assert win.settings_dlg is dlg and win.main_stack.currentWidget() is dlg, "opening uses the warmed form"
ok(f"opening the warmed settings page: {(time.perf_counter() - t) * 1000:.0f} ms")
win.close_settings()

win.settings_dlg = None                               # as if it was never built: start warming, open mid-way
win.main_stack.removeWidget(dlg)
dlg.deleteLater()
win._warm_timer.stop()
win.warm_settings()
half = win._warming[1]
assert not half.built(), "one step in, the form is not complete"
QApplication.sendEvent(half, QHideEvent())            # the main window minimised or hidden in the first seconds after startup
assert not half.built(), "hiding a half-built form neither fails nor builds the rest"
win.open_settings()
assert win.settings_dlg is half and half.built() and win._warming is None, "opening early finishes the half-built form"
win.close_settings()
ok("opening before the background build ends finishes that form (no second one)")

win.settings_dlg = None                               # the build starts while the window is in the tray, then the window opens
win._warm_timer.stop()
win.hide()
win.warm_settings()
win._warm_timer.stop()
half = win._warming[1]
win.show()
QTest.qWait(50)
assert not half.built() and not half.isVisible(), "a half-built form does not show up with the window"
win._drop_warming()
ok("a form started while the window is hidden stays hidden")

win._settings_model = None
win._warm_timer.stop()
real = rx_games.in_game
rx_games.in_game = lambda: True
win.set_ui_mode("console", animate=False)
win.warm_settings()
assert win._warming is None and win._warm_timer.isActive() and win._warm_timer.interval() == rx_qt.WARM_RETRY_MS, \
    "a game in front: nothing is built, a retry is scheduled"
rx_games.in_game = real
win.warm_settings()
kind, first = win._warming
assert kind == "model", "the Console layout warms its own form"
win.set_ui_mode("pc", animate=False)
win.warm_settings()
assert win._warming is None or win._warming[1] is not first, "a layout change drops the form for the other use"
ok("a game in front waits; a layout change switches the background form")
