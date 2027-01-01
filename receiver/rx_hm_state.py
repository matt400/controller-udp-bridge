"""Receiver: the state of a virtual pad as the native block HIDMaestro's SubmitState delegate reads (rx_hm_il.state_delegates).

HIDMaestro builds the HID report of every profile itself (button and hat bits, counters, trigger status, battery byte, XInput), so
one block serves the DualSense, the DualShock 4 and the Xbox 360 pad. The state the receiver keeps is in the DualSense layout (after
the remap): sticks and triggers 0..255 (0 = up), a hat and a button mask of ``proto.PAD_KEYS``. The block holds:

  six floats 0..1   left X, left Y, right X, right Y, left trigger, right trigger; Y grows downward (HIDMaestro flips it for XInput)
  uint32 x 2        the HMButton bits, the sensor timestamp (1/3 us)
  int16 x 6         gyro pitch / yaw / roll, accelerometer x / y / z (Sony's raw units)
  uint16 x 4        finger 0 x / y, finger 1 x / y
  bytes             the HMHat, battery level / charging / full, finger 0 down / id, finger 1 down / id, the touch packet counter

The builders differ in what the pad has: ``build_ds5`` everything, ``build_ds4`` with the touch scaled down to its lower panel (the
driver writes the coordinates as they are), ``build_x360`` only sticks, triggers, hat and buttons. The face buttons go by position:
the DualSense cross (bottom) is A, circle B, square (left) X, triangle (top) Y; create / options / PS are Back / Start / Guide.
"""
from __future__ import annotations

import struct
from typing import Final, TypeAlias

from proto import TOUCH_MAX_Y, UINT32_MASK
from rx_buttons import bits_from
from rx_config import C
from rx_padstate import PadState

Finger: TypeAlias = tuple[int, int, int, int]       # (down, id, x, y) in the DualSense touch scale (1920x1080, proto)

CENTER: Final = 128
S16_MIN, S16_MAX = -32768, 32767                    # the motion fields of HMGamepadState are signed 16-bit
TICKS_PER_US: Final = 3                             # the sensor timestamp counts 1/3 us
NO_TOUCH: Final = (0, 0, 0, 0)
DS4_TOUCH_MAX_Y: Final = 942    # the last line of the DS4 touchpad (1920x943): the DualSense's 1080 lines are scaled down to it

# HMButton bits: the canonical (DualSense) button -> the HIDMaestro button at the same position
HM_A, HM_B, HM_X, HM_Y, HM_LB, HM_RB = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010, 0x0020
HM_BACK, HM_START, HM_LS, HM_RS, HM_GUIDE = 0x0040, 0x0080, 0x0100, 0x0200, 0x0400
HM_TOUCHPAD, HM_MUTE = 0x0800, 0x8000               # HMButton.Touchpad (the click), Misc1 (the DualSense's mute button)
HM_BUTTONS: Final = {304: HM_A, 305: HM_B, 308: HM_X, 307: HM_Y, 310: HM_LB, 311: HM_RB, 314: HM_BACK, 315: HM_START,
                     316: HM_GUIDE, 317: HM_LS, 318: HM_RS}
# HMHat: 0 = centred, 1 = north ... 8 = north-west, clockwise
HM_HAT: Final = {(0, 0): 0, (0, -1): 1, (1, -1): 2, (1, 0): 3, (1, 1): 4, (0, 1): 5, (-1, 1): 6, (-1, 0): 7, (-1, -1): 8}
# the same as a flat table indexed by (hx + 1) * 3 + (hy + 1): no key tuple to build and hash per report
HAT: Final = tuple(HM_HAT[(hx, hy)] for hx in (-1, 0, 1) for hy in (-1, 0, 1))

