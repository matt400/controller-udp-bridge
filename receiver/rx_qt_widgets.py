"""Receiver: small window widgets.

A slider with a value (also inline in a row), a button with confirmation, an animated progress ring, a switch and
its row (``ToggleRow``, ``setting_row`` for any control, ``card`` for a framed block with a heading), a collapsible "Advanced" section, tabs
in a column on the left, a frame floating over the pad drawing (the live previews), a latency segment bar, the sender pill that
shows the sender device's battery.
"""
import html
import re
from dataclasses import dataclass
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, cast

from PySide6.QtCore import QDeadlineTimer
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QIcon, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap,
                           QResizeEvent, QWheelEvent)
from PySide6.QtWidgets import (QBoxLayout, QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLayout, QLayoutItem,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QStyle, QStyleOptionComboBox,
                               QStylePainter, QToolTip, QVBoxLayout, QWidget, QWidgetItem)

import rx_qt_battery as batt
import rx_qt_tokens as T
from rx_qt_style import ACCENT, ACCENT_HI, BAD, CARD_HI, CHARGE, DIM, FG, LINE, MUTED, OK, TRACK, WARN, px, set_prop

# words a section heading keeps as written here when it is turned into ordinary text (see ``sentence``)
NAMES = {n.upper(): n for n in ("DSU", "LAN", "PS", "TV", "PC", "HD", "HID", "UAC", "HMAC", "USB", "Bluetooth", "Windows", "Steam",
                                "HIDMaestro")}
ROW_MIN_H = 42                  # px at scale 1: every row of the PC editor (list, switch, slider) is at least this tall,
                                # so a column of mixed rows lines up


def label(text: str = "", role: str | None = None, wrap: bool = False) -> QLabel:
    """A label with plain text.

    Part of the content comes from the network (the sender, Bluetooth names, the pad id) - the default AutoText would
    render HTML tags in it.
    """
    lb = QLabel(text)
    lb.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        lb.setProperty("role", role)
    lb.setWordWrap(wrap)
    return lb


def plain_tip(text: str) -> str:
    """`text` as a tooltip that Qt shows exactly as written (line breaks and spaces kept).

    Qt guesses a tooltip's format (Qt::mightBeRichText): a tag anywhere on the first line makes it HTML, and an HTML
    tooltip loads the images it names - an <img src="file://host/share/x"> opens that path, which on Windows is an SMB
    connection that hands the user's NTLM hash to whoever runs the share. Every tooltip that can hold text from outside
    the receiver (the sender, Bluetooth names, git, error messages) goes through this: the text is escaped inside an
    explicit HTML wrapper, so the guess no longer matters.
    """
    return f"<qt style='white-space:pre-wrap'>{html.escape(text, quote=False)}</qt>" if text else ""


def tip_text(w: QWidget) -> str:
    """The text of ``w``'s tooltip as written (``plain_tip`` wraps it; this takes it out again), "" when it has none."""
    tip = w.toolTip()
    head, tail = "<qt style='white-space:pre-wrap'>", "</qt>"
    return html.unescape(tip[len(head):-len(tail)]) if tip.startswith(head) and tip.endswith(tail) else tip


def button(text: str, primary: bool = False, small: bool = False) -> QPushButton:
    """A push button with the `primary` / `small` style properties and a pointing-hand cursor."""
    b = QPushButton(text)
    b.setProperty("primary", primary)
    b.setProperty("small", small)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)    # keyboard / pad focus (TV mode); a mouse click does not leave it behind
    return b


def icon_button(name: str, tip_text: str, size: int = 20) -> QPushButton:
    """A button with only an icon (rx_qt_icons) and a tooltip - the side menu, the pad card."""
    from rx_qt_icons import icon
    b = button("")
    b.setProperty("iconic", True)
    b.setIcon(icon(name))
    b.setIconSize(QSize(px(size), px(size)))
    b.setToolTip(tip_text)
    b.setAccessibleName(accessible_name(tip_text))
    return b


def accessible_name(tip_text: str) -> str:
    """The short name of an icon-only control for a screen reader: its tooltip up to the explanation."""
    return tip_text.split(" - ", 1)[0].split("\n", 1)[0]


if TYPE_CHECKING:
    _WheelBase = QWidget        # see _FocusWheel
else:
    _WheelBase = object


class _FocusWheel(_WheelBase):
    """A mixin for value widgets (first base): the wheel changes the value only when focused, otherwise it scrolls the panel.

    A plain object at run time: two QWidget bases in one class crash PySide6. The type checker sees the widget it is mixed into.
    """

    def wheelEvent(self, e: QWheelEvent) -> None:
        """Pass the wheel on only to a focused widget; otherwise let it scroll the panel."""
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


def icon_label(name: str, size: int = 22) -> QLabel:
    """A pad button icon as a QLabel (the full name in the tooltip)."""
    from rx_qt_icons import pixmap, tip
    lb = QLabel()
    pm = pixmap(name, size * 2)
    pm.setDevicePixelRatio(2)          # sharp also with 150-200 % screen scaling
    lb.setPixmap(pm)
    lb.setFixedSize(size, size)
    lb.setToolTip(tip(name))
    return lb


@dataclass(frozen=True, slots=True)
class Note:
    """The explanation of an option: not a visible line but the tooltip of the row above it (see ``note``)."""

    text: str


def note(text: str) -> Note:
    """An option description for ``group``: it becomes the tooltip of the row before it (of the whole section when it comes first).

    The same text is also built as a hidden line in its old place: a pad has no mouse to hover with, so the window form
    used in full screen and in the Console layout shows these lines (``show_notes``) and nothing is lost there.
    """
    return Note(text)


def note_line(text: str) -> QLabel:
    """The hidden line of a description (see ``note``); ``show_notes`` shows it where hovering is not possible."""
    lb = label(text, "dim", wrap=True)
    lb.setProperty("note", True)
    lb.hide()
    return lb


def show_notes(root: QWidget) -> None:
    """Show the description lines under ``root`` (the window form that is driven by a pad, not by hovering)."""
    for lb in root.findChildren(QLabel):
        if lb.property("note"):
            lb.show()


def _add_tip(target: QWidget, text: str) -> None:
    """Append ``text`` to the tooltip of ``target``; the raw texts are kept so the tooltip is rebuilt as plain text each time."""
    notes: list[str] = target.property("notes") or []
    notes = [*notes, text]
    target.setProperty("notes", notes)
    target.setToolTip(plain_tip("\n\n".join(notes)))


