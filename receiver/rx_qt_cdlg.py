"""Receiver window: the settings of the Console layout - the controls of the settings window's pages as big rows.

The settings window (``rx_qt_console.ConsoleSettings``) stays the one place that knows the options: how they are loaded, checked
and saved. The Console layout keeps one such window as a model that is never shown (``model``), walks the widgets of a page in
their layout order and turns each into a row of the single column: a switch -> a toggle row, a list / a number / a slider ->
a ``‹ value ›`` row, a button -> a button row (a ``ConfirmButton`` keeps its second press), a segmented switch -> a value row
over its options. A caption label before a control becomes its caption, a section title a heading, a visible status line an info
line; the explanation under the list is the control's tooltip (or its section's). A text box (one line, or a list of lines)
becomes a ``text`` row with its text (a list: the number of entries) in a chip; the shell opens an editor over it with the
on-screen keyboard (rx_qt_ctext) and puts the text back into the box.
Nothing is stored here: a row's action is a call on the widget, so a change reaches the options exactly like a click in the
window, and ``save`` is that window's own Save. The one thing kept is a flag on the model window, ``cdirty``: set when a row
that changes an option (a switch, a value, a button marked ``cedits``) was used or a picked button / colour arrived, cleared by
loading or saving, read by the shell to warn about unsaved changes. A control marked ``cview`` only chooses what the page shows.
``ckey`` tells buttons with the same text apart (the Restore of each backup): only the pressed one waits for its second press.
A situation of the console mode (``SceneCard``) is one ``scene`` row with its map. Folded sections are left out: from the couch only
what is changed often is listed.
"""
from __future__ import annotations

from collections.abc import Iterable
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, cast

from PySide6.QtWidgets import (QAbstractButton, QLabel, QLayout, QLayoutItem, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
                               QWidget)

from rx_i18n import _
from rx_qt_cpages import Row
from rx_qt_ctext import shown_text
from rx_qt_number import NumberInput
from rx_qt_form import Row as FormRow, _Option
from rx_qt_glyphs import KeyLabel
from rx_qt_scenes import SceneCard
from rx_qt_widgets import Combo, ConfirmButton, Segmented, SliderRow, Switch, ToggleRow, tip_text

if TYPE_CHECKING:
    from rx_qt import MainWindow
    from rx_qt_console import ConsoleSettings

STEPS_PER_PRESS = 40         # a range wider than this many steps moves by more than one step per press (a held D-pad repeats)
CONTROLS = (ToggleRow, Switch, Combo, NumberInput, SliderRow, Segmented, QLineEdit, QPlainTextEdit, QAbstractButton)     # one row each
LEVEL_TONES = {"warn": "warn", "bad": "bad", "ok": "ok"}


def _desc(w: QWidget, root: QWidget) -> str:
    """The explanation of a control: its own (a visible description or a tooltip), else the nearest container's up to ``root``."""
    node: QWidget | None = w
    while node is not None and node is not root:
        if text := node.property("cdesc") or tip_text(node):
            return str(text)
        node = node.parentWidget()
    return ""


