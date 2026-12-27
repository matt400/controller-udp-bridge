"""Receiver: a game's profile stays while the receiver's own window (or the Game Bar) covers the game, and ends with the game.
    python3 tests/test_game_behind_window.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_autonote, rx_games, rx_profiles
from chk import check, fails

C.GAME_PROFILES = True
running = {"doom.exe", "quake.exe", "python.exe", "explorer.exe"}
W.running_exes = lambda: set(running)
F.pulse = lambda i, kind: pulses.append(kind)
pulses = []
S.alive[0] = True
base = S.profile_key(0)
doom, quake = S.game_key(base, "doom.exe"), S.game_key(base, "quake.exe")
for key in (doom, quake):
    rx_profiles.apply(0, key, {}, save=True)


def front(exe):
    """Put a program in front and run one check of the watcher."""
    FG[0] = exe
    rx_games.poll_once()
    return S.active[0]


check(front("explorer.exe") == base and front("doom.exe") == doom, "the game in front: its profile")
pulses.clear(); rx_autonote.reset()
for cover in ("python.exe", "pythonw.exe", "gamebar.exe"):
    check(front(cover) == doom and S.game == cover, f"{cover} over the game: the profile stays, the foreground program is still the real one")
    check(not rx_games.in_game(), f"{cover}: not in the game (lightbar, console mode)")
check(front("doom.exe") == doom and pulses == [] and rx_autonote.take() == [], "back in the game: no pulse, no second notice")

check(front("explorer.exe") == base, "the desktop: the pad's profile")
check(front("python.exe") == doom, "the window opened from the taskbar (explorer.exe came between): the game's profile again")

rx_profiles.use(0, base)
check(front("doom.exe") == base, "a profile picked in the window for the running game holds back in the game")
check(front("quake.exe") == quake, "... until another game comes to the front")
check(front("python.exe") == quake, "the last game counts, not the first one still running")

running.discard("quake.exe"); rx_games._procs[1] = None
check(front("python.exe") == doom, "that game exited behind the window: the other one that still runs")
running.discard("doom.exe"); rx_games._procs[1] = None
check(front("python.exe") == base and S.profile_game == "python.exe", "no game left: the pad's profile, without a window change")

rx_games.is_running("x.exe")                       # a process snapshot from before the start of the game ...
running.add("doom.exe")
check(front("doom.exe") == doom and front("python.exe") == doom, "... does not make a game started since look closed")

C.GAME_PROFILES = False
S.reload_profile(0)
check(front("doom.exe") == base and front("python.exe") == base, "game_profiles off: always the pad's profile")
sys.exit(1 if fails else 0)
