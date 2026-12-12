"""Receiver: the pad logic of the Console layout - hold timers and the "press a button" listening. No Qt, no I/O.

The window feeds it the raw inputs of one pad (``rx_buttons.pressed_inputs``, before remapping) from its 30 Hz tick together
with the window clock, so every timing here is a comparison of two floats and a test drives it with plain numbers.

``Hold`` is "these inputs stay down for N seconds" (leave the Test view: L1 + R1, back to the PC layout: PS + Options); it fires
once and then waits for a release, so a long press never repeats the action.
``Listen`` is the remap by pressing: the first newly pressed input is the new target. Inputs that were already down when the
listening started do not count until they are released. Options is the cancel button: held for CANCEL_HOLD_S it cancels, a
short tap binds it like any other button, and nothing pressed for LISTEN_IDLE_S cancels as well.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

import rx_buttons as B

TEST_EXIT_S: Final = 1.5       # L1 + R1 held on the tested pad leave the Test view
PC_BACK_S: Final = 1.5         # PS + Options held return from the Console layout to the PC one
CANCEL_HOLD_S: Final = 1.2     # Options held while listening cancels it
LISTEN_IDLE_S: Final = 5.0     # nothing pressed for this long cancels the listening
CANCEL_BUTTON: Final = "options"
TEST_EXIT: Final = frozenset({"l1", "r1"})
PC_BACK: Final = frozenset({"ps", "options"})

WAIT, BIND, CANCEL = "wait", "bind", "cancel"


class Hold:
    """A set of inputs that must all stay down for ``seconds``; ``update`` returns True once when the time is up."""

    __slots__ = ("need", "seconds", "since", "fired")

    def __init__(self, need: frozenset[str], seconds: float) -> None:
        """Wait for all of ``need`` to be held for ``seconds``."""
        self.need, self.seconds = need, seconds
        self.since: float | None = None
        self.fired = False

    def update(self, pressed: frozenset[str], now: float) -> bool:
        """Feed the pressed inputs; True exactly once per press, when the hold has lasted long enough."""
        if not self.need <= pressed:
            self.since, self.fired = None, False
            return False
        if self.since is None:
            self.since = now
        if not self.fired and now - self.since >= self.seconds:
            self.fired = True
            return True
        return False

    def progress(self, now: float) -> float:
        """0..1: how much of the hold has passed (for the ring); 0 when not held, 1 once it fired."""
        if self.since is None:
            return 0.0
        return 1.0 if self.fired else min(1.0, (now - self.since) / self.seconds)

    def reset(self) -> None:
        """Forget a hold in progress (a view change: the next press starts fresh)."""
        self.since, self.fired = None, False


@dataclass(slots=True)
class Listen:
    """The remap by pressing of one source button; ``feed`` says what to do with each sample of the pad."""

    src: str
    started: float
    stale: set[str] = field(default_factory=set)       # held when the listening began: ignored until released
    last: float = 0.0                                  # the last moment something happened (the idle timeout counts from it)
    options_since: float | None = None

    def __post_init__(self) -> None:
        """The idle timeout starts with the listening."""
        self.last = self.started

    def feed(self, pressed: frozenset[str], now: float) -> tuple[str, str | None]:
        """One sample: (WAIT, None), (BIND, input name) or (CANCEL, None)."""
        self.stale &= pressed
        live = pressed - self.stale
        others = [n for n in B.INPUTS if n in live and n != CANCEL_BUTTON]
        if others:
            return BIND, others[0]
        if CANCEL_BUTTON in live:
            if self.options_since is None:
                self.options_since = self.last = now
            return (CANCEL, None) if now - self.options_since >= CANCEL_HOLD_S else (WAIT, None)
        if self.options_since is not None:             # released before the hold ended: a tap is a button like any other
            self.options_since = None
            return BIND, CANCEL_BUTTON
        return (CANCEL, None) if now - self.last >= LISTEN_IDLE_S else (WAIT, None)

    def ring(self, now: float) -> float:
        """0..1: how far the Options hold has come (the cancel ring on the bar)."""
        return 0.0 if self.options_since is None else min(1.0, (now - self.options_since) / CANCEL_HOLD_S)

    def idle_left(self, now: float) -> float:
        """Seconds until the idle timeout cancels the listening."""
        return max(0.0, LISTEN_IDLE_S - (now - self.last))


CONE: Final = 1.6           # a neighbour counts in a direction while its sideways offset is at most this times its distance along it
SIDE_WEIGHT: Final = 1.5    # the sideways offset costs more than the distance along, so a straight neighbour wins


def nearest(points: Mapping[str, tuple[float, float]], cur: str, dx: int, dy: int) -> str | None:
    """The point to walk to from ``cur`` in the direction (dx, dy) (one of them +-1, the other 0), None when nothing lies that way.

    Points are drawing coordinates (y grows downwards); the walk follows what the eye sees, not a fixed order of buttons.
    """
    cx, cy = points[cur]
    best: tuple[float, str] | None = None
    for name, (x, y) in points.items():
        if name == cur:
            continue
        along = (x - cx) * dx + (y - cy) * dy
        side = abs((x - cx) * dy - (y - cy) * dx)
        if along <= 0 or side > CONE * along:
            continue
        cost = along + SIDE_WEIGHT * side
        if best is None or cost < best[0]:
            best = (cost, name)
    return None if best is None else best[1]