def _raw(lb: QLabel) -> str:
    """A label's text, with the pad buttons in brackets where it has any."""
    return lb.raw.strip() if isinstance(lb, KeyLabel) else lb.text().strip()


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

    # ---------- walking ----------
    def walk(self, w: QWidget) -> None:
        """Visit ``w``: a control becomes a row, a container is walked into."""
        if w.isHidden() or w.property("cskip"):
            return
        if isinstance(w, QLabel):
            self._label(w)
        elif isinstance(w, SceneCard):
            self._scene(w)
        elif isinstance(w, FormRow):
            if not w.control.property("cskip"):
                self.flush()
                self.pending = w.title
                self.walk(w.control)
                self.flush()
        elif isinstance(w, CONTROLS):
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
        text = _raw(lb)
        if not text or lb.property("note"):
            return
        self.flush()
        if lb.property("role") == "h2":
            self.rows.append(Row("title", text.lstrip("0123456789. ")))      # the steps are numbered in the window only
        else:
            self.pending = lb

    def flush(self) -> None:
        """A caption that no control took is text: a row for each of its lines (a row has room for two, wrapped)."""
        lb, self.pending = self.pending, None
        if lb is not None:
            tone = LEVEL_TONES.get(str(lb.property("level") or ""), "")
            self.rows += [Row("info", line.strip(), tone=tone) for line in _raw(lb).splitlines() if line.strip()]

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
            text, self.pending = _raw(self.pending), None
            return text
        return str(w.property("ccaption") or "")

    # ---------- controls ----------
    def _control(self, w: QWidget) -> None:
        """One control as a row."""
        if isinstance(w, ToggleRow):
            self.flush()
            self._toggle(_raw(w.title), w, w.isChecked(), w.toggle)
        elif isinstance(w, Switch):
            self._toggle(self._caption(w), w, w.isChecked(), w.click)
        elif isinstance(w, Combo):
            self._combo(self._caption(w), w)
        elif isinstance(w, NumberInput):
            self._number(self._caption(w), w)
        elif isinstance(w, SliderRow):
            self.flush()
            self._slider(w)
        elif isinstance(w, Segmented):
            self._segments(self._caption(w), w)
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            self._text(w)
        elif isinstance(w, QPushButton):
            self._button(w)

    def _button(self, w: QPushButton) -> None:
        """A button: what it is for, and its text as the value; without a caption the text itself."""
        caption = self._caption(w)
        sure = isinstance(w, ConfirmButton)
        text = w.caption if isinstance(w, ConfirmButton) else w.text() or w.toolTip()
        act = (w.confirmed.emit if w.isEnabled() else None) if isinstance(w, ConfirmButton) else self._button_act(w)
        self.rows.append(Row("button", caption or text, value=text if caption else "", desc=_desc(w, self.root), act=act,
                             confirm=w.armed_text if isinstance(w, ConfirmButton) and w.isEnabled() else "",
                             key=str(w.property("ckey") or "") if sure else ""))

    def _scene(self, card: SceneCard) -> None:
        """A situation of the console mode: left / right go through its pictures, after cross through its sounds.

        A lost pad has its three options instead; what they need (the picture and sound chosen apart, the waiting time) follows.
        """
        dlg = cast("ConsoleSettings", self.owner)
        shown, result, options = dlg.couch_scene(card.key)
        part = "mode" if options else str(dlg.property("cpart") or "picture")
        name = f"scene {card.key}"

        def other() -> None:
            dlg.setProperty("cpart", "picture" if part == "sound" else "sound")
        self.rows.append(Row("scene", card.title, value="" if options else part, look=shown, result=result, options=options, key=name,
                             desc="", act=None if options else other, adj=self._mark_adj(partial(dlg.couch_step, card.key, part))))
        if not options or dlg.pad_lost.value() == "stay":
            return
        if dlg.pad_lost.value() == "own":
            for which, text, said in (("picture", _("Obraz po rozłączeniu pada"), result[0]),
                                      ("sound", _("Dźwięk po rozłączeniu pada"), result[1])):
                self.rows.append(Row("value", text, value=said, key=f"{name} {which}",
                                     adj=self._mark_adj(partial(dlg.couch_step, card.key, which))))
        self._combo(_("Poczekaj, czy pad nie wróci"), dlg.timeout)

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
                             adj=run if cb.isEnabled() else None, key=str(cb.property("ckey") or "")))

    def _number(self, text: str, num: NumberInput) -> None:
        """A number: left / right change it by its step (more for a wide range)."""
        f = num.field
        self.rows.append(Row("value", text, value=f"{f.text()} {f.unit}".strip() if f.text() else "—", desc=_desc(num, self.root),
                             adj=self._mark_adj(lambda step: f.step_by(step * _bigger(f.lo, f.hi, f.step))) if num.isEnabled() else None,
                             number=True))

    def _slider(self, sl: SliderRow) -> None:
        """A slider: left / right move it by a notch (more for a long one)."""
        s = sl.slider
        more = _bigger(s.minimum(), s.maximum(), 1)
        self.rows.append(Row("value", _raw(sl.title), value=sl.val.text() or "—", desc=_desc(sl, self.root),
                             adj=self._mark_adj(lambda step: s.setValue(s.value() + step * more)) if sl.isEnabled() else None, number=True))

    def _segments(self, text: str, seg: Segmented) -> None:
        """A choice: left / right go through its options (wrapping).

        The mode button has one option that waits for a press on the pad; passing it would take the next press for the answer, so that
        one is on cross.
        """
        listen = seg.buttons.get("") if seg.property("clisten") else None
        keys = [k for k, b in seg.buttons.items() if b is not listen]

        def adj(step: int) -> None:
            now = seg.value()
            key = keys[(keys.index(now) + step) % len(keys)] if now in keys else keys[0 if step > 0 else -1]
            seg.set(key)
            seg.changed.emit(key)
        run = adj if seg.property("cview") else self._mark_adj(adj)
        b = seg.buttons[seg.value()]
        self.rows.append(Row("value", text, value=b.raw if isinstance(b, _Option) else b.text(), desc=_desc(seg, self.root),
                             adj=run if seg.isEnabled() else None, act=listen.click if listen is not None and seg.isEnabled() else None,
                             key=str(seg.property("ckey") or "")))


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
        if isinstance(w, FormRow) and w.control.property("cskip"):
            return
        if isinstance(w, (SceneCard, *CONTROLS)):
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
    out = page_rows(dlg.tabs.page(index), dlg)
    if dlg.tabs.page(index) is dlg.console_page:
        act = dlg.test_btn.click if dlg.test_btn.isEnabled() else None
        out.append(Row("button", _("Sprawdź te ustawienia"), value=dlg.test_btn.text(), act=act, key="test",
                       desc=_("Włącza tryb konsoli na chwilę, potem wraca.")))
    return out


