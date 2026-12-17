"""Receiver: switching the remap profile when the foreground game changes, from the window, and from several threads at once.
  - an automatic profile change (alt-tab) flashes the colour only, no rumble
  - a game change prints nothing for disconnected pads
  - a game profile chosen in the window stays active while the game window is not in front; a window change clears the choice
  - parallel switching (games thread, window) ends in the state active_key() describes
    python3 tests/test_profile_switching.py receiver"""
import contextlib, io, os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_games, rx_profiles as P
from chk import check, fails


def foreground(exe):
    W.foreground_exe = lambda: exe
    rx_games.poll_once()


base = S.profile_key(0)
store.save(base + "@g.exe", {}); S.alive[0] = True
foreground("g.exe")
p = F.pulses[0]
check(p is not None and p[1] == 0 and p[2] == 0, "automatic profile change: colour only, no rumble")
foreground("msedge.exe")

S.alive[1] = False; store.save(S.profile_key(1) + "@g.exe", {})
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    foreground("g.exe")
check("Controller 1" not in buf.getvalue(), "no profile messages for a disconnected pad")
foreground("msedge.exe")

check(P.use(0, base + "@g.exe") and S.active[0] == base + "@g.exe", "choosing a game profile in the window makes it active")
check(not P.use(0, base + "@nope.exe"), "a non-existent profile is rejected")
foreground("g.exe"); foreground("explorer.exe")
check(S.active[0] == base, "back to the game / a window change clears the choice from the window")
P.use(0, base + "@g.exe"); foreground("explorer.exe")
check(S.active[0] == base + "@g.exe", "the same program still in front: the choice stays")
foreground(None)
def unreadable():
    raise OSError("access denied")
W.foreground_exe = unreadable; rx_games.poll_once()
check(S.active[0] == base + "@g.exe" and S.game == "explorer.exe", "the window cannot be read (UAC, the lock screen): nothing changes")
foreground("msedge.exe")
C.GAME_PROFILES = False
foreground("g.exe")
check(S.active[0] == base, "game_profiles off: the game's profile does not turn on by itself")
C.GAME_PROFILES = True
foreground("msedge.exe")

store.save(base + "@h.exe", {"buttons": {"cross": "square"}})
def flip():
    for k in range(300):
        S.set_game("h.exe" if k % 2 else "x.exe")
def reload():
    for _ in range(300):
        S.reload_profile(0)
ts = [threading.Thread(target=flip), threading.Thread(target=reload), threading.Thread(target=reload)]
for t in ts:
    t.start()
for t in ts:
    t.join()
consistent = lambda: S.active[0] == S.active_key(0) and S.remap_maps[0] == S.effective_profile(0, S.active[0])
check(consistent(), "a consistent profile after parallel changes")

# The same race step by step: one thread has chosen the profile of h.exe and not applied it yet when another reports that x.exe
# is in front. Without the lock the second one finishes in between, and the late first one leaves the pad on h.exe's buttons.
inside, started, real_effective = threading.Event(), threading.Event(), S.effective_profile


def paused(i, key, drift=True):
    prof = real_effective(i, key, drift)
    if threading.current_thread().name == "first":
        inside.set()
        started.wait(5)
        second.join(0.3)                     # with the lock the second thread waits for this one, so the time runs out
    return prof


for what, before, target, args in (("another program", "x.exe", S.set_game, ("h.exe",)), ("a change in the editor", "h.exe", S.reload_profile, (0,))):
    S.set_game(before)
    inside.clear(); started.clear()
    first = threading.Thread(target=target, args=args, name="first")
    second = threading.Thread(target=S.set_game, args=("x.exe",), name="second")
    S.effective_profile = paused
    try:
        first.start()
        check(inside.wait(5), f"{what}: the first thread is in the middle of the change")
        second.start()
        started.set()
        first.join(5); second.join(5)
    finally:
        S.effective_profile = real_effective
    check(S.game == "x.exe" and S.active[0] == base and consistent(), f"{what}: the next change waits for it to finish")
S.set_game(None)

sys.exit(1 if fails else 0)
