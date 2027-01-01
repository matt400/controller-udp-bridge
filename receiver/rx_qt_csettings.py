"""Receiver window: the look of the settings on the TV - big cards with a name, a description and a value, and the screens at the side.

``SettingsList`` is the Console layout's ``RowList`` (rx_qt_cshell) with cards of different heights: a situation of the console mode
shows its picture and sound with a small map, the selected one opens into its options; any other row has its description right under
the name, and when selected the buttons that left / right (or cross) stand for. ``SceneAside`` is the column beside the situations
with the numbered map. Everything is painted from the same ``Row`` data; sizes are pixels of the 1280 x 720 reference.
"""
from __future__ import annotations

from typing import Final

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

import rx_qt_tokens as T
from rx_i18n import _
from rx_qt_cpages import Row
from rx_qt_glyphs import ICONS, KEY_RE, KEYS, LINK, flow, paint_key, paint_line, paint_text
from rx_qt_scenes import Look, map_rects, paint_map
from rx_qt_style import px

MARGINS: Final = (32, 28, 32, 20)        # around the settings screen
GAP: Final = 24                          # between its columns
NAV_W, ASIDE_W = 264, 340
ROW_GAP: Final = 10
NAME, DESC = 21, 17                      # type sizes: a name, a description
LEAD: Final = 1.35                       # the line height in type sizes
CUT: Final = "#0b0d12"                   # the fill of a button on the selected card
LEFT, TOP = 20, 12                       # inside a card
TILE_H: Final = 114
MAP: Final = (112, 38)


