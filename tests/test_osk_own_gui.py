"""On-screen keyboard in the receiver's own window: fields from Qt (never UI Automation), armed by the mouse or by cross,
a pad the keyboard holds does not navigate, and the Console layout's text rows type through an editor over the row."""
import os, sys, threading, types
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

C.cfg["tray"] = False
import rx_console, rx_osk, rx_osk_focus as OF, rx_osk_layout, rx_osk_rules as RULES, rx_qt_osk, rx_qt_osk_own, rx_qt_tv
from chk import check
pump = lambda ms=40: QTest.qWait(ms)
app = QApplication.instance() or QApplication([])

# ---------- logical -> physical rectangles (the inverse of to_logical) ----------
screen = ((1920, 0, 1280, 720), 2.0)                     # a 200 % TV right of the monitor: origin physical, size logical
phys = rx_osk_layout.to_physical((2020, 100, 2120, 130), screen)
check(phys == (2120, 200, 2320, 260), f"logical -> physical on a scaled screen: {phys}")
check(rx_osk_layout.to_logical(phys, [screen]) == ((2020, 100, 2120, 130), 0), "and back with to_logical")

# ---------- which widgets are text boxes ----------
root = QWidget()
lay = QVBoxLayout(root)
line, pwd, ro, button, lines = QLineEdit("abc"), QLineEdit("secret"), QLineEdit("fixed"), QPushButton("ok"), QPlainTextEdit("a\nb")
pwd.setEchoMode(QLineEdit.EchoMode.Password)
ro.setReadOnly(True)
for w in (line, pwd, ro, button, lines):
    lay.addWidget(w)
root.show()
root.activateWindow()
QTest.qWaitForWindowActive(root)
TF = rx_qt_osk_own.text_field
check(TF(line) is line and TF(pwd) is pwd and TF(lines) is lines, "a line box, a password box and a list are text boxes")
check(TF(lines.viewport()) is lines, "a list's viewport counts as the list (a click lands there)")
check(TF(ro) is None and TF(button) is None and TF(None) is None, "read-only boxes and buttons are not")
line.setEnabled(False)
check(TF(line) is None, "nor a disabled box")
line.setEnabled(True)

# ---------- armed by the mouse, not by the D-pad's Tab-like focus ----------
wake = threading.Event()
own = rx_qt_osk_own.OwnFocus(4242, wake)
rx_qt_osk_own.own = own
line.setFocus(Qt.FocusReason.TabFocusReason); pump()
check(own.info is None and not wake.is_set(), "a box reached by the D-pad / Tab: no keyboard yet")
check(rx_qt_osk_own.arm(line) and own.info is not None and wake.is_set(), "cross on it arms it and wakes the focus thread")
info = own.info
check(info.pid == 4242 and info.control_type == RULES.EDIT and not info.password, "an Edit of this process")
check(RULES.verdict(info, 0)[0], "the text field rule accepts it")
check(RULES.valid_rect(info.rect), f"with a real rectangle: {info.rect}")
first = info.key
check(rx_qt_osk_own.arm(line) and own.info.key != first, "arming again is a new field for the tracker (reopens after circle)")
button.setFocus(Qt.FocusReason.TabFocusReason); pump()
check(own.info is None, "the focus moving to a button disarms it")
check(not rx_qt_osk_own.arm(ro) and not rx_qt_osk_own.arm(line), "a read-only box or a box without the focus cannot be armed")
QTest.mouseClick(pwd, Qt.MouseButton.LeftButton, pos=QPoint(5, 5)); pump()
check(own.info is not None and own.info.password, "a click into a box arms it at once (a password box marked as one)")
key = own.info.key
QTest.mouseClick(pwd, Qt.MouseButton.LeftButton, pos=QPoint(8, 5)); pump()
check(own.info is not None and own.info.key != key, "a click into the box that already has the focus arms it again")
QTest.mouseClick(lines.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(5, 5)); pump()
check(own.info is not None and own.field is lines, "a click into a list arms the list")

# ---------- the focus thread: the own window is read from Qt, never through UIA ----------
class Reader:
    reads = 0
    def read(self, names):
        Reader.reads += 1
        return None
    def close(self):
        pass

watch = OF.FocusWatch(Reader, is_active=lambda: True, own_foreground=lambda: True)
watch.step(0.0)
check(not watch.tracker.visible, "no own-field source: the own window shows nothing (as before)")
rx_qt_osk_own.install(4242, watch)
check(watch.own_focus == rx_qt_osk_own.own.current, "install gives the focus thread its source of own fields")
QTest.mouseClick(line, Qt.MouseButton.LeftButton, pos=QPoint(5, 5)); pump()
watch.step(1.0); watch.step(1.0 + RULES.SHOW_DELAY_S + 0.01)
check(watch.tracker.visible and Reader.reads == 0, "an armed own field shows the keyboard; UI Automation never read")
button.setFocus(Qt.FocusReason.TabFocusReason); pump()
for t in (2.0, 2.5):
    watch.step(t)
check(not watch.tracker.visible, "leaving the field hides it after the delay")

