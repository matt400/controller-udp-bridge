"""Receiver window: the line drawings of the settings - category icons, pad buttons inside a text, option pictures. Vector, no files.

Every drawing is an SVG path on a small grid, rendered by Qt at the size asked for. A pad button in a text is written in square
brackets ("Przytrzymaj [PS] + [R3]"): ``KeyLabel`` draws the button there, ``plain`` gives the same text with the button's name for
a screen reader, a tooltip or a test. The names in the brackets are fixed, so the translations use the same ones.
"""
from __future__ import annotations

import re
from functools import cache
from typing import Final

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

import rx_qt_tokens as T
from rx_i18n import _
from rx_qt_style import px

# ---------- 24 x 24: the categories, a picture, a sound, a clock ----------
ICONS: Final = {
    "console": "M3 5h18v12H3zM8 21h8",
    "wake": "M12 3v9M6.3 6.8a8 8 0 1 0 11.4 0",
    "pads": "M7 7h10a5 5 0 0 1 5 5v2.5a3 3 0 0 1-5.4 1.8L15.5 15h-7l-1.1 1.3A3 3 0 0 1 2 14.5V12a5 5 0 0 1 5-5zM8 9.5v3M6.5 11h3M16 11h.01",
    "master": "M3 7l4.5 4L12 5l4.5 6L21 7l-2 11H5z",
    "touch": "M12 3a6 6 0 0 1 6 6v6a6 6 0 0 1-12 0V9a6 6 0 0 1 6-6zM12 7v4",
    "light": "M9.5 16h5M10 20h4M12 3a6 6 0 0 0-3.5 10.9c.6.5.9 1.2 1 2.1h5c.1-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z",
    "feel": "M4 9.5v5h3.5l4.5 4v-13l-4.5 4zM15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11",
    "win": "M3 5h18v14H3zM3 9.5h18",
    "upd": "M20 11a8 8 0 0 0-14.5-3.5L4 9M4 4v5h5M4 13a8 8 0 0 0 14.5 3.5L20 15M20 20v-5h-5",
    "net": "M12 3l8 3v6c0 4.5-3.3 7.7-8 9-4.7-1.3-8-4.5-8-9V6zM9 12l2 2 4-4",
    "sender": "M12 12v9M8.5 15.5a5 5 0 0 1 0-7M15.5 8.5a5 5 0 0 1 0 7M5.6 18.4a9 9 0 0 1 0-12.8M18.4 5.6a9 9 0 0 1 0 12.8",
    "numbers": "M3 5h18v12H3zM8 21h8M10.5 9.5L12 8.5v5",
    "clock": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM12 7.5V12l3 2",
}
ICONS_PICTURE, ICONS_SOUND = ICONS["console"], ICONS["feel"]

