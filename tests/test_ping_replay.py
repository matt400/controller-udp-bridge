"""Receiver with a key: a ping recorded once and replayed later (from another address, after the sender went quiet) must
neither take the sender's address over nor make a gone sender look online (M2). Pings are accepted without a fresh token
(that is how a restarted side learns the clock), so only a ping with a fresh one counts; a stale one gets its pong - to its
own source - and nothing else. A restarted sender (new port, token 0 until our pong) is still taken over at its next ping.
    python3 tests/test_ping_replay.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_net
from proto import T_PING, Codec

SENDER, MOVED, ATTACKER = ("192.168.1.20", 40000), ("192.168.1.20", 40001), ("192.168.1.66", 40000)
KEY = b"ping-replay-test-key-0123456789"
pc_ms = [5_000_000]                                       # the receiver's clock (ms) - moved by hand
C.KEY, C.KEY_FIXED, C.KEY_PENDING, C.PEER_PIN = KEY, False, False, ""
N.codec = Codec(KEY, token=lambda: 0, now_ms=lambda: pc_ms[0])
tx_token = [None]                                         # what the sender knows of the PC clock (None = nothing yet)
tx = Codec(KEY, token=lambda: tx_token[0])
link, debug = rx_net.LinkStats(C.NUM_PADS), rx_net._DebugStats()
out = []                                                  # where the receiver sent something
N.send_to = lambda pkt, addr: out.append(addr)
pongs_to = out


def deliver(data, addr, now):
    rx_net._dispatch(data, addr, time.perf_counter_ns(), now, link, debug)


def ping(t0):
    return tx.pack(T_PING, 255, t0)


S.peer, S.last_pkt, rx_net._times.peer = None, 0.0, float("-inf")
t = time.monotonic()
deliver(ping(1), SENDER, t)
check(S.peer is None and S.last_pkt == 0.0 and pongs_to == [SENDER],
      "a sender that does not know our clock yet (token 0): pong to its address, but not yet the sender's address / online")
tx_token[0] = pc_ms[0]
recorded = ping(2)
deliver(recorded, SENDER, t + 0.25)
check(S.peer == SENDER and S.last_pkt == t + 0.25 and S.sender_online(t + 0.3), "a ping with a fresh token: the sender, online")

# the sender goes quiet; 4 s later the attacker replays the recorded ping from his own address
pc_ms[0] += 4000
N.codec._seen.clear()                                     # 4 s on: the exact-replay memory (FRESH_WINDOW_S) has let it go
out.clear()
deliver(recorded, ATTACKER, t + 4.25)
check(S.peer == SENDER, "a replayed ping from another address does not take the sender's address over")
check(S.last_pkt == t + 0.25 and not S.sender_online(t + 4.3), "and does not make the gone sender look online")
check(out == [ATTACKER], f"{out}: its only effect: a pong to its own source (which the sender would reject anyway)")
N.codec._seen.clear()
deliver(recorded, SENDER, t + 4.5)
check(S.last_pkt == t + 0.25, "replayed from the sender's own address: no sign of life either")

# the real sender restarts with a new source port: token 0 until our pong, then a fresh one
tx_token[0] = None
out.clear()
deliver(ping(3), MOVED, t + 5.0)
check(S.peer == SENDER and out == [MOVED], "the restarted sender's first ping: a pong to its new port, the address not moved yet")
tx_token[0] = pc_ms[0]
deliver(ping(4), MOVED, t + 5.25)
check(S.peer == MOVED and S.sender_online(t + 5.3), "its next ping (fresh token): the new address taken over, online")
sys.exit(1 if fails else 0)
