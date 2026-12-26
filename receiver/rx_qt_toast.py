"""Receiver window: a small notice that floats over the window, with one or two buttons (switch toast, new-profile offer).

It lies over the window like the drawers (it does not change the layout), at the bottom centre. It slides up and fades in when
the window may animate (rx_qt.MainWindow._can_slide: shown, in front, no game), otherwise it simply appears. A notice replaces
the previous one; it hides itself after its time, on a click of a button, or when ``hide_note`` is called.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Final

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QTimer, QVariantAnimation, Signal
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QWidget

import rx_qt_tokens as T
from rx_qt_style import px
from rx_qt_widgets import button, label

SLIDE_MS: Final = 220         # the slide + fade
SLIDE_PX: Final = 14          # it comes up from this far below
BOTTOM_PX: Final = 78         # the gap to the window's bottom edge [px at scale 1]: above the bar under the pad
MAX_W: Final = 640


class Toast(QFrame):
    """The notice: a text and up to two buttons; ``acted`` carries the id of the pressed button (``tag`` tells which notice it was)."""

    acted = Signal(str, str)           # (the notice's tag, the button's id); "" as the id when it simply timed out is not emitted

    def __init__(self, host: QWidget, can_animate: Callable[[], bool]) -> None:
        """A hidden notice over ``host``."""
        super().__init__(host)
        self.host = host
        self.can_animate = can_animate
        self.tag = ""
        self.setObjectName("toast")
        self.text = label("", wrap=True)
        row = QHBoxLayout(self)
        row.setContentsMargins(px(14), px(10), px(10), px(10))
        row.setSpacing(px(8))
        row.addWidget(self.text, 1)
        self.buttons: list[tuple[str, QWidget]] = []
        self.row = row
        self.fx = QGraphicsOpacityEffect(self)
        self.fx.setOpacity(1.0)
        self.setGraphicsEffect(self.fx)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(SLIDE_MS)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._frame)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide_note)
        self.pos_y = 0
        self.hide()
        host.installEventFilter(self)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """Keep the notice at the bottom centre when the window is resized."""
        if obj is self.host and e.type() == QEvent.Type.Resize and self.isVisible():
            self.place()
        return False

    def show_note(self, tag: str, text: str, actions: list[tuple[str, str, bool]], seconds: float) -> None:
        """Show a notice: ``actions`` = [(id, button text, primary)], hidden after ``seconds``.

        A new text of the notice that is already up (a countdown) only replaces the old one: sliding in again would blink every second.
        """
        same = self.isVisible() and tag == self.tag and text != self.text.text()
        for _id, b in self.buttons:
            self.row.removeWidget(b)
            b.deleteLater()
        self.buttons.clear()
        self.tag = tag
        self.text.setText(text)
        self.setStyleSheet(f"QFrame#toast{{background:{T.ROW};border:1px solid {T.BLUE};border-radius:{px(T.PC.r_card)}px}}")
        for ident, caption, primary in actions:
            b = button(caption, primary=primary, small=True)
            b.clicked.connect(lambda _c=False, i=ident: self._pressed(i))
            self.row.addWidget(b)
            self.buttons.append((ident, b))
        self.timer.start(int(seconds * 1000))
        self.setFixedWidth(min(px(MAX_W), max(px(280), self.host.width() - px(40))))
        self.adjustSize()
        self.show()
        self.raise_()
        self.place()
        if same:
            return
        if self.can_animate():
            self.anim.stop()
            self.anim.start()
        else:
            self._frame(1.0)

    def place(self) -> None:
        """The bottom centre of the host (slid by the animation's progress)."""
        self.pos_y = self.host.height() - self.height() - px(BOTTOM_PX)
        self.move(QPoint((self.host.width() - self.width()) // 2, self.pos_y + round(px(SLIDE_PX) * (1 - self._progress()))))

    def _progress(self) -> float:
        """The animation's state: 0 = just started, 1 = done (or no animation running)."""
        return float(self.anim.currentValue() or 0.0) if self.anim.state() == QVariantAnimation.State.Running else 1.0

    def _frame(self, v: object) -> None:
        """One animation step: opacity and the slide."""
        k = float(v)       # type: ignore[arg-type]
        self.fx.setOpacity(k)
        self.move(self.x(), self.pos_y + round(px(SLIDE_PX) * (1 - k)))

    def _pressed(self, ident: str) -> None:
        """A button: tell the window, then close."""
        tag = self.tag
        self.hide_note()
        self.acted.emit(tag, ident)

    def hide_note(self) -> None:
        """Close the notice."""
        self.timer.stop()
        self.anim.stop()
        self.tag = ""
        self.hide()
