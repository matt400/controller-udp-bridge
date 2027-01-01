"""Receiver: remap arrows - a ring on the source, a ring on the target and dots flowing from one to the other.

No arrow head: the flow of the dots shows the direction (a swap flows both ways) and a small chip in the middle says
"source -> target". A stick has two independent arrows: its MOVEMENT (a wide ring, warm colours, bowed further out) and its
PRESS (L3 / R3, an ordinary button arrow, blue). An arrow has a still part (the faint track, the rings, the chip), which the
pad view caches as an image, and a moving part (the flow, the breathing source ring, the target's ripple, the flash while the
source is held) drawn on every frame.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen

import rx_qt_tokens as T

PALETTE: Final = (T.CYAN, "#ffa53d", "#b48cff", "#4fe0a0", "#ff7ab6")
MOVE_PALETTE: Final = ("#ffd84a", "#ff8a5c")      # stick movement: warm, so it never reads as the same arrow as the press
RING_BUTTON, RING_MOVE = 31.0, 46.0               # the ring around a button / around a stick moved as a whole
MOVE_LIFT: Final = 84.0                           # a movement arrow bows out this much further than a press arrow
SAMPLES: Final = 48                     # the points of the drawn track (a polyline of the curve, up to the growth)
FLOW_SPEED: Final = 15.0                # the dots' speed in dash units per second (a unit = the pen width)
FADE_S: Final = 0.35                    # a removed arrow fades out this long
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
    kind: str = "button"            # "button" (a button or a stick press) or "move" (the movement of a stick)


def stick_moves(sticks: Mapping[str, Mapping[str, object]]) -> dict[str, str | None]:
    """Where each physical stick's MOVEMENT goes, only for the sticks that do not act as themselves.

    `sticks` is the profile's per-output table (which physical stick feeds the output, "both" = both of them); the result is
    the inverse, per physical stick, as part names: {"left_stick": "right_stick"}, None = the stick drives nothing.
    """
    outs = ("left", "right")
    srcs = {out: sticks.get(out, {}).get("src", out) for out in outs}
    moves: dict[str, str | None] = {}
    for phys in outs:
        target = next((out for out in outs if srcs[out] in (phys, "both")), None)
        if target != phys:
            moves[phys + "_stick"] = None if target is None else target + "_stick"
    return moves


def links(remap: Mapping[str, str | None], moves: Mapping[str, str | None] | None = None) -> tuple[Link, ...]:
    """One link per visible arrow (a swap counts once); colours are stable for a given remap order.

    `moves` are the stick movements (stick_moves): they get their own palette and never merge with a press arrow.
    """
    out: list[Link] = []
    for kind, table, palette in (("button", remap, PALETTE), ("move", moves or {}, MOVE_PALETTE)):
        seen: set[str] = set()
        first = len(out)
        for src, dst in table.items():
            if src in seen:
                continue
            swap = dst is not None and table.get(dst) == src
            if swap and dst is not None:
                seen.add(dst)
            out.append(Link(src, dst, swap, palette[(len(out) - first) % len(palette)], kind))
    return tuple(out)


def involved(link: Link) -> frozenset[str]:
    """The control names a link belongs to (a stick movement also belongs to the stick's press: same spot on the pad)."""
    names = {link.src, link.dst} - {None}
    if link.kind == "move":
        names |= {"l3" if n == "left_stick" else "r3" for n in names}
    return frozenset(n for n in names if n is not None)


def route(a: QPointF, b: QPointF, ring: float = RING_BUTTON, lift: float = 0.0) -> QPainterPath:
    """A curve bowed away from the middle of the pad, so ribbons run around the controls instead of across them.

    The ends stop at the ring of the control; `lift` bows the curve further out (the movement arrow of a stick, so it does not
    lie on the press arrow between the same two spots).
    """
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
    bow = max(88.0, min(190.0, length * 0.34)) + lift
    trim = (ring - 6) / length
    path = QPainterPath(a + d * trim + n * 14)
    path.quadTo(mid + n * bow, b - d * trim + n * 14)
    return path


def _alpha(c: QColor, a: float) -> QColor:
    """The colour with the opacity a (clamped to 0..1)."""
    out = QColor(c)
    out.setAlphaF(max(0.0, min(1.0, a)))
    return out


class Arrow:
    """The geometry of one link, grown to `grow` (0..1); `key` and `label` are set by the pad view."""

    __slots__ = ("a", "b", "colour", "double", "ring", "path", "trail", "grow", "label", "key")

    def __init__(self, a: QPointF, b: QPointF, colour: str, double: bool, grow: float = 1.0, kind: str = "button",
                 label: str = "") -> None:
        """Route the arrow from control a to control b and build its track, drawn from the source up to `grow`."""
        self.a, self.b, self.colour, self.double, self.label = a, b, QColor(colour), double, label
        self.key: tuple[str, str | None] | None = None
        self.ring = RING_MOVE if kind == "move" else RING_BUTTON
        self.grow = max(0.04, min(1.0, grow))
        self.path = route(a, b, self.ring, MOVE_LIFT if kind == "move" else 0.0)
        tip = self.path.percentAtLength(max(1.0, self.path.length()) * self.grow)
        self.trail = QPainterPath(self.path.pointAtPercent(0))
        for i in range(1, SAMPLES + 1):                    # a polyline: Qt has no "path up to a length", and the dashes follow it
            self.trail.lineTo(self.path.pointAtPercent(tip * i / SAMPLES))

    @property
    def arrived(self) -> bool:
        """Whether the track has reached the target (it then gets its ring and ripple)."""
        return self.grow > ARRIVED

    def draw_still(self, p: QPainter, strength: float) -> None:
        """The faint track, the ring on the source, the ring on the target; `strength` dims arrows not in focus."""
        c = self.colour
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(c, 0.22 * strength), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(self.trail)
        p.setPen(QPen(_alpha(c, 0.95 * strength), 2.5))
        p.drawEllipse(self.a, self.ring, self.ring)
        ends = [self.a]
        if self.arrived:
            p.setBrush(_alpha(c, 0.14 * strength))
            p.drawEllipse(self.b, self.ring, self.ring)
            ends = [self.a, self.b] if self.double else [self.a]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_alpha(c, strength))
        for end in ends:
            p.drawEllipse(end, 6, 6)

    def draw_chip(self, p: QPainter, strength: float) -> None:
        """The small label in the middle of the track ("L3 -> R3"), drawn after every moving part: no dot runs over the text."""
        if not self.label or not self.arrived:
            return
        font = QFont(T.FONTS[0])
        font.setPixelSize(22)
        font.setBold(True)
        w = QFontMetricsF(font).horizontalAdvance(self.label) + 24
        mid = self.path.pointAtPercent(0.5)
        box = QRectF(mid.x() - w / 2, mid.y() - 17, w, 34)
        p.setFont(font)
        p.setPen(QPen(_alpha(self.colour, 0.9 * strength), 2))
        p.setBrush(_alpha(QColor(T.BG), 4 * strength))         # opaque also on a dimmed arrow, gone with a fading one
        p.drawRoundedRect(box, 17, 17)
        p.setPen(_alpha(QColor(T.WHITE), strength))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.label)

    def draw_moving(self, p: QPainter, flow: float, t: float, strength: float, live: bool = False) -> None:
        """The flowing dots, the breathing source ring and the ripple on the target; `live` = the source is held right now.

        `flow` is the arrow's own running phase (the pad view advances it faster while the source is held, so a change of
        speed never makes the dots jump), `t` the animation clock.
        """
        c = self.colour
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(_alpha(c.lighter(125), strength), 4, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.RoundCap)
        pen.setDashPattern([0.3, 3.1])                       # in pen widths: a dot, a gap
        for sign in ((-1, 1) if self.double else (-1,)):    # a negative offset slides the dots along the drawing direction
            pen.setDashOffset(sign * flow * FLOW_SPEED)
            p.setPen(pen)
            p.drawPath(self.trail)
        p.setPen(QPen(_alpha(c, 0.35 * strength), 2))
        breath = self.ring + 3 + 2 * math.sin(t * 2.6)
        p.drawEllipse(self.a, breath, breath)
        if not self.arrived:
            return
        f = (t * 0.42) % 1.0
        p.setPen(QPen(_alpha(c, (1 - f) * 0.7 * strength), 2.5))
        for end in ((self.a, self.b) if self.double else (self.b,)):
            p.drawEllipse(end, self.ring + 18 * f, self.ring + 18 * f)
        if live:                                             # the source is held: the target lights up
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_alpha(c, 0.32 * strength))
            p.drawEllipse(self.b, self.ring, self.ring)
