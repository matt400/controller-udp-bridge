"""Receiver: the four pad drawings (DualSense, DualShock 4, Xbox, Switch Pro) - geometry and the static layer.

All pads share one 1000 x 700 space and the canonical (DualSense) input names. Everything that never moves is rendered
once per (pad, size) into an image (static_layer), so a frame costs one blit plus the live parts (rx_qt_padlive).
A photo can replace a drawing: skins/<kind>.png with skins/<kind>.json ({control: [x, y]} in the same space).
"""
from __future__ import annotations

import functools
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QTransform

from rx_qt_tokens import ui_font

SPACE_W, SPACE_H = 1000, 700
DUALSENSE, DS4, XBOX, SWITCH = "dualsense", "ds4", "xbox", "switch"
SKINS: Final = Path(__file__).with_name("skins")
Pt = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Model:
    """One pad family: where every control sits and what it is called on this pad."""

    title: str
    shell: tuple[str, str, str]            # top, middle, bottom colour of the shell
    controls: dict[str, Pt]
    names: dict[str, str]
    face_r: float


def _face(cx: float, cy: float, d: float) -> dict[str, Pt]:
    """Positions of the four face buttons around (cx, cy)."""
    return {"triangle": (cx, cy - d), "circle": (cx + d, cy), "cross": (cx, cy + d), "square": (cx - d, cy)}


def _dpad(cx: float, cy: float, d: float) -> dict[str, Pt]:
    """Positions of the four D-pad directions around (cx, cy)."""
    return {"dpad_up": (cx, cy - d), "dpad_right": (cx + d, cy), "dpad_down": (cx, cy + d), "dpad_left": (cx - d, cy)}


COMMON: Final = {"dpad_up": "D↑", "dpad_down": "D↓", "dpad_left": "D←", "dpad_right": "D→"}
PS_NAMES: Final = {"cross": "✕", "circle": "○", "square": "□", "triangle": "△", "l1": "L1", "r1": "R1", "l2": "L2", "r2": "R2",
                   "l3": "L3", "r3": "R3", "options": "Options", "ps": "PS", **COMMON}

MODELS: Final[dict[str, Model]] = {
    "dualsense": Model(
        "DualSense", ("#414d6e", "#262f47", "#12182a"),
        {**_dpad(262, 258, 36), **_face(738, 258, 52), "l3": (378, 370), "r3": (622, 370), "l1": (268, 128), "r1": (732, 128),
         "l2": (268, 74), "r2": (732, 74), "share": (322, 182), "options": (678, 182), "ps": (500, 366)},
        {**PS_NAMES, "share": "Create"}, 27),
    "ds4": Model(
        "DualShock 4", ("#414d6e", "#262f47", "#12182a"),
        {**_dpad(240, 262, 38), **_face(760, 262, 54), "l3": (380, 372), "r3": (620, 372), "l1": (250, 140), "r1": (750, 140),
         "l2": (250, 86), "r2": (750, 86), "share": (322, 186), "options": (678, 186), "ps": (500, 376)},
        {**PS_NAMES, "share": "Share"}, 28),
    "xbox": Model(
        "Xbox Wireless", ("#414d6e", "#262f47", "#12182a"),
        {**_dpad(372, 378, 36), **_face(724, 264, 52), "l3": (276, 266), "r3": (616, 374), "l1": (284, 142), "r1": (716, 142),
         "l2": (284, 88), "r2": (716, 88), "share": (440, 262), "options": (560, 262), "ps": (500, 190)},
        {"cross": "A", "circle": "B", "square": "X", "triangle": "Y", "l1": "LB", "r1": "RB", "l2": "LT", "r2": "RT", "l3": "LS",
         "r3": "RS", "share": "View", "options": "Menu", "ps": "Guide", **COMMON}, 28),
    "switch": Model(
        "Switch Pro", ("#414d6e", "#262f47", "#12182a"),
        {**_dpad(374, 380, 36), **_face(728, 262, 52), "l3": (272, 264), "r3": (618, 376), "l1": (278, 142), "r1": (722, 142),
         "l2": (278, 90), "r2": (722, 90), "share": (400, 196), "options": (600, 196), "ps": (566, 262)},
        {"cross": "B", "circle": "A", "square": "Y", "triangle": "X", "l1": "L", "r1": "R", "l2": "ZL", "r2": "ZR", "l3": "L-stick",
         "r3": "R-stick", "share": "−", "options": "+", "ps": "Home", **COMMON}, 28),
}


