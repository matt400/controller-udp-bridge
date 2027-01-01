"""Receiver window: the console mode screen picker - the screens drawn as in Windows' display settings, click one.

Each screen is a checkable button (so the pad can reach it in TV mode) placed to scale by its position on the desktop.
A screen that is connected but not part of the desktop has no position: it is drawn dashed to the right. "Automatic"
(the empty id) keeps Windows' "second screen only".
"""
from collections.abc import Sequence

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QButtonGroup, QPushButton, QVBoxLayout, QWidget

import rx_display
from rx_display import Monitor
import rx_qt_tokens as T
from rx_i18n import _
from rx_qt_style import ACCENT_HI, LINE, TRACK
from rx_qt_widgets import ToggleRow

MAP_HEIGHT = 150
GAP = 6                           # px between two neighbouring rectangles
OFF_SIZE = (1920, 1080)           # the drawn size of a screen outside the desktop
STYLE = (f"QPushButton {{ background: {TRACK}; border: 2px solid {LINE}; border-radius: 8px; padding: 2px; }}"
         f"QPushButton:hover {{ border-color: {ACCENT_HI}; }}"
         f"QPushButton:checked {{ background: {T.BLUE_FILL}; border-color: {T.BLUE_FILL}; color: {T.WHITE}; font-weight: 600; }}"
         f"QPushButton:focus {{ border: 2px solid {T.WHITE}; }}"
         "QPushButton[off=\"true\"] { border-style: dashed; }")


def connected() -> list[Monitor]:
    """The connected screens, [] when Windows cannot be asked."""
    try:
        return rx_display.list_monitors()
    except (OSError, AttributeError):
        return []


def layout_rects(monitors: Sequence[Monitor], width: int, height: int) -> list[QRect]:
    """Scale the screens' desktop positions into a width x height box, centred; inactive ones go to the right."""
    right = max((m.x + m.width for m in monitors if m.active), default=0)
    top = min((m.y for m in monitors if m.active), default=0)
    boxes: list[tuple[int, int, int, int]] = []
    for m in monitors:
        if m.active:
            boxes.append((m.x, m.y, m.width, m.height))
        else:
            boxes.append((right, top, *OFF_SIZE))
            right += OFF_SIZE[0]
    if not boxes:
        return []
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    w = max(b[0] + b[2] for b in boxes) - x0
    h = max(b[1] + b[3] for b in boxes) - y0
    k = min(width / w, height / h)
    dx, dy = (width - w * k) / 2, (height - h * k) / 2
    return [QRect(round(dx + (x - x0) * k), round(dy + (y - y0) * k), round(bw * k) - GAP, round(bh * k) - GAP)
            for x, y, bw, bh in boxes]


class _Map(QWidget):
    """The area with the screen rectangles; they are re-placed whenever it is resized."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(MAP_HEIGHT)
        self.monitors: list[Monitor] = []
        self.buttons: list[QPushButton] = []

    def place(self) -> None:
        for b, rect in zip(self.buttons, layout_rects(self.monitors, self.width(), self.height()), strict=True):
            b.setGeometry(rect)

    def resizeEvent(self, e: QResizeEvent) -> None:
        super().resizeEvent(e)
        self.place()


class ScreenPicker(QWidget):
    """The screen map with the "Automatic" box; value() is the picked monitor id, "" = automatic."""

    def __init__(self) -> None:
        """An empty picker; load() fills it."""
        super().__init__()
        self._value = ""
        self.auto = ToggleRow(_("Automatycznie (drugi ekran, jak w Windows)"))
        self.auto.switch.clicked.connect(lambda _on: self._pick(""))
        self.map = _Map()
        self._group = QButtonGroup(self)
        self._group.setExclusive(False)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.map)
        box.addWidget(self.auto)

    def value(self) -> str:
        """The picked monitor id, "" = automatic."""
        return self._value

    def load(self, current: str, monitors: Sequence[Monitor] | None = None) -> None:
        """Draw the connected screens (and the stored one when it is not connected now) and select `current`."""
        shown = list(connected() if monitors is None else monitors)
        missing = bool(current) and current not in [m.id for m in shown]
        if missing:
            shown.append(Monitor(current, "", False))
        for b in self.map.buttons:
            self._group.removeButton(b)
            b.hide()
            b.deleteLater()
        self.map.monitors, self.map.buttons = shown, []
        for n, m in enumerate(shown, 1):
            if missing and m.id == current:
                state = _("niepodłączony")
            else:
                state = f"{m.width}×{m.height}" if m.active else _("poza pulpitem")
            b = QPushButton("\n".join(x for x in (str(n), m.name, state) if x), self.map)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setStyleSheet(STYLE)
            b.setProperty("off", not m.active)
            b.clicked.connect(lambda _on, i=m.id: self._pick(i))
            self._group.addButton(b)
            b.show()
            self.map.buttons.append(b)
        self.map.setVisible(bool(shown))
        self.map.place()
        self._pick(current)

    def choices(self) -> list[tuple[str, str]]:
        """(id, text) of what can be picked: Automatic first, then every screen of the map (for a pad, which has no mouse)."""
        auto = _("Automatycznie (drugi ekran, jak w Windows)")
        return [("", auto)] + [(m.id, f"{n} · {m.name or m.id}") for n, m in enumerate(self.map.monitors, 1)]

    def pick(self, monitor_id: str) -> None:
        """Pick a screen (or "" = Automatic) as a click on the map does."""
        self._pick(monitor_id)

    def _pick(self, monitor_id: str) -> None:
        self._value = monitor_id
        self.auto.setChecked(not monitor_id)
        for m, b in zip(self.map.monitors, self.map.buttons, strict=True):
            b.setChecked(m.id == monitor_id)
