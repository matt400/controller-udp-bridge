"""Receiver: the on-screen keyboard's focus watch - which control has the keyboard focus (Windows UI Automation).

One background thread ("keyboard focus") owns everything UIA: it initialises COM for itself as MTA and creates the
IUIAutomation object. Reading the focused element is a cross-process call of 2-40 ms, so it never runs on the Qt or the
network thread.

  polling   the focus is read every POLL_S. No FocusChanged event handler is registered on purpose: the handler lived in
            the same process as the Qt window, which raises those events itself, and focusing a field of the receiver's own
            window could hang it (and with it the pad's cursor)
  inactive  the feature off (console.json keyboard), the console mode off and no debug: nothing is read, and after
            CLOSE_AFTER_S the UIA objects are released too
  own window  the receiver's own window in the foreground is recognised from the window handle, without UIA: a UIA client
            reading its own process waits on its own window thread (Qt, the UIA provider), which Microsoft warns can deadlock
            (it froze the desktop and the pad's cursor). Its fields come from Qt instead (own_focus: rx_qt_osk_own publishes
            the armed field as a ready FocusInfo), so this thread never touches the window's widgets either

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
from rx_osk_rules import STALE_FOCUS_S, FocusInfo, FocusTracker, Target, describe, verdict

POLL_S: Final = 0.15            # how often the focus is read
INACTIVE_S: Final = 0.5         # how often an inactive watch looks whether it should start
CLOSE_AFTER_S: Final = 5.0      # inactive this long: UIA released (COM uninitialised)
UIA_TIMEOUT_MS: Final = 1000    # IUIAutomation2 connection / transaction timeout: a hung program answers no slower than this
# What one read asks the target program for, in a single cache request (UIAutomationClient's property ids by name). The
# pattern-availability flags and ValueIsReadOnly replace fetching the Value / Text pattern objects themselves.
CACHED_PROPERTIES: Final = ("ControlType", "ClassName", "ProcessId", "IsEnabled", "IsKeyboardFocusable", "IsPassword",
                            "BoundingRectangle", "IsValuePatternAvailable", "ValueIsReadOnly", "IsTextPatternAvailable")


class Reader(Protocol):
    """The focus source: UIA on Windows, a script in the tests."""

    def read(self, names: bool) -> FocusInfo | None:
        """Read the focused control (names: also its accessible name - debug only); None = nothing focused."""

    def close(self) -> None:
        """Release the COM objects (on the thread that created them)."""


ReaderFactory = Callable[[], Reader]


def active() -> bool:
    """The watch should read the focus: the keyboard is on in console.json and the console mode is on (or debug logging)."""
    ctl = rx_console.ctl
    return ctl is not None and ctl.cfg.keyboard and (rx_console.is_on() or bool(getattr(C, "OSK_DEBUG", False)))


class FocusWatch:
    """The focus thread's state: the tracker, the debug log and what is published to the window."""

    def __init__(self, factory: ReaderFactory, on_change: Callable[[Target], None] | None = None,
                 is_active: Callable[[], bool] = active, own_foreground: Callable[[], bool] | None = None,
                 cursor: Callable[[], tuple[int, int]] | None = None,
                 own_focus: Callable[[], FocusInfo | None] | None = None) -> None:
        """Set up the watch.

        factory builds the reader on the thread; on_change gets a snapshot of the target after every change (on this thread:
        the window connects a Qt signal's emit, nothing else may be done there); own_focus gives the receiver's own armed text
        field while its window is in front (settable later: the window installs it; None = never a field there).
        """
        self.factory, self.on_change, self.is_active = factory, on_change, is_active
        self.own_focus = own_focus
        self.own_foreground = own_foreground or self._own_foreground
        self.cursor = cursor or W.cursor_pos
        self._clicked = False                 # a pad click since the last pass (it may reopen a keyboard closed by hand)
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
                self.wake.clear()             # before the read: a request during it makes the wait return at once
                self.wake.wait(self.step(time.monotonic()))
        finally:
            self._close()

    def step(self, now: float) -> float:
        """One pass: read the focus (when active), feed the tracker, publish a change; returns how long to wait for the next one."""
        if now - self.heartbeat > STALE_FOCUS_S and self._sent[0]:
            self._sent = (False, *self._sent[1:])     # silent that long (a hung program): the keyboard was hidden - publish it again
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
        if self._clicked:
            self._clicked = False
            self.tracker.click(*self.cursor())
        debug = bool(getattr(C, "OSK_DEBUG", False))
        t0 = time.perf_counter()
        if self.own_foreground():             # the receiver's own window: no UIA call into our own process
            info = self.own_focus() if self.own_focus is not None else None
            ok, why = verdict(info, 0) if info is not None else (False, "own window")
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
        return self._wait(now)

    def dismiss(self) -> None:
        """Circle on the pad: close the keyboard until the focus moves to another field; any thread (the tracker is the focus thread's)."""
        self._dismiss = True
        self.wake.set()

    def click(self) -> None:
        """A pad click (any thread): handled on the focus thread's next pass."""
        self._clicked = True
        self.wake.set()

    def _open(self) -> Reader | None:
        """Create the reader (UIA) on this thread; a failure is logged once and keeps the keyboard off."""
        try:
            self.reader = self.factory()
        except Exception as e:  # noqa: BLE001 - comtypes import / COM / GetModule can fail in many ways: the keyboard is off then
            self.unavailable = True
            print(f"Keyboard: UI Automation unavailable ({e!r}) - on-screen keyboard off")
            ev.warn(_("Klawiatura ekranowa: brak UI Automation ({err}) - klawiatura wyłączona").format(err=repr(e)))
            return None
        print("Keyboard: focus watch on")
        return self.reader

    def _close(self) -> None:
        """Release the reader: the COM objects freed (the watch went inactive, or shutdown)."""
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

    def _wait(self, now: float) -> float:
        """The wait before the next pass: POLL_S, never past a pending delay of the tracker."""
        deadline = self.tracker.next_deadline()
        return POLL_S if deadline is None else min(POLL_S, max(0.0, deadline - now))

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
    (RPC_E_CHANGED_MODE). That STA init is undone first, then MTA is asked for again: this thread pumps no messages, which
    an STA would need.
    """
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except OSError:
        comtypes.CoUninitialize()
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)


def _create_uia(create: Callable[..., Any], uia: Any) -> Any:
    """The IUIAutomation object: CUIAutomation8 (Windows 8+), the only class documented to have the timeouts of IUIAutomation2.

    Without it the plain CUIAutomation: reading works the same, a hung program just blocks a read for the default time.
    """
    try:
        return create(uia.CUIAutomation8, interface=uia.IUIAutomation)
    except Exception as e:  # noqa: BLE001 - AttributeError (an old type library) / COMError (class not registered)
        print(f"Keyboard: CUIAutomation8 not available ({e!r}) - using CUIAutomation")
        return create(uia.CUIAutomation, interface=uia.IUIAutomation)


class UiaReader:
    """The focused control through IUIAutomation (comtypes, the wrappers generated from UIAutomationCore.dll)."""

    def __init__(self) -> None:
        """Initialise COM as MTA on this thread, create IUIAutomation and set its timeouts."""
        import comtypes
        from comtypes.client import CreateObject, GetModule
        _init_mta(comtypes)
        self._com = comtypes
        try:
            GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient
            self._uia = uia = UIAutomationClient
            self._auto: Any = _create_uia(CreateObject, uia)
            self._cache, self._cache_names = self._cache_request(False), self._cache_request(True)
        except BaseException:
            self._auto = None
            comtypes.CoUninitialize()
            raise
        self._timeouts()

    def _cache_request(self, names: bool) -> Any:
        """A cache request for CACHED_PROPERTIES (plus the accessible name when names): built once, reused by every read."""
        request = self._auto.CreateCacheRequest()
        for prop in (*CACHED_PROPERTIES, *(("Name",) if names else ())):
            request.AddProperty(getattr(self._uia, f"UIA_{prop}PropertyId"))
        return request

    def _timeouts(self) -> None:
        """Shorter UIA timeouts (Windows 8+): a hung program blocks a read for UIA_TIMEOUT_MS, not the default 20 s."""
        try:
            a2 = self._auto.QueryInterface(self._uia.IUIAutomation2)
            a2.ConnectionTimeout = UIA_TIMEOUT_MS
            a2.TransactionTimeout = UIA_TIMEOUT_MS
        except Exception as e:  # noqa: BLE001 - COMError / AttributeError: an older UIA, the defaults stay
            print(f"Keyboard: UIA timeouts not set ({e!r})")

    def read(self, names: bool) -> FocusInfo | None:
        """Read the focused element: type, flags, patterns, rectangle and runtime id - never its value.

        GetFocusedElementBuildCache fetches every property in one cross-process round trip. Reading them one by one (Current*,
        GetCurrentPattern) cost a dozen round trips, each of which a hung program could hold for UIA_TIMEOUT_MS.
        """
        el = self._auto.GetFocusedElementBuildCache(self._cache_names if names else self._cache)
        if not el:
            return None
        uia, cached = self._uia, el.GetCachedPropertyValue
        has_value = bool(cached(uia.UIA_IsValuePatternAvailablePropertyId))
        readonly = bool(cached(uia.UIA_ValueIsReadOnlyPropertyId)) if has_value else None
        r = el.CachedBoundingRectangle
        try:
            runtime_id = tuple(int(x) for x in (el.GetRuntimeId() or ()))
        except (TypeError, ValueError):
            runtime_id = ()
        return FocusInfo(
            control_type=int(el.CachedControlType),
            class_name=el.CachedClassName or "",
            name=(el.CachedName or "") if names else "",
            pid=int(el.CachedProcessId),
            enabled=bool(el.CachedIsEnabled),
            focusable=bool(el.CachedIsKeyboardFocusable),
            password=bool(el.CachedIsPassword),
            readonly=readonly,
            has_text=bool(cached(uia.UIA_IsTextPatternAvailablePropertyId)),
            rect=(int(r.left), int(r.top), int(r.right), int(r.bottom)),
            runtime_id=runtime_id,
        )

    def close(self) -> None:
        """Release the COM objects before CoUninitialize (the order rx_audio explains)."""
        self._auto = self._cache = self._cache_names = None
        self._com.CoUninitialize()


watch: FocusWatch | None = None


def clicked() -> None:
    """The pad's touchpad clicked (see FocusWatch.click); nothing without a focus thread."""
    if watch is not None:
        watch.click()


def start(on_change: Callable[[Target], None] | None = None, factory: ReaderFactory = UiaReader) -> threading.Thread:
    """Start the focus thread (Windows); on_change (settable later: watch.on_change) gets each new target snapshot."""
    global watch
    watch = FocusWatch(factory, on_change)
    return S.start_thread("keyboard focus", watch.run)