# ---------- 32 x 28: the pad buttons: (body, its fill, mark, its colour[, the other half of a D-pad, faint]) ----------
WH, INK = T.WHITE, T.BG
NOTHING = "M0 0"
RING = "M16 2a12 12 0 1 0 0 24a12 12 0 0 0 0-24z"
PILL = "M16 13a3.5 3.5 0 0 1 3.5 3.5v6a3.5 3.5 0 0 1-7 0v-6A3.5 3.5 0 0 1 16 13z"
GL, GR = "M9 9.5v9h5", "M9 18.5v-9h3a2.5 2.5 0 0 1 0 5H9M12 14.5l3 4"
G1, G2 = "M18 11.5l2.5-2v9", "M18 11.5a2.5 2.5 0 0 1 5 0c0 2-5 4-5 7h5"
G3 = "M18 9.5h5l-3 3.5a2.8 2.8 0 1 1-2.5 4"
DX = "M4 18v-7h6l4 3.5-4 3.5zM28 11v7h-6l-4-3.5 4-3.5z"
DY = "M12.5 3h7v5L16 12l-3.5-4zM19.5 26h-7v-5l3.5-4 3.5 4z"
TICK_BOX = "M9 3h14a4 4 0 0 1 4 4v14a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4z"
KEYS: Final[dict[str, tuple[str, ...]]] = {
    "PS": (RING, WH, "M9.5 18.5v-9h3a2.5 2.5 0 0 1 0 5h-3M21.5 10.5c-1-1.3-4.5-1.3-4.5 1s4.5 2 4.5 4.5-3.5 2.8-4.8 1.2", INK),
    "options": (PILL, WH, "M11 2h10M11 5.5h10M11 9h10", WH),
    "share": (PILL, WH, "M16 2v6M9 3.5l3 5M23 3.5l-3 5", WH),
    "triangle": (RING, "none", "M16 7.5l6 10.5H10z", WH),
    "square": (RING, "none", "M11 9h10v10H11z", WH),
    "circle": (RING, "none", "M16 8.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 0 0 0-11z", WH),
    "cross": (RING, "none", "M11.5 9.5l9 9M20.5 9.5l-9 9", WH),
    "l1": ("M10 4h16a4 4 0 0 1 4 4v12a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4v-8a8 8 0 0 1 8-8z", WH, GL + G1, INK),
    "r1": ("M6 4h16a8 8 0 0 1 8 8v8a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4z", WH, GR + G1, INK),
    "l2": ("M14 2h12a4 4 0 0 1 4 4v16a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4v-8A12 12 0 0 1 14 2z", WH, GL + G2, INK),
    "r2": ("M6 2h12a12 12 0 0 1 12 12v8a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4z", WH, GR + G2, INK),
    "l3": (RING, WH, GL + G3, INK),
    "r3": (RING, WH, GR + G3, INK),
    "lr": (DX, WH, NOTHING, WH, DY),
    "ud": (DY, WH, NOTHING, WH, DX),
    "dpad_left": ("M4 18v-7h6l4 3.5-4 3.5z", WH, NOTHING, WH, DY + "M28 11v7h-6l-4-3.5 4-3.5z"),
    "dpad_right": ("M28 11v7h-6l-4-3.5 4-3.5z", WH, NOTHING, WH, DY + "M4 18v-7h6l4 3.5-4 3.5z"),
    "dpad_up": ("M12.5 3h7v5L16 12l-3.5-4z", WH, NOTHING, WH, DX + "M19.5 26h-7v-5l3.5-4 3.5 4z"),
    "dpad_down": ("M19.5 26h-7v-5l3.5-4 3.5 4z", WH, NOTHING, WH, DX + "M12.5 3h7v5L16 12l-3.5-4z"),
    "tick": (TICK_BOX, T.BLUE_FILL, "M10.5 14.5l4 4 7.5-8.5", WH),
    "untick": (TICK_BOX, "none", NOTHING, WH),
}
KEY_NAMES: Final = {"PS": "PS", "options": "Options", "share": "Share", "triangle": "Trójkąt", "square": "Kwadrat", "circle": "Kółko",
                    "cross": "Krzyżyk", "lr": "strzałka w lewo lub w prawo", "ud": "strzałka w górę lub w dół",
                    "dpad_left": "D-pad lewo", "dpad_right": "D-pad prawo", "dpad_up": "D-pad góra", "dpad_down": "D-pad dół",
                    "tick": "Włączone", "untick": "Wyłączone"}
KEY_RE: Final = re.compile(r"\[(" + "|".join(map(re.escape, KEYS)) + r"|#[0-9a-f]{6})\]")
KEY_GRID: Final = (32, 28)
LINK: Final = "\x01"              # before a word: it belongs to the link at the end of a KeyLabel

