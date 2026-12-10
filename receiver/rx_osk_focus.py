"""Receiver: the on-screen keyboard's focus watch - which control has the keyboard focus (Windows UI Automation).

One background thread ("keyboard focus") owns everything UIA: it initialises COM for itself as MTA (UIA event handlers on
an STA thread would need a message pump), creates the IUIAutomation object and registers a FocusChangedEventHandler. The
handler only wakes the thread (UIA calls it on its own thread and wants it back at once); the thread then reads the focused
element itself. Reading it is a cross-process call of 2-40 ms, so it never runs on the Qt or the network thread.

  events    the thread re-reads the focus on every FocusChanged event, and every IDLE_S anyway (a missed event)
  polling   without the event handler (registration refused) every POLL_S - the fallback
  shown     while the keyboard is shown the focused field is re-read every POLL_S: its window may move
  inactive  the feature off (console.json keyboard), the console mode off and no debug: nothing is read, and after
            CLOSE_AFTER_S the UIA objects and the handler are released too - a registered FocusChanged handler makes every
            program send its focus events to the receiver, so it exists only while the keyboard can be used
  own window  the receiver's own window in the foreground is recognised from the window handle, without UIA: a UIA client
            reading its own process waits on its own window thread (Qt, the UIA provider), which Microsoft warns can deadlock

What it decides is rx_osk_rules' (verdict + FocusTracker); the result goes to on_change (the window connects a Qt signal
there: never a direct call into Qt from this thread). UIA timeouts (IUIAutomation2) keep a hung target program from
hanging the thread for long; `heartbeat` lets a watchdog see that the thread still runs.

The debug mode (receiver.toml osk_debug) logs the verdict of every new focused control, with its type, class and name, and
works with the console mode off too, so the detection can be tested on the desktop. Without it nothing about the controls
is logged: their names can be page titles. Field values are never read.
"""
from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from typing import Any, Final, Protocol

import rx_console
import rx_events as ev
import rx_state as S
import rx_winapi as W
from rx_config import C
from rx_i18n import _
from rx_osk_rules import FocusInfo, FocusTracker, Target, describe, verdict

POLL_S: Final = 0.15            # the fallback polling period, and the re-read period while the keyboard is shown
IDLE_S: Final = 1.0             # with the event handler: a re-read this often anyway
INACTIVE_S: Final = 0.5         # how often an inactive watch looks whether it should start
CLOSE_AFTER_S: Final = 5.0      # inactive this long: UIA released (the handler unregistered, COM uninitialised)
UIA_TIMEOUT_MS: Final = 1000    # IUIAutomation2 connection / transaction timeout: a hung program answers no slower than this
VALUE_PATTERN: Final = 10002    # UIA_ValuePatternId
TEXT_PATTERN: Final = 10014     # UIA_TextPatternId


class Reader(Protocol):
    """The focus source: UIA on Windows, a script in the tests."""

    events: bool                # FocusChanged events wake the thread (False = polling only)

    def read(self, names: bool) -> FocusInfo | None:
        """Read the focused control (names: also its accessible name - debug only); None = nothing focused."""

    def close(self) -> None:
        """Unregister the handler and release the COM objects (on the thread that created them)."""


ReaderFactory = Callable[[Callable[[], None]], Reader]   # made with the wake-up callback for its event handler


def active() -> bool:
    """The watch should read the focus: the keyboard is on in console.json and the console mode is on (or debug logging)."""
    ctl = rx_console.ctl
    return ctl is not None and ctl.cfg.keyboard and (rx_console.is_on() or bool(getattr(C, "OSK_DEBUG", False)))


