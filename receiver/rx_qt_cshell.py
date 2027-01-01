"""Receiver window: the Console layout - a pad-driven screen for the couch, drawn on 1280 x 720 reference pixels.

Two screens in a stack. *Home* is the pad on almost the whole screen with one big row under it ("Cross works like ‹ ○ ›"), the
remap by pressing and the Test view. *Tabs* is the pad strip, the tab bar (L1 / R1: Pad, Pads, Settings, Diagnostics,
Bluetooth, Shortcuts, Log, System), a 296 px category list and one column of big rows with the description of the selected one under it
(L2 / R2 switch the pad); a footer of 54 px shows the hints with the button names of the active pad type.
Every widget paints itself and repaints only when its data changed (a 400 ms comparison of the rows). Sizes come from
``rx_qt_tokens.CONSOLE``. The focus is a thick white outline, drawn only after a pad press (``source`` is "pad"); the mouse hides
it, so the two never fight over the selection. The selection (tab, category, pad part) lives here and in the window, so it
survives a switch to the PC layout and back. The PadView of the window is moved in here while the layout is on.
"""
from __future__ import annotations

import time
from dataclasses import replace
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QHideEvent, QIcon, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPaintEvent,
                           QPen, QResizeEvent, QShowEvent)
from PySide6.QtWidgets import QApplication, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

import rx_bt
import rx_buttons as B
import rx_cnav
import rx_editor
import rx_known as known
import rx_pairing
from rx_qt_ctest import TestSide
import rx_qt_battery as batt
import rx_qt_cdlg as cdlg
import rx_qt_ccal
import rx_qt_cpair
import rx_qt_cpages as pages
import rx_qt_csettings as cset
import rx_qt_diag
import rx_qt_padart as art
import rx_status as ST
import rx_update
import rx_qt_tokens as T
import rx_state as S
from rx_i18n import _
from rx_qt_cpages import Cat, Row, glyphs
from rx_qt_ctext import TextEditor
from rx_qt_home import PadStrip, animated, tile_data
from rx_editor import L3_OF, QUICK_VPAD_NAMES, STICK_OF
from rx_qt_pad import NAV_ORDER
from rx_qt_glyphs import plain
from rx_qt_style import LEVEL, px
from rx_qt_widgets import sentence

if TYPE_CHECKING:
    from rx_qt import MainWindow

K: Final = T.CONSOLE
ROW_H, STEP, PILL_H = 54, 62, 32           # a row, the distance between rows, a hint pill [px at scale 1]
BAR_LANE: Final = 16                       # the lane at the right of a long list for its scroll bar
CRUMB_H, DESC_H = 30, 66                   # the path line above the rows, the description card under them
DESC_SIZES: Final = (K.text - 3, K.text - 5, K.text - 7)        # the type of the description card: smaller for a long text
TABS_H, HEADER_H, BAR_H = 40, 44, 62       # the tab bar; the line above the pad and the big row under it (the home screen)
CHANGES_W: Final = 364                     # the list of changes next to the pad
WARM_MS: Final = 1500                      # after the Console layout shows, the settings form is built in an idle moment (see ``_warm``)
CONFIRM_S: Final = 3.0                     # a "Quit?" row stays armed this long
FLASH_S: Final = 4.0                       # the result of Save stays in the footer this long
GRID_COLS: Final = 4
LIST_ROWS: Final = 5                       # a list's text editor covers this many rows
INPUT_EVENTS: Final = frozenset({QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress})
TONES: Final = {"ok": T.OK, "warn": T.WARN, "bad": T.BAD}
DIRECTIONS: Final = {"stick_left": (-1, 0), "dpad_left": (-1, 0), "stick_right": (1, 0), "dpad_right": (1, 0),
                     "stick_up": (0, -1), "dpad_up": (0, -1), "stick_down": (0, 1), "dpad_down": (0, 1)}
STEP_NAMES: Final = ("Wybierz przycisk", "Wskaż cel", "Zatwierdź")
PICK, TARGET = 1, 2                         # the remap steps: choose the button, point at what it acts as


def font(size: float, bold: bool = False) -> QFont:
    """A font for custom painting in the Console size ladder."""
    return T.ui_font(px(size), QFont.Weight.Bold if bold else QFont.Weight.Normal)


def _text(p: QPainter, r: QRectF, s: str, size: float, colour: str = T.FG, bold: bool = False,
          align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft) -> None:
    """Draw one line of text vertically centred in r."""
    p.setFont(font(size, bold))
    p.setPen(QColor(colour))
    p.drawText(r, align | Qt.AlignmentFlag.AlignVCenter, s)


def _box(p: QPainter, r: QRectF, fill: str | None, edge: str | None = None, radius: float = T.CONSOLE.r_row, w: float = 1) -> None:
    """A rounded rectangle with an optional fill and outline."""
    p.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(edge), px(w)) if edge else Qt.PenStyle.NoPen)
    p.drawRoundedRect(r, px(radius), px(radius))


