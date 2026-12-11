"""Receiver: the moving parts of a pad drawing - light bar, stick knobs, trigger travel, pressed controls.

Drawn over rx_qt_padart.static_layer in the same 1000 x 700 space, on every frame.
"""
from __future__ import annotations

import functools
import math
from collections.abc import Set
from typing import Final

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

import rx_qt_padart as A
import rx_qt_tokens as T

ACCENT: Final = QColor(T.CYAN)
GLOW: Final = ((20, 24), (11, 60), (4, 255))     # light bar strokes: (width, alpha), from the halo to the core
STICK_TRAVEL: Final = 17                         # how far the knob moves at full deflection
TRIG_VISIBLE: Final = 0.02                       # a trigger deflection below 2 % is not drawn
_KNURLS: Final = tuple((math.cos(n * math.tau / 48), math.sin(n * math.tau / 48)) for n in range(48))


@functools.cache
def _light_paths(kind: str) -> tuple[QPainterPath, ...]:
    """Where the light bar glows: both sides of the DualSense touchpad, above the DualShock 4 one."""
    out: list[QPainterPath] = []
    if kind == A.DUALSENSE:
        for s in (-1, 1):
            side = QPainterPath(QPointF(500 + s * 150, 156))
            side.cubicTo(500 + s * 158, 170, 500 + s * 134, 268, 500 + s * 118, 286)
            out.append(side)
    elif kind == A.DS4:
        bar = QPainterPath(QPointF(430, 151))
        bar.lineTo(570, 151)
        out.append(bar)
    return tuple(out)


def _lightbar(p: QPainter, kind: str, t: float) -> None:
    """The pulsing light bar."""
    pulse = 0.78 + 0.22 * math.sin(t * 2.0)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for width, alpha in GLOW:
        p.setPen(QPen(QColor(70, 150, 255, int(alpha * pulse)), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for path in _light_paths(kind):
            p.drawPath(path)


def _knob(p: QPainter, k: QPointF, pressed: bool) -> None:
    """One stick knob at k: shadow, rim with knurls and the dished cap."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(A.rad(k + QPointF(0, 9), 54, QColor(0, 0, 0, 170), QColor(0, 0, 0, 0)))
    p.drawEllipse(k + QPointF(0, 9), 54, 54)
    p.setBrush(A.rad(k, 62, "#5a5e69", "#121318", (-16, -20)))
    p.setPen(QPen(ACCENT if pressed else QColor("#80869a"), 4 if pressed else 1.8))
    p.drawEllipse(k, 45, 45)
    p.setPen(QPen(QColor(255, 255, 255, 38), 1.4))
    for cx, cy in _KNURLS:
        p.drawLine(k + QPointF(cx * 36, cy * 36), k + QPointF(cx * 42, cy * 42))
    p.setBrush(A.rad(k, 40, "#3a3d47", "#121318", (9, 13)))
    p.setPen(QPen(QColor("#07080a"), 2.5))
    p.drawEllipse(k, 31, 31)


def draw(p: QPainter, kind: str, pressed: Set[str], sticks: tuple[float, float, float, float],
         triggers: tuple[float, float], t: float) -> None:
    """Paint the live state: sticks are -1..1 (lx, ly, rx, ry), triggers 0..1, `t` drives the light bar pulse.

    A photo skin has its own sticks and light bar, so only the trigger travel and pressed controls are drawn on it.
    """
    m = A.MODELS[kind]
    skin = kind in A.load_skins()
    if not skin:
        _lightbar(p, kind, t)
        for i, name in enumerate(("l3", "r3")):
            c = QPointF(*m.controls[name])
            _knob(p, c + QPointF(sticks[2 * i] * STICK_TRAVEL, sticks[2 * i + 1] * STICK_TRAVEL), name in pressed)
    for name, v in zip(("l2", "r2"), triggers, strict=True):
        if v > TRIG_VISIBLE:
            x, y = m.controls[name]
            p.save()
            p.setClipRect(QRectF(x - 58, y + 14 - 48 * v, 116, 48 * v))
            p.fillPath(A.round_path(x - 58, y - 34, 116, 80, 34), QColor(53, 214, 255, 150))
            p.restore()
    for name in pressed:
        if name in m.controls and (skin or name not in ("l3", "r3")):
            c = QPointF(*m.controls[name])
            p.setPen(QPen(ACCENT, 3))
            p.setBrush(A.rad(c, 36, QColor(53, 214, 255, 210), QColor(53, 214, 255, 30)))
            p.drawEllipse(c, 25, 25)
