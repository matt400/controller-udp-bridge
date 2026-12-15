"""Receiver without an HMAC key: while the sender is alive, packets from any other host are dropped, not just kept off S.peer.

    python3 tests/test_unkeyed_foreign_host.py receiver

Before the fix a second host on the LAN could not take the sender's address, but its unsigned packets were still handled:
pad state, log events (T_EVENT did not look at the source at all), the Bluetooth list, build / update messages, sender
settings and self-test records. Now every such packet from another address is dropped until the real sender has been
silent for SENDER_TIMEOUT; then the new address is taken over as before (a restarted sender).
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_bt
import rx_events as ev
import rx_net as N
import rx_settings as R
from proto import (BTF_LIST, BTS_OK, NO_PAD, T_BTDEV, T_BTSTATE, T_BUILD3, T_CFGVAL, T_EVENT, T_PING, T_STATE, T_STRES, T_UPDMSG,
                   Codec, SeqFilter)

SENDER, ATTACKER = ("192.168.1.20", 40000), ("192.168.1.66", 5005)
C.KEY = b""
N.codec = Codec()
N.send_peer = lambda pkt: None
S.peer, N._times.peer = None, float("-inf")
S.seen = SeqFilter(1.0)
R.apply(R.Settings(log=R.LogConfig(sender=True)))
link, debug = N.LinkStats(C.NUM_PADS), N._DebugStats()
real, fake = Codec(), Codec()


def state(lx):
    return (lx, 128, 128, 128, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)


def send(codec, addr, t, idx, *vals, at):
    pkt = codec.pack(t, idx, *vals)
    assert pkt is not None
    N._dispatch(pkt, addr, time.perf_counter_ns(), at, link, debug)


now = time.monotonic()
send(real, SENDER, T_STATE, 0, *state(100), at=now)
check(S.peer == SENDER and S.states[0].lx == 100, "the real sender is adopted and its state lands")
S.ignore_until[0] = 0.0

# ---------- the attacker, while the sender is alive ----------
n_events, bt_before = len(ev._events), rx_bt.devices
rejected = debug.rejected
t = now + 0.5
send(fake, ATTACKER, T_STATE, 0, *state(255), at=t)
check(S.states[0].lx == 100, "a foreign state packet does not change the pad's state")
send(fake, ATTACKER, T_EVENT, 0, 1, 0, 1, 0, b"forged", at=t)
send(fake, ATTACKER, T_EVENT, NO_PAD, 2, 0, 1, 0, b"forged", at=t)
check(len(ev._events) == n_events, "foreign events do not reach the log")
send(fake, ATTACKER, T_BTSTATE, NO_PAD, BTS_OK, BTF_LIST, 0, 0, 1, 7, 0, 0, bytes(6), at=t)
send(fake, ATTACKER, T_BTDEV, NO_PAD, 7, 0, 1, b"\x11" * 6, -40, 0, b"Wireless Controller", at=t)
check(rx_bt.devices == bt_before and (rx_bt.status is None or rx_bt.status.gen != 7), "the Bluetooth list is not replaced")
build_before, msg_before = S.sender_build, S.sender_update_msg
send(fake, ATTACKER, T_BUILD3, NO_PAD, b"evil000", 1, 0, bytes(6), bytes(4), 0, at=t)
send(fake, ATTACKER, T_UPDMSG, NO_PAD, b"run evil.exe", at=t)
check(S.sender_build == build_before and S.sender_update_msg == msg_before, "no foreign build / update message")
seen_before = len(S.seen._seen)
send(fake, ATTACKER, T_CFGVAL, NO_PAD, 0, 0, 0, 0, 1.0, 1.0, at=t)
send(fake, ATTACKER, T_STRES, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, at=t)
check(len(S.seen._seen) == seen_before, "foreign settings / self-test records reach no filter or handler")
send(fake, ATTACKER, T_PING, 0, 12345, at=t)
check(S.peer == SENDER, "the sender's address stays")
check(debug.rejected - rejected == 10, f"every foreign packet is counted as rejected ({debug.rejected - rejected})")

# ---------- the real sender keeps working ----------
send(real, SENDER, T_STATE, 0, *state(110), at=t + 0.1)
check(S.states[0].lx == 110, "the real sender's packets still land")
send(real, SENDER, T_EVENT, NO_PAD, 3, 0, 1, 0, b"real", at=t + 0.1)
check(len(ev._events) == n_events + 1, "the real sender's events still reach the log")

# ---------- after SENDER_TIMEOUT of silence the new address is taken over ----------
for k in range(30):                       # the new address sends all the time (a restarted sender does): it must not keep the old one alive
    send(fake, ATTACKER, T_STATE, 0, *state(201), at=t + 0.1 + k * 0.1)
check(S.peer == SENDER and S.states[0].lx == 110, "not before the timeout, however much it sends")
later = t + 0.1 + S.SENDER_TIMEOUT + 0.1
send(fake, ATTACKER, T_STATE, 0, *state(200), at=later)
check(S.peer == ATTACKER and S.states[0].lx == 200, "the old address silent for SENDER_TIMEOUT: the new one is taken (as before)")

# ---------- with a key the source address is not what decides ----------
C.KEY = b"k"
check(not N._foreign(SENDER, later + 0.1), "with a key no packet is dropped for its address")
C.KEY = b""
sys.exit(1 if fails else 0)
