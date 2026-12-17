"""Receiver: the design tokens of the window - colours, font, radii and layout sizes of the two modes. No widgets.

The values are the ones of the 1280x720 reference mock-ups. A size depends on the mode (PC: mouse, close to the screen;
Console: pad, from the couch) and on the scale, so code asks ``metrics(console, scale)`` instead of repeating numbers.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Final

from PySide6.QtGui import QFont, QFontDatabase

# ---------- surfaces and text ----------
BG: Final = "#0b0d12"
CARD: Final = "#151821"
ROW: Final = "#1e2331"             # a setting row, a control, a highlighted card
LINE: Final = "#2a3040"            # the border of cards and controls
TRACK_OFF: Final = "#333a4d"       # an empty slider / progress track, a switch that is off
LINE_HI: Final = "#7d869e"         # the border of a button glyph, a hovered scroll bar
FG: Final = "#eef0f6"
DIM: Final = "#8b91a4"
MUTED: Final = "#5a6072"           # disabled text
WHITE: Final = "#ffffff"           # the Console focus ring, text on the accent

# ---------- accent and state ----------
BLUE: Final = "#4c8dff"
BLUE_HI: Final = "#6ea2ff"
CYAN: Final = "#35d6ff"
OK: Final = "#3ecf8e"
WARN: Final = "#ffb547"
BAD: Final = "#ff6b6b"
CHARGE: Final = "#5bc0ff"
SELECTED: Final = "#23395f"        # the chosen entry of a menu or category list
FOCUS: Final = "#253757"           # the fill of the focused row (Console) and a hovered segment
WARN_BG: Final = "#2c2312"

# ---------- typography ----------
# Roboto ships in receiver/fonts (OFL) and is registered by load_fonts(); if the files are missing the chain falls back
# to the Windows UI font
FONTS: Final = ("Roboto", "Segoe UI Variable Text", "Segoe UI", "Noto Sans")
CSS_FONTS: Final = ", ".join(f'"{name}"' for name in FONTS) + ", sans-serif"


FONT_DIR: Final = Path(__file__).resolve().parent / "fonts"
_fonts_loaded = False


def load_fonts() -> int:
    """Register the bundled Roboto weights with Qt once (needs a QGuiApplication); returns how many files loaded."""
    global _fonts_loaded
    if _fonts_loaded:
        return 0
    _fonts_loaded = True
    return sum(QFontDatabase.addApplicationFont(str(f)) >= 0 for f in sorted(FONT_DIR.glob("Roboto-*.ttf")))


def ui_font(pixels: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """A font for custom painting: the same family chain as the stylesheet, the size in pixels."""
    font = QFont()
    font.setFamilies(list(FONTS))
    font.setPixelSize(round(pixels))
    font.setWeight(weight)
    if hasattr(font, "setFeature"):               # Qt 6.7+: tabular figures, also when a fallback family has proportional ones
        font.setFeature(QFont.Tag("tnum"), 1)
    return font


def signed(value: float, digits: int) -> str:
    """A live signed reading: always with a sign, the minus as wide as the plus, so the text does not jump around zero."""
    return f"{value:+.{digits}f}".replace("-", "\u2212")


@dataclass(frozen=True, slots=True)
class Metrics:
    """Sizes of one mode, in pixels of the 1280x720 reference."""

    text: int                 # body text
    row: int                  # a setting row
    gap: int                  # between cards and columns
    r_ctl: int                # radius: an input
    r_row: int                # radius: a row or button
    r_card: int               # radius: a card
    r_panel: int              # radius: a panel or the pad stage
    focus_ring: int           # width of the focus outline
    pad_strip: int            # height of the pad strip on top
    side: int                 # width: the PC icon rail / the Console category list
    panel: int                # width: the pad details panel
    editor: int               # width: the profile editor panel
    editor_wide: int          # width: the Test view's panel
    footer: int               # height of the bar at the bottom

    def scaled(self, k: float) -> Metrics:
        """Every size multiplied by ``k`` and rounded to whole pixels."""
        return Metrics(*(round(getattr(self, f.name) * k) for f in fields(self)))


PC: Final = Metrics(text=13, row=36, gap=10, r_ctl=8, r_row=10, r_card=12, r_panel=16, focus_ring=1, pad_strip=72, side=60,
                    panel=380, editor=460, editor_wide=804, footer=42)
CONSOLE: Final = Metrics(text=19, row=52, gap=10, r_ctl=8, r_row=10, r_card=12, r_panel=16, focus_ring=4, pad_strip=58, side=296,
                         panel=380, editor=390, editor_wide=700, footer=54)


def metrics(console: bool, scale: float = 1.0) -> Metrics:
    """The sizes for a mode at a scale."""
    return (CONSOLE if console else PC).scaled(scale)
