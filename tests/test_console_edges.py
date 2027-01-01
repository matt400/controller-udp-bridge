"""Receiver: console mode - a restart during the test run, an empty list of allowed programs blocks nothing.
    python3 tests/test_console_edges.py receiver"""
import os, sys, time, types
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
S.last_seen[:] = [float("-inf")] * len(S.last_seen)      # not 0.0: on a machine up for less than timeout_s that is recent
c._tick()
check(c.on, "the pad's silence does not cut the Test short")
c._revert = (0.0, c.cfg)
c._tick()
check(not c.on and c._revert is None, "the Test ends on its own")
c = K.Console(K.ConsoleConfig(pad_lost="off"))
K.ctl = c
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
K.rx_display.show = lambda ids: picked.extend(ids)
verify()
check(picked == ["PICKED"] and "Windows" not in warned[-1] and len(warned) == 2, f"it woke up: the picture goes there, with the right reason: {warned[1:]}")
c._apply(True)
monitors[:] = [K.rx_display.Monitor("PICKED", "", True), K.rx_display.Monitor("OTHER", "", True)]
K._screens = lambda: 2
verify()
check("Windows" in warned[-1], "more screens on: Windows restored its layout")

# ---------- the TV is asleep / unplugged: its resolution must not land on the monitor ----------
def switched_on(screen, connected):
    """Switch on with these screens connected; -> (the controller, [what was done])."""
    monitors[:] = connected
    done.clear()
    c = K.Console(K.ConsoleConfig(tv_screen=screen, audio_tv="TV"))
    c._apply(True)
    return c


done = []
MON, TV = K.rx_display.Monitor("MON", "", True), K.rx_display.Monitor("TV", "", False)


def only(ids):
    if missing := [i for i in ids if all(m.id != i for m in monitors)]:
        raise LookupError(missing)
    done.append(("only", *ids))


K.rx_display.show, K._screens = only, lambda: 1
K._display, K._audio = lambda m: done.append(("display", m)), lambda n: done.append(("audio", n))
K._tv_mode = lambda *a: done.append(("mode", *a))
for screen, shown in (("", ("display", "tv")), ("TV", ("only", "TV"))):
    c = switched_on(screen, [MON])
    check(not [d for d in done if d[0] == "mode"], f"pick {screen!r}: no TV -> the monitor keeps its resolution: {done}")
    c._verify = [0.0, 0.0]
    c._tick()
    check(len(c._verify) == 1, "still no TV: a later check goes on")
    done.clear()
    monitors.append(TV)
    c._tick()
    check(done == [shown, ("mode", 2560, 1440, 200), ("audio", "TV")], f"pick {screen!r}: the TV woke up -> picture, resolution, sound: {done}")
    switched_on(screen, [MON, TV])
    check(done == [shown, ("mode", 2560, 1440, 200), ("audio", "TV")], f"pick {screen!r}: the TV is there from the start: {done}")

# ---------- the way back: what was lit and which output played before the mode ----------
lit = {"now": (("MON", "SIDE"), False), "sound": "{speakers}"}
K.rx_display.layout = lambda: lit["now"]
K.rx_audio.default_output_ids = lambda: {"eMultimedia": lit["sound"]}
C.CONSOLE_PATH = os.path.join(TMP, "edges_console.json")
SIDE = K.rx_display.Monitor("SIDE", "Side", True, 1920)
PREV = os.path.join(TMP, "console_prev.json")
NO_MODE = {"tv_width": 0, "tv_height": 0, "tv_scale": 0}


def fresh(**kw):
    """A controller over a monitor, a side screen and a TV."""
    monitors[:] = [MON, SIDE, K.rx_display.Monitor("TV", "LG TV", True, 3840)]
    lit["now"] = (("MON", "SIDE"), False)
    if os.path.exists(PREV):
        os.remove(PREV)
    done.clear()
    return K.Console(K.ConsoleConfig(**{"tv_screen": "TV", **NO_MODE, **kw}))


c = fresh()
c._apply(True)
check(done == [("only", "TV"), ("audio", "LG TV")], f"on: the play screen alone, its own output found by its name: {done}")
check(K.remembered() == K.Before(("MON", "SIDE"), False, "{speakers}"), f"the way back is kept in a file: {K.remembered()}")
lit["now"], lit["sound"] = (("TV",), False), "{tv}"
c._apply(True)
check(K.remembered().screens == ("MON", "SIDE"), "a second ON does not take the TV for the layout from before")
done.clear()
c._apply(False)
check(done == [("only", "MON", "SIDE"), ("audio", "{speakers}")], f"off: the same screens and the same output as before: {done}")
check(K.remembered() is None, "off: nothing to go back to any more")
lit["sound"] = "{speakers}"

