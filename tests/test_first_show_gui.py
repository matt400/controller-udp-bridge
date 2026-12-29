"""Window: the first showing. A pad connected before the window exists (autostart) must not show it half-built: it stayed white until
the event loop ran. The delayed placement, which repairs a partly white window, does not take the program that was in front before
for a game, and behind a real game it waits.
    python3 tests/test_first_show_gui.py receiver"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, FG, S, TMP, state, store
from PySide6.QtTest import QTest

import rx_games
import rx_qt
import rx_winapi
from chk import check, qwait_for

C.cfg["tray"] = False
C.GAME_PROFILES = True
F.pulse = lambda i, kind: None
rx_winapi.foreground_window = lambda: (1, "explorer.exe")

# ---------- a pad with a game profile is connected before the window is made ----------
store.save(S.game_key(S.profile_key(0), "eldenring.exe"), {"buttons": {"cross": "circle"}})
FG[0] = "eldenring.exe"
rx_games.poll_once()
S.alive[0] = True
S.want[0].set()
state(0, batt=80)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
check(not win.isVisible(), "the window is not shown while it is being built")
qwait_for(win.isVisible, 2)
check(win.isVisible(), "the event loop shows it")

# ---------- the delayed placement ----------
placed = []
real = win.place_on_screen
win.place_on_screen = lambda: placed.append(1) or real()
QTest.qWait(400)
placed.clear()
S.game = "eldenring.exe"
win.isActiveWindow = lambda: True
win._reapply_windowed()
check(placed == [1], "this window in front: placed although the last program read was a game")
win.isActiveWindow = lambda: False
placed.clear()
win._reapply_windowed()
check(placed == [] and win._place_pending, "behind a game: not touched, the placement is due")
S.game = "explorer.exe"
win.slow_tick()
check(bool(placed) and not win._place_pending, "after the game: placed")
print("FIRST SHOW OK")
