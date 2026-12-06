"""Receiver without an HMAC key: a host on the LAN must not freeze the sender's pad stream or take the sender's address over.

A packet whose length fits only a signed variant arms a window in which ambiguous lengths (state + HMAC = state2) are rejected -
only for the source that sent it. And while the sender is alive, no unsigned packet from another address moves S.peer (where
rumble, triggers, LEDs and settings go); a restarted sender with a new port is taken once the old address has gone silent.
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import proto
from proto import BY_SIZE, HEADER_LEN, MAC_LEN, T_STATE2, Codec

SENDER, ATTACKER, KEYED = ("192.168.1.20", 40000), ("192.168.1.66", 5005), ("192.168.1.30", 41000)

# a length that fits only a signed packet (plain length + MAC fits a type, the plain length alone fits none) - e.g. a keyed
# sender's ping; and the sender's state2, whose length is also state + MAC (ambiguous)
wire, plain_len = next((w, n) for (w, n) in BY_SIZE if (w, n + MAC_LEN) not in BY_SIZE)
signed_only = bytes([(proto.VER << proto.VER_SHIFT) | wire]) + bytes(HEADER_LEN - 1 + plain_len + MAC_LEN)
state2 = bytes([(proto.VER << proto.VER_SHIFT) | proto.WIRE[T_STATE2]]) + bytes(HEADER_LEN - 1 + proto.BODY[T_STATE2].size)
check((proto.WIRE[T_STATE2], len(state2) - HEADER_LEN - MAC_LEN) in BY_SIZE, "state2 is the ambiguous length (state + HMAC)")

rx = Codec()
rx.parse(signed_only, ATTACKER)
check(rx.parse(state2, SENDER) is not None and rx.parse(state2, SENDER)[0] == T_STATE2,
      "a forged signed-only packet from another host: the sender's state2 keeps flowing")
check(rx.parse(signed_only, ATTACKER) is None, "the signed-only packet itself is rejected")
check(rx.parse(state2, ATTACKER) is None, "ambiguous lengths from the host that showed the key evidence: rejected for a while")
rx.parse(signed_only, KEYED)
check(time.monotonic() - rx.mismatch_t < 1, "the evidence still counts for the key-mismatch warning")
rx2 = Codec()
rx2.parse(signed_only)
check(rx2.parse(state2) is None, "without addresses (one source): the old behaviour")

# ---------- S.peer without a key ----------
import rx_net
from rx_config import C
C.KEY = b""
S.peer, rx_net._times.peer = None, float("-inf")
now = 100.0
rx_net._adopt_peer(SENDER, now)
rx_net._adopt_peer(ATTACKER, now + 0.1)
check(S.peer == SENDER, "no key: an unsigned packet from another host does not take the live sender's address")
rx_net._adopt_peer(SENDER, now + 1.0)
rx_net._adopt_peer(ATTACKER, now + 1.0 + S.SENDER_TIMEOUT - 0.1, from_ping=True)
check(S.peer == SENDER, "no key: nor does a ping")
NEW = (SENDER[0], 40001)
rx_net._adopt_peer(NEW, now + 1.0 + S.SENDER_TIMEOUT + 0.1)
check(S.peer == NEW, "the old address silent for SENDER_TIMEOUT: a restarted sender (new port) is taken")

C.KEY = b"k"
S.peer, rx_net._times.peer = SENDER, now
rx_net._adopt_peer(KEYED, now + 0.1)
check(S.peer == KEYED, "with a key an authenticated, fresh packet moves the address at once")
rx_net._adopt_peer(ATTACKER, now + 0.2, from_ping=True)
check(S.peer == KEYED, "with a key a replayed ping does not")
C.KEY = b""
sys.exit(1 if fails else 0)
