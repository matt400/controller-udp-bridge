"""Receiver: the on-screen keyboard's layout and geometry (no Windows, no Qt: tested on Linux).

  layers      QWERTY letters (lower / upper case) and two symbol pages, all with the same key geometry, so a cursor
              (row, column) means the same place on every layer
  halves      the three letter rows split down the middle: the left stick (and L2) works the left half, the right stick
              (and R2) the right half
  navigation  the d-pad moves over the whole grid (up / down keeps the nearest column), a stick steps within its half
  placement   where the window goes: under the text field, above it when there is no room, never off the work area;
              UIA rectangles are physical pixels, Qt places windows in its logical pixels (to_logical; to_physical
              the other way, for the receiver's own fields)

Geometry is in key units: a letter key is 1 wide, a row is 10 wide; rows are 0..3 from the top.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

Rect = tuple[int, int, int, int]          # (left, top, right, bottom)

CHAR, SHIFT, SYM, SPACE, BKSP, ENTER = "char", "shift", "sym", "space", "bksp", "enter"
WIDTH: Final = 10.0                       # the width of a row in key units
ROWS: Final = 4
HALF_ROWS: Final = 3                      # the stick halves cover the letter rows only (space / enter have buttons)
SPLIT: Final = 5.0                        # a key whose centre is at most this far from the left belongs to the left half
LETTERS, SYMBOLS = 0, 1                   # layers (with shift: upper case / the second symbol page)
VARIANTS: Final = {"a": "ą", "c": "ć", "e": "ę", "l": "ł", "n": "ń", "o": "ó", "s": "ś", "z": "ż", "x": "ź"}


@dataclass(frozen=True, slots=True)
class Key:
    """One key: its kind (CHAR or a special), the text it types (CHAR only), its label and place (row, column, x, width)."""

    kind: str
    text: str
    label: str
    row: int
    col: int
    x: float
    w: float = 1.0

    @property
    def centre(self) -> float:
        """The key's horizontal centre in key units."""
        return self.x + self.w / 2

    @property
    def variant(self) -> str:
        """The Polish letter a long press types ("" = none): ą for a, Ą for A."""
        v = VARIANTS.get(self.text.lower(), "") if self.kind == CHAR else ""
        return v.upper() if v and self.text.isupper() else v


def _layer(top: str, middle: str, bottom: str, sym_label: str) -> tuple[tuple[Key, ...], ...]:
    """Build one layer: 10 / 9 / 7 characters on the three upper rows; the fourth row is fixed."""
    assert (len(top), len(middle), len(bottom)) == (10, 9, 7)
    return (
        tuple(Key(CHAR, c, c, 0, k, float(k)) for k, c in enumerate(top)),
        tuple(Key(CHAR, c, c, 1, k, 0.5 + k) for k, c in enumerate(middle)),
        (Key(SHIFT, "", "⇧", 2, 0, 0.0, 1.5), *(Key(CHAR, c, c, 2, k + 1, 1.5 + k) for k, c in enumerate(bottom)),
         Key(BKSP, "", "⌫", 2, 8, 8.5, 1.5)),
        (Key(SYM, "", sym_label, 3, 0, 0.0, 1.5), Key(CHAR, ",", ",", 3, 1, 1.5), Key(SPACE, "", "", 3, 2, 2.5, 5.0),
         Key(CHAR, ".", ".", 3, 3, 7.5), Key(ENTER, "", "⏎", 3, 4, 8.5, 1.5)),
    )


# LAYERS[layer][shift] -> rows of keys; built once, the window and the input logic only index them
LAYERS: Final = (
    (_layer("qwertyuiop", "asdfghjkl", "zxcvbnm", "?123"), _layer("QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM", "?123")),
    (_layer("1234567890", "@#$%&-+()", "*\"':;!?", "ABC"), _layer("[]{}<>^~|\\", "_=/€£¥§°`", "¿¡«»…•·", "ABC")),
)
HOME: Final = (1, 4)                      # where the grid cursor starts: g
HOME_LEFT: Final = (1, 2)                 # ... the left stick's cursor: d
HOME_RIGHT: Final = (1, 6)                # ... the right stick's: j


def rows(layer: int, shift: bool) -> tuple[tuple[Key, ...], ...]:
    """The keys of a layer (shift: upper case letters / the second symbol page)."""
    return LAYERS[layer][shift]