def sentence(heading: str) -> str:
    """A section heading written in capitals as ordinary text ("SIEĆ I SERWER DSU" -> "Sieć i serwer DSU"), names kept as they are."""
    text = re.sub(r"\w+", lambda m: NAMES.get(m[0].upper(), m[0].lower()), heading)
    return text[:1].upper() + text[1:]


def group(title: str, *items: QWidget | QLayout | Note) -> QFrame:
    """A settings window section: a frame with a title and its content (widgets or layouts) one under another.

    A ``note`` is not drawn: its text is the tooltip of the item before it (all widgets of a layout), or of the whole section
    when it comes first, so the page shows only the options and the explanation appears on hover.
    """
    box = QFrame()
    box.setObjectName("group")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(14, 12, 14, 14)
    lay.setSpacing(10)
    if title:
        head = label(sentence(title), "h2", wrap=True)     # a long title wraps instead of widening the column
        head.setProperty("page", True)
        lay.addWidget(head)
    last: list[QWidget] = []
    for it in items:
        if isinstance(it, Note):
            for w in last or [box]:
                _add_tip(w, it.text)
            lay.addWidget(note_line(it.text))
        elif isinstance(it, QWidget):
            lay.addWidget(it)
            last = [it]
        else:
            lay.addLayout(it)
            last = [w for item in map(it.itemAt, range(it.count())) if item is not None and (w := item.widget()) is not None]
    return box


def card(title: str, frame: QFrame | None = None) -> tuple[QFrame, QVBoxLayout]:
    """A framed block of the Test view: a small caps heading, then the content added to the returned layout."""
    box = frame if frame is not None else QFrame()
    box.setObjectName("group")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(px(12), px(10), px(12), px(12))
    lay.setSpacing(px(8))
    lay.addWidget(label(title, "h2"))
    return box, lay


class _PairLayout(QLayout):
    """Two fields side by side, equal width; one under the other when the column is too narrow for both.

    A layout of its own (not a widget that switches direction when resized): the height follows the width through
    ``heightForWidth``, so the parent never works with a stale size, and the minimum width is that of the wider field,
    which lets a settings section stay narrow enough for three columns.
    """

    GAP = 12

    def __init__(self, a: QWidget, b: QWidget) -> None:
        """Hold both fields."""
        super().__init__()
        self._items = [QWidgetItem(a), QWidgetItem(b)]
        self.addChildWidget(a)
        self.addChildWidget(b)
        self.setContentsMargins(0, 0, 0, 0)

    def count(self) -> int:
        """Number of items (two)."""
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        """The item at ``index`` or None."""
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        """Remove and return the item at ``index``."""
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def addItem(self, item: QLayoutItem) -> None:
        """Items are fixed at construction; this only satisfies the interface."""

    def _stacked_at(self, width: int) -> bool:
        """Whether the fields go one under the other at this width."""
        return bool(width < sum(it.minimumSize().width() for it in self._items) + self.GAP)

    @staticmethod
    def _height(item: QLayoutItem, width: int) -> int:
        """The height a field wants at this width (a wrapped caption grows when the field gets narrower)."""
        return int(item.heightForWidth(width) if item.hasHeightForWidth() else item.sizeHint().height())

    def hasHeightForWidth(self) -> bool:
        """The height depends on the direction, which depends on the width."""
        return True

    def heightForWidth(self, width: int) -> int:
        """The height in the direction chosen for ``width``."""
        a, b = self._items
        if self._stacked_at(width):
            return self._height(a, width) + self._height(b, width) + self.GAP
        half = (width - self.GAP) // 2
        return max(self._height(a, half), self._height(b, half))

    def sizeHint(self) -> QSize:
        """The side-by-side size."""
        a, b = self._items[0].sizeHint(), self._items[1].sizeHint()
        return QSize(a.width() + b.width() + self.GAP, max(a.height(), b.height()))

    def minimumSize(self) -> QSize:
        """The wider field's width: narrower than that they cannot go, but they can stack."""
        a, b = self._items[0].minimumSize(), self._items[1].minimumSize()
        return QSize(max(a.width(), b.width()), max(a.height(), b.height()))

    def setGeometry(self, rect: QRect) -> None:
        """Place the fields, equal width, tops aligned."""
        super().setGeometry(rect)
        a, b = self._items
        if self._stacked_at(rect.width()):
            ha = self._height(a, rect.width())
            a.setGeometry(QRect(rect.x(), rect.y(), rect.width(), ha))
            b.setGeometry(QRect(rect.x(), rect.y() + ha + self.GAP, rect.width(), self._height(b, rect.width())))
            return
        half = (rect.width() - self.GAP) // 2
        a.setGeometry(QRect(rect.x(), rect.y(), half, self._height(a, half)))
        b.setGeometry(QRect(rect.x() + half + self.GAP, rect.y(), half, self._height(b, half)))


def pair(a: QWidget, b: QWidget) -> QLayout:
    """Two fields side by side, equal width (one under the other in a narrow column)."""
    return _PairLayout(a, b)


def left(widget: QWidget) -> QHBoxLayout:
    """A widget (e.g. a small button) at its natural width, at the left edge - not stretched over the whole row."""
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(widget)
    row.addStretch(1)
    return row


