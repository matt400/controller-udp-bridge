"""Receiver: the on-screen keyboard - which pads it holds, what it types and when it lets go (no Qt; rx_qt_osk is its window).

  target   the focus thread (rx_osk_focus) says the focus is in a text field: (shown, generation, rect, password)
  pads     while shown, every connected pad that may use it (rx_master "keyboard": the master by default; never without an HMAC
           key, never in the Test view or during pairing) and only with the console mode on - the keyboard holds those pads:
           the game gets a neutral state, shortcuts stop, the touchpad mouse keeps working (S.set_osk), rx_osk_input reads their raw inputs
  typing   SendInput with Unicode characters (rx_winapi.send_text), backspace / enter / space as plain keys; before every
           send the field must still be the one the keyboard was shown for (the focus thread's generation) and the window with
           the keyboard focus the same as at that time - otherwise nothing is sent. Typed text is never logged anywhere.
  letting go
           hidden (focus left the field, circle / PS, console mode off, feature off): each pad is handed back once all its
           inputs are up (the circle that closed it must not reach the game), at the latest after RELEASE_S

The pad is never trapped: the hold is renewed on every tick (WATCHDOG_S ahead) and the network thread lifts a hold that was not
renewed (a hung window thread - rx_padin); a focus thread silent for STALE_FOCUS_S hides the keyboard; a pad leaving drops it.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Final

import rx_console
import rx_master as master
import rx_pairing
import rx_state as S
import rx_winapi as W
from rx_buttons import TRIG_ON
from rx_osk_input import Action, OskInput
from rx_osk_rules import Target

WATCHDOG_S: Final = 1.0         # a hold the window thread did not renew this long is lifted by the network thread
RELEASE_S: Final = 1.0          # after hiding: a pad goes back when its inputs are up, at the latest after this
STALE_FOCUS_S: Final = 3.0      # the focus thread silent this long while shown (hung in a UIA call) = hide
HIDDEN: Final[Target] = (False, 0, None, False)
KEYS: Final = {"backspace": W.VK_BACK, "enter": W.VK_RETURN, "space": W.VK_SPACE}


def _watch_generation() -> int | None:
    """The focus thread's current field generation (None = no focus thread)."""
    import rx_osk_focus
    w = rx_osk_focus.watch
    return None if w is None else w.tracker.generation


def _watch_heartbeat() -> float | None:
    """When the focus thread last ran a pass (None = no focus thread)."""
    import rx_osk_focus
    w = rx_osk_focus.watch
    return None if w is None else w.heartbeat


def _watch_dismiss() -> None:
    """Tell the focus thread the keyboard was closed by hand (it stays closed until the focus moves to another field)."""
    import rx_osk_focus
    if (w := rx_osk_focus.watch) is not None:
        w.dismiss()


class Keyboard:
    """The keyboard's state on the window thread: the target, the held pads, the input logic."""

    def __init__(self, generation: Callable[[], int | None] = _watch_generation,
                 heartbeat: Callable[[], float | None] = _watch_heartbeat, dismiss: Callable[[], None] = _watch_dismiss) -> None:
        """Start hidden; generation / heartbeat / dismiss reach the focus thread (replaced in the tests)."""
        self.input = OskInput()
        self.target: Target = HIDDEN
        self.focus_hwnd = 0                     # the window with the keyboard focus when the target was taken
        self.held: list[int] = []               # the pads the keyboard drives now
        self.releasing: dict[int, float] = {}   # pad -> the latest time it goes back
        self._generation, self._heartbeat, self._dismiss = generation, heartbeat, dismiss
        self._dropped = False                   # "input dropped" already logged for this target

    @property
    def shown(self) -> bool:
        """The window should be visible: a text field has the focus and some pad drives the keyboard."""
        return self.target[0] and bool(self.held)

    @property
    def busy(self) -> bool:
        """The window's timer has work: shown or waiting for a field, or pads still being handed back."""
        return self.target[0] or bool(self.releasing)

    def on_focus(self, target: Target, now: float) -> None:
        """A new target from the focus thread (through the window's signal): show for a field, follow it, or hide."""
        was = self.target
        self.target = target
        if not target[0]:
            if was[0]:
                self._hide(now)
            return
        if not was[0] or target[1] != was[1]:   # shown now, or another field: this is the field input may go to
            self.focus_hwnd = W.focus_window()
            self._dropped = False
            if not was[0]:
                self.input.reset()

    def eligible(self, i: int) -> bool:
        """Pad i may drive the keyboard now (see the module docstring)."""
        return (S.alive[i] and not S.states[i].blocked and rx_console.is_on() and not rx_pairing.active()
                and master.allowed(i, "keyboard"))

    def tick(self, now: float) -> None:
        """One window tick: check the focus thread, take / let go of pads, feed their inputs, perform the actions."""
        if self.target[0] and (beat := self._heartbeat()) is not None and now - beat > STALE_FOCUS_S:
            print(f"Keyboard: focus watch silent for over {STALE_FOCUS_S:g} s - keyboard hidden")
            self.target = HIDDEN
            self._hide(now)
        pads = [i for i in range(len(S.states)) if self.eligible(i)] if self.target[0] else []
        for i in [i for i in self.held if i not in pads]:
            self._let_go(i, now)
        actions: list[Action] = []
        for i in pads:
            if i not in self.held:
                self.held.append(i)
                self.releasing.pop(i, None)
            S.set_osk(i, True, now + WATCHDOG_S)
            with S.lock:
                s = S.states[i]
                raw, sticks = s.raw, s.rawst
            actions += self.input.feed(i, now, raw, sticks)
        self._hand_back(now)
        for a in actions:
            self.perform(a, now)

    def perform(self, action: Action, now: float) -> None:
        """Close, or type into the field - only while it is still the field the keyboard was shown for."""
        kind, arg = action
        if kind == "close":
            self._dismiss()
            self.target = HIDDEN
            self._hide(now)
            return
        if not self._may_type():
            if not self._dropped:
                self._dropped = True
                print("Keyboard: the focus moved - input not sent")
            return
        if kind == "text":
            W.send_text(arg)                    # never logged: it may be a password
        else:
            W.send_keys(KEYS[arg])

    def _may_type(self) -> bool:
        """The target is shown, the focus thread still sees the same field and the focused window is the same one."""
        return self.target[0] and self._generation() == self.target[1] and W.focus_window() == self.focus_hwnd

    def _hide(self, now: float) -> None:
        """Hidden: every held pad starts going back, the input starts over next time."""
        for i in list(self.held):
            self._let_go(i, now)
        self.input.reset()

    def _let_go(self, i: int, now: float) -> None:
        """Stop driving the keyboard with pad i; it goes back to the game once its inputs are up (_hand_back)."""
        self.held.remove(i)
        self.input.forget(i)
        self.releasing[i] = now + RELEASE_S

    def _hand_back(self, now: float) -> None:
        """Give back the pads whose inputs are all up (or whose time ran out, or that left); keep holding the others."""
        for i, latest in list(self.releasing.items()):
            mask, hx, hy, lt, rt = S.states[i].raw
            idle = not (mask or hx or hy) and lt < TRIG_ON and rt < TRIG_ON
            if idle or now >= latest or not S.alive[i]:
                del self.releasing[i]
                S.set_osk(i, False)
            else:
                S.set_osk(i, True, now + WATCHDOG_S)

    def release_all(self) -> None:
        """Give every pad back at once (the window closing, the receiver shutting down)."""
        for i in [*self.held, *self.releasing]:
            S.set_osk(i, False)
        self.held.clear()
        self.releasing.clear()
        self.input.reset()
