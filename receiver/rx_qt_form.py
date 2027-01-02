"""Receiver window: the building blocks of the settings pages - sections, rows, choices, pictures, the category column.

A page reads from top to bottom: a heading with one sentence, then sections. A section is a title over one card; the card holds rows
split by thin lines, each with a name, a one-line description and its control (44 px tall) at the right, or under the text when both
do not fit. What is rarely needed waits in a ``Fold``. The controls keep the calls of the widgets they replace (``isChecked``,
``set_data``, ``currentData``...), so the code that loads and collects the options does not care how one looks; the Console layout
walks the same widgets (rx_qt_cdlg) and shows each as a big row.
"""
from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable
from functools import lru_cache
from typing import Any, Final, cast

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QLayout, QLayoutItem, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

import rx_qt_tokens as T
from rx_i18n import _
from rx_qt_glyphs import KEY_GRID, KEY_RE, KeyLabel, line_icon, paint_art, paint_line, paint_text, plain
from rx_qt_style import px, set_prop
from rx_qt_widgets import Segmented, SliderRow, Switch, ToggleRow, _OptionLayout, _Slider, label, set_desc

PAGE_W: Final = 1200             # the content of a page grows with the window up to this, then stays in the middle [px at scale 1]
PAGE_SIDE: Final = 32            # the least room at both sides of it
NAV_W: Final = 260
NAV_ICONS_W: Final = 76         # the category column with icons only
NAV_FULL_AT: Final = 880        # a narrower form shows only the icons, so the options keep enough room
CONTROL_H: Final = 44
ROW_PAD: Final = 12


# ---------------- layouts ----------------
class _ItemsLayout(QLayout):
    """A layout that owns a list of items and whose height follows its width."""

    def __init__(self, gap: int, pad: int = 0) -> None:
        """``gap`` between the items, ``pad`` around them [px at scale 1]."""
        super().__init__()
        self._items: list[QLayoutItem] = []
        self._gap, self._pad = gap, pad
        self._heights: dict[int, int] = {}       # by width: Qt asks again and again while a page is put together
        self.setContentsMargins(px(pad), px(pad), px(pad), px(pad))

    def addItem(self, item: QLayoutItem) -> None:
        """Append an item."""
        self._items.append(item)
        self._heights.clear()

    def count(self) -> int:
        """The number of items."""
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        """The item at ``index`` or None."""
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        """Remove and return the item at ``index``."""
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def hasHeightForWidth(self) -> bool:
        """The items wrap."""
        return True

    def heightForWidth(self, width: int) -> int:
        """The height at ``width``."""
        if width not in self._heights:
            self._heights[width] = self._arrange(QRect(0, 0, width, 0), False)
        return self._heights[width]

    def invalidate(self) -> None:
        """An item changed: measure again."""
        self._heights.clear()
        super().invalidate()

    def setGeometry(self, rect: QRect) -> None:
        """Place the items."""
        super().setGeometry(rect)
        self._arrange(rect, True)

    def minimumSize(self) -> QSize:
        """The widest item."""
        return QSize(max((it.minimumSize().width() for it in self._items), default=0) + 2 * px(self._pad), 0)

    def _shown(self) -> list[QLayoutItem]:
        """The items that take part (a hidden widget does not)."""
        return [it for it in self._items if not it.isEmpty()]

    def _arrange(self, rect: QRect, move: bool) -> int:
        """Lay the items out in ``rect`` (only measure unless ``move``); returns the height used."""
        raise NotImplementedError


