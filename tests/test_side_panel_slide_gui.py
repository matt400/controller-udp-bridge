"""Window: a side panel whose opening slide is cut short (closed or disabled mid-slide) keeps its content in place, not shifted right."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, TMP, state  # noqa: F401
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

import rx_qt_home
from chk import check, ok

app = QApplication.instance() or QApplication([])
panel = rx_qt_home.SidePanel(lambda: True)
panel.stack.addWidget(QWidget())
host = QWidget()
panel.setParent(host)
host.resize(900, 600)
host.show()


def left_margin() -> int:
    return panel.lay.contentsMargins().left()


panel.show_page(0, 400, "t")
QTest.qWait(60)
check(left_margin() > 0, "the opening slide runs with the content shifted")
panel.close_panel()
check(left_margin() == 0, "closing in the middle of the slide puts the content back")

panel.show_page(0, 400, "t")
QTest.qWait(60)
panel.setEnabled(False)
check(left_margin() == 0, "disabling in the middle of the slide puts the content back")
panel.setEnabled(True)

panel.show_page(0, 400, "t")
QTest.qWait(rx_qt_home.SLIDE_MS + 150)
check(left_margin() == 0, "a finished slide ends in place")
ok("side panel: a slide cut short leaves no left margin")
