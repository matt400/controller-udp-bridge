"""Receiver: the event log panel at the bottom of the window (the side menu icon slides it out).

It shows the entries of rx_events as rows: a level badge (info / warning / error), the time, a source tag (Sender, Pad N or
System) and the text. A toolbar above sets the level filter (everything / warnings and errors / errors only), the sender
events (enabled here - the sender sends them only then), the line limit, copying the visible lines and clearing (two clicks).
An empty view says so instead of showing a blank box. The panel settings live in settings.json (log). A hidden panel appends
nothing - when shown it rebuilds the view from memory.

The rows are a model + a painting delegate (not rich text): one row is one entry, so trimming to the limit and appending a
burst are list operations, and a row's look does not depend on what the text contains.
"""
import re
import time
from dataclasses import replace
from typing import Any

from PySide6.QtCore import QAbstractListModel, QModelIndex, QPersistentModelIndex, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QFontMetrics, QPainter, QPaintEvent, QPen, QShowEvent
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QFrame, QHBoxLayout, QLabel, QListView, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget)

import rx_events as ev
import rx_qt_tokens as T
import rx_settings
from rx_config import C
from rx_i18n import _
from rx_qt_icons import icon
from rx_qt_number import NumberInput
from rx_qt_style import ACCENT_HI, BAD, BORDER, DIM, FG, MUTED, WARN, px
from rx_qt_widgets import ConfirmButton, Segmented, icon_button, icon_label, label, plain_tip
from rx_settings import LOG_LINES

LEVEL_COLOR = {"info": ACCENT_HI, "warn": WARN, "error": BAD}
LEVEL_MARK = {"info": "i", "warn": "!", "error": "×"}
# the level switch: short captions on the buttons, the full meaning in the tooltip
LEVEL_SHORT = {"info": "Wszystko", "warn": "Ostrzeżenia", "error": "Błędy"}
LEVEL_TIP = {"info": "Wszystkie wpisy", "warn": "Ostrzeżenia i błędy", "error": "Tylko błędy"}
SOURCE_COLOR = {"sender": "#34d3c9", "pad": "#8ab4ff", "system": MUTED}
PAD_RE = re.compile(r"\b[Pp]ad(?:a|u|zie|em|owi)? (\d+)\b")      # "Pad 2", "pada 2", "padzie 1" (Polish cases)
ROW_H = 26                  # one row [px at scale 1]
MONO = ("Cascadia Mono", "Consolas", "monospace")


def _order(e: ev.Event) -> tuple[float, int]:
    """Panel order: the entry time (the sender supplies its own), the order of adding on equal times."""
    return e.t, e.seq


def source(e: ev.Event) -> tuple[str, str]:
    """The entry's source as (kind, tag text): the sender, a pad named in the text ("Pad 2 ..."), or the receiver itself."""
    if e.sender:
        return "sender", _("Nadajnik")
    m = PAD_RE.search(e.text)
    if m:
        return "pad", _("Pad {n}").format(n=m.group(1))
    return "system", _("System")


class LogModel(QAbstractListModel):
    """The shown entries, oldest first, at most `limit` of them (the oldest go first)."""

    def __init__(self) -> None:
        """An empty list with the default limit."""
        super().__init__()
        self.rows: list[ev.Event] = []
        self.limit = LOG_LINES[1]

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008 - Qt API
        """The number of rows (a flat list: no children)."""
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        """DisplayRole = the copy line (rx_events.fmt), ToolTipRole = the whole text, UserRole = the entry itself."""
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        e = self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return ev.fmt(e)
        if role == Qt.ItemDataRole.ToolTipRole:
            return plain_tip(e.text)            # an entry can quote the network (a sender error): never as HTML
        if role == Qt.ItemDataRole.UserRole:
            return e
        return None

    def reset(self, rows: list[ev.Event]) -> None:
        """Replace all rows (the newest `limit` of them)."""
        self.beginResetModel()
        self.rows = rows[-self.limit:] if self.limit else []
        self.endResetModel()

    def extend(self, rows: list[ev.Event]) -> None:
        """Append rows at the end (one insert for the whole burst), then drop the oldest past the limit."""
        if not rows:
            return
        n = len(self.rows)
        self.beginInsertRows(QModelIndex(), n, n + len(rows) - 1)
        self.rows.extend(rows)
        self.endInsertRows()
        over = len(self.rows) - self.limit
        if over > 0:
            self.beginRemoveRows(QModelIndex(), 0, over - 1)
            del self.rows[:over]
            self.endRemoveRows()


