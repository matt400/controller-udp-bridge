"""Receiver: the on-screen keyboard's window - drawn keys next to the focused text field, never taking the focus.

The window is a frameless tool window that stays on top and never activates (Qt.WindowDoesNotAcceptFocus and
WA_ShowWithoutActivating, plus WS_EX_NOACTIVATE set on the native window: a click on it would otherwise still activate it), so
the text field keeps the keyboard focus and SendInput reaches it. The colours are the TV mode's (rx_qt_style).

  signal    the focus thread emits the target through a Qt signal (rx_osk_focus.watch.on_change = bridge.target.emit):
            the window thread is the only one that touches the keyboard's state (rx_osk.Keyboard)
  timer     60 Hz while a text field has the focus or pads are being handed back: rx_osk.Keyboard.tick reads the pads,
            types, takes and lets go of pads; the window shows / hides itself after it and follows the field
  mouse     the keys can be clicked too (the pad's touchpad keeps moving the cursor while the keyboard is shown)
  looks     glass: a mostly solid tinted panel over Windows' blur of what is behind it, a light edge and sheen; the three
            cursors glide between keys, a used key flashes, the window fades in; the footer is rx_qt_osk_footer's
  own fields  the receiver's own text boxes come from Qt (rx_qt_osk_own: armed by a click, or by cross after the D-pad)
  placement UIA's rectangle (physical pixels) -> Qt's logical pixels of the screen it is on (rx_osk_layout.to_logical), then
            under / above the field within that screen's work area (rx_osk_layout.place). The Start menu
            draws over it: getting above that needs a signed uiAccess program, so the keyboard does not work there

Never shows any typed text (password fields included): there is no preview of what was typed.
"""
from __future__ import annotations

import math
import time
from typing import Final

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QCloseEvent, QColor, QFont, QGuiApplication, QLinearGradient, QMouseEvent, QPainter, QPainterPath,
                           QPaintEvent, QPen, QRegion)
from PySide6.QtWidgets import QWidget

import rx_osk
import rx_qt_osk_footer as footer
import rx_winapi as W
from rx_osk_layout import HALF_ROWS, ROWS, SHIFT, WIDTH, Key, key_at, place, rows, split_x, to_logical
from rx_osk_rules import Target
from rx_qt_style import ACCENT, ACCENT_HI, DIM, FG, OK

UNIT: Final = 56            # a letter key's width and a row's height [logical px]
GAP: Final = 6              # between keys
MARGIN: Final = 14          # around the keys
RADIUS: Final = 18          # the panel's corners
FIELD_GAP: Final = 10       # between the field and the keyboard
TICK_MS: Final = 16
LEFT_BG: Final = "#2b3b63"  # a key the left stick points at (blue, like its mark)
RIGHT_BG: Final = "#1f4a3a"  # ... the right stick (green)
PANEL_ALPHA: Final = 222    # 0..255: how solid the background is
KEY_ALPHA: Final = 22       # the white film that makes a key (labels stay opaque)
CURSOR_ALPHA: Final = 225
GLIDE_S: Final = 0.045      # time constant of a cursor sliding to its key
HALF_ALPHA: Final = 26      # the field behind each stick's letters
FLASH_S: Final = 0.18       # how long a used key stays lit
FADE_S: Final = 0.12        # the fade-in of the window


class _Bridge(QObject):
    """Carries the focus thread's targets onto the window thread."""

    target = Signal(object)