# ---------- 72 x 40: the pictures of options: (outline, the filled part) ----------
FRAME, BAR = "M10 3h52v34H10z", "M10 31h52"
PAD = "M22 12h28a10 10 0 0 1 10 10v6a5 5 0 0 1-9 3l-4-5H25l-4 5a5 5 0 0 1-9-3v-6a10 10 0 0 1 10-10z"
ART: Final[dict[str, tuple[str, str]]] = {
    "btn_r2": (PAD, "M42 4h10v5H42z"), "btn_l2": (PAD, "M20 4h10v5H20z"), "btn_share": (PAD, "M26 15h4v7h-4z"),
    "btn_other": (PAD, "M26 17h4v4h-4zM34 17h4v4h-4zM42 17h4v4h-4z"),
    "view_big": (FRAME, "M15 9h19v22H15zM38 9h19v22H38z"),
    "view_pc": (FRAME + "M29 10h27M29 16h27M29 22h27M29 28h18", "M15 9h9v21h-9z"), "view_keep": (FRAME + "M29 17h14M29 23h14", "M0 0"),
    "min_receiver": (FRAME, "M22 11h28v18H22z"), "min_desktop": (FRAME + BAR, "M15 8h6v6h-6zM15 18h6v6h-6zM25 8h6v6h-6z"),
    "min_steam": (FRAME + "M15 30h42", "M15 11h12v14H15zM30 11h12v14H30zM45 11h12v14H45z"), "min_none": (FRAME, "M30 12l14 8-14 8z"),
    "scroll_wheel": ("M22 8v24M16 26l6 6 6-6M50 32V8M44 14l6-6 6 6", "M19 2h6v4h-6z"),
    "scroll_phone": ("M22 32V8M16 14l6-6 6 6M50 32V8M44 14l6-6 6 6", "M19 34h6v4h-6z"),
    "light_solid": ("M14 8h44v24H14z", "M19 13h34v14H19z"), "light_battery": ("M14 8h40v24H14zM58 16v8", "M19 13h9v14h-9zM31 13h9v14h-9z"),
    "win_max": (FRAME + BAR, "M12 5h48v24H12z"), "win_size": (FRAME + BAR, "M22 9h28v17H22z"), "win_full": (FRAME, "M12 5h48v30H12z"),
    "start_show": (FRAME + BAR, "M20 8h32v18H20z"), "start_tray": (FRAME + BAR, "M50 32.5h7v3h-7z"), "start_wait": (PAD, "M33 15h6v6h-6z"),
}