class _OptionLayout(_PairLayout):
    """The caption on the left, the control at its own width on the right; the control under the caption when both do not fit."""

    MARGINS = (12, 6, 10, 6)     # left, top, right, bottom [px at scale 1]
    CAPTION_W = 130              # a caption beside its control never gets narrower than this (it wraps) [px at scale 1]

    def __init__(self, caption: QWidget, control: QWidget, stacked: bool) -> None:
        """``stacked`` keeps the control under the caption, as wide as the row (a path, a list, the screen map)."""
        super().__init__(caption, control)
        self._stacked = stacked

    def _frame(self) -> tuple[int, int]:
        """The horizontal and the vertical margins together."""
        left, top, right, bottom = map(px, self.MARGINS)
        return left + right, top + bottom

    def _stacked_at(self, width: int) -> bool:
        """Whether the control goes under the caption in ``width`` (without the margins)."""
        caption = min(px(self.CAPTION_W), self._items[0].sizeHint().width())
        return self._stacked or bool(width < caption + self.GAP + self._items[1].sizeHint().width())

    def _beside(self, width: int) -> int:
        """The width left for the caption next to the control."""
        return int(width - self.GAP - self._items[1].sizeHint().width())

    def heightForWidth(self, width: int) -> int:
        """The height in the direction chosen for ``width``, never less than a switch row."""
        a, b = self._items
        across, down = self._frame()
        inner = width - across
        if self._stacked_at(inner):
            need = self._height(a, inner) + px(6) + self._height(b, inner)
        else:
            need = max(self._height(a, self._beside(inner)), b.sizeHint().height())
        return max(px(ROW_MIN_H), need + down)

    def sizeHint(self) -> QSize:
        """Side by side, or the stack."""
        across, _down = self._frame()
        a, b = self._items[0].sizeHint(), self._items[1].sizeHint()
        width = max(a.width(), b.width()) if self._stacked else a.width() + self.GAP + b.width()
        return QSize(width + across, self.heightForWidth(width + across))

    def minimumSize(self) -> QSize:
        """The wider of the two: narrower than that they cannot go, but they can stack."""
        across, _down = self._frame()
        return QSize(max(it.minimumSize().width() for it in self._items) + across, px(ROW_MIN_H))

    def setGeometry(self, rect: QRect) -> None:
        """Place both, centred on the row's middle line when side by side."""
        QLayout.setGeometry(self, rect)
        a, b = self._items
        left, top, right, bottom = map(px, self.MARGINS)
        r = rect.adjusted(left, top, -right, -bottom)
        if self._stacked_at(r.width()):
            ha = self._height(a, r.width())
            a.setGeometry(QRect(r.x(), r.y(), r.width(), ha))
            width = r.width() if self._stacked else min(r.width(), b.sizeHint().width())
            b.setGeometry(QRect(r.x(), r.y() + ha + px(6), width, r.height() - ha - px(6)))
            return
        beside, size = self._beside(r.width()), b.sizeHint()
        a.setGeometry(QRect(r.x(), r.y(), beside, r.height()))
        b.setGeometry(QRect(r.x() + r.width() - size.width(), r.y() + (r.height() - size.height()) // 2, size.width(), size.height()))


def option(caption: str, control: QWidget, stacked: bool = False) -> QFrame:
    """One option of the settings window: a row like ToggleRow's, the caption on the left and the control on the right."""
    row = QFrame()
    row.setObjectName("row")
    row.setLayout(_OptionLayout(label(caption, wrap=True), control, stacked))
    return row


def field(caption: str, widget: QWidget) -> QWidget:
    """A small caption above a widget (as in the browser editor)."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lay.addWidget(label(caption, "dim", wrap=True))
    lay.addWidget(widget)
    return w


def setting_row(caption: str, control: QWidget, tip: str = "") -> QFrame:
    """One row of the PC editor: the caption on the left, the control (a list, a button) on the right; ``tip`` shows on hover."""
    row = QFrame()
    row.setObjectName("row")
    row.setMinimumHeight(px(ROW_MIN_H))
    lay = QHBoxLayout(row)
    lay.setContentsMargins(px(12), px(4), px(8), px(4))
    lay.setSpacing(px(10))
    lay.addWidget(label(caption, wrap=True), 1)
    control.setMinimumWidth(px(140))
    control.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    lay.addWidget(control)
    if tip:
        row.setToolTip(plain_tip(tip))
    return row


class Switch(QCheckBox):
    """An on / off switch: a pill with a knob. A QCheckBox underneath, so ``toggled``, ``isChecked`` and ``setChecked`` work as usual."""

    W, H = 36, 20

    def __init__(self) -> None:
        """An unchecked switch that takes the keyboard / pad focus like a button."""
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        """The pill at the current scale."""
        return QSize(px(self.W), px(self.H))

    def hitButton(self, pos: QPoint) -> bool:
        """The whole pill reacts, not just the (invisible) indicator."""
        return bool(self.rect().contains(pos))

    def paintEvent(self, e: QPaintEvent) -> None:
        """The track (accent when on), the knob and a ring while focused."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, live = self.isChecked(), self.isEnabled()
        track = QColor(ACCENT if on else LINE)
        if not live:
            track = QColor(MUTED if on else LINE)
            track.setAlphaF(0.6)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T.WHITE), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.right() - 3 - d if on else r.left() + 3
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.WHITE) if live else QColor(DIM))
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))


class ToggleRow(QFrame):
    """A row of the PC editor with a switch: the caption on the left, the switch on the right (a click anywhere on the row toggles it).

    Has the QCheckBox calls the editor pages use (``toggled``, ``isChecked``, ``setChecked``, ``click``), so it replaces one as it is.
    """

    toggled = Signal(bool)

    def __init__(self, caption: str, tip: str = "") -> None:
        """A row with the caption and a switch (off); ``tip`` = the description on hover."""
        super().__init__()
        self.setObjectName("row")
        self.setMinimumHeight(px(ROW_MIN_H))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.title = label(caption, wrap=True)
        self.switch = Switch()
        self.pic = QLabel()                    # the small picture in front of the caption (setIcon), hidden without one
        self.pic.hide()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(px(12), px(6), px(10), px(6))
        lay.setSpacing(px(10))
        lay.addWidget(self.pic)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.switch)
        self.switch.toggled.connect(self.toggled)
        if tip:
            self.setToolTip(plain_tip(tip))

    def isChecked(self) -> bool:
        """Whether the switch is on."""
        return bool(self.switch.isChecked())

    def toggle(self) -> None:
        """Flip the switch (as QCheckBox.toggle)."""
        self.switch.toggle()

    def setIcon(self, ic: QIcon) -> None:
        """Show an icon in front of the caption (as QCheckBox.setIcon)."""
        self.pic.setPixmap(ic.pixmap(px(20), px(20)))
        self.pic.show()

    def text(self) -> str:
        """The caption."""
        return self.title.text()

    def setChecked(self, on: bool) -> None:
        """Set the switch (emits ``toggled`` when it changed, unless signals are blocked on this row)."""
        self.switch.setChecked(on)

    def click(self) -> None:
        """Toggle as a click would."""
        self.switch.click()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        """A click on the caption toggles too (the switch itself is a small target)."""
        if e.button() == Qt.MouseButton.LeftButton and self.isEnabled() and self.rect().contains(e.position().toPoint()):
            self.switch.click()
        super().mouseReleaseEvent(e)


