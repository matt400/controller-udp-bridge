"""Window: the event log rows - source tags, the count, the empty state and its filter hint, trimming to the line limit."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

C.cfg["tray"] = False

import rx_events as ev
import rx_settings
from chk import ok
from rx_qt_log import LogPanel, source

ev.clear()
check = {
    "Pad 2 połączony": ("pad", "Pad 2"),
    "HIDMaestro: nie udało się utworzyć pada 3": ("pad", "Pad 3"),
    "Tryb konsoli włączony": ("system", "System"),
}
for text, want in check.items():
    got = source(ev.Event(0, 0.0, "info", text))
    assert got == want, (text, got)
assert source(ev.Event(0, 0.0, "info", "Pad 1 połączony", sender=True))[0] == "sender", "a sender event is the sender's"
ok("log: the source tag is the sender, the pad named in the text, or the system")

app = QApplication.instance() or QApplication([])
panel = LogPanel()
panel.resize(900, 220)
panel.show()
QTest.qWait(50)
assert panel.view.log_model.rowCount() == 0 and not panel.count.isVisible(), "an empty log has no rows and no count"
assert panel.view.empty_hint == "", "nothing hidden: no filter hint"
ev.info("Pad 1 połączony")
panel.tick()
assert panel.view.log_model.rowCount() == 1 and panel.count.isVisible(), "a new entry is a row and shows the count"
panel.level.changed.emit("error")
QTest.qWait(20)
assert rx_settings.cur.log.level == "error" and panel.view.log_model.rowCount() == 0, "the error filter hides the info entry"
assert panel.view.empty_hint, "the empty view says the filter hides entries"
panel.level.changed.emit("info")
ok("log: the count and the empty state follow the filter")

panel.limit.setValue(50)
QTest.qWait(20)
for k in range(70):
    ev.info(f"wpis {k}")
panel.tick()
rows = panel.view.log_model.rows
assert len(rows) == 50 and rows[-1].text == "wpis 69", (len(rows), rows[-1].text)
ok("log: a burst over the limit keeps only the newest rows")

# a save that fails: the controls go back to the settings in force
real_save = rx_settings.save


def refuse(*_a: object, **_k: object) -> None:
    """A folder that cannot be written."""
    raise OSError("read-only")


rx_settings.save = refuse
panel.limit.setValue(300)
panel.sender_btn.setChecked(not rx_settings.cur.log.sender)
QTest.qWait(20)
assert rx_settings.cur.log.max_lines == 50 and panel.limit.value() == 50, (rx_settings.cur.log, panel.limit.value())
assert panel.sender_btn.isChecked() == rx_settings.cur.log.sender
rx_settings.save = real_save
ok("log: refused settings do not stay in the toolbar")
