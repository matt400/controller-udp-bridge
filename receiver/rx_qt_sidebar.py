"""Receiver: the vertical icon rail on the left edge of the window.

It holds the window's actions in three groups: the panels and views (Diagnostics, Bluetooth, pad shortcuts, event
log), the window (full screen, settings) and the system actions at the bottom (update, restart, quit). Each button has a short
caption under it; the mode badge ("PC") sits on top. The buttons are created by the window (they keep their names: bt_btn,
keys_btn, ...); this widget only lays them out in a narrow column and keeps their sizes right when the TV mode scales the
interface or the window is short (the captions go first, then the buttons shrink). The order of creation is the keyboard / pad
focus order, so the window creates the buttons top to bottom.
"""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QResizeEvent
from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QVBoxLayout, QWidget

import rx_qt_tokens as T
from rx_qt_style import px

BUTTON_W, BUTTON, ICON, CAPTION = 52, 34, 22, 18     # button width and height, icon size, caption height [px at scale 1]
WIDTH = T.PC.side                          # column width [px at scale 1]
MIN_BUTTON = 28                            # the smallest button when the window is short [px at scale 1]


def _separator() -> QFrame:
    """A thin horizontal line between two groups of buttons."""
    line = QFrame()
    line.setObjectName("vsep")
    return line


class ModeBadge(QLabel):
    """The "PC" plate on top of the rail: a button that switches the window to the Console layout (mouse, Enter or Space)."""

    clicked = Signal()

    def __init__(self, text: str) -> None:
        """A focusable label with a pointing hand."""
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A left click switches the layout."""
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Enter / Space switch the layout like a click."""
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class SideMenu(QFrame):
    """A narrow column of icon buttons in groups: `group()` adds buttons, `bottom()` starts the group pinned to the bottom."""

    def __init__(self) -> None:
        """An empty menu with the mode badge on top; the window fills it."""
        super().__init__()
        self.setObjectName("sidebar")
        self.buttons: list[QAbstractButton] = []
        self.captions: list[QLabel] = []
        self.cells: list[QWidget] = []
        self.system: QFrame | None = None
        self.lay = QVBoxLayout(self)
        self.lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.badge = ModeBadge("PC")
        self.badge.setObjectName("modebadge")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lay.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignHCenter)
        self.rescale()

    def group(self, *buttons: QAbstractButton, captions: tuple[str, ...] = ()) -> None:
        """Add a group of buttons under the previous ones (a separator line first, except for the very first group)."""
        if self.buttons:
            self.lay.addSpacing(px(2))
            self.lay.addWidget(_separator())
            self.lay.addSpacing(px(2))
        else:
            self.lay.addSpacing(px(6))
        for b, text in zip(buttons, captions or ("",) * len(buttons), strict=True):
            cell = QWidget()
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(0)
            cap = QLabel(text)
            cap.setObjectName("railcap")
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cap.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            cl.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            cl.addWidget(cap)
            host = self.system.layout() if self.system is not None else self.lay
            assert isinstance(host, QVBoxLayout)
            host.addWidget(cell, 0, Qt.AlignmentFlag.AlignHCenter)
            self.buttons.append(b)
            self.captions.append(cap)
            self.cells.append(cell)
        self._size(buttons)

    def bottom(self, *buttons: QAbstractButton, captions: tuple[str, ...] = ()) -> None:
        """The last group, pinned to the bottom edge: what is rarely used and changes the state of the whole program."""
        self.lay.addStretch(1)
        self.system = QFrame()
        self.system.setObjectName("sysgroup")
        inner = QVBoxLayout(self.system)
        inner.setContentsMargins(0, px(4), 0, px(2))
        inner.setSpacing(px(4))
        self.group(*buttons, captions=captions)
        self.lay.addWidget(self.system)

    def _size(self, buttons: tuple[QAbstractButton, ...], k: float = 1.0, captions: bool = True) -> None:
        """Buttons of the current scale, shrunk by `k` (<= 1) when the column is short; the captions only when there is room."""
        side, icon = round(px(BUTTON) * k), round(px(ICON) * k)
        for b in buttons:
            b.setFixedSize(round(px(BUTTON_W) * k), side)
            b.setIconSize(QSize(icon, icon))
        for cap, cell in zip(self.captions, self.cells, strict=True):
            cap.setVisible(captions)
            cap.setFixedHeight(px(CAPTION))
            cap.setFixedWidth(px(WIDTH - 8))      # the whole column minus its margins: a long caption is not cut
            cell.setFixedWidth(px(WIDTH - 8))
        self.badge.setFixedSize(px(BUTTON_W - 4), px(30))

    def _cell(self) -> int:
        """The height of one item with its caption."""
        return px(BUTTON) + px(CAPTION)

    def _overhead(self) -> int:
        """Height of everything but the items (margins, spacing, badge, separators)."""
        if not self.buttons:
            return 0
        items = sum(c.sizeHint().height() for c in self.cells) + self.lay.spacing() * len(self.cells)
        overhead: int = self.lay.sizeHint().height() - items
        return max(0, overhead)

    def minimumSizeHint(self) -> QSize:
        """The smallest column: the buttons at MIN_BUTTON without captions, so a short screen does not force a tall window."""
        return QSize(px(WIDTH), self._overhead() + len(self.buttons) * (px(MIN_BUTTON) + self.lay.spacing()))

    def _fit(self) -> None:
        """Keep the captions while the column is tall enough, else drop them and shrink the buttons (down to MIN_BUTTON)."""
        if not self.buttons:
            return
        n, free = len(self.buttons), self.height() - self._overhead()
        if free >= n * (self._cell() + self.lay.spacing()):
            self._size(tuple(self.buttons))
            return
        side = max(px(MIN_BUTTON), min(px(BUTTON), free // n - self.lay.spacing()))
        self._size(tuple(self.buttons), side / px(BUTTON), captions=False)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Fit the buttons to the new height."""
        super().resizeEvent(e)
        self._fit()

    def rescale(self) -> None:
        """The width, margins and button sizes for the current scale (TV mode changes it)."""
        self.setFixedWidth(px(WIDTH))
        self.lay.setContentsMargins(px(3), px(6), px(3), px(8))
        self.lay.setSpacing(px(4))
        self._size(tuple(self.buttons))
        self._fit()
