"""Window: the settings page - every option has its description in view, nothing is cut at 1280 px, the bottom bar counts the
unsaved changes and undoes them; Tab walks the embedded page and the pad's D-pad walks the window form (full screen)."""
import os, sys, time, warnings
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

C.cfg["tray"] = False
import rx_qt
from proto import T_IDENT
from rx_buttons import BIT, BUTTON_CODES
from rx_qt_console import changes_text
from rx_qt_form import Fold, Row, Slider, Toggle
from rx_qt_glyphs import plain
from rx_qt_widgets import Combo
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)
app = QApplication.instance() or QApplication([])


def in_fold(w: QWidget) -> bool:
    """Whether the option is among the folded ones."""
    while (w := w.parentWidget()) is not None:
        if isinstance(w, Fold):
            return True
    return False



# ---------- the page ----------
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.open_settings(); pump(200)
dlg = win.settings_dlg
check(dlg.embedded, "a page of the window")

# every option says what it does in a line that is always there
for i in range(dlg.tabs.count()):
    dlg.tabs.setCurrentIndex(i); pump(30)
    rows = [w for w in dlg.tabs.page(i).findChildren(QWidget) if isinstance(w, (Row, Toggle, Slider))]
    bare = [plain(w.title.raw) for w in rows if not w.desc.text() and not in_fold(w)]
    check(rows and not bare, f"{dlg.tabs.tabText(i)}: {len(rows)} options, without a description: {bare}")
    wide = dlg.tabs.page(i).horizontalScrollBar().maximum()
    check(wide == 0, f"{dlg.tabs.tabText(i)}: nothing is cut at the right edge ({wide} px)")

# the bar: a message takes the place of the count, an empty one gives it back
dlg._status("saved", "ok")
check(dlg.status.isVisibleTo(dlg) and not dlg.count_note.isVisibleTo(dlg), "a message takes the place of the count of changes")
dlg._status("")
check(dlg.count_note.isVisibleTo(dlg) and not dlg.status.isVisibleTo(dlg), "an empty one gives it back")

# the count of changes, in words, and Undo
check([changes_text(n) for n in (0, 1, 2, 5, 12, 22)] == ["Brak niezapisanych zmian", "1 zmiana do zapisania", "2 zmiany do zapisania",
      "5 zmian do zapisania", "12 zmian do zapisania", "22 zmiany do zapisania"], f"{[changes_text(n) for n in (0, 1, 2, 5, 12, 22)]}")
was = dlg.sens.value()
dlg.sens.slider.setValue(dlg.sens.slider.value() + 2); dlg.keyboard.toggle(); dlg._count_changes()
check(dlg.changes() == 2, f"two options changed: {dlg.count_note.text()}")
dlg.keyboard.toggle(); dlg._count_changes()
check(dlg.changes() == 1, "one put back by hand is no change")
dlg.undo_btn.click(); pump()
check(dlg.sens.value() == was and dlg.changes() == 0 and dlg.count_note.text() == changes_text(0), "Undo puts the rest back")

# ---------- the page follows the window: full width up to a limit, then in the middle; only icons of the categories when narrow ----------
def edges(w: QWidget) -> tuple[int, int]:
    """The left and the right edge of a widget inside the form."""
    left = w.mapTo(dlg, w.rect().topLeft()).x()
    return left, left + w.width()


size = win.size()
widths = {}
for wide in (800, 1100, 1400, 1920, 2560):
    win.resize(wide, 900); pump(60)
    for i in range(dlg.tabs.count()):
        dlg.tabs.setCurrentIndex(i); pump(20)
        page = dlg.tabs.page(i)
        left, right = edges(page.inner)
        area = edges(page)
        check(page.horizontalScrollBar().maximum() == 0, f"{wide} px, {dlg.tabs.tabText(i)}: nothing is cut")
        check(abs((left - area[0]) - (area[1] - right)) <= 1, f"{wide} px, {dlg.tabs.tabText(i)}: in the middle: {left, right} of {area}")
        check(edges(dlg.save_btn)[1] == right, f"{wide} px, {dlg.tabs.tabText(i)}: Save ends where the page does")
    widths[wide] = right - left
check(widths[1100] < widths[1400] < widths[1920] == widths[2560], f"the page grows with the window up to a limit: {widths}")
win.resize(800, 900); pump(60)
nav = dlg.tabs._buttons[0]
check(nav.text() == "" and nav.toolTip() == nav.accessibleName() == dlg.tabs.tabText(0) != "", "narrow: icons, the names in the tooltips")
win.resize(1400, 900); pump(60)
check(nav.text() == dlg.tabs.tabText(0) and nav.toolTip() == "", "wide again: the names are back")
win.resize(size); pump(60)
dlg.tabs.setCurrentIndex(0); pump()

# ---------- keyboard: Tab walks the page and stays in it ----------
dlg.tabs.setCurrentIndex(0); pump()
seen: list[QWidget] = []
dlg.setFocus(); win.activateWindow(); pump()
for _i in range(80):
    dlg.focusNextChild(); pump(5)
    fw = QApplication.focusWidget()
    if fw is not None and fw not in seen:
        seen.append(fw)
check(len(seen) >= 10, f"Tab reaches many controls of the first tab ({len(seen)})")
check(all(dlg.isAncestorOf(w) or win.isAncestorOf(w) or w.window() is win for w in seen), "Tab never leaves the window")
check(any(isinstance(w, Combo) for w in seen), "Tab reaches the lists")

# ---------- pad: in full screen the settings are a window and the D-pad moves the focus ----------
win.set_fullscreen(True); pump(100)
win.open_settings(); pump(150)
w2 = win.settings_dlg
check(w2 is not None and not w2.embedded, "full screen: the settings form is a window")
w2.activateWindow(); w2.tabs.setCurrentIndex(0); pump(100)
press_t = [time.monotonic()]
def press(name: str) -> None:
    """Press and release a pad button through PadNav, as the window does every 33 ms."""
    t = press_t[0] = press_t[0] + 1.0
    if name.startswith("dpad_"):
        state(0, hat={"dpad_up": (0, -1), "dpad_down": (0, 1), "dpad_left": (-1, 0), "dpad_right": (1, 0)}[name])
    else:
        state(0, mask=BIT[BUTTON_CODES[name]])
    win.nav.tick(t); state(0); win.nav.tick(t + 0.05); pump(10)
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    QApplication.setActiveWindow(w2)
pump()
before = QApplication.focusWidget()
press("dpad_down"); press("dpad_down")
after = QApplication.focusWidget()
check(after is not None and after is not before and w2.isAncestorOf(after), "D-pad down moves the focus inside the settings window")
w2.tabs.setCurrentIndex(0); w2.tabs._buttons[0].setFocus()
press("dpad_down")
check(w2.tabs.currentIndex() == 1, "in the category column down picks the next category")
press("dpad_right")
check(w2.tabs.page(1).isAncestorOf(QApplication.focusWidget()), "right goes into its page")
w2.wol_btn.buttons[w2.wol_btn.value()].setFocus()
was = w2.wol_btn.value()
press("dpad_right")
check(w2.wol_btn.value() != was, f"in a row of options right picks the next one: {was} -> {w2.wol_btn.value()}")
win.set_fullscreen(False); pump(100)

print("FAILED" if fails else "SETTINGS HINTS GUI OK")
sys.exit(1 if fails else 0)