def input_items(names: Iterable[str], text: bool = False) -> list[tuple[str, str, str]]:
    """Pad inputs as list items: the button icon (the full name in the tooltip); text=True adds the name next to it."""
    from rx_qt_icons import tip
    return [(n, tip(n) if text else "", n) for n in names]


class Combo(QComboBox):
    """A list with values (userData) - selecting by value, not by index; set_data emits no signals.

    An item: (value, text) or (value, text, icon) - the icon is a name from rx_qt_icons (a pad button etc.).
    """

    changed = Signal(object)     # the new value (userData)

    def __init__(self, items: Iterable[tuple[Any, ...]] = ()) -> None:
        """Build the list from `items`; `changed` fires only on user selection (activated), the tooltip follows the current item."""
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)    # the focus ring means keyboard / pad, as on buttons
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)  # repaint the chevron when the mouse enters or leaves
        self.setPlaceholderText("—")                    # shown while there is nothing to choose
        self.setIconSize(QSize(22, 22))
        # as wide as its longest item (not the whole row); a narrow layout may still squeeze it - the text is then elided
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.setMinimumContentsLength(6)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_items(items)
        self.activated.connect(lambda i: self.changed.emit(self.itemData(i)))
        self.currentIndexChanged.connect(lambda i: self.setToolTip(self.itemData(i, Qt.ItemDataRole.ToolTipRole) or ""))

    def set_items(self, items: Iterable[tuple[Any, ...]]) -> None:
        """Replace all items without emitting signals; an item with an icon also gets that icon's tooltip."""
        from rx_qt_icons import icon, tip
        self.blockSignals(True)
        self.clear()
        for value, text, *ic in items:
            if ic and ic[0]:
                self.addItem(icon(ic[0]), text, value)
                self.setItemData(self.count() - 1, tip(ic[0]), Qt.ItemDataRole.ToolTipRole)
            else:
                self.addItem(text, value)
        self.setCurrentIndex(0 if self.count() else -1)     # with a placeholder Qt does not pick the first item by itself
        self.blockSignals(False)
        self.setToolTip(self.itemData(self.currentIndex(), Qt.ItemDataRole.ToolTipRole) or "")

    def set_data(self, value: Any) -> None:
        """Select the item with this value (the first one if absent) without emitting signals."""
        i = self.findData(value)
        self.blockSignals(True)
        self.setCurrentIndex(i if i >= 0 else 0)
        self.blockSignals(False)
        self.setToolTip(self.itemData(self.currentIndex(), Qt.ItemDataRole.ToolTipRole) or "")

    def wheelEvent(self, e: QWheelEvent) -> None:
        """Ignore the wheel: it should scroll the panel, not change the list under the cursor."""
        e.ignore()

    def showPopup(self) -> None:
        """Open the list and turn the chevron up. Qt closes it on Escape and on a click outside."""
        super().showPopup()
        self.update()

    def hidePopup(self) -> None:
        """Close the list and turn the chevron back."""
        super().hidePopup()
        self.update()

    def is_open(self) -> bool:
        """Whether the list is showing."""
        return bool(self.view().isVisible())

    def paintEvent(self, e: QPaintEvent) -> None:
        """The styled box, the current item on the left, then the chevron.

        A style sheet that sizes the drop-down leaves Qt with no arrow of its own, and Qt draws the text on the left, so the
        box is drawn without text and the icon and the text are placed here.
        """
        sp = QStylePainter(self)
        opt = QStyleOptionComboBox()
        self.initStyleOption(opt)
        text, icon = opt.currentText, QIcon(opt.currentIcon)     # a copy: the option's own icon is cleared just below
        opt.currentText, opt.currentIcon = "", QIcon()
        sp.drawComplexControl(QStyle.ComplexControl.CC_ComboBox, opt)
        field = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, opt, QStyle.SubControl.SC_ComboBoxEditField, self)
        field.setRight(self.width() - px(24))               # the chevron's strip stays free
        if not self.isEnabled():
            colour = MUTED
        else:
            colour = ACCENT_HI if self.is_open() or self.hasFocus() else FG if self.underMouse() else DIM
        sp.setPen(QColor(MUTED if not self.isEnabled() else FG))
        if not icon.isNull():
            side = self.iconSize().height()
            icon.paint(sp, QRect(field.left(), field.center().y() - side // 2, side, side),
                       mode=QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled)
            field.setLeft(field.left() + side + px(6))
        shown = text if text else self.placeholderText() if self.currentIndex() < 0 else ""
        sp.drawText(field, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    QFontMetrics(self.font()).elidedText(shown, Qt.TextElideMode.ElideRight, field.width()))
        sp.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(colour), max(1.5, px(2) * 0.9))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        sp.setPen(pen)
        x, y, r = self.width() - px(15), self.height() / 2, px(4)
        tip = -r / 2 if self.is_open() else r / 2
        sp.drawPolyline([QPointF(x - r, y - tip), QPointF(x, y + tip), QPointF(x + r, y - tip)])


class _Slider(_FocusWheel, QSlider):
    """A slider that reacts to the wheel only when focused, so scrolling a panel does not change values."""


