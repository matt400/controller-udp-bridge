"""Receiver window: the pieces of the PC home screen - the pad strip, the remap chips, the bottom bar and the side panel.

The home screen is a rail of icons, a strip with one tile per pad on top, the big pad stage, a bar under it (remap chips,
Result / Physical / Test / Details) and a panel that slides in on the right (the profile editor or the Test view).
Sizes come from ``rx_qt_tokens.PC``; every tile and chip paints itself and repaints only when its data changed, so the
refresh that runs every 400 ms costs a comparison per pad.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QImage, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen, QResizeEvent,
                           QWheelEvent)
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

import rx_master
import rx_profsrc
import rx_qt_battery as batt
import rx_qt_padart as art
import rx_qt_tokens as T
import rx_state as S
import rx_status as ST
from rx_i18n import _
from rx_qt_icons import pixmap
from rx_qt_pad import drawing_kind
from rx_qt_style import px
from rx_qt_widgets import button, label
from proto import STATE_CHARGING

MAX_FULL: Final = 4                    # up to this many pads get a full tile; more get compact ones
TILE_W: Final = 228                    # the widest tile [px at scale 1]
CONSOLE_TILE_W: Final = 307            # ... in the Console layout: four fill the 1280 px reference
COMPACT_MIN_W: Final = 112             # a compact tile never gets narrower; the strip scrolls instead
ONE_ROW_CHIPS_W: Final = 60            # the home bar keeps one row while this much is left for the remap chips
SLIDE_MS: Final = 300                  # the panel's content slides in this long
SLIDE_PX: Final = 60                   # ... from this far to the right


def smooth(t: float) -> float:
    """The smoothstep easing of the reference prototype."""
    return t * t * (3 - 2 * t)


def _level_colour(level: str) -> QColor:
    """The colour of a status level ("" = fine)."""
    return QColor({"warn": T.WARN, "bad": T.BAD}.get(level, T.OK))


@dataclass(frozen=True, slots=True)
class TileData:
    """What one pad tile shows; the tile repaints only when this changes."""

    kind: str = art.DUALSENSE        # the drawing kind (DualSense / DS4 / Xbox / Switch Pro)
    title: str = ""                  # "DualSense" - shown after "P1 ·" in a full tile
    online: bool = False             # the pad is connected
    waiting: bool = False            # a fixed slot whose pad has gone quiet
    pct: int | None = None           # battery %, None = unknown
    low: bool = False
    charging: bool = False           # on the cable (charging, or full and still plugged in)
    ms: str = ""                     # "1.5 ms", empty = no measurement
    level: str = ""                  # the latency level ("", "warn", "bad")
    master: bool = False
    src: rx_profsrc.ProfileSource = field(default_factory=rx_profsrc.ProfileSource)     # the profile in use: how chosen, pad state


def tile_data(slot: int, now: float, measure: bool) -> TileData:
    """What the tile of a slot shows now; ``measure`` False (a hidden window) skips the latency median."""
    kind = drawing_kind(slot)
    alive = bool(S.alive[slot])
    pct, flags = S.batt_info[slot]
    ms, level = "", ""
    if alive and measure and (summ := ST.latency(slot)) is not None:
        ms, level = f"{summ.avg:.1f} ms", ST.latency_level(summ, slot, now)
    return TileData(kind=kind, title=art.MODELS[kind].title, online=alive, waiting=S.want[slot].is_set() and not alive,
                    pct=None if pct > ST.PCT_MAX else pct, low=ST.is_low(slot, ST.low_pct()),
                    charging=alive and bool(flags & STATE_CHARGING), ms=ms, level=level,
                    master=rx_master.is_master(slot), src=rx_profsrc.source(slot))


class PadTile(QWidget):
    """One pad in the strip: its picture, name, battery and latency. A click selects it (a second one opens its details)."""

    clicked = Signal(int)

    def __init__(self, slot: int, console: bool = False) -> None:
        """An empty tile for a slot; ``console`` = two lines in the Console layout's type sizes, readable from the couch."""
        super().__init__()
        self.slot = slot
        self.console = console
        self.data = TileData()
        self.selected = False
        self.compact = False
        self._icon: tuple[tuple[str, int, int], QImage] | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setToolTip(self._tip(self.data))

    def set_data(self, data: TileData) -> None:
        """Show new data (nothing is repainted when it is the same)."""
        if data != self.data:
            if data.src != self.data.src:
                self.setToolTip(self._tip(data))
            self.data = data
            batt.CLOCK.watch(self, animated(data))
            self.update()

    @staticmethod
    def _tip(d: TileData) -> str:
        """The tooltip: why this profile is in use (rx_profsrc.explain) and what a click does."""
        return rx_profsrc.explain(d.src) + "\n\n" + _("Kliknij: wybierz pad. Kliknij wybrany pad: szczegóły w Diagnostyce.")

    def set_selected(self, on: bool) -> None:
        """Mark the tile as the pad being edited."""
        if on != self.selected:
            self.selected = on
            self.update()

    def set_compact(self, on: bool) -> None:
        """A compact tile has a small picture, the short name and a battery bar."""
        if on != self.compact:
            self.compact = on
            self.update()

    def _picture(self, w: int, h: int) -> QImage:
        """The pad's static drawing at the tile's size - rendered once per (kind, size)."""
        key = (self.data.kind, w, h)
        if self._icon is None or self._icon[0] != key:
            self._icon = (key, art.static_layer(self.data.kind, w, h))
        return self._icon[1]

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A left click selects the pad."""
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.slot)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Enter / Space = a click (the keyboard and the pad walk the tiles with Tab)."""
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.slot)
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The card, the picture and the texts."""
        d = self.data
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        live = d.online
        edge = QPen(QColor(T.BLUE if self.selected else T.BAD if d.low and live else T.LINE), px(2) if self.selected else 1)
        if not live and not self.selected:
            edge.setStyle(Qt.PenStyle.DashLine)
        if self.hasFocus():
            edge = QPen(QColor(T.WHITE), px(T.PC.focus_ring + 1))
        p.setPen(edge)
        p.setBrush(QColor(T.ROW if self.selected else T.CARD) if live or self.selected else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, px(T.PC.r_card), px(T.PC.r_card))
        icon_w = px(52 if self.compact else 74)
        icon_h = icon_w * 7 // 10
        p.setOpacity(1.0 if live else 0.35)
        p.drawImage(QRectF(px(4), r.center().y() - icon_h / 2, icon_w, icon_h), self._picture(icon_w * 2, icon_h * 2))
        p.setOpacity(1.0)
        x = icon_w + px(8)
        if self.console:
            self._console_texts(p, r, x)
        else:
            self._texts(p, r, x)
        p.end()

    def _texts(self, p: QPainter, r: QRectF, x: float) -> None:
        """The name, the crown, the battery and the latency (or the state of a pad that is not there)."""
        d = self.data
        fm_font = T.ui_font(px(13), QFont.Weight.DemiBold)
        small = T.ui_font(px(12))
        n = self.slot + 1
        name = f"P{n}" if self.compact else f"P{n} · {d.title}"
        right = r.right() - px(8)
        p.setFont(fm_font)
        p.setPen(QColor(T.FG if d.online else T.DIM))
        crown = px(14) if d.master else 0
        if self.compact:
            self._dot(p, QPointF(x + px(3), r.y() + px(15)))
            x += px(11)
        name_rect = QRectF(x, r.y() + px(5), right - x - (crown + px(4) if crown else 0), px(20))
        elided = QFontMetrics(fm_font).elidedText(name, Qt.TextElideMode.ElideRight, int(name_rect.width()))
        p.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
        if d.master:
            p.drawPixmap(int(right - crown), int(r.y() + px(8)), pixmap("crown", px(14)))
        p.setFont(small)
        if not self.compact:
            self._profile_line(p, QRectF(x, r.y() + px(26), right - x, px(16)), small)
        base = QRectF(x, r.bottom() - px(24), right - x, px(18))
        if not d.online:
            p.setPen(QColor(T.WARN if d.waiting else T.DIM))
            p.drawText(base, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       _("brak sygnału") if d.waiting else _("niepodłączony"))
            return
        pct = _("b/d") if d.pct is None else f"{d.pct}%"
        colour = batt.level_colour(d.pct, d.low, d.charging)
        if self.compact:
            self._battery_bar(p, QRectF(x, r.center().y() - 1, right - x, px(3)), d)
            text_x = x
        else:
            glyph = QRectF(x, base.center().y() - px(6), px(24), px(12))
            batt.paint_battery(p, glyph, d.pct, colour, d.charging)
            text_x = glyph.right() + px(6)
        p.setPen(QColor(T.CHARGE) if d.charging else QColor(T.WARN if d.low else T.DIM))
        p.drawText(QRectF(text_x, base.y(), right - text_x, base.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, pct)
        p.setPen(_level_colour(d.level))
        p.drawText(base, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, d.ms)

    def _console_texts(self, p: QPainter, r: QRectF, x: float) -> None:
        """The Console layout's tile: the name with the crown, under it the battery and the profile (or the state of an absent pad)."""
        d = self.data
        big, small = T.ui_font(px(T.CONSOLE.text - 1), QFont.Weight.DemiBold), T.ui_font(px(T.CONSOLE.text - 3))
        left = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        right = r.right() - px(8)
        crown = px(16) if d.master else 0
        name_rect = QRectF(x, r.y() + px(6), right - x - (crown + px(4) if crown else 0), px(24))
        name = f"P{self.slot + 1}" if self.compact else f"P{self.slot + 1} · {d.title}"
        p.setFont(big)
        p.setPen(QColor(T.FG if d.online else T.DIM))
        p.drawText(name_rect, left, QFontMetrics(big).elidedText(name, Qt.TextElideMode.ElideRight, int(name_rect.width())))
        if d.master:
            p.drawPixmap(int(right - crown), int(r.y() + px(10)), pixmap("crown", crown))
        line = QRectF(x, r.y() + px(32), right - x, px(22))
        p.setFont(small)
        fm = QFontMetrics(small)
        if not d.online:
            p.setPen(QColor(T.WARN if d.waiting else T.DIM))
            state = _("brak sygnału") if d.waiting else _("niepodłączony")
            p.drawText(line, left, fm.elidedText(state, Qt.TextElideMode.ElideRight, int(line.width())))
            return
        glyph = QRectF(x, line.center().y() - px(7), px(26), px(13))
        batt.paint_battery(p, glyph, d.pct, batt.level_colour(d.pct, d.low, d.charging), d.charging)
        pct = _("b/d") if d.pct is None else f"{d.pct}%"
        text_x = glyph.right() + px(6)
        p.setFont(small)
        p.setPen(QColor(T.CHARGE if d.charging else T.WARN if d.low else T.DIM))
        p.drawText(QRectF(text_x, line.y(), right - text_x, line.height()), left, pct)
        at = text_x + fm.horizontalAdvance("100%") + px(12)
        if not self.compact and right - at > px(40):
            self._profile_line(p, QRectF(at, line.y(), right - at, line.height()), small)

    def _dot(self, p: QPainter, centre: QPointF) -> None:
        """The status dot of the profile: green = works on the pad, amber (pulsing) = waiting for the sender, grey = offline."""
        state = self.data.src.state
        colour = QColor({rx_profsrc.APPLIED: T.OK, rx_profsrc.WAITING: T.WARN}.get(state, T.TRACK_OFF))
        if state == rx_profsrc.WAITING:
            colour.setAlphaF(0.45 + 0.55 * math.sin(batt.phase() * math.pi))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawEllipse(centre, px(3), px(3))

    def _profile_line(self, p: QPainter, box: QRectF, font: QFont) -> None:
        """The status dot and "<profile> · <how>" (the manual choice in cyan); the how-part goes first when the name is long."""
        d = self.data
        self._dot(p, QPointF(box.x() + px(3), box.center().y()))
        name, how = rx_profsrc.name(d.src), rx_profsrc.how(d.src)
        fm = QFontMetrics(font)
        x = box.x() + px(12)
        room = int(box.right() - x)
        tail = f" · {how}" if how else ""
        tail_w = fm.horizontalAdvance(tail) if tail and fm.horizontalAdvance(name + tail) > room else 0
        y = box.center().y() + (fm.ascent() - fm.descent()) / 2
        p.setFont(font)
        p.setPen(QColor(T.FG if d.online else T.DIM))
        shown = fm.elidedText(name, Qt.TextElideMode.ElideRight, room - tail_w)
        p.drawText(QPointF(x, y), shown)
        if tail and room - tail_w > 0:
            p.setPen(QColor(T.BLUE_HI if d.src.kind == rx_profsrc.PINNED else T.DIM))
            p.drawText(QPointF(x + fm.horizontalAdvance(shown), y), tail)

    @staticmethod
    def _battery_bar(p: QPainter, track: QRectF, d: TileData) -> None:
        """The thin battery bar of a compact tile."""
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.TRACK_OFF))
        p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        if d.pct is not None:
            p.setBrush(batt.level_colour(d.pct, d.low, d.charging))
            fill = QRectF(track.x(), track.y(), track.width() * max(0, min(100, d.pct)) / 100, track.height())
            p.drawRoundedRect(fill, track.height() / 2, track.height() / 2)
            if d.online and charging(d):
                batt.paint_light(p, fill, track.height() / 2)


