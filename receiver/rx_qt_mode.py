"""Receiver window: switching between the PC layout and the Console layout (a mixin of the main window).

The layout is a choice of the person (the "PC" plate on the rail, System -> Back to PC, PS + Options held 1.5 s) and, with the
console mode (the TV) on, of Settings -> Console mode -> Window view. Switching crossfades a snapshot of the old layout away
over MODE_MS and lets the pad drawing rise in; the snapshot is skipped (an instant switch) for a window that is hidden, not in
front, or while a game is in the foreground. The chosen layout is remembered in receiver_ui.ini.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEasingCurve, QSettings, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

import rx_console
import rx_settings

if TYPE_CHECKING:
    from rx_qt_cshell import ConsoleShell
    from rx_qt_pad import PadView

MODE_MS: Final = 450               # the crossfade of a layout switch; the pad's entry (PadView.APPEAR_S) takes as long
MODES: Final = ("pc", "console")
BEFORE_KEY: Final = "ui_mode_before"       # receiver_ui.ini: the layout to go back to when the console mode ends


class _Fade(QWidget):
    """A snapshot of the old layout over the new one, fading out; it lets every mouse event through."""

    def __init__(self, parent: QWidget, shot: QPixmap) -> None:
        """Cover ``parent`` and start fading."""
        super().__init__(parent)
        self.shot, self.alpha = shot, 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(parent.rect())
        self.anim = QVariantAnimation(self, startValue=1.0, endValue=0.0, duration=MODE_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.anim.start()

    def _step(self, v: float) -> None:
        """One frame of the fade."""
        self.alpha = float(v)
        self.update()

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the snapshot at the current opacity."""
        p = QPainter(self)
        p.setOpacity(self.alpha)
        p.drawPixmap(0, 0, self.shot)


class ModeSwitch:
    """The layout state and the switch; the window supplies ``mode_stack``, ``cshell``, ``pad``, ``pad_lay`` and ``_can_slide``."""

    settings: QSettings
    mode_stack: QStackedWidget
    cshell: ConsoleShell
    pad: PadView
    pad_lay: QVBoxLayout
    profile_bar: QWidget
    part: str | None
    panel_page: str | None
    view: str
    edit_view: str
    ui_mode: str
    before_console: str | None          # the layout to return to when the console mode switches off (None = we did not change it)

    def _can_slide(self) -> bool:
        """Whether an animation may be drawn (the window overrides this: visible, in front, no game)."""
        return False

    def set_view(self, view: str) -> None:
        """Switch the pad view (the window overrides this)."""

    def close_panel(self) -> None:
        """Close the side panel (the window overrides this)."""

    def show_part(self, name: str | None) -> None:
        """Select a pad part (None = none) and load it in the editor (the window overrides this)."""

    listening: bool                     # the Console layout waits for a pad button to bind (the output to the game is locked)

    def init_mode_state(self) -> None:
        """Start in the PC layout, nothing to return to, not listening (before the UI is built)."""
        self.ui_mode, self.before_console, self.listening = "pc", None, False
        self._pc_part: str | None = None         # the PC layout's selection and side panel when the Console layout took over
        self._pc_panel: str | None = None

    def restore_ui_mode(self) -> None:
        """Take the layout saved at the last exit (after the UI is built; no animation at startup).

        A layout the console mode (the TV) had only borrowed is still to be given back: when that mode ends if it goes on
        after a restart, now if it ended without this window (the receiver or the PC was switched off meanwhile).
        """
        saved = str(self.settings.value("ui_mode", "pc"))
        before = str(self.settings.value(BEFORE_KEY, "") or "")
        if before in MODES and rx_console.on_or_restoring():
            self.before_console = before
        elif before:
            self._remember(None)
            saved = before if before in MODES else saved
            self.settings.setValue("ui_mode", saved)
        if saved == "console":
            self.set_ui_mode("console", animate=False)

    def _remember(self, mode: str | None) -> None:
        """Keep the layout to go back to after the console mode, also across a restart (None = nothing to go back to)."""
        self.before_console = mode
        if mode is None:
            self.settings.remove(BEFORE_KEY)
        else:
            self.settings.setValue(BEFORE_KEY, mode)

    def set_ui_mode(self, mode: str, animate: bool = True) -> None:
        """Switch the layout ("pc" or "console"); the selection (pad, part, tab) is kept, the output lock follows.

        The Console layout has no Details view, so entering it leaves that view. It always has a part selected (the cursor); going
        back, the PC layout takes that part over only when it had one selected itself - otherwise it returns with none.
        """
        if mode not in MODES or mode == self.ui_mode:
            return
        shot = self.mode_stack.grab() if animate and self._can_slide() else None
        if mode == "console":
            if self.view == "details":
                self.set_view(self.edit_view)
            self._pc_part, self._pc_panel = self.part, self.panel_page
        self.ui_mode = mode
        self.settings.setValue("ui_mode", mode)
        if mode == "console":
            self.mode_stack.setCurrentWidget(self.cshell)
            self.cshell.enter()
        else:
            self.cshell.leave()
            self.pad_lay.insertWidget(self.pad_lay.indexOf(self.profile_bar) + 1, self.pad, 1)   # its own place: under the bar, stretching
            self.pad.show()
            self.mode_stack.setCurrentIndex(0)
            self._restore_part()
        self.pad.replay_entry()
        if shot is not None:
            _Fade(self.mode_stack, shot)

    def _restore_part(self) -> None:
        """Back in the PC layout: the editor shows the part selected in the Console layout, or nothing when none was selected before."""
        if self._pc_part is None:
            self.part = None
            if self.panel_page == "edit" and self._pc_panel != "edit":
                self.close_panel()               # leaving the Test view in the Console layout opened the editor for its cursor
        self.show_part(self.part)

    def console_mode_changed(self, on: bool) -> None:
        """The console mode (the TV) switched (GUI thread): take the layout of Settings -> Window view, go back when it ends."""
        view = rx_settings.cur.ui.console_view
        if on:
            if view != "keep" and view != self.ui_mode:
                self._remember(self.ui_mode)
                self.set_ui_mode(view)
        elif self.before_console is not None:
            back = self.before_console
            self._remember(None)
            self.set_ui_mode(back)
