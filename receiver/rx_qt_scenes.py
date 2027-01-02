"""Receiver window: the console mode's screens and situations - which screen you play on, and what happens to picture and sound when.

``Screens`` numbers the connected screens once (from left to right, as Windows places them); the cards, the lists and the little maps
all use those numbers, and ``show_numbers`` puts them on the real screens. ``SceneCard`` is one situation (the mode goes on, off, the
pad disconnects, the computer starts): a map of the result, its name and the choices. A ``Look`` is such a map as plain data: the
screens with a picture are lit, waves mark the one that plays the sound. The Console layout draws the same looks.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLayout, QLayoutItem, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

import rx_display
import rx_qt_tokens as T
from rx_display import Monitor
from rx_i18n import _
from rx_qt_form import Choice, Grid, _ItemsLayout, _Option, stack
from rx_qt_glyphs import ICONS_PICTURE, ICONS_SOUND, KeyLabel, LineIcon, paint_line
from rx_qt_style import px
from rx_qt_widgets import Combo, Segmented, label, set_desc

OFF_SIZE: Final = (1920, 1080)           # the drawn size of a screen that is not part of the desktop
NUMBERS_MS: Final = 3000                 # how long the numbers stay on the screens
WAVE: Final = "M2 8V4M7 11V1M12 8V4"


# ---------------- the screens ----------------
@dataclass(frozen=True, slots=True)
class Screen:
    """A screen as the settings call it."""

    id: str
    n: int
    model: str
    size: str                # "3840 × 2160", or why there is none
    box: tuple[int, int, int, int]      # where it stands on the desktop
    here: bool = True        # connected

    @property
    def name(self) -> str:
        """The name with its number: two equal models stay apart."""
        return f"{self.model} ({self.n})"


@dataclass(frozen=True, slots=True)
class Look:
    """A small map: (x, y, width, height, lit, plays the sound, number) of every screen, in desktop pixels."""

    screens: tuple[tuple[int, int, int, int, bool, bool, int], ...]


def connected() -> list[Monitor]:
    """The connected screens, [] when Windows cannot be asked."""
    try:
        return rx_display.list_monitors()
    except (OSError, AttributeError):
        return []


_seen: dict[str, tuple[int, int, int, int]] = {}      # where a screen stood when it was last lit next to another one


def number(monitors: Sequence[Monitor], stored: Iterable[str] = ()) -> list[Screen]:
    """Number the screens; stored ones that are not connected now come last.

    A dark screen has no place on the desktop: it is drawn where it was last seen, else at the right end.
    """
    if sum(m.active for m in monitors) > 1:
        _seen.update({m.id: (m.x, m.y, m.width, m.height) for m in monitors if m.active})
    recall = any(not m.active and m.id in _seen for m in monitors)
    boxes = {m.id: _seen[m.id] if recall and m.id in _seen else (m.x, m.y, m.width, m.height)
             for m in monitors if m.active or (recall and m.id in _seen)}
    right = max((x + w for x, _y, w, _h in boxes.values()), default=0)
    top = min((y for _x, y, _w, _h in boxes.values()), default=0)
    found = [(m.id, m.name or _("Ekran"), f"{m.width} × {m.height}" if m.active else _("teraz bez obrazu"), True) for m in monitors]
    ids = {m.id for m in monitors}
    found += [(i, _("Wybrany wcześniej ekran"), _("niepodłączony"), False) for i in dict.fromkeys(stored) if i and i not in ids]
    order = _reading_order(boxes)
    found.sort(key=lambda f: order.index(f[0]) if f[0] in order else len(order))
    out = []
    for n, (key, model, size, here) in enumerate(found, 1):
        if key not in boxes:
            boxes[key] = (right, top, *OFF_SIZE)
            right += OFF_SIZE[0]
        out.append(Screen(key, n, model, size, boxes[key], here))
    return out


def _reading_order(boxes: dict[str, tuple[int, int, int, int]]) -> list[str]:
    """The screens as one reads them: row by row, each from the left (a screen belongs to a row that its middle lies in)."""
    rows: list[tuple[int, int, list[str]]] = []
    for key, (_x, y, _w, h) in sorted(boxes.items(), key=lambda b: (b[1][1], b[1][0])):
        row = next((r for r in rows if r[0] <= y + h / 2 < r[1]), None)
        if row is None:
            rows.append((y, y + h, [key]))
        else:
            row[2].append(key)
    return [key for _top, _bottom, keys in rows for key in sorted(keys, key=lambda k: boxes[k][0])]


def look(screens: Sequence[Screen], lit: Iterable[str], sound: str = "") -> Look:
    """The map with the screens ``lit`` and the one that plays the ``sound``."""
    on = set(lit)
    return Look(tuple((*s.box, s.id in on, s.id == sound, s.n) for s in screens))


def map_rects(shown: Look, r: QRectF, gap: float) -> list[QRectF]:
    """Scale the screens' places into ``r``, kept in proportion and at the left."""
    if not shown.screens:
        return []
    x0, y0 = min(s[0] for s in shown.screens), min(s[1] for s in shown.screens)
    w = max(s[0] + s[2] for s in shown.screens) - x0 or 1
    h = max(s[1] + s[3] for s in shown.screens) - y0 or 1
    k = min((r.width() + gap) / w, (r.height() + gap) / h)
    dy = (r.height() + gap - h * k) / 2
    return [QRectF(r.x() + (x - x0) * k, r.y() + dy + (y - y0) * k, sw * k - gap, sh * k - gap) for x, y, sw, sh, *_rest in shown.screens]


