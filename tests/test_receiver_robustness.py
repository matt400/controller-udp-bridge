"""Receiver: a failing side effect must not freeze the pad state, one slot's cleanup failure must not starve the others,
a failing shutdown step must not skip the rest, damaged datagrams never create a pad.
    python3 tests/test_receiver_robustness.py receiver"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *

import rx_padin, rx_swap
import receiver_controller as RC
from proto import T_BYE, T_IDENT, T_STATE, Codec
from chk import check, fails

tx = Codec()


def state(buttons: int) -> bytes:
    return tx.pack(T_STATE, 0, 128, 128, 0, 128, 128, 0, 0, 0, buttons, 80, 0, 0, 0, 8192, 0, 0, 0)


# a shortcut handler that raises on a button change: the change still reaches the pad (and the heartbeat repeat is harmless)
t0 = time.monotonic()
rx_padin.handle(T_STATE, 0, state(1), 0, t0)
check(S.states[0].raw[0] == 1, "a pressed button reaches the pad state")
real_on_state = rx_padin.hotkeys.on_state
def boom(*_a):
    raise RuntimeError("shortcut bug")
rx_padin.hotkeys.on_state = boom
release, raised = state(0), 0
for n in range(3):                                   # the release, then two heartbeat repeats of the same state
    try:
        rx_padin.handle(T_STATE, 0, release, 0, t0 + 0.01 * (n + 1))
    except RuntimeError:
        raised += 1
rx_padin.hotkeys.on_state = real_on_state
check(S.states[0].raw[0] == 0, "a release whose shortcut handling failed is not left pressed")
check(raised == 1, f"the failure is still reported to the network loop, once ({raised})")

# check_stale: slot 0's cleanup raises on every tick; slot 1 must still be reset
errors = []
orig_err, orig_end = N._handle_error, rx_swap.end
N._handle_error = lambda e, now: errors.append(repr(e))
rx_swap.end = lambda *_: (_ for _ in ()).throw(RuntimeError("swap bug"))
for i in (0, 1):
    S.want[i].set(); S.alive[i] = True; S.last_seen[i] = time.monotonic() - 100
    S.states[i].raw = (1, 0, 0, 0, 0)
N.check_stale(time.monotonic())
N._handle_error, rx_swap.end = orig_err, orig_end
check(not S.alive[1] and S.states[1].raw[0] == 0, "slot 1 is reset although slot 0's cleanup keeps failing")
check(len(errors) == 2, f"each failing slot is reported ({len(errors)})")

check(not S.want[0].is_set(), "the failing slot itself is unplugged too, not retried on every check")

# a failure after the buttons (recompute): the sender's repeat of the same state is handled, not dropped as "unchanged"
def fail(*_a, **_k):
    raise RuntimeError("bug")


def fresh_slot() -> None:
    """Slot 0 as before a pad connects."""
    rx_padin.clear_slot(0, forget_id=True)
    S.want[0].clear()
    S.ignore_until[0] = 0.0


def swallow(fn, *args) -> int:
    """Call like the network loop does (a handler's exception is only reported); 1 when it raised."""
    try:
        fn(*args)
    except RuntimeError:
        return 1
    return 0


fresh_slot()
rx_padin.handle(T_STATE, 0, state(1), 0, time.monotonic())
real_recompute, S.recompute = S.recompute, fail
check(swallow(rx_padin.handle, T_STATE, 0, state(0), 0, time.monotonic()) == 1, "a failing recompute is reported")
S.recompute = real_recompute
rx_padin.handle(T_STATE, 0, state(0), 0, time.monotonic())
check(S.states[0].mask == 0, "the repeat of the release reaches the virtual pad")

# bye / connect while the swap cleanup fails
rx_padin.handle(T_STATE, 0, state(1), 0, time.monotonic())
rx_swap.end = fail
swallow(rx_padin.handle, T_BYE, 0, b"", 0, time.monotonic())
check(not S.want[0].is_set() and S.states[0].mask == 0, "a bye unplugs the pad although the swap cleanup failed")
check(S.ignore_until[0] > time.monotonic(), "and late packets stay muted")
fresh_slot()
raised = sum(swallow(rx_padin.handle, T_STATE, 0, state(n & 1), 0, time.monotonic()) for n in range(20))
rx_swap.end = orig_end
check(S.want[0].is_set() and raised == 1, f"a connecting pad gets its virtual pad; the failure is not repeated per packet ({raised})")

# clear_slot: a module's reset fails - the game still sees a neutral pad
rx_padin.handle(T_STATE, 0, state(1), 0, time.monotonic())
real_reset, rx_padin.hotkeys.reset = rx_padin.hotkeys.reset, fail
swallow(rx_padin.clear_slot, 0)
rx_padin.hotkeys.reset = real_reset
check(S.states[0].mask == 0 and S.states[0].raw[0] == 0, "the state is neutral although a later reset step failed")

# ident: a profile that failed to load is tried again with the next ident
fresh_slot()
MAC = b"aa:bb:cc:dd:ee:01"
real_reload, S.reload_profile = S.reload_profile, fail
swallow(feed, T_IDENT, 0, MAC)
S.reload_profile = real_reload
feed(T_IDENT, 0, MAC)
check(S.active[0] == MAC.decode(), "the next ident loads the pad's profile")

# shutdown: every step runs even when an earlier one raises
ran = []
RC._best_effort("first", lambda: (_ for _ in ()).throw(OSError("driver gone")))
RC._best_effort("second", ran.append, "ran")
check(ran == ["ran"], "a failing shutdown step does not skip the next one")

# the real _shutdown with every step failing: all of them are still called, and the slots are released
import rx_console, rx_dsu, rx_feedback, rx_haptics, rx_known, rx_winapi
called: list[str] = []
STEPS = ((rx_feedback, "release_triggers"), (rx_haptics, "stop_all"), (rx_known, "flush"), (rx_console, "close"), (N, "close"),
         (rx_dsu, "close"), (rx_winapi, "release_single_instance"), (rx_winapi, "end_timer"))
saved = [(m, n, getattr(m, n)) for m, n in STEPS]


def failing(name: str):
    """A step that notes its call and raises."""
    def step(*_a, **_k):
        called.append(name)
        raise RuntimeError(name)
    return step


for mod, name in STEPS:
    setattr(mod, name, failing(f"{mod.__name__}.{name}"))
S.want[0].set()
done = threading.Thread(target=lambda: None)
done.start()
RC._shutdown([done], done)
for mod, name, fn in saved:
    setattr(mod, name, fn)
S.stop.clear()
check(called == [f"{m.__name__}.{n}" for m, n in STEPS], f"_shutdown runs every step in order ({called})")
check(not S.want[0].is_set(), "and releases the slots")

# damaged datagrams: every truncation / extension of a valid packet is dropped without an exception and creates no pad
link, debug = N.LinkStats(C.NUM_PADS), N._DebugStats()
S.want[0].clear(); S.alive[0] = False
good = state(0)
# (an empty datagram never gets here: net_loop drops it before _dispatch)
for blob in [good[:k] for k in range(1, len(good))] + [good + b"\0", good + good, b"\xff" * 2048, bytes(1), bytes(len(good))]:
    try:
        N._dispatch(blob, ("10.0.0.9", 5000), 0, time.monotonic(), link, debug)
    except Exception as e:  # noqa: BLE001 - the test reports any exception type
        check(False, f"a damaged datagram of {len(blob)} B raised {e!r}")
check(not S.alive[0] and not S.want[0].is_set(), "damaged datagrams create no virtual pad")
sys.exit(1 if fails else 0)
