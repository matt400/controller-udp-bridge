"""Receiver window: the settings of the Console layout - the controls of the settings window's pages as big rows.

The settings window (``rx_qt_console.ConsoleSettings``) stays the one place that knows the options: how they are loaded, checked
and saved. The Console layout keeps one such window as a model that is never shown (``model``), walks the widgets of a page in
their layout order and turns each into a row of the single column: a switch -> a toggle row, a list / a number / a slider ->
a ``‹ value ›`` row, a button -> a button row (a ``ConfirmButton`` keeps its second press), the screen map -> a value row over
the screens. A caption label before a control becomes its caption, a section title a heading, a visible status line an info
line; the explanation under the list is the control's tooltip (or its section's). A text box (one line, or a list of lines)
becomes a ``text`` row with its text (a list: the number of entries) in a chip; the shell opens an editor over it with the
on-screen keyboard (rx_qt_ctext) and puts the text back into the box.
Nothing is stored here: a row's action is a call on the widget, so a change reaches the options exactly like a click in the
window, and ``save`` is that window's own Save. The one thing kept is a flag on the model window, ``cdirty``: set when a row
that changes an option (a switch, a value, a button marked ``cedits``) was used or a picked button / colour arrived, cleared by
loading or saving, read by the shell to warn about unsaved changes. A control marked ``cview`` only chooses what the page shows.
``ckey`` tells buttons with the same text apart (the Restore of each backup): only the pressed one waits for its second press.
A pick button (a label with the chosen value, ``cvalue``, next to a button) becomes one ``pick`` row: caption, the value in a chip.
"""
from __future__ import annotations

from collections.abc import Iterable
from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (QAbstractButton, QLabel, QLayout, QLayoutItem, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
                               QWidget)

import rx_settings
from rx_i18n import _
from rx_qt_cpages import Row
from rx_qt_console_util import Columns
from rx_qt_ctext import shown_text
from rx_qt_number import NumberInput
from rx_qt_screenpick import ScreenPicker
from rx_qt_widgets import Combo, ConfirmButton, SliderRow, Switch, ToggleRow, tip_text

if TYPE_CHECKING:
    from rx_qt import MainWindow
    from rx_qt_console import ConsoleSettings

STEPS_PER_PRESS = 40         # a range wider than this many steps moves by more than one step per press (a held D-pad repeats)
LEVEL_TONES = {"warn": "warn", "bad": "bad", "ok": "ok"}


def _desc(w: QWidget, root: QWidget) -> str:
    """The explanation of a control: its own tooltip, else that of the nearest container up to ``root``."""
    node: QWidget | None = w
    while node is not None and node is not root:
        if text := tip_text(node):
            return text
        node = node.parentWidget()
    return ""


def _bigger(lo: float, hi: float, step: float) -> int:
    """How many steps one press moves: 1, or more when the range is wide."""
    return max(1, round((hi - lo) / step / STEPS_PER_PRESS)) if step else 1


