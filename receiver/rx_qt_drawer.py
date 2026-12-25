"""Receiver: a drawer sliding out of the window's icon rail, over the window.

The common base of the Bluetooth (rx_qt_bt) and shortcuts (rx_qt_keys) panels.

The panel lies over the window (it does not change the layout) right next to the rail it was opened from (set_anchor), so
the pointer travels as little as possible; without an anchor it opens at the left edge. While it slides it is clipped at the
rail's edge, so it seems to come out from under the rail. A dimmed background (the rail stays clickable), a click on it or Esc
closes it. TV mode: an open panel keeps the focus inside itself (rx_qt_tv.PadNav asks focus_scope()), circle
closes it. A subclass builds its content in _build(lay) and may add _on_open() / _on_close() and first_focus().
"""
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation, QRect, Qt, Signal
from PySide6.QtGui import QKeySequence, QMoveEvent, QRegion, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from rx_i18n import _
from rx_qt_style import px
from rx_qt_widgets import button, icon_label, label

ANIM_MS = 170
WIDTH = 380


class SideDrawer(QFrame):
    """A panel sliding out from the rail over the `host` widget (the window's root), with a scrim behind it."""

    opened = Signal(bool)
    width_px = WIDTH

    def __init__(self, host: QWidget, icon: str, title: str) -> None:
        """Create the drawer (closed) over `host`; subclasses fill the body in _build."""
        super().__init__(host)
        self.host = host
        self.setObjectName("drawer")
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)     # a click inside keeps the focus here, not in the root: Esc works
        self._open = False
        self.anchor: QWidget | None = None       # the icon rail the drawer comes out of (set_anchor)
        self.scrim = QWidget(host)                 # dimmed background - a click closes the drawer
        self.scrim.setObjectName("scrim")
        self.scrim.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.scrim.hide()
        self.scrim.installEventFilter(self)
        host.installEventFilter(self)              # window resize -> keep the panel next to the rail
        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.setDuration(ANIM_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.finished.connect(self._anim_done)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(18), px(16), px(18), px(16))
        lay.setSpacing(px(10))
        head = QHBoxLayout()
        head.setSpacing(px(8))
        head.addWidget(icon_label(icon, px(22)))
        head.addWidget(label(title, "h2"), 1)
        self.close_btn: QPushButton = button(_("Zamknij"), small=True)
        self.close_btn.setToolTip(_("Zamknij panel (Esc, ○ na padzie)"))
        self.close_btn.clicked.connect(self.close_drawer)
        head.addWidget(self.close_btn)
        lay.addLayout(head)
        self._build(lay)
        esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        esc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.activated.connect(self.close_drawer)
        self.hide()

    # ---------- for subclasses ----------
    def _build(self, lay: QVBoxLayout) -> None:
        """Fill the drawer body below the header (the layout `lay` already holds the title row)."""
        raise NotImplementedError

    def _on_open(self) -> None:
        """Hook: called when the drawer starts opening (refresh the content here)."""

    def _on_close(self) -> None:
        """Hook: called when the drawer starts closing."""

    def first_focus(self) -> QWidget:
        """The widget that gets the focus when the drawer opens (the Close button by default)."""
        return self.close_btn

    # ---------- opening ----------
    def set_anchor(self, rail: QWidget) -> None:
        """Open next to ``rail`` (the window's icon menu) instead of the left edge."""
        self.anchor = rail

    def edge(self) -> int:
        """The x (in host coordinates) where the drawer starts: just right of the rail when it is shown, else 0."""
        a = self.anchor
        if a is None or not a.isVisible() or not self.host.isAncestorOf(a):
            return 0
        x: int = a.mapTo(self.host, QPoint(a.width(), 0)).x()
        return x + px(4)

    def rescale(self) -> None:
        """Recompute the width (the preferred width, but at most what is right of the rail minus a margin) and reposition."""
        room = self.host.width() - self.edge() - px(40)
        self.setFixedWidth(min(px(self.width_px), max(px(280), room)))
        self.place()

    def is_open(self) -> bool:
        """Whether the drawer is open (or opening)."""
        return self._open

    def toggle(self) -> None:
        """Open the drawer when closed, close it when open."""
        self.close_drawer() if self._open else self.open_drawer()

    def open_drawer(self) -> None:
        """Show the scrim and the drawer, run _on_open, slide the drawer in and focus first_focus(); emits opened(True)."""
        if self._open:
            return
        self._open = True
        self.rescale()
        self.scrim.setGeometry(self._scrim_rect())
        self.scrim.show()
        self.scrim.raise_()
        self.show()
        self.raise_()
        self._on_open()
        self._slide(True)
        self.first_focus().setFocus(Qt.FocusReason.TabFocusReason)
        self.opened.emit(True)

    def close_drawer(self) -> None:
        """Run _on_close, hide the scrim and slide the drawer out; emits opened(False). No-op when already closed."""
        if not self._open:
            return
        self._open = False
        self._on_close()
        self.scrim.hide()
        self._slide(False)
        self.opened.emit(False)

    def _slide(self, show: bool) -> None:
        """Animate the drawer between "outside" (tucked under the rail, clipped away) and "inside" (next to the rail)."""
        y = self.host.rect().top()
        x = self.edge()
        inside = QPoint(x, y)
        outside = QPoint(x - self.width(), y)
        self.anim.stop()
        self.anim.setStartValue(self.pos() if self.isVisible() and not show else outside)
        self.anim.setEndValue(inside if show else outside)
        self.anim.start()

    def moveEvent(self, e: QMoveEvent) -> None:
        """Clip what is left of the rail's edge, so the sliding panel never covers the rail (no mask once fully out)."""
        super().moveEvent(e)
        hidden = self.edge() - self.x()
        if hidden > 0:
            self.setMask(QRegion(QRect(hidden, 0, max(0, self.width() - hidden), self.height())))
        else:
            self.clearMask()

    def _scrim_rect(self) -> QRect:
        """The dimmed area: everything right of the rail (the rail's icons stay usable - another one switches the panel)."""
        h = self.host.rect()
        x = self.edge()
        return QRect(x, h.top(), h.width() - x, h.height())

    def _anim_done(self) -> None:
        """After the slide-out animation ends, hide the widget so it no longer takes part in layout or focus."""
        if not self._open:
            self.hide()

    def place(self) -> None:
        """Put the panel next to the rail, over the whole window height (the bars on top too - it lies above everything)."""
        h = self.host.rect()
        self.resize(self.width(), h.height())
        if self._open and self.anim.state() != QPropertyAnimation.State.Running:
            self.move(self.edge(), h.top())
        self.scrim.setGeometry(self._scrim_rect())

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """Re-layout when the host is resized; a mouse press on the scrim closes the drawer."""
        if obj is self.host and e.type() == QEvent.Type.Resize:
            self.rescale()
        elif obj is self.scrim and e.type() == QEvent.Type.MouseButtonPress:
            self.close_drawer()
            return True
        handled: bool = super().eventFilter(obj, e)
        return handled

    def focus_scope(self) -> QWidget | None:
        """For pad navigation: an open drawer keeps the focus inside itself."""
        return self if self._open else None
