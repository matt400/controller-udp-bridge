"""Receiver window: pairing with the sender (and a calibration, rx_qt_ccal) on the Console layout - a full-screen card over the shell.

The pairing itself is ``rx_pairing`` (the settings window's Security tab starts it; its rows are on the Console layout's Settings
tab too). While it runs the pads' output is blocked and the pad does not navigate (the buttons are the answer to the sender's
sequence), so the card is the only thing worth showing: what to do now (Create + Options, the sequence, the receiver's challenge),
the buttons of the sequence as big pills with the pressed ones dimmed, and the sender's address. The pad cannot cancel (its
buttons are the input), so the mouse or Escape does; the session also ends by itself on a timeout. ``describe`` is the pure part
(texts and steps for a state), ``PairCard`` only paints it.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

import rx_pairing
import rx_qt_tokens as T
from rx_i18n import _
from rx_qt_console_safety import PAIR_ICONS, SafetyTabs
from rx_qt_style import px

K = T.CONSOLE
STEP_PX, GAP_PX = 104, 22          # a sequence pill and the gap between pills [px at scale 1]
DIM_ALPHA = 255                   # the backdrop hides the shell completely (the pad drawing would show through anything softer)


@dataclass(frozen=True, slots=True)
class Screen:
    """What the card shows: a title, the message (with its level), the sequence pills (label, pressed) and the cancel hint."""

    title: str
    text: str
    level: str
    steps: tuple[tuple[str, bool], ...]
    progress: float | None = None      # a progress bar under the text (calibrations), 0..1


def step_label(bit: int, layout: str, names: dict[str, str]) -> str:
    """The label of one sequence button: the pad kind's own label (Xbox A / B...), else the PlayStation name the pad's drawing uses."""
    return rx_pairing.seq_label(layout, bit) or names.get(PAIR_ICONS[bit], PAIR_ICONS[bit])


def message(st: rx_pairing.Status) -> tuple[str, str]:
    """The text and level of a session state - the same words as the settings window's Security tab."""
    return SafetyTabs._pair_message(st, None)


def describe(st: rx_pairing.Status, layouts: tuple[str, ...], names: dict[str, str]) -> Screen:
    """The card for a session state; ``names`` = the glyph names of the active pad type (rx_qt_cshell.glyphs)."""
    text, level = message(st)
    shows = st.phase in (rx_pairing.ARMED, rx_pairing.CONFIRM)
    steps = tuple((step_label(bit, layouts[0], names), k < st.presses) for k, bit in enumerate(st.sequence)) if shows else ()
    title = _("Ostatni krok") if st.phase == rx_pairing.CONFIRM else _("Parowanie z nadajnikiem")
    return Screen(title, text, level, steps)


class PairCard(QWidget):
    """The full-screen card; a click anywhere asks to cancel (``cancel``)."""

    cancel = Signal()

    def __init__(self, parent: QWidget) -> None:
        """Hidden until a session runs."""
        super().__init__(parent)
        self.screen_: Screen | None = None
        self.hide()

    def show_screen(self, screen: Screen) -> None:
        """Show the card for a state; repaint only when it differs from what is drawn."""
        if screen != self.screen_:
            self.screen_ = screen
            self.update()
        if not self.isVisible():
            if (parent := self.parentWidget()) is not None:
                self.setGeometry(parent.rect())
            self.show()
            self.raise_()

    def mousePressEvent(self, _e: QMouseEvent) -> None:
        """A click cancels the session (or the calibration)."""
        self.cancel.emit()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The backdrop, the card, the title, the message, the pills and the cancel line."""
        s = self.screen_
        if s is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        back = QColor(T.BG)
        back.setAlpha(DIM_ALPHA)
        p.fillRect(self.rect(), back)
        card = QRectF(self.rect()).adjusted(px(90), px(70), -px(90), -px(70))
        p.setBrush(QColor(T.ROW))
        p.setPen(QColor(T.LINE_HI))
        p.drawRoundedRect(card, px(K.r_row), px(K.r_row))
        inner = card.adjusted(px(40), px(30), -px(40), -px(30))
        self._write(p, QRectF(inner.left(), inner.top(), inner.width(), px(46)), s.title, K.text + 8, T.FG, True)
        tone = {"ok": T.OK, "warn": T.WARN, "bad": T.BAD}.get(s.level, T.DIM)
        top = inner.top() + px(64)
        self._write(p, QRectF(inner.left(), top, inner.width(), px(150)), s.text, K.text, tone, False, wrap=True)
        if s.progress is not None:
            bar = QRectF(inner.left(), top + px(170), inner.width(), px(18))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T.TRACK_OFF))
            p.drawRoundedRect(bar, px(9), px(9))
            p.setBrush(QColor(T.CYAN))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.0, min(1.0, s.progress)), bar.height()), px(9), px(9))
        if s.steps:
            self._steps(p, s.steps, QRectF(inner.left(), top + px(160), inner.width(), px(STEP_PX)))
        self._write(p, QRectF(inner.left(), inner.bottom() - px(34), inner.width(), px(34)),
                    _("Anuluj: kliknięcie myszą albo Esc"), K.text - 5, T.DIM, False)

    @staticmethod
    def _write(p: QPainter, r: QRectF, text: str, size: float, colour: str, bold: bool, wrap: bool = False) -> None:
        """Left-aligned text in r (word-wrapped, from the top, when ``wrap``)."""
        p.setFont(T.ui_font(px(size), QFont.Weight.Bold if bold else QFont.Weight.Normal))
        p.setPen(QColor(colour))
        flags = Qt.AlignmentFlag.AlignLeft | (Qt.AlignmentFlag.AlignTop if wrap else Qt.AlignmentFlag.AlignVCenter)
        p.drawText(r, int(flags) | (Qt.TextFlag.TextWordWrap if wrap else 0), text)

    @staticmethod
    def _steps(p: QPainter, steps: tuple[tuple[str, bool], ...], r: QRectF) -> None:
        """The sequence as pills in a row; a pressed one is dimmed and struck out by its dim colour."""
        w, h = px(STEP_PX), px(STEP_PX)
        left = r.left() + (r.width() - len(steps) * w - (len(steps) - 1) * px(GAP_PX)) / 2      # centred
        for k, (text, done) in enumerate(steps):
            box = QRectF(left + k * (w + px(GAP_PX)), r.top(), w, h)
            p.setPen(QColor(T.LINE_HI))
            p.setBrush(QColor(T.TRACK_OFF if done else T.BLUE))
            p.drawRoundedRect(box, px(16), px(16))
            p.setFont(T.ui_font(px(K.text + 12), QFont.Weight.Bold))
            p.setPen(QColor(T.DIM if done else T.WHITE))
            p.drawText(box, int(Qt.AlignmentFlag.AlignCenter), text)


def done_phase(phase: str) -> bool:
    """Whether a session has just ended (its outcome is worth a flash message)."""
    return phase in (rx_pairing.DONE, rx_pairing.FAILED)


__all__ = ["PairCard", "Screen", "describe", "done_phase"]