class _Builder:
    """Walks one page in layout order and collects its rows."""

    def __init__(self, root: QWidget, owner: QWidget | None = None) -> None:
        """``root`` is the page's content widget, ``owner`` the settings window that gets the unsaved-changes flag."""
        self.root = root
        self.owner = owner
        self.rows: list[Row] = []
        self.pending: QLabel | None = None       # a caption seen before its control
        self.cvalue: str | None = None           # the chosen value shown by a label before a pick button

    # ---------- walking ----------
    def walk(self, w: QWidget) -> None:
        """Visit ``w``: a control becomes a row, a container is walked into."""
        if w.isHidden() or w.property("cskip"):
            return
        if isinstance(w, QLabel):
            self._label(w)
        elif isinstance(w, Columns):
            for item in w._items:                    # the original order, not the column order the width gave
                self.walk(item)
        elif isinstance(w, (ToggleRow, Switch, Combo, NumberInput, SliderRow, ScreenPicker, QLineEdit, QPlainTextEdit, QAbstractButton)):
            self._control(w)
        elif (lay := w.layout()) is not None:
            self._layout(lay)

    def _layout(self, lay: QLayout) -> None:
        """Visit the items of a layout in order."""
        for i in range(lay.count()):
            item: QLayoutItem | None = lay.itemAt(i)
            if item is None:
                continue
            if (child := item.widget()) is not None:
                self.walk(child)
            elif (sub := item.layout()) is not None:
                self._layout(sub)

    def _label(self, lb: QLabel) -> None:
        """A heading, a caption for the next control, or (flushed later) an info line."""
        text = lb.text().strip()
        if not text or lb.property("note"):
            return
        if lb.property("cvalue"):
            self.cvalue = text                    # belongs to the button that follows, with the caption seen before
            return
        self.flush()
        if lb.property("role") == "h2":
            self.rows.append(Row("title", text))
        else:
            self.pending = lb

    def flush(self) -> None:
        """A caption that no control took is text: a row for each of its lines (a row has room for two, wrapped)."""
        lb, self.pending = self.pending, None
        if lb is not None:
            tone = LEVEL_TONES.get(str(lb.property("level") or ""), "")
            self.rows += [Row("info", line.strip(), tone=tone) for line in lb.text().splitlines() if line.strip()]

    def _touched(self) -> None:
        """An option was changed from a row: flag the settings window."""
        if self.owner is not None:
            self.owner.setProperty("cdirty", True)

    def _mark(self, act: Callable[[], object]) -> Callable[[], object]:
        """``act`` that also flags the model window: an option was changed and is not saved yet."""
        def run() -> object:
            self._touched()
            return act()
        return run

    def _button_act(self, w: QPushButton) -> Callable[[], object] | None:
        """The click of a button (one that edits options flags them as unsaved); None while it is disabled."""
        if not w.isEnabled():
            return None
        return self._mark(w.click) if w.property("cedits") else w.click

    def _mark_adj(self, adj: Callable[[int], None]) -> Callable[[int], None]:
        """The same for a ``‹ value ›`` change."""
        def run(step: int) -> None:
            self._touched()
            adj(step)
        return run

    def _caption(self, w: QWidget) -> str:
        """The caption of a control: the label before it, or a property set for it."""
        if self.pending is not None:
            text, self.pending = self.pending.text().strip(), None
            return text
        return str(w.property("ccaption") or "")

    # ---------- controls ----------
    def _control(self, w: QWidget) -> None:
        """One control as a row."""
        if isinstance(w, ToggleRow):
            self.flush()
            self._toggle(w.text(), w, w.isChecked(), w.toggle)
        elif isinstance(w, Switch):
            self._toggle(self._caption(w), w, w.isChecked(), w.click)
        elif isinstance(w, Combo):
            self._combo(self._caption(w), w)
        elif isinstance(w, NumberInput):
            self._number(self._caption(w), w)
        elif isinstance(w, SliderRow):
            self.flush()
            self._slider(w)
        elif isinstance(w, ScreenPicker):
            self._screens(self._caption(w), w)
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            self._text(w)
        elif isinstance(w, ConfirmButton):
            self.flush()
            self.rows.append(Row("button", w.caption, desc=_desc(w, self.root), confirm=w.armed_text if w.isEnabled() else "",
                                 act=w.confirmed.emit if w.isEnabled() else None,
                                 key=str(w.property("ckey") or "")))
        elif isinstance(w, QPushButton) and self.cvalue is not None:
            armed = bool(w.property("armed"))
            value, self.cvalue = self.cvalue, None
            self.rows.append(Row("pick", self._caption(w), value=w.text() if armed else value or "—", desc=_desc(w, self.root),
                                 tone="warn" if armed else "", act=w.click if w.isEnabled() else None))
        elif isinstance(w, QPushButton):
            self.flush()
            self.rows.append(Row("button", w.text() or w.toolTip(), desc=_desc(w, self.root), act=self._button_act(w)))

    def _text(self, w: QLineEdit | QPlainTextEdit) -> None:
        """A text box: a row with its text; cross opens the editor (the shell), ``act`` flags a kept change as unsaved."""
        usable = w.isEnabled() and not w.isReadOnly()
        self.rows.append(Row("text", self._caption(w) or w.placeholderText() or _("Tekst"), value=shown_text(w), desc=_desc(w, self.root),
                             act=self._touched if usable else None, field=w))

    def _toggle(self, text: str, w: QWidget, on: bool, act: Callable[[], object]) -> None:
        run = act if w.property("cview") else self._mark(act)
        self.rows.append(Row("toggle", text, on=on, desc=_desc(w, self.root), act=run if w.isEnabled() else None))

    def _combo(self, text: str, cb: Combo) -> None:
        """A list: left / right pick the previous / next item (wrapping), as if it were chosen in the opened list."""
        def adj(step: int) -> None:
            n = cb.count()
            if n > 1:
                i = (cb.currentIndex() + step) % n
                cb.setCurrentIndex(i)
                cb.changed.emit(cb.itemData(i))
        run = adj if cb.property("cview") else self._mark_adj(adj)
        # a list's tooltip is the name of its item's icon: the value of an item without a text (a pad button), never the explanation
        self.rows.append(Row("value", text, value=cb.currentText() or cb.toolTip() or "—", desc=_desc(cb.parentWidget(), self.root),
                             adj=run if cb.isEnabled() else None))

    def _number(self, text: str, num: NumberInput) -> None:
        """A number: left / right change it by its step (more for a wide range)."""
        f = num.field
        self.rows.append(Row("value", text, value=f"{f.text()} {f.unit}".strip() if f.text() else "—", desc=_desc(num, self.root),
                             adj=self._mark_adj(lambda step: f.step_by(step * _bigger(f.lo, f.hi, f.step))) if num.isEnabled() else None))

    def _slider(self, sl: SliderRow) -> None:
        """A slider: left / right move it by a notch (more for a long one)."""
        s = sl.slider
        more = _bigger(s.minimum(), s.maximum(), 1)
        self.rows.append(Row("value", sl.title.text(), value=sl.val.text() or "—", desc=_desc(sl, self.root),
                             adj=self._mark_adj(lambda step: s.setValue(s.value() + step * more)) if sl.isEnabled() else None))

    def _screens(self, text: str, sp: ScreenPicker) -> None:
        """The console mode screen: left / right go through Automatic and the screens."""
        choices = sp.choices()
        ids = [c[0] for c in choices]
        cur = ids.index(sp.value()) if sp.value() in ids else 0

        def adj(step: int) -> None:
            sp.pick(ids[(cur + step) % len(ids)])
        self.rows.append(Row("value", text, value=choices[cur][1], desc=_desc(sp, self.root),
                             adj=self._mark_adj(adj) if len(ids) > 1 else None))


