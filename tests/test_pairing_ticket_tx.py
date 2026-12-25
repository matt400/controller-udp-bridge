"""Sender pairing, gesture first: a hello only notes the window's request, Create + Options on a pad issue a ticket that goes
to the PC alone, and the exchange runs only for the hello that carries it. Someone who spoofs the PC's address but cannot
read its traffic can neither start an exchange (nor spend the MAX_REVEALS budget), nor take the request's place, nor cancel
the user's pairing (a regression of the security audit of 2026-12-04, finding S5: a forged hello cancelled the running
session, and three forged hello + reveal pairs made every pairing PAIR_BUSY for two minutes).
    python3 tests/test_pairing_ticket_tx.py sender"""
import asyncio, os, sys, time
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
import tempfile
from chk import check, fails
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import C
import pairing as P
import sender_net as net, sender_pairing as SP, sender_state as state
from sender_ctrl import Ctrl

C.PAIR_FILE = os.path.join(tempfile.mkdtemp(), "paired.json")
C.KEY, C.KEY_FIXED = b"", False
out = []
net.send_raw = net.link.send_raw = out.append
SP.ARM_HOLD_S = 0.05


def packets(op, session=None):
    found = [v for o, v in (P.parse(p) for p in out) if o == op]
    return [v for v in found if session is None or v[0] == session]


def hello(session, party=None, nonce=None):
    """A hello with this session id; the commitment is to the given (or fresh) values."""
    party, nonce = party or P.Party(), nonce or P.new_nonce()
    SP.on_packet(P.pack(P.OP_HELLO, 0, session, P.commitment(session, nonce, party.public)))
    return party, nonce


def forged_pair():
    """What a spoofer can send blind: a hello with his own session and the reveal his commitment matches."""
    s, party, nonce = P.new_session(), P.Party(), P.new_nonce()
    return (P.pack(P.OP_HELLO, 0, s, P.commitment(s, nonce, party.public)), P.pack(P.OP_REVEAL, 0, s, nonce, party.public))


# made up front: a key pair costs milliseconds, and 50 of them made inside a flood stretched it past REPLY_GAP_S on a busy machine
FORGED = [forged_pair() for _ in range(150)]


def forged_exchange():
    """Send one ready forged hello + reveal pair."""
    for pkt in FORGED.pop():
        SP.on_packet(pkt)


async def hold(c, seconds):
    c.mask = P.ARM_BITS; SP.on_mask(c)
    await asyncio.sleep(seconds)
    c.mask = 0; SP.on_mask(c)


