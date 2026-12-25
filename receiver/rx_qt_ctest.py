"""Receiver window: the side column of the Console layout's Test screen.

The same information as the cards of the PC layout's Test view - mode and way out, both sticks with drift and dead zone, the gyro
calibration state - in TV-sized type and read-only: the pad under test does not control the window, so buttons here would be
unreachable (the calibrations are started from the Console pad rows, rx_qt_ccal).
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

import rx_profiles as P
import rx_state as S
import rx_testmode as testmode
from rx_i18n import _
from rx_qt_style import px, set_prop
from rx_qt_test import StickScope
from rx_qt_widgets import card, label

if TYPE_CHECKING:
    from rx_qt import MainWindow

WIDTH: Final = 364          # as wide as the list of changes it takes the place of [px at scale 1]
TEXT: Final = 13            # the scope's type [px at scale 1]


class TestSide(QWidget):
    """Header with badges and two cards; ``refresh`` is called from the shell's tick while the Test screen is shown."""

    def __init__(self, win: MainWindow, measured: Mapping[str, Mapping[str, float]]) -> None:
        """``measured``: pad key -> drift of the last measurement, made in either layout."""
        super().__init__()
        self.win, self.measured = win, measured
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(8))
        head = QHBoxLayout()
        head.setSpacing(px(10))
        head.addWidget(label(_("Tryb testu"), "h3"))
        self.badge = label(_("Aktywny"))
        self.badge.setObjectName("chip")
        set_prop(self.badge, "level", "ok")
        head.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        head.addStretch(1)
        lay.addLayout(head)
        self.exit = label("")
        self.exit.setObjectName("chip")
        set_prop(self.exit, "level", "warn")
        row = QHBoxLayout()
        row.addWidget(self.exit)
        row.addStretch(1)
        lay.addLayout(row)
        sticks, box = card(_("GAŁKI I DRYF"), QFrame())
        self.scope = StickScope(TEXT)
        box.addWidget(self.scope)
        lay.addWidget(sticks)
        gyro, box = card(_("KALIBRACJA ŻYROSKOPU"), QFrame())
        self.gyro = label("", wrap=True)
        box.addWidget(self.gyro)
        lay.addWidget(gyro)
        lay.addStretch(1)
        self.rescale()

    def rescale(self) -> None:
        """Sizes for the current scale (TV mode)."""
        self.setFixedWidth(px(WIDTH))
        self.scope.rescale()

    def refresh(self, exit_keys: str) -> None:
        """Show the selected pad; ``exit_keys`` names the buttons held to leave (they depend on the pad type)."""
        slot = self.win.ed.slot
        self.badge.setVisible(testmode.active)
        text = _("Wyjście: przytrzymaj {keys}").format(keys=exit_keys)
        if text != self.exit.text():
            self.exit.setText(text)
        if S.states:
            live = P.live(slot)
            self.scope.set_pos(live["ls"], live["rs"])
        self.scope.set_marks(P.drift(slot), {})
        self.scope.set_drift(self.measured.get(S.profile_key(slot)) or self.win.test_panel.scope.drift)
        status, level, _tip = self.win.test_panel.calibration_status()
        if status != self.gyro.text():
            self.gyro.setText(status)
        set_prop(self.gyro, "level", level)
