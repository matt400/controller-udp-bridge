"""Receiver window: typing into a text box of the settings from the Console layout - an editor over the row, the on-screen keyboard.

The Console layout shows the settings window's text boxes as ``text`` rows (rx_qt_cdlg). Cross (or a click) on one opens an editor
right over the row - one line for a QLineEdit, a few rows tall for a QPlainTextEdit list - with a copy of the box's text, focuses
it and arms the on-screen keyboard for it (rx_qt_osk_own); a physical keyboard types into it too.

  done      the text goes back into the settings window's box (as if typed there, so its Save stores it and the unsaved-changes
            flag is set) when the editing ends: Enter in a one-line box (Options on the pad's keyboard), circle - on the pad's
            keyboard (it closes) or on the pad while the keyboard is closed - or the focus leaving the editor
  cancel    Escape on a physical keyboard: the box keeps its old text
  pad       while the editor is open and the keyboard does not hold the pad: cross opens the keyboard again, circle ends the
            editing, any other input ends it and then acts as usual
"""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

import rx_qt_osk_own
import rx_qt_tokens as T
from rx_qt_style import px

K = T.CONSOLE
IGNORED_FOCUS_OUT = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)   # switching windows does not end it


def shown_text(src: QWidget) -> str:
    """What a ``text`` row shows for a box: a one-line box's text (dots for a password), a list's number of entries."""
    if isinstance(src, QPlainTextEdit):
        return str(len([x for x in src.toPlainText().splitlines() if x.strip()]))
    if isinstance(src, QLineEdit):
        if src.echoMode() != QLineEdit.EchoMode.Normal:
            return "•" * min(8, len(src.text())) or "—"
        return src.text() or src.placeholderText() or "—"
    return "—"


