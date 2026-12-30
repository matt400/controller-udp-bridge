"""Receiver: the cursor as a virtual HID mouse made by HIDMaestro (HidDescriptorBuilder.Mouse).

Its reports enter Windows like a real mouse's: they move the cursor over every window, also on the UAC prompt and in programs that
drop injected (SendInput) mouse input. There is no other way: without HIDMaestro a pad does not move the cursor.

  send(flags, dx, dy, data) / click(down, up)   the mouse events of rx_mouse and rx_gyro (MOUSEEVENTF_* flags), queued for the
                    device; dropped while there is none
  thread(stop)      creates the device once a pad is connected (it takes seconds) and submits the queued reports in order

SubmitMouse waits for the driver to acknowledge the previous report (reports at least 1 ms apart, up to 200 ms when Windows
stops reading), so it never runs on the network or gyro thread: they append a report to the queue and return. Reports go out one
by one, so a click rewind's steps keep their sizes (Windows pointer acceleration then undoes them exactly); only a backlog
(a stalled device) merges consecutive moves, which keeps the queue short without losing movement.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, Final

import rx_events as ev
import rx_hm
import rx_settings
import rx_state as S
import rx_vpad
import rx_winapi as W
from rx_i18n import _

INDEX: Final = 40                      # HIDMaestro controller index: above the gamepad slots and the touchpads (32 + slot)
VID, PID = 0x1209, 0x0002              # pid.codes test ids (the touchpad has 0x0001)
KEY: Final = "dualsense-bridge:mouse"
IDLE_S: Final = 0.25                   # how often the thread looks for a pad / a queued report while nothing happens
FAILURES_MAX: Final = 5                # refused reports in a row (a single one is only lost) before the device is given up
MERGE_AT: Final = 16                   # a longer queue (the driver is slow to acknowledge) merges consecutive moves
WHEEL_DELTA: Final = 120               # MOUSEEVENTF_WHEEL units per notch; a HID wheel counts notches

# Windows' MOUSEEVENTF_* flags (rx_mouse and rx_gyro import them from here)
MOVE, LDOWN, LUP, RDOWN, RUP, WHEEL, HWHEEL = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010, 0x0800, 0x1000
LEFT, RIGHT = 1, 2                     # HMMouseButtons bits
PRESS: Final = {LDOWN: LEFT, RDOWN: RIGHT}
RELEASE: Final = {LUP: LEFT, RUP: RIGHT}

Report = tuple[int, int, int, int, int]   # (dx, dy, wheel notches, pan notches, buttons mask)


class Device:
    """The created virtual mouse and the submit bound to it."""

    def __init__(self, ctrl: Any, submit: Callable[[Any, int, int, int, int, int], None]) -> None:
        """Wrap a created controller; `submit(ctrl, dx, dy, wheel, pan, buttons)` sends one report (blocking)."""
        self.ctrl, self._submit = ctrl, submit
        self.failures = 0                  # reports refused in a row

    def submit(self, r: Report) -> None:
        """Send one report; a driver error drops this report only (`failures` counts them, the first of a series is logged)."""
        try:
            self._submit(self.ctrl, *r)
        except Exception as e:  # noqa: BLE001 - a .NET error must not stop the thread
            self.failures += 1
            if self.failures == 1:
                print(f"HID mouse: report failed: {e!r}")
            return
        self.failures = 0

    def close(self) -> None:
        """Remove the device; HIDMaestro's Dispose first releases the buttons it holds."""
        try:
            self.ctrl.Dispose()
        except Exception as e:  # noqa: BLE001 - the device may already be gone
            print(f"HID mouse: remove failed: {e!r}")


device: Device | None = None           # set and cleared only by the thread
error = ""                             # why the last create failed ("" = none)
_failed_at: tuple[int, int, float | None] | None = None   # rx_vpad.attempt() of that failure: tried again once it changes
queue: deque[Report] = deque()         # reports waiting for the thread (append / popleft are thread-safe)
_lock = threading.Lock()               # buttons and the wheel remainders: the network and gyro threads both send
_created = 0.0                         # when the device was created (monotonic)
_buttons = 0                           # the mask the device was last told to hold
_wheel_rem = [0, 0]                    # wheel / pan below one notch, in WHEEL_DELTA units
_wake = threading.Event()


def _notches(axis: int, data: int) -> int:
    """Add `data` (WHEEL_DELTA units) to the remainder of `axis` and take out the whole notches (rounded toward zero)."""
    total = _wheel_rem[axis] + data
    whole = int(total / WHEEL_DELTA)
    _wheel_rem[axis] = total - whole * WHEEL_DELTA
    return whole


