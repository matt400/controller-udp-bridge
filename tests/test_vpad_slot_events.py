"""Receiver: the slot threads wait on slot changes (S.wait_slots / S.slots_touched), they do not poll.

- An idle slot thread (no pad) does not look at its slot until something changes.
- wait_kind returns as soon as the padkind packet arrives, not at its timeout.
- A placeholder goes away right after the pad above it leaves (it used to notice within 0.5 s).
- rx_haptics waits for a pad's ident and version only until they arrive.
    python3 tests/test_vpad_slot_events.py receiver"""
import os, sys, threading, time
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_haptics, rx_settings, rx_vpad
import rx_state as S
from proto import PF_MOTION, PK_DUALSENSE, SENDER_VERSION, T_IDENT, T_PADKIND, T_VERSION

from chk import check, fails, wait_for

fake_hm()
rx_vpad.init()
rx_settings.apply(replace(rx_settings.cur, vpad=replace(rx_settings.VpadConfig(), slot_grace_ms=100)))



# ---- the waits for a connecting pad's packets end with the packet itself (before the slot threads run: they touch the slots too) ----
def later(*packet) -> None:
    """Feed a packet from another thread in a moment, through the real handler."""
    threading.Timer(0.05, feed, packet).start()


def timed(fn) -> float:
    t0 = time.monotonic()
    fn()
    return time.monotonic() - t0


for slot in (0, 1):                         # connected and alive already, so only the packet's own handler wakes the waits
    S.want[slot].set()
    S.alive[slot] = True
later(T_PADKIND, 0, PK_DUALSENSE, PF_MOTION, 0x054C, 0x0CE6, 0)
took = timed(lambda: rx_vpad.wait_kind(0, timeout=2.0))
check(S.pad_kind[0] == (PK_DUALSENSE, PF_MOTION) and took < 0.5, f"wait_kind returns when padkind arrives ({took:.3f} s, timeout 2 s)")
rx_haptics.SENDER_WAIT_S = 2.0
feed(T_IDENT, 0, b"aa:bb:cc:dd:ee:01")
later(T_VERSION, 0, SENDER_VERSION, 0, 0)
took = timed(lambda: rx_haptics._await_identity(0))
check(S.sender_info[0] == (SENDER_VERSION, 0, 0) and took < 0.5, f"the identity wait ends with the version packet ({took:.3f} s)")
feed(T_VERSION, 1, SENDER_VERSION, 0, 0)
later(T_IDENT, 1, b"aa:bb:cc:dd:ee:02")
took = timed(lambda: rx_haptics._await_identity(1))
check(S.pad_id[1] == "aa:bb:cc:dd:ee:02" and took < 0.5, f"... or with the ident packet when that one is last ({took:.3f} s)")
for slot in (0, 1):
    PI.unplug(slot)

# ---- an idle slot thread sleeps until a slot changes ----
calls = [0]
real_needed = rx_vpad.needed


def counting_needed(idx):
    calls[0] += 1
    return real_needed(idx)


rx_vpad.needed = counting_needed
threads = [threading.Thread(target=rx_vpad.slot_thread, args=(i,), daemon=True) for i in range(2)]
for t in threads:
    t.start()
time.sleep(0.2)
calls[0] = 0
time.sleep(1.0)
check(calls[0] == 0, f"no pads: the slot threads do not poll ({calls[0]} checks in 1 s)")
S.slots_touched()
check(wait_for(lambda: calls[0] > 0, 1.0), "a slot change wakes them")
rx_vpad.needed = real_needed

# ---- a placeholder leaves right after the pad above it ----
S.want[1].set()
check(wait_for(lambda: S.plugged[0] and S.plugged[1], 3.0), "pad 2 alone: slot 0 holds a placeholder")
time.sleep(0.2)
S.want[1].clear()
t0 = time.monotonic()
check(wait_for(lambda: not S.plugged[0] and not S.plugged[1], 3.0), "pad 2 leaves: both slots empty")
took = time.monotonic() - t0
check(took < 0.3, f"the placeholder goes at once ({took:.3f} s)")

S.stop.set()
for t in threads:
    t.join(2.0)
check(not any(t.is_alive() for t in threads), "S.stop ends the slot threads at once")
print("VPAD SLOT EVENTS", "OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
