"""Receiver: the link statistics after a sender restart. The new sender starts from a random sequence number and a random clock:
the loss / rate counters and the jitter must follow it at once, while late, repeated and replayed packets change nothing.
    python3 tests/test_sender_restart_link.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_diag
from chk import check, fails

MS = 1_000_000
DT = 0.005

# ---------- sequence numbers ----------
for start in (30000, 45000):             # behind the last number / ahead of it
    link, now = N.LinkStats(2), 100.0
    for k in range(200):
        link.packet(40000 + k, now)
        now += DT
    link.packet(40100, now)
    check(link.late == 1, "a late packet while the link is alive: counted as late")
    now += 2.0                           # the sender restarts
    link.got = link.expected = link.late = 0
    for k in range(400):
        link.packet((start + k) & 0xFFFF, now)
        now += DT
    check((link.got, link.expected, link.late) == (399, 399, 0), f"restart at {start}: counted from the 2nd packet ({link.got}, late {link.late})")


# ---------- jitter ----------
def run(net, offset, arrival, now, n):
    """n pings 250 ms apart that arrive with a 20 ms swing."""
    for k in range(n):
        net.ping(offset + k * 250 * MS, arrival + k * 250 * MS + (k % 2) * 20 * MS, now + k * 0.25)


for name, offset in (("lower", 10 ** 15), ("higher", 9 * 10 ** 17)):
    net = rx_diag.NetDiag()
    run(net, 5 * 10 ** 17, 0, 10.0, 10)
    run(net, offset, 3300 * MS, 12.8, 20)          # 0.55 s after the last ping: too short for the silence rule
    check(net.jitter_ms is not None and 10 < net.jitter_ms < 21, f"a restart with a {name} clock: the jitter follows ({net.jitter_ms} ms)")

net = rx_diag.NetDiag()
run(net, 5 * 10 ** 17, 0, 10.0, 10)
before = net.jitter_ms
net.ping(5 * 10 ** 17 - 3600 * 1000 * MS, 2300 * MS, 12.3)
check(net.jitter_ms == before, "one replayed ping from an hour ago changes nothing")
net.ping(5 * 10 ** 17 - 3600 * 1000 * MS, 2310 * MS, 12.31)
check(net.jitter_ms == before, "the same one replayed twice neither")
net.ping(5 * 10 ** 17 + 2500 * MS, 2500 * MS, 12.5)
check(net.jitter_ms is not None and net.jitter_ms < 21, f"the next real ping goes on from there ({net.jitter_ms} ms)")
sys.exit(1 if fails else 0)
