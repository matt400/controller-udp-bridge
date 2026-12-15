"""Window: eight pad tiles share the strip (and scroll in a narrow window) instead of making the window taller than the screen."""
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
import rx_qt_tokens as T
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
tiles = [t for t in win.strip.tiles if t.isVisible()]
assert len(tiles) == 8, "eight connected pads have eight tiles"
assert win.height() == 720 and win.minimumSizeHint().height() <= 720, f"the window stays on the screen ({win.height()} px)"
assert win.strip.height() == px(T.PC.pad_strip), "the strip does not grow with the number of pads"
ok("eight pads: one strip row, the window keeps its height")

win.resize(800, 720)
pump(150)
win.select_pad(7)
pump()
assert tiles[7].geometry().right() <= win.strip.width() + 1 and tiles[7].geometry().left() >= 0, "selecting a pad scrolls its tile into view"
ok("the selected tile is in view and not clipped")
