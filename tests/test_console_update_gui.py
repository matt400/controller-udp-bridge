"""Window: the Console layout with no pad offers what to do about it, and an update runs on a full-screen card - stages, the pad is
swallowed meanwhile, circle stops only the wait for the sender, and closes the card once the run has ended."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_qt, rx_qt_cpages as pages
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
sh.open_tabs(); sh.set_tab(pages.TABS.index("pad")); pump(100)

# ---------- the empty state ----------
sh.cat_list.sel = next(i for i, c in enumerate(sh.cats) if c.grid)
sh._show_cat(); sh.focus = "rows"; pump(100)
check(not sh.grid.slots and sh.grid.empty_action() == "bt", "no pad: the first row leads to Bluetooth")
sh.pad_input("dpad_down")
check(sh.grid.empty_action() == "diag", "down selects the diagnostics row")
sh.pad_input("dpad_down")
check(sh.grid.empty_action() == "diag", "the selection stops at the last row")
sh.pad_input("cross"); pump(60)
check(pages.TABS[sh.tab] == "diag", "cross on it opens the Diagnostics tab")
sh.set_tab(pages.TABS.index("pad")); sh.cat_list.sel = next(i for i, c in enumerate(sh.cats) if c.grid)
sh._show_cat(); sh.focus = "rows"; sh.grid.act_sel = 0
sh.grid.empty_clicked.emit("bt"); pump(60)
check(pages.TABS[sh.tab] == "bt", "a click on the Bluetooth row opens the Bluetooth tab")
sh.grid.grab()
sh.set_tab(pages.TABS.index("pad"))

# ---------- the update card ----------
check(not sh.upd_card.isVisible(), "no update: no card")
v = win.upd_view
v.begin(); v.pct = 60; pump(120)
check(sh.upd_card.isVisible(), "a running update raises the card")
tab = sh.tab
sh.pad_input("dpad_right"); sh.pad_input("cross")
check(sh.tab == tab and sh.upd_card.isVisible(), "the pad does nothing but circle meanwhile")
sh.pad_input("circle"); pump(40)
check(sh.upd_card.isVisible() and not win._upd_cancel, "circle at a stage that cannot be stopped does nothing")
v.pct = 92; v.left = 12; pump(100)
sh.pad_input("circle"); pump(40)
check(win._upd_cancel and v.left is None, "circle while waiting for the sender stops the wait")
sh.upd_card.grab()
v.finish("fail", False, False); pump(100)
check(sh.upd_card.isVisible() and v.failed, "a failed run keeps the card up")
sh.upd_card.grab()
sh.pad_input("circle"); pump(60)
check(not sh.upd_card.isVisible() and not v.active, "circle closes the finished card")
v.begin(); v.finish("ok", True, True, "aaa1111", "bbb2222"); pump(100)
sh.pad_input("circle"); pump(60)
check(sh.upd_card.isVisible(), "the card stays until the restart when new code is in")

# the flow itself: a pressed "Przerwij" ends the wait for the sender at once and says so
import rx_update, time
v.begin(); v.pct = 92; v.left = 9
win._upd_cancel = False; win._upd_sender = True; win._upd_wait_t0 = time.monotonic()
win._upd_commit = "old"; win._upd_left = None; win._upd_result = rx_update.Result(True, False, "ok")
win.update_ring.start()
win.cancel_update()
win._update_poll(); pump(40)
check(v.ended and not v.failed and ("w tle" in v.text or "background" in v.text), "the flow stops waiting and the outcome says the sender finishes by itself")
win.close_update()

import sys as _s
_s.exit(1 if fails else 0)
