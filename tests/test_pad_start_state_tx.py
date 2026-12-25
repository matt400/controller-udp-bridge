"""Sender: what happens to a pad while it is being set up is not lost, and a disconnect is not reported as lost devices.

Opening the rumble backend takes a while, and switching the clock of the event stamps then empties the kernel's queue: a button
pressed or released meanwhile brings no event, so the read loop reads the state again when it starts. A Wake-on-LAN
combination already held at that moment counts as well.
    python3 tests/test_pad_start_state_tx.py sender"""
import asyncio, contextlib, io, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
from evdev import ecodes as ec
import sender_ctrl, sender_net as net, sender_state as state, sender_streams as streams, sender_supervisor as sup, sender_wol as wol
from proto import KEY_BIT, T_STATE, T_STATE2
from chk import check, fails
from fakedev import Dev

MASK_AT = 8                    # the button mask in the state packets
sent = []
net.emit = sender_ctrl.net.emit = lambda t, _i, *v: sent.append((t, v))
sup.emit_repeat = lambda *_a: None
masks = lambda: [v[MASK_AT] for t, v in sent if t in (T_STATE, T_STATE2)]


class IdleDev(Dev):
    """A pad that sends no event; it goes away when `gone` is set."""

    def __init__(self, keys=()):
        super().__init__([], keys=keys)
        self.gone = asyncio.Event()

    async def async_read_loop(self):
        await self.gone.wait()
        raise OSError(19, "No such device")
        yield


async def stream_started(before, after):
    """Start a pad with the keys `before` held; they become `after` while its rumble backend opens."""
    dev = IdleDev(before)
    c = sender_ctrl.Ctrl(0, "aa:bb:cc:dd:ee:01", dev, None, None)
    c.init_state()
    dev.keys = list(after)
    sent.clear()
    task = asyncio.create_task(streams.stream_pad(c))
    await asyncio.sleep(0.05)
    timer = c.wol_timer
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    c.cancel_timers()
    return timer


async def start_state():
    await stream_started([ec.BTN_SOUTH], [])
    check(masks() and masks()[-1] == 0, f"a button released while the pad starts is not left pressed ({masks()})")
    await stream_started([], [ec.BTN_SOUTH])
    check(masks() and masks()[-1] == KEY_BIT[ec.BTN_SOUTH], f"a button pressed while the pad starts is sent ({masks()})")
    wol.cfg = wol.WolCfg(hold_ms=300)
    timer = await stream_started([ec.BTN_MODE, ec.BTN_START], [ec.BTN_MODE, ec.BTN_START])
    check(timer is not None, "PS + Options already held when the pad starts begins the Wake-on-LAN countdown")

asyncio.run(start_state())


# ---------- the log of a disconnect ----------
async def lose(whole_pad):
    """Lose the motion device of a running pad; with `whole_pad` the pad node follows a moment later, as on a disconnect."""
    pad, motion = IdleDev(), IdleDev()
    c = sender_ctrl.Ctrl(0, "aa:bb:cc:dd:ee:02", pad, None, None)
    state.active[c.key] = c
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        sup.attach(c, "motion", motion)
        await asyncio.sleep(0.01)
        motion.gone.set()
        await asyncio.sleep(0.01)
        if whole_pad:
            await sup._teardown(c, [])
        await asyncio.sleep(0.1)
    state.active.clear()
    return out.getvalue()

sup.LOST_NOTE_S = 0.05
check("device lost" not in asyncio.run(lose(True)), "a pad that disconnects is not logged as a pad that lost its motion device")
check("motion device lost" in asyncio.run(lose(False)), "a motion device lost alone is logged")

sys.exit(1 if fails else 0)
