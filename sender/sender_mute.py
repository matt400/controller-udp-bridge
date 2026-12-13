"""Sender: the pad's mute button as a button press for the PC.

hid-playstation reads the mute button but does not turn it into an input event: it toggles its own "microphone muted" state and
shows it on the pad's mute LED, which it also exposes as the LED class device ``*:micmute`` (brightness = muted or not). A
press therefore shows up as a change of that brightness. ``stream_mute`` polls it a few times a second and turns each change into
a short "held" pulse of MUTE_BIT in the state packet (``Ctrl.mute_down``), so the PC sees a normal button press and release.
Polling it is: the driver sends no notification for this LED (no brightness_hw_changed), and poll() on a sysfs attribute
without one always reports it readable. The file is opened once and read with pread - one small syscall per tick, no open()
and close() in the loop.

The kernel keeps toggling its own state and LED on every press; what the LED shows afterwards is up to the game / program on the
PC (the leds packet), which sets it right after the press arrives.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
from typing import TYPE_CHECKING, Final

from sender_config import BURST_DELAYS
from sender_ctrl import find_led

if TYPE_CHECKING:
    from sender_ctrl import Ctrl

MUTE_LED_GLOB: Final = "/sys/class/leds/*:micmute"      # the kernel's mute LED of a DualSense (LED_FUNCTION_MICMUTE)
MUTE_POLL_S: Final = 0.05                               # how often the LED is read: the press reaches the PC within this + the network
MUTE_HOLD_S: Final = 0.08                               # how long the press stays "held" - long enough for a game that polls at 30-60 Hz


BRIGHTNESS_READ: Final = 16                             # "255\n" and the like: a few bytes


def read_state(fd: int) -> int | None:
    """Read the mute LED brightness from its open brightness file (0 = not muted, anything else = muted); None on an error."""
    try:
        return int(os.pread(fd, BRIGHTNESS_READ, 0))
    except (OSError, ValueError):
        return None


def _send(c: Ctrl, loop: asyncio.AbstractEventLoop) -> None:
    """Send the state now and again after each of BURST_DELAYS (the repeats protect the change against a lost packet)."""
    c.send_state()
    for delay in BURST_DELAYS:
        loop.call_later(delay, c.send_state, True)


def _release(c: Ctrl, loop: asyncio.AbstractEventLoop) -> None:
    """End the pulse: the mute button is released; a press that came while it was held follows after the same gap."""
    c.mute_down = False
    if c.closing:
        c.mute_queued = 0
        return
    _send(c, loop)
    if c.mute_queued:
        c.mute_queued -= 1
        loop.call_later(MUTE_HOLD_S, _press_queued, c, loop)


def _press_queued(c: Ctrl, loop: asyncio.AbstractEventLoop) -> None:
    """Timer callback of _release: the press that had to wait for the previous one to end."""
    if not c.closing:
        press(c, loop)


def press(c: Ctrl, loop: asyncio.AbstractEventLoop) -> None:
    """Hold the mute button for MUTE_HOLD_S: a state with MUTE_BIT now, the release later.

    A press while the button is still held (two mute presses within MUTE_HOLD_S, the LED polled every MUTE_POLL_S) waits for
    the release: merged into the running pulse, the PC saw one press, and the second toggle of the pad's mute was lost.
    """
    if c.mute_down:
        c.mute_queued += 1
        return
    c.mute_down = True
    _send(c, loop)
    loop.call_later(MUTE_HOLD_S, _release, c, loop)


async def stream_mute(c: Ctrl) -> None:
    """Watch the pad's mute LED and press the mute button on the PC side for every change.

    Ends quietly when the kernel has no such LED (an older kernel, a USB pad without the driver's LED): there is no way to see
    the button then, and nothing else is affected.
    """
    led = find_led(c.pad_dev, MUTE_LED_GLOB)
    if led is None:
        print(f"Controller {c.idx}: mute button not available (no {MUTE_LED_GLOB} LED from the kernel driver)")
        return
    try:
        fd = os.open(f"{led}/brightness", os.O_RDONLY | os.O_CLOEXEC)
    except OSError as e:
        print(f"Controller {c.idx}: mute button not available (cannot open {led}/brightness: {e.strerror})")
        return
    loop = asyncio.get_running_loop()
    try:
        last = read_state(fd)
        while True:
            await asyncio.sleep(MUTE_POLL_S)
            now = read_state(fd)
            if now is not None and last is not None and (now != 0) != (last != 0):
                press(c, loop)
            if now is not None:
                last = now
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)