TOUCH_AREA: Final = {DUALSENSE: QRectF(362, 150, 276, 130), DS4: QRectF(354, 150, 292, 148)}


# ------------------------------------------------------------------ helpers
def _mirrored(start: Pt, segs: list[tuple[float, ...]]) -> QPainterPath:
    """A symmetric outline from its left half (cubics running from the top centre to the bottom centre)."""
    path = QPainterPath(QPointF(*start))
    points = [start]
    for c in segs:
        path.cubicTo(*c)
        points.append((c[4], c[5]))
    for i in range(len(segs) - 1, -1, -1):
        c1x, c1y, c2x, c2y = segs[i][:4]
        x, y = points[i]
        path.cubicTo(1000 - c2x, c2y, 1000 - c1x, c1y, 1000 - x, y)
    path.closeSubpath()
    return path


BODIES: Final = {
    "dualsense": _mirrored((500, 142), [(420, 142, 330, 134, 262, 144), (196, 154, 165, 205, 140, 290), (108, 392, 72, 505, 100, 568),
                                        (126, 625, 188, 612, 224, 560), (262, 505, 292, 452, 352, 446),
                                        (400, 442, 450, 444, 500, 444)]),
    "ds4": _mirrored((500, 156), [(430, 156, 360, 154, 330, 156), (300, 140, 190, 140, 166, 182), (130, 245, 78, 440, 86, 530),
                                  (94, 606, 170, 620, 214, 560), (250, 508, 272, 452, 318, 436), (370, 420, 440, 432, 500, 432)]),
    "xbox": _mirrored((500, 150), [(450, 150, 400, 138, 330, 144), (230, 142, 178, 180, 152, 250), (112, 350, 68, 470, 98, 558),
                                   (122, 622, 190, 614, 238, 556), (284, 500, 330, 462, 392, 460), (430, 458, 470, 458, 500, 458)]),
    "switch": _mirrored((500, 154), [(430, 152, 370, 140, 300, 146), (210, 150, 170, 190, 146, 262), (112, 366, 80, 482, 108, 556),
                                     (134, 618, 200, 606, 240, 548), (282, 492, 322, 460, 390, 458), (430, 456, 470, 456, 500, 456)]),
}
DS_CORE: Final = _mirrored((500, 146), [(440, 146, 380, 146, 346, 152), (330, 215, 325, 262, 316, 306), (276, 360, 290, 438, 352, 446),
                                        (400, 442, 450, 444, 500, 444)])
DS_TOUCH: Final = _mirrored((500, 137), [(430, 137, 370, 139, 352, 150), (340, 160, 362, 268, 384, 286), (400, 298, 450, 296, 500, 296)])


def lin(y0: float, y1: float, *colours: str | QColor) -> QLinearGradient:
    """A vertical gradient through the colours, evenly spaced between y0 and y1."""
    g = QLinearGradient(0, y0, 0, y1)
    for i, c in enumerate(colours):
        g.setColorAt(i / max(1, len(colours) - 1), QColor(c))
    return g


def rad(c: QPointF, r: float, inner: str | QColor, outer: str | QColor, focus: Pt = (0, 0)) -> QRadialGradient:
    """A radial gradient from inner to outer, its focal point moved by `focus`."""
    g = QRadialGradient(c, r, c + QPointF(*focus))
    g.setColorAt(0, QColor(inner))
    g.setColorAt(1, QColor(outer))
    return g


