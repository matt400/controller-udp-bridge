"""Receiver: net loop checks, peer takeover by pings, the repeat scheduler, the latency summary.
    python3 tests/test_net_loop_checks.py receiver"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *

from chk import check, fails


# periodic checks keep running when _receive() yields nothing (junk datagram / timeout)
calls = {"stale": 0}
orig_recv, orig_stale = N._receive, N.check_stale
def junk_recv():
    time.sleep(0.005)
    return None
N._receive = junk_recv
N.check_stale = lambda now: calls.__setitem__("stale", calls["stale"] + 1)
S.stop.clear()
th = threading.Thread(target=N.net_loop, daemon=True); th.start()
time.sleep(0.5)
S.stop.set(); th.join(2)
N._receive, N.check_stale = orig_recv, orig_stale
S.stop.clear()
check(calls["stale"] >= 2, f"net_loop runs the silence checks without any valid packet ({calls['stale']})")

# an exception in a packet handler or in one check: reported, the thread goes on and check_stale still releases held buttons
import rx_padin
from proto import CMD_UPDATE, T_CMD, Codec
errors, cleared = [], []
ctl = Codec().pack(T_CMD, 255, CMD_UPDATE, 0)
def ctl_recv():
    time.sleep(0.002)
    return ctl, ("10.0.0.1", 5000), 0
def boom(*_a):
    raise RuntimeError("handler bug")
def boom_check(*_a):
    raise RuntimeError("check bug")
orig = (N._receive, N._on_control, N.check_key, N._handle_error, rx_padin.clear_slot)
N._receive, N._on_control, N.check_key = ctl_recv, boom, boom_check
N._handle_error = lambda e, now: errors.append(repr(e))
rx_padin.clear_slot = lambda i, forget_id=False: cleared.append(i)
S.alive[0], S.last_seen[0] = True, time.monotonic()      # a pad holding its last state; the sender goes quiet now
S.stop.clear()
th = threading.Thread(target=N.net_loop, daemon=True); th.start()
time.sleep(C.STALE_S + 0.4)
alive = th.is_alive()
S.stop.set(); th.join(2)
N._receive, N._on_control, N.check_key, N._handle_error, rx_padin.clear_slot = orig
S.stop.clear(); S.alive[0] = False
check(alive and any("handler bug" in e for e in errors) and any("check bug" in e for e in errors),
      f"a raising control handler and a raising check are reported, net_loop keeps running ({len(errors)})")
check(0 in cleared, "check_stale still runs after the other check raised: the held state is released after stale_s")

# every check in turn raises: all the others still run, whatever their order in _checks
import types, rx_pairing
NAMES = ("stale", "link", "watch", "key", "pairing")
orig = (N.check_stale, N.check_key, rx_pairing.tick, N._handle_error)
N._handle_error = lambda e, now: None
try:
    for bad in NAMES:
        ran = []
        def tick(name, bad=bad, ran=ran):
            def run(_now):
                ran.append(name)
                if name == bad:
                    raise RuntimeError(name)
            return run
        N.check_stale, N.check_key, rx_pairing.tick = tick("stale"), tick("key"), tick("pairing")
        N._checks(0.0, types.SimpleNamespace(tick=tick("link")), types.SimpleNamespace(tick=tick("watch")))
        check(sorted(ran) == sorted(NAMES), f"{bad} raises: every other check still runs ({ran})")
finally:
    N.check_stale, N.check_key, rx_pairing.tick, N._handle_error = orig

# a thread that crashes shows up in the window's event log, not only in print (pythonw: no console)
import rx_events as ev
seen = []
orig_err = ev.error
ev.error = lambda text: seen.append(text)
runs = []
def crash_once():
    runs.append(1)
    if len(runs) == 1:
        raise ValueError("loop bug")
try:
    S.run_forever("demo", crash_once)
finally:
    ev.error = orig_err
check(len(runs) == 2 and any("demo" in t and "loop bug" in t for t in seen), f"run_forever: the restart is in the event log ({seen})")

# without a key no packet from another address moves a live peer (pings with a key: test_ping_replay.py)
real, other = ("10.0.0.1", 5000), ("10.0.0.9", 6000)
old_key = C.KEY
try:
    C.KEY = None
    S.peer = real; N._times.peer = time.monotonic()
    N._adopt_peer(other, time.monotonic() + 0.1)
    check(S.peer == real, "no key: a packet from another address does not move a live peer")
finally:
    C.KEY = old_key
    S.peer = None

# repeat scheduler: one copy now, the rest later, same packet; flush sends the pending ones at once
sent = []
orig_peer = N.send_peer
N.send_peer = lambda pkt: sent.append((time.monotonic(), pkt))
try:
    N.send_repeat = ORIG_SEND_REPEAT
    t0 = time.monotonic()
    N.send_repeat(b"abc", 3)
    check(len(sent) == 1, "repeat: the first copy goes out at once")
    time.sleep(N.REPEAT_DELAYS[1] + 0.05)
    check(len(sent) == 3 and all(p == b"abc" for _t, p in sent), f"repeat: the remaining copies follow ({len(sent)})")
    check(sent[2][0] - t0 >= N.REPEAT_DELAYS[1] - 0.005, "repeat: copies are not early")
    sent.clear()
    N.send_repeat(b"x", 3); N.flush_repeats()
    check(len(sent) == 3, "repeat: flush_repeats sends the pending copies immediately")
    time.sleep(N.REPEAT_DELAYS[-1] + 0.05)
    check(len(sent) == 3, "repeat: nothing is sent twice after the flush")
    before = threading.active_count()
    for _ in range(200):
        N.send_repeat(b"y", 3)
    check(threading.active_count() <= before + 1, "repeat: no thread per copy")
    N.flush_repeats()
finally:
    N.send_peer = orig_peer

# latency summary still filters by window
import rx_latency as L
L._samples.clear()
check(L.summary(0) is None, "latency: no samples -> None")

sys.exit(1 if fails else 0)
