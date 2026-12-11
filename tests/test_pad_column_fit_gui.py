"""Window: eight pad cards scroll in the left column instead of making the window taller than the screen."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, H, M, S, TMP, rx_master, rx_testmode, store
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
C.NUM_PADS = 8                                  # rxenv builds two slots: rebuild the per-slot lists for eight
S.init(store)
M.init(8)
H.init(8)
rx_master.init(8)
rx_testmode.init(8)

import rx_audio
import rx_console
import rx_diag
import rx_qt
from chk import ok
from rx_console import Console, ConsoleConfig
from rx_qt_style import px

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
rx_diag.init(8)


def pump(ms: int = 60) -> None:
    QTest.qWait(ms)


win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720)
win.show()
for i in range(8):
    S.alive[i] = True
win.update_pad_column()
pump(150)
assert all(c.isVisible() for c in win.cards), "eight connected pads have eight cards"
assert win.height() == 720 and win.minimumSizeHint().height() <= 720, f"the window stays on the screen ({win.height()} px)"
bar = win.pads_scroll.verticalScrollBar()
assert bar.maximum() > 0, "the cards scroll"
ok("eight pads: the column scrolls, the window keeps its height")

win.select_pad(7)
pump()
assert not win.cards[7].visibleRegion().isEmpty(), "selecting a pad scrolls its card into view"
assert win.pads_scroll.viewport().width() == px(rx_qt.LEFT_W), "the scroll bar does not take width from the cards"
assert win.cards[0].width() == px(rx_qt.LEFT_W), "a card keeps its full width"
ok("the selected card is in view and not clipped")
