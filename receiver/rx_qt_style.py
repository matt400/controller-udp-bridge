"""Receiver: the window theme (dark, with a PlayStation-blue accent): scaled QSS and the Qt palette from the tokens (rx_qt_tokens).

Scale: TV mode (full screen) enlarges fonts, spacing and fixed widths (MainWindow.apply_scale) - a window
readable from the couch. The QSS is generated for a given scale (qss(scale)); px(n) converts dimensions used in the window code.
"""
from typing import Any

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget

import rx_qt_tokens as T

# the window's names for the tokens: BORDER = the card border, LINE = a stronger edge (scroll bar, slider groove), TRACK = a control
BG, CARD, CARD_HI, BORDER, TRACK, LINE = T.BG, T.CARD, T.ROW, T.LINE, T.ROW, T.TRACK_OFF
FG, DIM, MUTED = T.FG, T.DIM, T.MUTED
OK, WARN, BAD, CHARGE, ACCENT, ACCENT_HI = T.OK, T.WARN, T.BAD, T.CHARGE, T.BLUE, T.BLUE_HI
ARMED = T.BAD_FILL     # background of the "are you sure?" button
LEVEL = {"ok": OK, "warn": WARN, "bad": BAD, "charge": CHARGE}     # level from rx_status -> colour
# latency segments (pad card, rx_latency): Bluetooth, phone, network, PC
SEGMENT = {"bt": T.VIOLET, "phone": T.TEAL, "net": ACCENT, "pc": OK}
TV_SCALE = 1.35
PANEL_GLASS_ALPHA = 0.86     # opacity of the side panel lying over the pad stage: the pad shows through

scale = 1.0
_palette = False      # dark palette already set (once - a scale change only swaps the QSS)


def px(n: float) -> int:
    """A dimension in pixels at the current scale (TV mode)."""
    return round(n * scale)


def _tint(colour: str, alpha: float) -> str:
    """A token colour as a QSS rgba() with the given opacity."""
    c = QColor(colour)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {round(alpha * 255)})"


# controls with a 1 px border -> their padding (vertical, left, right): the 2 px focus border takes its extra pixel from it,
# so the text does not move when the focus arrives. Later entries are more specific; each repeats the padding of its base rule.
_FOCUS_PADDING = (
    ("QPushButton:focus", 6, 14, 14),
    ('QPushButton[small="true"]:focus', 3, 10, 10),
    ('QPushButton[nav="true"]:focus', 9, 12, 12),
    ('QPushButton[iconic="true"]:focus', 5, 5, 5),
    ('QPushButton[iconic="true"][mini="true"]:focus', 2, 2, 2),
    ('QPushButton[iconic="true"][armed="true"]:focus', 5, 10, 10),
    ('QPushButton[iconic="true"][armed="true"][compact="true"]:focus', 5, 5, 5),
    ("QLineEdit:focus, QPlainTextEdit:focus, QFrame#row QLineEdit:focus, QFrame#row QPlainTextEdit:focus", 6, 10, 10),
    ("QComboBox:focus, QFrame#row QComboBox:focus", 6, 10, 4),
)


def _focus_qss(k: float) -> str:
    """The one look of the keyboard / pad focus: a 2 px white border on every control.

    Goes last in the sheet: a rule of equal weight that came later (a main button's own border colour) would hide it.
    """
    ring = f"2px solid {T.WHITE}"
    rules = [f"{sel} {{ border: {ring}; padding: {round(v * k) - 1}px {round(r * k) - 1}px {round(v * k) - 1}px {round(left * k) - 1}px; }}"
             for sel, v, left, r in _FOCUS_PADDING]
    rules += [f'QPushButton[primary="true"][armed="true"]:focus, QPushButton[armed="true"]:focus {{ border-color: {T.WHITE}; }}',
              f'QPushButton[seg="true"]:focus {{ border: {ring}; padding: {round(3 * k)}px {round(10 * k)}px; }}',
              f'QFrame#segment[compact="true"] QPushButton[seg="true"]:focus {{ padding: {round(k)}px {round(8 * k)}px; }}',
              f"QLabel#modebadge:focus, QCheckBox::indicator:focus {{ border: {ring}; }}",
              f"QScrollArea#keys:focus, QListView#log:focus {{ border-color: {T.WHITE}; }}",
              f"QPushButton#fold:focus {{ border: none; color: {T.WHITE}; text-decoration: underline; padding: {round(4 * k)}px 0; }}",
              f"QToolButton:focus {{ border: 1px solid {T.WHITE}; border-radius: {round(6 * k)}px; }}",
              f"QSlider::handle:horizontal:focus {{ border-color: {T.WHITE}; background: {ACCENT}; }}"]
    return "\n".join(rules) + "\n"


