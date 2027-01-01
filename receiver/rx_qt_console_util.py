"""Receiver window: Helpers shared by the tabs of the settings window (the page flows its sections in one or two columns)."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

from rx_i18n import _
from PySide6.QtCore import QEvent, QSettings, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLayout, QScrollArea, QVBoxLayout, QWidget

import rx_state as S
from rx_config import C
from rx_qt_sendercfg import SenderCfgPanel
from rx_qt_style import px
from rx_settings import DEFAULT_PAD


COLUMN_W = 300           # a column of sections is never narrower than this [px at scale 1] (nor than its widest section needs)
MAX_COLUMNS = 2
CONTENT_W = 1200         # the sections never get wider than this together: a caption stays near its control on a wide window


class Columns(QWidget):
    """The sections of a tab in one or two columns, as many as fit: each section goes to the column that is shortest so far.

    The count follows the width (and the widest section's minimum width), so a narrow window shows one column as before.
    Sections keep their order; only a change of the count moves them (not every resize).
    """

    def __init__(self, items: Sequence[QWidget | QLayout]) -> None:
        """Take the sections (a layout is wrapped in a widget) and lay them out in one column."""
        super().__init__()
        self._items = [it if isinstance(it, QWidget) else wrap(it) for it in items]
        self._cols: list[QVBoxLayout] = []
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 12, 6, 4)
        self._row.setSpacing(px(12))
        self._flow(1)

    def _count(self) -> int:
        """How many columns fit the current width."""
        need = max([px(COLUMN_W), *(w.minimumSizeHint().width() for w in self._items)])
        room = min(self.width(), px(CONTENT_W))
        return int(max(1, min(MAX_COLUMNS, len(self._items), (room + px(12)) // (need + px(12)))))

    def _flow(self, n: int) -> None:
        """Distribute the sections over ``n`` columns."""
        for col in self._cols:
            while col.count():
                col.takeAt(0)
            self._row.removeItem(col)
            col.deleteLater()
        self._cols = [QVBoxLayout() for _i in range(n)]
        heights = [0] * n
        for w in self._items:
            k = heights.index(min(heights))
            self._cols[k].addWidget(w)
            heights[k] += w.sizeHint().height() + px(12)
        for col in self._cols:
            col.setSpacing(px(12))
            col.setContentsMargins(0, 0, 0, 0)
            col.addStretch(1)
            self._row.addLayout(col, 1)

    def _refit(self) -> None:
        """Lay the sections out again when a different number of columns fits."""
        if (n := self._count()) != len(self._cols):
            self._flow(n)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """The width changed: a different number of columns may fit."""
        super().resizeEvent(e)
        self._row.setContentsMargins(0, 12, max(6, self.width() - px(CONTENT_W)), 4)
        self._refit()

    def event(self, e: QEvent) -> bool:
        """A section's content changed (a status text came, a row appeared): its minimum width may have changed too."""
        done = super().event(e)
        if e.type() == QEvent.Type.LayoutRequest:
            self._refit()
        return done


def page(items: Sequence[QWidget | QLayout]) -> QScrollArea:
    """A tab: sections in columns (one when the window is narrow), scrolling vertically only (the width is always the window's width)."""
    return scroll(Columns(items))


def scroll(w: QWidget) -> QScrollArea:
    """Wrap a widget in a frameless scroll area without a horizontal bar."""
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    sa.setWidget(w)
    return sa


def row_of(*widgets: Any) -> QHBoxLayout:
    """Buttons in a row, to the left."""
    row = QHBoxLayout()
    row.setSpacing(8)
    for w in widgets:
        row.addWidget(w)
    row.addStretch(1)
    return row


def wrap(layout: QLayout) -> QWidget:
    """Wrap a layout in a plain widget so it can be used as a field."""
    w = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    w.setLayout(layout)
    return w


class TabBase:
    """What the tab mixins of ConsoleSettings share: the per-pad scope memory and the host's members they call.

    The annotations declare the members of ConsoleSettings (the window class) that the tab code uses; the stubs exist for the
    type checker only (they must not shadow the real methods at run time: the mixins come first in the MRO).
    """

    _ui: QSettings | None                   # the main window's receiver_ui.ini (None without an owner window)
    save_btn: Any                           # the Save button, the signals below and the Sender tab: created / declared by the window
    restarting: bool                        # a backup was restored, the receiver restarts in a moment
    tabs: Any                               # the tab widget (the pairing bar opens the Security tab)
    saved: Any
    elevate: Any
    restart: Any
    sender_cfg: SenderCfgPanel
    vpad_dll: Any                           # the Pads tab's own DLL path: the Mouse tab checks that a DLL is there

    if TYPE_CHECKING:
        def setProperty(self, name: str, value: object) -> bool:
            """QObject.setProperty of the window."""

        def _haptics_hm_state(self) -> None:
            """Grey the Haptics tab when HIDMaestro does not work."""

        def _haptics_enable(self) -> None:
            """Enable the haptics / speaker Test buttons for a connected pad."""

        def _touchpad_state(self) -> None:
            """Update the touchpad handling group of the Mouse tab."""

        def _status(self, text: str, level: str = "") -> None:
            """Show a message in the window's status line."""

        def _stop_capture(self) -> None:
            """Stop waiting for a pad button pick."""

    def _saved_scope(self, name: str, shown: str = DEFAULT_PAD) -> str:
        """The entry (DEFAULT_PAD or a pad key) the user picked last on a per-pad tab; `shown` without an owner window.

        Not the entry shown last: a picked pad that was away for one opening (the tab then shows the defaults) is selected again
        once it is back.
        """
        if self._ui is None:
            return shown
        return str(self._ui.value(name, DEFAULT_PAD)) or DEFAULT_PAD

    def _remember_scope(self, name: str, key: str) -> None:
        """Keep the entry the user picked in receiver_ui.ini, so the tab opens on it after a restart as well."""
        if self._ui is not None:
            self._ui.setValue(name, key)
            self._ui.sync()

    def _scope_items(self, remembered: Iterable[str]) -> list[tuple[str, str]]:
        """The pads for a PadScope list: connected ones first, then the saved ones that are not connected (no default entry)."""
        items: list[tuple[str, str]] = []
        known = {DEFAULT_PAD}
        for i in range(C.NUM_PADS):
            key = S.profile_key(i)
            if key not in known and S.pad_id[i] and (S.alive[i] or S.want[i].is_set()):
                known.add(key)
                items.append((key, _("Pad {n}  ·  {key}").format(n=i + 1, key=key)))
        items += [(k, _("{key}  (niepodłączony)").format(key=k)) for k in remembered if k not in known]
        return items