def charging(d: TileData) -> bool:
    """Whether the battery's light moves: a pad on the cable that is not full yet."""
    return d.charging and d.pct is not None and d.pct < batt.FULL


def animated(d: TileData) -> bool:
    """Whether the tile moves: the charging light, or the pulsing dot of a profile that waits for the sender."""
    return d.online and (charging(d) or d.src.state == rx_profsrc.WAITING)


class PadStrip(QWidget):
    """The row of pad tiles on top: full tiles up to four pads, compact ones above that; too many for the width = it scrolls."""

    def __init__(self, count: int, console: bool = False) -> None:
        """One tile per slot (hidden until the window decides which pads are shown) and a message for no pads.

        ``console`` = the strip of the Console layout: larger type, two lines.
        """
        super().__init__()
        self.console = console
        self.tiles = [PadTile(i, console) for i in range(count)]
        for t in self.tiles:
            t.setParent(self)
            t.hide()
        self.empty = label(_("Brak podłączonych padów"), "dim")
        self.empty.setParent(self)
        self.shown: list[int] = []
        self.offset = 0
        self.setFixedHeight(px((T.CONSOLE if console else T.PC).pad_strip))

    def set_shown(self, slots: list[int]) -> None:
        """Show the tiles of these slots, in slot order."""
        self.shown = slots
        self.offset = 0
        for t in self.tiles:
            t.setVisible(t.slot in slots)
        self.empty.setVisible(not slots)
        self.relayout()

    def tile_width(self) -> int:
        """The width of one tile: wide for few pads, narrower for more, never below the compact minimum."""
        n = max(1, len(self.shown))
        gap = px(T.PC.gap) - px(2)
        fit = (self.width() - gap * (n - 1)) // n
        widest = px(CONSOLE_TILE_W if self.console else TILE_W)
        return max(px(COMPACT_MIN_W), min(widest, fit)) if n > MAX_FULL else min(widest, fit)

    def relayout(self) -> None:
        """Place the visible tiles side by side starting at the scroll offset."""
        w, gap = self.tile_width(), px(T.PC.gap) - px(2)
        total = len(self.shown) * (w + gap) - gap
        self.offset = max(0, min(self.offset, total - self.width())) if total > self.width() else 0
        for k, slot in enumerate(self.shown):
            t = self.tiles[slot]
            t.set_compact(len(self.shown) > MAX_FULL)
            t.setGeometry(k * (w + gap) - self.offset, 0, w, self.height())
        self.empty.setGeometry(px(14), 0, self.width() - px(28), self.height())

    def ensure_visible(self, slot: int) -> None:
        """Scroll so that this slot's tile is inside the strip."""
        if slot not in self.shown:
            return
        w, gap = self.tile_width(), px(T.PC.gap) - px(2)
        left = self.shown.index(slot) * (w + gap)
        if left < self.offset:
            self.offset = left
        elif left + w > self.offset + self.width():
            self.offset = left + w - self.width()
        self.relayout()

    def resizeEvent(self, e: QResizeEvent) -> None:
        """The tiles follow the width."""
        super().resizeEvent(e)
        self.relayout()

    def wheelEvent(self, e: QWheelEvent) -> None:
        """The wheel scrolls a strip that is wider than the window."""
        step = e.angleDelta().y() or e.angleDelta().x()
        self.offset -= step // 2
        self.relayout()
        e.accept()

    def sizeHint(self) -> QSize:
        """The strip is as high as a tile; the width comes from the layout."""
        return QSize(px(TILE_W), px(T.PC.pad_strip))

    def minimumSizeHint(self) -> QSize:
        """A small width: the strip scrolls rather than widening the window."""
        return QSize(px(COMPACT_MIN_W), px(T.PC.pad_strip))