def send(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
    """Queue one mouse event (MOUSEEVENTF_* flags) for the HID device; without a device it is dropped."""
    global _buttons
    with _lock:
        if device is None:
            return
        b = _buttons
        for flag, bit in PRESS.items():
            if flags & flag:
                b |= bit
        for flag, bit in RELEASE.items():
            if flags & flag:
                b &= ~bit
        wheel = _notches(0, data) if flags & WHEEL else 0
        pan = _notches(1, data) if flags & HWHEEL else 0
        if not (flags & MOVE):
            dx = dy = 0
        if not (dx or dy or wheel or pan) and b == _buttons:
            return                         # a wheel step below one notch: kept in the remainder
        _buttons = b
        queue.append((dx, dy, wheel, pan, b))
    _wake.set()


def click(down: int, up: int) -> None:
    """Press and release in order (a tap): two reports."""
    send(down)
    send(up)


def _next() -> Report:
    """Take the next queued report; with a backlog, merge the moves that follow it while the buttons stay the same."""
    dx, dy, wheel, pan, b = queue.popleft()
    while len(queue) > MERGE_AT and queue[0][4] == b:
        ndx, ndy, nwheel, npan, _b = queue.popleft()
        dx, dy, wheel, pan = dx + ndx, dy + ndy, wheel + nwheel, pan + npan
    return dx, dy, wheel, pan, b


def drain(d: Device) -> None:
    """Submit every queued report in order; a device that refuses FAILURES_MAX in a row is given up."""
    while queue:
        d.submit(_next())
        if d.failures >= FAILURES_MAX:
            _give_up()
            return


def _give_up() -> None:
    """The device stopped taking reports: remove it.

    One that worked for a while (rx_vpad.STEADY_S) is created again on the next round, or the cursor would stay dead; one that
    failed right after its creation waits like a failed create, so the two do not alternate for ever.
    """
    global device, error, _failed_at, _buttons
    again = time.monotonic() - _created >= rx_vpad.STEADY_S
    if not again:
        error, _failed_at = _("sterownik przestał przyjmować raporty"), rx_vpad.attempt()
    d = device
    with _lock:                            # send() looks at the device under this lock
        device, _buttons = None, 0
        queue.clear()
    if d is not None:
        d.close()
    if again:
        print("HID mouse: the driver stopped taking reports - creating the device again")
    else:
        ev.warn(_("Mysz ze sterownika niedostępna - pad nie steruje kursorem: {why}").format(why=error))


def create(backend: Any) -> Device:
    """Create the virtual mouse with a loaded HIDMaestro backend.

    Raises:
        Exception: HIDMaestro / the driver refused to create the device.
    """
    return Device(*rx_hm.create_mouse(backend, INDEX, VID, PID, KEY))


def sync() -> None:
    """Create the device once a pad is connected.

    A failure is tried again like a virtual pad's (rx_vpad.attempt): on a pad's next connection, after retry_failed() or with
    another DLL - not on every round, so the log gets one warning per attempt.
    """
    global device, error, _failed_at, _created
    if device is not None or not any(S.alive) or (error and _failed_at == rx_vpad.attempt()):
        return
    backend = rx_vpad.hm_backend()
    if backend is None:
        return                             # the reason is in rx_vpad.hm_note; tried again on the next round
    try:
        d = create(backend)
    except Exception as e:  # noqa: BLE001 - any HIDMaestro / .NET failure: no cursor from the pads until the next try
        error, _failed_at = rx_hm.describe_error(e), rx_vpad.attempt()
        ev.warn(_("Mysz ze sterownika niedostępna - pad nie steruje kursorem: {why}").format(why=error))
        return
    error, _failed_at, _created = "", None, time.monotonic()
    device = d
    print("Mouse -> HIDMaestro HID mouse")


def close() -> None:
    """Remove the device (the receiver stops)."""
    global device
    d, device = device, None
    if d is not None:
        d.close()


def thread(stop: threading.Event) -> None:
    """Create the device when needed and submit the queued reports.

    The wake-up is cleared before the queue is drained: a report queued while draining sets it again, so the wait returns at once.
    """
    W.boost_thread()
    try:
        while not stop.is_set():
            _wake.clear()
            sync()
            d = device
            if d is not None:
                drain(d)
            _wake.wait(IDLE_S)
    finally:
        close()


def _settings_changed(old: rx_settings.Settings, new: rx_settings.Settings) -> None:
    """Another HIDMaestro DLL: try again after a failure."""
    global error
    if old.vpad != new.vpad:
        error = ""
        _wake.set()


rx_settings.on_change(_settings_changed)