def page_rows(page: QWidget, owner: QWidget | None = None) -> list[Row]:
    """The rows of one page of the settings window (a scroll area around the page's content); ``owner`` is flagged by changes."""
    content = page.widget() if isinstance(page, QScrollArea) else page
    if content is None:
        return []
    b = _Builder(content, owner)
    b.walk(content)
    b.flush()
    return b.rows


def controls(page: QWidget) -> list[QWidget]:
    """The interactive controls the walk reaches on a page (for the test that no option is left out)."""
    content = page.widget() if isinstance(page, QScrollArea) else page
    out: list[QWidget] = []

    def visit(w: QWidget) -> None:
        if w.isHidden() or w.property("cskip"):
            return
        if isinstance(w, Columns):
            for item in w._items:
                visit(item)
        elif isinstance(w, (ToggleRow, Switch, Combo, NumberInput, SliderRow, ScreenPicker, QLineEdit, QPlainTextEdit, QAbstractButton)):
            out.append(w)
        elif (lay := w.layout()) is not None:
            for child in _widgets(lay):
                visit(child)
    if content is not None:
        visit(content)
    return out


def _widgets(lay: QLayout) -> Iterable[QWidget]:
    """The widgets of a layout in order, nested layouts included."""
    for i in range(lay.count()):
        item = lay.itemAt(i)
        if item is None:
            continue
        if (w := item.widget()) is not None:
            yield w
        elif (sub := item.layout()) is not None:
            yield from _widgets(sub)


