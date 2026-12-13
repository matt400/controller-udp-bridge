"""Sender: two mute presses inside one MUTE_HOLD_S are two presses on the PC, not one long one (sender_mute)."""
import asyncio, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
import sender_ctrl
import sender_mute as M
from proto import MUTE_BIT, T_STATE
from fakedev import SYN, Dev
from chk import ok

sent = []
sender_ctrl.net.emit = lambda t, idx, *vals: sent.append((t, vals))
M.MUTE_HOLD_S = 0.03


def presses():
    """The rising edges of MUTE_BIT in the state packets sent so far."""
    bits = [bool(v[8] & MUTE_BIT) for t, v in sent if t == T_STATE]
    return sum(1 for a, b in zip([False, *bits[:-1]], bits, strict=True) if b and not a)


async def main():
    loop = asyncio.get_running_loop()
    c = sender_ctrl.Ctrl(1, "aa:bb:cc:dd:ee:01", Dev([SYN]), None, None)
    M.press(c, loop)
    await asyncio.sleep(0.01)
    M.press(c, loop)                          # the second toggle of the LED while the first press is still held
    await asyncio.sleep(M.MUTE_HOLD_S * 4 + 0.05)
    assert not c.mute_down and c.mute_queued == 0, "both presses are over"
    assert presses() == 2, f"the PC sees two presses: {presses()}"
    ok("a mute press during a held press follows its release")

    sent.clear()
    c.closing = True
    M.press(c, loop)
    M.press(c, loop)
    await asyncio.sleep(M.MUTE_HOLD_S * 4 + 0.05)
    assert c.mute_queued == 0 and presses() == 1, "a closing pad drops the waiting press"
    ok("a closing pad drops a queued mute press")

asyncio.run(main())
print("MUTE DOUBLE PRESS OK")