def round_path(x: float, y: float, w: float, h: float, r: float) -> QPainterPath:
    """A rounded rectangle as a path."""
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


@functools.cache
def _grain() -> QImage:
    """A tileable speckle that stands in for the matte texture of the plastic."""
    rng = random.Random(7)
    img = QImage(128, 128, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    for _ in range(2600):
        v = rng.choice((0, 255))
        img.setPixelColor(rng.randrange(128), rng.randrange(128), QColor(v, v, v, rng.randrange(10, 38)))
    return img


def _shadow(p: QPainter, path: QPainterPath) -> None:
    """A soft contact shadow: drawn at 1/8 size and scaled up, which blurs it for free."""
    small = QImage(SPACE_W // 8, SPACE_H // 8, QImage.Format.Format_ARGB32_Premultiplied)
    small.fill(0)
    q = QPainter(small)
    q.setRenderHint(QPainter.RenderHint.Antialiasing)
    q.scale(1 / 8, 1 / 8)
    q.fillPath(path.translated(0, 30), QColor(0, 0, 0, 190))
    q.end()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(0, 0, SPACE_W, SPACE_H), small)


def _shell(p: QPainter, path: QPainterPath, colours: tuple[str, str, str]) -> None:
    """Moulded plastic: base gradient, grip shading, top sheen, grain and a rim light."""
    p.fillPath(path, lin(130, 610, *colours))
    p.save()
    p.setClipPath(path)
    for cx in (150, 850):                                            # the grips bulge towards the viewer
        p.fillRect(QRectF(0, 0, 1000, 700), rad(QPointF(cx, 440), 190, QColor(255, 255, 255, 34), QColor(255, 255, 255, 0)))
    for cx in (60, 940):
        p.fillRect(QRectF(0, 0, 1000, 700), rad(QPointF(cx, 560), 240, QColor(0, 0, 0, 110), QColor(0, 0, 0, 0)))
    p.fillRect(QRectF(0, 0, 1000, 700), rad(QPointF(500, 90), 420, QColor(255, 255, 255, 46), QColor(255, 255, 255, 0)))
    p.setOpacity(0.55)
    for x in range(0, 1000, 128):
        for y in range(0, 700, 128):
            p.drawImage(x, y, _grain())
    p.setOpacity(1)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(0, 0, 0, 90), 16))                          # edge roll-off
    p.drawPath(path)
    p.setPen(QPen(QColor(0, 0, 0, 55), 30))
    p.drawPath(path)
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(lin(140, 600, QColor(255, 255, 255, 190), QColor(255, 255, 255, 26)), 2))
    p.drawPath(path)


