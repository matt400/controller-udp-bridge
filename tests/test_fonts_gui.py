"""Window: the bundled Roboto files exist, load into Qt once, and the UI font chain starts with Roboto."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtGui import QFontDatabase, QGuiApplication

import rx_qt_tokens as T
from chk import check, fails

app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
files = sorted(p.name for p in T.FONT_DIR.glob("Roboto-*.ttf"))
check(files == ["Roboto-Bold.ttf", "Roboto-Medium.ttf", "Roboto-Regular.ttf", "Roboto-SemiBold.ttf"], f"bundled weights: {files}")
check((T.FONT_DIR / "OFL.txt").is_file(), "the licence ships with the fonts")
check(T.load_fonts() == 4, "all four files register with Qt")
check(T.load_fonts() == 0, "a second call does nothing")
check("Roboto" in QFontDatabase.families(), "Roboto is a known family")
check(T.ui_font(12).families()[0] == "Roboto", "the UI font chain starts with Roboto")
sys.exit(1 if fails else 0)