class SliderRow(QFrame):
    """A caption + value above a slider (or, ``inline``, one row of the PC editor: caption, slider and value side by side).

    Values are in display units; unit: "%", "x" (e.g. 1.25×), "ms" or "".
    """

    changed = Signal(float)      # only after a user move, not after set()

    def __init__(self, caption: str, lo: float, hi: float, step: float, unit: str = "", fmt: Callable[[float], str] | None = None,
                 inline: bool = False) -> None:
        """A slider over lo..hi (display units) in steps of `step`; `fmt` replaces the unit in the value text."""
        super().__init__()
        self.lo, self.step, self.unit, self.fmt = lo, step, unit, fmt   # fmt(v) -> the value text (instead of unit)
        self.title, self.val = label(caption, None, wrap=True), label("", "val")
        self.hi = hi
        self._loaded: float | None = None       # the value from set() until the slider moves: it can lie between two steps
        self.slider = _Slider(Qt.Orientation.Horizontal)
        self.slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.slider.setRange(0, round((hi - lo) / step))
        self.slider.valueChanged.connect(self._moved)
        if inline:
            self.setObjectName("row")
            self.setMinimumHeight(px(ROW_MIN_H))
            row = QHBoxLayout(self)
            row.setContentsMargins(px(12), px(5), px(10), px(5))
            row.setSpacing(px(10))
            self.slider.setMinimumWidth(px(84))
            self.slider.setMaximumWidth(px(100))
            self.val.setMinimumWidth(px(46))
            self.val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(self.title, 1)
            row.addWidget(self.slider)
            row.addWidget(self.val)
            return
        self.setObjectName("row")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(12), px(6), px(12), px(6))
        lay.setSpacing(px(2))
        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(self.val)
        lay.addLayout(top)
        lay.addWidget(self.slider)

    def _text(self, v: float) -> str:
        """The displayed value text: from fmt, or by unit."""
        if self.fmt is not None:
            return self.fmt(v)
        if self.unit == "x":
            return f"{v:.2f}×"
        return f"{round(v)}%" if self.unit == "%" else f"{round(v)} {self.unit}".rstrip()

    def value(self) -> float:
        """The current value in display units: as loaded while the slider was not moved, else lo + position * step."""
        if self._loaded is not None:
            return self._loaded
        v: float = self.lo + self.slider.value() * self.step
        return v

    def set(self, v: float) -> None:
        """Set the value without emitting `changed` and refresh the label."""
        self.slider.blockSignals(True)
        self.slider.setValue(round((v - self.lo) / self.step))
        self.slider.blockSignals(False)
        self._loaded = min(max(v, self.lo), self.hi)
        self.val.setText(self._text(self.value()))

    def _moved(self, _pos: int) -> None:
        """User moved the slider: refresh the label and emit `changed`."""
        self._loaded = None
        v = self.value()
        self.val.setText(self._text(v))
        self.changed.emit(v)


class ConfirmButton(QPushButton):
    """A button that needs a second click within a few seconds (instead of a dialog).

    The first click changes the label and turns it red, the second emits `confirmed`. iconic: icon only, the label
    appears once armed.
    """

    confirmed = Signal()

    def __init__(self, text: str, armed: str = "Sure?", timeout_ms: int = 3000, small: bool = False,
                 iconic: str | None = None, tip: str = "", compact: bool = False, guard_ms: int = 0) -> None:
        """`iconic` = an icon name: an icon-only button whose text becomes the tooltip (`tip` overrides it).

        `compact` is for a narrow strip (the side menu): the button never grows a label. Armed, it turns red and the question
        shows as a tooltip next to it; set_label() puts a status text in the tooltip instead of on the button.
        `guard_ms`: a second click sooner than this after arming is ignored, so a double click does not confirm.
        """
        self._guard = QDeadlineTimer()
        self._guard_ms = guard_ms
        super().__init__("" if iconic else text)
        self._text, self._armed = ("" if iconic else text), armed
        self.compact = compact
        self.label_text = ""
        if compact:
            self.setProperty("compact", True)
        self.setProperty("small", small)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if iconic:
            from rx_qt_icons import icon
            self.setProperty("iconic", True)
            self.setIcon(icon(iconic))
            self.setIconSize(QSize(px(20), px(20)))
            self.setToolTip(tip or text)
            self.setAccessibleName(accessible_name(tip or text))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(timeout_ms)
        self._timer.timeout.connect(self.disarm)
        self.clicked.connect(self._click)

    @property
    def caption(self) -> str:
        """The button's normal text (also while it is armed)."""
        return self._text or self.toolTip()

    @property
    def armed_text(self) -> str:
        """What the button says once armed ("Sure?")."""
        return self._armed

    def _click(self) -> None:
        """First click arms the button and starts the timer; a click while armed confirms."""
        if self._timer.isActive():
            if not self._guard.hasExpired():
                return
            self.disarm()
            self.confirmed.emit()
        else:
            self._guard.setRemainingTime(self._guard_ms)
            if self.compact:
                QToolTip.showText(self.mapToGlobal(QPoint(self.width(), 0)), self._armed, self, QRect(), self._timer.interval())
            else:
                self.setText(self._armed)
            set_prop(self, "armed", True)
            self._timer.start()

    def set_label(self, text: str) -> None:
        """A status text for the button (e.g. "Updating... 40%"): on the button, or in its tooltip when compact."""
        self.label_text = text
        if self.compact:
            self.setToolTip(text)
        else:
            self.setText(text)

    def disarm(self) -> None:
        """Back to the normal label and style (also called by the timeout)."""
        self._timer.stop()
        if self.compact:
            QToolTip.hideText()
        else:
            self.setText(self._text)
        self.label_text = ""
        set_prop(self, "armed", False)


class ProgressRing(QObject):
    """An animated ring as a button's icon: a track, an arc for the percent and a bright head that keeps turning.

    The percent only moves at fixed stages (the update), so the turning head is what shows that the work has not hung.
    The icon is redrawn by a timer (a pixmap per frame, cheap at this size); stop() puts the original icon back.
    """

    FRAME_MS = 33
    STEP_DEG = 10          # the head's turn per frame
    HEAD_DEG = 50          # the head's length

    def __init__(self, btn: QPushButton) -> None:
        """Attach to `btn` (the ring is drawn at its icon size); nothing changes until start()."""
        super().__init__(btn)
        self.btn, self._saved, self._pct, self._angle = btn, QIcon(), 0, 0
        self._timer = QTimer(self)
        self._timer.setInterval(self.FRAME_MS)
        self._timer.timeout.connect(self._tick)

    def running(self) -> bool:
        """Whether the ring is shown (between start() and stop())."""
        return self._timer.isActive()

    def start(self) -> None:
        """Replace the button's icon with the ring; a second call only restarts the percent (the original icon is kept)."""
        if not self.running():
            self._saved = self.btn.icon()
            self._timer.start()
        self._pct = 0
        self._tick()

    def stop(self) -> None:
        """Back to the button's own icon."""
        if self.running():
            self._timer.stop()
            self.btn.setIcon(self._saved)

    def set_value(self, pct: int) -> None:
        """The percent (0-100) the arc covers."""
        self._pct = max(0, min(100, pct))

    def _tick(self) -> None:
        """Turn the head one step and draw the next frame."""
        self._angle = (self._angle + self.STEP_DEG) % 360
        self.btn.setIcon(QIcon(self._frame(self.btn.iconSize().width())))

    def _frame(self, size: int) -> QPixmap:
        """Draw one frame at 2x so it stays sharp on scaled screens: the track, the percent arc, the turning head."""
        pm = QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = max(2.0, size / 7)
        rect = QRectF(w / 2, w / 2, size - w, size - w)
        pen = QPen(QColor(TRACK), w)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawEllipse(rect)
        pen.setColor(QColor(ACCENT_HI))
        p.setPen(pen)
        if self._pct:                                        # Qt angles: 1/16 degree, 0 = 3 o'clock, positive = counter-clockwise
            p.drawArc(rect, 90 * 16, -round(self._pct * 3.6 * 16))
        pen.setColor(QColor(OK))
        p.setPen(pen)
        p.drawArc(rect, (90 - self._angle) * 16, -self.HEAD_DEG * 16)
        p.end()
        return pm