def _well(p: QPainter, c: QPointF, r: float) -> None:
    """The recess a stick sits in."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(rad(c, r + 7, "#000000", QColor(0, 0, 0, 0)))
    p.drawEllipse(c, r + 7, r + 7)
    p.setBrush(lin(c.y() - r, c.y() + r, "#050507", "#24262d"))
    p.setPen(QPen(lin(c.y() - r, c.y() + r, "#000000", "#676c7a"), 2.5))
    p.drawEllipse(c, r, r)


def _dome(p: QPainter, c: QPointF, r: float, base: str, glassy: bool = True) -> None:
    """A convex round button with its own shadow and specular spot."""
    col = QColor(base)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 90))
    p.drawEllipse(c + QPointF(0, 4), r + 1.5, r + 1.5)
    p.setBrush(rad(c, r * 1.5, col.lighter(145), col.darker(135), (-r * 0.4, -r * 0.5)))
    p.setPen(QPen(lin(c.y() - r, c.y() + r, QColor(255, 255, 255, 150), QColor(0, 0, 0, 170)), 1.6))
    p.drawEllipse(c, r, r)
    if glassy:
        spot = QPointF(c.x() - r * 0.25, c.y() - r * 0.48)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rad(spot, r * 0.55, QColor(255, 255, 255, 95), QColor(255, 255, 255, 0)))
        p.drawEllipse(spot, r * 0.55, r * 0.34)


def label(p: QPainter, c: QPointF, s: str, px: int, colour: str | QColor, bold: bool = True) -> None:
    """Text centred on c."""
    p.setFont(ui_font(px, QFont.Weight.Bold if bold else QFont.Weight.Normal))
    p.setPen(QColor(colour))
    p.drawText(QRectF(c.x() - 80, c.y() - 20, 160, 40), Qt.AlignmentFlag.AlignCenter, s)


def _ps_symbol(p: QPainter, name: str, c: QPointF, colour: str) -> None:
    """The PlayStation face button symbol."""
    p.setPen(QPen(QColor(colour), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    x, y = c.x(), c.y()
    if name == "cross":
        p.drawLine(QPointF(x - 9, y - 9), QPointF(x + 9, y + 9))
        p.drawLine(QPointF(x + 9, y - 9), QPointF(x - 9, y + 9))
    elif name == "circle":
        p.drawEllipse(c, 11, 11)
    elif name == "square":
        p.drawRect(QRectF(x - 10, y - 10, 20, 20))
    else:
        p.drawPolygon(QPolygonF([QPointF(x, y - 12), QPointF(x + 11, y + 8), QPointF(x - 11, y + 8)]))


# ------------------------------------------------------------------ static shell
def _shoulders(p: QPainter, m: Model, dark: bool) -> None:
    """Triggers and bumpers (drawn first: the shell covers their lower part)."""
    for side in ("l", "r"):
        x1, y1 = m.controls[side + "1"]
        x2, y2 = m.controls[side + "2"]
        trig = round_path(x2 - 58, y2 - 34, 116, 80, 34)
        p.fillPath(trig, lin(y2 - 34, y2 + 46, "#454953" if dark else "#3a3d46", "#0c0d10"))
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(trig)
        label(p, QPointF(x2, y2 - 12), m.names[side + "2"], 18, "#c9cddb")
        bumper = round_path(x1 - 68, y1 - 18, 136, 42, 18)
        base = "#333d59"
        p.fillPath(bumper, lin(y1 - 18, y1 + 24, QColor(base).lighter(120), QColor(base).darker(150)))
        p.drawPath(bumper)
        label(p, QPointF(x1, y1 - 1), m.names[side + "1"], 17, "#e6e8ef")


def _dpad_static(p: QPainter, m: Model, key: str) -> None:
    """The D-pad: one cross (Xbox, Switch) or four keys (PlayStation), with direction marks."""
    cx = m.controls["dpad_up"][0]
    cy = m.controls["dpad_left"][1]
    if m.title in ("Xbox Wireless", "Switch Pro"):
        if m.title == "Xbox Wireless":
            _dome(p, QPointF(cx, cy), 62, "#1c1e23", False)
        cross = round_path(cx - 18, cy - 56, 36, 112, 6).united(round_path(cx - 56, cy - 18, 112, 36, 6))
        p.fillPath(cross.translated(0, 4), QColor(0, 0, 0, 110))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.4))
        p.setBrush(lin(cy - 56, cy + 56, "#46537a", "#171e30"))
        p.drawPath(cross)
    else:
        for angle in (0, 90, 180, 270):
            p.save()
            p.translate(cx, cy)
            p.rotate(angle)
            k = QPainterPath(QPointF(-19, -54))
            k.quadTo(-19, -61, -12, -61)
            k.lineTo(12, -61)
            k.quadTo(19, -61, 19, -54)
            k.lineTo(19, -31)
            k.lineTo(0, -12)
            k.lineTo(-19, -31)
            k.closeSubpath()
            p.fillPath(k.translated(0, 3), QColor(0, 0, 0, 80))
            p.setPen(QPen(QColor(0, 0, 0, 110), 1.4))
            p.setBrush(lin(-61, -12, key, QColor(key).darker(125)))
            p.drawPath(k)
            p.restore()
    for name in ("dpad_up", "dpad_right", "dpad_down", "dpad_left"):
        x, y = m.controls[name]
        dx, dy = (x - cx) / 36, (y - cy) / 36
        n = math.hypot(dx, dy)
        dx, dy = dx / n, dy / n
        tip = QPointF(cx + dx * 47, cy + dy * 47)
        base = QPointF(cx + dx * 39, cy + dy * 39)
        side = QPointF(-dy * 6, dx * 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(140, 146, 162, 210))
        p.drawPolygon(QPolygonF([tip, base + side, base - side]))


def _ds_details(p: QPainter, m: Model) -> None:
    """DualSense: centre plate, touchpad, speaker holes, PS, mute and the side buttons."""
    p.fillPath(DS_CORE, lin(146, 446, "#161c2c", "#080b13"))
    p.setPen(QPen(QColor(255, 255, 255, 34), 1.5))
    p.drawPath(DS_CORE)
    p.fillPath(DS_TOUCH.translated(0, 5), QColor(0, 0, 0, 120))
    p.fillPath(DS_TOUCH, lin(137, 298, "#4a5778", "#323c58", "#242c43"))
    p.setPen(QPen(QColor(0, 0, 0, 70), 1.6))
    p.drawPath(DS_TOUCH)
    for row in range(2):
        for col in range(7 - row):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#05060a"))
            p.drawEllipse(QPointF(473 + col * 9 + row * 4.5, 316 + row * 9), 2.6, 2.6)
    _dome(p, QPointF(*m.controls["ps"]), 17, "#2c2f37")
    label(p, QPointF(*m.controls["ps"]), "PS", 13, "#c9cddb")
    p.fillPath(round_path(482, 398, 36, 9, 4.5), QColor("#4b505e"))
    for name in ("share", "options"):
        x, y = m.controls[name]
        p.fillPath(round_path(x - 7, y - 18, 14, 36, 7), lin(y - 18, y + 18, "#65739a", "#252d44"))


def _ds4_details(p: QPainter, m: Model) -> None:
    """DualShock 4: touchpad, side buttons, speaker, PS and the dishes."""
    pad = round_path(354, 150, 292, 148, 14)
    p.fillPath(pad.translated(0, 5), QColor(0, 0, 0, 130))
    p.fillPath(pad, lin(150, 298, "#3b4665", "#1e263b"))
    p.setPen(QPen(QColor(255, 255, 255, 48), 1.5))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(pad)
    for name in ("share", "options"):
        x, y = m.controls[name]
        p.fillPath(round_path(x - 8, y - 20, 16, 38, 8), lin(y - 20, y + 18, "#5a5e69", "#222329"))
        label(p, QPointF(x, y - 34), name.upper(), 10, "#8d93a5")
    for i in range(5):
        p.fillPath(round_path(468, 316 + i * 8, 64, 3.5, 1.7), QColor("#050608"))
    _dome(p, QPointF(*m.controls["ps"]), 17, "#2c2e35")
    label(p, QPointF(*m.controls["ps"]), "PS", 13, "#c9cddb")
    for cx in (240, 760):                                           # shallow dishes around the D-pad and the face buttons
        p.setPen(QPen(lin(180, 344, QColor(0, 0, 0, 150), QColor(255, 255, 255, 50)), 2))
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QPointF(cx, 262), 86, 86)


def _xbox_details(p: QPainter, m: Model) -> None:
    """Xbox: top plate, guide, view / menu and share."""
    top = _mirrored((500, 151), [(450, 151, 400, 140, 336, 146), (360, 190, 400, 208, 440, 214), (460, 218, 480, 218, 500, 218)])
    p.fillPath(top, lin(140, 218, "#0f1422", "#222a41"))
    c = QPointF(*m.controls["ps"])
    _dome(p, c, 27, "#4c8dff")
    p.setPen(QPen(QColor("#ffffff"), 3))
    p.drawEllipse(c, 10, 10)
    for name, icon in (("share", "⧉"), ("options", "≡")):
        pt = QPointF(*m.controls[name])
        _dome(p, pt, 16, "#2a2c33")
        label(p, pt, icon, 17, "#d8dbe4")
    p.fillPath(round_path(482, 308, 36, 18, 9), lin(308, 326, "#4a4e58", "#1a1b20"))


def _switch_details(p: QPainter, m: Model) -> None:
    """Switch Pro: minus / plus, home and capture."""
    for name in ("share", "options"):
        pt = QPointF(*m.controls[name])
        _dome(p, pt, 14, "#202127")
        label(p, pt, m.names[name], 20, "#e6e8ef")
    home = QPointF(*m.controls["ps"])
    _dome(p, home, 17, "#26282e")
    label(p, home, "⌂", 20, "#d8dbe4")
    p.fillPath(round_path(418, 246, 32, 32, 6), lin(246, 278, "#383a42", "#14151a"))
    p.setPen(QPen(QColor("#a8adbd"), 2.5))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(434, 262), 7, 7)


def has_skin(kind: str) -> bool:
    """Whether a photo and its control positions replace this pad's drawing."""
    return (SKINS / f"{kind}.png").is_file() and (SKINS / f"{kind}.json").is_file()


