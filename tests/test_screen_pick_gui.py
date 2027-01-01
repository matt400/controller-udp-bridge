"""Console mode screens: their numbers, maps, sounds and cards in Settings, show() / layout() through a fake user32, the fallback when one is gone."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
import types
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])

import rx_console, rx_display as D, rx_qt_scenes as P
from chk import check, fails, ok, raises

M = D.Monitor
desk = [M("L", "Dell", True, 0, 1440, 2560, 1440), M("R", "Dell", True, 2560, 1440, 2560, 1440), M("T", "LG TV", True, 1000, 0, 2560, 1440)]
shown = P.number(desk)
check([(s.id, s.name) for s in shown] == [("T", "LG TV (1)"), ("L", "Dell (2)"), ("R", "Dell (3)")],
      f"numbered as one reads them, two equal models stay apart: {[s.name for s in shown]}")
dark = [M("T", "LG TV", True, 0, 0, 3840, 2160), M("L", "Dell", False), M("R", "Dell", False)]
again = P.number(dark)
check({s.id: s.n for s in again} == {"T": 1, "L": 2, "R": 3}, "console mode on, the others dark: the numbers and places stay")
check([s.size for s in again][1:] == ["teraz bez obrazu"] * 2, "a dark screen says so")
new = P.number([M("A", "AOC", True, 0, 0, 1920, 1080), M("N", "", False)], ("A", "GONE", ""))
check([(s.id, s.name, s.here) for s in new] == [("A", "AOC (1)", True), ("N", "Ekran (2)", True), ("GONE", "Wybrany wcześniej ekran (3)", False)],
      f"a screen without a name, a stored one that is not connected: {new}")
ok("numbering")

# ---------- the maps ----------
pic = P.look(shown, ("T", "R"), "T")
check([(s[4], s[5]) for s in pic.screens] == [(True, True), (False, False), (True, False)], "lit screens and the one with the sound")
from PySide6.QtCore import QRectF
rects = P.map_rects(pic, QRectF(0, 0, 200, 64), 4)
check(all(QRectF(-1, -1, 202, 66).contains(r) for r in rects) and rects[0].bottom() < rects[1].top() and rects[1].right() < rects[2].left(),
      f"the map keeps the places and fits: {rects}")
check(P.map_rects(P.Look(()), QRectF(0, 0, 10, 10), 4) == [], "no screens, no map")
view = P.MapView(200, 64)
view.show_look(pic)
check(not view.grab().toImage().isNull(), "it paints")
ok("maps")

# ---------- the sounds ----------
outs = [("TV out", "LG TV (NVIDIA High Definition Audio)"), ("spk", "Speakers (Realtek)"), ("a", "Box (1)"), ("b", "Box (2)"), ("d", "Dell (HDMI)")]
check(P.output_screen("TV out", outs, shown).id == "T" and P.output_screen("spk", outs, shown) is None, "an output is matched with its screen by name")
check(P.output_screen("d", outs, shown) is None, "two screens of that name: not guessed")
check(P.sound_names(outs, shown) == [("spk", "Speakers"), ("a", "Box (1)"), ("b", "Box (2)"), ("d", "Dell"), ("TV out", "LG TV (1)")],
      f"speakers first, then the screens by their numbered names: {P.sound_names(outs, shown)}")
ok("sounds")

# ---------- any set of screens ----------
picks = P.ScreenPicks()
picks.load(shown, ("T",))
changed = []
picks.changed.connect(lambda: changed.append(picks.value()))
picks.buttons["L"].click()
check(picks.value() == ("T", "L") and changed == [("T", "L")], f"two screens: {picks.value()}")
picks.buttons["T"].click(); picks.buttons["L"].click()
check(picks.value() == ("L",) and len(changed) == 2, f"the last one cannot be switched off: {picks.value()} {changed}")
cards = P.ScreenCards()
cards.load(shown, "T")
check(cards.buttons["T"].isChecked() and "Tu grasz, 2560 × 1440" in cards.buttons["T"].text() and not cards.buttons["L"].isChecked(), "the play screen's card")
got = []
cards.picked.connect(got.append)
cards.buttons["R"].click()
check(got == ["R"], "a click picks another one")
ok("screen cards")


def path(active, source):
    p = D.PATH_INFO()
    p.flags = D.PATH_ACTIVE if active else 0
    p.sourceInfo.id = source
    return p


# A is lit from source 0, B and C are dark and could use 0 or 1
found = {"A": ([path(True, 0), path(False, 1)], "Dell"), "B": ([path(False, 0), path(False, 1)], "LG TV"),
         "C": ([path(False, 0), path(False, 1)], "Old")}
D._targets = lambda u: (found, [])
calls, results = [], []


def configure(n, paths, _m, _modes, flags):
    """SetDisplayConfig: note the sources and whether each path is active."""
    calls.append(([paths[i].sourceInfo.id for i in range(n)], all(paths[i].flags & D.PATH_ACTIVE for i in range(n)), flags))
    return results.pop(0) if results else 0


D._user32 = lambda: types.SimpleNamespace(SetDisplayConfig=configure)
D.show(("A",))
check(not calls, "already the only active screen -> no flicker")
check(D.layout() == (("A",), False), "what is lit now")
D.show(("B",))
check(len(calls) == 1 and calls[0][1] and calls[0][2] & D.SDC_TOPOLOGY_SUPPLIED, f"remembered layout: {calls}")
calls.clear()
D.show(("A", "B"))
check(calls[0][0] == [0, 1], f"two screens get a part of the desktop each, not one shared: {calls}")
raises(OSError, lambda: D.show(("A", "B", "C")), "more screens than the card can light -> exception")
calls.clear(); results[:] = [87]
D.show(("B",))
check(len(calls) == 2 and calls[1][2] & D.SDC_USE_SUPPLIED_DISPLAY_CONFIG, f"no remembered layout -> Windows picks modes: {calls}")
results[:] = [87, 5]
raises(OSError, lambda: D.show(("B",)), "refused -> exception")
raises(LookupError, lambda: D.show(("GONE",)), "not connected -> exception")
found["B"][0][0].flags = D.PATH_ACTIVE
check(D.layout() == (("A", "B"), True), "two screens on one source mirror each other")
calls.clear()
D.show(("A", "B"))
check(len(calls) == 1, "mirrored is not what was asked for: each gets its own part")
check(D.distinct([[1, 2], [1]]) == [1, 0] and D.distinct([[1], [1]]) is None and D.distinct([]) == [], "distinct sources")
ok("show / layout")

log = []
rx_console._display = lambda mode: log.append(mode)
rx_console._tv_display("")
rx_console._tv_display("B")
check(log == ["tv"], f"empty = second screen, a picked one does not use it: {log}")
rx_console._tv_display("GONE")
check(log == ["tv", "tv"], "a missing screen falls back to the second one")
ok("console mode display choice")
sys.exit(1 if fails else 0)