class Flow(_ItemsLayout):
    """Items at their own width one after another, wrapping; ``fill`` shares the free width of the line between them."""

    def __init__(self, gap: int, pad: int = 0, fill: bool = False) -> None:
        """See the class."""
        super().__init__(gap, pad)
        self._fill = fill

    def sizeHint(self) -> QSize:
        """Everything on one line."""
        items = self._shown()
        width = sum(it.sizeHint().width() for it in items) + px(self._gap) * max(0, len(items) - 1) + 2 * px(self._pad)
        return QSize(width, self.heightForWidth(width))

    def _arrange(self, rect: QRect, move: bool) -> int:
        pad, gap = px(self._pad), px(self._gap)
        room = rect.width() - 2 * pad
        lines: list[list[QLayoutItem]] = []
        x = 0
        for it in self._shown():
            w = it.sizeHint().width()
            if not lines or x + w > room:
                lines.append([])
                x = 0
            lines[-1].append(it)
            x += w + gap
        y = rect.y() + pad
        for line in lines:
            h = max(it.sizeHint().height() for it in line)
            free = room - sum(it.sizeHint().width() for it in line) - gap * (len(line) - 1)
            x = rect.x() + pad
            for it in line:
                w = it.sizeHint().width() + (free // len(line) if self._fill and free > 0 else 0)
                if move:
                    it.setGeometry(QRect(x, y, w, h))
                x += w + gap
            y += h + gap
        return max(0, y - gap - rect.y()) + pad if lines else 0


class Grid(_ItemsLayout):
    """Equal columns, as many as fit at ``cell`` px, stretched over the whole width."""

    def __init__(self, cell: int, gap: int = 8) -> None:
        """``cell`` = the narrowest column [px at scale 1]."""
        super().__init__(gap)
        self._cell = cell

    def sizeHint(self) -> QSize:
        """All items side by side."""
        n = len(self._shown())
        width = n * px(self._cell) + max(0, n - 1) * px(self._gap)
        return QSize(width, self.heightForWidth(width))

    def _arrange(self, rect: QRect, move: bool) -> int:
        items, gap = self._shown(), px(self._gap)
        if not items:
            return 0
        cols = max(1, min(len(items), (rect.width() + gap) // (px(self._cell) + gap)))
        w = (rect.width() - gap * (cols - 1)) // cols
        y = rect.y()
        for k in range(0, len(items), cols):
            line = items[k:k + cols]
            h = max(it.heightForWidth(w) if it.hasHeightForWidth() else it.sizeHint().height() for it in line)
            if move:
                for c, it in enumerate(line):
                    it.setGeometry(QRect(rect.x() + c * (w + gap), y, w, h))
            y += h + gap
        return y - gap - rect.y()


class _RowLayout(_OptionLayout):
    """A row of a card: wider gaps than the editor's rows, no side margins (the card has them)."""

    MARGINS = (0, ROW_PAD, 0, ROW_PAD)
    GAP = 24
    CAPTION_W = 300


class Beside(_RowLayout):
    """A text with something at its right; under it when both do not fit."""

    MARGINS = (0, 0, 0, 0)


# ---------------- rows ----------------
def caption(name: str, desc: str) -> tuple[QWidget, KeyLabel, KeyLabel]:
    """The name of an option over its description -> (both in a widget, the name, the description)."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    title, text = KeyLabel(name, "name"), KeyLabel(desc, "desc")
    text.setProperty("note", True)                  # the Console layout shows it as the description of the row
    if not desc:                                    # never setVisible(True): without a parent yet it would open as a window
        text.hide()
    lay.addWidget(title)
    lay.addWidget(text)
    return box, title, text


def _describe(row: QWidget, line: KeyLabel, text: str, level: str) -> None:
    """Change a row's description, with a colour level."""
    line.setText(text)
    line.setVisible(bool(text))
    set_prop(line, "level", level)
    set_desc(row, text)


class Row(QFrame):
    """A name and a description with any control; ``describe`` changes the description (a state)."""

    def __init__(self, name: str, desc: str, control: QWidget, stacked: bool = False) -> None:
        """``stacked`` keeps the control under the text, over the whole width."""
        super().__init__()
        self.setObjectName("formrow")
        self.control = control
        box, self.title, self.desc = caption(name, desc)
        control.setAccessibleName(plain(name))
        self.setLayout(_RowLayout(box, control, stacked))
        set_desc(self, desc)

    def describe(self, text: str, level: str = "") -> None:
        """Show another description."""
        _describe(self, self.desc, text, level)


class Toggle(ToggleRow):
    """A row with an on / off switch (the calls of ``ToggleRow``); a click anywhere on it toggles."""

    def __init__(self, name: str, desc: str = "") -> None:
        """Off at first."""
        QFrame.__init__(self)
        self.setObjectName("formrow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.switch = BigSwitch()
        self.switch.setAccessibleName(plain(name))
        box, title, self.desc = caption(name, desc)
        self.title, self.pic = title, QLabel()
        end = QWidget()                              # the switch in a 44 px square: lined up with the other controls
        lay = QHBoxLayout(end)
        lay.setContentsMargins(px(4), px(8), px(4), px(8))
        lay.addWidget(self.switch)
        self.setLayout(_RowLayout(box, end, False))
        set_desc(self, desc)
        self.switch.toggled.connect(self.toggled)


    def describe(self, text: str, level: str = "") -> None:
        """Show another description."""
        _describe(self, self.desc, text, level)


class BigSwitch(Switch):
    """The 52 x 28 switch of the settings."""

    W, H = 52, 28

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The track, the knob and a ring while focused."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, live = self.isChecked(), self.isEnabled()
        track = QColor((T.BLUE_FILL if on else T.SWITCH_OFF) if live else T.LINE)
        r = QRectF(self.rect())
        ring = self.hasFocus()
        p.setPen(QPen(QColor(T.WHITE), px(2)) if ring else Qt.PenStyle.NoPen)
        p.setBrush(track)
        box = r.adjusted(1, 1, -1, -1) if ring else r
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.WHITE if live else T.DIM))
        p.drawEllipse(QRectF(px(28) if on else px(4), px(4), px(20), px(20)))


class Slider(SliderRow):
    """A row with a slider and its value (the calls of ``SliderRow``, and ``setValue`` of a number field)."""

    def __init__(self, name: str, desc: str, lo: float, hi: float, step: float, unit: str = "",
                 fmt: Callable[[float], str] | None = None) -> None:
        """Values lo..hi in display units; ``fmt`` replaces the unit."""
        QFrame.__init__(self)
        self.setObjectName("formrow")
        self.lo, self.hi, self.step, self.unit, self.fmt = lo, hi, step, unit, fmt
        box, self.title, self.desc = caption(name, desc)
        self.val = label("", "value")
        self.val.setMinimumWidth(px(64))
        self.val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._loaded: float | None = None
        self.slider = _Slider(Qt.Orientation.Horizontal)
        self.slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.slider.setAccessibleName(plain(name))
        self.slider.setRange(0, round((hi - lo) / step))
        self.slider.valueChanged.connect(self._moved)
        end = QWidget()
        end.setFixedSize(px(320), px(CONTROL_H))
        lay = QHBoxLayout(end)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(12))
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.val)
        self.setLayout(_RowLayout(box, end, False))
        set_desc(self, desc)

    def _text(self, v: float) -> str:
        """The value with its unit, the decimal sign and the minus as in a text."""
        if self.fmt is not None:
            return self.fmt(v)
        number = f"{v:.2f}".rstrip("0").rstrip(".").replace(".", _(",")).replace("-", "\u2212")
        return f"{number} {self.unit}".rstrip()

    def setValue(self, v: float) -> None:
        """Show ``v`` without an edit."""
        self.set(v)