@functools.cache
def load_skins() -> frozenset[str]:
    """Move the controls of every pad that has a photo to the photo's positions; returns those kinds (read once)."""
    found = set()
    for kind, model in MODELS.items():
        if not has_skin(kind):
            continue
        try:
            spots = json.loads((SKINS / f"{kind}.json").read_text(encoding="utf-8"))
            model.controls.update({k: (float(x), float(y)) for k, (x, y) in spots.items() if k in model.controls})
        except (OSError, ValueError, TypeError, AttributeError) as e:
            print(f"Pad skin {kind}: {e}")
            continue
        found.add(kind)
    static_layer.cache_clear()
    return frozenset(found)


@functools.lru_cache(maxsize=16)
def static_layer(kind: str, width: int, height: int) -> QImage:
    """Everything that never moves, rendered once per (pad, size): the per-frame cost is one blit."""
    m = MODELS[kind]
    img = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.setTransform(QTransform().scale(width / SPACE_W, height / SPACE_H))
    if kind in load_skins():            # a photo without readable positions: the drawing, like the live parts on top of it
        p.drawImage(QRectF(0, 0, SPACE_W, SPACE_H), QImage(str(SKINS / f"{kind}.png")))
        p.end()
        return img
    body = BODIES[kind]
    dark = kind != "dualsense"
    _shadow(p, body)
    _shoulders(p, m, dark)
    _shell(p, body, m.shell)
    {"dualsense": _ds_details, "ds4": _ds4_details, "xbox": _xbox_details, "switch": _switch_details}[kind](p, m)
    _dpad_static(p, m, "#2f3852")
    ps_family = kind in ("dualsense", "ds4")
    for name in ("triangle", "circle", "cross", "square"):
        c = QPointF(*m.controls[name])
        _dome(p, c, m.face_r, "#1d2438")
        if ps_family:
            _ps_symbol(p, name, c, {"triangle": "#3fc9a0", "circle": "#f4747f", "cross": "#6f9ff0", "square": "#dc86c8"}[name])
        else:
            colour = {"A": "#8ee04a", "B": "#ff5d5d", "X": "#4aa8ff", "Y": "#ffd23f"}[m.names[name]] if kind == "xbox" else "#eef0f5"
            label(p, c, m.names[name], 28, colour)
    for name in ("l3", "r3"):
        _well(p, QPointF(*m.controls[name]), 61)
    p.end()
    return img
