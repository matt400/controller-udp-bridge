"""Receiver: the on-screen keyboard's window - drawn keys next to the focused text field, never taking the focus.

The window is a frameless tool window that stays on top and never activates (Qt.WindowDoesNotAcceptFocus and
WA_ShowWithoutActivating, plus WS_EX_NOACTIVATE set on the native window: a click on it would otherwise still activate it), so
the text field keeps the keyboard focus and SendInput reaches it. The colours are the TV mode's (rx_qt_style).

  signal    the focus thread emits the target through a Qt signal (rx_osk_focus.watch.on_change = bridge.target.emit):
            the window thread is the only one that touches the keyboard's state (rx_osk.Keyboard)
  timer     60 Hz while a text field has the focus or pads are being handed back: rx_osk.Keyboard.tick reads the pads,
            types, takes and lets go of pads; the window shows / hides itself after it and follows the field
  placement UIA's rectangle (physical pixels) -> Qt's logical pixels of the screen it is on (rx_osk_layout.to_logical), then
            under / above the field within that screen's work area (rx_osk_layout.place)

Never shows any typed text (password fields included): there is no preview of what was typed.
"""
from __future__ import annotations

import time
from typing import Final

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QColor, QFont, QGuiApplication, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

import rx_osk
import rx_winapi as W
from rx_i18n import _
from rx_osk_layout import ROWS, SHIFT, WIDTH, Key, place, rows, to_logical
from rx_osk_rules import Target
from rx_qt_style import ACCENT, ACCENT_HI, BORDER, CARD, CARD_HI, DIM, FG, LINE, OK, TRACK

UNIT: Final = 56            # a letter key's width and a row's height [logical px]
GAP: Final = 6              # between keys
MARGIN: Final = 14          # around the keys
HINT_H: Final = 26          # the controls hint line under the keys
FIELD_GAP: Final = 10       # between the field and the keyboard
TICK_MS: Final = 16
LEFT_BG: Final = "#2b3b63"  # a key the left stick points at (blue, like its mark)
RIGHT_BG: Final = "#1f4a3a"  # ... the right stick (green)


class _Bridge(QObject):
    """Carries the focus thread's targets onto the window thread."""

    target = Signal(object)


class KeyboardWindow(QWidget):
    """The keyboard window; owns the rx_osk.Keyboard and its timer."""

    def __init__(self, kb: rx_osk.Keyboard | None = None) -> None:
        """Build the hidden window (with its native handle made non-activating) and connect the bridge."""
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.kb = kb or rx_osk.Keyboard()
        self.bridge = _Bridge()
        self.bridge.target.connect(self.on_target)
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)
        self.setFixedSize(round(MARGIN * 2 + WIDTH * UNIT), round(MARGIN * 2 + ROWS * UNIT + HINT_H))
        self._placed_for: object = None          # the target the window was last placed for
        W.set_no_activate(int(self.winId()))     # winId() creates the native window: before the first show

    def on_target(self, target: Target) -> None:
        """A new target from the focus thread: hand it to the keyboard and run the timer while there is work."""
        self.kb.on_focus(target, time.monotonic())
        if self.kb.busy and not self.timer.isActive():
            self.timer.start()
        self.tick()

    def tick(self) -> None:
        """One timer tick: the keyboard's tick, then show / hide / move the window to match."""
        self.kb.tick(time.monotonic())
        if self.kb.shown:
            if self._placed_for != self.kb.target:
                self._place()
            if not self.isVisible():
                self.show()
            self.update()
        elif self.isVisible():
            self.hide()
            self._placed_for = None
        if not self.kb.busy:
            self.timer.stop()

    def _place(self) -> None:
        """Put the window under (or above) the field on the field's screen, within its work area."""
        self._placed_for = self.kb.target
        screens = QGuiApplication.screens()
        if not screens:
            return
        rect = self.kb.target[2]
        geo = [((g.x(), g.y(), g.width(), g.height()), s.devicePixelRatio()) for s in screens for g in (s.geometry(),)]
        hit = to_logical(rect, geo) if rect is not None else None
        screen = screens[hit[1]] if hit is not None else (QGuiApplication.primaryScreen() or screens[0])
        a = screen.availableGeometry()
        work = (a.left(), a.top(), a.left() + a.width(), a.top() + a.height())
        x, y = place(hit[0] if hit is not None else None, self.width(), self.height(), work, FIELD_GAP)
        self.move(x, y)

    def closeEvent(self, e: QCloseEvent) -> None:
        """Closing the window gives every pad back at once."""
        self.timer.stop()
        self.kb.release_all()
        super().closeEvent(e)

    # ---------------- drawing ----------------
    def paintEvent(self, e: QPaintEvent) -> None:
        """The panel, the keys of the current layer with the three cursors, and the controls hint."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(BORDER), 1))
        p.setBrush(QColor(CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        inp = self.kb.input
        held = inp.pressed()
        font = QFont(self.font())
        font.setPixelSize(22)
        small = QFont(self.font())
        small.setPixelSize(11)
        for row in rows(inp.layer, inp.shift):
            for k in row:
                at = (k.row, k.col)
                self._key(p, k, (font, small), (at in held, at == inp.grid, at == inp.left, at == inp.right, k.kind == SHIFT and inp.shift))
        small.setPixelSize(12)
        p.setFont(small)
        p.setPen(QColor(DIM))
        p.drawText(QRectF(MARGIN, MARGIN + ROWS * UNIT, WIDTH * UNIT, HINT_H), Qt.AlignmentFlag.AlignCenter,
                   _("□ usuń · △ spacja · Options Enter · ○ zamknij · L1 wielkie · R1 symbole · przytrzymaj literę: ą ę ś…"))
        p.end()

    @staticmethod
    def _key(p: QPainter, k: Key, fonts: tuple[QFont, QFont], state: tuple[bool, bool, bool, bool, bool]) -> None:
        """One key: its background (stick cursors tint it, a held key is bright), the grid cursor's outline, label and hint.

        state = (held by a typing button, the grid cursor, the left stick, the right stick, an active shift key).
        """
        font, small = fonts
        pressed, grid, left, right, on = state
        r = QRectF(MARGIN + k.x * UNIT + GAP / 2, MARGIN + k.row * UNIT + GAP / 2, k.w * UNIT - GAP, UNIT - GAP)
        bg = ACCENT if pressed else ACCENT_HI if (left and right) else LEFT_BG if left else RIGHT_BG if right else \
            CARD_HI if on else TRACK
        p.setPen(QPen(QColor(FG if grid else LINE), 3 if grid else 1))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(r, 8, 8)
        if left or right:                                   # a small mark of which stick points here
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT_HI if left else OK))
            p.drawEllipse(QRectF(r.left() + 6, r.bottom() - 10, 5, 5))
            if left and right:
                p.setBrush(QColor(OK))
                p.drawEllipse(QRectF(r.left() + 13, r.bottom() - 10, 5, 5))
        p.setFont(font)
        p.setPen(QColor(FG))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, k.label)
        if v := k.variant:
            p.setFont(small)
            p.setPen(QColor(DIM))
            p.drawText(r.adjusted(0, 3, -6, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, v)


window: KeyboardWindow | None = None


def install() -> KeyboardWindow | None:
    """Create the keyboard window and connect the focus thread to it (None without a focus thread: not Windows / no UIA)."""
    global window
    import rx_osk_focus
    if rx_osk_focus.watch is None:
        return None
    window = KeyboardWindow()
    rx_osk_focus.watch.on_change = window.bridge.target.emit
    return window
