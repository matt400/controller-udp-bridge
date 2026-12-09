"""Receiver: a host posing as the sender during pairing (H1) must not get a key the receiver trusts.

With the real sender switched off, a host on the LAN takes the silent sender's address over (a keyless ping), and when the
user clicks "Pair now" it runs the whole exchange itself: it holds the key it agreed with us, so its PAIR_DONE carries a valid
confirmation. The receiver's own challenge (shown only in the window) is what stops it: until it is pressed the key is only
pending - nothing saved, KEY_FEATURES (mouse, shortcuts, master actions) off - and a wrong guess drops it. The real sender,
whose user sees the window, still pairs as before; the sender's address is pinned with the key.
    python3 tests/test_pairing_impostor.py receiver"""
import itertools, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_pairing
rx_pairing.CONFIRM_GRACE_S = 0.0      # presses come right after PAIR_DONE here (the grace has its own check)
from chk import check, fails
import pairing as P
import rx_master
import rx_net
import rx_pairing as RP
from pairing import OP_HELLO, OP_OPEN, OP_REPLY, OP_REVEAL, OP_STATUS, PAIR_ARMED, PAIR_DONE, PAIR_NEED_ARM, PAIR_WAITING
from proto import T_PING, T_STATE, Codec
from rx_config import keyless

SENDER, IMPOSTOR = ("192.168.1.20", 40000), ("192.168.1.66", 40000)
link, debug = rx_net.LinkStats(C.NUM_PADS), rx_net._DebugStats()
out = []                                                   # (packet, address) the receiver sent
N.send_to = lambda pkt, addr: out.append((pkt, addr))
N.send_peer = lambda pkt: out.append((pkt, S.peer))
C.KEY, C.KEY_FIXED, C.PEER_PIN, C.KEY_PENDING = b"", False, "", False
N.codec = Codec()
rx_settings_mouse = list(C.MOUSE_PADS)
C.MOUSE_PADS = [0]


def deliver(data, addr, now=None):
    """One datagram through the receiver's dispatch (authentication, the address rules, pairing, pad packets)."""
    rx_net._dispatch(data, addr, 0, time.monotonic() if now is None else now, link, debug)


def last_to(op, addr):
    found = [P.parse(p)[1] for p, a in out if a == addr and P.is_pairing(p) and P.parse(p)[0] == op]
    return found[-1] if found else None


SEQ = itertools.count(1)


class FakeSender:
    """The sender's half of the exchange, as anyone on the network can run it (the impostor needs nothing secret)."""

    def __init__(self, addr):
        self.addr, self.seq = addr, 0
        self.codec = Codec()
        self.codec._seq = SEQ                              # one counter for both: the receiver's per-slot filter is not per host

    def send(self, op, *vals):
        self.seq += 1
        deliver(P.pack(op, self.seq, *vals), self.addr)

    def pair(self):
        """Answer the window's hellos up to PAIR_DONE; return the agreed key."""
        request, _ = last_to(OP_HELLO, self.addr)
        self.send(OP_REPLY, request, PAIR_NEED_ARM, bytes(16), bytes(P.PUB_LEN))
        ticket = P.new_session()
        self.send(OP_OPEN, request, ticket)
        session, _commit = last_to(OP_HELLO, self.addr)
        party, nonce = P.Party(), P.new_nonce()
        self.send(OP_REPLY, session, PAIR_WAITING, nonce, party.public)
        _, pc_nonce, pc_public = last_to(OP_REVEAL, self.addr)
        d = P.derive(party.shared(pc_public), session, pc_nonce, pc_public, nonce, party.public)
        self.send(OP_STATUS, session, PAIR_ARMED, 0, bytes(16))
        self.send(OP_STATUS, session, PAIR_DONE, 6, P.confirmation(d.key, session))
        self.codec.key = d.key.encode()
        return d.key

    def state(self, mask, i=0):
        """A pad state packet (v2 without a key, v3 signed with the agreed key)."""
        self.codec.token = lambda: 0
        deliver(self.codec.pack(T_STATE, i, 128, 128, 0, 128, 128, 0, 0, 0, mask, 80, 0, 0, 0, 8192, 0, 0, 0), self.addr)

    def press(self, bits):
        self.state(bits)
        self.state(0)


# ---------- the impostor takes a silent sender's address and pairs ----------
real = FakeSender(SENDER)
real.state(0)
check(S.peer == SENDER and S.alive[0], "the real sender with a pad")
S.last_pkt -= S.SENDER_TIMEOUT + 1                          # the phone is switched off: silence
rx_net._times.peer -= S.SENDER_TIMEOUT + 1
fake = FakeSender(IMPOSTOR)
deliver(Codec().pack(T_PING, 255, 1), IMPOSTOR)
check(S.peer == IMPOSTOR and S.sender_online(), "a keyless ping from another host takes the silent sender's address over")
check(RP.refusal() == "recent" and not RP.start(), "pairing refused right after the address was taken over")
S.peer_since -= RP.PEER_SETTLE_S + 1
fake.state(0)                                              # it can forge a pad too
check(RP.refusal() is None and RP.start(), "later the user clicks Pair now")
check(RP.status().peer == IMPOSTOR[0], "the window shows the address it pairs with")
check(last_to(OP_HELLO, IMPOSTOR) is not None and last_to(OP_HELLO, SENDER) is None, "the hello goes to the session's address")
real.send(OP_REPLY, last_to(OP_HELLO, IMPOSTOR)[0], PAIR_NEED_ARM, bytes(16), bytes(P.PUB_LEN))
check(RP.status().phase == RP.HELLO, "a pairing packet from another address than the session's is ignored")
fake_key = fake.pair()
st = RP.status()
check(st.phase == RP.CONFIRM, "the impostor's valid PAIR_DONE: only the receiver's challenge is left")
check(C.KEY == b"" and keyless() and not os.path.exists(C.PAIR_FILE) and N.codec.key == fake_key.encode(),
      "the impostor's key is pending: not saved, not the receiver's key, KEY_FEATURES still off")
