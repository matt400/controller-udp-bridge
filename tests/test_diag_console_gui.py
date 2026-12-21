"""Window: the Diagnostics tab of the Console layout lists every metric with a chart of the last minute (a chart row + its gap row),
the chart is drawn by the same code as the PC layout's tiles, and a new sample changes what is drawn."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_console, rx_diag, rx_qt, rx_qt_cpages as pages
from proto import T_IDENT
from chk import check
pump = lambda ms=40: QTest.qWait(ms)

s = rx_diag.Series()
check(s.p95() is None, "p95 of an empty series is None")
for v in range(100):
    s.add(float(v))
s.add(None)
check(s.p95() == 94.0, "p95 skips gaps and takes the 95th percentile (nearest rank: the 95th of 100 values)")
s.clear()
for v in [1.0] * 19 + [500.0]:
    s.add(v)
check(s.p95() == 1.0, "one spike in 20 samples does not move the p95")

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
for i in range(40):
    rx_diag.net.rtt.add(2.0 + (i % 5)); rx_diag.net.jitter.add(0.5); rx_diag.net.loss.add(0.0); rx_diag.net.pps.add(250.0)
win.set_ui_mode("console"); pump(200)
sh = win.cshell
sh.open_tabs(); sh.set_tab(pages.TABS.index("diag")); pump(150)
rows = sh.row_list.rows
kinds = [r.kind for r in rows]
check(kinds.count("chart") == 4, f"four charts on the network category: {kinds}")
check(all(kinds[i + 1] == "gap" for i, k in enumerate(kinds) if k == "chart"), "every chart row is followed by its gap row")
check(all(not r.focusable() for r in rows if r.kind in ("chart", "gap")), "charts are not selectable")
sig = [r.sig() for r in rows]
rx_diag.net.rtt.add(9.0)
check([r.sig() for r in pages._diag_net()] != sig, "a new sample changes the signature, so the list repaints")
img = sh.row_list.grab().toImage()
check(len({img.pixel(x, y) for x in range(0, img.width(), 7) for y in range(0, img.height(), 5)}) > 6, "the list paints charts (more than flat colours)")
