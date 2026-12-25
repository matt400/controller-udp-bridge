"""On-screen keyboard focus watch (rx_osk_focus): the thread loop with a scripted reader instead of UI Automation.

When it reads, what it logs (names only in debug mode), how long it waits, read errors, dismiss from another thread,
UIA opened only while active and released after a while inactive, the receiver's own window never read through UIA,
no UIA at all, and the real thread ending on S.stop.
"""
import contextlib, io, os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails, wait_for
import rx_console, rx_osk_focus as OF
from rx_osk_rules import EDIT, LIST_ITEM, FocusInfo

edit = FocusInfo(EDIT, "RichEditBox", "Secret page title", 1, True, True, False, False, True, (10, 10, 200, 40), (1, 2))
item = FocusInfo(LIST_ITEM, "GridViewItem", "Result", 1, True, True, False, None, False, (0, 0, 50, 50), (3,))


class Reader:
    """A scripted focus source: read() returns `cur` (or raises it, when it is an exception) and records the names flag."""

    def __init__(self):
        self.cur, self.names, self.closed = None, [], False

    def read(self, names):
        self.names.append(names)
        if isinstance(self.cur, Exception):
            raise self.cur
        return self.cur

    def close(self):
        self.closed = True


def out_of(fn):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn()
    return r, buf.getvalue()


changes = []
on = [False]
own = [False]
point = [(500, 500)]
opened = []
def open_reader():
    opened.append(True)
    r.closed = False
    return r

w = OF.FocusWatch(open_reader, lambda t: changes.append((t[0], t[1])), is_active=lambda: on[0], own_foreground=lambda: own[0],
                  cursor=lambda: point[0])
r = Reader()
C.OSK_DEBUG = False

# ---------- UIA only while active ----------
check(w.step(-1.0) == OF.INACTIVE_S and not opened and w.reader is None, "inactive: UIA is not even opened")
on[0] = True

# ---------- reading, delays, waits ----------
check(w.step(0.0) == OF.POLL_S and r.names == [False], "nothing focused: the polling period; names not read without debug")
r.cur = edit
wait, out = out_of(lambda: w.step(1.0))
check(abs(wait - w.tracker.show_s) < 1e-9 and not changes, "a text field: wait only until the show delay")
check(out == "", "without debug nothing about the control is logged")
wait = w.step(1.06)
check(changes == [(True, 1)] and wait == OF.POLL_S, "shown: on_change called; while shown the field is re-read every POLL_S")
r.cur = item
check(w.step(1.2) == OF.POLL_S, "leaving while shown: re-read every POLL_S (shorter than the hide delay)")
check(abs(w.step(1.36) - 0.09) < 1e-9, "the last wait stops at the hide deadline")
w.step(1.46)
check(changes[-1] == (False, 2), "hidden after the delay")
check(opened == [True], "active: opened once, on the first pass")

# ---------- debug log ----------
C.OSK_DEBUG = True
r.cur = edit
_, out = out_of(lambda: w.step(3.0))
check("SHOW (edit)" in out and "Secret page title" in out and r.names[-1] is True, "debug: the verdict with the control's name")
_, out = out_of(lambda: w.step(3.01))
check(out == "", "debug: the same control again is not logged twice")
_, out = out_of(lambda: w.step(3.1))
check("Keyboard: show" in out and "generation 3" in out, "debug: the show is logged with the generation")
C.OSK_DEBUG = False

# ---------- read errors ----------
r.cur = OSError("element gone")
_, out = out_of(lambda: w.step(4.0))
check("focus read failed" in out and w.tracker.visible, "a read error counts as nothing focused (logged once, hide pending)")
_, out = out_of(lambda: w.step(4.1))
check(out == "", "repeated errors are not logged again without debug")
w.step(4.3)
check(not w.tracker.visible, "the error persisting hides the keyboard after the delay")
r.cur = edit
w.step(5.0)
w.step(5.1)
check(w.tracker.visible and w._errors == 0, "a good read after errors: shown again, the error count reset")

# ---------- dismiss from another thread ----------
th = threading.Thread(target=w.dismiss)
th.start(); th.join()
check(w.tracker.visible and w.wake.is_set(), "dismiss from another thread only asks (the tracker belongs to the focus thread)")
w.step(5.2)
check(not w.tracker.visible and changes[-1][0] is False, "the focus thread closes it on its next pass")
w.step(5.5)
check(not w.tracker.visible, "and it stays closed on the same field")
w.click(); w.step(5.6); w.step(5.7)
check(not w.tracker.visible, "a click outside the field does not reopen it")
point[0] = (20, 20)
w.click(); w.step(5.8); w.step(5.9)
check(w.tracker.visible, "a click in the same field reopens it")