def paint_map(p: QPainter, r: QRectF, shown: Look, *, numbers: float = 0, line: float = 2, gap: float = 4, radius: float = 4) -> None:
    """Draw the map into ``r``; ``numbers`` = the size of the numbers (0 = none), all sizes in pixels."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for (*_box, lit, sound, n), rect in zip(shown.screens, map_rects(shown, r, gap), strict=True):
        p.setPen(QPen(QColor(T.BLUE_TEXT if lit else T.MUTED), line))
        p.setBrush(QColor(T.BLUE_FILL if lit else T.BG))
        box = rect.adjusted(line / 2, line / 2, -line / 2, -line / 2)
        p.drawRoundedRect(box, radius, radius)
        wave_w = min(14.0 * numbers / 12, rect.width() * 0.4) if sound and numbers else min(14.0, rect.width() * 0.5)
        if numbers:
            p.setFont(T.ui_font(numbers, QFont.Weight.Medium))
            p.setPen(QColor(T.WHITE))
            p.drawText(rect.adjusted(0, 0, -(wave_w + 2) if sound else 0, 0), int(Qt.AlignmentFlag.AlignCenter), str(n))
        if sound:
            x = rect.center().x() + (2 if numbers else -wave_w / 2)
            paint_line(p, QRectF(x, rect.center().y() - wave_w * 6 / 14, wave_w, wave_w * 12 / 14), WAVE, T.WHITE, (14, 12), 2)
    p.restore()


class MapView(QWidget):
    """A map as a widget of a fixed size [px at scale 1]."""

    def __init__(self, width: int, height: int, numbers: int = 12, line: int = 2) -> None:
        """Empty until ``show_look``."""
        super().__init__()
        self._look, self._numbers, self._line = Look(()), numbers, line
        self.setFixedSize(px(width), px(height))

    def shown(self) -> Look:
        """What is drawn."""
        return self._look

    def show_look(self, shown: Look) -> None:
        """Draw another map."""
        if shown != self._look:
            self._look = shown
            self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The screens."""
        p = QPainter(self)
        paint_map(p, QRectF(self.rect()), self._look, numbers=px(self._numbers), line=px(self._line),
                  gap=px(4 if self._numbers else 2), radius=px(4 if self._numbers else 2))


class _Badge(QWidget):
    """A big number in the corner of a real screen."""

    def __init__(self, text: str) -> None:
        """Frameless, on top of everything, without taking the focus or the mouse."""
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._text = text
        self.resize(220, 220)

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The number on the accent colour."""
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T.BLUE_FILL))
        p.setFont(T.ui_font(150, QFont.Weight.Bold))
        p.setPen(QColor(T.WHITE))
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), self._text)


def show_numbers(screens: Sequence[Screen]) -> list[QWidget]:
    """Put its number on every lit screen for NUMBERS_MS -> the windows (the caller keeps them alive)."""
    out: list[QWidget] = []
    for qs in QGuiApplication.screens():
        g = qs.geometry()
        at = next((s for s in screens if s.here and s.box[:2] == (g.x(), g.y())), None)
        if at is None:
            continue
        badge = _Badge(str(at.n))
        badge.setGeometry(QRect(g.x() + 48, g.y() + g.height() - 220 - 96, 220, 220))
        badge.show()
        QTimer.singleShot(NUMBERS_MS, badge, badge.close)
        out.append(badge)
    return out


# ---------------- the sounds ----------------
def output_screen(stored: str, outputs: Sequence[tuple[str, str]], screens: Sequence[Screen]) -> Screen | None:
    """The screen an output belongs to: Windows names a screen's output after the screen ("LG TV (NVIDIA High Definition Audio)")."""
    name = dict(outputs).get(stored, stored).split(" (")[0].casefold()
    found = [s for s in screens if s.model.casefold() == name]
    return found[0] if len(found) == 1 else None