# ---------------- choices ----------------
@lru_cache(maxsize=512)
def _measured(raw: str, size: int) -> float:
    """The width of an option's text in a type size [px]."""
    keys = len(KEY_RE.findall(raw))
    return float(QFontMetricsF(T.ui_font(size)).horizontalAdvance(KEY_RE.sub("", raw)) + keys * px(21) * KEY_GRID[0] / KEY_GRID[1])


class _Option(QPushButton):
    """One option of a ``Choice``: a text that may hold pad buttons, with or without a picture over it."""

    def __init__(self, text: str, art: str = "", pad: int = 14) -> None:
        """``art`` = a name of rx_qt_glyphs.ART; ``pad`` = the space beside the text."""
        super().__init__()
        self.raw, self.art, self._pad = "", art, pad
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setProperty("tile" if art else "seg", True)
        self.label(text)

    def label(self, text: str) -> None:
        """Change the text."""
        if text != self.raw:
            self.raw = text
            self.setAccessibleName(plain(text))
            self.updateGeometry()
            self.update()

    def text(self) -> str:
        """The plain text (nothing is set as the button's own text: it is painted here)."""
        return plain(self.raw)

    def _font(self) -> QFont:
        """The type: a size smaller under a picture."""
        return T.ui_font(px(14 if self.art else 15))

    def _text_width(self) -> float:
        """The width of the text on one line."""
        return _measured(self.raw, px(14 if self.art else 15))

    def sizeHint(self) -> QSize:
        """A 44 px segment as wide as its text, or a 92 px tile."""
        if self.art:
            return QSize(px(140), px(92))
        return QSize(round(self._text_width()) + 2 * px(self._pad), px(CONTROL_H))

    def hasHeightForWidth(self) -> bool:
        """A tile grows when its text needs two lines."""
        return bool(self.art)

    def heightForWidth(self, width: int) -> int:
        """The height of a tile."""
        lines = 2 if self._text_width() > width - 2 * px(12) else 1
        return px(92) + (lines - 1) * px(18)

    def paintEvent(self, e: QPaintEvent) -> None:
        """The styled box, then the picture and the text."""
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        p.setFont(self._font())
        r = QRectF(self.rect())
        if self.art:
            paint_art(p, QRectF(r.center().x() - px(36), px(11), px(72), px(40)), self.art)
            r = QRectF(px(12), px(56), r.width() - 2 * px(12), r.height() - px(56 + 8))
        paint_text(p, r, self.raw, key_h=px(21), leading=px(18 if self.art else 21), colour=T.WHITE if self.isChecked() else T.FG,
                   align=Qt.AlignmentFlag.AlignHCenter)


