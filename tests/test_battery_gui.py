"""Receiver window: the battery glyphs - the sender pill, the pad tiles and the stage badge while a pad charges (moving light)."""
import os, sys, time
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_games
import rx_qt
import rx_qt_style as ST
rx_games.in_game = lambda exe=None: False    # the desktop: the charging light may move
import rx_qt_battery as B
import rx_settings
from chk import ok
pump = lambda ms=40: QTest.qWait(ms)

win = rx_qt.create_window(os.path.join(TMP, "ui.ini")); win.resize(1180, 760); win.show(); pump(150)
pill = win.sender


def refresh(batt, online=True):
    S.last_pkt = time.monotonic() if online else 0.0
    S.sender_build = ("abc1234", 1_700_000_000, 0, time.monotonic()) if online else None
    S.sender_batt = batt
    win.online = None
    win.slow_tick(); pump(60)


def px_at(frac_x, y):
    img = pill.grab().toImage()
    return QColor(img.pixel(int(img.width() * frac_x), y))


# ---------- no battery (a Raspberry Pi): the old look ----------
refresh(None)
assert "Nadajnik online" in pill.text() and "%" not in pill.text() and not pill.property("battery")
assert not pill.animating() and not B.CLOCK.active()
ok("no battery: a plain pill, no percentage, no animation")

# ---------- a battery, discharging ----------
refresh((60, False))
assert pill.text().startswith("●  Nadajnik online") and "abc1234" in pill.text() and "%" not in pill.text(), pill.text()
assert pill.property("battery") is True and pill._pct == 60 and not pill.animating()
assert "Bateria nadajnika: 60%" in pill.toolTip() and "ładuje" not in pill.toolTip()
assert pill._color == QColor(ST.LEVEL["ok"])
wide = pill.sizeHint().width()
refresh(None)
assert pill.sizeHint().width() < wide, "the battery part takes its own room in the pill"
refresh((60, False))
ok("discharging: the battery glyph and its percentage, no animation")

# ---------- charging: the light moves ----------
refresh((60, True))
assert pill.animating() and B.CLOCK.active() and "(ładuje się)" in pill.toolTip()
frames = set()
for _ in range(6):
    pump(130)
    frames.add(pill.grab().toImage().bits().tobytes())
assert len(frames) > 1, "the light runs through the battery"
refresh((60, False))
assert not pill.animating(), "charging stopped -> no animation"
ok("charging: the light runs through the battery and stops with the charging")

# ---------- level colour ----------
refresh((10, False))
assert pill._color == QColor(ST.LEVEL["bad"])
refresh((25, False))
assert pill._color == QColor(ST.LEVEL["warn"])
old = rx_settings.cur
rx_settings.apply(replace(old, lightbar=replace(old.lightbar, low_pct=40)))       # nothing new came from the sender
S.last_pkt = time.monotonic()
win.slow_tick()
assert pill._color == QColor(ST.LEVEL["bad"]), "a new low battery threshold colours the pill at once"
rx_settings.apply(old)
refresh((100, True))
assert pill.text().startswith("●  Nadajnik online") and not pill.animating(), "full on the cable: the bolt stays, nothing moves"
pill.grab()                                                       # a full charging pill paints without a painter error
ok("the fill colour follows the level (low red, up to 30 % amber, otherwise green)")

# ---------- a game in the foreground: no repaint ----------
refresh((60, True))
paints = []
pill.update = lambda *a: paints.append(1)
rx_games.in_game = lambda exe=None: True
pump(150)
assert not paints, "a game in the foreground: the light does not repaint"
rx_games.in_game = lambda exe=None: False
pump(150)
assert paints, "back on the desktop: the light repaints"
del pill.update
ok("the light pauses while a game is in the foreground")

# ---------- offline ----------
refresh((100, True), online=False)
assert "offline" in pill.text() and not pill.property("battery") and not pill.animating()
ok("offline: the pill has no battery and no animation")

# ---------- a pad on the cable: its tile and the badge on the stage ----------
from proto import STATE_CHARGING
win.select_pad(0)
S.alive[0] = True
S.batt_info[0] = (55, STATE_CHARGING)
win.refresh_all(); win.slow_tick(); pump(60)
tile = win.strip.tiles[0]
assert tile.data.charging and tile.data.pct == 55, tile.data
badge = win.charge_badge
assert badge.isVisible() and "55%" in badge.text() and B.CLOCK.active(), badge.text()
frames = set()
for _ in range(5):
    pump(130)
    frames.add(badge.grab().toImage().bits().tobytes())
assert len(frames) > 1, "the badge's battery light moves"
S.batt_info[0] = (100, STATE_CHARGING)
win.slow_tick(); pump(60)
assert badge.isVisible() and badge.text() == "Naładowany", "full on the cable: 'Charged', still shown"
S.batt_info[0] = (100, 0)
win.slow_tick(); pump(60)
assert not badge.isVisible() and not win.strip.tiles[0].data.charging, "off the cable: no badge"
ok("a charging pad: battery glyph in its tile and a moving 'Charging · 55%' badge on the stage")
