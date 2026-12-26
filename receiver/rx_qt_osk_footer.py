"""Receiver: the on-screen keyboard's footer - what each button does, and which pads drive the keyboard.

The buttons are named as on the first of those pads (rx_pairing.layout): a PlayStation pad gets its icons, other pads
the letters printed on them (the tables of common/pairing.py).
"""
from __future__ import annotations

from typing import Final

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen

import pairing
import rx_events as ev
import rx_pairing
import rx_state as S
from rx_i18n import _
from rx_qt_icons import pixmap
from rx_qt_style import FG, OK

HEIGHT: Final = 92
ICON: Final = 22            # a button icon [logical px]
BATT_UNKNOWN: Final = 255
PILL_GAP: Final = 8
SHORT: Final = 2             # letters of a button name drawn at the full size


def actions(layout: str) -> list[tuple[str, str, str]]:
    """(icon name, printed letter, what it does); a printed letter replaces the PlayStation icon."""
    labels = pairing.SEQ_LABELS.get(layout)        # cross, circle, triangle, square, l1, r1
    _cross, circle, triangle, square, l1, r1 = labels or ("", "", "", "", "", "")
    options = pairing.ARM_LABELS[layout].split(" + ")[1] if labels else ""
    return [("square", square, _("usuń")), ("triangle", triangle, _("spacja")), ("options", options, "Enter"),
            ("circle", circle, _("zamknij")), ("l1", l1, _("wielkie")), ("r1", r1, _("symbole"))]


def triggers(layout: str) -> str:
    """The names of the two triggers on a pad of this layout."""
    return {pairing.XBOX: "LT / RT", pairing.NINTENDO: "ZL / ZR"}.get(layout, "L2 / R2")


def pad_text(i: int) -> str:
    """"Pad 1 · 80%" (the battery only when it is known)."""
    percent = S.batt_info[i][0]
    return ev.pad_name(i) if percent == BATT_UNKNOWN else f"{ev.pad_name(i)} · {percent}%"


def fitting(widths: list[float], room: float, more: float) -> int:
    """How many pills (``widths``, gaps included) fit in ``room``; when not all do, ``more`` stays free for the "+n" after them."""
    if sum(widths) <= room:
        return len(widths)
    n, used = 0, more
    for w in widths:
        if used + w > room:
            break
        n, used = n + 1, used + w
    return n


def paint(p: QPainter, area: QRectF, pads: list[int], base: QFont) -> None:
    """Draw the footer into `area`: a divider, the button row, then the pads on the left and the long-press tip on the right."""
    line = QLinearGradient(area.left(), 0, area.right(), 0)
    for at, alpha in ((0.0, 0), (0.5, 90), (1.0, 0)):
        line.setColorAt(at, QColor(255, 255, 255, alpha))
    p.fillRect(QRectF(area.left(), area.top() + 6, area.width(), 1), line)
    font = QFont(base)
    font.setPixelSize(13)
    font.setWeight(QFont.Weight.DemiBold)
    p.setFont(font)
    metrics = QFontMetricsF(font)
    layout = rx_pairing.layout(pads[0]) if pads else pairing.DUALSENSE
    _buttons(p, QRectF(area.left(), area.top() + 17, area.width(), 30), actions(layout), metrics)
    row = QRectF(area.left(), area.top() + 56, area.width(), 28)
    tip = _("{keys} wpisz z gałki · przytrzymaj: ą ę ś…").format(keys=triggers(layout))
    widths = [38 + metrics.horizontalAdvance(pad_text(i)) + 12 for i in pads]
    more = metrics.horizontalAdvance(f"+{len(pads)}")
    fit = fitting([w + PILL_GAP for w in widths], row.width() - metrics.horizontalAdvance(tip) - PILL_GAP, more)
    x = row.left()
    for i, width in zip(pads[:fit], widths, strict=False):
        text = pad_text(i)
        pill = QRectF(x, row.top(), width, row.height())
        p.setPen(QPen(QColor(62, 207, 142, 150), 1))
        p.setBrush(QColor(62, 207, 142, 34))
        p.drawRoundedRect(pill, 14, 14)
        p.drawPixmap(QRectF(pill.left() + 10, pill.top() + 3, ICON, ICON), pixmap("gamepad", ICON * 2), QRectF(0, 0, ICON * 2, ICON * 2))
        p.setPen(QColor(OK))
        p.drawText(pill.adjusted(38, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, text)
        x = pill.right() + PILL_GAP
    if fit < len(pads):
        p.setPen(QColor(OK))
        p.drawText(QRectF(x, row.top(), more, row.height()), Qt.AlignmentFlag.AlignVCenter, f"+{len(pads) - fit}")
    p.setPen(QColor(FG))
    p.drawText(row, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, tip)


def _buttons(p: QPainter, row: QRectF, items: list[tuple[str, str, str]], metrics: QFontMetricsF) -> None:
    """The button chips, spread evenly across the row."""
    widths = [ICON + 6 + metrics.horizontalAdvance(text) for _icon, _letter, text in items]
    gap = max(4.0, (row.width() - sum(widths)) / (len(items) - 1))
    x, top = row.left(), row.center().y() - ICON / 2
    for (name, letter, text), width in zip(items, widths, strict=True):
        spot = QRectF(x, top, ICON, ICON)
        if letter:
            p.setPen(QPen(QColor(255, 255, 255, 90), 1))
            p.setBrush(QColor(255, 255, 255, 28))
            p.drawRoundedRect(spot, ICON / 2, ICON / 2)
            small = QFont(p.font())
            p.save()
            small.setPixelSize(11 if len(letter) <= SHORT else 8)
            p.setFont(small)
            p.setPen(QColor(FG))
            p.drawText(spot, Qt.AlignmentFlag.AlignCenter, letter)
            p.restore()
        else:
            p.drawPixmap(spot, pixmap(name, ICON * 2), QRectF(0, 0, ICON * 2, ICON * 2))
        p.setPen(QColor(FG))
        p.drawText(QPointF(x + ICON + 6, row.center().y() + (metrics.ascent() - metrics.descent()) / 2), text)
        x += width + gap
