"""Receiver window: the editor's section rail - the sections of the profile editor as a vertical list with a count of changes.

It replaces the row of tab pills: the rail lies left of the page stack (``QTabWidget`` with its own bar hidden) and drives it, so
a section's name and the number of changes made in it stay visible whatever page is open. The highlight slides to the chosen
section (it jumps when the window may not animate). Up / Down (and Tab) walk it, like the pad's d-pad does in TV mode.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Final

from PySide6.QtCore import QEasingCurve, QEvent, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

import rx_qt_tokens as T
from rx_qt_style import px

RAIL_W: Final = 104           # the rail's width [px at scale 1]
ROW_H: Final = 34
SLIDE_MS: Final = 160


class SectionRail(QWidget):
    """A vertical list of section names; ``picked`` carries the index of the one that was chosen."""

    picked = Signal(int)

    def __init__(self, names: list[str], can_animate: Callable[[], bool], count_tip: str = "") -> None:
        """One row per name; the first section is chosen. ``count_tip`` ("... {n}") explains a badge in the row's tooltip."""
        super().__init__()
        self.names = names
        self.count_tip = count_tip
        self.counts = [0] * len(names)
        self.current = 0
        self.hover = -1
        self.can_animate = can_animate
        self.at = 0.0                       # the highlight's row (fractional while it slides)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(SLIDE_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._slid)
        self.rescale()
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMouseTracking(True)

    def sizeHint(self) -> QSize:
        """As high as its rows."""
        return QSize(px(RAIL_W), len(self.names) * px(ROW_H))

    def rescale(self) -> None:
        """The width for the current scale (TV mode); the rows are painted at the scale of the moment."""
        self.setFixedWidth(px(RAIL_W))
        self.updateGeometry()

    def set_counts(self, counts: list[int]) -> None:
        """The number of changes per section (0 = no badge); repaints only when it changed."""
        if counts != self.counts:
            self.counts = counts
            self.update()

    def set_current(self, index: int) -> None:
        """Choose a section from outside (the page stack changed); the highlight slides there."""
        if index == self.current or not 0 <= index < len(self.names):
            return
        self.current = index
        if self.isVisible() and self.can_animate():
            self.anim.stop()
            self.anim.setStartValue(self.at)
            self.anim.setEndValue(float(index))
            self.anim.start()
        else:
            self.at = float(index)
            self.update()

    def _slid(self, v: object) -> None:
        """One animation step."""
        self.at = float(v)       # type: ignore[arg-type]
        self.update()

    def _row_at(self, y: float) -> int:
        """The row under a vertical position, -1 for none."""
        i = int(y // px(ROW_H))
        return i if 0 <= i < len(self.names) else -1

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        """Hover highlight."""
        i = self._row_at(e.position().y())
        if i != self.hover:
            self.hover = i
            self.setToolTip(self.count_tip.format(n=self.counts[i]) if i >= 0 and self.counts[i] and self.count_tip else "")
            self.update()

    def leaveEvent(self, _e: QEvent) -> None:
        """No hover."""
        if self.hover != -1:
            self.hover = -1
            self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click chooses a section."""
        if e.button() == Qt.MouseButton.LeftButton and (i := self._row_at(e.position().y())) >= 0:
            self.picked.emit(i)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Up / Down choose the previous / next section."""
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(Qt.Key(e.key()))
        if step is None:
            super().keyPressEvent(e)
        elif 0 <= self.current + step < len(self.names):
            self.picked.emit(self.current + step)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The sliding highlight with its accent bar, the names, the count badges."""
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        h, w = px(ROW_H), self.width() - px(6)
        top = QRectF(0, self.at * h, w, h).adjusted(0, px(2), 0, -px(2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.ROW))
        p.drawRoundedRect(top, px(T.PC.r_ctl), px(T.PC.r_ctl))
        p.setBrush(QColor(T.BLUE_HI))
        p.drawRoundedRect(QRectF(top.x(), top.y() + px(7), px(3), top.height() - px(14)), px(1.5), px(1.5))
        font, small = T.ui_font(px(13)), T.ui_font(px(11), QFont.Weight.DemiBold)
        for i, name in enumerate(self.names):
            row = QRectF(0, i * h, w, h)
            on = i == self.current
            focus = self.hasFocus() and on
            p.setFont(font)
            p.setPen(QColor(T.FG if on or i == self.hover else T.DIM))
            badge = px(26) if self.counts[i] else 0
            text_w = int(w - px(16) - badge)
            p.drawText(QRectF(px(12), row.y(), text_w, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       QFontMetrics(font).elidedText(name, Qt.TextElideMode.ElideRight, text_w))
            if badge:
                b = QRectF(w - badge, row.center().y() - px(8), badge - px(6), px(16))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(T.BLUE_HI))
                p.drawRoundedRect(b, px(8), px(8))
                p.setFont(small)
                p.setPen(QColor(T.BG))
                p.drawText(b, Qt.AlignmentFlag.AlignCenter, str(self.counts[i]))
            if focus:
                p.setPen(QColor(T.WHITE))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(row.adjusted(1, px(2), -1, -px(2)), px(T.PC.r_ctl), px(T.PC.r_ctl))
        p.end()