@cache
def _renderer(width: int, height: int, body: str) -> QSvgRenderer:
    """A renderer for the SVG elements ``body`` on a width x height grid (kept: the same drawings are painted over and over)."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"><g fill="none" stroke-linecap="round" '
           f'stroke-linejoin="round">{body}</g></svg>')
    return QSvgRenderer(QByteArray(svg.encode()))


def paint_line(p: QPainter, r: QRectF, path: str, colour: str, grid: tuple[int, int] = (24, 24), width: float = 1.8) -> None:
    """Draw a line path into ``r``."""
    _renderer(*grid, f'<path d="{path}" stroke="{colour}" stroke-width="{width}"/>').render(p, r)


def paint_art(p: QPainter, r: QRectF, name: str) -> None:
    """Draw the picture of an option into ``r`` (72 x 40)."""
    outline, mark = ART[name]
    _renderer(72, 40, f'<path d="{outline}" stroke="#c6cbd9" stroke-width="1.8"/><path d="{mark}" fill="{T.BLUE_HI}"/>').render(p, r)


def paint_key(p: QPainter, r: QRectF, name: str) -> None:
    """Draw a pad button (a name of KEYS, or "#rrggbb" for a colour sample) into ``r`` (32 x 28)."""
    body, fill, mark, ink, *dim = (RING, name, NOTHING, WH) if name.startswith("#") else KEYS[name]
    faint = f'<path d="{dim[0]}" stroke="#a3a9bb" stroke-width="2"/>' if dim else ""
    sign = f'<path d="{mark}" stroke="{ink}" stroke-width="2"/>' if mark != NOTHING else ""
    _renderer(*KEY_GRID, f'{faint}<path d="{body}" fill="{fill}" stroke="{WH}" stroke-width="2"/>{sign}').render(p, r)


def line_icon(path: str, colours: tuple[str, str], size: int = 20, gap: int = 8) -> QIcon:
    """An icon of a line path: the first colour while the button is off, the second while it is checked.

    ``gap`` widens it at the right (Qt leaves only 4 px between an icon and its text): show it ``size + gap`` wide.
    """
    out = QIcon()
    for colour, state in zip(colours, (QIcon.State.Off, QIcon.State.On), strict=True):
        pm = QPixmap((size + gap) * 3, size * 3)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        paint_line(p, QRectF(0, 0, size * 3, size * 3), path, colour)
        p.end()
        out.addPixmap(pm, QIcon.Mode.Normal, state)
    return out


# ---------- texts with pad buttons ----------
def plain(text: str) -> str:
    """``text`` with the names of the buttons in place of the drawings."""
    return KEY_RE.sub(lambda m: "" if m[1].startswith("#") else _(KEY_NAMES.get(m[1], m[1].upper())), text).strip()


def pieces(text: str) -> list[tuple[str, bool]]:
    """Split a text into (word with the space after it, False) and (button name, True)."""
    out: list[tuple[str, bool]] = []
    for i, part in enumerate(KEY_RE.split(text)):
        if i % 2:
            out.append((part, True))
        else:
            out += [(word, False) for word in re.findall(r"\n|[^\s]+[^\S\n]*|[^\S\n]+", part)]
    return out


def flow(text: str, fm: QFontMetricsF, width: float, key_w: float) -> list[list[tuple[float, str, bool]]]:
    """Break a text into lines no wider than ``width``: each a list of (x, word or button, is a button)."""
    lines: list[list[tuple[float, str, bool]]] = [[]]
    x = 0.0
    for word, key in pieces(text):
        if word == "\n":
            lines.append([])
            x = 0.0
            continue
        w = key_w if key else fm.horizontalAdvance(word.lstrip(LINK))
        if lines[-1] and x + (w if key else fm.horizontalAdvance(word.strip(LINK + " "))) > width:
            lines.append([])
            x = 0.0
        lines[-1].append((x, word, key))
        x += w
    return lines


def paint_text(p: QPainter, r: QRectF, text: str, *, key_h: float, leading: float, colour: str | QColor,
               align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft) -> None:
    """Draw ``text`` in the painter's font, vertically centred in ``r``; ``key_h`` = the height of a button, ``leading`` of a line."""
    fm = QFontMetricsF(p.font())
    key_w = key_h * KEY_GRID[0] / KEY_GRID[1]
    lines = flow(text, fm, r.width(), key_w)
    y = r.top() + (r.height() - leading * len(lines)) / 2
    p.setPen(QColor(colour))
    for line in lines:
        end = max((x + (key_w if key else fm.horizontalAdvance(w.rstrip())) for x, w, key in line), default=0.0)
        left = r.left() + ((r.width() - end) / 2 if align == Qt.AlignmentFlag.AlignHCenter else 0)
        for x, word, key in line:
            if key:
                paint_key(p, QRectF(left + x, y + (leading - key_h) / 2, key_w, key_h), word)
            elif word.startswith(LINK):
                f = p.font()
                p.save()
                f.setUnderline(True)
                p.setFont(f)
                p.setPen(QColor(T.BLUE_TEXT))
                p.drawText(QRectF(left + x, y, fm.horizontalAdvance(word[1:]) + 4, leading), int(Qt.AlignmentFlag.AlignVCenter), word[1:])
                p.restore()
            else:
                p.drawText(QRectF(left + x, y, fm.horizontalAdvance(word) + 4, leading), int(Qt.AlignmentFlag.AlignVCenter), word)
        y += leading