def _form_qss(k: float) -> str:
    """The settings page (everything inside ``#form``): bigger type and 44 px controls, one card per section."""
    def p(n: float) -> str:
        return f"{round(n * k)}px"
    ring = f"2px solid {T.WHITE}"
    return f"""
#form QLabel, #form QPushButton, #form QComboBox, #form QLineEdit, #form QPlainTextEdit {{ font-size: {p(15)}; color: {FG}; }}
#form QLabel[role="h1"] {{ font-size: {p(28)}; font-weight: 700; }}
#form QLabel[role="h2"] {{ font-size: {p(18)}; font-weight: 600; letter-spacing: 0px; }}
#form QLabel[role="h3"] {{ font-size: {p(16)}; font-weight: 600; }}
#form QLabel[role="name"] {{ font-weight: 500; }}
#form QLabel[role="lead"] {{ color: {T.SOFT}; }}
#form QLabel[role="desc"], #form QLabel[role="dim"] {{ font-size: {p(14)}; color: {T.SOFT}; }}
#form QLabel[role="desc"][level="warn"], #form QLabel[role="lead"][level="warn"] {{ color: {WARN}; }}
#form QLabel[role="desc"][level="bad"], #form QLabel[role="lead"][level="bad"], #form QLabel[role="save"][level="bad"] {{ color: {BAD}; }}
#form QLabel[role="navgroup"] {{ font-size: {p(14)}; font-weight: 500; color: {T.SOFT}; }}
#form QLabel[role="save"] {{ color: {T.LIGHT}; }}
#form QLabel[role="save"][level="warn"] {{ color: {WARN}; }}
#form QLabel[role="value"] {{ font-weight: 500; }}
#form QLabel:disabled {{ color: {MUTED}; }}
#formnav {{ background: {CARD}; border: none; border-right: 1px solid {BORDER}; }}
#formfoot {{ background: {BG}; border: none; border-top: 1px solid {BORDER}; }}
QFrame#formcard {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {p(14)}; }}
#form QPushButton {{ min-height: {p(42)}; padding: 0 {p(16)}; border: 1px solid {T.EDGE}; border-radius: {p(10)}; background: {TRACK};
                     font-weight: 500; }}
#form QPushButton:hover:!disabled {{ border-color: {ACCENT_HI}; }}
#form QPushButton:disabled {{ color: {MUTED}; border-color: {BORDER}; }}
#form QPushButton[primary="true"] {{ background: {T.BLUE_FILL}; border-color: {T.BLUE_FILL}; color: {T.WHITE}; font-weight: 600;
                                     padding: 0 {p(22)}; }}
#form QPushButton[primary="true"]:hover {{ background: {T.BLUE_FILL_HI}; }}
#form QPushButton[primary="true"]:disabled {{ background: {TRACK}; color: {MUTED}; border-color: {BORDER}; }}
#form QPushButton[armed="true"] {{ background: {ARMED}; border-color: {ARMED}; color: {T.WHITE}; }}
#form QPushButton[quiet="true"] {{ border-color: {TRACK}; padding: 0 {p(14)}; }}
#form QPushButton[link="true"] {{ min-height: 0; padding: 0; border: none; background: none; color: {T.BLUE_TEXT}; font-weight: 400;
                                  text-decoration: underline; text-align: left; }}
#form QPushButton[stepper="true"] {{ min-height: {p(42)}; padding: 0; background: {BG}; border-radius: {p(8)}; font-weight: 400; }}
#form QPushButton[tile="true"] {{ min-height: 0; padding: 0; border-color: {BORDER}; }}
#form QPushButton[tile="true"]:hover:!checked {{ border-color: {T.EDGE}; }}
#form QPushButton[tile="true"]:checked {{ background: {T.SELECTED}; border-color: {ACCENT_HI}; }}
#form QPushButton[tile="true"][on="card"]:!checked {{ background: {CARD}; }}
#form QPushButton[fold="true"] {{ min-height: {p(50)}; padding: 0; border-color: {BORDER}; border-radius: {p(14)};
                                  background: transparent; }}
#form QPushButton[nav="true"] {{ min-height: {p(42)}; padding: 0 {p(11)}; border: 1px solid transparent; background: transparent;
                                 color: {T.LIGHT}; font-weight: 400; }}
#form QPushButton[nav="true"]:hover:!checked {{ background: {TRACK}; }}
#form QPushButton[nav="true"]:checked {{ background: {T.SELECTED}; border-color: {T.SELECTED}; color: {T.WHITE}; font-weight: 600; }}
#form QFrame#choice {{ background: {BG}; border: none; border-radius: {p(10)}; }}
#form QFrame#choice[on="page"] {{ background: {CARD}; }}
#form QPushButton[seg="true"] {{ min-height: {p(42)}; padding: 0; border: 1px solid transparent; border-radius: {p(8)};
                                 background: transparent; color: {FG}; font-weight: 400; }}
#form QPushButton[seg="true"]:hover:!checked {{ background: {TRACK}; }}
#form QPushButton[seg="true"]:checked {{ background: {T.BLUE_FILL}; border-color: {T.BLUE_FILL}; color: {T.WHITE}; font-weight: 400; }}
#form QPushButton[seg="true"]:checked:disabled {{ background: {T.TRACK_OFF}; border-color: {T.TRACK_OFF}; color: {DIM}; }}
#form QComboBox, #form QLineEdit {{ min-height: {p(42)}; padding: 0 {p(10)}; border: 1px solid {T.EDGE}; border-radius: {p(8)};
                                    background: {BG}; }}
#form QComboBox:hover, #form QLineEdit:hover {{ border-color: {ACCENT_HI}; }}
#form QComboBox:disabled, #form QLineEdit:disabled {{ color: {MUTED}; border-color: {BORDER}; }}
#form QPlainTextEdit {{ padding: {p(8)} {p(10)}; border: 1px solid {T.EDGE}; border-radius: {p(8)}; background: {BG}; }}
#form QLineEdit[bare="true"] {{ padding: 0; border-color: transparent; background: transparent; font-weight: 500; }}
#form QLineEdit[bare="true"]:hover:!disabled {{ border-color: {T.EDGE}; }}
#form QLineEdit[bad="true"] {{ border-color: {BAD}; }}
#form QPushButton:focus, #form QComboBox:focus, #form QLineEdit:focus, #form QPlainTextEdit:focus, #form QLineEdit[bare="true"]:focus,
#form QPushButton[tile="true"]:focus, #form QPushButton[nav="true"]:focus, #form QPushButton[seg="true"]:focus {{ border: {ring}; }}
#form QPushButton:focus, #form QComboBox:focus, #form QLineEdit:focus, #form QPushButton[nav="true"]:focus,
#form QPushButton[seg="true"]:focus, #form QPushButton[stepper="true"]:focus {{ min-height: {p(40)}; }}
#form QPushButton[tile="true"]:focus {{ min-height: 0; }}
#form QPushButton[fold="true"]:focus {{ min-height: {p(48)}; }}
#form QPushButton[link="true"]:focus {{ min-height: 0; border: none; color: {T.WHITE}; }}
"""