class FocusWatch:
    """The focus thread's state: the tracker, the debug log and what is published to the window."""

    def __init__(self, factory: ReaderFactory, on_change: Callable[[Target], None] | None = None,
                 is_active: Callable[[], bool] = active, own_foreground: Callable[[], bool] | None = None) -> None:
        """Set up the watch.

        factory builds the reader on the thread; on_change gets a snapshot of the target after every change (on this thread:
        the window connects a Qt signal's emit, nothing else may be done there).
        """
        self.factory, self.on_change, self.is_active = factory, on_change, is_active
        self.own_foreground = own_foreground or self._own_foreground
        self.reader: Reader | None = None     # opened when the watch becomes active, closed after CLOSE_AFTER_S inactive
        self.unavailable = False              # opening UIA failed: the keyboard stays off (logged once)
        self._inactive_since: float | None = None
        self.tracker = FocusTracker()
        self.wake = threading.Event()
        self.heartbeat = time.monotonic()     # the last loop pass (a watchdog compares it with the clock)
        self.own_pid = os.getpid()
        self._last_line = ""                  # the debug log writes a control only when it changes
        self._errors = 0
        self._dismiss = False                 # circle on the pad asked to close the keyboard (done on the focus thread)
        self._sent: Target = self.tracker.snapshot()   # the last snapshot given to on_change

    def run(self) -> None:
        """The thread body: step until S.stop, then release UIA (on this thread, where COM was initialised)."""
        try:
            while not S.stop.is_set():
                self.wake.clear()             # before the read: an event during it makes the wait return at once
                self.wake.wait(self.step(time.monotonic()))
        finally:
            self._close()

    def step(self, now: float) -> float:
        """One pass: read the focus (when active), feed the tracker, publish a change; returns how long to wait for the next one."""
        self.heartbeat = now
        if not self.is_active() or self.unavailable:
            self.tracker.reset()
            self._publish("inactive")
            self._last_line = ""
            if self._inactive_since is None:
                self._inactive_since = now
            elif self.reader is not None and now - self._inactive_since >= CLOSE_AFTER_S:
                self._close()
            return INACTIVE_S
        self._inactive_since = None
        reader = self.reader or self._open()
        if reader is None:
            return INACTIVE_S
        debug = bool(getattr(C, "OSK_DEBUG", False))
        t0 = time.perf_counter()
        if self.own_foreground():             # the receiver's own window: no UIA call into our own process
            info, ok, why = None, False, "own window"
        else:
            info = self._read(reader, debug)
            ok, why = verdict(info, self.own_pid)
        took = (time.perf_counter() - t0) * 1000
        if debug:
            self._log(info, ok, why, took)
        self.tracker.feed(info, ok, now)
        if self._dismiss:
            self._dismiss = False
            self.tracker.dismiss()
        self.tracker.tick(now)
        self._publish("focus")
        return self._wait(reader, now)

    def dismiss(self) -> None:
        """Circle on the pad: close the keyboard until the focus moves to another field; any thread (the tracker is the focus thread's)."""
        self._dismiss = True
        self.wake.set()

    def _open(self) -> Reader | None:
        """Create the reader (UIA) on this thread; a failure is logged once and keeps the keyboard off."""
        try:
            self.reader = self.factory(self.wake.set)
        except Exception as e:  # noqa: BLE001 - comtypes import / COM / GetModule can fail in many ways: the keyboard is off then
            self.unavailable = True
            print(f"Keyboard: UI Automation unavailable ({e!r}) - on-screen keyboard off")
            ev.warn(_("Klawiatura ekranowa: brak UI Automation ({err}) - klawiatura wyłączona").format(err=repr(e)))
            return None
        print(f"Keyboard: focus watch on ({'UI Automation events' if self.reader.events else 'polling'})")
        return self.reader

    def _close(self) -> None:
        """Release the reader: the handler unregistered, the COM objects freed (the watch went inactive, or shutdown)."""
        if (reader := self.reader) is None:
            return
        self.reader = None
        try:
            reader.close()
        except Exception as e:  # noqa: BLE001 - COM at release: nothing more to do about it, the next open starts clean
            print(f"Keyboard: closing UI Automation failed ({e!r})")
        print("Keyboard: focus watch off (UI Automation released)")

    def _own_foreground(self) -> bool:
        """The foreground window belongs to this process (the receiver's window, or the keyboard's own)."""
        return W.foreground_pid() == self.own_pid

    def _read(self, reader: Reader, debug: bool) -> FocusInfo | None:
        """Read the focused control; an error (the element vanished, a timeout) counts as nothing focused."""
        try:
            info = reader.read(debug)
        except Exception as e:  # noqa: BLE001 - COMError / ValueError (a NULL element) / a UIA timeout: the focus is unknown
            self._errors += 1
            if debug or self._errors == 1:
                print(f"Keyboard: focus read failed: {e!r}")
            return None
        self._errors = 0
        return info

    def _wait(self, reader: Reader, now: float) -> float:
        """The wait before the next pass: short while shown, pending or polling; never past a pending delay of the tracker."""
        t = self.tracker
        wait = POLL_S if not reader.events or t.visible else IDLE_S
        if (deadline := t.next_deadline()) is not None:
            wait = min(wait, max(0.0, deadline - now))
        return wait

    def _log(self, info: FocusInfo | None, ok: bool, why: str, took: float) -> None:
        """Debug: one line per newly focused control (a re-read of the same one is not repeated)."""
        line = f"{'SHOW' if ok else 'hide'} ({why}) {describe(info)}"
        if line != self._last_line:
            self._last_line = line
            print(f"Keyboard focus: {took:5.1f} ms  {line}")

    def _publish(self, why: str) -> None:
        """Hand a changed target (shown / hidden / another field / a moved field) to on_change; debug logs show and hide."""
        snap = self.tracker.snapshot()
        if snap == self._sent:
            return
        if snap[1] != self._sent[1] and getattr(C, "OSK_DEBUG", False):
            print(f"Keyboard: {'show' if snap[0] else 'hide'} ({why}), generation {snap[1]}, rect {snap[2]}")
        self._sent = snap
        if (cb := self.on_change) is not None:
            cb(snap)


