"""UX rules of the window: Quit's double-click guard, what the pad draws while a part is edited, trigger percent, the report folder."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rxenv import *
from chk import check, fails

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

import rx_qt_arrows as arrows
import rx_qt_pad as QP
import rx_winapi
from rx_qt_widgets import ConfirmButton, icon_button

# a double click must not confirm a guarded action; a deliberate second click must
b = ConfirmButton("Quit", "Sure?", guard_ms=150)
hits: list[int] = []
b.confirmed.connect(lambda: hits.append(1))
b.click()
b.click()
check(not hits and b.property("armed"), "a second click inside the guard is ignored")
QTest.qWait(220)
b.click()
check(hits == [1], "a second click after the guard confirms")

check([QP.trigger_percent(v) for v in (0, 128, 198, 255)] == ["0%", "50%", "78%", "100%"], "trigger travel in percent")
check(icon_button("edit", "Edit - opens the editor").accessibleName() == "Edit", "an icon button has an accessible name")

pad = QP.PadView()
pad.set_profile({"buttons": {"cross": "circle", "circle": "cross", "l3": "r3"}, "sticks": {}, "tuning": {},
                 "triggers": {"r2": {"mode": "click", "pos": 5, "force": 6}}, "gyro": {}})
check(len(pad.shown_links()) == len(pad.links) > 1 and pad.shown_badges() == pad.badges, "without editing aids everything is drawn")
pad.set_editing_aids(True)
pad.set_selected("cross")
check(pad.shown_links() and all("cross" in arrows.involved(x) for x in pad.shown_links()), "editing a button: only its arrows")
check(pad.shown_badges() == [], "editing a button: no badges of other parts")
pad.set_selected("r2")
check(pad.shown_links() == () and len(pad.shown_badges()) == 1, "editing a trigger: only its badge")
pad.show_all.setChecked(True)
check(pad.shown_links() == pad.links, "show all changes brings the whole profile back")
pad.show_all.setChecked(False)
pad.set_selected(None)
check(pad.shown_links() == pad.links and pad.show_all.isHidden(), "nothing edited: everything, and no switch")

opened: list[str] = []
rx_winapi.open_as_user = opened.append
with tempfile.TemporaryDirectory() as d:
    rx_winapi.open_folder(d)
    check(opened == [os.path.abspath(d)], "a directory is handed to Explorer")
    f = Path(d) / "report.md"
    f.write_text("x")
    for bad in (str(f), str(Path(d) / "missing")):
        try:
            rx_winapi.open_folder(bad)
        except NotADirectoryError:
            continue
        check(False, f"{bad} must be refused")
    check(len(opened) == 1, "a file or a missing path never reaches Explorer")

# live numbers keep their width: tabular figures, and a minus as wide as the plus
from PySide6.QtGui import QFontMetricsF

import rx_qt_tokens as TK

TK.load_fonts()
fm = QFontMetricsF(TK.ui_font(20))
check(len({fm.horizontalAdvance(d * 4) for d in "0123456789"}) == 1, "all digits have one width in the UI font")
check(TK.signed(-0.25, 2) == "\u22120.25" and TK.signed(0.25, 2) == "+0.25", "signed readings use a real minus")

# the Console layout's Test screen shows the side column instead of the list of changes
import rx_qt

win = rx_qt.create_window(os.path.join(TMP, "ux.ini"))
win.show()
win.set_ui_mode("console", animate=False)
shell = win.cshell
shell.open_home("test")
QTest.qWait(120)
side = shell.test_side
check(not side.isHidden() and shell.changes.isHidden(), "Test: the side column replaces the changes")
shell.cal.measured[S.profile_key(win.ed.slot)] = {"left": 0.02, "right": 0.01}
side.refresh("L1 + R1")
check("L1 + R1" in side.exit.text() and side.scope.drift == {"left": 0.02, "right": 0.01}, "exit keys and the measured drift are shown")
shell.open_home("remap")
check(side.isHidden() and not shell.changes.isHidden(), "remap: the list of changes is back")
win.close()

sys.exit(1 if fails else 0)
