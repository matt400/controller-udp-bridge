"""Receiver: a failing side effect must not freeze the pad state, one slot's cleanup failure must not starve the others,
a failing shutdown step must not skip the rest, damaged datagrams never create or change a pad.
    python3 tests/test_receiver_robustness.py receiver"""
import os, sys, time, types
from unittest import mock
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *

import rx_console, rx_dsu, rx_haptics, rx_known, rx_padin, rx_swap, rx_winapi
import receiver_controller as RC
from proto import T_BYE, T_IDENT, T_STATE, Codec
from chk import check, fails

tx = Codec()
ADDR = ("10.0.0.9", 5000)


def state(buttons: int) -> bytes:
    return tx.pack(T_STATE, 0, 128, 128, 0, 128, 128, 0, 0, 0, buttons, 80, 0, 0, 0, 8192, 0, 0, 0)


def raiser(msg):
    def boom(*_a, **_k):
        raise RuntimeError(msg)
    return boom


# ---------- a shortcut handler that raises on a button change: the release still goes OUT to the virtual pad ----------
t0 = time.monotonic()
pushed = []                                          # the mask the game would get at each wake-up of the virtual pad
with mock.patch.object(S, "push", lambda i: pushed.append((i, S.states[i].mask))):
    rx_padin.handle(T_STATE, 0, state(1), 0, t0)
    check(pushed == [(0, 1)], f"a pressed button is handed to the virtual pad ({pushed})")
    release, raised = state(0), []
    with mock.patch.object(rx_padin.hotkeys, "on_state", raiser("shortcut bug")):
        for n in range(3):                           # the release, then two heartbeat repeats of the same state
            try:
                rx_padin.handle(T_STATE, 0, release, 0, t0 + 0.01 * (n + 1))
            except RuntimeError as e:
                raised.append((n, str(e)))
check(pushed == [(0, 1), (0, 0)], f"the release reaches the virtual pad, once, although its shortcut handling failed ({pushed})")
check(raised == [(0, "shortcut bug")], f"the failure is reported for the release itself, not for the repeats ({raised})")


# ---------- check_stale: a failure in slot 0 only; slot 1 goes through the whole cleanup ----------
def hold(*slots):
    """Each slot: plugged in, cross held, silent past unplug_s."""
    for i in slots:
        S.ignore_until[i] = 0.0
        state_pkt = tx.pack(T_STATE, i, 128, 128, 0, 128, 128, 0, 0, 0, 1, 80, 0, 0, 0, 8192, 0, 0, 0)
        rx_padin.handle(T_STATE, i, state_pkt, 0, time.monotonic())
        assert S.states[i].mask == 1 and S.want[i].is_set(), "precondition: the slot holds a pressed button"


hold(0, 1)
now, errors, real_reset = time.monotonic(), [], rx_padin.hotkeys.reset
S.last_seen[0] = S.last_seen[1] = now - C.UNPLUG_S - 1
with mock.patch.object(N, "_handle_error", lambda e, _now: errors.append(str(e))), \
     mock.patch.object(rx_padin.hotkeys, "reset", lambda i: raiser("slot 0 bug")() if i == 0 else real_reset(i)):
    N.check_stale(now)
check(errors == ["slot 0 bug"], f"only the failing slot is reported ({errors})")
check(not S.alive[1] and S.states[1].mask == 0 and not S.want[1].is_set(), "slot 1 is released and unplugged although slot 0 failed")
with mock.patch.object(N, "_handle_error", lambda e, _now: None), \
     mock.patch.object(rx_padin.hotkeys, "reset", raiser("slot 0 bug")):
    N.check_stale(now + N.CHECK_EVERY_S)
check(not S.want[0].is_set(), "the failing slot itself is unplugged by the next check, although its cleanup still fails")

# the failing slot itself must not keep its button either
hold(0)
S.last_seen[0] = now - C.STALE_S - 0.2
with mock.patch.object(N, "_handle_error", lambda e, _now: None), \
     mock.patch.object(rx_padin.hotkeys, "reset", raiser("slot 0 bug")):
    N.check_stale(now)
check(S.states[0].mask == 0, "a slot whose cleanup failed does not keep its held button")
rx_padin.clear_slot(0, forget_id=True)


# ---------- a failure in the middle of a packet or a connection change ----------
def swallow(fn, *args) -> int:
    """Call like the network loop does (a handler's exception is only reported); 1 when it raised."""
    try:
        fn(*args)
    except RuntimeError:
        return 1
    return 0


def fresh_slot() -> None:
    """Slot 0 as before a pad connects."""
    rx_padin.clear_slot(0, forget_id=True)
    S.want[0].clear()
    S.ignore_until[0] = 0.0