class Choice(Segmented):
    """One of a few options: a rail of segments, or tiles with a picture each.

    Has the calls of ``Segmented`` and of ``Combo`` (``set_data``, ``currentData``); with True / False as the keys also those of a
    switch (``isChecked``, ``setChecked``, ``toggled``).
    """

    changed = Signal(object)
    toggled = Signal(bool)

    def __init__(self, options: Iterable[tuple[Hashable, str] | tuple[Hashable, str, str]], fill: bool = False, pad: int = 14) -> None:
        """``options`` = (key, text[, picture]); ``fill`` stretches the segments over the width."""
        QFrame.__init__(self)
        options = list(options)
        self.tiles = any(art for _key, _text, *art in options)
        self.group = QButtonGroup(self)
        self.buttons: dict[Any, _Option] = {}
        self._pad = pad
        lay: _ItemsLayout = Grid(140) if self.tiles else Flow(4, 3, fill)
        if not self.tiles:
            self.setObjectName("choice")
        self.setLayout(lay)
        for key, text, *art in options:
            self.add(key, text, art[0] if art else "")

    def add(self, key: Hashable, text: str, art: str = "") -> None:
        """Append an option."""
        b = _Option(text, art, self._pad)
        self.group.addButton(b)
        self.buttons[key] = b
        self.layout().addWidget(b)
        b.clicked.connect(lambda _c=False, k=key: self._picked(k))

    def _picked(self, key: Hashable) -> None:
        """The user chose an option."""
        self.changed.emit(key)
        if isinstance(key, bool):
            self.toggled.emit(key)

    def value(self) -> Any:
        """The key of the chosen option; the first one when nothing is chosen yet."""
        return next((k for k, b in self.buttons.items() if b.isChecked()), next(iter(self.buttons), None))

    def set_data(self, key: Hashable) -> None:
        """Choose without a signal (an unknown key: the first option)."""
        self.buttons[key if key in self.buttons else next(iter(self.buttons))].setChecked(True)

    def currentData(self) -> Any:
        """The chosen key."""
        return self.value()

    def isChecked(self) -> bool:
        """Whether the option True is chosen."""
        return self.value() is True

    def setChecked(self, on: bool) -> None:
        """Choose the option True or False."""
        self.set_data(on)


# ---------------- sections ----------------
class Card(QFrame):
    """Rows split by thin lines."""

    def __init__(self, *rows: QWidget) -> None:
        """The rows from top to bottom; a hidden one takes its line with it."""
        super().__init__()
        self.setObjectName("formcard")
        self.rows = rows
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(20), px(4), px(20), px(4))
        lay.setSpacing(0)
        for row in rows:
            lay.addWidget(row)

    def paintEvent(self, e: QPaintEvent) -> None:
        """The card, and a line over every visible row but the first."""
        super().paintEvent(e)
        p = QPainter(self)
        for row in [r for r in self.rows if not r.isHidden()][1:]:
            p.fillRect(QRect(px(20), row.y(), self.width() - 2 * px(20), 1), QColor(T.LINE))


