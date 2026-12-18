"""Receiver: a game's trigger effects and their release when the game closes never overwrite each other.

forget_ended_games (the foreground watcher's thread) asks Windows whether the owner still runs - slow - and used to write
"no effects" afterwards without looking again: effects a game set in the meantime were wiped.
    python3 tests/test_feedback_trig_lock.py receiver"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_feedback as F
import rx_state as S

from chk import check, fails

EFFECT_A = bytes([0x21]) + bytes(10)
EFFECT_B = bytes([0x26]) + bytes(10)
f = F.fb[0]

# the old game's effects; it closed, a new game takes the foreground
S.game = "old.exe"
F.game(0, trig=(EFFECT_A, None))
check(f.trig_owner == "old.exe" and f.trig[0] == EFFECT_A, "the old game's effect is stored")
S.game = "new.exe"


def slow_running(exe):
    """While Windows is being asked, the new game sets its own effect (the backend thread)."""
    F.game(0, trig=(EFFECT_B, None))
    return False


released = F.forget_ended_games(slow_running)
check(released == [], f"nothing released: the effects changed meanwhile ({released})")
check(f.trig[0] == EFFECT_B and f.trig_owner == "new.exe", f"the new game's effect stays: {f.trig!r} {f.trig_owner}")

# a plain release still works
S.game = "other.exe"
check(F.forget_ended_games(lambda exe: False) == [0] and f.trig == F.NO_GAME_TRIG and f.trig_owner is None,
      "a closed game's effects are released")
check(F.forget_ended_games(lambda exe: True) == [], "nothing left to release")
S.game = "front.exe"
F.game(0, trig=(EFFECT_A, None))
check(F.forget_ended_games(lambda exe: False) == [] and f.trig[0] == EFFECT_A,
      "the foreground game's effects stay even when the process snapshot misses it")
S.game = None
F.game(0, trig=(EFFECT_B, None))              # set while no program was known
S.game = "other.exe"
check(F.forget_ended_games(lambda exe: False) == [] and f.trig[0] == EFFECT_B and f.trig_owner is None,
      "effects of an unknown program stay until the game changes them or the pad disconnects")
F.reset(0)

# release_trig refuses a stale snapshot
S.game = "a.exe"
F.game(0, trig=(EFFECT_A, None))
seen = f.trig
F.game(0, trig=(EFFECT_B, None))
check(not f.release_trig("a.exe", seen) and f.trig[0] == EFFECT_B, "a stale snapshot does not release newer effects")
check(f.release_trig("a.exe", f.trig) and f.trig == F.NO_GAME_TRIG, "the current snapshot does")

# a release and a game report never interleave: each waits while the other holds the state (a loop cannot show it -
# the window between the check and the write is too short; holding the lock stops the other side exactly there)
S.game = "game.exe"
F.game(0, trig=(EFFECT_A, None))
owner, trig = f.trig_owner, f.trig
done: list[bool] = []
with f._lock:                                # the backend thread is writing a game report
    t = threading.Thread(target=lambda: done.append(f.release_trig(owner, trig)))
    t.start()
    t.join(0.05)
    check(t.is_alive(), "a release waits for a game report in progress")
t.join(1.0)
check(done == [True] and f.trig == F.NO_GAME_TRIG, f"... then releases what it saw: {done} {f.trig!r}")
with f._lock:                                # the watcher is releasing
    t = threading.Thread(target=lambda: F.game(0, trig=(EFFECT_B, None)))
    t.start()
    t.join(0.05)
    check(t.is_alive(), "a game report waits for a release in progress")
t.join(1.0)
check(f.trig == (EFFECT_B, None) and f.trig_owner == "game.exe", f"... then its effect is kept: {f.trig!r}")

S.stop.set()
print("FEEDBACK TRIG LOCK", "OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