c = fresh()
c._apply(True)
done.clear()
dead = K.Console(c.cfg)                    # the receiver was killed with the mode on and started again
dead._startup()
check(done == [("only", "MON", "SIDE"), ("audio", "{speakers}")] and K.remembered() is None, f"a start after a crash goes back too: {done}")
done.clear()
dead._startup()
check(done == [], f"an ordinary start changes nothing: {done}")

c = fresh()
lit["now"] = (("TV",), False)
c._apply(True)
done.clear()
c._apply(False)
check(done[0] == ("display", "extend"), f"only the play screen was lit before: that is no way back, every screen goes on: {done}")
c = fresh()
lit["now"] = (("MON", "TV"), True)
c._apply(True)
done.clear()
c._apply(False)
check(done[0] == ("display", "clone"), f"mirrored screens are mirrored again: {done}")

# ---------- the pad is lost (e.g. it switched itself off when idle) ----------
for lost in K.PAD_LOST:
    c = fresh(pad_lost=lost, off_sound="PC", lost_screens=("SIDE",), lost_sound="USB")
    c._apply(True)
    c._verify.clear()
    done.clear()
    c._since -= c.cfg.timeout_s + 1
    c._tick()
    expected = {"stay": [], "off": [("only", "MON", "SIDE"), ("audio", "PC")], "own": [("only", "SIDE"), ("audio", "USB")]}[lost]
    check(c.on == (lost == "stay") and done == expected, f"pad_lost={lost}: on={c.on}, {done}")


# ---------- each situation has its own picture and sound ----------
def scene(job, **kw):
    """What one job of the worker does with these settings while the mode is on."""
    c = fresh(**kw)
    c._apply(True)
    done.clear()
    job(c)
    return list(done)


off = lambda c: c._apply(False)
check(scene(off, off_picture="pick", off_screens=("SIDE", "TV"), off_sound="tv") == [("only", "SIDE", "TV"), ("audio", "LG TV")], f"off: {done}")
check(scene(off, off_picture="pick", off_screens=("TV",), off_sound="keep") == [("only", "TV")], f"off, still on the TV, sound kept: {done}")
check(scene(off, off_picture="pick", off_screens=("GONE", "MON"), off_sound="keep") == [("only", "MON")], f"a chosen screen is gone: the others: {done}")
check(scene(off, off_picture="pick", off_screens=("GONE",), off_sound="keep") == [("display", "extend")],
      f"all chosen screens are gone: every screen, never none that can be seen: {done}")
check(scene(lambda c: c._apply(True), on_sound="Headphones") == [("only", "TV"), ("audio", "Headphones")], f"on, another output: {done}")
K.ctl = None


def shutdown(c):
    """The job power_off queues, run here."""
    c._jobs = types.SimpleNamespace(put=lambda job: job())         # no worker thread in this test
    c.power_off("x")


check(scene(shutdown, off_picture="pick", off_screens=("TV",)) == [("only", "MON", "SIDE"), ("audio", "{speakers}")],
      f"a shutdown never leaves the picture and sound on the TV for the next start: {done}")
check(scene(shutdown, startup_mode="pick", startup_screens=("MON",), startup_sound="PC") == [("only", "MON"), ("audio", "PC")],
      f"... and has the chosen start ready: {done}")

# ---------- saved settings count at once ----------
c = fresh()
c._jobs = types.SimpleNamespace(put=lambda job: job())
c.reconfigure(K.replace(c.cfg, toggle_button="share", tv_screen="SIDE"))
check(c.cfg.toggle_button == "share" and not c._trigger and done == [], f"the mode is off: nothing moves: {done}")
c._apply(True)
done.clear()
c.reconfigure(K.replace(c.cfg, double_click_ms=700))
check(done == [], f"on, a change that does not concern the picture: {done}")
c.reconfigure(K.replace(c.cfg, tv_screen="TV"))
check(done[0] == ("only", "TV") and c.on, f"on, another play screen: it goes there: {done}")


def trial(c):
    """A Test with its end."""
    c._test(c.cfg)
    c._revert = (0.0, c._revert[1])
    c._tick()


check(scene(trial, off_picture="pick", off_screens=("TV",))[-2:] == [("only", "MON", "SIDE"), ("audio", "{speakers}")], f"a Test never ends on the TV only: {done}")
K.ev.warn = real_warn
K.ctl = saved_ctl

sys.exit(1 if fails else 0)