class Collapsible(QWidget):
    """A section with a clickable header ("▾ TILT: BASICS"): expanded by default, so every option is in view and the panel scrolls.

    The user can fold what they do not need; set_open(True) from code shows a section again (e.g. when something in it was changed).
    """

    toggled = Signal(bool)

    def __init__(self, title: str, *items: QWidget | QLayout, opened: bool = True) -> None:
        """Wrap `items` (widgets or layouts) under a clickable header; `opened` = initially expanded (the default)."""
        super().__init__()
        self._title = title
        self.head = QPushButton()
        self.head.setObjectName("fold")
        self.head.setCursor(Qt.CursorShape.PointingHandCursor)
        self.head.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.body = QWidget()
        self.head.clicked.connect(lambda: self.set_open(not self.body.isVisibleTo(self)))
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(0, 2, 0, 0)
        bl.setSpacing(10)
        for it in items:
            if isinstance(it, QWidget):
                bl.addWidget(it)
            else:
                bl.addLayout(it)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.head)
        lay.addWidget(self.body)
        self.set_open(opened)

    def is_open(self) -> bool:
        """Whether the body is shown."""
        return self.body.isVisibleTo(self)

    def set_open(self, on: bool) -> None:
        """Show / hide the body, update the arrow in the header and emit `toggled`."""
        on = bool(on)
        self.body.setVisible(on)
        self.head.setText(("▾  " if on else "▸  ") + self._title)
        self.toggled.emit(on)


class SideTabs(QWidget):
    """Tabs in a column on the left (horizontal text, one under another) with the pages stacked on the right.

    A QTabWidget on the West side turns the text sideways; this has the few QTabWidget methods the settings window uses
    (addTab, count, currentIndex, setCurrentIndex, indexOf, tabText, tabIcon, currentChanged), so it is a drop-in.
    The tabs are buttons, so a keyboard / pad (TV mode) moves between them like between any buttons.
    """

    currentChanged = Signal(int)      # noqa: N815 - the QTabWidget signal name, so the settings window code stays as it was
    NAV_W = 196

    def __init__(self) -> None:
        """An empty column of tabs next to an empty stack of pages."""
        super().__init__()
        self._buttons: list[QPushButton] = []
        self._group = QButtonGroup(self)
        self._stack = QStackedWidget()
        self._nav = QVBoxLayout()
        self._nav.setContentsMargins(0, 0, px(10), 0)    # room for the column's scroll bar
        self._nav.setSpacing(4)
        self._nav.addStretch(1)
        nav = QWidget()
        nav.setLayout(self._nav)
        # the tab column scrolls on a short window: twelve tabs set a minimum height that pushed the log below the window edge
        self._nav_area = QScrollArea()
        self._nav_area.setWidgetResizable(True)
        self._nav_area.setFrameShape(QFrame.Shape.NoFrame)
        self._nav_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._nav_area.setFixedWidth(px(self.NAV_W))
        self._nav_area.setWidget(nav)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(14))
        lay.addWidget(self._nav_area)
        self._title = label("", "title")           # the name of the page over it: which of the twelve tabs this is
        right = QVBoxLayout()
        right.setContentsMargins(0, px(8), 0, 0)
        right.setSpacing(px(2))
        right.addWidget(self._title)
        right.addWidget(self._stack, 1)
        lay.addLayout(right, 1)

    def addTab(self, page: QWidget, icon: QIcon, text: str) -> int:
        """Append a tab (the first one becomes the current one) -> its index."""
        b = QPushButton(text)
        b.setIcon(icon)
        b.setIconSize(QSize(px(20), px(20)))
        b.setCheckable(True)
        b.setProperty("nav", "true")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        index = len(self._buttons)
        b.clicked.connect(lambda _c=False, i=index: self.setCurrentIndex(i))
        b.installEventFilter(self)                 # a tab reached by the keyboard / pad is scrolled into view
        self._group.addButton(b)
        self._buttons.append(b)
        self._nav.insertWidget(index, b)           # above the stretch that keeps the tabs at the top
        self._stack.addWidget(page)
        if index == 0:
            b.setChecked(True)
            self._title.setText(text)
        return index

    def count(self) -> int:
        """The number of tabs."""
        return len(self._buttons)

    def currentIndex(self) -> int:
        """The index of the shown page."""
        return self._stack.currentIndex()

    def setCurrentIndex(self, i: int) -> None:
        """Show page `i`, check its tab and emit `currentChanged` when it differs from the shown one."""
        if not 0 <= i < len(self._buttons):
            return
        self._buttons[i].setChecked(True)
        if i != self._stack.currentIndex():
            self._stack.setCurrentIndex(i)
            self._title.setText(self.tabText(i))
            self.currentChanged.emit(i)

    def page(self, i: int) -> QWidget:
        """The page of tab `i`."""
        return cast(QWidget, self._stack.widget(i))

    def indexOf(self, page: QWidget) -> int:
        """The index of the tab holding `page`, -1 when there is none."""
        return self._stack.indexOf(page)

    def tabText(self, i: int) -> str:
        """The caption of tab `i`."""
        text: str = self._buttons[i].text()
        return text

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """A tab button that gets the focus is scrolled into the visible part of the column."""
        if e.type() == QEvent.Type.FocusIn and isinstance(obj, QWidget):
            self._nav_area.ensureWidgetVisible(obj, 0, px(8))
        handled: bool = super().eventFilter(obj, e)
        return handled

    def tabIcon(self, i: int) -> QIcon:
        """The icon of tab `i`."""
        icon: QIcon = self._buttons[i].icon()
        return icon


