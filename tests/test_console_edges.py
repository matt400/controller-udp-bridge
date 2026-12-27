"""Receiver: console mode - a restart during the test run, an empty list of allowed programs blocks nothing.
    python3 tests/test_console_edges.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_console

from chk import check, fails


# ---------- console mode: a restart during "Przetestuj" ----------
saved_ctl = rx_console.ctl
c = rx_console.Console(rx_console.ConsoleConfig())
rx_console.ctl = c
c.on, c._revert = True, (time.monotonic() + 10, c.cfg)
check(not rx_console.is_on(), "console mode test in progress: a restart does not remember ON (the test goes back to OFF by itself)")
c._revert = None
check(rx_console.is_on(), "plain ON mode: a restart keeps it")
rx_console.ctl = saved_ctl

# ---------- console mode: an empty allow list = no block ----------
cc = rx_console.Console(rx_console.ConsoleConfig(allowed_apps=()))
FG[0] = "explorer.exe"
check(cc.blocked_by() is None, "empty allow list: the desktop does not block (it blocked everything before)")
FG[0] = "eldenring.exe"
check(cc.blocked_by() is None, "empty allow list: no block in a game either")
cc = rx_console.Console(rx_console.ConsoleConfig())
check(cc.blocked_by() == "eldenring.exe", "default list: a game blocks")
FG[0] = None

# ---------- the mode while a Test is still switching the screens ----------
K = rx_console
shown, warned = [], []
K._display, K._audio, K._toast = shown.append, lambda _name: None, lambda *_a: None
real_warn, K.ev.warn = K.ev.warn, warned.append
switching = []
K._tv_mode = lambda *_a: switching.append((K.ctl.on, K.is_on()))
K.ctl = c = K.Console(K.ConsoleConfig())
c._test(c.cfg)
check(switching == [(True, False)] and not K.is_on() and c.on, f"a restart while the Test switches the screens does not keep the mode on {switching}")
c._since -= c.cfg.timeout_s + 1
S.last_seen[:] = [float("-inf")] * len(S.last_seen)      # not 0.0: that is "just now" on a machine that booted a minute ago
c._tick()
check(c.on, "the pad's silence does not cut the Test short")
c._revert = (0.0, c.cfg)
c._tick()
check(not c.on and c._revert is None, "the Test ends on its own")
c._apply(True)
check(switching[-1] == (True, True), "an ordinary switch counts as on at once")
c._since -= c.cfg.timeout_s + 1
c._tick()
check(not c.on, "... and ends after the pad's silence")

# ---------- a restart with the mode off: only the pads that come back right away are skipped ----------
S.alive[0] = True
for later, jobs in ((0.0, 0), (K.SKIP_AUTO_S + 1, 1)):
    os.environ[K.RESTART_ENV] = "0"
    c = K.Console(K.ConsoleConfig())
    c._skip_auto_until -= later
    c.pad_connected(0)
    check(c._jobs.qsize() == jobs, f"first pad {later:g} s after such a restart: auto-ON {'queued' if jobs else 'skipped'}")

# ---------- no master: a second pad connects while the first one's auto-ON waits ----------
applied = []
for front in (None, "eldenring.exe"):            # the worker is busy (startup, screens switching) / a game is in front
    FG[0], S.alive[0], S.alive[1] = front, True, False
    c = K.Console(K.ConsoleConfig())
    c._apply = lambda on, *a, **k: applied.append(on)
    c.pad_connected(0)
    if front:
        c._jobs.get()()
    S.alive[1] = True
    c.pad_connected(1)
    FG[0] = "explorer.exe"
    (c._tick if front else c._jobs.get())()
    check(applied == [True] and c._jobs.qsize() == 0, f"the first pad's auto-ON still happens, once (in front: {front})")
    applied.clear()
S.alive[1] = False

# ---------- shutdown while an auto-ON waits for the game to close ----------
FG[0] = "eldenring.exe"
K.ctl = c = K.Console(K.ConsoleConfig())
c._auto_on(0)
check(c._pending == 0 and not c.power_off("shutdown") and c._pending is None, "shutdown drops the waiting auto-ON")
FG[0] = "explorer.exe"
c._tick()
check(not c.on, "the game closed by the shutdown does not switch the TV on")
FG[0] = None

# ---------- the picked screen is not connected ----------
def gone(screen):
    raise LookupError(screen)


monitors = [K.rx_display.Monitor("OTHER", "", True)]
K.rx_display.show_only, K._screens, K._monitors = gone, lambda: 1, lambda: monitors
warned.clear()
c = K.Console(K.ConsoleConfig(tv_screen="PICKED"))


def verify():
    """Run the next planned check of the layout."""
    c._verify = [0.0, *c._verify[1:]]
    c._tick()


c._apply(True)
verify(); verify()
check(len(warned) == 1 and "niedostępny" in warned[0] and len(c._verify) == 1, f"said once, the later checks go on: {warned}")
monitors.append(K.rx_display.Monitor("PICKED", "", False))
picked = []
K.rx_display.show_only = picked.append
verify()
check(picked == ["PICKED"] and "Windows" not in warned[-1] and len(warned) == 2, f"it woke up: the picture goes there, with the right reason: {warned[1:]}")
c._apply(True)
monitors[:] = [K.rx_display.Monitor("PICKED", "", True), K.rx_display.Monitor("OTHER", "", True)]
K._screens = lambda: 2
verify()
check("Windows" in warned[-1], "more screens on: Windows restored its layout")
K.ev.warn = real_warn
K.ctl = saved_ctl

sys.exit(1 if fails else 0)
