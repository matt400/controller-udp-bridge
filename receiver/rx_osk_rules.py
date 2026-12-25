"""Receiver: the on-screen keyboard's text field rule and focus debounce (no Windows, no Qt: tested on Linux).

rx_osk_focus reads the focused control through Windows UI Automation into a FocusInfo; this module decides from it:

  verdict(info, own_pid)   does the control accept typed text (the rule below), with a short reason for the debug log
  FocusTracker             turns the stream of verdicts into "the keyboard is shown for this field" without flicker

The rule (checked against real controls with the tools/focus_probe.py prototype):
  - a disabled, non-focusable or read-only control never takes text; a control of this receiver's own process neither
    (its window is driven by the pad in TV mode - rx_qt_tv - and the keyboard's own window must not chase itself);
  - an Edit always does (a password box too: the keyboard is shown, what is typed is never logged or displayed);
  - any other type has to prove it is writable: a TextPattern and a ValuePattern that is not read-only (the Firefox
    address bar and the YouTube search box are ComboBoxes, a contenteditable box is a Group / Custom); a Document without
    a ValuePattern counts too (Notepad-like editors), a read-only Document is a web page;
  - Windows Terminal's TermControl (Text, no ValuePattern) stays hidden on purpose.
Field values are never read: FocusInfo has no place for one.

The tracker shows the keyboard after SHOW_DELAY_S and hides it HIDE_DELAY_S after the focus left text fields: typing in the
Start menu search moves the focus for a moment to a result (GridViewItem) or to CoreInput and back. A (0, 0, 0, 0) rectangle
(reported for a moment by the Start search box and a fresh Firefox page) is never used for placing the keyboard: the field's
last real rectangle stays. Closing the keyboard by hand (dismiss) lasts until the field is clicked again, the focus moves to another
text field, or leaves text fields for longer than the hide delay.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

Rect = tuple[int, int, int, int]                  # (left, top, right, bottom) in physical screen pixels, as UIA reports it
FieldKey = tuple[int, tuple[int, ...]]            # (process id, UIA runtime id): the identity of one field
Target = tuple[bool, int, Rect | None, bool]      # what the window gets: (shown, generation, the field's rect, a password field)

# UIA control type ids (UIA_*ControlTypeId)
BUTTON: Final = 50000
COMBOBOX: Final = 50003
EDIT: Final = 50004
HYPERLINK: Final = 50005
LIST_ITEM: Final = 50007
TEXT: Final = 50020
CUSTOM: Final = 50025
GROUP: Final = 50026
DOCUMENT: Final = 50030
WINDOW: Final = 50032
PANE: Final = 50033
TYPE_NAMES: Final = {BUTTON: "Button", COMBOBOX: "ComboBox", EDIT: "Edit", HYPERLINK: "Hyperlink", LIST_ITEM: "ListItem",
                     TEXT: "Text", CUSTOM: "Custom", GROUP: "Group", DOCUMENT: "Document", WINDOW: "Window", PANE: "Pane"}

SHOW_DELAY_S: Final = 0.05      # a text field keeps the focus this long before the keyboard shows (skips a focus passing through)
STALE_FOCUS_S: Final = 3.0      # the focus thread silent this long while shown (hung in a UIA call): the window hides the keyboard
HIDE_DELAY_S: Final = 0.25      # the focus is away from text fields this long before the keyboard hides (Start search flicker)


@dataclass(frozen=True, slots=True)
class FocusInfo:
    """What UI Automation tells about the focused control; deliberately without its value.

    Attributes:
        control_type: The UIA control type id (EDIT, COMBOBOX...).
        class_name: The UIA class name (RichEditBox, TermControl...): debug log only.
        name: The control's accessible name: debug log only (it may hold a page title); empty when debug logging is off.
        pid: The owning process.
        enabled: IsEnabled.
        focusable: IsKeyboardFocusable.
        password: IsPassword: the keyboard shows, typed characters are never logged or displayed.
        readonly: ValuePattern.IsReadOnly; None = the control has no ValuePattern.
        has_text: The control has a TextPattern.
        rect: The bounding rectangle; (0, 0, 0, 0) = not known right now.
        runtime_id: The UIA runtime id (stable for the field while it lives); empty = not available.
    """

    control_type: int
    class_name: str
    name: str
    pid: int
    enabled: bool
    focusable: bool
    password: bool
    readonly: bool | None
    has_text: bool
    rect: Rect
    runtime_id: tuple[int, ...] = ()

    @property
    def key(self) -> FieldKey:
        """The identity of the field: the same control keeps it while its rectangle or name change."""
        return self.pid, self.runtime_id or (self.control_type, hash(self.class_name))


def valid_rect(r: Rect | None) -> bool:
    """Tell whether a rectangle has an area (UIA reports (0, 0, 0, 0) for a field it cannot place right now)."""
    return r is not None and r[2] > r[0] and r[3] > r[1]


def verdict(f: FocusInfo | None, own_pid: int) -> tuple[bool, str]:
    """Tell whether the focused control accepts typed text, with the reason (short English words for the debug log)."""
    if f is None:
        return False, "no focus"
    if f.pid == own_pid:
        return False, "own window"
    if not f.enabled:
        return False, "disabled"
    if not f.focusable:
        return False, "not focusable"
    if f.readonly is True:
        return False, "read-only"
    if f.control_type == EDIT:
        return True, "edit"
    if not f.has_text:
        return False, "no text pattern"
    if f.readonly is False:
        return True, "writable text"
    if f.control_type == DOCUMENT:
        return True, "document"
    return False, "not proven writable"


def accepts_text(f: FocusInfo | None, own_pid: int = 0) -> bool:
    """Tell whether the focused control accepts typed text (see verdict)."""
    return verdict(f, own_pid)[0]


def describe(f: FocusInfo | None) -> str:
    """One debug log line about a control (the name included: the caller logs it only in debug mode); never a value."""
    if f is None:
        return "nothing focused"
    kind = TYPE_NAMES.get(f.control_type, str(f.control_type))
    return (f"{kind:<9} class={f.class_name!r} name={f.name[:40]!r} pid={f.pid} readonly={f.readonly} text={f.has_text} "
            f"password={f.password} rect={f.rect}")


class FocusTracker:
    """The keyboard's target field from a stream of focus verdicts: shown after SHOW_DELAY_S, hidden after HIDE_DELAY_S.

    feed() is called with every focus reading, tick() turns the pending delays into changes. Single-threaded (the
    focus thread of rx_osk_focus owns it); others see a published copy.
    """

    __slots__ = ("_away_since", "_cand", "_cand_at", "_dismissed", "_dismissed_rect", "_hide_at",
                 "generation", "hide_s", "rect", "show_s", "target")

    def __init__(self, show_s: float = SHOW_DELAY_S, hide_s: float = HIDE_DELAY_S) -> None:
        """Start hidden; show_s / hide_s are the delays described in the class docstring."""
        self.show_s, self.hide_s = show_s, hide_s
        self.target: FocusInfo | None = None      # the field the keyboard is shown for; None = hidden
        self.rect: Rect | None = None             # the target's last real rectangle (None = never known)
        self.generation = 0                       # grows on every target change: input meant for one field never reaches another
        self._cand: FocusInfo | None = None       # a text field waiting for SHOW_DELAY_S
        self._cand_at = 0.0
        self._hide_at: float | None = None        # the focus left text fields: hide at this time
        self._away_since: float | None = None     # since when the focus is away from text fields
        self._dismissed: FieldKey | None = None   # closed by hand for this field
        self._dismissed_rect: Rect | None = None  # where that field is: a click in it reopens the keyboard

    @property
    def visible(self) -> bool:
        """The keyboard is shown (for self.target)."""
        return self.target is not None

    def snapshot(self) -> Target:
        """An immutable copy for another thread: (shown, generation, rect, password field)."""
        t = self.target
        return t is not None, self.generation, self.rect, t is not None and t.password

    def feed(self, info: FocusInfo | None, accepts: bool, now: float) -> None:
        """Take one focus reading with its verdict (accepts); changes take effect in tick()."""
        if info is None or not accepts:
            self._cand = None
            if self._away_since is None:
                self._away_since = now
            if self.target is not None and self._hide_at is None:
                self._hide_at = now + self.hide_s
            return
        self._away_since = self._hide_at = None
        key = info.key
        if self.target is not None and self.target.key == key:
            self.target, self._cand = info, None          # the same field: its rectangle (a moved window) or flags changed
            if valid_rect(info.rect):
                self.rect = info.rect
            return
        if self._dismissed == key:
            self._cand = None                             # closed by hand: stays closed until clicked or left
            if valid_rect(info.rect):
                self._dismissed_rect = info.rect
            return
        self._dismissed = None                            # another text field: a manual close no longer applies
        if self._cand is None or self._cand.key != key:
            self._cand_at = now
        self._cand = info

    def tick(self, now: float) -> bool:
        """Apply the delays that have run out; True when the target changed (shown, hidden or another field)."""
        if self._dismissed is not None and self._away_since is not None and now - self._away_since >= self.hide_s:
            self._dismissed = None                        # the focus really left the closed field
        if self._hide_at is not None and now >= self._hide_at:
            self._hide()
            return True
        cand = self._cand
        if cand is not None and now - self._cand_at >= self.show_s:
            self.target, self._cand = cand, None
            self.rect = cand.rect if valid_rect(cand.rect) else None
            self.generation += 1
            return True
        return False

    def next_deadline(self) -> float | None:
        """When tick() has something to do next (None = nothing pending)."""
        times = [t for t in (self._hide_at, self._cand_at + self.show_s if self._cand is not None else None) if t is not None]
        if self._dismissed is not None and self._away_since is not None:
            times.append(self._away_since + self.hide_s)
        return min(times) if times else None

    def dismiss(self) -> bool:
        """Close the keyboard by hand (circle): it stays closed until the focus moves to another field; True when it was shown."""
        if self.target is None:
            return False
        self._dismissed, self._dismissed_rect = self.target.key, self.rect
        self._hide()
        return True

    def click(self, x: int, y: int) -> bool:
        """A mouse click at (x, y): inside the field closed by hand it may show again; True when it will."""
        r = self._dismissed_rect
        if self._dismissed is None or r is None or not (r[0] <= x < r[2] and r[1] <= y < r[3]):
            return False
        self._dismissed = None
        return True

    def reset(self) -> bool:
        """Hide and forget everything (the feature switched off, the console mode off); True when it was shown."""
        was = self.target is not None
        if was:
            self._hide()
        self._cand = self._away_since = self._dismissed = None
        return was

    def _hide(self) -> None:
        """Drop the target (a new generation: nothing typed for the old field can be sent any more)."""
        self.target = self.rect = self._hide_at = None
        self.generation += 1
