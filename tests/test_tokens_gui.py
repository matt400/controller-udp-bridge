"""Design tokens: the two modes, scaling, the font chain, and a stylesheet built from them."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, sys.argv[1])
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import rx_qt_style
import rx_qt_tokens as T
from chk import check, fails

check(T.metrics(False) == T.PC and T.metrics(True) == T.CONSOLE, "scale 1 gives the reference sizes")
big = T.metrics(True, 1.5)
check(big.row == round(T.CONSOLE.row * 1.5) and big.footer == round(T.CONSOLE.footer * 1.5), "a scale applies to every size")
check(T.CONSOLE.text > T.PC.text and T.CONSOLE.row > T.PC.row and T.CONSOLE.focus_ring > T.PC.focus_ring,
      "Console is read from further away: bigger text, rows and focus ring")

font = T.ui_font(14.4)
check(font.families() == list(T.FONTS) and font.pixelSize() == 14, "painting uses the same family chain as the stylesheet")

css = rx_qt_style.qss(1.0)
check(T.CSS_FONTS in css and T.BG in css and T.SELECTED in css, "the stylesheet comes from the tokens")
check(f"border-radius: {round(T.PC.r_panel * 2)}px" in rx_qt_style.qss(2.0), "radii follow the scale")

sys.exit(1 if fails else 0)