class RowDelegate(QStyledItemDelegate):
    """Paints one entry: the level badge, the time, the source tag and the text (elided; the tooltip has all of it)."""

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> QSize:
        """Every row has the same height."""
        return QSize(option.rect.width(), px(ROW_H))

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex) -> None:
        """Draw the row: a hover / selection tint, an error tint, then the badge, time, tag and text from left to right."""
        e = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(e, ev.Event):
            return
        r = option.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        state = option.state
        if e.level != "info":
            tint = QColor(LEVEL_COLOR[e.level])
            tint.setAlpha(22)
            p.fillRect(r, tint)
        if state & QStyle.StateFlag.State_Selected:
            p.fillRect(r, QColor(T.FOCUS))
        elif state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(r, QColor(255, 255, 255, 10))
        x = r.left() + px(8)
        x = self._badge(p, e.level, x, r)
        x = self._time(p, e.t, x, r, option.font)
        x = self._tag(p, e, x, r, option.font)
        p.setPen(QColor(FG if e.level == "info" else LEVEL_COLOR[e.level]))
        p.setFont(option.font)
        text_rect = QRect(x, r.top(), r.right() - x - px(8), r.height())
        p.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(option.font).elidedText(e.text, Qt.TextElideMode.ElideRight, text_rect.width()))
        p.restore()

    @staticmethod
    def _badge(p: QPainter, level: str, x: int, r: QRect) -> int:
        """A small filled circle in the level's colour with its mark (i / ! / x); returns the next x."""
        d = px(14)
        box = QRectF(x, r.center().y() - d / 2 + 0.5, d, d)
        c = QColor(LEVEL_COLOR[level])
        fill = QColor(c)
        fill.setAlpha(46)
        p.setPen(QPen(c, 1))
        p.setBrush(fill)
        p.drawEllipse(box)
        f = QFont(p.font())
        f.setPixelSize(px(10))
        f.setBold(True)
        p.setFont(f)
        p.setPen(c)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, LEVEL_MARK[level])
        return x + d + px(10)

    @staticmethod
    def _time(p: QPainter, t: float, x: int, r: QRect, base: QFont) -> int:
        """The time in a dim monospaced font; returns the next x."""
        f = QFont(base)
        f.setFamilies(list(MONO))
        f.setPixelSize(px(12))
        p.setFont(f)
        p.setPen(QColor(DIM))
        text = time.strftime("%H:%M:%S", time.localtime(t))
        w = QFontMetrics(f).horizontalAdvance("00:00:00")
        p.drawText(QRect(x, r.top(), w, r.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        return x + w + px(10)

    @staticmethod
    def _tag(p: QPainter, e: ev.Event, x: int, r: QRect, base: QFont) -> int:
        """The source pill (Sender / Pad N / System), all tags one width so the texts start in one column; returns the next x."""
        kind, text = source(e)
        f = QFont(base)
        f.setPixelSize(px(11))
        f.setBold(True)
        fm = QFontMetrics(f)
        w = max(fm.horizontalAdvance(_("Nadajnik")), fm.horizontalAdvance(_("System")), fm.horizontalAdvance("Pad 88")) + px(14)
        h = px(18)
        box = QRectF(x, r.center().y() - h / 2 + 0.5, w, h)
        c = QColor(SOURCE_COLOR[kind])
        fill = QColor(c)
        fill.setAlpha(30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(box, h / 2, h / 2)
        p.setFont(f)
        p.setPen(c)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        return int(box.right()) + px(10)


class LogView(QListView):
    """The list of entries; an empty one paints an icon and a short note instead of a blank box."""

    def __init__(self) -> None:
        """A read-only, uniformly tall list with a painting delegate."""
        super().__init__()
        self.setObjectName("log")
        self.log_model = LogModel()
        self.setModel(self.log_model)
        self.setItemDelegate(RowDelegate(self))
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)                 # the hover tint
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.empty_hint = ""

    def toPlainText(self) -> str:
        """The shown entries as text lines (what copying puts on the clipboard)."""
        return "\n".join(ev.fmt(e) for e in self.log_model.rows)

    def paintEvent(self, e: QPaintEvent) -> None:
        """The rows; with none, the log icon and "No events" in the middle (plus a hint when a filter hides some)."""
        super().paintEvent(e)
        if self.log_model.rows:
            return
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.viewport().rect()
        side = px(28)
        lines = [_("Brak zdarzeń")] + ([self.empty_hint] if self.empty_hint else [])
        fm = QFontMetrics(self.font())
        block = side + px(8) + len(lines) * fm.height()
        top = r.center().y() - block // 2
        icon("log").paint(p, QRect(r.center().x() - side // 2, top, side, side), mode=QIcon.Mode.Disabled)
        y = top + side + px(8)
        for k, text in enumerate(lines):
            p.setPen(QColor(DIM if k == 0 else MUTED))
            p.drawText(QRect(r.left(), y, r.width(), fm.height()), Qt.AlignmentFlag.AlignHCenter, text)
            y += fm.height()


class LevelSwitch(Segmented):
    """The level filter as a segmented switch; set_data like a Combo, so loading the settings reads the same."""

    def __init__(self) -> None:
        """Three options with short captions; each button's tooltip says what it shows."""
        super().__init__([(k, _(v)) for k, v in LEVEL_SHORT.items()])
        for k, b in self.buttons.items():
            b.setToolTip(_(LEVEL_TIP[k]))

    def set_data(self, key: str) -> None:
        """Check the option without emitting `changed` (only a user's click saves)."""
        self.set(key if key in self.buttons else "info")


class LogPanel(QFrame):
    """The log panel widget: a toolbar (title with the count, level, sender events, line limit, copy, clear) above the list."""

    def __init__(self) -> None:
        """Build the toolbar and the view, and load the saved log settings."""
        super().__init__()
        self.setObjectName("logpanel")
        self._seq, self._last = 0, (0.0, 0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(16), px(8), px(16), px(10))
        lay.setSpacing(px(6))
        lay.addLayout(self._toolbar())
        self.view = LogView()
        lay.addWidget(self.view, 1)
        self.load(rx_settings.cur.log)

    def _toolbar(self) -> QHBoxLayout:
        """The title and the count on the left, the filters and actions on the right, all compact."""
        top = QHBoxLayout()
        top.setSpacing(px(6))
        self.level = LevelSwitch()
        self.level.setProperty("compact", "true")
        self.level.changed.connect(lambda v: self._save(level=v))
        self.sender_btn = icon_button("phone", "", 16)
        self.sender_btn.setCheckable(True)
        self.sender_btn.toggled.connect(lambda on: self._save(sender=on))
        self.limit = NumberInput(*LOG_LINES, 100, _(" linii"), steppers=False)
        self.limit.setToolTip(_("Limit linii w panelu (starsze znikają)"))
        self.limit.changed.connect(lambda v: self._save(max_lines=v))
        copy = icon_button("copy", _("Kopiuj widoczne wpisy do schowka"), 16)
        copy.clicked.connect(self.copy)
        self.clear_btn = ConfirmButton(_("Wyczyść"), _("Wyczyścić?"), iconic="trash", tip=_("Wyczyść dziennik"))
        self.clear_btn.confirmed.connect(self.clear)
        self.count = QLabel()
        self.count.setObjectName("logcount")
        top.addWidget(icon_label("log", px(16)))
        top.addWidget(label(_("DZIENNIK ZDARZEŃ"), "h2"))
        top.addWidget(self.count)
        top.addStretch(1)
        top.addWidget(self.level)
        top.addSpacing(px(6))
        for w in (self.sender_btn, self.limit, self._divider(), copy, self.clear_btn):
            top.addWidget(w)
        return top

    @staticmethod
    def _divider() -> QWidget:
        """A thin vertical line between the filters and the actions."""
        line = QFrame()
        line.setFixedSize(1, px(18))
        line.setStyleSheet(f"background: {BORDER};")
        return line

    # ---------- settings ----------
    def load(self, cfg: rx_settings.LogConfig) -> None:
        """Show the settings from `cfg` in the toolbar controls (signals blocked where needed so loading does not save)."""
        self.level.set_data(cfg.level)
        self.sender_btn.blockSignals(True)
        self.sender_btn.setChecked(cfg.sender)
        self.sender_btn.blockSignals(False)
        self._sender_tip(cfg.sender)
        self.limit.blockSignals(True)
        self.limit.setValue(cfg.max_lines)
        self.limit.blockSignals(False)

    def _sender_tip(self, on: bool) -> None:
        """Set the tooltip of the sender-events toggle according to its state."""
        self.sender_btn.setToolTip((_("Zdarzenia z nadajnika: włączone") if on else _("Zdarzenia z nadajnika: wyłączone"))
                                   + " - " + _("połączenia padów z nadajnikiem, Wake-on-LAN, błędy nadajnika"))

    def _save(self, **changes: Any) -> None:
        """Persist changed log settings (no-op when nothing differs), then rebuild the view so the new filter applies."""
        cfg = replace(rx_settings.cur.log, **changes)
        if cfg == rx_settings.cur.log:
            return
        ok, msg = rx_settings.update(C.SETTINGS_PATH, log=cfg)
        if not ok:
            ev.error(msg)
            self.load(rx_settings.cur.log)       # the refused values must not stay in the controls
            return
        self._sender_tip(cfg.sender)
        self.rebuild()

    # ---------- entries ----------
    def _shown(self, e: ev.Event, cfg: rx_settings.LogConfig) -> bool:
        """Whether an entry passes the level filter and the sender-events switch."""
        return ev.visible(e, cfg.level) and (cfg.sender or not e.sender)

    def tick(self) -> None:
        """Append new entries (called from the window refresh); a hidden panel waits until it is shown.

        Entries are sorted by time. If the oldest new one is earlier than what is already displayed, appending would
        break the time order, so the whole view is rebuilt instead. Autoscroll happens only when the user was already at the end.
        """
        if not self.isVisible():
            return
        new = ev.since(self._seq)
        if not new:
            return
        new.sort(key=_order)
        if self._seq and _order(new[0]) < self._last:
            # a sender event with its own timestamp (collected while the receiver was not running, e.g. "pad connected
            # to the phone" from before the receiver started) is older than the displayed entries - appending it at the end
            # would break the time order
            bar = self.view.verticalScrollBar()
            at, at_end = bar.value(), bar.value() >= bar.maximum() - 4
            self.rebuild()
            if not at_end:             # the user reads older entries: stay there
                bar.setValue(at)
            return
        self._seq = max(e.seq for e in new)
        self._last = max(self._last, _order(new[-1]))
        cfg = rx_settings.cur.log
        bar = self.view.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        self.view.log_model.extend([e for e in new if self._shown(e, cfg)])
        self._counted()
        if at_end:                     # scrolled up (reading older entries) - do not jump to the end
            self.view.scrollToBottom()

    def _counted(self) -> None:
        """The count next to the title, and the empty view's hint when the filter hides entries."""
        n, total = len(self.view.log_model.rows), len(ev.since(0))
        self.count.setText(_("wpisy: {n}").format(n=n))
        self.count.setVisible(n > 0)
        self.view.empty_hint = _("Ukryte przez filtr: {n}").format(n=total) if total and not n else ""
        self.view.viewport().update()

    def rebuild(self) -> None:
        """Re-add all matching entries from memory, sorted by time, under the current line limit."""
        cfg = rx_settings.cur.log
        rows = sorted(ev.since(0), key=_order)
        self._seq = max((e.seq for e in rows), default=0)
        self._last = _order(rows[-1]) if rows else (0.0, 0)
        self.view.log_model.limit = cfg.max_lines
        self.view.log_model.reset([e for e in rows if self._shown(e, cfg)])
        self._counted()
        self.view.scrollToBottom()

    def copy(self) -> None:
        """Copy the visible lines to the clipboard."""
        QApplication.clipboard().setText(self.view.toPlainText())

    def clear(self) -> None:
        """Clear the stored log and the view."""
        ev.clear()
        self.rebuild()

    def showEvent(self, e: QShowEvent) -> None:
        """Entries are not appended while hidden, so rebuild the view when the panel is shown."""
        super().showEvent(e)
        self.rebuild()