def model(win: MainWindow) -> ConsoleSettings:
    """The settings window the Console layout reads and writes (made on first use, never shown)."""
    return win.settings_model()


def rows(win: MainWindow, index: int) -> list[Row]:
    """The rows of settings page ``index`` (the order of the window's tabs)."""
    dlg = model(win)
    return page_rows(dlg.tabs.page(index), dlg)


def begin(win: MainWindow) -> None:
    """The Settings tab is opened: load every option from the running configuration (what was edited but not saved is dropped)."""
    dlg = model(win)
    dlg.reload()
    dlg.setProperty("cdirty", False)
    dlg.setProperty("csaid", None)


def sync_ui(win: MainWindow) -> None:
    """A window preference was changed and saved outside the pages (rx_qt_cpages): show it there too.

    The pages keep what they loaded when the tab was opened, so the next Save would put the old value back.
    """
    dlg = win.settings_model_or_none()
    if dlg is not None and dlg.built():
        dlg.load_ui(rx_settings.cur.ui)


def stop(win: MainWindow) -> None:
    """The Console layout leaves the settings: stop the timers and the pick of a pad button; unsaved changes are dropped."""
    dlg = win.settings_model_or_none()
    if dlg is not None:
        dlg.sender_cfg.stop()
        if dlg.built():
            dlg._safety_timer.stop()
            if dlg._cap_timer.isActive():
                dlg._stop_capture()
        dlg.setProperty("cdirty", False)


def pairing_ended(win: MainWindow) -> None:
    """Show the outcome of a pairing on the Security page at once (its own timer is up to 150 ms late): the Pair row is back."""
    dlg = win.settings_model_or_none()
    if dlg is not None and dlg.built():
        dlg._pair_state()


def dirty(win: MainWindow) -> bool:
    """Whether an option was changed from the Console layout and not saved yet."""
    dlg = win.settings_model_or_none()
    return dlg is not None and bool(dlg.property("cdirty"))


def run(win: MainWindow, act: Callable[[], object]) -> tuple[str, str]:
    """Run a row's action; returns what the settings window said about it (a backup made, a failed restore) and the level, or ""."""
    dlg = model(win)
    dlg._status("")                 # only what this action says: the window's status line is not on the Console screen
    act()
    dlg.setProperty("csaid", dlg.status.text())
    return dlg.status.text(), str(dlg.status.property("level") or "")


def late(win: MainWindow) -> tuple[str, str]:
    """What the settings window said after the action had returned (the audio devices are listed in a thread), once; else ""."""
    dlg = win.settings_model_or_none()
    if dlg is None or (said := dlg.property("csaid")) is None or said == (text := dlg.status.text()):
        return "", ""
    dlg.setProperty("csaid", text)
    return text, str(dlg.status.property("level") or "")


def save(win: MainWindow) -> tuple[str, str]:
    """Save like the window's Save button; returns the message it showed and its level ("ok", "bad", or "" when it restarts)."""
    dlg = model(win)
    dlg._status("")                 # also the level: an earlier error must not be read as this Save's result
    dlg._save()
    dlg.setProperty("csaid", dlg.status.text())
    level = str(dlg.status.property("level") or "")
    if level != "bad":
        dlg.setProperty("cdirty", False)
    return dlg.status.text(), level