class RowList(QWidget):
    """A column of rows; ``categories`` styles it as the left list (names, not buttons). Scrolls to keep the selection in view."""

    clicked = Signal(int)
    hovered = Signal()                 # the pointer selected another row

    def __init__(self, categories: bool = False) -> None:
        """An empty list; the shell fills it."""
        super().__init__()
        self.categories = categories
        self.row_h, self.step = ROW_H, STEP
        self.icons: list[QIcon] = []      # the settings' categories: a mark before each name, closer together (``dress``)
        self.rows: list[Row] = []
        self.sel = 0
        self.top = 0
        self.browse = False            # no focusable row (a log, shortcuts): up / down scroll
        self.ring = False              # the pad focus is on this list and the pad was the last input
        self.armed: str | None = None  # the identity of the row that waits for its confirming second press
        self.dim = False               # the pad drives the other column: no row of this list looks selected
        self.setMouseTracking(True)

    def dress(self, icons: list[QIcon]) -> None:
        """The categories of the settings with their marks, or ([]) the plain list."""
        if bool(icons) != bool(self.icons):
            self.row_h, self.step = (48, 50) if icons else (ROW_H, STEP)
        self.icons = icons
        self._scroll()
        self.update()

    def scrolls(self) -> bool:
        """Whether there are more rows than fit (a scroll bar takes the right margin then)."""
        return len(self.rows) > self.visible_rows()

    def _width(self) -> float:
        """The width of a row: the list's, less the scroll bar's lane."""
        return float(self.width() - (px(BAR_LANE) if self.scrolls() else 0))

    def visible_rows(self) -> int:
        """How many rows fit the height."""
        return max(1, self.height() // px(self.step))

    def set_rows(self, rows: list[Row]) -> bool:
        """Replace the rows; True when something visible changed.

        The selection stays on the same row when others come or go above it; a row that is gone hands it to the row it names
        (``Row.near``), else leaves it on its index, clamped.
        """
        same = [r.sig() for r in rows] == [r.sig() for r in self.rows]
        if (cur := self.current()) is not None and not self.browse:
            ids = [r.ident() for r in rows]
            heir = next((k for k in (cur.ident(), *cur.near) if k in ids), None)
            places = [i for i, k in enumerate(ids) if k == heir]
            self.sel = min(places, key=lambda i: abs(i - self.sel), default=self.sel)
        self.rows = rows
        if not rows:
            self.sel = self.top = 0
        else:
            self.sel = min(self.sel, len(rows) - 1)
            if not self.browse and not rows[self.sel].focusable():
                self.sel = next((i for i, r in enumerate(rows) if r.focusable()), 0)
        self._scroll()
        if not same:
            self.update()
        return not same

    def current(self) -> Row | None:
        """The selected row, or None for an empty list."""
        return self.rows[self.sel] if self.rows else None

    def can_focus(self) -> bool:
        """Whether the pad can enter the list (it has a row to select, or lines to scroll)."""
        return bool(self.rows) and (self.browse or any(r.focusable() for r in self.rows))

    def walk(self, step: int) -> None:
        """Select the next / previous focusable row (every row while browsing); a scroll for a list of lines."""
        n = len(self.rows)
        i = self.sel
        while 0 <= i + step < n:
            i += step
            if self.browse or self.rows[i].focusable():
                self.sel = i
                break
        self.armed = None
        self._scroll()
        self.update()

    def select(self, i: int) -> None:
        """Select row ``i`` from outside (another tab, another pad) and scroll to it."""
        self.sel = i
        self._scroll()
        self.update()

    def _scroll(self) -> None:
        """Keep the selected row inside the visible window of rows.

        The first and the last control bring the text before / after them into view too: no selection ever goes there.
        """
        vis = self.visible_rows()
        first = last = self.sel
        if not self.browse:
            stops = [i for i, r in enumerate(self.rows) if r.focusable()]
            if stops and self.sel == stops[0]:
                first = max(0, self.sel - vis + 1)
            if stops and self.sel == stops[-1]:
                last = min(len(self.rows) - 1, self.sel + vis - 1)
        if first < self.top:
            self.top = first
        elif last >= self.top + vis:
            self.top = last - vis + 1
        self.top = max(0, min(self.top, max(0, len(self.rows) - vis)))

    def resizeEvent(self, e: QResizeEvent) -> None:
        """A new height changes how many rows fit."""
        super().resizeEvent(e)
        self._scroll()

    def row_rect(self, i: int, rows: int = 1) -> QRectF:
        """Where row i is drawn (``rows`` > 1: that many row steps from it, cut at the bottom of the list)."""
        top = (i - self.top) * px(self.step)
        height = min(px(self.step) * rows - px(self.step - self.row_h), self.height() - top)
        return QRectF(0, top, self._width(), max(px(self.row_h), height))

    def _index_at(self, y: float) -> int | None:
        """The row under a y coordinate, or None."""
        i = self.top + int(y // px(self.step))
        shown = i < self.top + self.visible_rows()
        return i if 0 <= i < len(self.rows) and shown and y % px(self.step) < px(self.row_h) else None

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        """Hovering selects a row (the pointer is the input then; the pad ring is hidden by the shell); a category needs a click."""
        i = self._index_at(e.position().y())
        if i is not None and i != self.sel and not self.categories and (self.browse or self.rows[i].focusable()):
            self.sel = i
            self.armed = None
            self.update()
            self.hovered.emit()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click on a row: select and activate it (a heading or a line of text between the controls is no selection)."""
        i = self._index_at(e.position().y())
        if e.button() == Qt.MouseButton.LeftButton and i is not None and (self.browse or self.rows[i].focusable()):
            self.sel = i
            self.update()
            self.clicked.emit(i)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the whole rows that fit (never a half row), then the scroll bar when the list is longer."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y, w = 0.0, self._width()
        for i in range(self.top, len(self.rows)):
            if y + px(self.row_h) > self.height():
                break
            self._row(p, i, QRectF(0, y, w, px(self.row_h)))
            y += px(self.step)
        if self.scrolls():
            self._bar(p)

    def _bar(self, p: QPainter) -> None:
        """The scroll bar: a thin track in the lane at the right edge, the thumb over the part of the list that is on screen."""
        n, vis = len(self.rows), self.visible_rows()
        track = QRectF(self.width() - px(8), 0, px(4), self.height())
        _box(p, track, T.ROW, None, 2)
        thumb_h = max(px(28), track.height() * vis / n)
        top = (track.height() - thumb_h) * (self.top / max(1, n - vis))
        _box(p, QRectF(track.left(), top, track.width(), thumb_h), T.LINE_HI, None, 2)

    def _plain(self, p: QPainter, row: Row, on: bool, r: QRectF) -> None:
        """The rows that are not controls: a chart (and the gap under it), an info line, a section heading."""
        if row.kind == "gap":
            return                     # the lower part of the chart row above
        if row.kind == "chart":
            self._chart(p, row, r)
            return
        if row.kind == "keys":
            self._keys(p, row, on, r)
            return
        if row.kind == "info" and row.big:
            self._metric(p, row, on, r)
            return
        if row.kind == "info":
            tone = TONES.get(row.tone, "")
            if tone:                   # a status line gets a dot in its colour, so the level is not told by colour of text alone
                p.setBrush(QColor(tone))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QRectF(r.left() + px(14), r.center().y() - px(5), px(10), px(10)))
            self._caption(p, r.adjusted(px(34) if tone else px(14), 0, -px(6), 0), row.text, tone or T.FG, False)
            if row.value:              # the statistics of a metric, at the right end of its line
                _text(p, r.adjusted(0, 0, -px(14), 0), row.value, K.text - 4, T.DIM, False, Qt.AlignmentFlag.AlignRight)
            if on and self.browse:
                _box(p, r, None, T.LINE_HI, K.r_row, 1)
            return
        if row.kind == "title":
            self._heading(p, row.text.upper(), r)

    def _metric(self, p: QPainter, row: Row, on: bool, r: QRectF) -> None:
        """The head of a metric card: the card under this row and the chart rows below it, the title and statistics, the big value."""
        card = QRectF(r.left(), r.top(), r.width(), px(self.step) * (pages.CHART_STEPS + 1) - px(self.step - self.row_h))
        _box(p, card, T.CARD, T.LINE_HI if on and self.browse else T.LINE, K.r_row, 1.5 if on and self.browse else 1)
        tone = TONES.get(row.tone, "")
        x = r.left() + px(18)
        if tone:                       # the level is also a dot, so it is not told by colour alone
            p.setBrush(QColor(tone))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QRectF(x, r.top() + px(14), px(10), px(10)))
            x += px(20)
        big = QFontMetricsF(font(K.text + 10, True)).horizontalAdvance(row.big) + px(24)
        _text(p, QRectF(x, r.top() + px(2), r.width() - x - big, px(30)), row.text, K.text - 1, T.DIM, True)
        _text(p, QRectF(r.left() + px(18), r.top() + px(30), r.width() - px(36) - big, px(22)), row.value, K.text - 5, T.DIM)
        _text(p, QRectF(r.left(), r.top(), r.width() - px(20), r.height()), row.big, K.text + 10, tone or T.FG, True,
              Qt.AlignmentFlag.AlignRight)

    @staticmethod
    def _keys(p: QPainter, row: Row, on: bool, r: QRectF) -> None:
        """A shortcut: its keys as pills on the left, what it does on the right, a chip for the master-only ones."""
        _box(p, r, T.ROW, T.LINE_HI if on else T.LINE, K.r_row, 1.5 if on else 1)
        fm = QFontMetricsF(font(K.text - 3, True))
        x, h = r.left() + px(14), px(PILL_H)
        for token in row.keys:
            name = pages.key_name(token)
            w = fm.horizontalAdvance(name)
            if token in B.LABELS:
                box = QRectF(x, r.center().y() - h / 2, w + px(26), h)
                _box(p, box, T.CARD, T.LINE_HI, h / 2, 1.5)
                _text(p, box, name, K.text - 3, T.FG, True, Qt.AlignmentFlag.AlignHCenter)
                x += box.width() + px(8)
            else:                      # the "+" between keys, a hold time, a repeat count
                _text(p, QRectF(x, r.top(), w + px(6), r.height()), name, K.text - 2, T.BLUE_HI if token != "+" else T.DIM, True)
                x += w + px(12)
        left = max(x + px(16), r.left() + min(float(px(400)), r.width() * 0.45))      # a narrow window: the description starts sooner
        right = r.right() - px(14)
        if row.value:
            cw = QFontMetricsF(font(K.text - 5, True)).horizontalAdvance(row.value) + px(24)
            chip = QRectF(right - cw, r.center().y() - px(13), cw, px(26))
            _box(p, chip, T.WARN_BG, T.WARN, 13, 1)
            _text(p, chip, row.value, K.text - 5, T.WARN, True, Qt.AlignmentFlag.AlignHCenter)
            right = chip.left() - px(10)
        RowList._caption(p, QRectF(left, r.top(), max(px(120), right - left), r.height()), row.text, T.FG, False)

    @staticmethod
    def _device(p: QPainter, row: Row, colour: str, r: QRectF) -> None:
        """A Bluetooth device: the signal bars, the name over the address, the state chip and the action it will run."""
        x, base = r.left() + px(22), r.center().y() + px(12)
        for k in range(4):
            bh = px(8) + k * px(6)
            _box(p, QRectF(x + k * px(8), base - bh, px(5), bh), T.OK if k < row.bars else T.TRACK_OFF, None, 1.5)
        right = r.right() - px(16)
        action = QFontMetricsF(font(K.text - 1, True)).horizontalAdvance(row.value) + px(28)
        abox = QRectF(right - action, r.top() + px(9), action, r.height() - px(18))
        _box(p, abox, T.CARD, T.BLUE if row.act is not None else T.LINE, 8, 1.5)
        _text(p, abox, row.value, K.text - 1, T.BLUE_HI if row.act is not None else T.DIM, True, Qt.AlignmentFlag.AlignHCenter)
        right = abox.left() - px(12)
        tone = TONES.get(row.tone, T.DIM)
        cw = QFontMetricsF(font(K.text - 4, True)).horizontalAdvance(row.chip) + px(30)
        chip = QRectF(right - cw, r.center().y() - px(13), cw, px(26))
        _box(p, chip, T.CARD, tone, 13, 1)
        p.setBrush(QColor(tone))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(chip.left() + px(10), chip.center().y() - px(4), px(8), px(8)))
        _text(p, chip.adjusted(px(14), 0, 0, 0), row.chip, K.text - 4, tone, True, Qt.AlignmentFlag.AlignHCenter)
        left = x + px(44)
        width = max(px(100), chip.left() - left - px(12))
        fm = QFontMetricsF(font(K.text, True))
        _text(p, QRectF(left, r.top() + px(4), width, px(28)), fm.elidedText(row.head, Qt.TextElideMode.ElideRight, round(width)),
              K.text, colour, True)
        _text(p, QRectF(left, r.top() + px(28), width, px(22)), row.meta, K.text - 6, T.DIM)

    @staticmethod
    def _heading(p: QPainter, text: str, r: QRectF) -> None:
        """A section heading: an accent tick, the label, and a hairline that carries on to the right edge."""
        mid = r.center().y() + px(6)
        _box(p, QRectF(r.left() + px(14), mid - px(9), px(4), px(18)), T.BLUE, None, 2)
        x = r.left() + px(28)
        width = QFontMetricsF(font(K.text - 3, True)).horizontalAdvance(text) + px(4)
        _text(p, QRectF(x, mid - px(14), width, px(28)), text, K.text - 3, T.DIM, True)
        p.setPen(QPen(QColor(T.LINE), px(1)))
        p.drawLine(round(x + width + px(14)), round(mid), round(r.right() - px(6)), round(mid))

    @staticmethod
    def _off(row: Row) -> bool:
        """A control the pad cannot work now (its widget is disabled): drawn faint."""
        if row.kind == "value":
            return row.adj is None
        return row.kind in ("toggle", "button", "pick", "text") and row.act is None

    def _row(self, p: QPainter, i: int, r: QRectF) -> None:
        """One row in its kind's look; the selected one is filled and carries an accent bar, with the pad focus a thick white outline."""
        row, on = self.rows[i], i == self.sel
        if self.icons:
            self._category(p, i, r)
            return
        if row.kind in ("gap", "chart", "info", "title", "keys"):
            self._plain(p, row, on, r)
            return
        on = on and not self.dim
        armed = self.armed == row.ident() and bool(row.confirm)
        off = not self.categories and self._off(row)
        if self.categories:
            fill = T.SELECTED if on else None
        else:
            fill = T.WARN_BG if armed else T.FOCUS if on and self.ring else T.SELECTED if on else T.ROW
        p.setOpacity(0.45 if off else 1.0)
        _box(p, r, fill, T.WARN if armed else T.LINE if not on else None, K.r_row)
        if on and self.ring:
            _box(p, r, None, T.WHITE, K.r_row, K.focus_ring)
        elif on:
            _box(p, QRectF(r.left() + px(6), r.top() + px(12), px(4), r.height() - px(24)), T.BLUE, None, 2)
        text = row.confirm if armed else row.text
        colour = T.WARN if armed else T.FG if on or not self.categories else T.DIM
        if row.kind == "button" and row.head and not armed and not self.categories:
            self._device(p, row, colour, r)
        elif row.kind == "button" and not self.categories:
            _text(p, r, text, K.text, colour, True, Qt.AlignmentFlag.AlignHCenter)
        elif row.kind == "toggle":
            self._switch(p, r, row.on)
            self._caption(p, r.adjusted(px(22), 0, -px(150), 0), text, colour, True)
        elif row.kind in ("value", "pick", "text"):
            chip = self._chip(p, r, row, on)
            self._caption(p, r.adjusted(px(22), 0, -(r.right() - chip.left()) - px(12), 0), text, colour, True)
        else:
            self._caption(p, r.adjusted(px(22), 0, -px(14), 0), text, colour, on or not self.categories)
        p.setOpacity(1.0)

    def _category(self, p: QPainter, i: int, r: QRectF) -> None:
        """A category of the settings: its mark and name, the chosen one filled."""
        on = i == self.sel
        if on:
            cset.box(p, r, T.SELECTED, T.WHITE if self.ring else None, 10, 3)
        mark = QRect(round(r.left() + px(16)), round(r.center().y() - px(12)), px(24), px(24))
        self.icons[i].paint(p, mark, state=QIcon.State.On if on else QIcon.State.Off)
        cset.text(p, r.adjusted(px(52), 0, 0, 0), self.rows[i].text, K.text, T.FG if on else T.LIGHT,
                  QFont.Weight.DemiBold if on else QFont.Weight.Normal)

    @staticmethod
    def _caption(p: QPainter, r: QRectF, text: str, colour: str, bold: bool) -> None:
        """The caption of a row; one that does not fit on a line goes on two, a size smaller, instead of being cut."""
        size = K.text
        if QFontMetricsF(font(size, bold)).horizontalAdvance(text) > r.width():
            size = K.text - 3
            r = r.adjusted(0, px(2), 0, -px(2))
        p.setFont(font(size, bold))
        p.setPen(QColor(colour))
        p.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, text)

    @staticmethod
    def _chip(p: QPainter, r: QRectF, row: Row, on: bool) -> QRectF:
        """The value of a row in a rounded chip at the right end; a ``value`` row has the arrows that left / right turn into changes."""
        fnt = font(K.text + 1, True)
        fm = QFontMetricsF(fnt)
        arrows = row.kind == "value" and row.adj is not None
        inner = px(54) if arrows else px(26)
        gap = px(8)
        glyph_w = sum(fm.horizontalAdvance(g) + gap for g, _col in row.glyphs) - gap if row.glyphs else 0
        width = min((glyph_w if row.glyphs else fm.horizontalAdvance(row.value)) + inner, r.width() * 0.56)
        chip = QRectF(r.right() - px(14) - width, r.top() + px(8), width, r.height() - px(16))
        edge = T.WARN if row.tone == "warn" else T.BLUE if on else T.LINE
        _box(p, chip, T.CARD, edge, 8, 1.5 if on else 1)
        if row.glyphs:
            x = chip.center().x() - glyph_w / 2
            for g, colour in row.glyphs:
                w = fm.horizontalAdvance(g)
                _text(p, QRectF(x, chip.top(), w + px(2), chip.height()), g, K.text + 1, colour, True)
                x += w + gap
        else:
            shown = fm.elidedText(row.value, Qt.TextElideMode.ElideRight, round(width - inner) + px(6))
            _text(p, chip, shown, K.text + 1, T.WARN if row.tone == "warn" else T.BLUE_HI, True, Qt.AlignmentFlag.AlignHCenter)
        if arrows:
            for glyph, x in (("‹", chip.left()), ("›", chip.right() - px(30))):
                _text(p, QRectF(x, chip.top(), px(30), chip.height()), glyph, K.text + 4, T.BLUE_HI if on else T.DIM, True,
                      Qt.AlignmentFlag.AlignHCenter)
        return chip

    @staticmethod
    def _chart(p: QPainter, row: Row, r: QRectF) -> None:
        """A chart row: the chart of the last minute over the row and the "gap" row under it."""
        box = QRectF(r.left() + px(10), r.top(), r.width() - px(20), px(STEP) * pages.CHART_STEPS - px(STEP - ROW_H) - px(10))
        floor, zero, fixed = row.scale
        colour = QColor(TONES.get(row.tone, T.BLUE_HI))
        rx_qt_diag.paint_chart(p, box, list(row.plot), colour, floor, zero, fixed, font_px=K.text - 4)

    @staticmethod
    def _switch(p: QPainter, r: QRectF, on: bool) -> None:
        """The on / off switch at the right end of a toggle row."""
        w, h = px(52), px(28)
        track = QRectF(r.right() - px(18) - w, r.center().y() - h / 2, w, h)
        _text(p, QRectF(track.left() - px(70), r.top(), px(62), r.height()), _("Wł.") if on else _("Wył."), K.text - 3,
              T.OK if on else T.DIM, True, Qt.AlignmentFlag.AlignRight)
        _box(p, track, T.BLUE if on else T.TRACK_OFF, None, 14)
        knob = h - px(6)
        x = track.right() - knob - px(3) if on else track.left() + px(3)
        p.setBrush(QColor(T.WHITE))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(x, track.center().y() - knob / 2, knob, knob))


