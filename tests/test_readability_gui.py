"""Window: readable text and a visible focus - the contrast of the tokens that carry text, the focus border on every kind of
control (also a main button), section headings as ordinary text, the option rows, the Console pad strip and the remap chip."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, TMP, feed, state
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

C.cfg["tray"] = False
import rx_qt
import rx_qt_arrows
import rx_qt_tokens as T
from chk import check, fails
from proto import T_IDENT
from rx_qt_style import px
from rx_qt_form import Row
from rx_qt_widgets import Combo, button, sentence

pump = lambda ms=40: QTest.qWait(ms)


def luminance(colour: str) -> float:
    """The WCAG relative luminance."""
    c = QColor(colour)
    r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (c.redF(), c.greenF(), c.blueF()))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """The WCAG contrast ratio."""
    lo, hi = sorted((luminance(a), luminance(b)))
    return (hi + 0.05) / (lo + 0.05)


# ---------- contrast: 4.5:1 for text ----------
for name in ("FG", "DIM", "BLUE_HI", "OK", "WARN", "BAD"):
    for back in ("BG", "CARD", "ROW"):
        ratio = contrast(getattr(T, name), getattr(T, back))
        check(ratio >= 4.5, f"{name} on {back}: {ratio:.2f}:1")
for fill in ("BLUE_FILL", "BLUE_FILL_HI", "BAD_FILL", "BAD_FILL_HI"):
    check(contrast(T.WHITE, getattr(T, fill)) >= 4.5, f"white text on {fill}: {contrast(T.WHITE, getattr(T, fill)):.2f}:1")

feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a")
state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720)
win.show()
pump(150)

# ---------- the focus shows on every kind of control, without moving its content ----------
host = QWidget()
lay = QVBoxLayout(host)
plain, main, small, armed, line, combo = (button("Anuluj"), button("Zapisz", primary=True), button("Mały", small=True),
                                          button("Na pewno?", primary=True), QLineEdit("abc"), Combo([("a", "A"), ("b", "B")]))
armed.setProperty("armed", True)
for w in (plain, main, small, armed, line, combo):
    row = QHBoxLayout()
    row.addWidget(w)
    row.addStretch(1)
    lay.addLayout(row)
host.show()
host.activateWindow()
pump(80)
for name, w in (("a button", plain), ("the main button", main), ("a small button", small), ("an armed button", armed),
                ("a text field", line), ("a list", combo)):
    size = w.sizeHint()
    w.setFocus(Qt.FocusReason.TabFocusReason)
    pump(20)
    img = w.grab().toImage()
    edge = [img.pixelColor(img.width() // 2, y) for y in (0, 1)]
    check(w.hasFocus() and all(c == QColor(T.WHITE) for c in edge), f"{name} with the focus has a 2 px white border")
    check(w.sizeHint() == size, f"{name} keeps its size when the focus arrives")

# ---------- section headings ----------
check(sentence("SIEĆ I SERWER DSU") == "Sieć i serwer DSU" and sentence("WAKE-ON-LAN") == "Wake-on-LAN", "headings keep abbreviations")
check(sentence(sentence("TELEWIZOR I DŹWIĘK (TV)")) == "Telewizor i dźwięk (TV)", "a heading already turned stays the same")

# ---------- an option row: beside each other, or stacked when the row is narrow ----------
pick = Combo([("x", "Console (duże elementy, sterowanie padem)")])
opt = Row("Przy włączeniu trybu konsoli", "Co zobaczysz na ekranie.", pick)
opt.resize(600, opt.heightForWidth(600))
opt.show()
pump()
check(pick.geometry().right() > 560 and pick.width() == pick.sizeHint().width(), "a wide row: the control at the right end, at its own width")
narrow = pick.sizeHint().width() + 60
opt.resize(narrow, opt.heightForWidth(narrow))
pump()
check(pick.geometry().left() < 20 and pick.geometry().right() < narrow and pick.geometry().bottom() < opt.height(),
      "a narrow row: the control under the caption, inside the row")

# ---------- the Console pad strip ----------
strip = win.cshell.strip
check(strip.console and strip.height() == px(T.CONSOLE.pad_strip), "the Console strip has its own height")
check(all(t.console for t in strip.tiles) and not any(t.console for t in win.strip.tiles), "only its tiles use the large type")


# ---------- the chip of a remap covers its moving dots ----------
def chip_image(moving: bool) -> QImage:
    """The middle of an arrow with its chip, with or without the dots painted before it."""
    img = QImage(1000, 700, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(T.ROW))
    p = QPainter(img)
    arrow = rx_qt_arrows.Arrow(QPointF(300, 300), QPointF(700, 300), T.CYAN, True, label="L3 ⇄ R3")
    arrow.draw_still(p, 1.0)
    if moving:
        arrow.draw_moving(p, 0.3, 0.0, 1.0)
    arrow.draw_chip(p, 1.0)
    p.end()
    mid = arrow.path.pointAtPercent(0.5)
    return img.copy(round(mid.x()) - 40, round(mid.y()) - 12, 80, 24)


check(chip_image(True) == chip_image(False), "no dot of the arrow runs over its label")

print("FAILED" if fails else "READABILITY GUI OK")
sys.exit(1 if fails else 0)