def stack(gap: int, *items: QWidget | None) -> QWidget:
    """Widgets one under another."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(px(gap))
    for it in items:
        if it is not None:
            lay.addWidget(it)
    return box


def section(title: str, *rows: QWidget) -> QWidget:
    """A titled card."""
    return stack(10, KeyLabel(title, "h2", 24, 1.3), Card(*rows))


class _FoldHead(QPushButton):
    """The 52 px header of a fold: its name, what is inside, a chevron."""

    def __init__(self, name: str, hint: str) -> None:
        """Closed at first."""
        super().__init__()
        self.name, self.hint, self.opened = name, hint, False
        self.setProperty("fold", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(name)

    def text(self) -> str:
        """The name (painted here, so the button has no text of its own)."""
        return self.name

    def paintEvent(self, e: QPaintEvent) -> None:
        """The outline, the two texts and the chevron."""
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bold = T.ui_font(px(15), QFont.Weight.DemiBold)
        r = QRectF(px(20), 0, self.width() - px(54), self.height())
        p.setFont(bold)
        p.setPen(QColor(T.FG))
        p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), self.name)
        if not self.opened:
            p.setFont(T.ui_font(px(15)))
            p.setPen(QColor(T.SOFT))
            r.setLeft(r.left() + QFontMetricsF(bold).horizontalAdvance(self.name) + px(4))
            p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), self.hint)
        path = "M2 9.5l5-5 5 5" if self.opened else "M2 4.5l5 5 5-5"
        paint_line(p, QRectF(self.width() - px(34), (self.height() - px(14)) / 2, px(14), px(14)), path, T.BLUE_TEXT, (14, 14), 2)


class Fold(QWidget):
    """A section that waits closed behind one button."""

    toggled = Signal(bool)

    def __init__(self, name: str, *rows: QWidget, hint: str = "") -> None:
        """``hint`` = what it is about; the number of options is added to it."""
        super().__init__()
        self.setProperty("cskip", True)              # from the couch only what is changed often is listed
        count = _("opcji: {n}").format(n=len(rows))
        self.head = _FoldHead(name, f"{hint}, {count}" if hint else count)
        self.body = Card(*rows)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(10))
        lay.addWidget(self.head)
        lay.addWidget(self.body)
        self.head.clicked.connect(lambda: self.set_open(not self.is_open()))
        self.body.hide()

    def is_open(self) -> bool:
        """Whether the options are shown."""
        return self.head.opened

    def set_open(self, on: bool) -> None:
        """Show or hide the options."""
        self.head.opened = on
        self.body.setVisible(on)
        self.head.update()
        self.toggled.emit(on)


# ---------------- pages ----------------
def page_body(title: str, lead: str, *sections: QWidget, action: QWidget | None = None) -> QScrollArea:
    """A scrolling page: the heading with its sentence (and an action at the right), then the sections."""
    head = QWidget()
    top = QHBoxLayout(head)
    top.setContentsMargins(0, 0, 0, 0)
    top.setSpacing(px(24))
    line = KeyLabel(lead, "lead")
    line.setMaximumWidth(px(520))
    line.setProperty("note", True)
    h1 = KeyLabel(title, "h1", 28, 1.2)
    h1.setProperty("cskip", True)
    top.addWidget(stack(6, h1, line), 1)
    if action is not None:
        top.addWidget(action, 0, Qt.AlignmentFlag.AlignBottom)
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 0, px(28))
    lay.setSpacing(px(28))
    lay.addWidget(head)
    lay.addSpacing(-px(8))
    for it in sections:
        lay.addWidget(it)
    lay.addStretch(1)
    return _Page(inner)


def page_margin(width: int) -> int:
    """The room at each side that keeps the content in the middle of ``width`` and not wider than PAGE_W."""
    return max(px(PAGE_SIDE), (width - px(PAGE_W)) // 2)


class _Page(QScrollArea):
    """Scrolls a page vertically; the content fills the window up to PAGE_W and stays in the middle of a wider one."""

    def __init__(self, inner: QWidget) -> None:
        """Hold ``inner``."""
        super().__init__()
        self.inner = inner
        host = QWidget()
        self._row = QHBoxLayout(host)
        self._row.addWidget(inner)
        self.setWidgetResizable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)          # it scrolls to the control that has the focus
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(host)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Fit the content to the new width; measured without the scroll bar, so pages with and without one line up."""
        side = page_margin(self.width())
        self._row.setContentsMargins(side, px(24), max(0, side - (self.width() - self.viewport().width())), 0)
        super().resizeEvent(e)


class PageBar(QWidget):
    """A bar under the pages; its content keeps to the same column as theirs."""

    def __init__(self, inner: QWidget) -> None:
        """Hold ``inner``."""
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(px(PAGE_SIDE), px(14), px(PAGE_SIDE), px(14))
        self._row.addWidget(inner)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Follow the pages' column."""
        side = page_margin(self.width())
        self._row.setContentsMargins(side, px(14), side, px(14))
        super().resizeEvent(e)