def qss(k: float = 1.0) -> str:
    """The whole application stylesheet with every pixel size multiplied by `k` (the TV-mode scale)."""
    def p(n: float) -> str:
        return f"{round(n * k)}px"
    return f"""
* {{ font-family: {T.CSS_FONTS}; font-size: {p(T.PC.text)}; color: {FG}; outline: none; }}
QWidget {{ background: transparent; }}
#root {{ background: {BG}; }}
QToolTip {{ background: {CARD_HI}; color: {FG}; border: 1px solid {LINE}; border-radius: 6px; padding: {p(6)} {p(8)}; }}

#sidebar {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {p(T.PC.r_card)}; }}
QLabel#modebadge {{ background: {T.BLUE_FILL}; color: {T.WHITE}; border-radius: {p(T.PC.r_ctl)}; font-weight: 700; font-size: {p(14)}; }}
QFrame#sysgroup {{ background: {TRACK}; border: 1px solid {BORDER}; border-radius: {p(T.PC.r_row)}; }}
QLabel#railcap {{ color: {FG}; font-size: {p(11)}; font-weight: 500; }}
#banner {{ background: {T.WARN_BG}; border-bottom: 1px solid {T.WARN_LINE}; }}
QLabel[role="dim"] {{ color: {DIM}; font-size: {p(12)}; }}
QLabel[role="small"] {{ color: {DIM}; font-size: {p(12)}; }}
QLabel[role="h2"] {{ color: {DIM}; font-size: {p(11)}; font-weight: 700; letter-spacing: 0.8px; }}
QLabel[role="h2"][page="true"] {{ color: {FG}; font-size: {p(15)}; font-weight: 600; letter-spacing: 0px; }}
QLabel[role="title"] {{ font-size: {p(20)}; font-weight: 700; }}
QLabel[role="h3"] {{ font-size: {p(17)}; font-weight: 600; }}
QLabel[role="now"] {{ color: {DIM}; font-size: {p(13)}; font-weight: 600; }}
QLabel[role="now"][level="ok"] {{ color: {OK}; }}
QLabel[role="now"][level="warn"] {{ color: {WARN}; }}
QLabel[role="name"] {{ font-size: {p(14)}; font-weight: 700; }}
QLabel[role="val"] {{ font-weight: 600; }}
QLabel[role="big"] {{ font-size: {p(15)}; font-weight: 700; }}
QLabel[role="metric"] {{ font-size: {p(26)}; font-weight: 700; }}
QLabel[role="dot"] {{ color: {MUTED}; font-size: {p(10)}; }}
QLabel[role="grade"] {{ font-size: {p(11)}; font-weight: 700; padding: {p(2)} {p(9)}; border-radius: {p(9)}; background: {TRACK};
                       border: 1px solid {BORDER}; }}
QLabel[role="grade"][level="ok"] {{ color: {OK}; border-color: {_tint(OK, 0.45)}; background: {_tint(OK, 0.12)}; }}
QLabel[role="grade"][level="warn"] {{ color: {WARN}; border-color: {_tint(WARN, 0.45)}; background: {_tint(WARN, 0.12)}; }}
QLabel[role="grade"][level="bad"] {{ color: {BAD}; border-color: {_tint(BAD, 0.45)}; background: {_tint(BAD, 0.12)}; }}
QLabel[role="section"] {{ color: {DIM}; font-size: {p(11)}; font-weight: 700; letter-spacing: 0.8px; border-left: 3px solid {ACCENT};
                          padding-left: {p(8)}; }}
QLabel[level="ok"] {{ color: {OK}; }}
QLabel[level="warn"] {{ color: {WARN}; }}
QLabel[level="bad"] {{ color: {BAD}; }}
QLabel#chip {{ color: {DIM}; border: 1px solid {BORDER}; border-radius: {p(9)}; padding: {p(1)} {p(8)};
               font-size: {p(11)}; font-weight: 600; }}
QLabel#chip[level="ok"] {{ color: {OK}; border-color: {OK}; }}
QLabel#chip[level="warn"] {{ color: {WARN}; border-color: {WARN}; }}
QLabel#chip[level="bad"] {{ color: {BAD}; border-color: {BAD}; }}
QFrame#keycap {{ background: {BG}; border: 1px solid {BORDER}; border-radius: {p(8)}; }}
QFrame#row[device="true"] {{ border-left: 3px solid transparent; }}
QFrame#row[device="true"][connected="true"] {{ border-left: 3px solid {OK}; }}
QLabel#pill {{ background: {TRACK}; border: 1px solid {BORDER}; border-radius: {p(11)}; padding: {p(3)} {p(10)}; font-size: {p(12)}; }}
QLabel#pill[battery="true"] {{ background: transparent; }}     /* BatteryPill paints the track and the charge itself */

QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {p(T.PC.r_card)}; }}
QFrame#card:hover {{ border-color: {LINE}; }}
QFrame#card[low="true"] {{ border: 1px solid {BAD}; }}
QFrame#card[off="true"] {{ background: transparent; border: 1px dashed {BORDER}; }}
QFrame#row {{ background: {TRACK}; border-radius: {p(T.PC.r_row)}; }}
QFrame#metric {{ background: {TRACK}; border-radius: {p(T.PC.r_row)}; }}
QFrame#row QComboBox, QFrame#row QLineEdit, QFrame#row QPlainTextEdit {{ background: {BG}; border-color: {LINE}; }}
QFrame#row QPushButton[small="true"] {{ background: {CARD}; }}
QFrame#row QComboBox:hover {{ border-color: {ACCENT}; }}
QFrame#row QLineEdit[bad="true"] {{ border-color: {BAD}; }}
QLabel[box="true"] {{ border: 1px solid {WARN}; background: {T.WARN_BG}; border-radius: {p(T.PC.r_row)}; padding: {p(8)} {p(10)}; }}
QFrame#panel {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {p(T.PC.r_panel)}; }}
QFrame#panel[overlay="true"] {{ background: {_tint(CARD, PANEL_GLASS_ALPHA)}; }}
QFrame#drawer {{ background: {CARD}; border: 1px solid {LINE}; border-left: none;
                 border-top-right-radius: {p(14)}; border-bottom-right-radius: {p(14)}; }}
QWidget#scrim {{ background: rgba(0, 0, 0, 120); }}
QScrollArea#keys {{ border: 1px solid transparent; border-radius: {p(8)}; }}
QFrame#group {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: {p(T.PC.r_card)}; }}
QFrame#tile {{ background: {CARD_HI}; border: 1px solid {BORDER}; border-radius: {p(T.PC.r_card)}; }}
QScrollArea#diag {{ background: transparent; border: none; }}
QFrame#vsep {{ background: {BORDER}; min-height: 1px; max-height: 1px; }}

QPushButton {{ background: {TRACK}; border: 1px solid {LINE}; border-radius: {p(T.PC.r_row)}; padding: {p(6)} {p(14)}; }}
QPushButton:hover:!disabled {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {MUTED}; border-color: {BORDER}; }}
QPushButton[primary="true"] {{ background: {T.BLUE_FILL}; color: #ffffff; border-color: {T.BLUE_FILL}; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: {T.BLUE_FILL_HI}; }}
QPushButton[primary="true"]:disabled {{ background: {TRACK}; color: {MUTED}; border-color: {BORDER}; }}
QPushButton[armed="true"], QPushButton[primary="true"][armed="true"] {{
    background: {ARMED}; color: #ffffff; border-color: {ARMED}; font-weight: 600; }}
QPushButton[armed="true"]:hover {{ background: {T.BAD_FILL_HI}; border-color: {T.BAD_FILL_HI}; }}
QPushButton[outline="true"] {{ background: transparent; }}
QPushButton[outline="true"]:hover:!disabled {{ background: {TRACK}; }}
QPushButton[footer="true"] {{ min-height: {p(22)}; }}
QPushButton[small="true"] {{ padding: {p(3)} {p(10)}; font-size: {p(12)}; }}
QPushButton[small="true"]:checked {{ border-color: {ACCENT}; color: {ACCENT_HI}; }}
QPushButton[stepper="true"] {{ padding: 0; font-size: {p(13)}; font-weight: 600; border-radius: {p(5)}; }}
QPushButton[iconic="true"] {{ background: transparent; border: 1px solid transparent; border-radius: {p(T.PC.r_row)}; padding: {p(5)}; }}
QPushButton[iconic="true"]:hover:!disabled {{ background: {TRACK}; border-color: {LINE}; }}
QPushButton[iconic="true"][armed="true"] {{ background: {ARMED}; color: #ffffff; border-color: {ARMED}; padding: {p(5)} {p(10)}; }}
QPushButton[iconic="true"][armed="true"][compact="true"] {{ padding: {p(5)}; }}
QPushButton[iconic="true"][mini="true"] {{ padding: {p(2)}; border-radius: {p(6)}; }}
QPushButton[iconic="true"]:checked {{ background: {TRACK}; border-color: {ACCENT}; }}
QFrame#logpanel {{ background: {CARD}; border-top: 1px solid {BORDER}; }}
QListView#log {{ background: {BG}; border: 1px solid {BORDER}; border-radius: {p(10)}; padding: {p(4)} 0; font-size: {p(13)}; }}
QLabel#logcount {{ color: {DIM}; font-size: {p(12)}; padding: {p(1)} {p(8)}; background: {TRACK}; border-radius: {p(9)}; }}
QFrame#segment[compact="true"] {{ border-radius: {p(8)}; }}
QFrame#segment[compact="true"] QPushButton[seg="true"] {{ padding: {p(1)} {p(8)}; font-size: {p(12)}; border-radius: {p(6)}; }}
QPushButton#fold {{ background: transparent; border: none; color: {DIM}; font-size: {p(11)}; font-weight: 700;
                    letter-spacing: 0.8px; padding: {p(4)} 0; text-align: left; }}
QPushButton#fold:hover {{ color: {FG}; }}
QFrame#segment {{ background: {TRACK}; border: 1px solid {LINE}; border-radius: {p(10)}; }}
QPushButton[seg="true"] {{ background: transparent; border: 2px solid transparent; border-radius: {p(7)}; padding: {p(3)} {p(10)};
                          color: {DIM}; }}
QFrame#row QFrame#segment {{ background: {BG}; }}
QFrame#segment[subtle="true"] {{ background: transparent; border-color: {BORDER}; }}
QFrame#segment[subtle="true"] QPushButton[seg="true"]:checked {{ background: {T.SELECTED}; color: {FG}; }}
QPushButton[seg="true"]:hover:!checked {{ color: {FG}; background: {T.FOCUS}; }}
QPushButton[seg="true"]:checked {{ background: {T.BLUE_FILL}; color: #ffffff; font-weight: 600; }}
QPushButton[nav="true"] {{ background: transparent; border: 1px solid transparent; border-radius: {p(T.PC.r_row)}; padding: {p(9)} {p(12)};
                          color: {DIM}; text-align: left; }}
QPushButton[nav="true"]:hover:!checked {{ color: {FG}; background: {TRACK}; }}
QPushButton[nav="true"]:checked {{ background: {T.SELECTED}; color: {FG}; border-color: {T.SELECTED}; font-weight: 600; }}
QToolButton {{ background: transparent; border: none; color: {DIM}; font-size: {p(16)}; padding: 0 {p(4)}; }}
QToolButton:hover {{ color: {BAD}; }}
QToolButton#crown {{ padding: 0 {p(2)}; border-radius: {p(6)}; }}
QToolButton#crown:hover {{ background: {TRACK}; }}

QComboBox, QLineEdit, QPlainTextEdit {{ background: {TRACK}; border: 1px solid {LINE}; border-radius: {p(T.PC.r_ctl)};
                       padding: {p(6)} {p(10)}; selection-background-color: {T.BLUE_FILL}; selection-color: #ffffff; }}
QComboBox:hover {{ border-color: {ACCENT}; }}
QComboBox:on {{ border-color: {ACCENT_HI}; }}
QLineEdit[bad="true"] {{ border-color: {BAD}; }}
QComboBox:disabled, QLineEdit:disabled {{ color: {MUTED}; background: transparent; border-color: {BORDER}; }}
QComboBox {{ padding-right: {p(4)}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; border: none; width: {p(24)}; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}      /* Combo paints the chevron */
QComboBox QAbstractItemView {{ background: {CARD_HI}; border: 1px solid {LINE}; selection-background-color: {T.BLUE_FILL};
                              selection-color: #ffffff; outline: none; padding: {p(3)}; }}
QCompleter QAbstractItemView, QListView {{ background: {CARD_HI}; border: 1px solid {LINE}; }}

QCheckBox {{ spacing: {p(8)}; }}
QCheckBox::indicator {{ width: {p(16)}; height: {p(16)}; border-radius: {p(4)}; border: 1px solid {T.LINE_HI}; background: {TRACK}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QCheckBox:disabled, QLabel:disabled {{ color: {MUTED}; }}
QCheckBox::indicator:disabled {{ background: transparent; border-color: {BORDER}; }}
QCheckBox::indicator:checked:disabled {{ background: {MUTED}; border-color: {MUTED}; }}

QSlider {{ min-height: {p(18)}; }}
QSlider::groove:horizontal {{ height: {p(4)}; border-radius: {p(2)}; background: {LINE}; }}
QSlider::sub-page:horizontal {{ height: {p(4)}; border-radius: {p(2)}; background: {ACCENT}; }}
QSlider::add-page:horizontal {{ height: {p(4)}; border-radius: {p(2)}; background: {LINE}; }}
QSlider::sub-page:horizontal:disabled {{ background: {MUTED}; }}
QSlider::handle:horizontal {{ width: {p(10)}; height: {p(10)}; margin: -{p(6)} 0; border-radius: {p(8)}; background: #ffffff;
                             border: {p(3)} solid {ACCENT}; }}
QSlider::handle:horizontal:disabled {{ border-color: {MUTED}; background: {LINE}; }}
QSlider::handle:horizontal:hover {{ border-color: {ACCENT_HI}; background: {ACCENT_HI}; }}

QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {DIM}; padding: {p(5)} {p(8)}; margin-right: {p(1)}; border-radius: {p(14)};
               font-size: {p(12)}; border: 1px solid transparent; font-weight: 600; }}
QTabBar::tab:hover {{ color: {FG}; background: {TRACK}; }}
QTabBar::tab:selected {{ background: {T.BLUE_FILL}; color: {T.WHITE}; border-color: {T.BLUE_FILL}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: {p(8)}; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: {p(8)}; margin: 0; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: {p(4)}; min-height: {p(24)}; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: {p(4)}; min-width: {p(24)}; }}
QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: {T.LINE_HI}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
QMenu {{ background: {CARD_HI}; border: 1px solid {LINE}; padding: {p(4)}; border-radius: {p(8)}; }}
QMenu::item {{ padding: {p(6)} {p(18)}; border-radius: {p(6)}; }}
QMenu::item:selected {{ background: {TRACK}; }}
QMessageBox {{ background: {CARD}; }}
{_focus_qss(k)}{_form_qss(k)}"""