# ---------- inactive (feature / console mode off) ----------
w.tracker.reset()
w.step(6.0); w.step(6.1)
check(w.tracker.visible, "shown again (a fresh start)")
on[0] = False
n = len(r.names)
check(w.step(7.0) == OF.INACTIVE_S and not w.tracker.visible and len(r.names) == n, "inactive: hidden, nothing read")
check(w.heartbeat == 7.0, "the heartbeat moves on every pass, inactive too")
w.step(7.0 + OF.CLOSE_AFTER_S - 0.1)
check(w.reader is r and not r.closed, "briefly inactive: UIA kept")
_, out = out_of(lambda: w.step(7.0 + OF.CLOSE_AFTER_S))
check(w.reader is None and r.closed and "UI Automation released" in out,
      "inactive for CLOSE_AFTER_S: the handler unregistered and UIA released (no system-wide focus events any more)")
on[0] = True
w.step(7.9 + OF.CLOSE_AFTER_S)
check(len(opened) == 2 and w.reader is r, "active again: opened again")

# ---------- the receiver's own window: no UIA call into our own process ----------
n = len(r.names)
r.cur = edit
own[0] = True
C.OSK_DEBUG = True
_, out = out_of(lambda: w.step(20.0))
C.OSK_DEBUG = False
check(len(r.names) == n and "own window" in out and not w.tracker.visible, "own window in front: nothing read, hidden")
own[0] = False
on[0] = False
w.step(20.1)

# ---------- a moved field is published (the window follows it), a re-read of the same place is not ----------
on[0] = True
w.step(8.0); w.step(8.1)
n = len(changes)
w.step(8.2)
check(len(changes) == n, "the same field in the same place: nothing new published")
r.cur = FocusInfo(EDIT, "RichEditBox", "", 1, True, True, False, False, True, (60, 60, 250, 90), (1, 2))
w.step(8.3)
check(len(changes) == n + 1 and changes[-1][0] and w._sent[2] == (60, 60, 250, 90), "a moved field: the new rect is published")
on[0] = False

# ---------- active(): console.json keyboard, console mode, debug ----------
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
check(not OF.active(), "console mode off, no debug: inactive")
C.OSK_DEBUG = True
check(OF.active(), "debug: active with the console mode off (detection testing)")
rx_console.ctl.cfg = rx_console.ConsoleConfig(keyboard=False)
check(not OF.active(), "keyboard = false in console.json: inactive even in debug")
C.OSK_DEBUG = False
rx_console.ctl.cfg = rx_console.ConsoleConfig()
rx_console.ctl.on = True
check(OF.active(), "console mode on: active")
rx_console.ctl = None
check(not OF.active(), "no console controller yet: inactive")

# ---------- no UI Automation ----------
def no_uia():
    raise ImportError("No module named 'comtypes'")

nw = OF.FocusWatch(no_uia, is_active=lambda: True, own_foreground=lambda: False)
_, out = out_of(lambda: nw.step(0.0))
check("UI Automation unavailable" in out and nw.unavailable, "no UIA: logged, the keyboard off (receiver unaffected)")
_, out = out_of(lambda: (nw.step(1.0), nw.step(2.0)))
check(out == "", "no retry and no repeated log")

# ---------- one read hung for longer than the window waits: it hid the keyboard, the field is published again ----------
shows = []
hw = OF.FocusWatch(lambda: r, lambda t: shows.append(t[:2]), is_active=lambda: True, own_foreground=lambda: False)
r.cur = edit
hw.heartbeat = 0.0
for t in (0.1, 0.3, 0.5):
    hw.step(t)
check([s[0] for s in shows] == [True], f"shown once: {shows}")
hw.step(0.5 + OF.STALE_FOCUS_S + 0.5)
check(len(shows) == 2 and shows[1] == shows[0], f"the thread runs again: the same field is published again {shows}")
hw.step(0.5 + OF.STALE_FOCUS_S + 0.6)
check(len(shows) == 2, "and only once")

# ---------- the real thread: reader made on the thread, events wake it, ends and closes on S.stop ----------
r2 = Reader()
made = []
def factory():
    made.append(threading.current_thread().name)
    return r2

on[0] = True
seen = []
th = OF.start(lambda t: seen.append(t[0]), factory=factory)
OF.watch.is_active = lambda: True
OF.watch.own_foreground = lambda: False
OF.watch.wake.set()
check(wait_for(lambda: made == ["keyboard focus"]), "the reader is created on the focus thread")
r2.cur = edit
check(wait_for(lambda: seen == [True]), "polling finds the field: the keyboard shows")
S.stop.set()
OF.watch.wake.set()
th.join(3)
check(not th.is_alive() and r2.closed, "S.stop ends the thread and the reader is closed")

sys.exit(1 if fails else 0)