class _Line(QLineEdit):
    """The one-line editor: Enter ends the editing, Escape cancels it; neither reaches the Console layout behind it."""

    def __init__(self, parent: QWidget, done: Callable[[bool], None]) -> None:
        """An editor whose end calls ``done(keep)``."""
        super().__init__(parent)
        self.done = done

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Enter: keep the text; Escape: drop it; any other key types."""
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            e.accept()
            self.done(e.key() != Qt.Key.Key_Escape)
            return
        super().keyPressEvent(e)


class _Lines(QPlainTextEdit):
    """The list editor: Enter starts a new line (one entry per line), Escape cancels."""

    def __init__(self, parent: QWidget, done: Callable[[bool], None]) -> None:
        """An editor whose end calls ``done(keep)``."""
        super().__init__(parent)
        self.done = done

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """Escape: drop the text; any other key types."""
        if e.key() == Qt.Key.Key_Escape:
            e.accept()
            self.done(False)
            return
        super().keyPressEvent(e)


class TextEditor(QObject):
    """At most one editor over a row of the Console layout's list; ``on_done`` runs after it closes (the shell takes the focus back)."""

    def __init__(self, host: QWidget, on_done: Callable[[], None]) -> None:
        """Editors are children of ``host`` (the row list)."""
        super().__init__(host)
        self.host = host
        self.on_done = on_done
        self.editor: _Line | _Lines | None = None
        self.src: QLineEdit | QPlainTextEdit | None = None
        self.changed: Callable[[], object] | None = None
        self._had_keyboard = False         # the on-screen keyboard showed for this editor (its closing ends the editing)

    @property
    def is_open(self) -> bool:
        """An editor is open."""
        return self.editor is not None

    def open(self, src: QWidget, row: QRectF, tall: QRectF, changed: Callable[[], object] | None = None) -> bool:
        """Open the editor for the box ``src``: over ``row`` for one line, over ``tall`` for a list (the host's coordinates).

        ``changed`` runs after a kept change.
        """
        if self.editor is not None or not isinstance(src, (QLineEdit, QPlainTextEdit)) or not src.isEnabled() or src.isReadOnly():
            return False
        ed: _Line | _Lines
        if isinstance(src, QLineEdit):
            ed = _Line(self.host, self._done)
            ed.setText(src.text())
            ed.setEchoMode(src.echoMode())
            ed.setPlaceholderText(src.placeholderText())
            ed.setMaxLength(src.maxLength())
            ed.setValidator(src.validator())
        else:
            ed = _Lines(self.host, self._done)
            ed.setPlainText(src.toPlainText())
        ed.setStyleSheet(f"background: {T.CARD}; color: {T.FG}; border: {px(K.focus_ring)}px solid {T.WHITE};"
                         f" border-radius: {px(K.r_row)}px; padding: 0 {px(14)}px; font-size: {px(K.text)}px;")
        box = row if isinstance(ed, QLineEdit) else tall
        ed.setGeometry(round(box.left()), round(box.top()), round(box.width()), round(box.height()))
        ed.installEventFilter(self)
        self.editor, self.src, self.changed, self._had_keyboard = ed, src, changed, False
        ed.show()
        ed.raise_()
        ed.setFocus(Qt.FocusReason.OtherFocusReason)
        if isinstance(ed, QLineEdit):
            ed.end(False)
        self._watch_keyboard(True)
        self.keyboard()
        return True

    def keyboard(self) -> bool:
        """Open the on-screen keyboard for the editor (cross on the pad); False when it cannot show (no keyboard, not focused)."""
        return self.editor is not None and rx_qt_osk_own.arm(self.editor)

    def pad_input(self, name: str) -> bool:
        """A pad input while the editor is open (the keyboard does not hold the pad): True when it was used here."""
        if self.editor is None:
            return False
        if name == "cross":
            self.keyboard()
            return True
        self._done(True)
        return name == "circle"

    def finish(self, keep: bool = True) -> None:
        """End the editing from outside (the layout leaves): keep or drop the text."""
        if self.editor is not None:
            self._done(keep)

    def eventFilter(self, obj: QObject, e: QEvent) -> bool:
        """The focus leaving the editor ends the editing (not a switch to another window or a popup)."""
        if (obj is self.editor and e.type() == QEvent.Type.FocusOut and isinstance(e, QFocusEvent)
                and e.reason() not in IGNORED_FOCUS_OUT):
            self._done(True)
        return False

    def _watch_keyboard(self, on: bool) -> None:
        """Follow the on-screen keyboard window: its closing (circle on the pad's keyboard) ends the editing."""
        import rx_qt_osk
        if (w := rx_qt_osk.window) is None:
            return
        for signal, slot in ((w.opened, self._kb_opened), (w.closed, self._kb_closed)):
            if on:
                signal.connect(slot)
            else:
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):    # not connected (the window came after the editor opened)
                    pass

    def _kb_opened(self) -> None:
        """The keyboard showed for this editor."""
        self._had_keyboard = True

    def _kb_closed(self) -> None:
        """The keyboard closed (circle, PS): the editing ends with the text kept."""
        if self._had_keyboard:
            self._done(True)

    def _done(self, keep: bool) -> None:
        """Close the editor; a kept, changed text goes into the box as if typed there."""
        ed, src = self.editor, self.src
        if ed is None or src is None:
            return
        self.editor = self.src = None          # first: hiding the editor moves the focus, which calls back here
        self._watch_keyboard(False)
        ed.removeEventFilter(self)
        if keep:
            self._store(ed, src)
        ed.hide()
        ed.deleteLater()
        self.on_done()

    def _store(self, ed: _Line | _Lines, src: QLineEdit | QPlainTextEdit) -> None:
        """Put the editor's text into the settings box, with the signals a typed change gives."""
        if isinstance(src, QLineEdit) and isinstance(ed, QLineEdit):
            text = ed.text()
            if text != src.text():
                src.setText(text)
                src.textEdited.emit(text)
                src.editingFinished.emit()
                self._changed()
        elif isinstance(src, QPlainTextEdit) and isinstance(ed, QPlainTextEdit):
            text = ed.toPlainText()
            if text != src.toPlainText():
                src.setPlainText(text)
                self._changed()

    def _changed(self) -> None:
        """Run the change callback (the unsaved-changes flag)."""
        if (cb := self.changed) is not None:
            cb()