class SettingsList(RowList):
    """The settings' rows as cards of their own height (rx_qt_csettings paints them); scrolls by whole cards."""

    def _heights(self, width: float) -> list[float]:
        """The height of every row at a width."""
        return [cset.measure(r, i == self.sel, width) for i, r in enumerate(self.rows)]

    def _places(self) -> list[tuple[float, float]]:
        """(top, height) of every row, from the top of the whole list."""
        out, y = [], 0.0
        for h in self._heights(self._width()):
            out.append((y, h))
            y += h + px(cset.ROW_GAP)
        return out

    def scrolls(self) -> bool:
        """Whether the cards are taller than the list."""
        heights = self._heights(float(self.width()))
        return bool(heights) and sum(heights) + px(cset.ROW_GAP) * (len(heights) - 1) > self.height()

    def visible_rows(self) -> int:
        """How many whole rows fit from the first shown one."""
        places = self._places()[self.top:]
        return max(1, sum(y + h - places[0][0] <= self.height() for y, h in places))

    def _scroll(self) -> None:
        """Bring the selected card into view with the heading above it; at either end everything up to the edge."""
        places = self._places()
        if not places:
            self.top = 0
            return
        stops = [i for i, r in enumerate(self.rows) if r.focusable()]
        first = self.sel
        while first > 0 and not self.rows[first - 1].focusable():
            first -= 1
        last = len(self.rows) - 1 if stops and self.sel == stops[-1] else self.sel
        end = places[last][0] + places[last][1]
        self.top = min(self.top, first, len(places) - 1)
        while self.top < self.sel and end - places[self.top][0] > self.height():
            self.top += 1

    def row_rect(self, i: int, rows: int = 1) -> QRectF:
        """Where row ``i`` is drawn (``rows`` > 1: room for a text editor of that many lines)."""
        places = self._places()
        y, h = places[i][0] - places[self.top][0], places[i][1]
        return QRectF(0, y, self._width(), h if rows == 1 else max(h, min(float(px(STEP) * rows), self.height() - y)))

    def _index_at(self, y: float) -> int | None:
        """The row under a y coordinate, or None."""
        places = self._places()
        y += places[self.top][0] if places else 0
        return next((i for i, (top, h) in enumerate(places) if i >= self.top and top <= y < top + h), None)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The cards from the first shown one on, and the scroll bar."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i in range(self.top, len(self.rows)):
            r = self.row_rect(i)
            if r.top() > self.height():
                break
            row = self.rows[i]
            on = i == self.sel and not self.dim and row.focusable()
            cset.paint(p, r, row, on=on, ring=self.ring, armed=self.armed == row.ident() and bool(row.confirm), editing=row.value)
        if self.scrolls():
            self._bar(p)


