"""Receiver window: the update on the Console layout - a full-screen card over the shell (ring with the percent, the stages, the outcome).

``rx_cupdate.UpdateView`` is the state, ``UpdateCard`` only paints it. The pad cannot be used for anything else while the card is up;
circle cancels the wait for the sender (the only stage that can be stopped) or closes the card once the run has ended.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

import rx_cupdate as U
import rx_qt_tokens as T
from rx_i18n import _
from rx_qt_style import px

K = T.CONSOLE
RING_PX = 150           # the diameter of the ring [px at scale 1]
ROW_PX = 46             # a stage row


class UpdateCard(QWidget):
    """The card; ``act`` is emitted by a click or circle (cancel the wait, or close the finished card)."""

    act = Signal()

    def __init__(self, parent: QWidget) -> None:
        """Hidden until an update runs."""
        super().__init__(parent)
        self.view = U.UpdateView()
        self.hide()

    def show_view(self, v: U.UpdateView) -> None:
        """Take the state of the run and repaint (the card shows and hides with ``v.active``)."""
        self.view = v
        if v.active:
            self.show()
            self.raise_()
            self.update()
        else:
            self.hide()

    def mousePressEvent(self, _e: QMouseEvent) -> None:
        """A click is the circle button."""
        self.act.emit()

    def hint(self) -> str:
        """The line under the stages."""
        v = self.view
        if v.ended:
            return _("○ Zamknij") if not v.restarting else _("Receiver uruchomi się ponownie sam")
        if v.can_cancel:
            return _("○ Przerwij czekanie na nadajnik")
        return _("Tego etapu nie można przerwać")

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The backdrop, the ring with the percent, the title, the stages and the hint."""
        v = self.view
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(T.BG))
        tone = T.BAD if v.failed else T.OK if v.ended else T.CYAN
        cx = self.width() / 2
        top = self.height() * 0.1
        ring = QRectF(cx - px(RING_PX) / 2, top, px(RING_PX), px(RING_PX))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(T.TRACK_OFF), px(14)))
        p.drawEllipse(ring.adjusted(px(7), px(7), -px(7), -px(7)))
        pen = QPen(QColor(tone), px(14))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(ring.adjusted(px(7), px(7), -px(7), -px(7)), 90 * 16, -round(360 * 16 * v.pct / 100))
        self._line(p, ring, "✕" if v.failed else f"{v.pct}%", K.text + 14, tone, True)
        title = _("Aktualizacja nie powiodła się") if v.failed else _("Zaktualizowano") if v.ended and v.restarting else (
            _("Aktualizacja") if not v.ended else _("Aktualizacja zakończona"))
        y = ring.bottom() + px(18)
        self._line(p, QRectF(0, y, self.width(), px(44)), title, K.text + 8, T.FG, True)
        sub = f"{v.old} → {v.new}" if v.old and v.new else v.text if v.ended else ""
        self._line(p, QRectF(px(60), y + px(46), self.width() - px(120), px(40)), sub, K.text - 2, T.DIM, False)
        names = U.stage_names()
        y += px(100)
        w = min(px(560), self.width() - px(120))
        for i, name in enumerate(names):
            self._stage(p, QRectF(cx - w / 2, y + i * px(ROW_PX), w, px(ROW_PX - 6)), i, name)
        self._line(p, QRectF(0, y + len(names) * px(ROW_PX) + px(14), self.width(), px(40)), self.hint(), K.text,
                   T.FG if v.can_cancel or (v.ended and not v.restarting) else T.DIM, False)

    def _stage(self, p: QPainter, r: QRectF, i: int, name: str) -> None:
        """One stage row: done (green tick), running (cyan dot, a countdown at the sender), waiting (hollow dot) or failed."""
        v, now = self.view, self.view.stage
        failed = v.failed and i == now
        done = i < now or (v.ended and not v.failed)
        mark, col = ("✓", T.OK) if done else ("✕", T.BAD) if failed else ("●", T.CYAN) if i == now else ("○", T.DIM)
        p.setBrush(QColor(T.ROW) if i == now and not v.ended else Qt.BrushStyle.NoBrush)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, px(K.r_row), px(K.r_row))
        self._line(p, QRectF(r.left() + px(16), r.top(), px(30), r.height()), mark, K.text, col, True)
        self._line(p, QRectF(r.left() + px(54), r.top(), r.width() - px(180), r.height()), name, K.text - 1,
                   T.FG if done or i == now else T.DIM, i == now and not v.ended, Qt.AlignmentFlag.AlignLeft)
        if i == U.SENDER and v.left is not None and not v.ended:
            self._line(p, QRectF(r.right() - px(130), r.top(), px(114), r.height()), f"{v.left} s", K.text - 1, T.CYAN, True,
                       Qt.AlignmentFlag.AlignRight)

    @staticmethod
    def _line(p: QPainter, r: QRectF, s: str, size: float, colour: str, bold: bool,
              align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignHCenter) -> None:
        """One line of text vertically centred in r."""
        p.setFont(T.ui_font(px(size), QFont.Weight.Bold if bold else QFont.Weight.Normal))
        p.setPen(QColor(colour))
        p.drawText(r, int(align | Qt.AlignmentFlag.AlignVCenter), s)
