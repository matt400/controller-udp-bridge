"""Receiver and proto.SeqFilter: forged packets must not grow the duplicate filter without bound.

    python3 tests/test_seq_filter_limit.py receiver

Without an HMAC key any host on the LAN can send self-test records (stres). Their filter key carries the slot, the record
kind and its flags, so before the fix 16 million distinct keys could be added to S.seen and never expired. Now a slot
outside NUM_PADS is dropped before any SeqFilter, and SeqFilter itself keeps at most ``max_keys`` streams: the silent ones go
first, then the oldest.
"""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails, raises
from proto import T_STRES, Codec, SeqFilter

# ---------- SeqFilter on its own ----------
f = SeqFilter(1.0, max_keys=4)
for k in range(4):
    check(f.fresh(k, 1, 10.0), f"stream {k}: the first packet is fresh")
check(not f.fresh(0, 1, 10.1), "a duplicate within the window is dropped")
check(f.fresh(0, 2, 10.1), "the next number of stream 0 is accepted (it becomes the newest)")
f.fresh(4, 1, 10.2)
check(len(f._seen) == 4, "full table, all within the window: the oldest stream is dropped, the size stays at the cap")
check(1 not in f._seen and 0 in f._seen, "the oldest is the least recently accepted one (0 got a new packet, 1 did not)")
f.fresh(5, 1, 12.0)
check(list(f._seen) == [5], "full table, every stream silent for the window: all of them are cleared, the new one stays")
g = SeqFilter(1.0)
check(g.fresh("a", 10, 0.0) and not g.fresh("a", 9, 0.1) and g.fresh("a", 11, 0.2), "order check unchanged")
check(g.fresh("a", 3, 1.5), "after the window any number is accepted again (a restarted peer)")
raises(ValueError, lambda: SeqFilter(1.0, max_keys=0), "a cap below 1 is refused")

# ---------- receiver: 100k forged stres packets with a random slot / kind / flags ----------
import rx_net as N
C.KEY = b""
N.codec = Codec()
N.send_peer = lambda pkt: None
S.peer, N._times.peer = None, float("-inf")
S.seen = SeqFilter(1.0)
link, debug = N.LinkStats(C.NUM_PADS), N._DebugStats()
rng = random.Random(20261207)
ADDR = ("192.168.1.66", 5005)
forger = Codec()
t0 = time.monotonic()
for n in range(100_000):
    pkt = forger.pack(T_STRES, rng.randrange(256), rng.randrange(256), rng.randrange(256), 0, 0, 0, 0, 0, 0, 0)
    assert pkt is not None
    N._dispatch(pkt, ADDR, time.perf_counter_ns(), t0 + n * 1e-5, link, debug)     # 1 s in all: every key inside the window
size = len(S.seen._seen)
check(size <= S.seen.max_keys, f"100k forged stres packets: S.seen stays within its cap ({size} <= {S.seen.max_keys})")
check(all(k[1] < C.NUM_PADS for k in S.seen._seen), "no key for a slot outside NUM_PADS reached the filter")

S.seen = SeqFilter(1.0)
for n in range(100_000):          # valid slots only: every packet reaches the filter, the kind / flags give ~65k keys per slot
    pkt = forger.pack(T_STRES, rng.randrange(C.NUM_PADS), rng.randrange(256), rng.randrange(256), 0, 0, 0, 0, 0, 0, 0)
    assert pkt is not None
    N._dispatch(pkt, ADDR, time.perf_counter_ns(), t0 + n * 1e-5, link, debug)
size = len(S.seen._seen)
check(size == S.seen.max_keys, f"100k forged stres packets for valid slots: the cap holds ({size} == {S.seen.max_keys})")

S.seen = SeqFilter(1.0)
for _ in range(1000):
    pkt = forger.pack(T_STRES, C.NUM_PADS + rng.randrange(256 - C.NUM_PADS), 1, 1, 0, 0, 0, 0, 0, 0, 0)
    assert pkt is not None
    N._dispatch(pkt, ADDR, time.perf_counter_ns(), t0, link, debug)
check(len(S.seen._seen) == 0, "stres for slots >= NUM_PADS only: nothing is added")
sys.exit(1 if fails else 0)
