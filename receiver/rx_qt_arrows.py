"""Receiver: remap arrows - tapered glowing ribbons with light running from the source to the target.

A swap (a -> b and b -> a) is one double-headed ribbon. An arrow has a still part (rings, shadow, glow, ribbon),
which the pad view caches as an image, and a moving part (comets, the target's ripple) drawn on every frame.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

PALETTE: Final = ("#35d6ff", "#ffa53d", "#b48cff", "#4fe0a0", "#ff7ab6")
SAMPLES: Final = 36
HEAD_PX: Final = 46                     # the length of an arrow head along the path
CHEVRON_GAP: Final = 80                 # the distance between the direction chevrons on the shaft
NEIGHBOURS: Final = 150                 # closer ends loop out around both buttons
ARRIVED: Final = 0.95                   # grown this far, the target gets its ring and ripple
_CENTRE: Final = QPointF(500, 330)      # the middle of the pad: ribbons bow away from it


@dataclass(frozen=True, slots=True)
class Link:
    """One remap to show: dst None = the source is disabled (no arrow)."""

    src: str
    dst: str | None
    swap: bool
    colour: str


def links(remap: Mapping[str, str | None]) -> tuple[Link, ...]:
    """One link per visible arrow (a swap counts once); colours are stable for a given remap order."""
    out: list[Link] = []
    seen: set[str] = set()
    for src, dst in remap.items():
        if src in seen:
            continue
        swap = dst is not None and remap.get(dst) == src
        if swap and dst is not None:
            seen.add(dst)
        out.append(Link(src, dst, swap, PALETTE[len(out) % len(PALETTE)]))
    return tuple(out)


def route(a: QPointF, b: QPointF) -> QPainterPath:
    """A curve bowed away from the middle of the pad, so ribbons run around the controls instead of across them."""
    d = b - a
    length = max(1.0, math.hypot(d.x(), d.y()))
    n = QPointF(d.y() / length, -d.x() / length)
    mid = (a + b) / 2
    out = mid - _CENTRE
    if n.x() * out.x() + n.y() * out.y() < 0:
        n = -n
    if length < NEIGHBOURS:                    # neighbours: loop out around both buttons so the arrow stays readable
        path = QPainterPath(a + n * 34)
        path.cubicTo(a + n * 118 - d * 0.22, b + n * 118 + d * 0.22, b + n * 34)
        return path
    bow = max(88.0, min(190.0, length * 0.34))
    trim = 25 / length
    path = QPainterPath(a + d * trim + n * 14)
    path.quadTo(mid + n * bow, b - d * trim + n * 14)
    return path


def _alpha(c: QColor, a: float) -> QColor:
    """The colour with the opacity a (clamped to 0..1)."""
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, a)))
    return out


def _normal(path: QPainterPath, pct: float) -> tuple[QPointF, QPointF]:
    """(point, unit normal) at a fraction of the path."""
    p0 = path.pointAtPercent(max(0.0, pct - 0.01))
    p1 = path.pointAtPercent(min(1.0, pct + 0.01))
    d = p1 - p0
    length = max(0.001, math.hypot(d.x(), d.y()))
    return path.pointAtPercent(pct), QPointF(-d.y() / length, d.x() / length)


def _ribbon(path: QPainterPath, start: float, end: float, double: bool) -> QPainterPath:
    """The shaft: thin at the source and wide at the target, or thin in the middle of a swap."""
    w0, w1 = (20, 12) if double else (8, 26)
    left: list[QPointF] = []
    right: list[QPointF] = []
    for i in range(SAMPLES + 1):
        f = i / SAMPLES
        pt, n = _normal(path, start + (end - start) * f)
        w = (w0 + (w1 - w0) * (abs(f - 0.5) * 2 if double else f)) / 2
        left.append(pt + n * w)
        right.append(pt - n * w)
    shape = QPainterPath(left[0])
    for pt in left[1:] + right[::-1]:
        shape.lineTo(pt)
    shape.closeSubpath()
    return shape


def _head(path: QPainterPath, tip_pct: float, base_pct: float) -> QPainterPath:
    """The arrow head with its tip at tip_pct of the path."""
    tip = path.pointAtPercent(tip_pct)
    base, n = _normal(path, base_pct)
    d = tip - base
    shape = QPainterPath(tip)
    shape.quadTo(tip - d * 0.55 + n * 15, base + n * 30 - d * 0.18)
    shape.quadTo(base + d * 0.16, base - n * 30 - d * 0.18)
    shape.quadTo(tip - d * 0.55 - n * 15, tip)
    return shape


class Arrow:
    """The geometry of one link, grown to `grow` (0..1)."""

    __slots__ = ("a", "b", "colour", "double", "path", "shaft", "heads", "start", "end", "grow")

    def __init__(self, a: QPointF, b: QPointF, colour: str, double: bool, grow: float = 1.0) -> None:
        """Route the arrow from control a to control b and build its shapes."""
        self.a, self.b, self.colour, self.double = a, b, QColor(colour), double
        self.grow = max(0.04, min(1.0, grow))
        self.path = route(a, b)
        length = max(1.0, self.path.length())
        head = min(0.3, HEAD_PX / length)
        tip = self.path.percentAtLength(length * self.grow)
        self.start = head * 0.8 if double else 0.0
        self.end = max(0.001, tip - head * 0.8)
        self.shaft = _ribbon(self.path, self.start, max(self.start + 0.001, self.end), double)
        self.heads = [_head(self.path, tip, max(0.0, tip - head))]
        if double:
            self.heads.append(_head(self.path, 0.0, head))

    def draw_still(self, p: QPainter, strength: float) -> None:
        """Rings on both ends, then the ribbon with its shadow and glow; `strength` dims the arrows not in focus."""
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(self.colour, 0.95 * strength), 3))
        p.drawEllipse(self.a, 31, 31)
        if self.grow > ARRIVED:
            p.drawEllipse(self.b, 31, 31)
        shapes = [self.shaft, *self.heads]
        for s in shapes:                                                   # the shadow lifts the arrow off the shell
            p.fillPath(s.translated(0, 7), QColor(0, 0, 0, int(85 * strength)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for width, a in ((30, 0.10), (16, 0.22), (7, 0.7)):
            p.setPen(QPen(_alpha(self.colour, a * strength), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            for s in shapes:
                p.drawPath(s)
        g = QLinearGradient(self.path.pointAtPercent(0), self.path.pointAtPercent(1))
        g.setColorAt(0, _alpha(self.colour.lighter(135) if self.double else self.colour.darker(125), strength))
        g.setColorAt(0.5, _alpha(self.colour, strength))
        g.setColorAt(1, _alpha(self.colour.lighter(135), strength))
        for s in shapes:
            p.fillPath(s, g)
        self._chevrons(p, strength)

    def _chevrons(self, p: QPainter, strength: float) -> None:
        """Small white chevrons along the shaft: they show the direction (a swap points both ways, so it gets none)."""
        if self.double:
            return
        count = max(2, int(self.path.length() / CHEVRON_GAP))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, int(235 * strength)), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        for i in range(1, count + 1):
            f = self.start + (self.end - self.start) * i / (count + 1)
            pt, n = _normal(self.path, f)
            ahead = self.path.pointAtPercent(min(1.0, f + 0.01)) - pt
            ln = max(0.01, math.hypot(ahead.x(), ahead.y()))
            d = QPointF(ahead.x() / ln, ahead.y() / ln)
            chevron = QPainterPath(pt - d * 7 + n * 8)
            chevron.lineTo(pt + d * 5)
            chevron.lineTo(pt - d * 7 - n * 8)
            p.drawPath(chevron)

    def draw_moving(self, p: QPainter, t: float, strength: float) -> None:
        """The ripple at the target(s) and the comets running along the ribbon at time t."""
        f = (t * 0.8) % 1.0
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(self.colour, (1 - f) * 0.8 * strength), 3))
        if self.grow > ARRIVED:
            for c in ((self.a, self.b) if self.double else (self.b,)):
                p.drawEllipse(c, 31 + 20 * f, 31 + 20 * f)
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(3):                                                 # comets: a head dot with a fading tail
            phase = (t * 0.55 + k / 3) % 1.0
            for back in ((False, True) if self.double else (False,)):
                self._comet(p, phase, back, strength)

    def _comet(self, p: QPainter, phase: float, back: bool, strength: float) -> None:
        """One comet at `phase` of the shaft, running backwards for the second direction of a swap."""
        for j in range(8):
            f = phase - j * 0.016
            if not 0 <= f <= 1:
                continue
            pos = self.start + (self.end - self.start) * ((1 - f) if back else f)
            p.setBrush(QColor(255, 255, 255, int(235 * (1 - j / 8) * math.sin(math.pi * f) * strength)))
            r = 5.2 * (1 - j / 11)
            p.drawEllipse(self.path.pointAtPercent(pos), r, r)
