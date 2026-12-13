"""Sender: the game's rumble mode (FB_LEGACY) survives what the sender does on its own.

A local flash (Wake-on-LAN, pairing) and its end, and the replay of the feedback that arrived while the rumble backend was
opening, used to switch the pad out of the legacy emulation; the driver's "stop" that the switch sends must not reach a pad
whose actuators play audio either.
"""
import asyncio, os, sys, tempfile
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
import sender_ctrl
import sender_rumble as R
from evdev import ecodes as ec
from proto import FB_LEGACY
from fakedev import Dev, SYN
from chk import ok

TMP = tempfile.mkdtemp()


class FFDev:
    """A pad with evdev force feedback: every driver call is logged."""

    path = "/dev/input/event-test"

    def __init__(self):
        self.log = []

    def capabilities(self):
        return {ec.EV_FF: [ec.FF_RUMBLE]}

    def upload_effect(self, eff):
        self.log.append(("upload", eff.u.ff_rumble_effect.strong_magnitude, eff.u.ff_rumble_effect.weak_magnitude))
        return 7

    def write(self, t, code, v):
        self.log.append(("play", code, v))

    def erase_effect(self, i):
        self.log.append(("erase", i))


def rumble(name):
    node = os.path.join(TMP, name)
    open(node, "wb").close()
    dev = FFDev()
    r = R.Rumble(3, dev, "auto", hidraw=(node, False))
    r.v2 = True
    sent = []
    r._write = lambda data, *a, **kw: sent.append(bytes(data))
    return r, dev, sent


async def main():
    # ---------- a local flash keeps the game's rumble mode ----------
    c = sender_ctrl.Ctrl(3, "aa:bb:cc:dd:ee:03", Dev([SYN]), None, None)
    c.rumble, dev, sent = rumble("flash")
    c.apply_feedback(0, 50, 1, 2, 3, FB_LEGACY)
    assert c.rumble.legacy and c.fb == (0, 50, 1, 2, 3, FB_LEGACY), "the PC's feedback with its flags is remembered"
    c.local_pulse("wol")
    assert c.rumble.legacy and sent[-1][1] == 0x03, f"the flash plays in the game's legacy mode: {sent[-1][1]:#x}"
    c._pulse_timer.cancel()
    c._pulse_end(c._pulse_back)
    assert c.rumble.legacy and sent[-1][1] == 0x03, "the end of the flash keeps it too"
    assert c._pulse_back[2:] == (1, 2, 3), f"the flash returns to the PC's colour, not to the flags: {c._pulse_back}"
    c.apply_feedback(0, 50, 1, 2, 3, 0)
    assert not c.rumble.legacy, "the PC switches it back with its own flags"
    c.rumble.close()
    ok("a local flash and its end keep the game's rumble mode; the PC's flags still switch it")

    # ---------- the replay of feedback that arrived before the backend ----------
    late = sender_ctrl.Ctrl(4, "aa:bb:cc:dd:ee:04", Dev([SYN]), None, None)
    late.apply_feedback(10, 20, 4, 5, 6, FB_LEGACY)           # no rumble backend yet: remembered only
    late.rumble, _dev, sent = rumble("late")
    late.apply_feedback(*late.fb, remember=False)              # what sender_supervisor._start_pad does
    assert late.rumble.legacy and sent[-1][1] == 0x03, "the replayed feedback carries the game's rumble mode"
    late.rumble.close()
    ok("feedback replayed after the backend opened keeps the legacy mode")

    # ---------- entering legacy while audio plays: no driver report ----------
    r, dev, sent = rumble("audio")
    r.set(10, 20)
    r.set(0, 0)                                                # the driver has an effect (stopped): a "stop" would be written
    r.haptics = True                                           # a haptics stream runs: the actuators are in audio mode
    dev.log.clear()
    r.set(0, 0, legacy=True)
    assert r.legacy and not dev.log, f"no driver call while audio plays (its stop is a rumble report): {dev.log}"
    r.haptics = False
    r.set(0, 0, legacy=False)
    dev.log.clear()
    r.set(30, 40, legacy=True)
    assert dev.log, "without audio the driver's effect is stopped as before"
    r.close()
    ok("switching to the legacy mode leaves the driver alone while audio plays")

asyncio.run(main())
print("RUMBLE MODE KEPT OK")
