"""Receiver window: the battery glyph shared by the pad tiles, the charging badge on the stage, the sender pill and the Console cards.

``paint_battery`` draws a small battery (a body with a nub, filled to the level). While charging the fill is the charge
colour, a bolt sits in the middle and a soft light runs through the fill from left to right; a full battery that is still
on the cable keeps the bolt but stops the light (nothing is happening any more).

The light needs repaints. ``CLOCK`` is one timer for the whole window: a widget that shows a charging battery calls
``CLOCK.watch(widget, True)`` and gets ``update()`` about 20 times a second - only while it is visible, its window is not
minimised and no game is in the foreground (the window is not worth any CPU then). With nothing charging the timer stops.
"""
from __future__ import annotations

import math
import time
import weakref
from typing import Final

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

import rx_games
import rx_qt_tokens as T
import rx_status as ST
from rx_i18n import _
from rx_qt_style import px

FRAME_MS: Final = 50           # 20 frames a second is smooth enough for a slow light
SWEEP_S: Final = 1.8           # the light crosses the fill in this time
FULL: Final = 100


def phase() -> float:
    """Where the light is now: 0..1 across the fill, the same for every widget (they move in step)."""
    return (time.monotonic() % SWEEP_S) / SWEEP_S


def level_colour(pct: int | None, low: bool, charging: bool) -> QColor:
    """The fill colour: the charge colour while charging, red when low, amber up to BATT_WARN_PCT, green otherwise."""
    if charging:
        return QColor(T.CHARGE)
    if pct is None:
        return QColor(T.DIM)
    return QColor(T.BAD if low else T.WARN if pct <= ST.BATT_WARN_PCT else T.OK)


def _bolt(box: QRectF) -> QPainterPath:
    """A lightning bolt filling ``box`` (a zig-zag of two triangles)."""
    x, y, w, h = box.x(), box.y(), box.width(), box.height()
    path = QPainterPath(QPointF(x + w * 0.62, y))
    for fx, fy in ((0.12, 0.56), (0.47, 0.56), (0.36, 1.0), (0.9, 0.42), (0.54, 0.42)):
        path.lineTo(x + w * fx, y + h * fy)
    path.closeSubpath()
    return path


def paint_battery(p: QPainter, box: QRectF, pct: int | None, colour: QColor, charging: bool) -> None:
    """Draw the battery glyph in ``box`` (about 2:1): outline, nub, the fill by ``pct``, and while charging the bolt and the light.

    ``pct`` None = unknown level: an empty outline. The painter's state is restored afterwards.
    """
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    nub_w = max(2.0, box.height() * 0.16)
    body = QRectF(box.x(), box.y(), box.width() - nub_w - 1, box.height())
    r = body.height() * 0.28
    edge = QColor(colour if charging else T.LINE_HI)
    p.setPen(QPen(edge, max(1.0, body.height() / 9)))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(body, r, r)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(edge)
    nub = QRectF(body.right() + 1, body.center().y() - body.height() * 0.2, nub_w, body.height() * 0.4)
    p.drawRoundedRect(nub, nub_w / 2, nub_w / 2)
    if pct is not None:
        inset = max(1.5, body.height() / 6)
        inner = body.adjusted(inset, inset, -inset, -inset)
        level = max(0, min(FULL, pct))
        fill = QRectF(inner.x(), inner.y(), max(inner.height() * 0.5, inner.width() * level / FULL) if level else 0, inner.height())
        ir = inner.height() * 0.22
        p.setBrush(colour)
        p.drawRoundedRect(fill, ir, ir)
        if charging and level < FULL and fill.width() > 0:
            paint_light(p, fill, ir)
    if charging:
        bolt = QRectF(0, 0, body.height() * 0.62, body.height() * 0.86)
        bolt.moveCenter(body.center())
        p.setPen(QPen(QColor(T.BG), max(1.0, body.height() / 10)))
        p.setBrush(QColor(T.WHITE))
        p.drawPath(_bolt(bolt))
    p.restore()


