"""Window: the event log stays inside a short window on every page (the area above it scrolls instead of pushing it out)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, TMP
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")

import rx_audio
import rx_console
import rx_diag
import rx_qt
from chk import ok
from rx_console import Console, ConsoleConfig

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
rx_diag.init(C.NUM_PADS)

HEIGHT = 560                                     # shorter than the settings page's tab column used to need


def pump(ms: int = 80) -> None:
    QTest.qWait(ms)


def log_inside(page: str) -> None:
    """The log panel is shown, at least its minimum height, and its bottom edge is inside the window."""
    panel = win.log_panel
    bottom = panel.mapTo(win, panel.rect().bottomLeft()).y()
    assert panel.isVisible(), f"{page}: the log is shown"
    assert win.height() == HEIGHT, f"{page}: the window keeps its height ({win.height()} px)"
    assert panel.height() >= panel.minimumHeight(), f"{page}: the log keeps its minimum height ({panel.height()} px)"
    assert bottom < win.height(), f"{page}: the log ends inside the window ({bottom} >= {win.height()})"


win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, HEIGHT)
win.show()
pump(150)
win.log_btn.click()
pump()
log_inside("pad view")
ok("pad view: the log opens inside a short window")

win.diag_btn.click()
pump()
log_inside("diagnostics")
win.diag_btn.click()
pump()
ok("diagnostics: the log stays inside")

win.open_settings()
pump(150)
log_inside("settings")
ok("settings: the tab column scrolls, the log stays inside")

win.close_settings()
win.save_settings()
win.close()
pump()
again = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
again.resize(1280, HEIGHT)
again.show()
pump(150)
assert again.log_btn.isChecked() and again.log_panel.isVisible(), "an open log is open again after a restart"
ok("restart: the log comes back open")