# ---------- the pad nav: cross arms a text box, a pad the keyboard holds does not navigate ----------
from rx_buttons import BIT, BUTTON_CODES
CROSS = BIT[BUTTON_CODES["cross"]]
nav = rx_qt_tv.PadNav(types.SimpleNamespace(view="out", listening=False, ui_mode="pc"))
S.alive[0] = True
state(0, mask=CROSS)
check("cross" in nav._pressed(), "a free pad navigates")
S.set_osk(0, True, 1e12)
check(not nav._pressed(), "a pad the on-screen keyboard holds does not")
S.set_osk(0, False)
state(0)
line.setFocus(Qt.FocusReason.TabFocusReason); pump()
check(rx_qt_osk_own.own.info is None, "the D-pad put the focus on a box: no keyboard")
rx_qt_tv.PadNav._activate(line)
check(rx_qt_osk_own.own.field is line and rx_qt_osk_own.own.info is not None, "cross on it opens the keyboard")
root.close()

# ---------- the Console layout: a text row types through an editor over it ----------
import rx_qt, rx_qt_cdlg, rx_qt_cpages as pages
from proto import T_IDENT
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.activateWindow(); QTest.qWaitForWindowActive(win)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
sh.open_tabs(); sh.set_tab(pages.TABS.index("settings")); pump(150)
dlg = rx_qt_cdlg.model(win)
sh.cat_list.sel = [icon for icon, _name in pages.SETTINGS_PAGES].index("net")
dlg.net_fold.setProperty("cskip", False)           # the one-line boxes are folded, and left out on the TV: shown for this test
dlg.net_fold.set_open(True)
sh.focus = "rows"
sh._show_cat(); pump()
rl = sh.row_list


def open_text_row():
    """Select the first text row and press cross on it; returns (the row, the editor)."""
    rl.sel = next(i for i, r in enumerate(rl.rows) if r.kind == "text")
    row = rl.current()
    sh.pad_input("cross"); pump()
    return row, sh.text_edit.editor


row, ed = open_text_row()
src = row.field
check(ed is not None and ed.isVisible() and ed.hasFocus() and ed.text() == src.text(), "cross opens an editor over the row with its text")
check(rl.row_rect(rl.sel).toRect() == ed.geometry(), "the editor covers the row")
check(rx_qt_osk_own.own.field is ed and rx_qt_osk_own.own.info is not None, "and arms the on-screen keyboard for it")
check(sh._tab_hints({k: k for k in ("cross", "circle", "l1", "r1", "l2", "r2", "square")})[0] == ("cross", "Klawiatura"),
      "the footer says what cross and circle do while typing")
old = src.text()
ed.setText("")
QTest.keyClicks(ed, "127.0.0.9")
QTest.keyClick(ed, Qt.Key.Key_Return); pump()
check(src.text() == "127.0.0.9" and rx_qt_cdlg.dirty(win), f"Enter keeps the text in the settings box, unsaved: {src.text()!r}")
check(not sh.text_edit.is_open and sh.hasFocus(), "the editor closed, the layout has the keyboard focus back")
check(rl.current().value == "127.0.0.9", "the row shows the new text")

_, ed = open_text_row()
QTest.keyClicks(ed, "zz")
QTest.keyClick(ed, Qt.Key.Key_Escape); pump()
check(src.text() == "127.0.0.9" and not sh.text_edit.is_open, "Escape drops the change")

_, ed = open_text_row()
QTest.keyClicks(ed, "1")
sh.pad_input("circle"); pump()
check(src.text() == "127.0.0.91" and not sh.text_edit.is_open and pages.TABS[sh.tab] == "settings",
      "circle on the pad (keyboard closed) ends the editing with the text kept, and goes no further back")

_, ed = open_text_row()
sh.pad_input("cross"); pump()
check(sh.text_edit.is_open, "cross while typing only opens the keyboard again")
sh.pad_input("circle"); pump()

kb_win = rx_qt_osk.KeyboardWindow(rx_osk.Keyboard(generation=lambda: 1, heartbeat=lambda: 1e12, dismiss=lambda: None))
rx_qt_osk.window = kb_win
_, ed = open_text_row()
QTest.keyClicks(ed, "2")
kb_win.closed.emit(); pump()
check(sh.text_edit.is_open, "a keyboard that never showed for the editor does not end it")
kb_win.opened.emit(); kb_win.closed.emit(); pump()
check(src.text() == "127.0.0.912" and not sh.text_edit.is_open, "circle on the pad's keyboard (it closes) ends the editing, text kept")
kb_win.opened.emit(); kb_win.closed.emit(); pump()
check(src.text() == "127.0.0.912", "a closed editor no longer follows the keyboard")

src.setEnabled(False)
sh._show_cat(); pump()
rl.sel = next(i for i, r in enumerate(rl.rows) if r.kind == "text" and r.field is src)
sh.pad_input("cross"); pump()
check(not sh.text_edit.is_open, "a disabled box opens no editor")
src.setText(old)
print("OSK OWN GUI OK")