def sound_names(outputs: Sequence[tuple[str, str]], screens: Sequence[Screen]) -> list[tuple[str, str]]:
    """(stored, text) of the outputs: a screen's output by the screen's name, the others without the driver when that is clear."""
    short = [text.split(" (")[0] for _key, text in outputs]
    own = [output_screen(key, outputs, screens) for key, _text in outputs]
    named = [(key, s.name if s is not None else short[k] if short.count(short[k]) == 1 else text)
             for k, ((key, text), s) in enumerate(zip(outputs, own, strict=True))]
    return [n for n, s in zip(named, own, strict=True) if s is None] + [n for n, s in zip(named, own, strict=True) if s is not None]


# ---------------- the situations ----------------
class _ModeButton(QPushButton):
    """A 44 px option with a mini map at its right end."""

    def __init__(self, text: str) -> None:
        """Not chosen, an empty map."""
        super().__init__()
        self._text, self.look = text, Look(())
        self.setCheckable(True)
        self.setProperty("tile", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(text)

    def text(self) -> str:
        """The name of the option (painted here)."""
        return self._text

    def show_look(self, shown: Look) -> None:
        """Draw another map."""
        if shown != self.look:
            self.look = shown
            self.update()

    def sizeHint(self) -> QSize:
        """One line."""
        return QSize(px(300), px(44))

    def paintEvent(self, e: QPaintEvent) -> None:
        """The styled box, the name, the map."""
        super().paintEvent(e)
        p = QPainter(self)
        p.setFont(T.ui_font(px(15)))
        p.setPen(QColor(T.FG))
        p.drawText(QRectF(px(15), 0, self.width() - px(120), self.height()), int(Qt.AlignmentFlag.AlignVCenter), self._text)
        paint_map(p, QRectF(self.width() - px(84 + 15), (self.height() - px(28)) / 2, px(84), px(28)), self.look, line=px(1), gap=px(2),
                  radius=px(2))


class ModeList(Segmented):
    """What a lost pad does: three options one under another, each with the map of its result."""

    changed = Signal(object)

    def __init__(self, options: Iterable[tuple[str, str]]) -> None:
        """``options`` = (key, text)."""
        QFrame.__init__(self)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, _ModeButton] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(6))
        for key, text in options:
            b = _ModeButton(text)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _c=False, k=key: self.changed.emit(k))


