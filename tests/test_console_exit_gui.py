"""Window: the Console layout can always be left - the System tab's row, PS + Options held 1.5 s - and the TV console mode has its own
row to switch it off, shown only while it is on."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_qt, rx_qt_cpages as pages
from proto import T_IDENT
from chk import check
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); win.activateWindow(); pump(150)
off = "Wyłącz tryb konsoli (TV)"
texts = lambda: [r.text for r in pages._system_rows(win)]
check(off not in texts(), "no TV row while the console mode is off")
rx_console.ctl.on = True
check(texts()[0] == off, "the TV row comes first while the console mode is on")
n = rx_console.ctl._jobs.qsize()
rx_console.ctl.switch_off("test")
check(rx_console.ctl._jobs.qsize() == n + 1, "switching off is queued on the worker, not run on the GUI thread")
rx_console.ctl.on = False

for attempt in range(2):                 # the shortcut works again after another visit to the Console layout and a tab
    win.set_ui_mode("console"); win.activateWindow(); pump(200)
    win.cshell.open_tabs(); win.cshell.set_tab(pages.TABS.index("settings")); pump(100)
    win.nav.back.reset(); win.nav._pressed = lambda: frozenset({"ps", "options"})
    for t in (0.0, 0.6, 1.2, 1.7):
        win.nav.tick(100.0 + t)
    check(win.ui_mode == "pc", f"PS + Options held leaves the Console layout (round {attempt})")