def key_at(layer: int, shift: bool, pos: tuple[int, int] | None) -> Key | None:
    """The key at (row, column) of a layer, None for no position."""
    if pos is None:
        return None
    r, c = pos
    return LAYERS[layer][shift][r][c]


def _nearest(row: tuple[Key, ...], x: float, half: int | None = None) -> int:
    """The column of `row` whose centre is nearest to x (only keys of `half`: 0 = left, 1 = right, None = any)."""
    best, best_d = 0, float("inf")
    for c, k in enumerate(row):
        if half is not None and (k.centre > SPLIT) != bool(half):
            continue
        d = abs(k.centre - x)
        if d < best_d:
            best, best_d = c, d
    return best


_GEOMETRY: Final = LAYERS[LETTERS][False]


def step(pos: tuple[int, int], dx: int, dy: int) -> tuple[int, int]:
    """Move the grid cursor one key (dx / dy = -1, 0, 1); up / down keep the nearest column; the edges stop it."""
    r, c = pos
    if dx:
        return r, max(0, min(len(_GEOMETRY[r]) - 1, c + dx))
    nr = max(0, min(ROWS - 1, r + dy))
    if nr == r:
        return pos
    return nr, _nearest(_GEOMETRY[nr], _GEOMETRY[r][c].centre)


def step_half(pos: tuple[int, int], dx: int, dy: int, half: int) -> tuple[int, int]:
    """Move a stick's cursor one key, staying on the letter rows of its half (0 = left, 1 = right)."""
    r, c = pos
    row = _GEOMETRY[r]
    if dx:
        nc = c + dx
        return (r, nc) if 0 <= nc < len(row) and (row[nc].centre > SPLIT) == bool(half) else pos
    nr = max(0, min(HALF_ROWS - 1, r + dy))
    return pos if nr == r else (nr, _nearest(_GEOMETRY[nr], row[c].centre, half))


def split_x(row: int) -> float:
    """Where the right half of a letter row begins, in key units."""
    return next(k.x for k in _GEOMETRY[row] if k.centre > SPLIT)


def place(field: Rect | None, w: int, h: int, work: Rect, gap: int) -> tuple[int, int]:
    """The keyboard's top-left corner: under the field, else above it, else at the work area's edge away from the field.

    field None (no rectangle known yet) = the bottom centre of the work area. Never off the work area.
    """
    left, top, right, bottom = work
    if field is None:
        x, y = left + (right - left - w) // 2, bottom - h - gap
    else:
        x = (field[0] + field[2]) // 2 - w // 2
        if field[3] + gap + h <= bottom:
            y = field[3] + gap
        elif field[1] - gap - h >= top:
            y = field[1] - gap - h
        else:                             # a tall field: the edge that covers less of its middle
            y = bottom - h if (field[1] + field[3]) // 2 < (top + bottom) // 2 else top
    return max(left, min(right - w, x)), max(top, min(bottom - h, y))


Screen = tuple[Rect, float]               # (Qt's logical geometry as (x, y, width, height), device pixel ratio)


def to_logical(r: Rect, screens: list[Screen]) -> tuple[Rect, int] | None:
    """A physical-pixel rectangle (UIA) in Qt's logical pixels, with the index of the screen it is on (None = on none).

    Qt 6 on Windows keeps a screen's top-left corner in physical pixels and scales only its size by the device pixel
    ratio, so a point maps as origin + (point - origin) / ratio on the screen whose physical area holds the field's centre.
    """
    cx, cy = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
    for n, ((sx, sy, sw, sh), dpr) in enumerate(screens):
        if sx <= cx < sx + sw * dpr and sy <= cy < sy + sh * dpr:
            return (sx + round((r[0] - sx) / dpr), sy + round((r[1] - sy) / dpr),
                    sx + round((r[2] - sx) / dpr), sy + round((r[3] - sy) / dpr)), n
    return None


def to_physical(r: Rect, screen: Screen) -> Rect:
    """A rectangle in Qt's logical pixels on `screen` in physical pixels (UIA's units): the inverse of to_logical.

    Used for the receiver's own fields, which Qt places (rx_qt_osk_own): the keyboard gets one kind of rectangle whatever
    reported the field.
    """
    (sx, sy, _w, _h), dpr = screen
    return (sx + round((r[0] - sx) * dpr), sy + round((r[1] - sy) * dpr),
            sx + round((r[2] - sx) * dpr), sy + round((r[3] - sy) * dpr))
