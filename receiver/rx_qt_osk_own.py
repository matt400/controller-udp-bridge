"""Receiver window: the on-screen keyboard for the receiver's own text fields - the field comes from Qt, never from UI Automation.

UI Automation into this process deadlocks (rx_osk_focus: it froze the desktop), so the focus thread does not read the receiver's
window at all. This module watches Qt's focus on the window thread and publishes the field as a ready FocusInfo
(``OwnFocus.info``, one reference: the focus thread only reads it, rx_osk_focus.FocusWatch.own_focus); everything after that -
the show / hide delays, which pads drive the keyboard, the console mode only, the typing guard - is the same as for any program.

  armed     the keyboard shows only for an armed field, like on a console: a field focused by the mouse (the pad's touchpad is
            a mouse too) is armed at once; one reached by the D-pad (rx_qt_tv moves the focus as Tab does) only after cross on it
            (``arm``); a click into the focused field arms it again. Each arming is a new field for the focus tracker (its
            key carries a counter), so cross reopens a keyboard closed by circle
  fields    every editable text box: QLineEdit (number fields included), QPlainTextEdit, QTextEdit - enabled and not
            read-only; a password box is marked as one (the keyboard never shows what is typed anyway)
  rect      Qt's logical rectangle turned into physical pixels (rx_osk_layout.to_physical), the units UIA reports, so the
            keyboard is placed the same way for every field
"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QTextEdit, QWidget

import rx_osk_rules as R
from rx_osk_layout import to_physical

if TYPE_CHECKING:
    from rx_osk_focus import FocusWatch

TextBox = QLineEdit | QPlainTextEdit | QTextEdit


def text_field(w: QWidget | None) -> TextBox | None:
    """The editable text box `w` is (or whose viewport it is), or None: enabled, visible and not read-only."""
    box: TextBox | None = None
    if isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit)):
        box = w
    elif w is not None and isinstance(p := w.parentWidget(), (QPlainTextEdit, QTextEdit)):
        box = p                         # a click lands on the viewport of a multi-line box
    if box is None or not box.isEnabled() or not box.isVisible() or box.isReadOnly():
        return None
    return box


def physical_rect(w: QWidget) -> R.Rect:
    """Where `w` is on the screen, in physical pixels ((0, 0, 0, 0) when it is on no screen)."""
    top_left = w.mapToGlobal(QPoint(0, 0))
    rect = QRect(top_left, w.size())
    screen = w.screen()
    if screen is None:
        return 0, 0, 0, 0
    g = screen.geometry()
    return to_physical((rect.left(), rect.top(), rect.left() + rect.width(), rect.top() + rect.height()),
                       ((g.x(), g.y(), g.width(), g.height()), screen.devicePixelRatio()))


class OwnFocus(QObject):
    """Qt's focus -> the armed field for the focus thread; an application-wide event filter on the window thread."""

    def __init__(self, own_pid: int, wake: threading.Event | None = None) -> None:
        """Watch the application; `wake` (an object with set(), the focus thread's event) is poked on every change."""
        super().__init__()
        self.own_pid = own_pid
        self.wake = wake
        self.info: R.FocusInfo | None = None     # the armed field (read by the focus thread; replaced, never changed)
        self.field: QWidget | None = None        # the widget behind it
        self._seq = 0                            # one per arming: a new key for the tracker
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def current(self) -> R.FocusInfo | None:
        """The armed field (any thread)."""
        return self.info

    def arm(self, w: QWidget | None) -> bool:
        """Show the keyboard for `w` when it is the focused editable text box (cross on it, a click into it); True when armed."""
        field = text_field(w)
        if field is None or not field.hasFocus():
            return False
        self._seq += 1
        self.field = field
        self._publish(field)
        return True

    def disarm(self) -> None:
        """No field: the keyboard hides (after the usual delay)."""
        if self.info is not None or self.field is not None:
            self.field = self.info = None
            self._poke()

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """FocusIn arms a field the mouse focused and disarms anything else; a click into the focused field arms it again."""
        t = e.type()
        if t == QEvent.Type.FocusIn and isinstance(e, QFocusEvent) and isinstance(obj, QWidget) and obj is QApplication.focusWidget():
            self._focus_in(obj, e)
        elif t == QEvent.Type.FocusOut and obj is self.field and QApplication.focusWidget() is not obj:
            self.disarm()
        elif t == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            field = text_field(obj)
            if field is not None and field is QApplication.focusWidget():
                self.arm(field)                 # already focused: no FocusIn follows, the click itself arms it
        return False

    def _focus_in(self, w: QWidget, e: QFocusEvent) -> None:
        """A widget took the focus: a text box focused by the mouse is armed, everything else disarms."""
        if text_field(w) is not None and e.reason() == Qt.FocusReason.MouseFocusReason:
            self.arm(w)
        elif w is not self.field:
            self.disarm()

    def _publish(self, field: QWidget) -> None:
        """Hand the field to the focus thread as a FocusInfo (an Edit: the rule accepts it) and wake it."""
        password = isinstance(field, QLineEdit) and field.echoMode() != QLineEdit.EchoMode.Normal
        self.info = R.FocusInfo(control_type=R.EDIT, class_name=type(field).__name__, name="", pid=self.own_pid, enabled=True,
                                focusable=True, password=password, readonly=False, has_text=True, rect=physical_rect(field),
                                runtime_id=(id(field) & 0x7FFFFFFF, self._seq))
        self._poke()

    def _poke(self) -> None:
        """Wake the focus thread, so the keyboard reacts without waiting for its next poll."""
        if (wake := self.wake) is not None:
            wake.set()


own: OwnFocus | None = None


def install(own_pid: int, watch: FocusWatch) -> OwnFocus:
    """Start watching Qt's focus and give the focus thread (`watch`: rx_osk_focus.FocusWatch) its source of own fields."""
    global own
    own = OwnFocus(own_pid, watch.wake)
    watch.own_focus = own.current
    return own


def arm(w: QWidget | None) -> bool:
    """Cross on a field (rx_qt_tv) or a Console text row's editor: show the keyboard for it; False without the keyboard."""
    return own is not None and own.arm(w)
