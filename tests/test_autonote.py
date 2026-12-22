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
C.GAME_PROFILES = False
A.after_change("doom.exe", [], True, now=130.0)
assert A.take(now=131.0) == [], "game_profiles off: no offer, the profile would never be used"
C.GAME_PROFILES = True
A.after_change("doom.exe", [], True, now=140.0)
assert [x.exe for x in A.take(now=141.0)] == ["doom.exe"], "and the game still gets its offer once they are on"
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
off = S.game_key(S.profile_key(1), exe)
rx_profiles.apply(1, off, {})
S.override[1] = off; S.reload_profile(1)
assert S.active[1] == off, "the slot without a pad is on the game's profile too"
A.after_change(exe, [0, 1], True, now=300.0)
assert [x.slot for x in A.take(now=301.0)] == [0], "only the connected pad is announced"
moved = S.set_game("explorer.exe")
assert moved == [0, 1] and S.active[0] == base
A.after_change("explorer.exe", moved, False, now=310.0)
assert A.take(now=311.0) == [], "back on the pad profile: nothing to announce"
ok("no note for an offline pad or for leaving the game")

# stale notes are dropped, the queue is bounded
A.reset()
S.set_game(exe)
A.after_change(exe, [0], False, now=1000.0)
assert len(A.take(now=1000.0 + A.MAX_AGE_S)) == 1, "a note just within the limit is shown"
A.after_change(exe, [0], False, now=1000.0)
assert A.take(now=1000.0 + A.MAX_AGE_S + 1) == [], "the user was away: not shown"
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
rx_games.poll_once()
assert A.take() == [], "the same program still in front: no second note"
FG[0] = "newgame.exe"; rx_games.poll_once()
assert [(x.kind, x.exe) for x in A.take()] == [(A.SUGGEST, "newgame.exe")], "a game without a profile: the offer"
FG[0] = "notepad.exe"; rx_games.poll_once()
assert A.take() == [], "a program that is not a game: no offer"
ok("rx_games.poll_once queues the notes")

# Windows' own processes hold the foreground for a moment (dwm.exe when the receiver starts): no offer, no game, not a recent one
rx_games.recent.clear()
for name in ("dwm.exe", "consent.exe", "logonui.exe", "sihost.exe"):
    FG[0] = name; rx_games.poll_once()
    assert S.game == name and A.take() == [], f"{name}: no offer"
    assert not rx_games.in_game() and rx_games.recent == [], f"{name}: not a game"
FG[0] = "javaw.exe"; rx_games.poll_once()
assert [x.exe for x in A.take()] == ["javaw.exe"], "a game run by Java still gets its offer"
ok("Windows' own processes are never games")

# notes that cannot be shown yet go back to the front, in order
A.reset()
a, b, c = (A.Note(A.SWITCHED, 0, "a.exe", 500.0), A.Note(A.SUGGEST, 0, "b.exe", 501.0), A.Note(A.SWITCHED, 1, "c.exe", 502.0))
for x in (a, b, c):
    A._queue.append(x)
first, *rest = A.take(now=503.0)
A._queue.append(A.Note(A.SWITCHED, 0, "d.exe", 503.0))         # the watcher thread adds one while the window shows the first
A.requeue(rest)
assert first is a and [x.exe for x in A.take(now=505.0)] == ["b.exe", "c.exe", "d.exe"]
ok("requeue: the rest waits in order, ahead of newer notes")
