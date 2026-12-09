"""Receiver: how strongly a pad's feedback plays - the main settings, overridden by the profile in use.

The main values are per pad (Settings -> Haptics and speaker, "*" = the default for every pad): the rumble / haptics intensity,
the trigger effect intensity, the HD haptics strength, the speaker volume and the game rumble on the triggers. The pad profile
and then the game profile may override any of them (profile part "feedback", and "rumble" in "triggers"); a value a profile does
not set comes from the main settings. Read on every feedback tick, so a change in either place applies at once.

At the maximum (the default) the pad gets what the game sends. A lower vibration intensity scales the game's motors and HD
haptics on the PC (the pad's own power setting had practically no effect on them). A lower trigger intensity uses the pad's
"reduce motor power" byte, as trigger effects cannot be scaled here; level 0 sends no trigger effects.
"""
from __future__ import annotations

from typing import Any

import rx_settings
import rx_state as S
from proto import INTENSITY_MAX, POWER_TRIG_SHIFT
from rx_fbstate import fb
from rx_settings import PadHaptics

POWER_LEVEL_MASK = 0x07     # one 3-bit level of the power byte


def _main(i: int) -> PadHaptics:
    """The main settings of the pad in slot i (its own entry or the "*" default)."""
    return rx_settings.cur.haptics.get(S.profile_key(i))


def _profile(i: int) -> dict[str, Any]:
    """The profile in use on slot i (empty before the slot got one)."""
    return S.remap_maps[i] if i < len(S.remap_maps) else {}


def _override(i: int, name: str) -> int | None:
    """A feedback value the profile in use sets, or None = the main setting."""
    value: int | None = _profile(i).get("feedback", {}).get(name)
    return value


def vib(i: int) -> int:
    """The rumble / haptics intensity of slot i: 0 (off) - INTENSITY_MAX (full power)."""
    v = _override(i, "vib")
    return _main(i).vib if v is None else v


def trig(i: int) -> int:
    """The trigger effect intensity of slot i: 0 (no effects) - INTENSITY_MAX (full power)."""
    v = _override(i, "trig")
    return _main(i).trig if v is None else v


def haptics_gain(i: int) -> int:
    """The HD haptics strength of slot i [%]."""
    v = _override(i, "haptics")
    return _main(i).gain if v is None else v


def speaker_gain(i: int, main: int) -> int:
    """The speaker volume of slot i [%]; ``main`` is its main setting (the speaker settings live apart, rx_settings.speaker)."""
    v = _override(i, "speaker")
    return main if v is None else v


def rumble(i: int) -> dict[str, Any]:
    """The game rumble on the triggers of slot i: {"on", "gain", "freq"} - the profile's entry, else the main settings."""
    entry: dict[str, Any] | None = _profile(i).get("triggers", {}).get("rumble")
    if entry is not None:
        return entry
    m = _main(i)
    return {"on": m.rv_on, "gain": m.rv_gain, "freq": m.rv_freq}


def scale_motor(value: int, level: int) -> int:
    """A game motor strength 0-255 at vibration level 0-INTENSITY_MAX; the maximum passes it unchanged, 0 is off.

    A running motor never rounds down to 0 at a level above off.
    """
    if not value or not level:
        return 0
    return max(1, (value * level + INTENSITY_MAX // 2) // INTENSITY_MAX)


def power_byte(game: int | None, trig_level: int) -> int:
    """The pad's "reduce motor power" byte: the game's own, except the triggers when the user lowered their intensity.

    The vibration part is always the game's (the vibration intensity is applied to the signal on the PC, scale_motor).
    A game that sets nothing means full power (0). Trigger level 0 is sent as the lowest power.
    """
    byte = game or 0
    if trig_level >= INTENSITY_MAX:
        return byte
    reduction = INTENSITY_MAX - max(trig_level, 1)
    return (byte & ~(POWER_LEVEL_MASK << POWER_TRIG_SHIFT)) | (reduction << POWER_TRIG_SHIFT)


def power(i: int) -> int:
    """The "reduce motor power" byte for slot i."""
    return power_byte(fb[i].power if i < len(fb) else None, trig(i))


def main_value(i: int, name: str) -> int:
    """The main setting of one feedback value ("vib", "trig", "haptics", "speaker") for the pad of slot i."""
    m = _main(i)
    if name == "speaker":
        return rx_settings.cur.speaker.get(S.profile_key(i)).gain
    return {"vib": m.vib, "trig": m.trig, "haptics": m.gain}[name]


def inherited(i: int, name: str, game: bool) -> int:
    """What a profile without its own value gets: a game profile - the pad profile's value, else the main setting."""
    if game:
        v: int | None = S.store.get(S.profile_key(i)).get("feedback", {}).get(name)
        if v is not None:
            return v
    return main_value(i, name)
