"""Receiver: the on-screen keyboard's pad controls - raw pad inputs -> keyboard actions (no Windows, no Qt: tested on Linux).

All three ways work at once, with no mode to switch; the keyboard owns the pad while it is shown (rx_osk):

  d-pad + cross    a grid cursor over the whole keyboard (held directions repeat); cross types its key
  two sticks       the left stick points at a key of the left half, the right stick at one of the right half (the key
                   stays chosen when the stick springs back); L2 / R2 type the key of their half
  other buttons    square = backspace (repeats when held), triangle = space, options = enter, circle / PS = close,
                   L1 = shift (a tap: the next letter only; held: while held), R1 = digits and symbols (with shift: page 2)
  Polish letters   holding cross / L2 / R2 for LONG_S on a letter with a variant (a, c, e, l, n, o, s, z, x) types the
                   variant (ą, ć, ę, ł, ń, ó, ś, ż, ź) instead; a key with a variant is typed on release, every other key
                   on press - no delay where none is needed

Cross types (it does not send Enter): the grid needs a "type" button that is always there, and a pad without a touchpad
or sticks has only cross for it. Enter is Options (and the ⏎ key of the grid).

The state (cursors, shift, layer) is shared by the pads that drive the keyboard; edges, repeats and long presses are per pad.
Runs on the window's timer (rx_qt_osk, 60 Hz): it reads the pad's raw state, the network thread does nothing for it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from rx_buttons import pressed_inputs
from rx_osk_layout import BKSP, CHAR, ENTER, HOME, LETTERS, SHIFT, SPACE, SYM, SYMBOLS, Key, key_at, step, stick_key

Action = tuple[str, str]           # ("text", characters) | ("key", "backspace" | "enter" | "space") | ("close", "")

LONG_S: Final = 0.35               # a press this long on a letter with a variant types the Polish letter
REPEAT_DELAY_S: Final = 0.40       # a held direction / backspace repeats after this ...
REPEAT_EVERY_S: Final = 0.10       # ... every this long
DIRS: Final = {"dpad_up": (0, -1), "dpad_down": (0, 1), "dpad_left": (-1, 0), "dpad_right": (1, 0)}
REPEATS: Final = (*DIRS, "square")
TYPERS: Final = {"cross": "grid", "l2": "left", "r2": "right"}   # the button that types -> whose cursor it types
STICK_MID: Final = 128.0
STICK_RANGE: Final = 127.0


@dataclass(slots=True)
class _Hold:
    """A typing button held on a key with a Polish variant: typed on release, or as the variant after LONG_S."""

    key: Key
    since: float
    done: bool = False


@dataclass(slots=True)
class _Pad:
    """One pad's edges: what was held last time, repeat times, pending long presses."""

    prev: set[str] = field(default_factory=set)
    repeat: dict[str, float] = field(default_factory=dict)
    holds: dict[str, _Hold] = field(default_factory=dict)


