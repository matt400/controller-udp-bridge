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
MUTED: Final = "#5a6072"           # disabled text only (2.5:1 on a row): anything to be read is DIM or brighter
SOFT: Final = "#a3a9bb"            # a description in the settings (7.4:1 on a card)
LIGHT: Final = "#c6cbd9"           # a second line that matters, a category that is not chosen
EDGE: Final = "#3a4258"            # the border of a control in the settings
SWITCH_OFF: Final = "#4a5268"      # a big switch that is off
WHITE: Final = "#ffffff"           # the Console focus ring, text on the accent

# ---------- accent and state ----------
# blue = a choice, a value or an action; cyan = only what belongs to a remap (arrows, the assignment steps, a pressed control)
BLUE: Final = "#4c8dff"            # lines, icons and marks; too light to carry white text (3.2:1)
BLUE_HI: Final = "#6ea2ff"         # blue text (a value, a link)
BLUE_TEXT: Final = "#8db4ff"       # a link, the border of a lit screen, the marks beside a caption
BLUE_FILL: Final = "#2b6be0"       # the fill under white text: a main button, the chosen segment or tab (4.9:1)
BLUE_FILL_HI: Final = "#245cc4"    # ... hovered: darker, so the text only gets easier to read
CYAN: Final = "#35d6ff"
VIOLET: Final = "#a78bfa"          # Bluetooth latency, the trigger effect badge
TEAL: Final = "#34d3c9"            # the sender: its latency segment, its log entries
OK: Final = "#3ecf8e"
WARN: Final = "#ffb547"
BAD: Final = "#ff6b6b"
BAD_FILL: Final = "#d93a3f"        # the fill of an armed "are you sure?" button: a darker red, so the white label stays readable
BAD_FILL_HI: Final = "#b92d32"     # ... hovered
CHARGE: Final = "#5bc0ff"
SELECTED: Final = "#23395f"        # the chosen entry of a menu or category list
FOCUS: Final = "#253757"           # the fill of the focused row (Console) and a hovered segment
WARN_BG: Final = "#2c2312"
WARN_LINE: Final = "#5c4a12"
OK_BG: Final = "#1c3a30"           # a finished step
CYAN_BG: Final = "#10283a"         # the bar that waits for a button press

# ---------- pad symbols and axes ----------
TRIANGLE: Final = "#4cd08a"
CIRCLE: Final = BAD
CROSS: Final = "#5b9bff"
SQUARE: Final = "#e58bd2"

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
    editor: int               # width: the profile editor panel
    editor_wide: int          # width: the Test view's panel
    footer: int               # height of the bar at the bottom

    def scaled(self, k: float) -> Metrics:
        """Every size multiplied by ``k`` and rounded to whole pixels."""
        return Metrics(*(round(getattr(self, f.name) * k) for f in fields(self)))


PC: Final = Metrics(text=13, row=36, gap=10, r_ctl=8, r_row=10, r_card=12, r_panel=16, focus_ring=1, pad_strip=72, side=76,
                    editor=460, editor_wide=804, footer=42)
CONSOLE: Final = Metrics(text=19, row=52, gap=10, r_ctl=8, r_row=10, r_card=12, r_panel=16, focus_ring=4, pad_strip=64, side=296,
                         editor=390, editor_wide=700, footer=54)


def metrics(console: bool, scale: float = 1.0) -> Metrics:
    """The sizes for a mode at a scale."""
    return (CONSOLE if console else PC).scaled(scale)