class CornerFrame(QFrame):
    """A frame floating over the top-right corner of `pad` (the pad drawing); it follows the drawing's resizes.

    The live previews of the Gyro tab (tilt, gyro aim) are built on it. `y_offset` moves the frame down, so that a second
    preview can sit under the first one instead of covering it.
    """

    def __init__(self, pad: QWidget, gap: int = 12) -> None:
        """Create the (not yet placed) frame as a child of `pad`; `gap` = the distance to the corner [px]."""
        super().__init__(pad)
        self.pad, self.gap, self.y_offset = pad, gap, 0
        pad.installEventFilter(self)       # keep the corner when the drawing is resized

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Keep the frame in the corner when the pad drawing is resized."""
        if obj is self.pad and event.type() == QEvent.Type.Resize:
            self.place()
        return False

    def place(self) -> None:
        """Fit to its content and move to the top-right corner of the pad drawing (below `y_offset`)."""
        self.adjustSize()
        self.move(self.pad.width() - self.width() - self.gap, self.gap + self.y_offset)

    def set_offset(self, y: int) -> None:
        """Move the frame `y` px down from the corner (no-op when it is there already)."""
        if y != self.y_offset:
            self.y_offset = y
            self.place()


PREVIEW_W, PREVIEW_GAP, PREVIEW_VIEW_PX = 360, 12, 110     # the floating previews: width, gap to the pad drawing's corner, view size [px]
PREVIEW_IDLE = "#8e96ab"                                    # the output marker while the feature does not steer


class PreviewFrame(CornerFrame):
    """A live preview over the pad drawing (tilt, gyro aim): the view on the left, a title, numbers and a status line on the right."""

    def __init__(self, pad: QWidget, view: QWidget, title: str) -> None:
        """Create the (hidden) preview of `view` floating over the pad drawing `pad`."""
        super().__init__(pad, PREVIEW_GAP)
        self.setObjectName("group")
        self._texts: tuple[str, str] | None = None     # the texts last laid out (the size is recomputed only when they change)
        lay = QHBoxLayout(self)             # compact: the view on the left, the texts on the right - fits above the pad drawing
        lay.setContentsMargins(10, 8, 12, 8)
        lay.setSpacing(10)
        self.view = view
        self.numbers = label("", "dim", wrap=True)
        self.status = label("", "dim", wrap=True)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(label(title, "h2"))
        texts.addWidget(self.numbers)
        texts.addWidget(self.status)
        texts.addStretch(1)
        lay.addWidget(view)
        lay.addLayout(texts, 1)
        self.setFixedWidth(PREVIEW_W)
        self.hide()

    def reveal(self) -> bool:
        """Show the preview on top; True when it was hidden until now (it needs a re-layout)."""
        if self.isVisible():
            return False
        self.show()
        self.raise_()
        return True

    def set_texts(self, numbers: str, status: str, fresh: bool) -> None:
        """Show the texts; re-layout only for new texts or a fresh show (a pad resize is handled by the event filter)."""
        if (numbers, status) != self._texts:
            self._texts = (numbers, status)
            self.numbers.setText(numbers)
            self.status.setText(status)
            fresh = True
        if fresh:
            self.place()


def draw_output_marker(p: QPainter, at: QPointF, driving: bool) -> None:
    """The stick output of a preview: a ring with a cross, green while the feature steers."""
    p.setPen(QPen(QColor(OK if driving else PREVIEW_IDLE), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(at, 7, 7)
    p.drawLine(QPointF(at.x() - 11, at.y()), QPointF(at.x() + 11, at.y()))
    p.drawLine(QPointF(at.x(), at.y() - 11), QPointF(at.x(), at.y() + 11))

class SegmentBar(QWidget):
    """A thin bar of coloured segments (latency components): a segment's width = its share of the total."""

    def __init__(self, height: int = 6) -> None:
        """An empty bar `height` px high."""
        super().__init__()
        self.setFixedHeight(height)
        self.parts: tuple[tuple[float, str], ...] = ()

    def sizeHint(self) -> QSize:
        """A wide, flat default size."""
        return QSize(120, self.height())

    def set(self, parts: Iterable[tuple[float, str]]) -> None:
        """Parts = [(value, colour)]; an empty list = the track only."""
        parts = tuple((max(0.0, v), c) for v, c in parts)
        if parts != self.parts:
            self.parts = parts
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Clip to a rounded track, then paint each segment proportionally (a 1.5 px gap between segments)."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        track = QPainterPath()
        track.addRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        p.setClipPath(track)
        p.fillRect(QRectF(0, 0, w, h), QColor(LINE))
        total = sum(v for v, _ in self.parts)
        x = 0.0
        for k, (v, color) in enumerate(self.parts):
            seg = w * v / total if total > 0 else 0
            last = k == len(self.parts) - 1
            p.fillRect(QRectF(x, 0, seg if last else max(0.0, seg - 1.5), h), QColor(color))
            x += seg