@dataclass(frozen=True, slots=True)
class Chip:
    """One remap shown as a chip: the arrow's colour, the text "✕ ⇄ ○" and the source input (a click selects it)."""

    colour: str
    text: str
    src: str


class RemapChips(QWidget):
    """The remaps of the profile as chips, each with the colour of its arrow on the pad; what does not fit shows as "+N"."""

    picked = Signal(str)

    def __init__(self) -> None:
        """No chips."""
        super().__init__()
        self.chips: tuple[Chip, ...] = ()
        self._boxes: list[tuple[QRectF, str]] = []
        self._more = 0
        self.setMouseTracking(True)

    def set_chips(self, chips: tuple[Chip, ...]) -> None:
        """Replace the chips (nothing happens for the same ones)."""
        if chips != self.chips:
            self.chips = chips
            self._layout()
            self.update()

    def _layout(self) -> None:
        """Chip rectangles from the left, never past the widget; the first one that does not fit becomes "+N" with all after it."""
        font = T.ui_font(px(T.PC.text))
        fm = QFontMetrics(font)
        h, gap = self.height() - px(12), px(8)
        x, boxes, more = 0.0, [], 0
        for i, c in enumerate(self.chips):
            w = fm.horizontalAdvance(c.text) + px(36)
            reserve = fm.horizontalAdvance(f"+{len(self.chips) - i - 1}") + px(28) + gap if i < len(self.chips) - 1 else 0
            if x + w + reserve > self.width():
                more = len(self.chips) - i
                break
            boxes.append((QRectF(x, px(6), w, h), c.src))
            x += w + gap
        self._boxes, self._more = boxes, more
        hidden = self.chips[len(boxes):]
        self.setToolTip("\n".join(c.text for c in hidden))

    def resizeEvent(self, e: QResizeEvent) -> None:
        """More or fewer chips fit."""
        super().resizeEvent(e)
        self._layout()

    def _at(self, x: float, y: float) -> str | None:
        """The source of the chip under a position."""
        return next((src for r, src in self._boxes if r.contains(QPointF(x, y))), None)

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        """A hand over a chip."""
        over = self._at(e.position().x(), e.position().y()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click on a chip selects that input on the pad (as a click on its arrow's end would)."""
        if e.button() == Qt.MouseButton.LeftButton and (src := self._at(e.position().x(), e.position().y())):
            self.picked.emit(src)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The chips: a pill with a colour dot and the text."""
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.setFont(T.ui_font(px(T.PC.text)))
        for (r, _src), c in zip(self._boxes, self.chips, strict=False):
            p.setPen(QColor(T.LINE))
            p.setBrush(QColor(T.CARD))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c.colour))
            p.drawEllipse(QPointF(r.x() + px(15), r.center().y()), px(4), px(4))
            p.setPen(QColor(T.FG))
            p.drawText(QRectF(r.x() + px(25), r.y(), r.width() - px(25), r.height()), Qt.AlignmentFlag.AlignVCenter, c.text)
        if self._more:
            x = self._boxes[-1][0].right() + px(8) if self._boxes else 0.0
            r = QRectF(x, px(6), px(40), self.height() - px(12))
            p.setPen(QColor(T.LINE))
            p.setBrush(QColor(T.CARD))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(QColor(T.DIM))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, f"+{self._more}")
        p.end()


class HomeBar(QWidget):
    """The bar under the stage: the remap chips on the left (they take what is left), the view switch on the right.

    In a narrow stage it takes two rows - the chips on top, the switch under them - so the window need not grow. The row
    count follows the width on every resize (the height changes, the width does not, so there is no feedback).
    """

    def __init__(self, chips: RemapChips, view: QWidget) -> None:
        """Lay the two parts out in one row."""
        super().__init__()
        self._parts = (chips, view)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(px(T.PC.gap))
        self._compact: bool | None = None
        self._arrange(False)

    def _need(self) -> int:
        """The width that one row needs: a few chips and the view switch."""
        _chips, view = self._parts
        return int(px(ONE_ROW_CHIPS_W) + view.sizeHint().width() + px(T.PC.gap))

    def _arrange(self, compact: bool) -> None:
        """Put the parts in one row or in two."""
        if compact == self._compact:
            return
        self._compact = compact
        chips, view = self._parts
        for w in self._parts:
            self._grid.removeWidget(w)
        self._grid.setSpacing(px(T.PC.gap))
        self._grid.setColumnStretch(0, 1)
        if compact:
            self._grid.addWidget(chips, 0, 0)
            self._grid.addWidget(view, 1, 0, Qt.AlignmentFlag.AlignRight)
            self.setFixedHeight(2 * px(T.PC.footer) + px(T.PC.gap))
        else:
            self._grid.addWidget(chips, 0, 0)
            self._grid.addWidget(view, 0, 1)
            self.setFixedHeight(px(T.PC.footer))

    def rescale(self) -> None:
        """Sizes for the current scale (TV mode): the row count is decided anew, the height follows it."""
        self._compact = None
        self._arrange(self.width() < self._need())

    def minimumSizeHint(self) -> QSize:
        """As narrow as the two-row form."""
        _chips, view = self._parts
        return QSize(view.sizeHint().width(), px(T.PC.footer))

    def resizeEvent(self, e: QResizeEvent) -> None:
        """One row while it fits, two rows when it does not."""
        super().resizeEvent(e)
        self._arrange(self.width() < self._need())


class SidePanel(QFrame):
    """The panel on the right: the profile editor or the Test view; closed = no width at all.

    Opening changes the width at once (the pad stage reflows once), then the content slides in over ``SLIDE_MS`` - sliding the
    frame itself would resize the pad drawing and rebuild its arrows on every frame. No slide while the window is hidden or
    not active (``animate`` is asked first).
    """

    closed = Signal()
    placed = Signal()                 # the page, its width or its visibility changed: the host places the panel again

    def __init__(self, animate: Callable[[], bool]) -> None:
        """A closed panel; ``animate`` is a callable that says whether a slide is worth drawing now."""
        super().__init__()
        self.setObjectName("panel")
        self._animate = animate
        self.stack = QStackedWidget()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        head = QHBoxLayout()
        head.setContentsMargins(px(16), px(10), px(10), 0)
        self.title = label("", "h2")
        self.close_btn = button("✕", small=True)
        self.close_btn.setToolTip(_("Zamknij panel"))
        self.close_btn.clicked.connect(self.closed)
        head.addWidget(self.title, 1)
        head.addStretch(0)
        head.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignRight)      # not stretched over the row while the title is hidden
        self.head = QWidget()
        self.head.setLayout(head)
        self.lay.addWidget(self.head)
        self.lay.addWidget(self.stack, 1)
        self.page: int | None = None
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(SLIDE_MS)
        self.slide.setStartValue(0.0)
        self.slide.setEndValue(1.0)
        self.slide.valueChanged.connect(self._slid)
        self.hide()

    def _stop_slide(self) -> None:
        """Stop a running slide and put the content back in its place.

        A slide that is cut short (the panel closed or disabled in the middle of it) would otherwise leave the left margin at
        whatever frame it reached, and the whole content would stay shifted to the right until the next opening.
        """
        self.slide.stop()
        self.lay.setContentsMargins(0, 0, 0, 0)

    def _slid(self, v: float) -> None:
        """One frame of the slide: the panel's content is short on the left and grows into its place (smoothstep)."""
        self.lay.setContentsMargins(px(SLIDE_PX * (1.0 - smooth(v))), 0, 0, 0)

    def show_page(self, index: int, width: int, title: str, closable: bool = True, titled: bool = True) -> None:
        """Open (or switch) to a page of the stack with a panel of ``width``; a page with ``titled`` False has no title bar of its own."""
        opening = self.page is None
        self.page = index
        self.stack.setCurrentIndex(index)
        self.title.setText(title)
        self.title.setVisible(titled)
        self.head.setVisible(titled or closable)             # a page without a title keeps just the close button
        self.close_btn.setVisible(closable)
        self.setFixedWidth(width)
        self.show()
        self.placed.emit()
        if opening and self._animate():
            self.slide.start()
        else:
            self._stop_slide()

    def close_panel(self) -> None:
        """Close the panel at once."""
        self._stop_slide()
        self.page = None
        self.hide()
        self.placed.emit()

    def changeEvent(self, e: QEvent) -> None:
        """Disabled: a running slide stops."""
        super().changeEvent(e)
        if e.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._stop_slide()


class WorkArea(QWidget):
    """The pad stage and the side panel over it: the panel is a fixed-width overlay on the right edge, it never resizes the stage.

    The panel covers the stage only - from under the bar above it to above the bar below it - so both bars stay usable. While the
    stage keeps room for the panel and a usable pad next to it, it keeps a margin the width of the panel (the pad moves aside once,
    when the panel opens - not on every tab change, the panel's width is constant). In a narrower window the panel simply lies over
    the stage; its background is translucent, so the pad stays visible under it. A ``solid`` page (the Test view, where the panel is
    the view) always takes its place in the layout and the full height.
    """

    def __init__(self, panel: SidePanel, pad_min: int) -> None:
        """Host ``panel`` as an overlay; ``pad_min`` = the narrowest stage [px at scale 1] worth keeping next to it."""
        super().__init__()
        self.panel, self.pad_min = panel, pad_min
        self.solid = False
        self.anchors: tuple[QWidget, QWidget] | None = None
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        panel.setParent(self)
        panel.placed.connect(self.place)
        panel.hide()

    def set_anchors(self, above: QWidget, below: QWidget) -> None:
        """The bars the panel stays clear of (they are watched: the panel follows when they move or resize)."""
        self.anchors = (above, below)
        for w in self.anchors:
            w.installEventFilter(self)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """An anchor bar moved or changed its size: place the panel again."""
        if e.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self.place()
        return False

    def place(self) -> None:
        """Put the panel on the right edge and set the stage's margin (once per open / close / resize)."""
        panel = self.panel
        gap = px(T.PC.gap)
        w = 0 if panel.isHidden() else panel.width()       # isHidden: an open panel on a page that is not shown now still counts
        item = self.lay.itemAt(0)
        stage_min = max(px(self.pad_min), item.minimumSize().width() if item is not None else 0)
        reserve = w + gap if w and (self.solid or self.width() - w - gap >= stage_min) else 0
        if self.lay.contentsMargins().right() != reserve:
            self.lay.setContentsMargins(0, 0, reserve, 0)
        top, bottom = 0, self.height()
        if self.anchors is not None and not self.solid:
            above, below = self.anchors
            top = max(0, above.geometry().bottom() + 1 + gap)
            bottom = min(self.height(), below.geometry().top() - gap) if not below.isHidden() else self.height()
        panel.setGeometry(self.width() - w, top, w, max(0, bottom - top))
        panel.raise_()

    def resizeEvent(self, e: QResizeEvent) -> None:
        """The panel follows the edge."""
        super().resizeEvent(e)
        self.place()