# ---------------- Windows: UI Automation through comtypes ----------------
def _init_mta(comtypes: Any) -> None:
    """Initialise COM on this thread as MTA.

    Importing comtypes initialises COM on the importing thread as STA; when that was this thread, MTA is refused
    (RPC_E_CHANGED_MODE). That STA init is undone first, then MTA is asked for again. An STA would never get the UIA
    events: this thread waits on an Event and pumps no messages.
    """
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except OSError:
        comtypes.CoUninitialize()
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)


class UiaReader:
    """The focused control through IUIAutomation (comtypes, the wrappers generated from UIAutomationCore.dll)."""

    def __init__(self, wake: Callable[[], None]) -> None:
        """Initialise COM as MTA on this thread, create IUIAutomation, set its timeouts and register the focus handler."""
        import comtypes
        from comtypes.client import CreateObject, GetModule
        _init_mta(comtypes)
        self._com = comtypes
        self._handler: Any = None
        try:
            GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient
            self._uia = uia = UIAutomationClient
            self._auto: Any = CreateObject(uia.CUIAutomation, interface=uia.IUIAutomation)
        except BaseException:
            comtypes.CoUninitialize()
            raise
        self._timeouts()
        self.events = self._subscribe(wake)

    def _timeouts(self) -> None:
        """Shorter UIA timeouts (Windows 8+): a hung program blocks a read for UIA_TIMEOUT_MS, not the default 20 s."""
        try:
            a2 = self._auto.QueryInterface(self._uia.IUIAutomation2)
            a2.ConnectionTimeout = UIA_TIMEOUT_MS
            a2.TransactionTimeout = UIA_TIMEOUT_MS
        except Exception as e:  # noqa: BLE001 - COMError / AttributeError: an older UIA, the defaults stay
            print(f"Keyboard: UIA timeouts not set ({e!r})")

    def _subscribe(self, wake: Callable[[], None]) -> bool:
        """Register a FocusChangedEventHandler that only calls wake(); False = refused (the thread polls)."""
        from comtypes import COMObject
        uia = self._uia

        class Handler(COMObject):  # type: ignore[misc]  # comtypes is untyped
            _com_interfaces_ = [uia.IUIAutomationFocusChangedEventHandler]   # noqa: RUF012 - the comtypes declaration

            def HandleFocusChangedEvent(self, sender: Any) -> None:  # noqa: N802 - the COM method name
                wake()

        try:
            handler = Handler()
            self._auto.AddFocusChangedEventHandler(None, handler)
        except Exception as e:  # noqa: BLE001 - COMError: no events, polling instead
            print(f"Keyboard: focus events unavailable ({e!r}) - polling every {POLL_S:g} s")
            return False
        self._handler = handler
        return True

    def read(self, names: bool) -> FocusInfo | None:
        """Read the focused element: type, flags, patterns, rectangle and runtime id - never its value."""
        el = self._auto.GetFocusedElement()
        if not el:
            return None
        value = el.GetCurrentPattern(VALUE_PATTERN)
        readonly = bool(value.QueryInterface(self._uia.IUIAutomationValuePattern).CurrentIsReadOnly) if value else None
        r = el.CurrentBoundingRectangle
        try:
            runtime_id = tuple(int(x) for x in (el.GetRuntimeId() or ()))
        except (TypeError, ValueError):
            runtime_id = ()
        control_type = int(el.CurrentControlType)
        return FocusInfo(
            control_type=control_type,
            class_name=el.CurrentClassName or "",
            name=(el.CurrentName or "") if names else "",
            pid=int(el.CurrentProcessId),
            enabled=bool(el.CurrentIsEnabled),
            focusable=bool(el.CurrentIsKeyboardFocusable),
            password=bool(el.CurrentIsPassword),
            readonly=readonly,
            has_text=bool(el.GetCurrentPattern(TEXT_PATTERN)),
            rect=(int(r.left), int(r.top), int(r.right), int(r.bottom)),
            runtime_id=runtime_id,
        )

    def close(self) -> None:
        """Unregister the handler and release the COM objects before CoUninitialize (the order rx_audio explains)."""
        try:
            if self._handler is not None:
                self._auto.RemoveFocusChangedEventHandler(self._handler)
        except Exception as e:  # noqa: BLE001 - COMError at shutdown: nothing more to do about it
            print(f"Keyboard: removing the focus handler failed ({e!r})")
        self._handler = self._auto = None
        self._com.CoUninitialize()


watch: FocusWatch | None = None


def start(on_change: Callable[[Target], None] | None = None, factory: ReaderFactory = UiaReader) -> threading.Thread:
    """Start the focus thread (Windows); on_change (settable later: watch.on_change) gets each new target snapshot."""
    global watch
    watch = FocusWatch(factory, on_change)
    return S.start_thread("keyboard focus", watch.run)