async def main():
    c = Ctrl(0, "aa:bb:cc:dd:ee:06", None, None, None)
    pulses = []
    c.local_pulse = pulses.append
    state.active[c.key] = c

    # 1. no request: Create + Options in a game do nothing
    await hold(c, SP.ARM_HOLD_S + 0.05)
    check(not pulses and not packets(P.OP_OPEN), "Create + Options without a request from the window: no ticket, no pulse")

    # 2. blind spoofing before the gesture: no exchange, no budget, at most one answer per REPLY_GAP_S
    for _ in range(50):
        forged_exchange()
    check(SP.current is None and not SP._reveals, "50 forged hello + reveal pairs: no exchange, the budget untouched")
    check([v[1] for v in packets(P.OP_REPLY)] == [P.PAIR_NEED_ARM, P.PAIR_IN_USE],
          f"a flood of hellos: one bare answer per REPLY_GAP_S for the request and for the rest, not one each (no reflection "
          f"to the PC): {[v[1] for v in packets(P.OP_REPLY)]}")
    SP.reset(); out.clear()

    # 3. the window's request stays while its hellos come: a forged one cannot take its place
    window = P.new_session()
    party, nonce = hello(window)
    check(packets(P.OP_REPLY, window)[-1][1] == P.PAIR_NEED_ARM, "the window's hello: PAIR_NEED_ARM, no values")
    check(packets(P.OP_REPLY, window)[-1][3] == bytes(P.PUB_LEN) and SP.current is None,
          "no Diffie-Hellman before the gesture")
    intruder = P.new_session()
    SP._other_replied = float("-inf")
    hello(intruder)
    check(SP._request.session == window and packets(P.OP_REPLY, intruder)[-1][1] == P.PAIR_IN_USE,
          "another hello while the request is alive: PAIR_IN_USE, the window's request kept")

    # 4. the gesture: the ticket goes to the PC, tied to the window's request
    await hold(c, SP.ARM_HOLD_S + 0.05)
    opens = packets(P.OP_OPEN)
    check(opens and all(v[0] == window for v in opens) and pulses == ["pair_armed"], "the gesture: OP_OPEN for the window's request, blue pulse")
    ticket = opens[-1][1]
    check(ticket != window and len(ticket) == P.SESSION_LEN, "the ticket is a fresh id, not the request's")
    n = len(packets(P.OP_OPEN))
    await asyncio.sleep(P.OPEN_EVERY_S * 2 + 0.05)
    check(len(packets(P.OP_OPEN)) > n, "OP_OPEN repeats until the ticket's hello arrives")

    for _ in range(20):
        forged_exchange()
    hello(P.new_session())
    check(SP.current is None and not SP._reveals and SP._ticket is not None,
          "forged hellos and reveals after the gesture (without the ticket): no exchange, the ticket stands")

    party, nonce = hello(ticket)
    reply = packets(P.OP_REPLY, ticket)
    check(reply and reply[-1][1] == P.PAIR_WAITING and SP.current is not None and SP.current.pad is c and SP._ticket is None,
          "the ticket's hello: the exchange starts on the pad that made the gesture, the ticket is used up")
    n = len(packets(P.OP_OPEN))
    await asyncio.sleep(P.OPEN_EVERY_S * 2)
    check(len(packets(P.OP_OPEN)) == n, "no more OP_OPEN after the ticket's hello")
    SP.on_packet(P.pack(P.OP_REVEAL, 0, ticket, nonce, party.public))
    check(SP.current.status == P.PAIR_ARMED and packets(P.OP_STATUS, ticket)[-1][1] == P.PAIR_ARMED,
          "the reveal: armed at once (the gesture came first)")

    # 5. the user's attempt survives forged hellos and cancels
    s = SP.current
    for _ in range(10):
        forged_exchange()
        SP.on_packet(P.pack(P.OP_CANCEL, 0, P.new_session()))
    SP.on_packet(P.pack(P.OP_CANCEL, 0, window))           # the request's id no longer means the exchange
    check(SP.current is s and s.status == P.PAIR_ARMED and len(SP._reveals) == 1,
          "forged hellos, reveals and cancels: the user's exchange goes on, the budget counts only it")
    c.mask = s.derived.sequence[0]; SP.on_mask(c); c.mask = 0; SP.on_mask(c)
    check(s.presses == 1, "the presses on the arming pad count")
    SP.on_packet(P.pack(P.OP_CANCEL, 0, ticket))
    check(SP.current is None and packets(P.OP_STATUS, ticket)[-1][1] == P.PAIR_CANCELLED, "the window's cancel (the ticket) ends it")
    SP.reset(); out.clear(); pulses.clear()

    # 6. a ticket nobody answers runs out: red pulse, withdrawn
    SP.OPEN_S = 0.2
    hello(window)
    await hold(c, SP.ARM_HOLD_S + 0.05)
    await asyncio.sleep(0.3)
    check(SP._ticket is None and pulses == ["pair_armed", "fail"], f"the ticket unanswered for OPEN_S: withdrawn, red pulse ({pulses})")
    SP.OPEN_S = P.OPEN_S

    # 7. a request whose window stopped sending gives way; the gesture needs a live request
    SP._request.seen = time.monotonic() - P.REQUEST_ALIVE_S - 0.1
    pulses.clear(); out.clear()
    await hold(c, SP.ARM_HOLD_S + 0.05)
    check(not pulses and not packets(P.OP_OPEN), "a stale request: Create + Options issue nothing")
    other = P.new_session()
    hello(other)
    check(SP._request.session == other and packets(P.OP_REPLY, other)[-1][1] == P.PAIR_NEED_ARM,
          "a stale request gives way to a new window's one")
    SP.reset(); out.clear(); pulses.clear()

    # 8. the window's hellos get lost for a moment during the hold: the same hold counts when they are back
    hello(window)
    c.mask = P.ARM_BITS; SP.on_mask(c)
    SP._request.seen = time.monotonic() - P.REQUEST_ALIVE_S - 0.1
    await asyncio.sleep(SP.ARM_HOLD_S + 0.05)
    check(not pulses and not packets(P.OP_OPEN), "no hellos when the hold is over: no ticket yet")
    hello(window)
    await asyncio.sleep(P.OPEN_EVERY_S + 0.05)
    check(pulses == ["pair_armed"] and packets(P.OP_OPEN, window), "the hellos are back, the buttons still held: the ticket goes out")
    SP.reset(); out.clear(); pulses.clear()
    hello(window)
    SP.on_mask(c)
    SP._request.seen = time.monotonic() - P.REQUEST_ALIVE_S - 0.1
    await asyncio.sleep(SP.ARM_HOLD_S + 0.05)
    c.mask = 0; SP.on_mask(c)
    hello(window)
    await asyncio.sleep(P.OPEN_EVERY_S + 0.05)
    check(not pulses and SP._hold is None, "released during the gap: nothing goes out")
    SP.reset()


asyncio.run(main())
sys.exit(1 if fails else 0)
