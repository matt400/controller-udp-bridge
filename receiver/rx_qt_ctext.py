"""Receiver window: typing a text in the Console layout - a card with the field and the on-screen keyboard, driven by the pad.

The card covers the shell while a text row of the settings is being edited. The keyboard's logic is the Windows keyboard's
(rx_osk_input: a grid cursor with the D-pad, one cursor per stick, L2 / R2 and cross type, square deletes, triangle is the
space, Options confirms, circle cancels, L1 / R1 shift and symbols), so the two behave alike; the text goes to a line the card
keeps (rx_cedit), not to another program. The shell feeds the card the raw state of the selected pad from its 30 Hz tick; the
mouse can click the keys and a keyboard can type. The size of a key is a token (``Metrics.key``), so the card scales with the layout.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

import rx_cedit
import rx_osk_layout as lay
import rx_qt_tokens as T
import rx_state as S
from rx_osk_input import Action, OskInput
from rx_qt_style import px

K = T.CONSOLE
FLASH_S = 0.18                      # a used key stays lit this long
LEFT_BG, RIGHT_BG = "#2b3b63", "#1f4a3a"      # the key a stick points at (blue left, green right, like the Windows keyboard)
BACKDROP = QColor(5, 7, 11, 232)


def _font(size: float, bold: bool = False) -> QFont:
    """A font of the Console size ladder."""
    return T.ui_font(px(size), QFont.Weight.Bold if bold else QFont.Weight.Normal)


class TextCard(QWidget):
    """The text entry: a title, the line being typed, the keyboard. ``done(text)`` after Enter, ``cancelled()`` after circle / Esc."""

    done = Signal(str)
    cancelled = Signal()

    def __init__(self, parent: QWidget) -> None:
        """Hidden until ``open``."""
        super().__init__(parent)
        self.kb = OskInput()
        self.line = rx_cedit.LineEdit()
        self.title = ""
        self.hint = ""
        self.flash: dict[tuple[int, int], float] = {}
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()

    # ---------- life ----------
    def open(self, title: str, text: str, hint: str = "") -> None:
        """Show the card over the shell with ``text`` as the starting line."""
        self.kb.reset()
        self.line = rx_cedit.LineEdit(text)
        self.title, self.hint = title, hint
        self.flash.clear()
        if (parent := self.parentWidget()) is not None:
            self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.setFocus()

    def active(self) -> bool:
        """Whether the card is on screen."""
        return self.isVisible()

    def _finish(self, result: str) -> None:
        """Close the card and say how it ended."""
        text = self.line.text
        self.hide()
        self.kb.reset()
        if result == rx_cedit.DONE:
            self.done.emit(text)
        else:
            self.cancelled.emit()

    def tick(self, now: float, slot: int) -> None:
        """Feed the keyboard the raw state of pad ``slot`` (30 Hz from the shell) and perform what it asks for."""
        if not self.isVisible():
            return
        with S.lock:
            s = S.states[slot]
            raw, sticks = s.raw, s.rawst
        if not S.alive[slot]:
            self._finish(rx_cedit.CANCEL)
            return
        self._apply(self.kb.feed(slot, now, raw, sticks), now)

    def _apply(self, actions: list[Action], now: float) -> None:
        """Type the actions into the line; repaint when anything happened."""
        before = (self.line.text, self.kb.grid, self.kb.left, self.kb.right, self.kb.layer, self.kb.shift, len(self.kb.flashes))
        result = self.line.apply(actions)
        for k in self.kb.flashes:
            self.flash[k] = now + FLASH_S
        self.kb.flashes.clear()
        self.flash = {k: t for k, t in self.flash.items() if t > now}
        if result is not None:
            self._finish(result)
            return
        if actions or self.flash or before != (self.line.text, self.kb.grid, self.kb.left, self.kb.right, self.kb.layer, self.kb.shift, 0):
            self.update()

    # ---------- input ----------
    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click on a key types it."""
        if e.button() != Qt.MouseButton.LeftButton:
            return
        for row in lay.rows(self.kb.layer, self.kb.shift):
            for key in row:
                if self._key_rect(key).contains(e.position()):
                    self._apply(self.kb.click(key, 0.0), time.monotonic())
                    return

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """A real keyboard: letters type, Backspace deletes, Enter confirms, Escape cancels."""
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self._finish(rx_cedit.CANCEL)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish(rx_cedit.DONE)
        elif k == Qt.Key.Key_Backspace:
            self._apply([("key", "backspace")], time.monotonic())
        elif e.text():
            self._apply([("text", e.text())], time.monotonic())

    # ---------- geometry ----------
    def _unit(self) -> int:
        """A key's size: the token, shrunk when the card is smaller than the keyboard."""
        return min(px(K.key), int((self.width() - px(60)) / lay.WIDTH))

    def _board(self) -> QRectF:
        """The keyboard's panel, centred under the field."""
        u, m = self._unit(), px(14)
        w, h = lay.WIDTH * u + 2 * m, lay.ROWS * u + 2 * m
        return QRectF((self.width() - w) / 2, px(190), w, h)

    def _key_rect(self, key: lay.Key) -> QRectF:
        """Where a key is drawn."""
        b, u, m, g = self._board(), self._unit(), px(14), px(6)
        return QRectF(b.x() + m + key.x * u + g / 2, b.y() + m + key.row * u + g / 2, key.w * u - g, u - g)

    # ---------- drawing ----------
    def paintEvent(self, _e: QPaintEvent) -> None:
        """The backdrop, the title, the line with its caret, the keyboard with its cursors and the tip."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), BACKDROP)
        board = self._board()
        left = board.x()
        p.setFont(_font(K.text + 3, True))
        p.setPen(QColor(T.FG))
        p.drawText(QRectF(left, px(50), board.width(), px(44)), Qt.AlignmentFlag.AlignVCenter, self.title)
        field = QRectF(left, px(100), board.width(), px(62))
        p.setPen(QPen(QColor(T.CYAN), px(3)))
        p.setBrush(QColor("#0f121a"))
        p.drawRoundedRect(field, px(12), px(12))
        p.setFont(_font(K.text + 6))
        p.setPen(QColor(T.FG))
        inner = field.adjusted(px(18), 0, -px(18), 0)
        shown = self.line.text
        fm = p.fontMetrics()
        while shown and fm.horizontalAdvance(shown) > inner.width() - px(8):
            shown = shown[1:]                             # a long line shows its end, where the caret is
        p.drawText(inner, Qt.AlignmentFlag.AlignVCenter, shown)
        caret_x = inner.x() + fm.horizontalAdvance(shown) + px(3)
        if int(time.monotonic() * 2) % 2 == 0:
            p.fillRect(QRectF(caret_x, field.y() + px(14), px(3), field.height() - px(28)), QColor(T.CYAN))
        if self.hint:
            p.setFont(_font(K.text - 3))
            p.setPen(QColor(T.DIM))
            p.drawText(QRectF(left, field.bottom() + px(4), board.width(), px(24)), Qt.AlignmentFlag.AlignVCenter, self.hint)
        self._keyboard(p, board)

    def _keyboard(self, p: QPainter, board: QRectF) -> None:
        """The panel, the halves of the sticks, the keys, the three cursors and the labels."""
        p.setPen(QPen(QColor(T.LINE), 1))
        p.setBrush(QColor(T.CARD))
        p.drawRoundedRect(board, px(18), px(18))
        u, m = self._unit(), px(14)
        p.setPen(Qt.PenStyle.NoPen)
        for colour, outer_left in ((T.BLUE_HI, True), (T.OK, False)):
            tint = QColor(colour)
            tint.setAlpha(26)
            p.setBrush(tint)
            for row_no in range(lay.HALF_ROWS):
                edge = board.x() + m + lay.split_x(row_no) * u
                a, b = (board.x() + m, edge) if outer_left else (edge, board.x() + m + lay.WIDTH * u)
                p.drawRect(QRectF(a, board.y() + m + row_no * u, b - a, u))
        rows = lay.rows(self.kb.layer, self.kb.shift)
        keys = [k for row in rows for k in row]
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        for k in keys:
            p.setBrush(QColor(255, 255, 255, 60 if k.kind == lay.SHIFT and self.kb.shift else 30))
            p.drawRoundedRect(self._key_rect(k), px(10), px(10))
        for src, bg, outline in (("left", LEFT_BG, T.BLUE_HI), ("right", RIGHT_BG, T.OK)):
            if (at := self.kb.cursor(src)) is not None:
                p.setPen(QPen(QColor(outline), px(3)))
                p.setBrush(QColor(bg))
                p.drawRoundedRect(self._key_rect(rows[at[0]][at[1]]), px(9), px(9))
        if (at := self.kb.cursor("grid")) is not None:
            p.setPen(QPen(QColor(T.FG), px(3)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(self._key_rect(rows[at[0]][at[1]]).adjusted(-1, -1, 1, 1), px(9), px(9))
        held = self.kb.pressed()
        p.setPen(Qt.PenStyle.NoPen)
        for k in keys:
            if (k.row, k.col) in held or (k.row, k.col) in self.flash:
                p.setBrush(QColor(T.BLUE_HI))
                p.drawRoundedRect(self._key_rect(k), px(9), px(9))
        for k in keys:
            cell = self._key_rect(k)
            p.setFont(_font(K.text + 6))
            p.setPen(QColor(T.FG))
            p.drawText(cell, Qt.AlignmentFlag.AlignCenter, k.label)
            if k.variant:
                p.setFont(_font(K.text - 7))
                p.setPen(QColor(T.DIM))
                p.drawText(cell.adjusted(0, px(4), -px(7), 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, k.variant)

    def key_centre(self, text: str) -> QPointF:
        """The centre of the key that types ``text`` on the current layer (for tests that click it)."""
        for row in lay.rows(self.kb.layer, self.kb.shift):
            for key in row:
                if key.text == text:
                    return QPointF(self._key_rect(key).center())
        raise KeyError(text)