def font(size: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """A type size of the reference at the current scale."""
    return T.ui_font(px(size), weight)


def box(p: QPainter, r: QRectF, fill: str, edge: str | None = None, radius: float = 12, width: float = 0) -> None:
    """A rounded box with the outline inside it, as CSS draws one."""
    half = px(width) / 2 if edge else 0
    p.setPen(QPen(QColor(edge), px(width)) if edge else Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(r.adjusted(half, half, -half, -half), px(radius), px(radius))


def text(p: QPainter, r: QRectF, raw: str, size: float, colour: str = T.FG, weight: QFont.Weight = QFont.Weight.Normal,
         align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft, key_h: float = 0) -> None:
    """A wrapped text with its pad buttons, vertically centred in ``r``."""
    p.setFont(font(size, weight))
    paint_text(p, r, raw, key_h=px(key_h or size * 1.35), leading=px(size) * LEAD, colour=colour, align=align)


def lines(raw: str, size: float, width: float, weight: QFont.Weight = QFont.Weight.Normal) -> int:
    """How many lines a text takes."""
    return len(flow(raw, QFontMetricsF(font(size, weight)), width, px(size * 1.35) * 32 / 28)) if raw else 0


def _wide(raw: str) -> float:
    """The width of a value with its pad buttons (41 px each)."""
    fm = QFontMetricsF(font(NAME, QFont.Weight.DemiBold))
    return float(fm.horizontalAdvance(KEY_RE.sub("", raw)) + len(KEY_RE.findall(raw)) * px(41))


def value_width(row: Row) -> float:
    """The room a row's control needs at the right end when it is selected."""
    wide = _wide(row.value)
    if not row.value and row.kind == "button":
        return 0.0
    if row.kind == "toggle":
        return px(48)
    if row.kind == "value":
        return max(float(px(84)), wide) + px(2 * 48 + 16)
    return wide + px(36)


def measure(row: Row, selected: bool, width: float) -> float:
    """The height of a row in a list of this width."""
    if row.kind == "title":
        return px(8) + lines(row.text, 19, width) * px(19) * LEAD
    if row.kind == "info":
        return lines(row.text, DESC, width) * px(DESC) * LEAD
    if row.kind == "scene" and selected and row.options:
        return px(TOP + 4 + 28 + 10 + TILE_H + 14 + 4)
    if row.kind == "scene":
        return px(2 * TOP + 4) + px(NAME) * LEAD + px(6) + 2 * px(DESC) * LEAD
    room = width - px(2 * LEFT + 16) - min(value_width(row), width * 0.5)
    names = lines(row.text, NAME, room, QFont.Weight.Bold) * px(NAME) * LEAD
    desc = lines(row.desc, DESC, room) * px(DESC) * LEAD
    return max(names + (px(4) + desc if desc else 0), float(px(28))) + px(2 * TOP + 4)


def _result(p: QPainter, r: QRectF, row: Row, editing: str) -> None:
    """The picture and the sound of a situation side by side; the one that left / right change is marked."""
    x = r.left()
    fm = QFontMetricsF(font(DESC, QFont.Weight.Medium))
    first = float(px(240))
    if fm.horizontalAdvance(row.result[1]) > r.width() - first - px(50):           # a long sound: the picture gives up its spare room
        first = min(first, fm.horizontalAdvance(row.result[0]) + px(40))
    for key, path, name, said, w in (("picture", ICONS["console"], _("Obraz"), row.result[0], first),
                                     ("sound", ICONS["feel"], _("Dźwięk"), row.result[1], r.width() - first - px(12))):
        line = px(DESC) * LEAD
        paint_line(p, QRectF(x, r.top() + line - px(12), px(24), px(24)), path, T.BLUE_TEXT)
        text(p, QRectF(x + px(34), r.top(), w - px(34), line), name, DESC, T.WHITE if editing == key else T.SOFT)
        text(p, QRectF(x + px(34), r.top() + line, w, line), fm.elidedText(said, Qt.TextElideMode.ElideRight, w - px(38)), DESC, T.FG,
             QFont.Weight.Medium)
        if editing == key:
            p.fillRect(QRectF(x + px(34), r.top() + 2 * line, min(fm.horizontalAdvance(said), w - px(38)), px(2)), QColor(T.WHITE))
        x += w + px(12)


def _arrows(p: QPainter, r: QRectF) -> None:
    """Two white angles: left and right change what the card is about."""
    paint_line(p, QRectF(r.right() - px(64), r.top(), px(64), px(28)), "M14 4L4 14l10 10M50 4l10 10-10 10", T.WHITE, (64, 28), 3)


def _scene(p: QPainter, r: QRectF, row: Row, on: bool, editing: str) -> None:
    """A situation of the console mode."""
    if on and row.options:
        text(p, QRectF(r.left() + px(18), r.top() + px(TOP + 4), r.width() - px(120), px(28)), row.text, NAME, weight=QFont.Weight.Bold)
        _arrows(p, QRectF(r.left(), r.top() + px(TOP + 4), r.width() - px(18), px(28)))
        gap, left = px(8), r.left() + px(18)
        w = (r.width() - px(36) - gap * (len(row.options) - 1)) / len(row.options)
        for k, (name, shown, chosen) in enumerate(row.options):
            tile = QRectF(left + k * (w + gap), r.top() + px(TOP + 4 + 28 + 10), w, px(TILE_H))
            box(p, tile, CUT if chosen else T.CARD, T.BLUE_TEXT if chosen else None, 10, 3)
            at = QRectF(tile.left() + px(13), tile.top() + px(13), px(MAP[0]), px(MAP[1]))
            if shown is not None:
                _mini(p, at, shown)
            elif row.look is not None:
                _open_map(p, at, row.look)
            tall = min(2, lines(name, DESC, w - px(26), QFont.Weight.DemiBold)) * px(DESC) * LEAD
            text(p, QRectF(tile.left() + px(13), tile.top() + px(13 + 38 + 8), w - px(26), tall), name, DESC,
                 T.WHITE if chosen else T.LIGHT, QFont.Weight.DemiBold if chosen else QFont.Weight.Normal)
        return
    x = r.left() + px(LEFT + 2)
    top = r.top() + px(TOP + 2)
    text(p, QRectF(x, top, r.width() - px(180), px(NAME) * LEAD), row.text, NAME, weight=QFont.Weight.Bold)
    width = r.width() - px(2 * LEFT + 4 + MAP[0] + 16)
    _result(p, QRectF(x, top + px(NAME) * LEAD + px(6), width, 2 * px(DESC) * LEAD), row, editing if on else "")
    if row.look is not None:
        y = r.center().y() - px(MAP[1]) / 2 + (px(12) if on else 0)
        _mini(p, QRectF(r.right() - px(LEFT + 2 + MAP[0]), y, px(MAP[0]), px(MAP[1])), row.look)
    if on:
        _arrows(p, QRectF(r.left(), r.top() + px(8), r.width() - px(18), px(28)))


def _mini(p: QPainter, r: QRectF, shown: Look) -> None:
    """A small map without numbers."""
    paint_map(p, r, shown, line=px(1.5), gap=px(3), radius=px(2))


def _open_map(p: QPainter, r: QRectF, shown: Look) -> None:
    """The screens as dashed frames with a plus in the big ones: still to be chosen."""
    dashed = QPen(QColor(T.SOFT), px(1.5))
    dashed.setDashPattern([2.5, 2])
    rects = map_rects(shown, r, px(3))
    big = max((q.height() for q in rects), default=0)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for q in rects:
        p.setPen(dashed)
        p.drawRoundedRect(q.adjusted(1, 1, -1, -1), px(2), px(2))
        if q.height() >= big * 0.9:
            p.setPen(QPen(QColor(T.WHITE), px(1.5)))
            c, arm = q.center(), px(4)
            p.drawLine(c - QPointF(arm, 0), c + QPointF(arm, 0))
            p.drawLine(c - QPointF(0, arm), c + QPointF(0, arm))


def _control(p: QPainter, r: QRectF, row: Row, on: bool) -> float:
    """The control of a row at the right end; returns its left edge."""
    bold = QFont.Weight.DemiBold
    side = px(48)
    mid = r.center().y()
    if row.kind == "toggle":
        square = QRectF(r.right() - side, mid - side / 2, side, side)
        if on:
            box(p, square, CUT, radius=10)
        mark = QRectF(0, 0, px(41), px(36))
        mark.moveCenter(square.center())
        if not on:
            mark.moveRight(r.right())
        paint_key(p, mark, "tick" if row.on else "untick")
        return float(square.left())
    w = value_width(row) - (px(36) if row.kind != "value" else px(2 * 48 + 16))
    if row.kind == "value" and on and row.adj is not None:
        minus, plus = ("\u2212", "+") if row.number else ("‹", "›")
        x = r.right() - side
        for sign in (plus, minus):
            b = QRectF(x, mid - side / 2, side, side)
            box(p, b, CUT, radius=10)
            text(p, b, sign, 24, T.WHITE, align=Qt.AlignmentFlag.AlignHCenter)
            if sign == plus:
                text(p, QRectF(x - px(8) - w, r.top(), w, r.height()), row.value, NAME, weight=bold,
                     align=Qt.AlignmentFlag.AlignHCenter, key_h=36)
                x -= 2 * px(8) + w + side
        return float(x + side + px(8))
    if row.kind != "value" and not row.value:
        return float(r.right())
    if row.kind != "value" and on:
        b = QRectF(r.right() - w - px(36), mid - side / 2, w + px(36), side)
        box(p, b, CUT, radius=10)
        text(p, b, row.value, 19, T.WHITE, bold, Qt.AlignmentFlag.AlignHCenter, 28)
        return float(b.left())
    wide = _wide(row.value)
    text(p, QRectF(r.right() - wide - 1, r.top(), wide + 2, r.height()), row.value, NAME, weight=bold, key_h=36)
    return float(r.right() - wide)


def paint(p: QPainter, r: QRectF, row: Row, *, on: bool, ring: bool, armed: bool, editing: str) -> None:
    """One row into ``r``: ``on`` = selected, ``ring`` = the pad is at it, ``armed`` = it waits for the confirming press."""
    if row.kind == "title":
        text(p, r.adjusted(0, px(8), 0, 0), row.text, 19, T.LIGHT, QFont.Weight.DemiBold, key_h=28)
        return
    if row.kind == "info":
        text(p, r, row.text, DESC, {"warn": T.WARN, "bad": T.BAD, "ok": T.OK}.get(row.tone, T.SOFT))
        return
    box(p, r, T.WARN_BG if armed else T.FOCUS if on else T.CARD, T.WARN if armed else T.WHITE if on and ring else None, 12, 4)
    if row.kind == "scene":
        _scene(p, r, row, on, editing)
        return
    off = (row.adj if row.kind == "value" else row.act) is None
    p.setOpacity(0.45 if off else 1.0)
    inner = r.adjusted(px(LEFT + 2), px(TOP + 2), -px(LEFT + 2), -px(TOP + 2))
    left = _control(p, inner, row, on)
    room = inner.width() - min(value_width(row), r.width() * 0.5) - px(16)
    room = min(room, left - inner.left() - px(12)) if row.kind != "value" else room
    name = row.confirm if armed else row.text
    nh = lines(name, NAME, room, QFont.Weight.Bold) * px(NAME) * LEAD
    dh = lines(row.desc, DESC, room) * px(DESC) * LEAD
    y = inner.center().y() - (nh + (px(4) + dh if dh else 0)) / 2
    text(p, QRectF(inner.left(), y, room, nh), name, NAME, T.WARN if armed else T.FG, QFont.Weight.Bold, key_h=28)
    if dh:
        text(p, QRectF(inner.left(), y + nh + px(4), room, dh), row.desc, DESC, T.LIGHT if on else T.SOFT, key_h=24)
    p.setOpacity(1.0)


class SceneAside(QWidget):
    """The column beside the situations: the numbered map of the selected one, its result, and when a pad switches itself off."""

    to_sender = Signal()

    def __init__(self) -> None:
        """Empty until ``show_scene``."""
        super().__init__()
        self._row: Row | None = None
        self._idle = ""
        self._height = 0.0
        self.setFixedWidth(px(ASIDE_W))

    def show_scene(self, row: Row | None, idle: str) -> None:
        """Another situation."""
        if row is not None and (self._row is None or row.sig() != self._row.sig() or idle != self._idle):
            self._row, self._idle = row, idle
            self.setAccessibleName(f"{row.text}. {_('Obraz')}: {row.result[0]}. {_('Dźwięk')}: {row.result[1]}")
            self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click on the last lines: the Sender page."""
        if self._height - px(76) <= e.position().y() <= self._height:
            self.to_sender.emit()

    def sizeHint(self) -> QSize:
        """As tall as the page."""
        return QSize(px(ASIDE_W), px(400))

    def _line(self, p: QPainter, y: float, path: str, name: str, said: str) -> float:
        """A mark, a word and its text under it; returns where the next one starts."""
        line = px(DESC) * LEAD
        room = self.width() - px(48 + 34)
        n = lines(said, DESC, room, QFont.Weight.Medium)
        paint_line(p, QRectF(px(24), y + line * (n + 1) / 2 - px(12), px(24), px(24)), path, T.BLUE_TEXT)
        text(p, QRectF(px(58), y, room, line), name, DESC, T.SOFT)
        text(p, QRectF(px(58), y + line, room, n * line), said, DESC, weight=QFont.Weight.Medium)
        return y + line * (n + 1) + px(10)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The card with the map and the two blocks."""
        row = self._row
        if row is None or row.look is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bold, head = QFont.Weight.DemiBold, px(19) * LEAD
        for draw in (False, True):                       # once to measure, then the card behind it all
            y = px(24) + px(97) + px(18) + head + px(8)
            if draw:
                box(p, QRectF(0, 0, self.width(), self._height), T.CARD, radius=16)
                paint_map(p, QRectF(px(24), px(24), px(292), px(97)), row.look, numbers=px(17), line=px(3), gap=px(6), radius=px(5))
                text(p, QRectF(px(24), px(24 + 97 + 18), px(292), head), _("Po rozłączeniu pada") if row.key == "scene lost" else row.text,
                     19, weight=bold)
                y = self._line(p, y, ICONS["console"], _("Obraz"), row.result[0])
                y = self._line(p, y, ICONS["feel"], _("Dźwięk"), row.result[1]) - px(10) + px(18)
                p.fillRect(QRectF(px(24), y, px(292), 1), QColor(T.LINE))
                y += px(18)
                text(p, QRectF(px(24), y, px(292), head), _("Pad wyłącza się sam"), 19, weight=bold)
                y = self._line(p, y + head + px(8), ICONS["clock"], _("Kiedy"), self._idle)
                text(p, QRectF(px(24), y, px(292), px(46)), _("Ten czas zmienisz w zakładce") + f" {LINK}" + _("Nadajnik"), DESC, T.SOFT)
            else:
                line = px(DESC) * LEAD
                room = self.width() - px(82)
                n = sum(lines(s, DESC, room, QFont.Weight.Medium) + 1 for s in (row.result[0], row.result[1], self._idle))
                self._height = y + n * line + 2 * px(10) + 2 * px(18) + head + px(8) + px(46) + px(24)


def nav_icon(key: str) -> QIcon:
    """A category's mark for the left column."""
    from rx_qt_glyphs import line_icon
    return line_icon(ICONS[key], (T.LIGHT, T.FG), 24, 0)


def paint_hint(p: QPainter, x: float, mid: float, kind: str) -> float:
    """A drawn pad control of the bottom bar ("lr", "ud", "tabs", "options"); returns its width."""
    if kind in ("lr", "ud"):
        dpad = {"lr": ("M12 3h8v7l-4 4-4-4zM20 29h-8v-7l4-4 4 4z", "M3 20v-8h7l4 4-4 4zM29 12v8h-7l-4-4 4-4z")}
        faint, strong = dpad["lr"] if kind == "lr" else dpad["lr"][::-1]
        from rx_qt_glyphs import _renderer
        _renderer(32, 32, f'<path d="{faint}" stroke="#7b8296" stroke-width="1.6"/><path d="{strong}" fill="{T.WHITE}" stroke="{T.WHITE}" '
                          f'stroke-width="1.6"/>').render(p, QRectF(x, mid - px(17), px(34), px(34)))
        return px(34)
    if kind == "tabs":
        paint_key(p, QRectF(x, mid - px(17), px(39), px(34)), "l1")
        paint_key(p, QRectF(x + px(44), mid - px(17), px(39), px(34)), "r1")
        return px(83)
    paint_key(p, QRectF(x - px(8), mid - px(17), px(39), px(34)), kind if kind in KEYS else "options")
    return px(24)

