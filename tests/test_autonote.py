"""Receiver: notes after a foreground change (rx_autonote): the switch toast with its undo and the one-time offer of a profile."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_autonote as A, rx_games, rx_profiles
from chk import ok

C.GAME_PROFILES = True
S.alive[0], S.alive[1] = True, False
base = S.profile_key(0)
exe = "eldenring.exe"

# a game without a profile: one offer, for the first connected pad, once per program
A.reset()
A.after_change(exe, [], True, now=100.0)
n = A.take(now=101.0)
assert [(x.kind, x.slot, x.exe) for x in n] == [(A.SUGGEST, 0, exe)]
A.after_change(exe, [], True, now=110.0)
assert A.take(now=111.0) == [], "each program is offered once per run"
A.after_change("chrome.exe", [], False, now=120.0)
assert A.take(now=121.0) == [], "a program that is not a game is never offered"
ok("offer: a game without a profile, once, never for a non-game")

# a pad that already has the profile switches by itself: a note with the pad, no offer
B_ok, _m = rx_profiles.apply(0, S.game_key(base, exe), {}, save=True)
assert B_ok
A.reset()
S.set_game("explorer.exe")
moved = S.set_game(exe)
assert moved == [0] and "@" in S.active[0]
A.after_change(exe, moved, True, now=200.0)
n = A.take(now=201.0)
assert [(x.kind, x.slot) for x in n] == [(A.SWITCHED, 0)], "no offer when every connected pad has the profile"
ok("switch: a note for the pad that took the game profile")

# a pad that is not connected gets no note; a switch back to the desktop is not announced
A.reset()
A.after_change(exe, [1], True, now=300.0)
assert A.take(now=301.0) == []
moved = S.set_game("explorer.exe")
assert moved == [0] and S.active[0] == base
A.after_change("explorer.exe", moved, False, now=310.0)
assert A.take(now=311.0) == [], "back on the pad profile: nothing to announce"
ok("no note for an offline pad or for leaving the game")

# stale notes are dropped, the queue is bounded
A.reset()
A.after_change(exe, [0], False, now=0.0)
assert A.take(now=A.MAX_AGE_S + 1) == [], "the user was away: not shown"
for k in range(A.QUEUE_MAX + 5):
    A._queue.append(A.Note(A.SWITCHED, 0, f"g{k}.exe", 1000.0))
assert len(A.take(now=1001.0)) == A.QUEUE_MAX
ok("queue: stale notes dropped, bounded")

# the undo puts the pad back on its own profile until the next change
S.set_game(exe)
assert S.active[0] == S.game_key(base, exe)
assert A.undo(0) and S.active[0] == base and S.override[0] == base
S.set_game("explorer.exe"); S.set_game(exe)
assert S.active[0] == S.game_key(base, exe) and S.override[0] is None, "the next program change is automatic again"
ok("undo: the pad profile until the program changes")

# the watcher feeds the queue (rx_games.poll_once)
A.reset(); S.set_game("explorer.exe")
FG[0] = exe
rx_games.poll_once()
assert [x.kind for x in A.take()] == [A.SWITCHED]
ok("rx_games.poll_once queues the notes")

# notes that cannot be shown yet go back to the front, in order
A.reset()
a, b, c = (A.Note(A.SWITCHED, 0, "a.exe", 500.0), A.Note(A.SUGGEST, 0, "b.exe", 501.0), A.Note(A.SWITCHED, 1, "c.exe", 502.0))
for x in (a, b, c):
    A._queue.append(x)
first, *rest = A.take(now=503.0)
A.requeue(rest)
A._queue.append(A.Note(A.SWITCHED, 0, "d.exe", 504.0))
assert first is a and [x.exe for x in A.take(now=505.0)] == ["b.exe", "c.exe", "d.exe"]
ok("requeue: the rest waits in order, ahead of newer notes")
