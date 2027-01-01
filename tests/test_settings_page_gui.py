"""Window: the settings as a page of the main window - the category column, the form's own layouts (flow, grid, rows), open /
toggle with the gear icon, the dialog form in full screen, the switches, the button texts, and no stray windows while it is built."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
from PySide6.QtCore import QEvent, QObject, QRect
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QWidget

C.cfg["tray"] = False
import rx_qt
from proto import T_IDENT
import rx_qt_glyphs as glyphs
from rx_qt_form import Choice, Flow, Fold, Grid, Row, Slider, Toggle
from rx_qt_widgets import Combo, Switch
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)

# ---------- the layouts ----------
def placed(layout, width: int, count: int) -> list[QRect]:
    """Where ``count`` labels of 100 x 20 px end up in a layout of that width."""
    host = QWidget()
    items = [QLabel("x") for _i in range(count)]
    for w in items:
        w.setFixedSize(100, 20)
        layout.addWidget(w)
    host.setLayout(layout)
    host.resize(width, layout.heightForWidth(width))
    layout.setGeometry(QRect(0, 0, width, layout.heightForWidth(width)))
    return [w.geometry() for w in items]


flow = placed(Flow(8), 330, 5)
check(len({r.y() for r in flow}) == 2 and [r.x() for r in flow[:3]] == [0, 108, 216], f"a flow fills a line, then starts the next: {flow}")
check(len({r.y() for r in placed(Flow(8), 110, 3)}) == 3, "a narrow one: one under another")
grid = placed(Grid(100), 330, 5)
check(len({r.x() for r in grid}) == 3 and grid[3].x() == grid[0].x(), f"a grid keeps its columns: {grid}")
row, box = Row("Name", "What it does", combo := Combo([("a", "Value")])), QWidget()
row.resize(900, row.heightForWidth(900) if row.hasHeightForWidth() else 60); row.show(); pump()
at = lambda w: w.mapTo(row, w.rect().topLeft())
check(at(combo).x() > at(row.title).x() + row.title.width() and at(row.desc).y() > at(row.title).y(), "a row: name over description, the control at the right")
row.resize(170, 200); pump()
check(at(combo).y() > at(row.desc).y(), "a narrow row: the control goes under the text")
row.hide()
choice = Choice([("a", "One"), ("b", "[cross] Two")])
picked = []
choice.changed.connect(picked.append)
choice.set_data("b")
check(choice.value() == choice.currentData() == "b" and not picked, "setting a choice is no click")
choice.buttons["a"].click()
check(picked == ["a"] and choice.buttons["b"].accessibleName().endswith("Two"), f"a click is; a button's picture has a name: {choice.buttons['b'].accessibleName()!r}")
slider = Slider("S", "", -12, 12, 0.5, "dB")
slider.setValue(-2.5)
check(slider.val.text() == "\u22122,5 dB", f"a number as in a text: {slider.val.text()}")
fold = Fold("More", QLabel("a"), QLabel("b"))
check(not fold.is_open() and "2" in fold.head.hint, f"a fold says how much is in it: {fold.head.hint}")
fold.head.click()
check(fold.is_open(), "and opens with a click")

# ---------- pad buttons inside a text ----------
lab = glyphs.KeyLabel("Hold [PS] and [options]")
check("[" not in lab.text() and "PS" in lab.text(), f"read aloud as names: {lab.text()!r}")
check(glyphs.plain("a [cross] b").count("[") == 0, "plain() gives the names")
lab.resize(200, lab.heightForWidth(200)); lab.setText("[l1] [r1]")
check(not lab.grab().toImage().isNull() and lab.raw == "[l1] [r1]", "drawn from the icons")


# ---------- building the form opens no window of its own (a label shown before it has a parent does, and takes the focus) ----------
class Windows(QObject):
    """Collects every widget that is shown as a window."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        if e.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            self.seen.append(f"{type(obj).__name__} {obj.property('role')}")
        return False


watch = Windows()
QApplication.instance().installEventFilter(watch)
spare = win._new_settings(True)
spare.reload()
QApplication.instance().removeEventFilter(watch)
check(watch.seen == [], f"no stray windows: {watch.seen}")
spare.deleteLater()

# ---------- the page in the main window ----------
check(win.settings_dlg is None, "settings are created on first use")
win.settings_btn.click(); pump(100)
dlg = win.settings_dlg
check(dlg is not None and dlg.embedded and win.main_stack.currentWidget() is dlg and win.settings_btn.isChecked(),
      "the gear icon shows the settings as a page of the window")
check(win.window() is dlg.window() and dlg.owner() is win, "the page's owner is the main window")
win.settings_btn.click(); pump(100)
check(win.main_stack.currentIndex() == 0 and not win.settings_btn.isChecked(), "a second click goes back to the pad view")
win.open_settings(); pump(); win.show_diag(True); pump()
check(not win.settings_btn.isChecked(), "Diagnostics takes over from the settings page")
win.show_diag(False); pump()

# ---------- switches, not check boxes ----------
win.open_settings(); pump()
check(all(isinstance(c, Switch) for c in dlg.findChildren(QCheckBox)),
      "every check box left in the settings is drawn as a switch")
check(isinstance(dlg.keyboard, Toggle) and dlg.keyboard.text() and dlg.keyboard.desc.text(), "a setting switch is a row with a caption and a description")
before = dlg.keyboard.isChecked(); dlg.keyboard.toggle()
check(dlg.keyboard.isChecked() != before, "toggle() flips the switch")

# ---------- full screen keeps the dialog ----------
win.set_fullscreen(True); pump(100)
win.open_settings(); pump(100)
check(win.settings_dlg is not None and not win.settings_dlg.embedded and win.settings_dlg.isWindow(),
      "in full screen the settings are a window of their own")
win.settings_dlg.close(); win.set_fullscreen(False); pump(100)
win.open_settings(); pump()
check(win.settings_dlg.embedded, "back from full screen the page form returns")

print("FAILED" if fails else "SETTINGS PAGE GUI OK")
sys.exit(1 if fails else 0)