def apply_theme(app: QApplication, k: float = 1.0) -> None:
    """Fusion style + a dark palette (for elements the QSS does not cover: dialogs, tooltips) + the QSS.

    k = scale (TV mode); a scale change only swaps the QSS, the palette stays.
    """
    global scale, _palette
    scale = k
    T.load_fonts()
    if not _palette:
        _palette = True
        app.setStyle("Fusion")
        pal = QPalette()
        for role, color in ((QPalette.ColorRole.Window, BG), (QPalette.ColorRole.Base, CARD),
                            (QPalette.ColorRole.Button, TRACK), (QPalette.ColorRole.WindowText, FG),
                            (QPalette.ColorRole.Text, FG), (QPalette.ColorRole.ButtonText, FG),
                            (QPalette.ColorRole.ToolTipBase, CARD_HI), (QPalette.ColorRole.ToolTipText, FG),
                            (QPalette.ColorRole.Highlight, T.BLUE_FILL), (QPalette.ColorRole.HighlightedText, "#ffffff"),
                            (QPalette.ColorRole.PlaceholderText, MUTED)):
            pal.setColor(role, QColor(color))
        app.setPalette(pal)
    # Clear first: replacing a live sheet makes Qt repolish every widget through the old rules (~8 times slower with the
    # settings window built, seconds on a slow PC); from an empty one each widget is polished once, with the same result.
    if app.styleSheet():
        app.setStyleSheet("")
    app.setStyleSheet(qss(k))


def set_prop(widget: QWidget, name: str, value: Any) -> None:
    """Set a property used in the QSS ([level="ok"], [low="true"]...) and repolish the style only when it changed."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