class KeyLabel(QLabel):
    """A wrapped text that may hold pad buttons; ``text()`` is the plain version, ``raw`` the one with brackets.

    ``set_link`` adds a clickable phrase at the end, in the same flow.
    """

    linked = Signal()

    def __init__(self, text: str = "", role: str = "", key_h: float = 21, leading: float = 1.45, centred: bool = False) -> None:
        """``role`` picks the style, ``key_h`` = the height of a button [px at scale 1], ``leading`` = the line height in font sizes."""
        super().__init__()
        self.raw, self._link, self._key_h, self._leading = "", "", key_h, leading
        self._heights: dict[int, int] = {}            # by width, for the type size ``_measured_at``
        self._measured_at = 0
        self._align = Qt.AlignmentFlag.AlignHCenter if centred else Qt.AlignmentFlag.AlignLeft
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setProperty("role", role)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setText(text)

    def setText(self, text: str) -> None:
        """Show ``text``."""
        if text != self.raw:
            self.raw = text
            self._heights.clear()
            super().setText(plain(text))
            self.updateGeometry()
            self.update()

    def set_link(self, text: str) -> None:
        """Add a link after the text; a click or Enter emits ``linked``."""
        self._heights.clear()
        self._link = " " + " ".join(LINK + word for word in text.split())
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMouseTracking(True)
        self.setAccessibleDescription(text)
        self.updateGeometry()

    def _all(self) -> str:
        """The text and the link."""
        return self.raw + self._link

    def _on_link(self, at: QPointF) -> bool:
        """Whether a point lies on the link."""
        fm = QFontMetricsF(self.font())
        lines = flow(self._all(), fm, min(self.width(), self.maximumWidth()), px(self._key_h) * KEY_GRID[0] / KEY_GRID[1])
        n = int(at.y() // self.line_height())
        return 0 <= n < len(lines) and any(w.startswith(LINK) and x <= at.x() <= x + fm.horizontalAdvance(w[1:]) for x, w, _k in lines[n])

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        """A hand over the link."""
        if self._link:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self._on_link(e.position()) else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        """A click on the link."""
        if self._link and self._on_link(e.position()):
            self.linked.emit()
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Enter or Space follows the link."""
        if self._link and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.linked.emit()
            return
        super().keyPressEvent(e)

    def line_height(self) -> float:
        """The distance between two lines."""
        return round(self.font().pixelSize() * self._leading) if self.font().pixelSize() > 0 else QFontMetricsF(self.font()).height()

    def _width(self, text: str) -> float:
        """The width of ``text`` on one line."""
        fm = QFontMetricsF(self.font())
        key_w = px(self._key_h) * KEY_GRID[0] / KEY_GRID[1]
        lines = flow(text, fm, 1e6, key_w)
        return max((x + (key_w if key else fm.horizontalAdvance(w)) for line in lines for x, w, key in line[-1:]), default=0.0)

    def sizeHint(self) -> QSize:
        """The text on one line."""
        self.ensurePolished()
        return QSize(int(self._width(self.raw)) + 2, self.heightForWidth(100000))

    def minimumSizeHint(self) -> QSize:
        """The longest word."""
        self.ensurePolished()
        fm = QFontMetricsF(self.font())
        longest = max((fm.horizontalAdvance(w.rstrip()) for w, key in pieces(self.raw) if not key), default=0)
        return QSize(int(longest) + 2, int(self.line_height()))

    def hasHeightForWidth(self) -> bool:
        """The text wraps."""
        return True

    def heightForWidth(self, width: int) -> int:
        """The height of the wrapped text."""
        self.ensurePolished()
        if not self.raw:
            return 0
        size = self.font().pixelSize()
        if self._measured_at != size:
            self._heights, self._measured_at = {}, size
        if width in self._heights:
            return self._heights[width]
        asked = width
        width = min(width, self.maximumWidth())      # a layout asks with the width of the row, not with the one the label gets
        lines = flow(self._all(), QFontMetricsF(self.font()), width, px(self._key_h) * KEY_GRID[0] / KEY_GRID[1])
        self._heights[asked] = int(len(lines) * self.line_height())
        return self._heights[asked]

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The words and the buttons, top aligned."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self.font())
        h = self.heightForWidth(self.width())
        colour = self.palette().color(self.foregroundRole()) if self.isEnabled() else QColor(T.MUTED)
        if self._link and self.hasFocus():
            p.setPen(QColor(T.WHITE))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), px(4), px(4))
        paint_text(p, QRectF(0, 0, self.width(), max(h, self.height())), self._all(), key_h=px(self._key_h), leading=self.line_height(),
                   colour=colour, align=self._align)


class LineIcon(QWidget):
    """A small line drawing (the picture / sound marks next to a caption)."""

    def __init__(self, path: str, size: int = 24, colour: str = T.BLUE_TEXT) -> None:
        """Draw ``path`` in a square of ``size`` px at scale 1."""
        super().__init__()
        self._path, self._colour = path, colour
        self.setFixedSize(px(size), px(size))

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The path over the whole widget."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_line(p, QRectF(self.rect()), self._path, self._colour)
