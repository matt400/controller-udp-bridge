"""Sender: the adaptive-trigger state of one pad - what the PC asked for and what the pad has - without I/O or timers.

The receiver sends trigger settings (trig3 packets): per trigger a profile effect, the effect a game set on the virtual
DualSense (raw 11 B). ``TriggerFx`` turns them into the two 11-byte effects of the
output report. ``sender_rumble.Rumble`` owns it: it builds the reports, arms the timers and decides when to write.

For every trigger: the profile's effect, or the game's when the profile sets none. They change only with a packet from the PC, so
they are built once in ``update`` and reused by every rumble report (the hot path builds no effect bytes).
"""

from collections.abc import Sequence
from typing import Any, Final, TypeAlias

from sender_report import (EFFECT_FIELDS, L2_EFFECT_AT, POWER_FX_AT, R2_EFFECT_AT, TRIG_OFF, effect, game_effect,
                           split_triggers)
from proto import TFX_OFF

Effects: TypeAlias = tuple[bytes, bytes]               # the 11-byte effects of (L2, R2) as they go into the report
GameFx: TypeAlias = tuple[bytes | None, bytes | None]   # the effects a game set on (L2, R2): raw 11 B, or None = not set

NO_GAME_FX: Final[GameFx] = (None, None)
UNKNOWN: Final[Effects] = (b"?", b"?")                  # ``sent`` after a failed write: equal to no real effect, and counts as hard


class TriggerFx:
    """The trigger effects of one pad.

    Attributes:
        fx: The 9 profile values from the PC (the start of trig3), or None before the PC sent any (the triggers are not touched).
        game_fx: The effects a game set on (L2, R2).
        want: The effects of (L2, R2) the pad should have, or None when the PC set nothing (the triggers are not touched).
        sent: The effects last written to the pad, None = never touched (the pad has its default triggers), or UNKNOWN.
    """

    __slots__ = ("fx", "game_fx", "sent", "want")

    def __init__(self) -> None:
        """Start with nothing from the PC: the triggers are left alone."""
        self.fx: tuple[int, ...] | None = None
        self.game_fx: GameFx = NO_GAME_FX
        self.sent: Effects | None = None
        self.want: Effects | None = None                 # from fx and game_fx, built in update()

    def update(self, vals: Sequence[Any]) -> bool:
        """Take trigger values from the PC: a trig3 packet (profile + game effects) or the 9 profile values alone (TRIG2_OFF).

        Returns:
            True when the profile or the game effects changed.
        """
        profile, game = split_triggers(vals)
        changed = (profile, game) != (self.fx, self.game_fx)
        if changed:
            self.fx, self.game_fx = profile, game
            self.want = (self._own(profile, L2_EFFECT_AT, game[0]), self._own(profile, R2_EFFECT_AT, game[1]))
        return changed

    @staticmethod
    def _own(fx: tuple[int, ...], at: int, game: bytes | None) -> bytes:
        """The effect of one trigger: the profile's, or the game's when the profile sets none."""
        return effect(*fx[at:at + EFFECT_FIELDS]) if fx[at] != TFX_OFF else game_effect(game)

    @property
    def active(self) -> bool:
        """Whether some effect is set (the PC must keep refreshing it, see Rumble's trigger watchdog)."""
        return self.fx is not None and (any(self.fx) or self.game_fx != NO_GAME_FX)

    @property
    def power(self) -> int | None:
        """The pad's "reduce motor power" byte set on the PC, or None before the PC sent trigger settings."""
        return None if self.fx is None else self.fx[POWER_FX_AT]

    def lost(self) -> None:
        """A queued report failed: it may have carried the effects, so what the pad has is unknown until the next write."""
        if self.sent is not None:
            self.sent = UNKNOWN

    @property
    def hard(self) -> bool:
        """Whether the pad was, or may have been, left with an effect on some trigger (it keeps one until told otherwise)."""
        return self.sent is not None and any(e[0] != TRIG_OFF for e in self.sent)

    def changed(self, effects: Effects | None) -> Effects | None:
        """The effects to put into the next report: ``effects`` when the pad does not have them yet, else None (flags stay clear)."""
        return None if effects == self.sent else effects