# after the buttons (recompute): the sender's repeat of the same state is handled, not dropped as "unchanged"
fresh_slot()
hold(0)
with mock.patch.object(S, "recompute", raiser("recompute bug")):
    check(swallow(rx_padin.handle, T_STATE, 0, state(0), 0, time.monotonic()) == 1, "a failing recompute is reported")
rx_padin.handle(T_STATE, 0, state(0), 0, time.monotonic())
check(S.states[0].mask == 0, "the repeat of the release reaches the virtual pad")

# silence / bye / connect while the swap cleanup fails
hold(0)
S.last_seen[0] = now - C.UNPLUG_S - 1
with mock.patch.object(rx_swap, "end", raiser("swap bug")):
    with mock.patch.object(N, "_handle_error", lambda e, _now: None):
        N.check_stale(now)
    check(not S.want[0].is_set() and S.states[0].mask == 0, "a silent pad is unplugged although the swap cleanup failed")
hold(0)
with mock.patch.object(rx_swap, "end", raiser("swap bug")):
    swallow(rx_padin.handle, T_BYE, 0, b"", 0, time.monotonic())
    check(not S.want[0].is_set() and S.states[0].mask == 0, "a bye unplugs the pad although the swap cleanup failed")
    check(S.ignore_until[0] > time.monotonic(), "and late packets stay muted")
    fresh_slot()
    count = sum(swallow(rx_padin.handle, T_STATE, 0, state(n & 1), 0, time.monotonic()) for n in range(20))
check(S.want[0].is_set() and count == 1, f"a connecting pad gets its virtual pad; the failure is not repeated per packet ({count})")

# ident: a profile that failed to load is tried again with the next ident
fresh_slot()
MAC = b"aa:bb:cc:dd:ee:01"
with mock.patch.object(S, "reload_profile", raiser("profile bug")):
    swallow(feed, T_IDENT, 0, MAC)
feed(T_IDENT, 0, MAC)
check(S.active[0] == MAC.decode(), "the next ident loads the pad's profile")
fresh_slot()

# ---------- shutdown: EVERY step of the real _shutdown fails, all of them still run ----------
ran = []


def failing(name):
    def step(*_a, **_k):
        ran.append(name)
        raise OSError(name)
    return step


STEPS = [(F, "release_triggers"), (rx_haptics, "stop_all"), (rx_padin, "clear_slot"), (rx_known, "flush"),
         (rx_console, "close"), (N, "close"), (rx_dsu, "close"), (rx_winapi, "release_single_instance"), (rx_winapi, "end_timer")]
fake_thread = types.SimpleNamespace(join=lambda timeout=None: None)
patches = [mock.patch.object(mod, name, failing(f"{mod.__name__}.{name}")) for mod, name in STEPS]
patches += [mock.patch.object(rx_console, "is_on", lambda: False), mock.patch.object(C, "log_handle", None)]
for p in patches:
    p.start()
try:
    RC._shutdown([], fake_thread)
    escaped = None
except OSError as e:
    escaped = e
finally:
    for p in patches:
        p.stop()
    S.stop.clear()
check(escaped is None, f"no shutdown step lets its exception out ({escaped!r})")
want = [f"{m.__name__}.{n}" for m, n in STEPS]
check(list(dict.fromkeys(ran)) == want and ran.count("rx_padin.clear_slot") == C.NUM_PADS, f"every step ran, in order ({ran})")

# ---------- damaged datagrams: rejected one by one, no new pad, no change of a live one ----------
link, debug = N.LinkStats(C.NUM_PADS), N._DebugStats()
S.want[0].clear(); S.alive[0] = False; S.ignore_until[0] = 0.0
good = state(1)
bad = [good[:k] for k in range(1, len(good))] + [good + b"\0", good + good, b"\xff" * 2048, bytes(1), bytes(len(good))]


def feed_bad(what):
    before = debug.rejected
    for blob in bad:
        N._dispatch(blob, ADDR, 0, time.monotonic(), link, debug)        # an exception ends the test with its traceback
    check(debug.rejected - before == len(bad), f"{what}: every damaged datagram is rejected ({debug.rejected - before}/{len(bad)})")


feed_bad("no pad")
check(not S.alive[0] and not S.want[0].is_set(), "damaged datagrams create no virtual pad")
N._dispatch(good, ADDR, 0, time.monotonic(), link, debug)
check(S.alive[0] and S.want[0].is_set() and S.states[0].mask == 1, "control: the undamaged packet on the same path creates the pad")
ver, seen = S.states[0].ver, S.last_seen[0]
feed_bad("live pad")
check((S.states[0].mask, S.states[0].ver, S.last_seen[0]) == (1, ver, seen), "damaged datagrams neither change a live pad nor keep it alive")
sys.exit(1 if fails else 0)