class BatteryPill(QLabel):
    """The sender pill: a status dot with a soft halo, "Sender online" with the version dimmed, and the device's battery.

    The text is set with setText ("●  Sender online  ·  a1b2c3d"); the leading dot character is drawn as a real dot in the
    level colour (the "level" property: ok / warn / bad) and the part after " · " is dimmed. With a battery (pct not None)
    a divider, the battery glyph (rx_qt_battery) and the percentage follow; while charging the glyph's light runs - on the
    shared charge clock, which pauses while a game is in the foreground. The pill paints everything itself.
    """

    def __init__(self, animate: Callable[[], bool] = lambda: True) -> None:
        """A pill without a battery; ``animate`` is kept for callers - the charge clock itself skips frames during a game."""
        super().__init__("")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName("pill")
        self._animate = animate
        self._pct: int | None = None
        self._color = QColor(OK)
        self._charging = False

    def set_battery(self, pct: int | None, color: Any = OK, charging: bool = False) -> None:
        """Show the charge level (None = no battery); repaints only when something changed."""
        color = QColor(color)
        if (pct, color, charging) == (self._pct, self._color, self._charging):
            return
        self._pct, self._color, self._charging = pct, color, charging
        set_prop(self, "battery", pct is not None)
        batt.CLOCK.watch(self, bool(charging and pct is not None and pct < batt.FULL))
        self.updateGeometry()
        self.update()

    def animating(self) -> bool:
        """Whether the battery's light is running (charging and not full)."""
        return self._charging and self._pct is not None and self._pct < batt.FULL

    def _parts(self) -> tuple[str, str]:
        """The label and the dimmed tail (after the first " · "), without the leading dot character."""
        text = self.text().lstrip("●○ ").strip()
        head, sep, tail = text.partition("·")
        return head.strip(), tail.strip() if sep else ""

    def _font(self, bold: bool) -> QFont:
        """The pill's font (the QSS size), bold for the label."""
        f = QFont(self.font())
        f.setBold(bold)
        return f

    def sizeHint(self) -> QSize:
        """The dot, the label, the tail, the battery part and the paddings."""
        head, tail = self._parts()
        bold, thin = QFontMetrics(self._font(True)), QFontMetrics(self._font(False))
        w = px(10 + 8 + 8) + bold.horizontalAdvance(head) + (px(8) + thin.horizontalAdvance(tail) if tail else 0) + px(12)
        if self._pct is not None:
            w += px(10 + 1 + 10 + 26 + 5) + bold.horizontalAdvance("100%")
        return QSize(w, max(px(26), bold.height() + px(8)))

    def minimumSizeHint(self) -> QSize:
        """Never cut: as wide as the size hint."""
        return self.sizeHint()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The pill, the dot with its halo, the texts and the battery part."""
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        level = str(self.property("level") or "ok")
        dot_c = QColor({"warn": WARN, "bad": BAD}.get(level, OK))
        p.setPen(QPen(QColor(LINE), 1))
        p.setBrush(QColor(CARD_HI))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        cy = box.center().y()
        halo = QColor(dot_c)
        halo.setAlpha(60)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(box.x() + px(14), cy), px(6), px(6))
        p.setBrush(dot_c)
        p.drawEllipse(QPointF(box.x() + px(14), cy), px(3.5), px(3.5))
        head, tail = self._parts()
        x = box.x() + px(26)
        p.setFont(self._font(True))
        p.setPen(QColor(FG if level != "bad" else BAD))
        w = QFontMetrics(self._font(True)).horizontalAdvance(head)
        p.drawText(QRectF(x, box.y(), w + 2, box.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, head)
        x += w + px(8)
        if tail:
            p.setFont(self._font(False))
            p.setPen(QColor(WARN if level == "warn" else DIM))
            tw = QFontMetrics(self._font(False)).horizontalAdvance(tail)
            p.drawText(QRectF(x, box.y(), tw + 2, box.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, tail)
            x += tw + px(8)
        if self._pct is not None:
            x += px(2)
            p.setPen(QPen(QColor(LINE), 1))
            p.drawLine(QPointF(x, box.y() + px(6)), QPointF(x, box.bottom() - px(6)))
            x += px(10)
            colour = QColor(CHARGE) if self._charging else self._color
            batt.paint_battery(p, QRectF(x, cy - px(6.5), px(26), px(13)), self._pct, colour, self._charging)
            x += px(26 + 5)
            p.setFont(self._font(True))
            p.setPen(colour)
            p.drawText(QRectF(x, box.y(), box.right() - x, box.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       f"{self._pct}%")
        p.end()


class Segmented(QFrame):
    """An option switch in one "rail" ([ Result ][ Physical ]).

    The selected option is a raised pill, the options have equal width and spacing, so they do not merge into one
    button.
    """

    changed = Signal(str)
    GAP = 4

    def __init__(self, options: Iterable[tuple[str, str]], pad: int = 36, equal: bool = True) -> None:
        """`options` = [(key, text)], laid out in one rail; `pad` = the space around a text, `equal` = one width for all."""
        super().__init__()
        self._pad, self._equal = pad, equal
        self.setObjectName("segment")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(self.GAP)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for key, text in options:
            b = QPushButton(text)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("seg", "true")
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _c=False, k=key: self.changed.emit(k))
        self._equalize()

    def _equalize(self) -> None:
        """Equal option width (the width of the longest text, measured for the bold - selected - version)."""
        widths = {}
        for key, b in self.buttons.items():
            f = b.font()
            f.setBold(True)
            widths[key] = QFontMetrics(f).horizontalAdvance(b.text())
        longest = max(widths.values(), default=0)
        for key, b in self.buttons.items():
            b.setMinimumWidth((longest if self._equal else widths[key]) + self._pad)

    def set(self, key: str) -> None:
        """Check the option with this key."""
        self.buttons[key].setChecked(True)

    def value(self) -> str:
        """The key of the checked option; the first one when nothing is checked yet (never raises)."""
        return next((k for k, b in self.buttons.items() if b.isChecked()), next(iter(self.buttons), ""))


class Columns(QWidget):
    """Two columns of options that fall back to one stacked column when the panel is narrow.

    ``left`` and ``right`` are vertical layouts to fill. The direction is chosen from the width the widget actually
    gets (``resizeEvent``), not from the window size, so a panel that was clamped to a small window stacks the columns too.
    """

    NARROW = 600                 # px at scale 1: below this width one column
    GAP = 14                     # px between the columns side by side (stacked: the same gap as between rows of a column)

    def __init__(self) -> None:
        """Empty columns, side by side until the first resize says otherwise."""
        super().__init__()
        self.left, self.right = QVBoxLayout(), QVBoxLayout()
        for col in (self.left, self.right):
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(px(10))
        self._box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(px(self.GAP))
        self._box.addLayout(self.left, 1)
        self._box.addLayout(self.right, 1)
        self._side = True

    @property
    def side_by_side(self) -> bool:
        """Whether the two columns are next to each other."""
        return self._side

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Switch between side by side and stacked (only when the choice changes)."""
        super().resizeEvent(e)
        side = e.size().width() >= px(self.NARROW)
        if side != self._side:
            self._side = side
            self._box.setDirection(QBoxLayout.Direction.LeftToRight if side else QBoxLayout.Direction.TopToBottom)
            self._box.setStretchFactor(self.left, 1 if side else 0)
            self._box.setStretchFactor(self.right, 1 if side else 0)
            self._box.setSpacing(px(self.GAP if side else 10))
