"""Receiver: the cursor as a HIDMaestro HID mouse - no cursor without it, report order, wheel notches, merging, retries.
    python3 tests/test_hidmouse.py receiver"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_vpad, rx_mouse, rx_hidmouse as HM
import rx_state as S
from chk import check, fails, wait_for
from proto import MOUSE_TAP


class Ctrl:
    disposed = False

    def Dispose(self) -> None:
        self.disposed = True


reports = []
HM.send = REAL_MOUSE_SEND
rx_vpad.hm_backend = lambda: object()
def working(_b: object) -> HM.Device:
    return HM.Device(Ctrl(), lambda _c, *r: reports.append(r))


HM.create = working


def drained() -> list:
    HM.drain(HM.device)
    out = reports[:]
    del reports[:]
    return out


# ---------- no device yet: mouse events are dropped ----------
HM.sync()
check(HM.device is None, "no pad connected: no device is created")
rx_mouse.mouse_rel(0, 20, 0, 0)
rx_mouse.mouse_button(0, 1)                                     # pressed before the device exists ...
check(not HM.queue and not reports, "without the device nothing is queued: a stale move must not play later")

# ---------- a pad connects: the device exists and starts with no button down ----------
S.alive[0] = True
HM.sync()
check(HM.device is not None, "a pad is connected: the device exists")
rx_mouse.reset(0)                                               # ... and released with it
check(drained() == [], "the release of a press the device never got sends nothing")

rx_mouse.frozen[0] = 0.0
rx_mouse.mouse_rel(0, 20, -10, 0)
got = drained()
check(len(got) == 1 and got[0][4] == 0 and got[0][0] > 0 and got[0][1] < 0, f"a move is one report, no button: {got}")

rx_mouse.mouse_rel(0, 0, 0, MOUSE_TAP | (3 << 4))
check(drained() == [(0, 0, 0, 0, HM.LEFT), (0, 0, 0, 0, 0)], "a tap: press, then release - two reports in order")

# a press after movement: the rewind steps go out first, each as it was sent, then the button
rx_mouse.frozen[0] = 0.0
rx_mouse.hist[0].clear()
for _ in range(3):
    rx_mouse.mouse_rel(0, 10, 0, 0)
steps = [r[0] for r in drained()]
rx_mouse.mouse_button(0, 1)
got = drained()
check([r[0] for r in got[:-1]] == [-s for s in reversed(steps)] and got[-1] == (0, 0, 0, 0, HM.LEFT),
      f"click rewind: the same steps backwards, one report each, then the press: {got}")
rx_mouse.mouse_button(0, 0)
check(drained()[-1][4] == 0, "the release clears the button")

# ---------- the wheel counts notches ----------
HM.send(HM.WHEEL, data=60)
check(not HM.queue, "half a notch stays in the remainder")
HM.send(HM.WHEEL, data=60)
HM.send(HM.HWHEEL, data=-250)
check(drained() == [(0, 0, 1, 0, 0), (0, 0, 0, -2, 0)], "two halves = one notch up; -250 = two notches left (the rest kept)")
check(HM._wheel_rem == [0, -10], f"the remainders: {HM._wheel_rem}")
HM._wheel_rem[:] = [0, 0]

# ---------- a backlog merges moves, never across a button change ----------
for _ in range(HM.MERGE_AT + 10):
    HM.send(HM.MOVE, 1, 2)
HM.send(HM.LDOWN)
HM.send(HM.LUP)
got = drained()
moves = [r for r in got if r[4] == 0 and (r[0] or r[1])]
check(sum(r[0] for r in moves) == HM.MERGE_AT + 10 and sum(r[1] for r in moves) == 2 * (HM.MERGE_AT + 10),
      "merged moves keep the whole movement")
check(len(got) < HM.MERGE_AT + 12 and got[-2:] == [(0, 0, 0, 0, HM.LEFT), (0, 0, 0, 0, 0)],
      f"fewer reports, the click still last and in order: {len(got)}")

# ---------- the thread: submits what is queued, removes the device at the end ----------
stop = threading.Event()
t = threading.Thread(target=HM.thread, args=(stop,), daemon=True)
t.start()
HM.send(HM.MOVE, 5, 5)
check(wait_for(lambda: (5, 5, 0, 0, 0) in reports), "the thread submits a queued report")
dev = HM.device
stop.set(); HM._wake.set(); t.join(2)
check(HM.device is None and dev.ctrl.disposed, "at the end: the device is removed (HIDMaestro releases its buttons)")

# ---------- a failed create: no cursor, with the reason ----------
def broken(_b: object) -> None:
    raise RuntimeError("no driver")


HM.create = broken
HM.sync()
check(HM.device is None and "no driver" in HM.error, "a failed create: the reason is kept")
HM.send(HM.MOVE, 1, 1)
check(not HM.queue, "and nothing is queued for a device that is not there")

# ---------- a failed create is tried again like a virtual pad: next connection / retry_failed, not every round ----------
calls = []


def counted(_b: object) -> None:
    calls.append(1)
    raise RuntimeError("index in use")


HM.create = counted
HM.sync(); HM.sync()
check(not calls, "the same attempt (no new connection, no retry): no second try, no repeated warning")
S.connected_at[0] = 123.0
HM.sync(); HM.sync()
check(len(calls) == 1 and "index in use" in HM.error, f"a pad connected: one new try: {calls}")
rx_vpad.retry_failed()
HM.create = working
HM.sync()
check(HM.device is not None and HM.error == "" and HM._failed_at is None, "after retry_failed (HIDMaestro fixed) the device is created")

# ---------- a device that stops taking reports ----------
def refusing(_b: object) -> HM.Device:
    def refuse(*_a: object) -> None:
        raise OSError("driver gone")
    return HM.Device(Ctrl(), refuse)


def fail_reports() -> None:
    for _ in range(HM.FAILURES_MAX):
        HM.send(HM.MOVE, 5, 0)
        if HM.device is not None:
            HM.drain(HM.device)


HM.close()
HM.create = refusing
HM.sync()
HM._created -= rx_vpad.STEADY_S                                 # it worked for a while before
broken_device = HM.device
fail_reports()
check(HM.device is None and broken_device.ctrl.disposed and HM.error == "", "the device is given up and removed")
HM.sync()
check(HM.device is not None, "one that had worked is created again on the next round")
fail_reports()
HM.sync()
check(HM.device is None and HM.error != "", "one that fails right after its creation waits for the next connection")
sys.exit(1 if fails else 0)
