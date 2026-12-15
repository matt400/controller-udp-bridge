"""Receiver over a bad Wi-Fi link, simulated in the test (what tc netem would do in CI): packets of a pad stream are lost,
duplicated and reordered on the way. The receiver must never apply an older state over a newer one, nor apply a copy twice,
and once the link calms down (the sender's heartbeat repeats the last state) it shows exactly the last state sent.
    python3 tests/test_lossy_link.py receiver"""
import heapq, itertools, os, random, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_net
from proto import T_STATE, Codec

rng = random.Random(int(os.environ.get("NETEM_SEED", "20261208")))
LOSS, DUP, JITTER_MS = 0.2, 0.1, 30.0                     # ~ "tc netem loss 20% duplicate 10% delay 5ms 30ms"
link, debug = rx_net.LinkStats(C.NUM_PADS), rx_net._DebugStats()
tx = Codec()
tx._seq = itertools.count(0xFFFF - 100)                     # the 16-bit number wraps in the middle of the stream
SENDER = ("192.168.1.20", 40000)
S.peer = None


def state_pkt(lx):
    return tx.pack(T_STATE, 0, lx, 128, 0, 128, 128, 0, 0, 0, 0, 80, 0, 0, 0, 8192, 0, 0, 0)


# the sender: lx counts up 1..200 every 4 ms, then 20 heartbeats of the last state (the stream calms down)
sent = [(k * 4.0, state_pkt(min(k + 1, 200))) for k in range(220)]
wire = []                                                  # (arrival ms, n, packet) after the simulated link
n = 0
for t_ms, pkt in sent:
    if rng.random() < LOSS and t_ms < 800:                # the last heartbeats get through (a calm link at the end)
        continue
    for _copy in range(2 if rng.random() < DUP else 1):
        n += 1
        heapq.heappush(wire, (t_ms + (rng.uniform(0, JITTER_MS) if t_ms < 800 else 0), n, pkt))
seen_lx, vers, t0 = [], [], time.monotonic()
while wire:
    at_ms, _n, pkt = heapq.heappop(wire)
    rx_net._dispatch(pkt, SENDER, 0, t0 + at_ms / 1000, link, debug)
    out = S.output(0)                                       # what the virtual pad's report is built from
    seen_lx.append(out.lx); vers.append(S.states[0].ver)
check(all(b >= a for a, b in itertools.pairwise(seen_lx)), "a late (reordered) or duplicated packet never moves the state back")
check(seen_lx[-1] == 200 and S.alive[0], f"after the link calms down the receiver shows the last state sent ({seen_lx[-1]})")
check(all((b > a) == (y > x) for (a, b), (x, y) in zip(itertools.pairwise(seen_lx), itertools.pairwise(vers), strict=True)),
      "a copy or a heartbeat makes no new report (ver moves only with the state)")
check(link.last == int.from_bytes(sent[-1][1][2:4], "big"), "the link statistics follow the number over its wrap")
check(link.dup > 0 and link.late > 0, f"the duplicates and the late packets were counted ({link.dup} dup, {link.late} late)")
sys.exit(1 if fails else 0)
