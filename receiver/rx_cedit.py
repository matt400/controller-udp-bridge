"""Receiver: the text being typed in the Console layout - what the on-screen keyboard's actions do to one line of text (no Qt).

The keyboard's logic (rx_osk_input) turns pad buttons into actions; the Windows keyboard sends them to another program's field,
this module applies them to a string the Console layout keeps itself. Enter confirms, the close action cancels, and nothing is
ever logged: the line may be a path or an address.
"""
from __future__ import annotations

from typing import Final

from rx_osk_input import Action

MAX_LEN: Final = 256
DONE, CANCEL = "done", "cancel"


class LineEdit:
    """One line of text with a length limit."""

    __slots__ = ("text", "start", "max_len")

    def __init__(self, text: str = "", max_len: int = MAX_LEN) -> None:
        """Start from ``text`` (what the field holds now)."""
        self.text = text[:max_len]
        self.start = self.text
        self.max_len = max_len

    @property
    def changed(self) -> bool:
        """Whether the line differs from what it started as."""
        return self.text != self.start

    def apply(self, actions: list[Action]) -> str | None:
        """Perform the keyboard's actions in order; DONE after Enter, CANCEL after close, None while typing goes on."""
        for kind, arg in actions:
            if kind == "close":
                return CANCEL
            if kind == "text":
                self.text = (self.text + "".join(c for c in arg if c.isprintable()))[: self.max_len]
            elif arg == "backspace":
                self.text = self.text[:-1]
            elif arg == "space":
                self.text = (self.text + " ")[: self.max_len]
            elif arg == "enter":
                return DONE
        return None