class Heading(QWidget):
    """The name of the settings page over its cards."""

    def __init__(self) -> None:
        """No name yet."""
        super().__init__()
        self._text = ""
        self.setFixedHeight(px(46))

    def set_text(self, text: str) -> None:
        """Another name."""
        if text != self._text:
            self._text = text
            self.setAccessibleName(text)
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The name, 30 px."""
        p = QPainter(self)
        cset.text(p, QRectF(0, 0, self.width(), px(36)), self._text, 30, T.FG, QFont.Weight.Bold)


class Crumb(QWidget):
    """The line above a long list: where the selection is (category, section) and which row of how many."""

    def __init__(self) -> None:
        """An empty line."""
        super().__init__()
        self.path = ""
        self.where = ""
        self.setFixedHeight(px(CRUMB_H))

    def set_state(self, path: str, where: str) -> None:
        """New text; repaints only when it differs."""
        if (path, where) != (self.path, self.where):
            self.path, self.where = path, where
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The path at the left, the position at the right."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _text(p, QRectF(px(6), 0, self.width() - px(120), self.height()), self.path, K.text - 4, T.DIM, True)
        _text(p, QRectF(0, 0, self.width() - px(6), self.height()), self.where, K.text - 4, T.DIM, True, Qt.AlignmentFlag.AlignRight)


class DescCard(QWidget):
    """The explanation of the selected row under the list, on a card with an "i" mark; it always has the same height."""

    def __init__(self) -> None:
        """An empty card."""
        super().__init__()
        self._text = ""
        self.setFixedHeight(px(DESC_H))

    def text(self) -> str:
        """The text shown."""
        return self._text

    def setText(self, text: str) -> None:
        """Show ``text`` (an empty one leaves the card empty); repaints only when it differs."""
        if text != self._text:
            self._text = text
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """A rounded card with the mark and the wrapped text, or nothing while there is nothing to say."""
        if not self._text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _box(p, QRectF(self.rect()).adjusted(0, px(2), 0, -px(2)), T.CARD, T.LINE, K.r_row)
        mark = QRectF(px(14), (self.height() - px(26)) / 2, px(26), px(26))
        _box(p, mark, None, T.BLUE, 13, 1.5)
        _text(p, mark, "i", K.text - 3, T.BLUE_HI, True, Qt.AlignmentFlag.AlignHCenter)
        area = QRectF(px(54), px(4), self.width() - px(70), self.height() - px(8))
        size, fits = self.fitting(area)
        p.setFont(font(size))
        p.setPen(QColor(T.FG))
        p.drawText(area, Qt.AlignmentFlag.AlignLeft | (Qt.AlignmentFlag.AlignVCenter if fits else Qt.AlignmentFlag.AlignTop)
                   | Qt.TextFlag.TextWordWrap, self._text)

    def fitting(self, area: QRectF) -> tuple[float, bool]:
        """The largest type size in which the text fits ``area``, and whether any does (else its beginning is shown)."""
        for size in DESC_SIZES:
            box = QFontMetricsF(font(size)).boundingRect(QRectF(0, 0, area.width(), 1e4), Qt.TextFlag.TextWordWrap, self._text)
            if box.height() <= area.height() + px(2):
                return size, True
        return DESC_SIZES[-1], False


class PadGrid(QWidget):
    """The overview of all pads: a card per shown pad (picture, name, battery, latency); the selected one is outlined."""

    clicked = Signal(int)

    def __init__(self) -> None:
        """No pads yet."""
        super().__init__()
        self.slots: list[int] = []
        self.sel = 0                    # an index into slots
        self.ring = False
        self._sig: tuple[object, ...] = ()
        self.setMouseTracking(True)

    def set_slots(self, slots: list[int], now: float) -> None:
        """The shown pads; repaints only when the visible data changed."""
        if self.sel < len(self.slots) and self.slots[self.sel] in slots:
            self.sel = slots.index(self.slots[self.sel])       # a pad that joined before it does not move the selection to another pad
        self.slots = slots
        self.sel = min(self.sel, max(0, len(slots) - 1))
        tiles = [tile_data(s, now, True) for s in slots]
        data = tuple((s, d.kind, d.online, d.pct, d.ms, d.charging) for s, d in zip(slots, tiles, strict=True))
        if data != self._sig:
            self._sig = data
            batt.CLOCK.watch(self, any(animated(d) for d in tiles))
            self.update()

    def walk(self, dx: int, dy: int) -> None:
        """Select a neighbouring card."""
        if self.slots:
            self.sel = max(0, min(len(self.slots) - 1, self.sel + dx + dy * GRID_COLS))
            self.update()

    def _rect(self, k: int) -> QRectF:
        """The card of the k-th pad."""
        rows = max(1, -(-len(self.slots) // GRID_COLS))
        gap = px(12)
        w = (self.width() - gap * (GRID_COLS - 1)) / GRID_COLS
        h = min(self.height(), px(300) * rows) / rows - (gap if rows > 1 else 0)
        return QRectF((k % GRID_COLS) * (w + gap), (k // GRID_COLS) * (h + gap), w, h)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click on a card selects its pad."""
        for k, s in enumerate(self.slots):
            if self._rect(k).contains(e.position()):
                self.sel = k
                self.clicked.emit(s)
                return

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the cards."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic()
        for k, slot in enumerate(self.slots):
            r, d = self._rect(k), tile_data(slot, now, True)
            on = k == self.sel
            _box(p, r, T.ROW if on else T.CARD, T.WHITE if on and self.ring else T.BLUE if on else T.LINE, T.CONSOLE.r_card,
                 K.focus_ring if on and self.ring else 1)
            _text(p, QRectF(r.x() + px(14), r.y() + px(8), r.width() - px(28), px(26)), f"P{slot + 1} · {d.title}", K.text - 2, T.FG, True)
            side = r.width() - px(40)
            img = art.static_layer(d.kind, max(100, round(side / 25) * 25), max(70, round(side / 25) * 25 * 7 // 10))
            p.drawImage(QRectF(r.x() + px(20), r.y() + px(36), side, side * 0.7), img)
            y = r.bottom() - px(40)
            pct = "—" if d.pct is None else f"{d.pct}%"
            colour = batt.level_colour(d.pct, d.low, d.charging)
            glyph = QRectF(r.x() + px(14), y + px(14) - px(9), px(36), px(18))
            batt.paint_battery(p, glyph, d.pct, colour, d.charging)
            label_c = T.CHARGE if d.charging else T.WARN if d.low else T.FG
            text = pct + ("  " + (_("Naładowany") if d.pct is not None and d.pct >= batt.FULL else _("Ładuje się")) if d.charging else "")
            _text(p, QRectF(glyph.right() + px(10), y, r.width() / 2, px(28)), text, K.text, label_c, True)
            _text(p, QRectF(r.right() - px(104), y, px(90), px(28)), d.ms, K.text, T.OK, True, Qt.AlignmentFlag.AlignRight)


class ConsoleTabs(QWidget):
    """The tab bar: an L1 pill, the tabs on a strip of their own, an R1 pill."""

    picked = Signal(int)

    def __init__(self) -> None:
        """Start on the first tab with DualSense glyphs."""
        super().__init__()
        self.names = pages.tab_names()
        self.current = 0
        self.g = glyphs(art.DUALSENSE)
        self.setFixedHeight(px(TABS_H))
        self._spans: list[tuple[float, float]] = []
        self._l1_end, self._r1_start = 0.0, 1e9           # the extent of the L1 / R1 pills (set by the paint)

    def set_current(self, i: int, kind: str) -> None:
        """Select a tab and take the shoulder button names of the active pad type."""
        g = glyphs(kind)
        if i != self.current or g != self.g:
            self.current, self.g = i, g
            self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A click on a tab picks it; a click on the L1 / R1 pill goes to the previous / next tab."""
        x = e.position().x()
        if x <= self._l1_end:
            i = self.current - 1
        elif x >= self._r1_start:
            i = self.current + 1
        else:
            i = next((k for k, (x0, x1) in enumerate(self._spans) if x0 <= x <= x1), -1)
        if 0 <= i < len(self.names):           # one pick per click: a second one would confirm leaving unsaved settings
            self.picked.emit(i)

    def _shoulder(self, p: QPainter, x: float, glyph: str, usable: bool) -> float:
        """A pill with the name of a shoulder button, faint when there is no tab that way; returns its width."""
        h = float(self.height())
        width = max(float(px(48)), QFontMetricsF(font(K.text - 3, True)).horizontalAdvance(glyph) + px(26))
        box = QRectF(x, px(3), width, h - px(6))
        p.setOpacity(1.0 if usable else 0.4)
        _box(p, box, T.ROW, T.LINE_HI, box.height() / 2, 1.5)
        _text(p, box, glyph, K.text - 3, T.FG, True, Qt.AlignmentFlag.AlignHCenter)
        p.setOpacity(1.0)
        return width

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The L1 pill at the left edge, the R1 pill at the right edge, and between them the tabs on their own rounded strip."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h, gap = float(self.height()), float(px(10))
        last = len(self.names) - 1
        self._l1_end = self._shoulder(p, 0.0, self.g["l1"], self.current > 0)
        r_w = max(float(px(48)), QFontMetricsF(font(K.text - 3, True)).horizontalAdvance(self.g["r1"]) + px(26))
        self._r1_start = self.width() - r_w
        self._shoulder(p, self._r1_start, self.g["r1"], self.current < last)
        strip = QRectF(self._l1_end + gap, 0, self._r1_start - self._l1_end - 2 * gap, h)
        _box(p, strip, T.CARD, T.LINE, h / 2)
        fm = QFontMetricsF(font(K.text - 1, True))
        self._spans = self._places([fm.horizontalAdvance(name) for name in self.names], strip.left() + px(4), strip.width() - px(8))
        inside = QPainterPath()
        inside.addRoundedRect(strip, h / 2, h / 2)
        p.setClipPath(inside)
        for i, (name, (x0, x1)) in enumerate(zip(self.names, self._spans, strict=True)):
            if i == self.current:
                _box(p, QRectF(x0, px(4), x1 - x0, h - px(8)), T.BLUE_FILL, None, (h - px(8)) / 2)
            _text(p, QRectF(x0, 0, x1 - x0, h), name, K.text - 1, T.FG if i == self.current else T.DIM, True,
                  Qt.AlignmentFlag.AlignHCenter)

    def _places(self, texts: list[float], left: float, room: float) -> list[tuple[float, float]]:
        """Where each tab is (left, right edge) for its text width: centred in ``room`` when they fit.

        In a narrow window they move closer together first; when that is not enough, the strip scrolls to the current tab.
        """
        pad, gap = px(34), px(8)
        if sum(texts) + pad * len(texts) + gap * (len(texts) - 1) > room:
            pad, gap = px(18), px(4)
        spans, x = [], 0.0
        for w in texts:
            spans.append((x, x + w + pad))
            x += w + pad + gap
        total = x - gap
        x0, x1 = spans[self.current]
        shift = (room - total) / 2 if total <= room else -max(0.0, min(total - room, (x0 + x1 - room) / 2))
        return [(left + shift + a, left + shift + b) for a, b in spans]


class Footer(QWidget):
    """The 54 px bar at the bottom: button hints for the active pad type, or one line of text; an optional ring at the right."""

    def __init__(self) -> None:
        """An empty bar."""
        super().__init__()
        self.hints: list[tuple[str, str]] = []
        self.drawn: list[tuple[str, str]] = []      # the settings' hints: a drawn control (rx_qt_csettings) and what it does
        self.note = ""
        self.ring = 0.0
        self.badge = ""
        self.sender: tuple[str, str, int | None, bool] = ("", "ok", None, False)   # (text, level, battery %, charging)
        self.setFixedHeight(px(K.footer))

    def set_state(self, hints: list[tuple[str, str]], note: str = "", ring: float = 0.0, badge: str = "",
                  drawn: list[tuple[str, str]] | None = None) -> None:
        """New content (``badge``: a warning kept at the right end, e.g. unsaved changes); repaints only when it differs."""
        if (hints, note, ring, badge, drawn or []) != (self.hints, self.note, self.ring, self.badge, self.drawn):
            self.hints, self.note, self.ring, self.badge, self.drawn = hints, note, ring, badge, drawn or []
            self.update()

    def set_sender(self, sender: tuple[str, str, int | None, bool]) -> None:
        """The sender's state for the pill at the right end; repaints only on a change."""
        if sender != self.sender:
            self.sender = sender
            self.update()

    def _paint_drawn(self, p: QPainter) -> None:
        """The settings' bar: a line over it, the drawn controls with what they do, a message or "unsaved" at the right."""
        p.fillRect(self.rect(), QColor(T.BG))
        p.fillRect(QRectF(0, 0, self.width(), 1), QColor(T.LINE))
        x, h = float(px(32)), float(self.height())
        said = self.note or self.badge
        room = QFontMetricsF(cset.font(cset.DESC)).horizontalAdvance(said) + px(32) if said else 0
        if said:
            wide = min(room, self.width() - px(64))
            _footer_text(p, QRectF(self.width() - px(32) - wide + px(32), 0, wide, h), said, T.LIGHT if self.note else T.WARN)
        for kind, does in self.drawn:
            need = px(46) + QFontMetricsF(cset.font(cset.DESC)).horizontalAdvance(does)
            if x + need > self.width() - px(32) - room:
                break
            x += cset.paint_hint(p, x, h / 2, kind) + px(10)
            x += _footer_text(p, QRectF(x, 0, need + px(20), h), does, T.LIGHT) + px(32)

    def _sender_pill(self, p: QPainter, y: float, right: float) -> float:
        """Paint the sender pill ending at ``right`` (the battery is its fill, like the PC layout's pill); return its left edge."""
        text, level, pct, charging = self.sender
        if not text:
            return right
        colour = QColor(LEVEL[level])
        fm = QFontMetricsF(font(K.text - 2, True))
        glyph_w = px(30) if pct is not None else 0
        width = fm.horizontalAdvance(text) + px(54) + (glyph_w + px(6) if pct is not None else 0)
        box = QRectF(right - width, y, width, px(PILL_H))
        path = QPainterPath()
        path.addRoundedRect(box, px(PILL_H) / 2, px(PILL_H) / 2)
        p.save()
        p.setClipPath(path)
        p.fillPath(path, QColor(T.ROW))
        p.restore()
        p.setPen(QPen(QColor(T.LINE_HI), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, px(PILL_H) / 2, px(PILL_H) / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour)
        p.drawEllipse(QRectF(box.x() + px(14), box.center().y() - px(5), px(10), px(10)))
        _text(p, box.adjusted(px(32), 0, 0, 0), text, K.text - 2, T.FG, True)
        if pct is not None:
            glyph = QRectF(box.right() - px(18) - glyph_w, box.center().y() - glyph_w / 4, glyph_w, glyph_w / 2)
            batt.paint_battery(p, glyph, pct, QColor(T.CHARGE) if charging else colour, charging)
        return box.x() - px(12)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the pills with their labels (or the note) on the card colour."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.drawn:
            self._paint_drawn(p)
            return
        p.fillRect(self.rect(), QColor(T.CARD))
        y = (self.height() - px(PILL_H)) / 2
        if self.note:
            _text(p, QRectF(px(18), y, self.width() - px(100), px(PILL_H)), self.note, K.text - 2, T.DIM)
        right = self._sender_pill(p, y, float(self.width() - px(18) - (px(46) if self.ring > 0 else 0)))
        if self.badge and not self.note:
            width = QFontMetricsF(font(K.text - 2, True)).horizontalAdvance(self.badge) + px(30)
            box = QRectF(right - width, y, width, px(PILL_H))
            _box(p, box, T.WARN_BG, T.WARN, PILL_H / 2, 1.5)
            _text(p, box, self.badge, K.text - 2, T.WARN, True, Qt.AlignmentFlag.AlignHCenter)
            right = box.x() - px(12)
        x = float(px(18))
        gm, lm = QFontMetricsF(font(K.text - 3, True)), QFontMetricsF(font(K.text - 2))
        hints = () if self.note else self.hints
        sizes = [(max(px(PILL_H), gm.horizontalAdvance(g) + px(18)), lm.horizontalAdvance(lab)) for g, lab in hints]
        gap = px(34) if x + sum(gw + lw + px(34) for gw, lw in sizes) <= right else px(18)    # tight: closer together first
        for (glyph, lab), (gw, lw) in zip(hints, sizes, strict=True):
            if x + gw + px(8) + lw > right:     # a narrow screen: the hints that do not fit before the pills are left out
                break
            _box(p, QRectF(x, y, gw, px(PILL_H)), T.ROW, T.LINE_HI, PILL_H / 2, 1.5)
            _text(p, QRectF(x, y, gw, px(PILL_H)), glyph, K.text - 3, T.FG, True, Qt.AlignmentFlag.AlignHCenter)
            _text(p, QRectF(x + gw + px(8), y, lw + px(4), px(PILL_H)), lab, K.text - 2)
            x += gw + lw + gap
        if self.ring > 0:
            _ring(p, QRectF(self.width() - px(52), (self.height() - px(34)) / 2, px(34), px(34)), self.ring, T.WARN)


def _footer_text(p: QPainter, r: QRectF, text: str, colour: str) -> float:
    """A text of the settings' bar; returns its width."""
    cset.text(p, r, text, cset.DESC, colour)
    return QFontMetricsF(cset.font(cset.DESC)).horizontalAdvance(text)


def _ring(p: QPainter, r: QRectF, frac: float, colour: str) -> None:
    """A progress ring: a grey track and an arc of ``frac`` of the full circle from the top."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(T.LINE), px(5)))
    p.drawEllipse(r)
    p.setPen(QPen(QColor(colour), px(5)))
    p.drawArc(r, 90 * 16, -round(360 * 16 * frac))


class HomeBar(QWidget):
    """The big row under the pad: "Cross works like ‹ ○ ›", the listening bar, or the Test hint."""

    def __init__(self, shell: ConsoleShell) -> None:
        """Bound to the shell, which knows the state."""
        super().__init__()
        self.shell = shell
        self._sig: tuple[object, ...] = ()
        self.setFixedHeight(px(BAR_H))

    def refresh(self, now: float) -> None:
        """Repaint when what the bar says changed (the ring moves every tick while it is held)."""
        sig = self.shell.bar_text(now)
        if sig != self._sig:
            self._sig = sig
            self.update()

    def mousePressEvent(self, _e: QMouseEvent) -> None:
        """A click on the bar of the Test view leaves it (the way out when no pad is connected to hold the buttons)."""
        self.shell.leave_test()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the bar in its state."""
        mode, a, b, ring = self._sig if self._sig else self.shell.bar_text(time.monotonic())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        if mode == "listen":
            _box(p, r, T.CYAN_BG, T.CYAN, 14, 3)
            self._ask(p, r.adjusted(px(20), 0, -px(70), 0), str(a), K.text + 4, T.FG, str(b))
            _ring(p, QRectF(r.right() - px(60), r.y() + px(10), px(42), px(42)), float(str(ring) or 0), T.WARN)
        elif mode == "empty":
            _box(p, r, T.CARD, T.WARN, 14, 2)
            self._ask(p, r.adjusted(px(22), 0, -px(22), 0), str(a), K.text + 4, T.WARN, str(b))
        elif mode == "test":
            _box(p, r, T.CARD, T.LINE, 14)
            self._ask(p, r.adjusted(px(22), 0, -px(80), 0), str(a), K.text + 2, T.FG)
            _ring(p, QRectF(r.right() - px(60), r.y() + px(10), px(42), px(42)), float(str(ring) or 0), T.CYAN)
        elif mode == "pick":
            _box(p, r, T.FOCUS, T.WHITE if self.shell.source == "pad" else T.LINE, 14, K.focus_ring if self.shell.source == "pad" else 1)
            self._ask(p, r.adjusted(px(22), 0, -px(22), 0), str(a), K.text + 6, T.FG, str(b), K.text - 1)
        else:
            _box(p, r, T.FOCUS, T.CYAN, 14, K.focus_ring)
            k = min(1.0, r.width() / px(1100))         # a narrow window: the columns move closer together
            target = QRectF(r.x() + px(540) * k, r.y(), r.width() - px(540) * k - px(22), r.height())
            _text(p, r.adjusted(px(22), 0, 0, 0), str(a), K.text + 7, T.FG, True)
            _text(p, QRectF(r.x() + px(380) * k, r.y(), px(160), r.height()), _("działa jak"), K.text, T.DIM)
            self._ask(p, target, f"‹   {b}   ›", K.text + 9, T.CYAN, _("gałka lub d-pad: inny cel"))

    @staticmethod
    def _ask(p: QPainter, r: QRectF, text: str, size: float, colour: str, hint: str = "", hint_size: float = K.text - 2) -> None:
        """The bar's text at the left and its hint at the right; in a narrow window either goes on two lines instead of being cut."""
        taken = min(QFontMetricsF(font(size, True)).horizontalAdvance(text), r.width() * (0.66 if hint else 1.0)) + px(2)
        if taken < r.width() * (0.66 if hint else 1.0):
            _text(p, r, text, size, colour, True)
        else:
            RowList._caption(p, QRectF(r.x(), r.y(), taken, r.height()), text, colour, True)
        if hint:
            p.setFont(font(hint_size))
            p.setPen(QColor(T.DIM))
            p.drawText(r.adjusted(taken + px(16), 0, 0, 0),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, hint)


class HomeHeader(QWidget):
    """The line above the pad: where we are, the three remap steps, and which pad the L2 / R2 buttons will switch to."""

    def __init__(self) -> None:
        """Two texts and the step pills."""
        super().__init__()
        self.title = self.right = ""
        self.step = 0                                   # 1..3 = the active remap step, 0 = no steps (the Test view)
        self.setFixedHeight(px(HEADER_H))

    def set_texts(self, title: str, right: str) -> None:
        """New texts; repaints only on a change."""
        if (title, right) != (self.title, self.right):
            self.title, self.right = title, right
            self.update()

    def set_step(self, step: int) -> None:
        """The active remap step (0 hides the pills)."""
        if step != self.step:
            self.step = step
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the texts and the step pills."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _text(p, QRectF(px(4), 0, px(260), self.height()), self.title, K.text + 1, T.DIM, True)
        fm = QFontMetricsF(font(K.text - 3, True))
        need = fm.horizontalAdvance(self.right) + px(4)
        left = self._steps(p, need) if self.step else 0.0
        room = self.width() - px(4) - left
        _text(p, QRectF(left, 0, room, self.height()), fm.elidedText(self.right, Qt.TextElideMode.ElideRight, round(room)), K.text - 3,
              T.DIM, True, Qt.AlignmentFlag.AlignRight)

    def _steps(self, p: QPainter, need: float) -> float:
        """Paint the step pills; returns where they end.

        When ``need`` px for the pad's name would not be left after them, they move left; when that is not enough either, only the
        active one keeps its caption. Every step is measured as the active (bold) one, so the pills stay put from step to step.
        """
        def width(i: int, name: str) -> float:
            return QFontMetricsF(font(K.text, i == self.step)).horizontalAdvance(_(name)) + px(76)
        x, h = float(px(280)), self.height() - px(8)
        bold = QFontMetricsF(font(K.text, True))
        room = self.width() - need - sum(bold.horizontalAdvance(_(name)) + px(76 + 22) for name in STEP_NAMES)
        left = QFontMetricsF(font(K.text + 1, True)).horizontalAdvance(self.title) + px(24)
        short = left > room
        if x > room:
            x = left if short else room
        for i, name in enumerate(STEP_NAMES, 1):
            caption = _(name) if not short or i == self.step else ""
            w = width(i, name) if caption else float(px(48))
            r = QRectF(x, px(4), w, h)
            done, active = i < self.step, i == self.step
            _box(p, r, T.BLUE_FILL if active else (T.OK_BG if done else T.CARD), None if active else T.LINE, h / 2, 1.5)
            c = QRectF(r.x() + px(10), r.y() + (h - px(28)) / 2, px(28), px(28))
            tone = T.OK if done else (T.FG if active else T.DIM)
            _text(p, c, "✓" if done else str(i), K.text - 3, tone, True, Qt.AlignmentFlag.AlignHCenter)
            _text(p, QRectF(r.x() + px(44), r.y(), w - px(50), h), caption, K.text, T.FG if active or done else T.DIM, active)
            x += w + px(22)
            if i < len(STEP_NAMES):
                _text(p, QRectF(x - px(20), 0, px(18), self.height()), "›", K.text + 3, T.DIM, False, Qt.AlignmentFlag.AlignHCenter)
        return x


class ChangesPanel(QWidget):
    """The remaps made so far, next to the pad: a colour chip (the arrow's colour) and "✕ ⇄ ○" per link, the source in focus marked."""

    def __init__(self, shell: ConsoleShell) -> None:
        """Bound to the shell, which knows the pad and the step."""
        super().__init__()
        self.shell = shell
        self._sig: tuple[object, ...] = ()
        self.setFixedWidth(px(CHANGES_W))

    def rows(self) -> list[tuple[str, str, bool]]:
        """(colour, "✕ ⇄ ○", is the source in focus) per link of the pad's profile."""
        pad = self.shell.win.pad
        src = self.shell._src()
        out = []
        for link in pad.links:
            sym = "⇄" if link.swap else "→"
            dst = _("wył.") if link.dst is None else pad.name_of(link.dst)
            out.append((link.colour, f"{pad.name_of(link.src)}  {sym}  {dst}", src in (link.src, link.dst)))
        return out

    @staticmethod
    def fitting(rows: list[tuple[str, str, bool]], room: int) -> tuple[list[tuple[str, str, bool]], int]:
        """The rows to draw in ``room`` places and how many are left out ("+n" takes the last place); the one in focus always stays."""
        if len(rows) <= room:
            return rows, 0
        shown, rest = rows[:max(1, room - 1)], rows[max(1, room - 1):]
        if focus := [r for r in rest if r[2]]:
            shown[-1] = focus[0]
        return shown, len(rows) - len(shown)

    def refresh(self) -> None:
        """Repaint when the list, the focus or the pending preview changed."""
        sh = self.shell
        sig = (tuple(self.rows()), sh.step, sh.cand, sh._src(), sh.kind())
        if sig != self._sig:
            self._sig = sig
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The panel: title, one row per remap, the pending preview and the two shortcuts."""
        sh = self.shell
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 0, -1, -1)
        _box(p, r, T.CARD, T.LINE, K.r_panel)
        rows = self.rows()
        title = _("Przypisania ({n})").format(n=len(rows))        # arrows only; the PC editor counts every change
        _text(p, QRectF(px(18), px(8), r.width() - px(36), px(40)), title, K.text + 1, T.FG, True)
        y = float(px(54))
        room = int((r.bottom() - px(92) - y) // px(62)) - (sh.step == TARGET)      # above the two hints, less the pending preview
        rows, hidden = self.fitting(rows, room)
        for colour, caption, focus in rows:
            rr = QRectF(px(10), y, r.width() - px(20), px(54))
            _box(p, rr, T.FOCUS if focus else T.ROW, T.WHITE if focus and sh.source == "pad" else None, 11, K.focus_ring - 1)
            _box(p, QRectF(rr.x() + px(10), rr.y() + px(12), px(8), px(30)), colour, None, 4)
            _text(p, rr.adjusted(px(28), 0, -px(8), 0), caption, K.text + 2, T.FG, True)
            y += px(62)
        if hidden:
            _text(p, QRectF(px(38), y, r.width() - px(56), px(54)), f"+{hidden}", K.text + 2, T.DIM, True)
            y += px(62)
        if sh.step == TARGET:
            rr = QRectF(px(10), y, r.width() - px(20), px(54))
            p.setBrush(QColor(53, 214, 255, 25))
            pen = QPen(QColor(T.CYAN), px(2))
            pen.setDashPattern([4, 3])
            p.setPen(pen)
            p.drawRoundedRect(rr, px(11), px(11))
            pad, src = sh.win.pad, sh._src()
            dst = _("wył.") if not sh.cand else pad.name_of(sh.cand)
            _text(p, rr.adjusted(px(16), 0, -px(8), 0), f"{pad.name_of(src)}  →  {dst}", K.text + 2, T.CYAN, True)
        g = glyphs(sh.kind())
        for k, (key, hint) in enumerate((("square", _("cofnij zaznaczoną")), ("triangle", _("przywróć wszystkie")))):
            _text(p, QRectF(px(18), r.bottom() - px(92 - 32 * k), r.width() - px(36), px(30)), f"{g[key]}  {hint}", K.text - 2, T.DIM)


class ConsoleShell(QWidget):
    """The Console layout (see the module docstring); ``pad_input`` is the one entry for pad buttons, keys map onto it."""

    def __init__(self, win: MainWindow) -> None:
        """Build both screens; the window's PadView is moved in by ``enter``."""
        super().__init__()
        self.setObjectName("cshell")
        self.win = win
        self.source = "mouse"                      # who moved last: "pad" shows the focus ring, "mouse" hides it
        self.pane = "home"                       # "home" | "tabs"
        self.home_mode = "remap"                   # "remap" | "test"
        self.tab = pages.TABS.index("settings")      # the tab the tabs screen opens on (the Pad tab is the home screen itself)
        self.cat_sel: dict[str, str | None] = {}   # the remembered category of each tab (``Cat.key``: None = that of the selected pad)
        self.focus = "cats"                        # "cats" | "rows" (the tabs screen)
        self._rows_of: tuple[str, str | None] = ("", None)     # the tab and the category (``Cat.key``) the row list shows
        self.cats: list[Cat] = []
        self.listen: rx_cnav.Listen | None = None
        self.step = PICK                           # the remap step (PICK / TARGET)
        self.cand = ""                              # step 2: the input it would act as ("" = disabled)
        self.armed_until = 0.0
        self._head_slot = -1                       # the pad the home header shows now
        self._bt_ping = 0.0                        # when the Bluetooth tab last asked the sender for the device list
        self.settings_loaded = False               # the Settings tab holds the running configuration's values (loaded on opening)
        self.flash: tuple[str, str, float] | None = None    # (text, level, until) of the result of Save, shown in the footer
        self.leave_until = 0.0                     # a second press until then confirms leaving the Settings tab with unsaved changes
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.footer = Footer()
        root.addWidget(self.footer)
        self.cal = rx_qt_ccal.CalFlow()                  # a calibration started from the pad rows (shares the card)
        self.stack.addWidget(self._build_home())
        self.stack.addWidget(self._build_tabs())
        self.pair_card = rx_qt_cpair.PairCard(self)      # over everything while a pairing session runs
        self.pair_card.cancel.connect(self._cancel_card)
        self._pair_phase = rx_pairing.IDLE

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Fill the whole screen with the window background; the children paint only their own parts."""
        QPainter(self).fillRect(self.rect(), QColor(T.BG))

    def resizeEvent(self, e: QResizeEvent) -> None:
        """The pairing card covers the whole screen."""
        super().resizeEvent(e)
        self.pair_card.setGeometry(self.rect())

    def rescale(self) -> None:
        """The fixed sizes for the current scale (full screen on / off); everything inside them is painted at that scale."""
        for w, h in ((self.footer, K.footer), (self.header, HEADER_H), (self.bar, BAR_H), (self.strip, K.pad_strip),
                     (self.tabbar, TABS_H), (self.crumb, CRUMB_H), (self.desc, DESC_H)):
            w.setFixedHeight(px(h))
        self.changes.setFixedWidth(px(CHANGES_W))
        self.heading.setFixedHeight(px(46))
        self.aside.setFixedWidth(px(cset.ASIDE_W))
        self._dress()
        self.strip.relayout()
        self.test_side.rescale()

    def _cancel_card(self) -> None:
        """A click, Escape or circle on the card: end the calibration, else the pairing."""
        if self.cal.active():
            gyro = self.cal.kind == rx_qt_ccal.GYRO
            self.cal.cancel()
            self._flash(_("Nie czekam na wynik - nadajnik może jeszcze dokończyć i zapisać kalibrację żyroskopu.") if gyro else
                        _("Kalibracja przerwana."), "warn")
        else:
            rx_pairing.cancel()

    def _flash(self, text: str, level: str) -> None:
        """A message in the footer for a few seconds."""
        self.flash = (text, level, time.monotonic() + FLASH_S)
        self._footer()

    def calibrate(self, kind: str, slot: int) -> None:
        """Start a calibration of a pad (the rows of the pad category); why it could not start goes to the footer."""
        if why := self.cal.start(kind, slot):
            self._flash(why, "warn")
            return
        if kind == rx_qt_ccal.GYRO:
            self.win.test_panel.forget_cal_note(slot)
        self.pair_poll()

    def pair_poll(self) -> None:
        """Follow the pairing session and a calibration (the window's 33 ms tick): the card while one runs, the outcome after."""
        now = time.monotonic()
        st = rx_pairing.status()
        screen, outcome = self.cal.poll(now)
        if outcome is not None:
            self._flash(*outcome)
        if screen is not None:
            screen = replace(screen, cancel=glyphs(self.kind())["circle"])
        if st.phase in rx_pairing.RUNNING:
            screen = rx_qt_cpair.describe(st, rx_pairing.pad_layouts(), glyphs(art.DUALSENSE))
        if screen is not None:
            self.pair_card.show_screen(screen)
        elif self.pair_card.isVisible():
            self.pair_card.hide()
        if st.phase != self._pair_phase:
            if rx_qt_cpair.done_phase(st.phase) and self._pair_phase in rx_pairing.RUNNING:
                self._flash(*rx_qt_cpair.message(st))
            ended = self._pair_phase in rx_pairing.RUNNING and st.phase not in rx_pairing.RUNNING
            self._pair_phase = st.phase
            if ended:
                cdlg.pairing_ended(self.win)
                self.refresh(now)

    # ---------- building ----------
    def _build_home(self) -> QWidget:
        """Home: the header, the pad host, the big row."""
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(px(14), px(8), px(14), px(8))
        lay.setSpacing(px(6))
        self.header = HomeHeader()
        lay.addWidget(self.header)
        body = QHBoxLayout()
        body.setSpacing(px(8))
        self.pad_lay = QVBoxLayout()
        self.pad_lay.setContentsMargins(0, 0, 0, 0)
        body.addLayout(self.pad_lay, 1)
        self.changes = ChangesPanel(self)
        body.addWidget(self.changes)
        self.test_side = TestSide(self.win, self.cal.measured)
        self.test_side.hide()
        body.addWidget(self.test_side)
        lay.addLayout(body, 1)
        self.bar = HomeBar(self)
        lay.addWidget(self.bar)
        return page

    def _build_tabs(self) -> QWidget:
        """Tabs: the strip, the tab bar, the category list and the rows with the description."""
        page = QWidget()
        lay = QVBoxLayout(page)
        self._tabs_lay = lay
        self.strip = PadStrip(len(self.win.strip.tiles), console=True)
        for t in self.strip.tiles:
            t.clicked.connect(self.win.select_pad)
        lay.addWidget(self.strip)
        self.tabbar = ConsoleTabs()
        self.tabbar.picked.connect(self._pick_tab)
        lay.addWidget(self.tabbar)
        self._body = body = QHBoxLayout()
        self.cat_list = RowList(categories=True)
        self.cat_list.setFixedWidth(px(K.side))
        self.cat_list.clicked.connect(self._cat_clicked)
        body.addWidget(self.cat_list)
        right = QVBoxLayout()
        right.setSpacing(px(6))
        self.crumb = Crumb()
        right.addWidget(self.crumb)
        self.heading = Heading()
        right.addWidget(self.heading)
        self.right_stack = QStackedWidget()
        self.plain_list, self.card_list = RowList(), SettingsList()      # ``row_list`` is the one in use, with its text editor
        for rl in (self.plain_list, self.card_list):
            rl.clicked.connect(self._row_clicked)
            rl.hovered.connect(self._desc)
        self._editors = {id(rl): TextEditor(rl, self._text_done) for rl in (self.plain_list, self.card_list)}
        self.row_list: RowList = self.plain_list
        self.text_edit = self._editors[id(self.plain_list)]
        self.grid = PadGrid()
        self.grid.clicked.connect(self._grid_clicked)
        self.right_stack.addWidget(self.plain_list)
        self.right_stack.addWidget(self.grid)
        self.right_stack.addWidget(self.card_list)
        right.addWidget(self.right_stack, 1)
        self.desc = DescCard()
        right.addWidget(self.desc)
        body.addLayout(right, 1)
        self.aside = cset.SceneAside()
        self.aside.to_sender.connect(self._to_sender)
        side = QVBoxLayout()
        side.setContentsMargins(0, px(46), 0, 0)
        side.addWidget(self.aside, 1)
        body.addLayout(side)
        lay.addLayout(body, 1)
        self._dress()
        return page

    def _dress(self) -> None:
        """The frame of the tabs screen: the pad strip and the tab bar with a narrow category list, or the settings.

        The settings fill the screen; their tab bar comes up only while the category list has the focus (circle), so the way to the
        other tabs is there, and a page being edited has all the room.
        """
        settings = pages.TABS[self.tab] == "settings"
        left, top, right, bottom = (px(m) for m in (cset.MARGINS if settings else (14, 10, 14, 10)))
        choosing = settings and self.focus == "cats"
        self._tabs_lay.setContentsMargins(left, px(10) if choosing else top, right, bottom)
        self._tabs_lay.setSpacing(px(18 if settings else 8))
        self._body.setSpacing(px(cset.GAP if settings else 10))
        self.strip.setVisible(not settings)
        self.tabbar.setVisible(not settings or choosing)
        self.cat_list.setFixedWidth(px(cset.NAV_W if settings else K.side))
        self.heading.setVisible(settings)
        self.desc.setVisible(not settings)
        cat = self.cat() if settings else None
        self.aside.setVisible(cat is not None and cat.icon == "console")

    # ---------- entering and leaving ----------
    def enter(self) -> None:
        """The layout switched on: take the pad drawing, start on the home screen, forget a half-made listening."""
        self.pad_lay.addWidget(self.win.pad)
        self.win.pad.show()
        self.win.stage_box.hide()                  # the PC layout's sender pill would sit on the drawing; the footer has its own
        self.end_assign()
        self.listen = None
        self.win.listening = False
        self.open_home("test" if self.win.view == "test" else "remap")
        self.refresh(time.monotonic())
        QTimer.singleShot(WARM_MS, self._warm)

    def _warm(self) -> None:
        """Start building the settings form while nobody waits for it, not on the first visit to the tab.

        The window builds it a tab at a time and never while a game is in front (MainWindow.warm_settings).
        """
        if self.win.ui_mode == "console" and self.win.settings_model_or_none() is None:
            self.win.warm_settings()

    def leave(self) -> None:
        """The layout switched off: the window takes the pad drawing back."""
        self.win.stage_box.setVisible(self.win.view != "test")
        self.end_assign()
        self._settings_scope(False)
        self.cal.cancel()                      # pair_poll runs only in this layout: a calibration left here would never end
        if self.listen is not None:
            self.listen = None
            self.win.listening = False
            self.win.sync_block()

    # ---------- state ----------
    def set_source(self, source: str) -> None:
        """"pad" or "mouse": the focus ring follows the last one that acted."""
        if source != self.source:
            self.source = source
            self._apply_ring()

    def _apply_ring(self) -> None:
        """Hand the ring flag to the lists and repaint what shows it."""
        pad = self.source == "pad"
        self.cat_list.ring = pad and self.focus == "cats"
        self.row_list.ring = pad and self.focus == "rows"
        self.grid.ring = pad and self.focus == "rows"
        self._sync_dim()
        for w in (self.cat_list, self.row_list, self.grid, self.bar, self.changes):
            w.update()
        if self.pane == "tabs":
            self._dress()
            self._desc()
            self._footer()

    def _sync_dim(self) -> None:
        """While the pad works the category list, the rows beside it show no selected row (only one column has the focus)."""
        self.row_list.dim = self.focus == "cats" and not self.row_list.browse and (self.source == "pad" or self.row_list is self.card_list)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """The mouse moving or clicking makes the mouse the input source (only while the layout is visible)."""
        if event.type() in INPUT_EVENTS and self.isVisible():
            self.set_source("mouse")
        return False

    def showEvent(self, e: QShowEvent) -> None:
        """Watch the mouse while visible."""
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        super().showEvent(e)

    def hideEvent(self, e: QHideEvent) -> None:
        """Stop watching the mouse."""
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().hideEvent(e)

    def kind(self) -> str:
        """The drawing kind of the selected pad (the hints use its button names)."""
        return tile_data(self.win.ed.slot, time.monotonic(), False).kind

    # ---------- screens ----------
    def open_home(self, mode: str) -> None:
        """Go to the home screen (remap, or the Test view)."""
        self.end_assign()
        self.home_mode, self.pane = mode, "home"
        self.changes.setVisible(mode == "remap")
        self.test_side.setVisible(mode == "test")
        self._settings_scope(False)
        if mode == "test" and self.win.view != "test":
            self.win.set_view("test")
        elif mode == "remap" and self.win.view == "test":
            self.win.set_view(self.win.edit_view)
        if self.win.part is None:
            self.win.part = "cross"
        self.win.pad.set_selected(self.win.part if mode == "remap" else None)
        self.stack.setCurrentIndex(0)
        self._head(time.monotonic())
        self._footer()

    def open_tabs(self) -> None:
        """Go to the tabs screen on the remembered tab and category."""
        if self.win.view == "test":
            return
        self.end_assign()
        self.pane, self.focus = "tabs", "cats"
        self.win.pad.set_selected(None)
        self.stack.setCurrentIndex(1)
        self.set_tab(self.tab)

    def leave_test(self) -> None:
        """Escape, a click on the bar or circle on a pad that is not the tested one: back from the Test view to the remap."""
        if self.home_mode == "test":
            self.open_home("remap")

    def _settings_scope(self, on: bool) -> None:
        """Entering the Settings tab loads the options from the running configuration (once); leaving it drops what was not saved."""
        if on and not self.settings_loaded:
            cdlg.begin(self.win)
            self.settings_loaded = True
        elif not on and self.settings_loaded:
            cdlg.stop(self.win)
            self.settings_loaded = False

    def save_settings(self) -> None:
        """Options on the Settings tab: the settings window's own Save; its message shows in the footer for a few seconds."""
        text, level = cdlg.save(self.win)
        self.flash = (text, level, time.monotonic() + FLASH_S) if text else None     # no text: it restarts, an old error is void
        self._footer()

    def set_tab(self, i: int) -> None:
        """Select a tab (wraps at the ends are not made: the bar stops at the first and last tab)."""
        self.tab = max(0, min(len(pages.TABS) - 1, i))
        self._settings_scope(pages.TABS[self.tab] == "settings")
        self.cats = pages.categories(self.win, pages.TABS[self.tab])
        settings = pages.TABS[self.tab] == "settings"
        self.row_list = self.card_list if settings else self.plain_list
        self.text_edit = self._editors[id(self.row_list)]
        self.cat_list.rows = [Row("button", c.name) for c in self.cats]
        self.cat_list.dress([cset.nav_icon(c.icon) for c in self.cats] if settings else [])
        self.cat_list.select(self._cat_index(self.cat_sel.get(pages.TABS[self.tab], "")) or 0)
        self.focus = "cats"
        self._show_cat()
        self.tabbar.set_current(self.tab, self.kind())
        self._footer()

    def _show_cat(self) -> None:
        """Fill the right side from the selected category (rows, the pad overview, or nothing for an action)."""
        cat = self.cat()
        if cat is None:
            self.row_list.set_rows([])
            return
        tab = pages.TABS[self.tab]
        self.cat_sel[tab] = cat.key
        if (tab, cat.key) != self._rows_of:    # other rows: they start at the first one, not at the place left in the old list
            self._rows_of = (tab, cat.key)
            self.row_list.rows, self.row_list.sel, self.row_list.top = [], 0, 0
        if cat.slot is not None and cat.slot != self.win.ed.slot:
            self.win.select_pad(cat.slot)
        self.right_stack.setCurrentWidget(self.grid if cat.grid else self.row_list)
        self.heading.set_text(_("Co się dzieje z obrazem i dźwiękiem") if cat.icon == "console" else cat.name)
        self.row_list.browse = cat.browse
        self.row_list.armed = None             # "Turn off the pad" confirmed for one pad does not count for the next one
        self.row_list.set_rows(cat.rows() if cat.rows is not None else [])
        self._sync_dim()
        self._dress()
        self._desc()

    def cat(self) -> Cat | None:
        """The selected category."""
        return self.cats[self.cat_list.sel] if 0 <= self.cat_list.sel < len(self.cats) else None

    def _cat_index(self, key: str | None) -> int | None:
        """The place of the category ``key`` (``Cat.key``; None = the selected pad's own category), None when it is not listed."""
        slot = self.win.ed.slot
        return next((i for i, c in enumerate(self.cats) if c.key == key and (key is not None or c.slot == slot)), None)

    def _follow_cats(self) -> None:
        """Pads that join or leave shift the categories: stay on the same one; a pad's category follows the selected pad."""
        old = self.cat()
        cats = pages.categories(self.win, pages.TABS[self.tab])
        renamed = [c.name for c in cats] != [c.name for c in self.cats]
        self.cats = cats
        if renamed:
            self.cat_list.rows = [Row("button", c.name) for c in cats]
        at = self._cat_index(old.key) if old is not None else 0
        if at is None and not renamed:
            return
        if at is None:                         # its pad is gone
            at, self.focus = 0, "cats"
        if renamed or at != self.cat_list.sel:
            self.cat_list.select(at)
        if old is None or (cats[at].key, cats[at].slot) != (old.key, old.slot):
            self._show_cat()
            self._apply_ring()

    def _desc(self) -> None:
        """The description of the selected row under the list (or what the row does by its kind), and the path line over the list."""
        cat, row = self.cat(), self.row_list.current()
        g = glyphs(self.kind())
        if (self.focus == "rows" or self.source == "mouse") and row is not None:      # the mouse selects rows without entering
            text = plain(row.desc) or self._kind_hint(row, g)
        elif cat is not None and cat.rows is not None and not cat.browse:
            text = _("Naciśnij {cross} lub ▶, aby wejść do: {name}").format(cross=g["cross"], name=cat.name)
        else:
            text = ""
        self.desc.setText(text)
        self._crumb(cat)
        if cat is not None and cat.icon == "console":
            scene = row if row is not None and row.kind == "scene" else next((r for r in self.row_list.rows if r.kind == "scene"), None)
            self.aside.show_scene(scene, cdlg.idle_text(self.win))

    @staticmethod
    def _kind_hint(row: Row, g: dict[str, str]) -> str:
        """What a row does by its kind, for a row that has no explanation of its own."""
        if ConsoleShell._row_off(row):
            return _("Teraz niedostępne.")
        if row.kind == "value":
            return _("Lewo / prawo zmienia wartość.")
        if row.kind == "toggle":
            return _("{cross} włącza lub wyłącza opcję.").format(cross=g["cross"])
        if row.confirm:
            return _("{cross} dwa razy w ciągu {s} s: to wymaga potwierdzenia.").format(cross=g["cross"], s=round(CONFIRM_S))
        if row.kind == "pick":
            return _("{cross}, a potem naciśnij przycisk na padzie.").format(cross=g["cross"])
        if row.kind == "text":
            return _("{cross} otwiera pole do wpisania tekstu (z klawiaturą ekranową w trybie konsoli).").format(cross=g["cross"])
        return _("{cross} wykonuje akcję.").format(cross=g["cross"]) if row.kind == "button" else ""

    @staticmethod
    def _row_off(row: Row) -> bool:
        """A control the pad cannot work now."""
        return RowList._off(row)

    def _crumb(self, cat: Cat | None) -> None:
        """The path over the rows: the category and the section the selection is in, and the number of the row among the rows."""
        rows = self.row_list.rows
        visible = cat is not None and cat.rows is not None and not cat.grid and not cat.icon
        self.crumb.setVisible(visible)
        if cat is None or not visible:
            return
        sel = self.row_list.sel
        section = next((r.text for r in reversed(rows[:sel + 1]) if r.kind == "title"), "")
        path = f"{cat.name}  ›  {sentence(section)}" if section else cat.name
        if self.row_list.browse:
            total, at = len(rows), sel + 1
        else:
            stops = [i for i, r in enumerate(rows) if r.focusable()]
            total, at = len(stops), sum(1 for i in stops if i <= sel)
        self.crumb.set_state(path, f"{at} / {total}" if total > 1 and self.row_list.scrolls() else "")

    # ---------- refresh ----------
    def refresh(self, now: float) -> None:
        """Every 400 ms while visible: the pad strip, the category names, the rows; repaints only what changed."""
        win = self.win
        if self.strip.shown != win.strip.shown:
            self.strip.set_shown(list(win.strip.shown))
        for slot in self.strip.shown:
            self.strip.tiles[slot].set_data(tile_data(slot, now, True))
            self.strip.tiles[slot].set_selected(slot == win.ed.slot)
        # behind the card of a pairing the rows stay as they were: the Pair row is gone meanwhile, and the selection would leave it
        pairing = rx_pairing.active() or self._pair_phase in rx_pairing.RUNNING
        if self.pane == "tabs" and not pairing:
            if pages.TABS[self.tab] in ("bt", "diag") and now - self._bt_ping >= rx_bt.KEEPALIVE_S:
                self._bt_ping = now                # like the PC layout: the sender lists devices and measures their signal only while asked
                rx_bt.keepalive()
            self._follow_cats()
            self.tabbar.set_current(self.tab, self.kind())
            cat = self.cat()
            if cat is not None:
                if cat.grid:
                    self.grid.set_slots(list(win.strip.shown), now)
                elif cat.rows is not None and self.row_list.set_rows(cat.rows()):
                    self._desc()
            if self.settings_loaded:
                text, level = cdlg.late(win)
                if text:
                    self._flash(text, level)
        self._head(now)
        self._footer()

    def tick(self, now: float) -> None:
        """30 Hz from the window clock: the listening, the armed confirmation, the ring on the bar."""
        if self.listen is not None:
            slot = self.win.ed.slot
            pressed = B.pressed_inputs(*S.states[slot].raw) if S.alive[slot] else frozenset()
            what, name = self.listen.feed(frozenset(pressed), now)
            if what != rx_cnav.WAIT:
                self.finish_listen(name if what == rx_cnav.BIND else None)
        if self.row_list.armed and now > self.armed_until:
            self.row_list.armed = None
            self.row_list.update()
        if self.pane == "home":
            if self.win.ed.slot != self._head_slot:
                self._head(now)
            self.bar.refresh(now)
            self.header.set_step(self.step if self.home_mode == "remap" and self.listen is None else 0)
            if self.home_mode == "remap":
                self.changes.refresh()
            else:
                g = glyphs(self.kind())
                self.test_side.refresh(f"{g['l1']} + {g['r1']}")
            self._footer()

    def _head(self, now: float) -> None:
        """The header of the home screen: the path and the pad that L2 / R2 move on to."""
        slot, pads = self.win.ed.slot, self.win.nav.pads()
        self._head_slot = slot
        title = _("Pad  ›  Przyciski") if self.home_mode == "remap" else _("Pad  ›  Test wejść")
        g = glyphs(self.kind())
        pos = f"P{slot + 1}"
        if len(pads) > 1 and slot in pads:         # the slot's number is the pad's name: its place among the pads is separate
            pos += "  ·  " + _("{n} z {total}").format(n=pads.index(slot) + 1, total=len(pads))
        pos += f"  ·  {pages.drawing_title(slot)}"
        batt = pages.pad_battery(slot)
        self.header.set_texts(title, f"{g['l2']}   {pos}{'  ·  ' + batt if batt else ''}   {g['r2']}")

    def bar_text(self, now: float) -> tuple[str, str, str, str]:
        """(mode, text a, text b, ring fraction as text) for the big row, in the state the shell is in."""
        win = self.win
        if self.home_mode == "test":
            held = 0.0 if win.exit_hold is None else min(1.0, (now - win.exit_hold) / rx_cnav.TEST_EXIT_S)
            return "test", _("Test: przytrzymaj {a} + {b} przez 1,5 s, aby wyjść (albo Esc / kliknięcie tutaj)").format(
                a=glyphs(self.kind())["l1"], b=glyphs(self.kind())["r1"]), "", f"{held:.2f}"
        if self.listen is not None:
            return ("listen", _("Naciśnij przycisk, który ma zastąpić {x}").format(x=self._name(self.listen.src)),
                    _("przytrzymaj {options} 1,2 s, aby anulować").format(options=glyphs(self.kind())["options"]),
                    f"{self.listen.ring(now):.2f}")
        if not known.identity(win.ed.slot):        # no pad here, not even an offline one whose profile could be edited
            return ("empty", _("Brak połączonego pada"), _("Włącz pad przyciskiem PS  ·  {circle} → Bluetooth: szukaj nowych").format(
                circle=glyphs(self.kind())["circle"]), "0")
        g = glyphs(self.kind())
        if self.step == PICK:
            hint = _("gałka lub d-pad: wskaż na padzie  ·  {x} wybierz").format(x=g["cross"])
            return "pick", _("Który przycisk ma robić coś innego?"), hint, "0"
        return "target", self._name(self._src()), (_("wyłączony") if not self.cand else self._name(self.cand)), "0"

    def _src(self) -> str:
        """The input that the selected pad part stands for (a stick part is its click)."""
        part = self.win.part or "cross"
        return L3_OF.get(part, part)

    def _name(self, name: str) -> str:
        """An input as the active pad type calls it."""
        return self.win.pad.name_of(name)

    def _note(self) -> str:
        """The message to show in place of the hints for a few seconds: the shell's own, else the window's (Save, an update)."""
        now = time.monotonic()
        if self.flash is not None:
            if now < self.flash[2]:
                return self.flash[0]
            self.flash = None
        if self.win.note_text and now < self.win.note_until:
            text: str = self.win.note_text[0]
            return text
        return ""

    def _footer(self) -> None:
        """The hints for the screen and the active pad type."""
        self.footer.set_sender(self._sender_state())
        g = glyphs(self.kind())
        pads = (f"{g['l2']} {g['r2']}", _("Pad"))
        if self.pane == "home":
            if self.home_mode == "test":
                self.footer.set_state([], _("Test wejść  ·  pad pod testem nie steruje oknem  ·  wyjście: przytrzymaj {a} + {b}").format(
                    a=g["l1"], b=g["r1"]))
            elif self.listen is not None:
                self.footer.set_state([], _("Każdy przycisk zostanie przypisany  ·  bez naciśnięcia anuluje się po 5 s"))
            elif self.step == TARGET:
                self.footer.set_state([(g["cross"], _("Zatwierdź")), (g["circle"], _("Anuluj")), (g["square"], _("Bez zmian")),
                                       (g["triangle"], _("Wyłącz przycisk")), (g["l1"], _("Przypisz naciśnięciem"))], self._note())
            else:
                self.footer.set_state([(g["cross"], _("Wybierz przycisk")), (g["circle"], _("Ustawienia")),
                                       (g["square"], _("Cofnij zmianę")), (g["triangle"], _("Przywróć wszystkie")), pads,
                                       (g["r1"], _("Typ pada: {kind}").format(kind=_(QUICK_VPAD_NAMES[self.win.ed.quick_vpad()]))),
                                       (g["options"], _("Zapisz"))], self._note())
            return
        hints = self._tab_hints(g)
        if pages.TABS[self.tab] == "system":
            hints.append((f"PS + {g['options']} 1.5 s", _("Tryb PC")))
        settings = pages.TABS[self.tab] == "settings"
        if settings:
            hints.append((g["options"], _("Zapisz")))
        badge = _("●  Niezapisane zmiany") if settings and cdlg.dirty(self.win) else ""
        drawn = self._drawn_hints() if settings and self.focus == "rows" and not self.text_edit.is_open else None
        self.footer.set_state(hints, self._note(), badge=badge, drawn=drawn)

    def _drawn_hints(self) -> list[tuple[str, str]]:
        """What the controls do on a settings page, as drawn symbols."""
        row = self.row_list.current()
        hints = [("lr", _("zmień"))] if row is not None and row.adj is not None else []
        if row is not None and row.act is not None:
            hints.append(("cross", (_("dźwięk") if row.value == "picture" else _("obraz")) if row.kind == "scene" else
                          _("przełącz") if row.kind == "toggle" else _("inny przycisk") if row.kind == "value" else _("wybierz")))
        hints.append(("ud", _("następna sytuacja") if row is not None and row.kind == "scene" else _("następne ustawienie")))
        return [*hints, ("tabs", _("zakładki")), ("options", _("zapisz"))]

    def _sender_state(self) -> tuple[str, str, int | None, bool]:
        """What the footer's pill says: online (with its battery, when it has one), a different build, other keys, or offline."""
        if rx_pairing.notice() == rx_pairing.MISMATCH:       # it does send, but nothing it sends is accepted (the PC layout's bar)
            return _("Różne klucze - sparuj ponownie"), "bad", None, False
        if not S.sender_online():
            return _("Nadajnik offline"), "bad", None, False
        batt = S.sender_batt
        build = S.sender_build[0] if S.sender_build else ""
        mine = rx_update.version()[0]
        text = _("Nadajnik") + (f"  {batt[0]}%" if batt else "")
        if build and mine and build != mine:
            return text, "warn", batt[0] if batt else None, bool(batt and batt[1])
        level = ST.battery_level(batt[0], False, ST.low_pct()) if batt else "ok"
        return text, level, batt[0] if batt else None, bool(batt and batt[1])

    def _tab_hints(self, g: dict[str, str]) -> list[tuple[str, str]]:
        """The hints of the tabs screen: only what the selected row (or category) answers to, then the tab and pad buttons."""
        row = self.row_list.current()
        if self.text_edit.is_open:
            return [(g["cross"], _("Klawiatura")), (g["circle"], _("Gotowe"))]
        if self.focus == "cats":
            hints = [(g["cross"], _("Otwórz")), (g["circle"], _("Wstecz"))]
        else:
            hints = []
            if row is not None and not self._row_off(row):
                if row.kind == "value":
                    hints.append(("◀ ▶", _("Zmień")))
                elif row.kind == "toggle":
                    hints.append((g["cross"], _("Przełącz")))
                elif row.kind in ("button", "pick"):
                    hints.append((g["cross"], _("Wykonaj")))
                elif row.kind == "text":
                    hints.append((g["cross"], _("Edytuj")))
            hints.append((g["circle"], _("Do listy")))
        hints.append((f"{g['l1']} {g['r1']}", _("Zakładka")))
        if len(self.win.nav.pads()) > 1:
            hints.append((f"{g['l2']} {g['r2']}", _("Pad")))
        return hints

    def _leave_ok(self) -> bool:
        """Allow leaving the Settings tab: False for the first try with unsaved changes (the footer says what to do).

        True when the same key is pressed again within a few seconds, or when there is nothing to lose.
        """
        if pages.TABS[self.tab] != "settings" or not cdlg.dirty(self.win):
            return True
        now = time.monotonic()
        if now <= self.leave_until:
            self.leave_until = 0.0
            return True
        self.leave_until = now + CONFIRM_S + 1
        self.flash = (_("Niezapisane zmiany przepadną: {options} zapisuje, to samo jeszcze raz odrzuca").format(
            options=glyphs(self.kind())["options"]), "warn", self.leave_until)
        return False

    def _stay(self) -> None:
        """Something else was done on the Settings tab: the next try to leave it asks again."""
        if self.leave_until:
            self.leave_until, self.flash = 0.0, None

    def _pick_tab(self, i: int) -> None:
        """A tab chosen with the mouse (the pad goes through ``_tabs_input``): the same guard for unsaved changes."""
        if (i == self.tab and pages.TABS[i] != "pad") or self._leave_ok():
            self.goto_tab(i)

    def goto_tab(self, i: int) -> None:
        """Choose a tab by hand: the Pad tab is the pad view itself (the home screen), any other opens its categories."""
        if pages.TABS[max(0, min(len(pages.TABS) - 1, i))] == "pad":
            self.open_home("remap")
        else:
            self.set_tab(i)

    # ---------- listening ----------
    def start_listen(self) -> None:
        """Wait for the next pressed button of the selected pad; what is held now does not count until released."""
        slot = self.win.ed.slot
        if not S.alive[slot]:
            self.win.note(_("Pad nie jest połączony - nie ma czym przypisać."), "warn")
            return
        now = time.monotonic()
        self.listen = rx_cnav.Listen(self._src(), now, set(B.pressed_inputs(*S.states[slot].raw)))
        self.win.listening = True
        self.win.sync_block()
        self.bar.refresh(now)
        self._footer()

    def finish_listen(self, name: str | None) -> None:
        """The listening ended: bind ``name`` (None = cancelled) as what the focused button acts as."""
        listen, self.listen = self.listen, None
        self.win.listening = False
        self.end_assign()
        if listen is not None and name is not None:
            self._assign(name)
            self.win.on_edit()
        self.win.sync_block()
        self.bar.refresh(time.monotonic())
        self._footer()

    # ---------- pad input ----------
    def pad_input(self, name: str) -> None:
        """One pad button (an input name of ``rx_buttons``; the left stick comes as ``stick_*``) as an action; the pad sets the source."""
        if self.pair_card.isVisible():
            if name == "circle":
                self._cancel_card()        # Escape, or the pad's circle during a calibration (while pairing the pad never gets here)
            return
        if self.listen is not None:        # only the keyboard gets here: the pads are being read for the button to bind
            if name == "circle":
                self.finish_listen(None)
            return
        self.set_source("pad")
        if self.text_edit.is_open and self.text_edit.pad_input(name):
            self._footer()
            return                         # cross: the keyboard again; circle: the editing ended
        if name in ("l2", "r2"):
            self.end_assign()              # the target was being chosen for the pad left now
            self.win.nav.step_pad(-1 if name == "l2" else 1)
            self.refresh(time.monotonic())
            return
        if self.pane == "home":
            self._home_input(name)
        else:
            if name not in ("l1", "r1", "circle"):
                self._stay()
            self._tabs_input(name)
        self._apply_ring()

    def _home_input(self, name: str) -> None:
        """The home screen, in two steps (see ``_pick_input`` and ``_target_input``)."""
        if self.home_mode == "test":
            if name == "circle":           # Escape, or a pad that is not under test
                self.leave_test()
            return
        if self.step == TARGET:
            self._target_input(name)
        else:
            self._pick_input(name)
        self.bar.refresh(time.monotonic())

    def _pick_input(self, name: str) -> None:
        """Step 1: the stick and the D-pad walk the pad's buttons in the direction they point, cross picks one.

        Square takes its remap back, triangle all of them, Options saves, circle leaves for the tabs.
        """
        if (direction := DIRECTIONS.get(name)) is not None:
            self._walk_source(*direction)
        elif name == "cross":
            self.begin_assign()
        elif name == "square":
            phys = STICK_OF.get(self.win.part or "")
            if phys is not None and self.win.ed.stick_target(phys) != phys:
                self.win.ed.clear_stick(phys)          # a stick remapped in the PC editor: square gives its movement back first
            else:
                self.win.ed.clear_button(self._src())
            self.win.on_edit()
        elif name == "triangle":
            for phys in STICK_OF.values():
                self.win.ed.clear_stick(phys)
            for src in list(self.win.ed.prof["buttons"]):
                self.win.ed.clear_button(src)
            self.win.on_edit()
        elif name == "options":
            self.win.save()
        elif name == "r1":
            if self.win.cycle_vpad(1):     # a failed save has its own message
                self.win.note(_("Gra widzi pada jako: {kind}").format(kind=_(rx_editor.QUICK_VPAD_NAMES[self.win.ed.quick_vpad()])), "ok")
        elif name == "circle":
            self.open_tabs()

    def _target_input(self, name: str) -> None:
        """Step 2: the same walk chooses what the button acts as (the pad shows the preview).

        Cross confirms, circle cancels, square = no change, triangle = disabled, L1 = press the button that should replace it.
        """
        if (direction := DIRECTIONS.get(name)) is not None:
            self._walk_target(*direction)
        elif name == "cross":
            self.confirm_assign()
        elif name == "circle":
            self.end_assign()
        elif name == "square":
            self._set_cand(self._src())
        elif name == "triangle":
            self._set_cand("")
        elif name == "l1":
            self.start_listen()

    def _walk_source(self, dx: int, dy: int) -> None:
        """Step 1: select the pad button that lies in the direction (dx, dy) from the selected one."""
        controls = art.MODELS[self.kind()].controls
        points = {part: controls[L3_OF.get(part, part)] for part in NAV_ORDER}
        cur = self.win.part if self.win.part in points else "cross"
        if (nxt := rx_cnav.nearest(points, cur, dx, dy)) is not None:
            self.win.part = nxt
            self.win.pad.set_selected(nxt)

    def part_clicked(self, name: str) -> None:
        """A mouse click on the pad drawing: step 1 selects that part, step 2 points at what the chosen button should act as."""
        if self.listen is not None:                # the answer is a press on the pad
            return
        if self.step == TARGET:
            self._set_cand(L3_OF.get(name, name))
        else:
            self.win.show_part(name)
        self.bar.refresh(time.monotonic())

    def begin_assign(self) -> None:
        """Step 2: start from what the selected button acts as now (an offline pad's profile can be edited too)."""
        if not known.identity(self.win.ed.slot):
            self.win.note(_("Brak pada do edycji."), "warn")
            return
        target = self.win.ed.target_of(self._src())
        self.step = TARGET
        self._set_cand("" if target is None else target)

    def _set_cand(self, cand: str) -> None:
        """Step 2: the candidate target (the pad shows the preview)."""
        self.cand = cand
        self.win.pad.set_assign((self._src(), cand))

    def _walk_target(self, dx: int, dy: int) -> None:
        """Step 2: move the candidate to the control that lies in the direction (dx, dy) from it (a disabled one starts at the button)."""
        controls = art.MODELS[self.kind()].controls
        points = {n: controls[n] for n in B.INPUTS}
        if (nxt := rx_cnav.nearest(points, self.cand or self._src(), dx, dy)) is not None:
            self._set_cand(nxt)

    def confirm_assign(self) -> None:
        """Step 2 -> 1: the candidate becomes what the button acts as.

        On a stick this sets what its PRESS (L3 / R3) acts as; the stick's movement is a separate setting of the PC editor.
        """
        self._assign(self.cand or None)
        self.win.on_edit()
        self.end_assign()

    def _assign(self, dst: str | None) -> None:
        """Make the selected button act as `dst`; on a stick that is the stick's press (Editor.set_stick_click)."""
        phys = STICK_OF.get(self.win.part or "")
        if phys is not None:
            self.win.ed.set_stick_click(phys, dst)
        else:
            self.win.ed.set_button(self._src(), dst)

    def end_assign(self) -> None:
        """Back to step 1 (nothing changed unless confirmed)."""
        self.step = PICK
        self.cand = ""
        self.win.pad.set_assign(None)

    def _tabs_input(self, name: str) -> None:
        """The tabs screen: L1 / R1 tabs, D-pad moves in the focused list, cross enters / activates, circle goes back."""
        step = 1 if name == "r1" else -1
        if name in ("l1", "r1") and pages.TABS[self.tab] == "settings" and self.focus == "rows" \
                and 0 <= self.cat_list.sel + step < len(self.cats):
            self.cat_list.walk(step)
            self._show_cat()
        elif name in ("l1", "r1"):
            if self._leave_ok():
                self.goto_tab(self.tab + (1 if name == "r1" else -1))
        elif name in ("dpad_up", "dpad_down"):
            self._move(-1 if name == "dpad_up" else 1)
        elif name in ("dpad_left", "dpad_right"):
            self._side(1 if name == "dpad_right" else -1)
        elif name == "cross":
            self.activate()
        elif name == "circle":
            if self.focus == "rows":
                self.focus = "cats"
                self._desc()
            elif self._leave_ok():
                self.open_home("remap")
        elif name == "options" and pages.TABS[self.tab] == "settings":
            self.save_settings()

    def _move(self, step: int) -> None:
        """Up / down in the focused column (a pad overview moves by a card row)."""
        cat = self.cat()
        if self.focus == "cats":
            self.cat_list.walk(step)
            self._show_cat()
        elif cat is not None and cat.grid:
            self.grid.walk(0, step)
        else:
            self.row_list.walk(step)
            self._desc()

    def _side(self, step: int) -> None:
        """Left / right: a value row changes its value; otherwise they move between the two columns."""
        cat = self.cat()
        if self.focus == "cats":
            if step > 0:
                self._enter_rows()
            return
        if cat is not None and cat.grid:
            if step < 0 and self.grid.sel % GRID_COLS == 0:
                self.focus = "cats"
            else:
                self.grid.walk(step, 0)
            return
        row = self.row_list.current()
        if row is not None and row.kind in ("value", "scene") and row.adj is not None:
            row.adj(step)
            self.refresh(time.monotonic())     # the row is made from the value: the next press must start from the new one
        elif step < 0:
            self.focus = "cats"
            self._desc()

    def _enter_rows(self) -> None:
        """Move the focus to the right column (or run the category's action)."""
        cat = self.cat()
        if cat is None:
            return
        if cat.act is not None:
            cat.act()
        elif cat.grid or self.row_list.can_focus():
            self.focus = "rows"
            self._desc()

    def activate(self) -> None:
        """Cross / a click: enter the right column from the categories, or act on the selected row."""
        if self.text_edit.is_open:
            self.text_edit.finish()         # a click elsewhere while typing: the text is kept first
        if self.focus == "cats":
            self._enter_rows()
            return
        cat = self.cat()
        if cat is not None and cat.grid:
            self._grid_clicked(self.grid.slots[self.grid.sel] if self.grid.slots else -1)
            return
        row = self.row_list.current()
        if row is None or row.act is None:
            return
        if row.kind == "text":
            self._edit_text(row)
            return
        now = time.monotonic()
        if row.confirm and not (self.row_list.armed == row.ident() and now <= self.armed_until):
            self.row_list.armed, self.armed_until = row.ident(), now + CONFIRM_S
            self.row_list.update()
            return
        self.row_list.armed = None
        if pages.TABS[self.tab] == "settings":
            text, level = cdlg.run(self.win, row.act)
            if text:
                self._flash(text, level)
        else:
            row.act()
        self.refresh(now)

    def _edit_text(self, row: Row) -> None:
        """Cross / a click on a text row: the editor over it, with the on-screen keyboard (rx_qt_ctext)."""
        rl = self.row_list
        if row.field is None or not self.text_edit.open(row.field, rl.row_rect(rl.sel), rl.row_rect(rl.sel, LIST_ROWS), row.act):
            return
        self._footer()

    def _text_done(self) -> None:
        """The editor closed: the shell takes the keyboard focus back and shows the new text."""
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.refresh(time.monotonic())

    def _row_clicked(self, _i: int) -> None:
        """A mouse click on a row acts at once, also when the category list had the focus (after a change of the tab)."""
        self._stay()
        if self.row_list.can_focus():
            self.focus = "rows"
            self._desc()
        self.activate()

    def _cat_clicked(self, _i: int) -> None:
        """A mouse click on a category: show it and enter it."""
        self.focus = "cats"
        self._show_cat()
        self._enter_rows()

    def _to_sender(self) -> None:
        """The link beside the situations: the Sender category."""
        self.cat_list.select(next((i for i, c in enumerate(self.cats) if c.icon == "sender"), self.cat_list.sel))
        self._show_cat()

    def _grid_clicked(self, slot: int) -> None:
        """A pad card was chosen: select that pad and open its category."""
        if slot < 0:
            return
        self.win.select_pad(slot)
        for i, c in enumerate(self.cats):
            if c.slot == slot:
                self.cat_list.select(i)
                self.focus = "rows"
                self._show_cat()
                break

    # ---------- keyboard ----------
    def keyPressEvent(self, e: QKeyEvent) -> None:
        """The keyboard drives the same actions as the pad (arrows, Enter = cross, Escape = circle)."""
        keys = {Qt.Key.Key_Up: "dpad_up", Qt.Key.Key_Down: "dpad_down", Qt.Key.Key_Left: "dpad_left", Qt.Key.Key_Right: "dpad_right",
                Qt.Key.Key_Return: "cross", Qt.Key.Key_Enter: "cross", Qt.Key.Key_Escape: "circle", Qt.Key.Key_PageUp: "l1",
                Qt.Key.Key_PageDown: "r1", Qt.Key.Key_Delete: "square"}
        name = keys.get(Qt.Key(e.key()))
        if name is None:
            super().keyPressEvent(e)
            return
        self.pad_input(name)
