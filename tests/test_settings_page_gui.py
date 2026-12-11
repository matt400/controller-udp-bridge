"""Window: the settings as a page of the main window - the column flow (one to three columns by width, order kept), open /
toggle / cancel with the gear icon, the dialog form in full screen, and the switches that replaced the check boxes."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QLabel

C.cfg["tray"] = False
import rx_qt
from proto import T_IDENT
from rx_qt_console_util import Columns, MAX_COLUMNS
from rx_qt_widgets import Switch, ToggleRow
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)

# ---------- the column flow ----------
items = [QLabel(f"section {i}") for i in range(7)]
cols = Columns(items)
cols.resize(1200, 400); cols.show(); pump()
check(1 <= len(cols._cols) <= MAX_COLUMNS, f"columns within 1..{MAX_COLUMNS} ({len(cols._cols)})")
placed = [cols._cols[k].itemAt(j).widget() for k in range(len(cols._cols)) for j in range(cols._cols[k].count() - 1)
          if cols._cols[k].itemAt(j).widget() is not None]
check(sorted(id(w) for w in placed) == sorted(id(w) for w in items), "every section sits in exactly one column")
cols.resize(300, 400); pump()
check(len(cols._cols) == 1, f"a narrow width gives one column ({len(cols._cols)})")
cols.resize(1200, 400); pump()
check(len(cols._cols) >= 2, f"a wide width gives more ({len(cols._cols)})")

# ---------- the page in the main window ----------
check(win.settings_dlg is None, "settings are created on first use")
win.settings_btn.click(); pump(100)
dlg = win.settings_dlg
check(dlg is not None and dlg.embedded and win.main_stack.currentWidget() is dlg and win.settings_btn.isChecked(),
      "the gear icon shows the settings as a page of the window")
check(win.window() is dlg.window() and dlg.owner() is win, "the page's owner is the main window")
win.settings_btn.click(); pump(100)
check(win.main_stack.currentIndex() == 0 and not win.settings_btn.isChecked(), "a second click goes back to the pad view")
win.open_settings(); pump(); dlg.cancel_btn.click(); pump()
check(win.main_stack.currentIndex() == 0 and not win.settings_btn.isChecked(), "Cancel goes back to the pad view")
win.open_settings(); pump(); win.show_diag(True); pump()
check(not win.settings_btn.isChecked(), "Diagnostics takes over from the settings page")
win.show_diag(False); pump()

# ---------- switches, not check boxes ----------
win.open_settings(); pump()
check(all(isinstance(c, Switch) for c in dlg.findChildren(QCheckBox)),
      "every check box left in the settings is drawn as a switch")
check(isinstance(dlg.minimize, ToggleRow) and dlg.minimize.text(), "a setting switch is a row with a caption")
before = dlg.minimize.isChecked(); dlg.minimize.toggle()
check(dlg.minimize.isChecked() != before, "toggle() flips the switch")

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