def paint_light(p: QPainter, fill: QRectF, radius: float) -> None:
    """The soft white band that moves through the charged part, left to right."""
    span = max(fill.width() * 0.45, fill.height() * 2)
    centre = fill.x() - span / 2 + (fill.width() + span) * phase()
    g = QLinearGradient(centre - span / 2, 0, centre + span / 2, 0)
    clear = QColor(255, 255, 255, 0)
    g.setColorAt(0.0, clear)
    g.setColorAt(0.5, QColor(255, 255, 255, 150))
    g.setColorAt(1.0, clear)
    clip = QPainterPath()
    clip.addRoundedRect(fill, radius, radius)
    p.save()
    p.setClipPath(clip)
    p.fillRect(fill, g)
    p.restore()


def glow(p: QPainter, box: QRectF, colour: QColor) -> None:
    """A breathing halo behind a charging badge (its strength follows the light's phase, softly)."""
    a = 0.5 + 0.5 * math.sin(2 * math.pi * phase())
    c = QColor(colour)
    for k, alpha in ((3.0, 18), (1.5, 30)):
        c.setAlpha(round(alpha * (0.6 + 0.4 * a)))
        p.setPen(QPen(c, k * 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)


class ChargeClock(QObject):
    """One repaint timer for every widget that shows a charging battery (see the module docstring)."""

    def __init__(self) -> None:
        """No widgets, the timer stopped."""
        super().__init__()
        self._widgets: weakref.WeakSet[QWidget] = weakref.WeakSet()
        self._timer: QTimer | None = None

    def watch(self, w: QWidget, on: bool) -> None:
        """Start (``on``) or stop repainting ``w``; the timer runs only while some widget is watched."""
        if on:
            self._widgets.add(w)
        else:
            self._widgets.discard(w)
        if self._timer is None:
            if not on:
                return
            self._timer = QTimer()
            self._timer.setInterval(FRAME_MS)
            self._timer.timeout.connect(self._tick)
        if self._widgets and not self._timer.isActive():
            self._timer.start()
        elif not self._widgets:
            self._timer.stop()

    def active(self) -> bool:
        """Whether the timer is running."""
        return self._timer is not None and self._timer.isActive()

    def _tick(self) -> None:
        """Repaint the watched widgets that are on screen (none while a game is in front)."""
        if rx_games.in_game():
            return
        for w in list(self._widgets):
            try:
                if w.isVisible() and not w.window().isMinimized():
                    w.update()
            except RuntimeError:             # the widget's window was destroyed (a test, a rebuilt window): stop watching it
                self._widgets.discard(w)
        if not self._widgets and self._timer is not None:
            self._timer.stop()


CLOCK = ChargeClock()


class ChargeBadge(QWidget):
    """The plate on the pad stage while the shown pad is on the cable: a battery with the running light and "Charging · 78%".

    Hidden when the pad is not charging. A full pad still on the cable says "Charged" and stops moving.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """A hidden badge; ``set_state`` shows it."""
        super().__init__(parent)
        self.state: tuple[int | None, bool] = (None, False)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def text(self) -> str:
        """What the badge says now."""
        pct, _charging = self.state
        if pct is not None and pct >= FULL:
            return _("Naładowany")
        return _("Ładuje się") + (f"  ·  {pct}%" if pct is not None else "")

    def set_state(self, pct: int | None, charging: bool) -> None:
        """Show the badge for a charging pad (``pct`` None = level unknown), hide it otherwise; repaints only on a change."""
        if (pct, charging) == self.state:
            return
        self.state = (pct, charging)
        self.setVisible(charging)
        CLOCK.watch(self, charging and (pct is None or pct < FULL))
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        """Room for the halo, the battery and the text."""
        fm = QFontMetrics(T.ui_font(px(13), QFont.Weight.DemiBold))
        return QSize(px(14 + 30 + 10 + 16) + fm.horizontalAdvance(self.text()) + px(8), px(34) + px(8))

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The halo, the tinted pill, the battery glyph and the text."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(px(4), px(4), -px(4), -px(4))
        c = QColor(T.CHARGE)
        moving = self.state[1] and (self.state[0] is None or self.state[0] < FULL)
        if moving:
            glow(p, box, c)
        tint = QColor(c)
        tint.setAlpha(34)
        p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 150), 1))
        p.setBrush(tint)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        glyph = QRectF(box.x() + px(14), box.center().y() - px(7.5), px(30), px(15))
        paint_battery(p, glyph, self.state[0], c, True)
        p.setFont(T.ui_font(px(13), QFont.Weight.DemiBold))
        p.setPen(QColor(T.FG))
        p.drawText(QRectF(glyph.right() + px(10), box.y(), box.right() - glyph.right() - px(10), box.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()