class _SceneLayout(_ItemsLayout):
    """The map, the words and the choices side by side; the choices under the other two in a narrow window."""

    MAP, WORDS, PICKS, GAP, VGAP = 200, 200, 380, 24, 16

    def __init__(self) -> None:
        """Three items are added by the card."""
        super().__init__(self.GAP)
        self.setContentsMargins(px(20), px(16), px(20), px(16))

    def sizeHint(self) -> QSize:
        """Side by side."""
        width = px(self.MAP + self.WORDS + self.PICKS + 2 * self.GAP + 40)
        return QSize(width, self.heightForWidth(width))

    def minimumSize(self) -> QSize:
        """The map next to a few words."""
        return QSize(px(self.PICKS), 0)

    @staticmethod
    def _tall(it: QLayoutItem, width: int) -> int:
        """The height an item wants."""
        return int(it.heightForWidth(width) if it.hasHeightForWidth() else it.sizeHint().height())

    def _arrange(self, rect: QRect, move: bool) -> int:
        art, words, picks = self._items
        m = self.contentsMargins()
        x, y, room = rect.x() + m.left(), rect.y() + m.top(), rect.width() - m.left() - m.right()
        map_w, gap = px(self.MAP), px(self.GAP)
        free = room - map_w - 2 * gap - px(self.WORDS + self.PICKS)
        side = free >= 0
        words_w = px(self.WORDS) + free // 2 if side else room - map_w - gap
        picks_w = px(self.PICKS) + free - free // 2 if side else room
        ah, wh, ph = art.sizeHint().height(), self._tall(words, words_w), self._tall(picks, picks_w)
        first = max(ah, wh, ph if side else 0)
        if move:
            art.setGeometry(QRect(x, y + (first - ah) // 2, map_w, ah))
            words.setGeometry(QRect(x + map_w + gap, y + (first - wh) // 2, words_w, wh))
            top = y + (first - ph) // 2 if side else y + first + px(self.VGAP)
            picks.setGeometry(QRect(x + map_w + 2 * gap + words_w if side else x, top, picks_w, ph))
        return int(first + (0 if side else px(self.VGAP) + ph) + m.top() + m.bottom())


class ScreenPicks(QWidget):
    """Any set of screens, at least one: a button each."""

    changed = Signal()

    def __init__(self) -> None:
        """No screens yet."""
        super().__init__()
        self._grid = Grid(150, 6)
        self.setLayout(self._grid)
        self.buttons: dict[str, _Option] = {}

    def load(self, screens: Sequence[Screen], chosen: Iterable[str]) -> None:
        """A button for every screen, ``chosen`` pressed."""
        on = set(chosen)
        if [s.id for s in screens] != list(self.buttons):
            while self._grid.count():
                if (item := self._grid.takeAt(0)) is not None and (w := item.widget()) is not None:
                    w.hide()
                    w.deleteLater()
            self.buttons = {}
            for s in screens:
                b = _Option(s.name)
                b.setProperty("seg", None)
                b.setProperty("tile", True)
                b.clicked.connect(lambda _c=False, i=s.id: self._flip(i))
                self.buttons[s.id] = b
                self._grid.addWidget(b)
        for s in screens:
            self.buttons[s.id].label(s.name)
            self.buttons[s.id].setChecked(s.id in on)
        self._grid.invalidate()

    def value(self) -> tuple[str, ...]:
        """The ids of the pressed buttons."""
        return tuple(i for i, b in self.buttons.items() if b.isChecked())

    def _flip(self, key: str) -> None:
        """A click; the last lit screen stays lit."""
        if not self.value():
            self.buttons[key].setChecked(True)
            return
        self.changed.emit()


def _head(path: str, text: str) -> QWidget:
    """The mark and the word before a choice."""
    box = QWidget()
    box.setFixedWidth(px(88))
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(px(8))
    lay.addWidget(LineIcon(path))
    word = label(text)
    word.setProperty("role", "lead")
    lay.addWidget(word, 1)
    return box


def wide(combo: Combo) -> Combo:
    """A list over the whole width of its column."""
    combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return combo


class SceneCard(QFrame):
    """One situation. ``play`` (only when the mode goes on) is the list of screens to play on; ``picture`` / ``picks`` the other cases."""

    changed = Signal()

    def __init__(self, key: str, title: str) -> None:
        """``key``: "on", "off", "lost" or "start"."""
        super().__init__()
        self.setObjectName("formcard")
        self.key, self.title = key, title
        self.map = MapView(200, 64)
        self.words = QVBoxLayout()
        self.words.setContentsMargins(0, 0, 0, 0)
        self.words.setSpacing(px(8))
        self.words.addWidget(KeyLabel(title, "h3"))
        self.summary = {k: self._line(path, text) for k, path, text in (("picture", ICONS_PICTURE, _("Obraz")),
                                                                         ("sound", ICONS_SOUND, _("Dźwięk")))}
        words = QWidget()
        words.setLayout(self.words)
        self.play = wide(Combo())
        self.picture = Choice([("prev", _("Nie zmieniaj") if key == "start" else _("Przywróć układ")), ("pick", _("Wybrane ekrany"))],
                              fill=True, pad=6)
        self.picks = ScreenPicks()
        self.sound = wide(Combo())
        self.choice = QWidget()
        grid = QGridLayout(self.choice)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(px(8))
        grid.setVerticalSpacing(px(10))
        grid.setColumnStretch(1, 1)
        grid.addWidget(_head(ICONS_PICTURE, _("Obraz")), 0, 0)
        picture: QWidget = self.play if key == "on" else self.picture
        unused: QWidget = self.picture if key == "on" else self.play
        unused.setParent(self)
        unused.hide()
        grid.addWidget(picture, 0, 1)
        grid.addWidget(self.picks, 1, 0, 1, 2)
        grid.addWidget(_head(ICONS_SOUND, _("Dźwięk")), 2, 0)
        grid.addWidget(self.sound, 2, 1)
        self.controls = QVBoxLayout()
        self.controls.setContentsMargins(0, 0, 0, 0)
        self.controls.setSpacing(px(10))
        self.controls.addWidget(self.choice)
        right = QWidget()
        right.setLayout(self.controls)
        for w, name in ((picture, _("Obraz")), (self.sound, _("Dźwięk"))):
            w.setAccessibleName(f"{title}: {name}")
            w.setProperty("ckey", f"{key} {name}")
        lay: QLayout = _SceneLayout()
        self.setLayout(lay)
        for part in (self.map, words, right):
            lay.addWidget(part)
        self.picture.changed.connect(lambda _v: self.changed.emit())
        self.picks.changed.connect(self.changed)
        self.sound.changed.connect(lambda _v: self.changed.emit())

    def _line(self, path: str, name: str) -> tuple[QWidget, KeyLabel]:
        """A line of the summary: the mark, the word, and what happens -> (the line, its text)."""
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(10))
        text = KeyLabel("", "name", leading=1.35)
        lay.addWidget(LineIcon(path), 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(stack(0, KeyLabel(name, "desc", leading=1.35), text), 1)
        box.hide()
        self.words.addWidget(box)
        return box, text

    def set_sounds(self, items: Iterable[tuple[str, str]], current: str) -> None:
        """List the sounds; ``current`` stays although it is absent."""
        items = list(items)
        if current not in [key for key, _text in items]:
            items.append((current, _("{name} (niedostępne)").format(name=current)))
        self.sound.set_items(items)
        self.sound.set_data(current)

    def show_result(self, shown: Look, picture: str, sound: str) -> None:
        """The map and the words of the result."""
        self.map.show_look(shown)
        text = _("Obraz: {picture}. Dźwięk: {sound}.").format(picture=picture, sound=sound)
        self.map.setAccessibleName(text)
        self.summary["picture"][1].setText(picture)
        self.summary["sound"][1].setText(sound)
        self.setProperty("clook", shown)
        self.setProperty("cresult", (picture, sound))
        set_desc(self, text)

    def show_summary(self, on: bool) -> None:
        """Whether the result is also written out (while there is nothing to choose)."""
        for box, _text in self.summary.values():
            box.setVisible(on)


class ScreenCards(QWidget):
    """The screens to play on, one card each."""

    picked = Signal(str)

    def __init__(self) -> None:
        """No screens yet."""
        super().__init__()
        self._grid = Grid(210)
        self.setLayout(self._grid)
        self._group = QButtonGroup(self)
        self.buttons: dict[str, _ScreenCard] = {}

    def load(self, screens: Sequence[Screen], play: str) -> None:
        """A card for every screen, the one you play on chosen."""
        if [s.id for s in screens] != list(self.buttons):
            while self._grid.count():
                if (item := self._grid.takeAt(0)) is not None and (w := item.widget()) is not None:
                    w.hide()
                    w.deleteLater()
            self.buttons = {}
            for s in screens:
                b = _ScreenCard()
                b.clicked.connect(lambda _c=False, i=s.id: self.picked.emit(i))
                self._group.addButton(b)
                self.buttons[s.id] = b
                self._grid.addWidget(b)
        self._group.setExclusive(False)              # so that no card at all can be chosen
        for s in screens:
            self.buttons[s.id].show_screen(s, s.id == play)
        self._group.setExclusive(True)
        self._grid.invalidate()


class _ScreenCard(QPushButton):
    """A 64 px card: the name of a screen over its resolution."""

    def __init__(self) -> None:
        """Empty until ``show_screen``."""
        super().__init__()
        self._name = self._note = ""
        self.setCheckable(True)
        self.setProperty("tile", True)
        self.setProperty("on", "card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def show_screen(self, s: Screen, on: bool) -> None:
        """Fill the card."""
        self._name, self._note = s.name, _("Tu grasz, {size}").format(size=s.size) if on else s.size
        self.setAccessibleName(f"{self._name}, {self._note}")
        self.setChecked(on)
        self.update()

    def text(self) -> str:
        """Both lines (painted here)."""
        return f"{self._name}\n{self._note}"

    def sizeHint(self) -> QSize:
        """Two lines."""
        return QSize(px(210), px(66))

    def paintEvent(self, e: QPaintEvent) -> None:
        """The styled box and the two lines."""
        super().paintEvent(e)
        p = QPainter(self)
        r = QRectF(px(15), px(11), self.width() - px(30), px(22))
        for text, size, colour, weight in ((self._name, 15, T.FG, QFont.Weight.DemiBold), (self._note, 14, T.LIGHT, QFont.Weight.Normal)):
            f = T.ui_font(px(size), weight)
            p.setFont(f)
            p.setPen(QColor(colour))
            p.drawText(r, int(Qt.AlignmentFlag.AlignVCenter), p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(r.width())))
            r.translate(0, px(22))

