"""Receiver: the number field of the window.

`NumberField` is a line edit with the unit painted inside it. Nothing is corrected while the user types: bounds apply on Enter, on
leaving the field, or on a click anywhere else (many controls do not take focus, so a click alone would not end the editing).
`NumberInput` adds the - / + buttons, optional quick values and the line under the field (a conversion, or why a value changed).
"""
from collections.abc import Iterable
from typing import Any

from PySide6.QtCore import QEvent, QLocale, QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFocusEvent, QKeyEvent, QPainter, QPaintEvent, QResizeEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

import rx_numbers
from rx_i18n import _
from rx_qt_style import DIM, FG, MUTED, px, set_prop
from rx_qt_widgets import button, label

SHIFT_STEPS = 10      # Shift + arrow and PageUp / PageDown move by this many steps
_ARROWS = {Qt.Key.Key_Up: 1, Qt.Key.Key_Down: -1, Qt.Key.Key_PageUp: SHIFT_STEPS, Qt.Key.Key_PageDown: -SHIFT_STEPS}


class NumberField(QLineEdit):
    """A bounded number with a unit. `value()` always answers for what is on screen, finished or not."""

    changed = Signal(object)     # int or float: after a finished edit, a step or setValue()
    _side = 0
    compact = False                   # between two big buttons: as narrow as the longest number, right against its unit
    noted = Signal(str)               # why the last finished edit was corrected ("" = it was fine)

    def __init__(self, lo: float, hi: float, step: float = 1, unit: str = "", decimals: int = 0) -> None:
        """A field over lo..hi; `step` is one arrow press, `decimals` = 0 makes the value an int."""
        super().__init__()
        self.lo, self.hi, self.step, self.unit, self.decimals = lo, hi, step, unit.strip(), decimals
        self._value = self._fit(lo)
        self._point = QLocale().decimalPoint()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.textEdited.connect(lambda _t: self._note(""))
        self._show()
        self._margins()

    # ---------- value ----------
    def _fit(self, v: float) -> int | float:
        """`v` inside the bounds, rounded to the field's precision."""
        v = min(max(v, self.lo), self.hi)
        return round(v, self.decimals) if self.decimals else round(v)

    def _typed(self) -> float | None:
        """The number now in the field, before any correction."""
        return rx_numbers.parse(self.text(), self.unit)

    def value(self) -> Any:
        """The value on screen, within bounds (the last good one while the text is not a number); an int when `decimals` is 0."""
        typed = self._typed() if self.isModified() else None
        return self._value if typed is None else self._fit(typed)

    def setValue(self, v: float) -> None:
        """Show `v` (replacing anything being typed)."""
        new = self._fit(v)
        changed, self._value = new != self._value, new
        self._show()
        self._note("")
        if changed:
            self.changed.emit(new)

    def range_text(self) -> str:
        """The allowed range with the unit, e.g. "300–2000 ms"."""
        lo, hi = (rx_numbers.shown(v, self.decimals, self._point) for v in (self.lo, self.hi))
        return f"{lo}–{hi} {self.unit}".rstrip()

    def commit(self) -> None:
        """Finish an edit: take the typed number, correct it to the bounds and say so."""
        if not self.isModified():
            return
        typed = self._typed()
        if typed is None:
            note = _("To nie jest poprawna wartość. Zakres: {r}")
        elif not self.lo <= typed <= self.hi:
            note = _("Poprawiono do zakresu {r}")
        else:
            note = ""
        self.setValue(self._value if typed is None else typed)
        self._note(note.format(r=self.range_text()))

    def step_by(self, steps: int) -> None:
        """Move by `steps` steps from the value on screen."""
        self.setValue(self.value() + steps * self.step)

    def _show(self) -> None:
        """Write the current value into the field."""
        self.setText(rx_numbers.shown(self._value, self.decimals, self._point))     # setText clears isModified

    def _note(self, text: str) -> None:
        """Mark the field as corrected (or not) and tell the owner why."""
        set_prop(self, "bad", bool(text))
        self.noted.emit(text)

    # ---------- keys, wheel, focus ----------
    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Arrows step (Shift: ten times), Enter finishes, Escape drops what was typed."""
        key = Qt.Key(e.key())
        if key in _ARROWS:
            shift = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier) and key in (Qt.Key.Key_Up, Qt.Key.Key_Down)
            self.step_by(_ARROWS[key] * (SHIFT_STEPS if shift else 1))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.isModified():
            self.commit()                                  # consumed: Enter must not also press the dialog's default button
        elif key == Qt.Key.Key_Escape and self.isModified():
            self._show()
            self._note("")                 # the line under the field follows the number that came back
        else:
            super().keyPressEvent(e)
        if key in _ARROWS:
            self.selectAll()

    def wheelEvent(self, e: QWheelEvent) -> None:
        """The wheel steps only a focused field; otherwise it scrolls the panel."""
        if self.hasFocus() and e.angleDelta().y():
            self.step_by(1 if e.angleDelta().y() > 0 else -1)
        else:
            e.ignore()

    def focusInEvent(self, e: QFocusEvent) -> None:
        """Watch for clicks elsewhere while the field is being used."""
        super().focusInEvent(e)
        QApplication.instance().installEventFilter(self)

    def focusOutEvent(self, e: QFocusEvent) -> None:
        """Finish the edit; a popup (the field's own context menu) does not count as leaving."""
        if e.reason() != Qt.FocusReason.PopupFocusReason:
            QApplication.instance().removeEventFilter(self)
            self.commit()
        super().focusOutEvent(e)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """A mouse press outside the field ends the editing, also on controls that never take focus."""
        if (e.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget) and obj is not self
                and QApplication.activePopupWidget() is None):
            self.clearFocus()
        return False

    # ---------- unit and size ----------
    def _margins(self) -> None:
        """Keep the text clear of the painted unit (``compact``: the number and its unit stand centred together)."""
        if self.compact:
            fm = self.fontMetrics()
            unit = fm.horizontalAdvance(f" {self.unit}") if self.unit else 0
            self._side = max(0, (self.width() - fm.horizontalAdvance(self.text()) - unit) // 2 - 3)     # Qt keeps 2-3 px around the text
            self.setTextMargins(0, 0, self._side + unit, 0)
            return
        self.setTextMargins(0, 0, self.fontMetrics().horizontalAdvance(self.unit) + px(6) if self.unit else 0, 0)

    def changeEvent(self, e: QEvent) -> None:
        """A new font or style (TV scale) changes the room the unit needs."""
        super().changeEvent(e)
        if e.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and hasattr(self, "unit"):
            self._margins()
            self.updateGeometry()

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Another width: centre the number again."""
        super().resizeEvent(e)
        if self.compact:
            self._margins()

    def sizeHint(self) -> QSize:
        """As wide as the longest allowed number plus the unit, not as wide as the container."""
        fm = self.fontMetrics()
        longest = max((rx_numbers.shown(v, self.decimals) for v in (self.lo, self.hi)), key=len)
        if self.compact:
            return QSize(max(px(52), fm.horizontalAdvance(f"{longest} {self.unit}") + px(14)), px(44))
        digits = fm.horizontalAdvance("0" * max(len(longest) + self.decimals // 2 + 1, 5))
        return QSize(digits + self.textMargins().right() + px(26), super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        """Never narrower than the size hint."""
        return self.sizeHint()

    def paintEvent(self, e: QPaintEvent) -> None:
        """The line edit, then the unit inside its right edge."""
        super().paintEvent(e)
        if self.unit:
            p = QPainter(self)
            p.setPen(QColor(DIM if self.isEnabled() else MUTED))
            if self.compact:
                p.setPen(QColor(FG if self.isEnabled() else MUTED))
            p.drawText(self.rect().adjusted(0, 0, -(self._side + 2) if self.compact else -px(10), 0),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), self.unit)


class NumberInput(QWidget):
    """A `NumberField` between a - and a + button, with quick values and a helper line."""

    changed = Signal(object)

    def __init__(self, lo: float, hi: float, step: float = 1, unit: str = "", decimals: int = 0, *,
                 steppers: bool = True, presets: Iterable[float] = (), plain: bool = False) -> None:
        """`presets` are quick values shown under the field; `steppers=False` for numbers nobody counts through (ports).

        `plain` = the settings page: 44 px buttons, the number between them without a box until it is edited, no conversions.
        """
        super().__init__()
        self._plain = plain
        self.field = NumberField(lo, hi, step, unit, decimals)
        if plain:
            self.field.compact = steppers
            if steppers:
                self.field.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.field.textChanged.connect(lambda _t: self.field._margins())
            self.field.setProperty("bare", steppers)
            if not steppers:
                self.field.setFixedWidth(px(220))
        self.setFocusProxy(self.field)
        self.hint = label("", "dim", wrap=True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.presets: dict[float, QPushButton] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(4))
        top = QHBoxLayout()
        top.setSpacing(px(4))
        top.addStretch(1)                       # right-aligned: the control ends where the switches of the other rows end
        top.addWidget(self.field)
        if steppers:
            side = px(44) if plain else self.field.sizeHint().height()
            plus, minus = self._stepper("+", 1, side), self._stepper("−", -1, side)
            top.insertWidget(1, minus)
            top.addWidget(plus)
        lay.addLayout(top)
        quick = QHBoxLayout()
        quick.setSpacing(px(4))
        quick.addStretch(1)
        for v in presets:
            b = button(f"{rx_numbers.shown(v, decimals)} {self.field.unit}".rstrip(), small=True)
            b.setCheckable(True)
            b.clicked.connect(lambda _on=False, v=v: self._preset(v))
            self.presets[v] = b
            quick.addWidget(b)
        if self.presets:
            lay.addLayout(quick)
        lay.addWidget(self.hint)
        self.field.changed.connect(self.changed)
        self.field.changed.connect(lambda _v: self._sync())
        self.field.noted.connect(self._sync)
        self._sync()

    def _stepper(self, text: str, direction: int, height: int) -> QPushButton:
        """A + or - button as tall as the field; not a Tab stop, the arrow keys do the same in the field."""
        b = button(text, small=True)
        b.setProperty("stepper", "true")
        b.setFixedSize(px(44 if self._plain else 30), height)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setAutoRepeat(True)
        b.clicked.connect(lambda: self.field.step_by(direction))
        return b

    def _preset(self, value: float) -> None:
        """A quick value was clicked."""
        self.field.setValue(value)
        self._sync()

    def _sync(self, note: str = "") -> None:
        """The helper line and the highlighted quick value follow the field."""
        text = note or ("" if self._plain else rx_numbers.equivalent(self.field.value(), self.field.unit))
        self.hint.setText(text)
        self.hint.setVisible(bool(text))
        set_prop(self.hint, "level", "warn" if note else "")
        for v, b in self.presets.items():
            b.setChecked(v == self.field.value())

    def value(self) -> Any:
        """The field's value."""
        return self.field.value()

    def setValue(self, v: float) -> None:
        """Show `v`."""
        self.field.setValue(v)
        self._sync()