class NavTabs(QWidget):
    """The categories in named groups at the left, the pages at the right; called like a tab widget."""

    currentChanged = Signal(int)     # noqa: N815 - the QTabWidget signal name

    def __init__(self) -> None:
        """No categories yet."""
        super().__init__()
        self.setObjectName("form")
        self._buttons: list[QPushButton] = []
        self._names: list[str] = []
        self._heads: list[QWidget] = []
        self._compact = False
        self._group = QButtonGroup(self)
        self._stack = QStackedWidget()
        nav = QWidget()
        nav.setObjectName("formnav")
        nav.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._nav = QVBoxLayout(nav)
        self._nav.setContentsMargins(px(12), px(24), px(12), px(24))
        self._nav.setSpacing(px(2))
        self._nav.addStretch(1)
        self._area = QScrollArea()
        self._area.setWidgetResizable(True)
        self._area.setFrameShape(QFrame.Shape.NoFrame)
        self._area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._area.setFixedWidth(px(NAV_W))
        self._area.setWidget(nav)
        right = QWidget()
        self.side = QVBoxLayout(right)               # the pages; the window adds its bottom bar under them
        self.side.setContentsMargins(0, 0, 0, 0)
        self.side.setSpacing(0)
        self.side.addWidget(self._stack, 1)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._area)
        lay.addWidget(right, 1)

    def add_group(self, name: str) -> None:
        """Start a group of categories."""
        at = self._nav.count() - 1
        if self._buttons:
            line = QFrame()
            line.setObjectName("vsep")
            self._nav.insertSpacing(at, px(14))
            self._nav.insertWidget(at + 1, line)
            self._nav.insertSpacing(at + 2, px(14))
            at += 3
        head = label(name, "navgroup")
        head.setContentsMargins(px(12), 0, 0, px(4))
        self._nav.insertWidget(at, head)
        self._heads.append(head)
        head.setVisible(not self._compact)

    def add(self, page: QWidget, path: str, text: str) -> int:
        """Append a category with its line icon -> its index."""
        b = QPushButton()
        b.setAccessibleName(text)
        b.setIcon(line_icon(path, (T.LIGHT, T.WHITE)))
        b.setIconSize(QSize(px(28), px(20)))
        b.setCheckable(True)
        b.setProperty("nav", "true")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        index = len(self._buttons)
        b.clicked.connect(lambda _c=False: self.setCurrentIndex(index))
        b.installEventFilter(self)
        self._group.addButton(b)
        self._buttons.append(b)
        self._names.append(text)
        self._name(index)
        self._nav.insertWidget(self._nav.count() - 1, b)
        self._stack.addWidget(page)
        if index:
            QWidget.setTabOrder(self._buttons[index - 1], b)       # Tab and the D-pad go through the categories, then into the page
        if index == 0:
            b.setChecked(True)
        return index

    def count(self) -> int:
        """The number of categories."""
        return len(self._buttons)

    def currentIndex(self) -> int:
        """The index of the shown page."""
        return self._stack.currentIndex()

    def setCurrentIndex(self, i: int) -> None:
        """Show page ``i``."""
        if not 0 <= i < len(self._buttons):
            return
        self._buttons[i].setChecked(True)
        if i != self._stack.currentIndex():
            self._stack.setCurrentIndex(i)
            self.currentChanged.emit(i)

    def page(self, i: int) -> QWidget:
        """The page of category ``i``."""
        return cast(QWidget, self._stack.widget(i))

    def indexOf(self, page: QWidget) -> int:
        """The index of a page, -1 when it is not here."""
        return int(self._stack.indexOf(page))

    def tabText(self, i: int) -> str:
        """The name of category ``i``."""
        return self._names[i]

    def _name(self, i: int) -> None:
        """Write the category's name on its button, or only in the tooltip while the column shows icons."""
        self._buttons[i].setText("" if self._compact else self._names[i])
        self._buttons[i].setToolTip(self._names[i] if self._compact else "")

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Fold the category column to its icons in a narrow window."""
        super().resizeEvent(e)
        compact = self.width() < px(NAV_FULL_AT)
        if compact == self._compact:
            return
        self._compact = compact
        self._area.setFixedWidth(px(NAV_ICONS_W if compact else NAV_W))
        for head in self._heads:
            head.setVisible(not compact)
        for i in range(len(self._buttons)):
            self._name(i)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """A category that gets the focus is scrolled into view."""
        if e.type() == QEvent.Type.FocusIn and isinstance(obj, QWidget):
            self._area.ensureWidgetVisible(obj, 0, px(8))
        return bool(super().eventFilter(obj, e))


def fit_width(w: QWidget, width: int) -> QWidget:
    """A field of a fixed width [px at scale 1]."""
    w.setFixedWidth(px(width))
    return w