class OskInput:
    """The keyboard's cursors and modifiers, fed with each pad's raw inputs; feed() returns the actions to perform."""

    def __init__(self) -> None:
        """Start on the letters, grid cursor on g, no stick cursors."""
        self.grid: tuple[int, int] = HOME
        self.left: tuple[int, int] | None = None     # the left stick's key (None until the stick is used)
        self.right: tuple[int, int] | None = None
        self.layer = LETTERS
        self.shift_once = False                      # L1 tapped: the next character is shifted
        self._pads: dict[int, _Pad] = {}
        self.flashes: list[tuple[int, int]] = []     # keys just used, for the window's animation (it empties the list)

    def reset(self) -> None:
        """Back to the start (the keyboard was hidden): letters, no shift, the cursors home, no pad edges."""
        self.grid, self.left, self.right = HOME, None, None
        self.layer, self.shift_once = LETTERS, False
        self._pads.clear()
        self.flashes.clear()

    @property
    def shift(self) -> bool:
        """Shift is on: tapped once, or L1 held on any pad."""
        return self.shift_once or any("l1" in p.prev for p in self._pads.values())

    def cursor(self, source: str) -> tuple[int, int] | None:
        """The cursor a typing source uses: grid / left / right."""
        return self.grid if source == "grid" else self.left if source == "left" else self.right

    def pressed(self) -> set[tuple[int, int]]:
        """The keys being held by a typing button right now (drawn pressed)."""
        return {(h.key.row, h.key.col) for p in self._pads.values() for h in p.holds.values()}

    def forget(self, i: int) -> None:
        """A pad stopped driving the keyboard: drop its edges."""
        self._pads.pop(i, None)

    def click(self, key: Key, held_s: float) -> list[Action]:
        """A key clicked with the mouse (held LONG_S or more: its Polish variant); the grid cursor moves to it."""
        out: list[Action] = []
        self.grid = (key.row, key.col)
        if key.variant:
            self.flashes.append(self.grid)
            self._type_char(key.variant if held_s >= LONG_S else key.text, out)
        else:
            self._key(key, out)
        return out

    def feed(self, i: int, now: float, raw: tuple[int, int, int, int, int], sticks: tuple[int, int, int, int]) -> list[Action]:
        """Take pad i's raw inputs (mask, hat x, hat y, L2, R2) and sticks (lx, ly, rx, ry); return the actions to perform.

        The first call for a pad only records what is held (a button held when the keyboard appeared does not act).
        """
        out: list[Action] = []
        cur = pressed_inputs(*raw)
        pad = self._pads.get(i)
        if pad is None:
            self._pads[i] = _Pad(prev=cur)
            return out
        new, gone = cur - pad.prev, pad.prev - cur
        pad.prev = cur
        self._sticks(sticks)
        for name in gone:
            pad.repeat.pop(name, None)
            if (h := pad.holds.pop(name, None)) is not None and not h.done:
                self.flashes.append((h.key.row, h.key.col))
                self._type_char(h.key.text, out)            # released before LONG_S: the plain letter
        for name in sorted(new):                            # sorted: the same order every time (tests, two buttons in one tick)
            self._press(pad, name, now, out)
        for h in pad.holds.values():
            if not h.done and now - h.since >= LONG_S:
                h.done = True
                self.flashes.append((h.key.row, h.key.col))
                self._type_char(h.key.variant, out)
        for name, t in pad.repeat.items():
            if now >= t:
                pad.repeat[name] = now + REPEAT_EVERY_S
                self._repeat(name, out)
        return out

    def _sticks(self, sticks: tuple[int, int, int, int]) -> None:
        """A deflected stick moves its half's cursor; a stick back in its deadzone leaves the cursor on the last key."""
        lx, ly, rx, ry = ((v - STICK_MID) / STICK_RANGE for v in sticks)
        if (k := stick_key(0, lx, ly)) is not None:
            self.left = k
        if (k := stick_key(1, rx, ry)) is not None:
            self.right = k

    def _press(self, pad: _Pad, name: str, now: float, out: list[Action]) -> None:
        """A new press of one input."""
        if name in REPEATS:
            pad.repeat[name] = now + REPEAT_DELAY_S
            self._repeat(name, out)
        elif name in TYPERS:
            key = key_at(self.layer, self.shift, self.cursor(TYPERS[name]))
            if key is None:
                return
            if key.variant:
                pad.holds[name] = _Hold(key, now)           # typed on release or as the variant after LONG_S
            else:
                self._key(key, out)
        elif name == "triangle":
            out.append(("key", "space"))
        elif name == "options":
            out.append(("key", "enter"))
        elif name in ("circle", "ps"):
            out.append(("close", ""))
        elif name == "l1":
            self.shift_once = not self.shift_once
        elif name == "r1":
            self._toggle_layer()

    def _repeat(self, name: str, out: list[Action]) -> None:
        """A direction step or a backspace (on the press and on every repeat)."""
        if name == "square":
            out.append(("key", "backspace"))
        else:
            dx, dy = DIRS[name]
            self.grid = step(self.grid, dx, dy)

    def _key(self, key: Key, out: list[Action]) -> None:
        """Type / apply one key of the keyboard (a character, or a special key chosen with a cursor)."""
        self.flashes.append((key.row, key.col))
        if key.kind == CHAR:
            self._type_char(key.text, out)
        elif key.kind == SHIFT:
            self.shift_once = not self.shift_once
        elif key.kind == SYM:
            self._toggle_layer()
        elif key.kind in (SPACE, BKSP, ENTER):
            out.append(("key", {SPACE: "space", BKSP: "backspace", ENTER: "enter"}[key.kind]))

    def _type_char(self, text: str, out: list[Action]) -> None:
        """Type characters; a one-shot shift is used up by them."""
        out.append(("text", text))
        self.shift_once = False

    def _toggle_layer(self) -> None:
        """Letters <-> symbols."""
        self.layer = SYMBOLS if self.layer == LETTERS else LETTERS