check(not rx_master.allowed(0, "mouse") and not rx_master.allowed(0, "actions") and not any(S.mouse_mode),
      "no mouse, no system actions while the key is pending")
check(all(S.states[i].blocked for i in range(C.NUM_PADS)), "its pad input does not reach the game either")
guess = next(b for b in P.SAS_BITS if b != st.sequence[0])  # it never saw the window: any guess is wrong with p = 5/6
fake.press(guess)
st = RP.status()
check(st.phase == RP.FAILED and st.code == RP.CHALLENGE_WRONG, "a wrong press of the challenge ends the session")
check(C.KEY == b"" and N.codec.key == b"" and not C.KEY_PENDING and not os.path.exists(C.PAIR_FILE) and keyless(),
      "the impostor's key is dropped: the receiver stays keyless, nothing saved")
check(not any(S.states[i].blocked for i in range(C.NUM_PADS)), "the pads go back to the game")

# all six buttons at once is no shortcut
S.peer_since -= RP.PEER_SETTLE_S + 1
RP.start()
fake.pair()
fake.press(sum(P.SAS_BITS))
check(RP.status().code == RP.CHALLENGE_WRONG and N.codec.key == b"", "pressing every button at once is a wrong press")

# a challenge nobody presses expires
RP.start()
fake.pair()
RP.tick(time.monotonic() + RP.CONFIRM_TIMEOUT_S + 1)
check(RP.status().phase == RP.FAILED and RP.status().code == P.PAIR_TIMEOUT and N.codec.key == b"" and not C.KEY_PENDING,
      "the challenge not pressed in time: the pending key dropped")

# cancelling during the challenge drops the key too (the sender has finished: nothing is sent to it)
RP.start()
fake.pair()
n = len(out)
RP.cancel()
check(RP.status().phase == RP.IDLE and N.codec.key == b"" and not any(P.is_pairing(p) for p, _ in out[n:]),
      "cancel in the challenge: the key dropped, no cancel packet to a sender that is done")

# ---------- the real sender: the user sees the window and presses the challenge ----------
real.state(0)                                              # back online: the impostor stays silent now
S.last_pkt = time.monotonic()
rx_net._times.peer -= S.SENDER_TIMEOUT + 1
real.state(0)
S.peer_since -= RP.PEER_SETTLE_S + 1
check(S.peer == SENDER and RP.start(), "the real sender back, pairing started")
key = real.pair()
seq = RP.status().sequence
for bit in seq:
    real.press(bit)
st = RP.status()
check(st.phase == RP.DONE and key.encode() == C.KEY and N.codec.key == C.KEY and not keyless(),
      "the right challenge in packets signed with the new key: paired")
check(P.load_key(C.PAIR_FILE) == key and P.load_peer(C.PAIR_FILE) == SENDER[0] == C.PEER_PIN, "the key saved with the pinned address")
check(rx_master.allowed(0, "mouse") and S.mouse_mode[0], "the features beyond the game are on, the mouse is back")

# ---------- a receiver already paired: the pending key switches its features off until the challenge ----------
S.last_pkt -= S.SENDER_TIMEOUT + 1
rx_net._times.peer -= S.SENDER_TIMEOUT + 1
fake.codec.key = b""
deliver(Codec(fake_key.encode(), token=lambda: 0).pack(T_PING, 255, 1), IMPOSTOR)  # garbage for our key: rejected
S.peer, S.last_pkt, S.peer_since = IMPOSTOR, time.monotonic(), 0.0       # however it got there (see M2 for pings)
RP.start()
check(RP.status().pinned == SENDER[0], "re-pairing with another address: the window names the pinned one")
fake.pair()
check(keyless() and key.encode() == C.KEY and not rx_master.allowed(0, "mouse") and not S.mouse_mode[0],
      "a pending key: the receiver's own key is kept but counts as none until the challenge")
fake.press(next(b for b in P.SAS_BITS if b != RP.status().sequence[0]))
check(N.codec.key == key.encode() and not keyless() and SENDER[0] == C.PEER_PIN and S.mouse_mode[0],
      "the wrong guess: back to the receiver's own key, its pin and its mouse")

# ---------- the pinned address follows the paired sender only on its signed packets ----------
MOVED = ("192.168.1.21", 40000)
signed = Codec(key.encode(), token=lambda: 0)
signed._seq = SEQ
deliver(signed.pack(T_STATE, 0, 128, 128, 0, 128, 128, 0, 0, 0, 0, 80, 0, 0, 0, 8192, 1, 0, 0), MOVED)
check(S.peer == MOVED and MOVED[0] == C.PEER_PIN, "a signed, fresh packet from a new address (DHCP): the pin follows")
for _ in range(50):
    if P.load_peer(C.PAIR_FILE) == MOVED[0]:
        break
    time.sleep(0.02)
check(P.load_peer(C.PAIR_FILE) == MOVED[0] and P.load_key(C.PAIR_FILE) == key, "and is saved with the key")
unsigned = Codec()
unsigned._seq = SEQ
deliver(unsigned.pack(T_STATE, 0, 128, 128, 0, 128, 128, 0, 0, 0, 0, 80, 0, 0, 0, 8192, 2, 0, 0), IMPOSTOR)
check(MOVED[0] == C.PEER_PIN, "an unsigned packet from elsewhere does not move it")

C.MOUSE_PADS = rx_settings_mouse
RP.reset()
sys.exit(1 if fails else 0)