def begin(win: MainWindow) -> None:
    """The Settings tab is opened: load every option from the running configuration (what was edited but not saved is dropped)."""
    dlg = model(win)
    dlg.reload()
    dlg.open_lists()
    dlg.setProperty("cdirty", False)
    dlg.setProperty("cpart", None)
    dlg.setProperty("csaid", None)


def stop(win: MainWindow) -> None:
    """The Console layout leaves the settings: stop the timers and the pick of a pad button; unsaved changes are dropped."""
    dlg = win.settings_model_or_none()
    if dlg is not None:
        dlg.sender_cfg.stop()
        if dlg.built():
            for timer in (dlg._safety_timer, dlg._screens_timer, dlg._changes_timer):
                timer.stop()
            if dlg._cap_timer.isActive():
                dlg._stop_capture()
        dlg.setProperty("cdirty", False)


def pairing_ended(win: MainWindow) -> None:
    """Show the outcome of a pairing on the Security page at once (its own timer is up to 150 ms late): the Pair row is back."""
    dlg = win.settings_model_or_none()
    if dlg is not None and dlg.built():
        dlg._pair_state()


def idle_text(win: MainWindow) -> str:
    """When a pad that is not used switches itself off, for the column beside the situations."""
    minutes = model(win).idle_minutes()
    if minutes is None:
        return _("Zależy od nadajnika")
    return _("Po {n} min bez ruchu").format(n=f"{minutes:g}") if minutes > 0 else _("Nigdy")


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
    """Save like the window's Save button; returns what it said (the count in its bottom bar says "saved") and the level: "ok" / "bad"."""
    dlg = model(win)
    dlg._status("")                 # also the level: an earlier error must not be read as this Save's result
    dlg._save()
    dlg.setProperty("csaid", dlg.status.text())
    level = str(dlg.status.property("level") or "")
    if level != "bad":
        dlg.setProperty("cdirty", False)
    return (dlg.status.text(), level) if dlg.status.text() else (dlg.count_note.text(), "ok")