class KeyboardWindow(QWidget):
    """The keyboard window; owns the rx_osk.Keyboard and its timer. `opened` / `closed`: the window was shown / hidden."""

    opened = Signal()
    closed = Signal()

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
        self.setFixedSize(round(MARGIN * 2 + WIDTH * UNIT), MARGIN * 2 + ROWS * UNIT + footer.HEIGHT)
        self._placed_for: object = None          # the target the window was last placed for
        self._glide: dict[str, QRectF] = {}      # cursor -> where it is drawn now
        self._flash: dict[tuple[int, int], float] = {}   # key -> what is left of its flash (1..0)
        self._last = 0.0                          # time of the previous animation step
        self._click: tuple[Key, float] | None = None     # the key the mouse button went down on, and when
        W.set_no_activate(int(self.winId()))     # winId() creates the native window: before the first show
        self._blur = W.blur_behind(int(self.winId()))
        self._mask_dpr = 0.0                      # the device pixel ratio the mask was made for
        self._round_mask()

    def _round_mask(self) -> None:
        """Cut the blur (it fills the whole rectangle) to the rounded panel.

        Qt turns the mask into a native region in device pixels once, with the ratio of the screen the window is on at that
        moment. Made before the window is placed it keeps the first screen's size when the window lands on a screen with
        another scale (a TV at 200 %): the keyboard is then cut to a quarter of itself. So it is made again whenever the ratio
        differs from the one it was made for (tick, show).
        """
        if not self._blur or (dpr := self.devicePixelRatioF()) == self._mask_dpr:
            return
        self._mask_dpr = dpr
        outline = QPainterPath()
        outline.addRoundedRect(QRectF(self.rect()), RADIUS, RADIUS)
        self.clearMask()
        self.setMask(QRegion(outline.toFillPolygon().toPolygon()))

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
                self._glide.clear()
                self._flash.clear()
                self._last = time.monotonic()
                self.setWindowOpacity(0.0)
                self.show()
                self.opened.emit()
            self._round_mask()
            self.animate(time.monotonic())
            self.update()
        elif self.isVisible():
            self.hide()
            self._placed_for = None
            self.closed.emit()
        if not self.kb.busy:
            self.timer.stop()

    def animate(self, now: float) -> None:
        """Advance the fade, the gliding cursors and the key flashes to `now`."""
        dt, self._last = max(0.0, now - self._last), now
        if (opacity := self.windowOpacity()) < 1.0:
            self.setWindowOpacity(min(1.0, opacity + dt / FADE_S))
        inp = self.kb.input
        self._flash = {at: v - dt / FLASH_S for at, v in self._flash.items() if v > dt / FLASH_S}
        self._flash.update(dict.fromkeys(inp.flashes, 1.0))
        inp.flashes.clear()
        t = 1.0 - math.exp(-dt / GLIDE_S)
        for name in ("grid", "left", "right"):
            if (key := key_at(inp.layer, inp.shift, inp.cursor(name))) is None:
                self._glide.pop(name, None)
                continue
            to = self._rect(key)
            was = self._glide.get(name, to)
            self._glide[name] = QRectF(was.x() + (to.x() - was.x()) * t, was.y() + (to.y() - was.y()) * t,
                                       was.width() + (to.width() - was.width()) * t, to.height())

    @staticmethod
    def _rect(k: Key) -> QRectF:
        """Where a key is drawn."""
        return QRectF(MARGIN + k.x * UNIT + GAP / 2, MARGIN + k.row * UNIT + GAP / 2, k.w * UNIT - GAP, UNIT - GAP)

    def _key_under(self, e: QMouseEvent) -> Key | None:
        """The key under the mouse."""
        pos = e.position()
        inp = self.kb.input
        return next((k for row in rows(inp.layer, inp.shift) for k in row if self._rect(k).contains(pos)), None)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """Remember the key: it is typed on release (a long press types its Polish letter)."""
        key = self._key_under(e) if e.button() == Qt.MouseButton.LeftButton else None
        self._click = None if key is None else (key, time.monotonic())

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        """Type the clicked key when the button comes up still over it."""
        click, self._click = self._click, None
        if click is None or e.button() != Qt.MouseButton.LeftButton or self._key_under(e) != click[0]:
            return
        now = time.monotonic()
        for action in self.kb.input.click(click[0], now - click[1]):
            self.kb.perform(action, now)
        self.update()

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
        """The glass panel, the keys, the gliding cursors over them, the labels on top and the footer."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._panel(p)
        self._halves(p)
        inp = self.kb.input
        held = inp.pressed()
        keys = [k for row in rows(inp.layer, inp.shift) for k in row]
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        for k in keys:
            p.setBrush(QColor(255, 255, 255, KEY_ALPHA * 3 if k.kind == SHIFT and inp.shift else KEY_ALPHA))
            p.drawRoundedRect(self._rect(k), 9, 9)
        self._cursors(p)
        p.setPen(Qt.PenStyle.NoPen)
        for k in keys:
            at = (k.row, k.col)
            if strength := 1.0 if at in held else self._flash.get(at, 0.0):
                p.setBrush(_tint(ACCENT, round(255 * strength)))
                p.drawRoundedRect(self._rect(k), 8, 8)
        font = QFont(self.font())
        font.setPixelSize(22)
        small = QFont(self.font())
        small.setPixelSize(11)
        for k in keys:
            self._label(p, k, (font, small))
        footer.paint(p, QRectF(MARGIN + GAP / 2, MARGIN + ROWS * UNIT, WIDTH * UNIT - GAP, footer.HEIGHT), self.kb.held, self.font())
        p.end()

    def _panel(self, p: QPainter) -> None:
        """The glass: a tinted gradient, a sheen on the upper part and an edge that is brighter at the top."""
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        for stops in (((0.0, QColor(46, 54, 74, PANEL_ALPHA)), (1.0, QColor(15, 18, 27, PANEL_ALPHA + 12))),
                      ((0.0, QColor(255, 255, 255, 34)), (0.35, QColor(255, 255, 255, 6)), (1.0, QColor(255, 255, 255, 0)))):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_gradient(r, stops))
            p.drawRoundedRect(r, RADIUS, RADIUS)
        edge = _gradient(r, ((0.0, QColor(255, 255, 255, 120)), (1.0, QColor(255, 255, 255, 35))))
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, RADIUS, RADIUS)

    @staticmethod
    def _halves(p: QPainter) -> None:
        """A coloured field behind each stick's letters: blue left, green right."""
        edges = [MARGIN + split_x(r) * UNIT for r in range(HALF_ROWS)]
        p.setPen(Qt.PenStyle.NoPen)
        for colour, outer in ((ACCENT_HI, MARGIN), (OK, MARGIN + WIDTH * UNIT)):
            field = QPainterPath()
            for r, edge in enumerate(edges):
                field.addRect(QRectF(min(outer, edge), MARGIN + r * UNIT, abs(edge - outer), UNIT))
            p.setBrush(_tint(colour, HALF_ALPHA))
            p.drawPath(field)

    def _cursors(self, p: QPainter) -> None:
        """The stick cursors (filled and outlined in their colour) and the grid cursor (white) where the animation has them."""
        for name, bg, edge in (("left", LEFT_BG, ACCENT_HI), ("right", RIGHT_BG, OK)):
            if (r := self._glide.get(name)) is not None:
                p.setPen(QPen(QColor(edge), 3))
                p.setBrush(_tint(bg, CURSOR_ALPHA))
                p.drawRoundedRect(r, 8, 8)
        if (r := self._glide.get("grid")) is not None:
            p.setPen(QPen(QColor(FG), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 8, 8)

    def _label(self, p: QPainter, k: Key, fonts: tuple[QFont, QFont]) -> None:
        """A key's label and the hint of its Polish letter."""
        font, small = fonts
        r = self._rect(k)
        p.setFont(font)
        p.setPen(QColor(FG))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, k.label)
        if v := k.variant:
            p.setFont(small)
            p.setPen(QColor(DIM))
            p.drawText(r.adjusted(0, 3, -6, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, v)


def _gradient(r: QRectF, stops: tuple[tuple[float, QColor], ...]) -> QLinearGradient:
    """A top-to-bottom gradient over r."""
    g = QLinearGradient(r.left(), r.top(), r.left(), r.bottom())
    for at, colour in stops:
        g.setColorAt(at, colour)
    return g


def _tint(colour: str, alpha: int) -> QColor:
    """A style colour made see-through."""
    c = QColor(colour)
    c.setAlpha(alpha)
    return c


window: KeyboardWindow | None = None


def install() -> KeyboardWindow | None:
    """Create the keyboard window and connect the focus thread to it (None without a focus thread: not Windows / no UIA).

    The receiver's own text fields reach the focus thread from Qt (rx_qt_osk_own), never through UI Automation.
    """
    global window
    import os

    import rx_osk_focus
    import rx_qt_osk_own
    if rx_osk_focus.watch is None:
        return None
    window = KeyboardWindow()
    rx_osk_focus.watch.on_change = window.bridge.target.emit
    rx_qt_osk_own.install(os.getpid(), rx_osk_focus.watch)
    return window
