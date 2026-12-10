"""Console mode screen: the map in Settings, show_only through a fake user32, the fallback when the screen is gone."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
import types
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

import rx_console, rx_display as D, rx_qt_screenpick as P
from chk import check, ok, raises

mons = [D.Monitor("A", "Dell", True, 0, 0, 2560, 1440), D.Monitor("B", "LG TV", False)]
rects = P.layout_rects(mons, 600, 150)
check(rects[0].right() < rects[1].left() and all(r.left() >= 0 and r.right() <= 600 for r in rects), f"side by side: {rects}")
check(P.layout_rects([], 600, 150) == [], "no screens")

pick = P.ScreenPicker()
pick.load("", mons)
check(pick.value() == "" and pick.auto.isChecked(), "automatic by default")
pick.map.buttons[1].click()
check(pick.value() == "B" and not pick.auto.isChecked() and not pick.map.buttons[0].isChecked(), "a click picks one screen")
pick.map.buttons[1].click()
check(pick.value() == "B" and pick.map.buttons[1].isChecked(), "a second click keeps it")
pick.auto.click()
check(pick.value() == "" and not any(b.isChecked() for b in pick.map.buttons), "back to automatic")
pick.load("GONE", mons)
check(pick.value() == "GONE" and len(pick.map.buttons) == 3, "a stored screen that is not connected stays listed")
ok("screen picker")


def path(active):
    p = D.PATH_INFO()
    p.flags = D.PATH_ACTIVE if active else 0
    return p


found = {"A": (path(True), "Dell"), "B": (path(False), "LG TV")}
D._connected = lambda u: (found, [])
calls, results = [], []
D._user32 = lambda: types.SimpleNamespace(
    SetDisplayConfig=lambda n, p, m, modes, flags: calls.append((n, p[0].flags, flags)) or (results.pop(0) if results else 0))
D.show_only("A")
check(not calls, "already the only active screen -> no flicker")
D.show_only("B")
check(len(calls) == 1 and calls[0][1] & D.PATH_ACTIVE and calls[0][2] & D.SDC_TOPOLOGY_SUPPLIED, f"remembered layout: {calls}")
calls.clear(); results[:] = [87]
D.show_only("B")
check(len(calls) == 2 and calls[1][2] & D.SDC_USE_SUPPLIED_DISPLAY_CONFIG, f"no remembered layout -> Windows picks modes: {calls}")
results[:] = [87, 5]
raises(OSError, lambda: D.show_only("B"), "refused -> exception")
raises(LookupError, lambda: D.show_only("C"), "not connected -> exception")
ok("show_only")

log = []
rx_console._display = lambda mode: log.append(mode)
rx_console._tv_display("")
rx_console._tv_display("B")
check(log == ["tv"], f"empty = second screen, a picked one does not use it: {log}")
rx_console._tv_display("C")
check(log == ["tv", "tv"], "a missing screen falls back to the second one")
ok("console mode display choice")
