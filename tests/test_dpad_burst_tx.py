"""Sender: a D-pad press of a DualSense (a hat axis) goes out like any other button: at once, with repeats against a lost packet.

It used to go through the pad_min_dt merge (a wait) without repeats, while the four-button D-pad of an Xbox pad already burst.
"""
import asyncio, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
from evdev import ecodes as ec
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import BURST_DELAYS, C
import sender_ctrl, sender_streams as st
from sender_ctrl import Ctrl
from proto import T_STATE
from fakedev import SYN, Dev, Ev
from chk import await_for, ok

HAT_Y = 7                                   # (*sticks / triggers (6), hat x, hat y, mask, ...)
out = []
sender_ctrl.net.emit = lambda t, i, *v: out.append((t, v))
C.PAD_MIN_DT = 0.5                          # an axis change right after a packet waits this long: a press must not
A = lambda c, v: Ev(ec.EV_ABS, c, v)


async def main():
    evs = [(0, A(ec.ABS_X, 200)), (0, SYN),                 # a stick packet: the next axis change would wait PAD_MIN_DT
           (0.01, A(ec.ABS_HAT0Y, -1)), (0, SYN),           # D-pad up
           (0.05, A(ec.ABS_HAT0Y, -1)), (0, SYN),           # the same value again: not a press, no burst
           (0.05, A(ec.ABS_HAT0Y, 0)), (0, SYN)]            # released
    c = Ctrl(0, "aa:bb:cc:dd:ee:00", Dev(evs, keys=[]), None, None)
    task = asyncio.create_task(st.stream_pad(c))
    def ups() -> int:
        return sum(t == T_STATE and v[HAT_Y] == -1 for t, v in out)

    await await_for(lambda: ups() > len(BURST_DELAYS))
    up = [v for t, v in out if t == T_STATE and v[HAT_Y] == -1]
    assert len(up) == 1 + len(BURST_DELAYS), f"the press went out at once and was repeated: {len(up)} packets"
    await asyncio.sleep(0.05)
    assert len([v for t, v in out if t == T_STATE and v[HAT_Y] == -1]) == len(up), "an unchanged hat value is not a new press"
    await await_for(lambda: sum(t == T_STATE and v[HAT_Y] == 0 and v[0] == 200 for t, v in out) > len(BURST_DELAYS))
    down = [v for t, v in out if t == T_STATE and v[HAT_Y] == 0 and v[0] == 200]
    assert len(down) >= 1 + len(BURST_DELAYS), f"the release too: {len(down)} packets"
    await task
    ok("DualSense D-pad: a press and a release go out at once, with repeats, despite pad_min_dt")

asyncio.run(main())
print("DPAD BURST OK")
