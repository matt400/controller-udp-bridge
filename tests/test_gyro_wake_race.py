"""Receiver: a state change that turns the gyro mouse on wakes its thread, even when a newer state replaces it right away;
without a velocity the thread sleeps until woken (no wake-up every 0.25 s).

set_remap / set_blocked read gyro_vel after releasing S.lock; the network thread could recompute the state in between, so the
wake-up followed that newer state instead of the change that was just made.
    python3 tests/test_gyro_wake_race.py receiver"""
import os, sys, types
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_state as S

from chk import check, fails, wait_for

real_recompute, real_notify = S.recompute, S.notify


def recompute_mouse(s, prof):
    """The profile in use drives the mouse with the gyro: this change produces a velocity."""
    s.gyro_vel = (100.0, 0.0)


def newer_state(i):
    """The network thread recomputes the pad between the lock and the read: in its state the gyro is still."""
    S.states[i].gyro_vel = None
    real_notify(i)


S.recompute, S.notify = recompute_mouse, newer_state
try:
    S.gyro_wake.clear()
    S.set_remap(0, S.remap_maps[0])
    check(S.gyro_wake.is_set(), "set_remap: the gyro thread wakes for the change it made")
    S.gyro_wake.clear()
    S.set_blocked(0, True)
    check(S.gyro_wake.is_set(), "set_blocked: the same")
    S.gyro_wake.clear()
    S.set_osk(0, True)
    check(S.gyro_wake.is_set(), "set_osk: the same")
    S.gyro_wake.clear()

    def recompute_still(s, prof):
        s.gyro_vel = None

    S.recompute = recompute_still
    S.set_blocked(0, False)
    S.set_osk(0, False)
    check(not S.gyro_wake.is_set(), "no gyro velocity: no wake-up")
finally:
    S.recompute, S.notify = real_recompute, real_notify

# the thread itself: asleep without a velocity (no periodic wake-ups), moves the cursor once woken, ends on the shutdown wake
import threading, time
import rx_gyro, rx_hidmouse


class CountingEvent(threading.Event):
    waits = 0

    def wait(self, timeout=None):
        CountingEvent.waits += 1
        return super().wait(timeout)


moves = []
rx_hidmouse.send = lambda kind, dx, dy: moves.append((dx, dy))
rx_gyro.boost_thread = lambda: None
S.gyro_wake = CountingEvent()
for s in S.states:
    s.gyro_vel = None
th = threading.Thread(target=rx_gyro.mouse_thread, daemon=True)
th.start()
time.sleep(0.8)
check(CountingEvent.waits == 1 and not moves, f"no gyro velocity: one wait, no periodic wake-ups ({CountingEvent.waits} waits in 0.8 s)")
S.states[0].gyro_vel = (1000.0, 0.0)
S.gyro_wake.set()
time.sleep(0.1)
check(sum(dx for dx, _ in moves) > 20, f"woken with a velocity: the cursor moves ({sum(dx for dx, _ in moves)} px)")
moves.clear(); S.states[0].gyro_vel = (50.0, 0.0)          # ~0.1 px per step: only the carried remainder moves the cursor
check(wait_for(lambda: sum(dx for dx, _ in moves) >= 3), "a slow rotation is not lost to rounding")
S.states[0].gyro_vel = None
time.sleep(0.05)
S.stop.set(); S.gyro_wake.set()
th.join(1.0)
check(not th.is_alive(), "the shutdown wake ends the thread")

# one step that took a whole second (a stalled thread): the cursor moves by MAX_DT of rotation, not by a second of it
now = [0.0]


def stall(_s):
    now[0] += 1.0
    S.stop.set()


moves.clear(); S.stop.clear(); S.states[0].gyro_vel = (1000.0, 0.0)
rx_gyro.time = types.SimpleNamespace(perf_counter=lambda: now[0], sleep=stall)
rx_gyro.mouse_thread()
check(moves == [(round(1000 * rx_gyro.MAX_DT), 0)], f"a stall does not become a cursor jump: {moves}")

print("GYRO WAKE RACE", "OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