STATE: Final = struct.Struct("<6f2I6h4H9B")
STATE_LEN: Final = STATE.size
# what follows the six floats: the HMGamepadState field, its offset in the block and its type
STATE_FIELDS: Final = (
    ("Buttons", 24, "u4"), ("SensorTimestamp", 28, "u4"),
    ("GyroPitch", 32, "i2"), ("GyroYaw", 34, "i2"), ("GyroRoll", 36, "i2"),
    ("AccelX", 38, "i2"), ("AccelY", 40, "i2"), ("AccelZ", 42, "i2"),
    ("TouchpadFinger0X", 44, "u2"), ("TouchpadFinger0Y", 46, "u2"), ("TouchpadFinger1X", 48, "u2"), ("TouchpadFinger1Y", 50, "u2"),
    ("Hat", 52, "u1"), ("BatteryLevel", 53, "u1"), ("BatteryCharging", 54, "u1"), ("BatteryFull", 55, "u1"),
    ("TouchpadFinger0Active", 56, "u1"), ("TouchpadFinger0Id", 57, "u1"),
    ("TouchpadFinger1Active", 58, "u1"), ("TouchpadFinger1Id", 59, "u1"), ("TouchpadPacketCounter", 60, "u1"),
)
# 0..255 -> 0..1 with 128 at exactly 0.5 (XInput then reads a centred stick as 0); on a Sony pad every value comes back unchanged
STICK: Final = tuple(v / 256 if v < CENTER else 0.5 + (v - CENTER) / (2 * (255 - CENTER)) for v in range(256))
TRIGGER: Final = tuple(v / 255 for v in range(256))
_hm_cache: dict[int, int] = {}


def hm_buttons_for(mask: int) -> int:
    """The HMButton bits of a button mask (memoised per mask: the hot path reuses the cache)."""
    r = _hm_cache.get(mask)
    if r is None:
        r = _hm_cache[mask] = bits_from(mask, HM_BUTTONS)[0]
    return r


def _sony(s: PadState, counter: int, mmode: bool, b: bytearray | None, y_max: int) -> bytearray:
    """Fill the block of a pad with motion and a touchpad whose last line is y_max; mouse mode hides the touch and the click."""
    if b is None:
        b = bytearray(STATE_LEN)
    buttons = hm_buttons_for(s.mask) | (HM_MUTE if s.mute else 0)
    if mmode:
        on0, id0, x0, y0 = on1, id1, x1, y1 = NO_TOUCH
    else:
        (on0, id0, x0, y0), (on1, id1, x1, y1) = s.touch
        if s.tp:
            buttons |= HM_TOUCHPAD
        if y_max != TOUCH_MAX_Y:
            y0, y1 = y0 * y_max // TOUCH_MAX_Y, y1 * y_max // TOUCH_MAX_Y
    gx, gy, gz = s.gyro
    ax, ay, az = s.acc
    level, charging, full = s.batt_vpad
    k = C.GYRO_TO_DS4                       # the DualSense and the DS4 use the same gyro and accelerometer units
    # the sensor timestamp follows the time the sample arrived (s.ts, us), not the build time: apps compute dt from it, and
    # the build time jitters when reports are merged (pad_hz)
    STATE.pack_into(b, 0, STICK[s.lx], STICK[s.ly], STICK[s.rx], STICK[s.ry], TRIGGER[s.lt], TRIGGER[s.rt],
                    buttons, s.ts * TICKS_PER_US & UINT32_MASK,
                    max(S16_MIN, min(S16_MAX, int(gx * k))),     # min / max inline: no Python-level call per axis
                    max(S16_MIN, min(S16_MAX, int(gy * k))),
                    max(S16_MIN, min(S16_MAX, int(gz * k))),
                    max(S16_MIN, min(S16_MAX, ax)), max(S16_MIN, min(S16_MAX, ay)), max(S16_MIN, min(S16_MAX, az)),
                    x0, y0, x1, y1, HAT[s.hx * 3 + s.hy + 4], level, charging, full, on0, id0, on1, id1, counter & 0xFF)
    return b


def build_ds5(s: PadState, counter: int, mmode: bool, b: bytearray | None = None) -> bytearray:
    """Fill (and return) the block of a virtual DualSense; a supplied buffer is reused, every byte is overwritten."""
    return _sony(s, counter, mmode, b, TOUCH_MAX_Y)


def build_ds4(s: PadState, counter: int, mmode: bool, b: bytearray | None = None) -> bytearray:
    """Like build_ds5 for a DualShock 4 (its profile has no mute button: the driver drops that bit)."""
    return _sony(s, counter, mmode, b, DS4_TOUCH_MAX_Y)


def build_x360(s: PadState, counter: int, mmode: bool, b: bytearray | None = None) -> bytearray:
    """Fill (and return) the block of a virtual Xbox 360 pad: no motion, touch, battery or mute (counter / mouse mode are unused)."""
    if b is None:
        b = bytearray(STATE_LEN)
    STATE.pack_into(b, 0, STICK[s.lx], STICK[s.ly], STICK[s.rx], STICK[s.ry], TRIGGER[s.lt], TRIGGER[s.rt], hm_buttons_for(s.mask),
                    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, HAT[s.hx * 3 + s.hy + 4], 0, 0, 0, 0, 0, 0, 0, 0)
    return b
