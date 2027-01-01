"""Number fields and lists of the window: units typed or pasted, bounds only on commit, keys, the chevron, closing the list."""
import rxenv  # noqa: F401  (stubs and paths)

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

from chk import check

app = QApplication.instance() or QApplication([])
import rx_numbers as N
import rx_qt_style
from rx_qt_number import NumberInput
from rx_qt_widgets import Combo

rx_qt_style.apply_theme(app, 1.0)

for text, unit, want in (("500", "ms", 500), ("1000ms", "ms", 1000), ("1s", "ms", 1000), ("1,5 s", "ms", 1500), ("50%", "%", 50),
                         ("15min", "min", 15), ("2 h", "min", 120), ("1 000", "ms", 1000), ("500ms", "s", 0.5), ("100 linii", "linii", 100),
                         ("abc", "ms", None), ("5%", "ms", None), ("3s", "%", None), ("", "s", None)):
    got = N.parse(text, unit)
    check(got == want or (got is not None and want is not None and abs(got - want) < 1e-9), f"parse {text!r} [{unit}] = {got}")
for value, unit, want in ((1500, "ms", "= 1.5 s"), (400, "ms", ""), (300, "s", "= 5 min"), (7200, "s", "= 2 godz."), (90, "min", "= 1.5 godz."),
                          (0.05, "s", "= 50 ms"), (6500, "µs", "= 6.5 ms"), (0, "s", ""), (50, "%", "")):
    check(N.equivalent(value, unit) == want, f"equivalent {value} {unit}: {N.equivalent(value, unit)!r}")

host = QWidget()
lay = QVBoxLayout(host)
box = NumberInput(100, 2000, 50, "ms", presets=(300, 600))
combo = Combo([("a", "A very long entry that has to be cut before the arrow"), ("b", "B")])
combo.setFixedWidth(140)
button = QPushButton("Save")
button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
for w in (box, combo, button):
    lay.addWidget(w)
host.resize(500, 300)
host.show()
host.activateWindow()
app.processEvents()
field = box.field
seen: list[int] = []
box.changed.connect(seen.append)


def type_(text: str) -> None:
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, text)


box.setValue(400)
seen.clear()
type_("5")
check(field.text() == "5" and not seen, "a first digit below the minimum is left alone while typing")
check(box.value() == 100, "value() already answers within bounds")
QTest.keyClicks(field, "00")
check(field.text() == "500", "typing goes on")
QTest.keyClick(field, Qt.Key.Key_Return)
check(box.value() == 500 and seen == [500], "Enter commits once")
type_("5000")
QTest.keyClick(field, Qt.Key.Key_Return)
check(field.text() == "2000" and "100–2000 ms" in box.hint.text() and field.property("bad"), "above the range: corrected, with the range")
type_("1s")
QTest.keyClick(field, Qt.Key.Key_Return)
check(box.value() == 1000 and field.text() == "1000" and box.hint.text() == "= 1 s" and not field.property("bad"), "a pasted unit is converted")
type_("xyz")
QTest.keyClick(field, Qt.Key.Key_Return)
check(box.value() == 1000 and field.text() == "1000" and "100–2000" in box.hint.text(), "not a number: the old value comes back")
type_("700")
QTest.keyClick(field, Qt.Key.Key_Escape)
check(field.text() == "1000", "Escape drops what was typed")
type_("300")
QTest.keyClick(field, Qt.Key.Key_Escape)
check(box.hint.text() == "= 1 s" and not box.presets[300].isChecked(), "and the line under the field is the old value's again")
QTest.keyClick(field, Qt.Key.Key_Up)
check(box.value() == 1050, "arrow up: one step")
QTest.keyClick(field, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
check(box.value() == 550, "Shift + arrow: ten steps")
type_("800")
QTest.mouseClick(button, Qt.MouseButton.LeftButton)
check(not field.hasFocus() and seen[-1] == 800, "a click on a control that takes no focus still commits")
box.presets[300].click()
check(box.value() == 300 and box.presets[300].isChecked() and not box.presets[600].isChecked(), "a quick value")
check(field.width() < 200, f"the field is as wide as its numbers need ({field.width()} px)")


def arrow_pixels() -> int:
    img: QImage = combo.grab().toImage()
    w, h, back = img.width(), img.height(), img.pixelColor(img.width() - 8, 6)
    return sum(abs(img.pixelColor(x, y).lightness() - back.lightness()) > 30 for x in range(w - 24, w - 6) for y in range(6, h - 6))


check(arrow_pixels() > 8, "the list shows an arrow")
combo.setEnabled(False)
check(arrow_pixels() > 0, "also when disabled")
combo.setEnabled(True)
combo.setFocus(Qt.FocusReason.TabFocusReason)
QTest.keyClick(combo, Qt.Key.Key_Space)
app.processEvents()
check(combo.is_open(), "the keyboard opens the list")
QTest.keyClick(combo.view(), Qt.Key.Key_Escape)
app.processEvents()
check(not combo.is_open() and combo.currentData() == "a", "Escape closes it without a change")
combo.showPopup()
app.processEvents()
QTest.mouseClick(combo.view().window(), Qt.MouseButton.LeftButton, pos=QPoint(-20, -20))
app.processEvents()
check(not combo.is_open(), "a click outside closes it")
empty = Combo()
check(empty.currentIndex() == -1 and empty.placeholderText() == "—", "an empty list shows the placeholder")
empty.set_items([("x", "X")])
check(empty.currentData() == "x", "filled later: the first item is selected")
minus, plus = sorted((b for b in box.findChildren(QPushButton) if b.property("stepper") == "true"), key=lambda b: b.x())
check(plus.text() == "+" and minus.text() == "−" and minus.geometry().right() < box.field.geometry().left()
      and box.field.geometry().right() < plus.geometry().left(), "- and + sit on both sides of the field")
check(min(plus.width(), plus.height(), minus.width(), minus.height()) >= 24, "the + and - buttons are at least 24 px")
short = Combo([("a", "A"), ("b", "Bb")])
lay.addWidget(short)
app.processEvents()
check(short.width() < host.width() // 2, f"a list with short items is as wide as its content, not the row ({short.width()} px)")
