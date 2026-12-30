"""Receiver: a virtual pad that fails during play (submit raises: the driver is gone) is unplugged, reported once and created
again with the inputs held at that moment; the physical pad stays connected meanwhile.
    python3 tests/test_vpad_submit_error.py receiver"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_events as ev, rx_vpad
from chk import check, fails, wait_for

BROKEN = {"on": False}


class FlakyPad(FakePad):
    """Works until BROKEN is on, then every submit raises like a lost HIDMaestro device."""

    def submit(self):
        if BROKEN["on"]:
            raise OSError("device lost")
        super().submit()


hm = fake_hm(FlakyPad)
rx_vpad.init()
thread = threading.Thread(target=rx_vpad.slot_thread, args=(0,), daemon=True)
thread.start()
state(0)
check(wait_for(lambda: S.plugged[0] and hm.pads[0].reports), "the virtual pad is plugged in and gets reports")
connected, seq = S.connected_at[0], ev.since(0)[-1].seq if ev.since(0) else 0

BROKEN["on"] = True
state(0, rt=200)                                     # the network thread's push fails; the slot thread takes the error over
check(wait_for(lambda: hm.pads[0].closed), "the failed pad is closed")
check(not S.plugged[0] and S.want[0].is_set() and S.connected_at[0] == connected, "unplugged, but the physical pad stays connected")
BROKEN["on"] = False
check(wait_for(lambda: len(hm.pads) == 2 and S.plugged[0] and hm.pads[1].reports, 5.0), "a new virtual pad is created by itself")
check(wait_for(lambda: block(hm.pads[1].reports[-1]).rt == 200), "the new pad carries the trigger held at the time of the failure")
state(0)
check(wait_for(lambda: block(hm.pads[1].reports[-1]).rt == 0), "and the release reaches it")
errors = [e.text for e in ev.since(seq) if e.level == "error" and "device lost" in e.text]
check(len(errors) == 1, f"the failure is in the event log once ({errors})")

S.stop.set()
S.wake[0].set()
thread.join(3)
check(not thread.is_alive() and hm.pads[1].closed, "the slot thread ends and unplugs the pad")
sys.exit(1 if fails else 0)
