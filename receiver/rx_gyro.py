"""Receiver: gyro as a mouse - smooth cursor movement driven by the pad's rotation speed.

rx_state.recompute computes the velocity [px/s] on every state packet and stores it in the pad state as "gyro_vel".
This thread integrates that velocity every ~2 ms, independently of the packet rhythm, so the cursor glides
instead of jumping in 4 ms batches of movement.
"""
import time

import rx_hidmouse as hidmouse
import rx_state as S
from rx_hidmouse import MOVE
from rx_winapi import boost_thread

STEP_S = 0.002
MAX_DT = 0.02          # a longer gap (thread sleep, stall) must not turn into a cursor jump


def mouse_thread() -> None:
    """Integrate each pad's gyro velocity into whole-pixel mouse moves.

    Sleeps on S.gyro_wake while no pad has a velocity - with no timeout: a velocity appears only through recompute, and
    every state packet that leaves one wakes the thread (rx_padin._on_state, S.set_remap, S.set_blocked; the shutdown wakes
    it too). Otherwise, every STEP_S it multiplies the velocity by the elapsed
    time (capped at MAX_DT) and adds the fractional remainder left from the previous step. Only the integer part is
    sent as a relative mouse move; the fraction is carried over, so slow movements are not lost to rounding.
    """
    boost_thread()
    rem = [[0.0, 0.0] for _ in S.states]       # sub-pixel remainder per pad
    last = time.perf_counter()
    while not S.stop.is_set():
        if not any(s.gyro_vel for s in S.states):
            S.gyro_wake.wait()
            S.gyro_wake.clear()
            last = time.perf_counter()
            continue
        time.sleep(STEP_S)
        now = time.perf_counter()
        dt, last = min(now - last, MAX_DT), now
        for s, r in zip(S.states, rem, strict=True):
            v = s.gyro_vel
            if not v:
                r[0] = r[1] = 0.0               # in place: this loop runs every 2 ms, no new lists per step
                continue
            fx, fy = v[0] * dt + r[0], v[1] * dt + r[1]
            sx, sy = int(fx), int(fy)
            r[0], r[1] = fx - sx, fy - sy
            if sx or sy:
                hidmouse.send(MOVE, sx, sy)
