"""Sender pairing with a commitment: the PC's nonce and public value count only when they open the hello's commitment, the
sequence exists only after that reveal, and the number of completed exchanges is capped (MAX_REVEALS per REVEAL_WINDOW_S).
The exchange itself runs for the ticket the gesture issued (test_pairing_ticket_tx.py covers the request and the ticket).

Without the commitment a man in the middle could answer the PC last and try nonces until the window showed the sequence the
real sender expects (a regression of the security audit of 2026-12-04, finding K1).
    python3 tests/test_pairing_commit_tx.py sender"""
import asyncio, os, sys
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


def packets(op):
    return [v for o, v in (P.parse(p) for p in out) if o == op]


class PC:
    """The window's side of one exchange, done by hand: the request, the gesture on pad c, the ticket's hello, the reveal."""

    def __init__(self):
        self.session, self.nonce, self.party = P.new_session(), P.new_nonce(), P.Party()

    def hello(self):
        SP.on_packet(P.pack(P.OP_HELLO, 0, self.session, P.commitment(self.session, self.nonce, self.party.public)))
        reply = [v for v in packets(P.OP_REPLY) if v[0] == self.session]
        return reply[-1] if reply else None

    async def open(self, c):
        """Request, hold Create + Options on c, switch to the ticket from OP_OPEN and send its hello; return the reply."""
        self.hello()
        c.mask = P.ARM_BITS; SP.on_mask(c)
        await asyncio.sleep(SP.ARM_HOLD_S + 0.03)
        c.mask = 0; SP.on_mask(c)
        tickets = [v[1] for v in packets(P.OP_OPEN) if v[0] == self.session]
        assert tickets, "no ticket after the gesture"
        self.session = tickets[-1]
        return self.hello()

    def reveal(self, nonce=None, public=None):
        SP.on_packet(P.pack(P.OP_REVEAL, 0, self.session, nonce or self.nonce, public or self.party.public))


async def main():
    c = Ctrl(0, "aa:bb:cc:dd:ee:05", None, None, None)
    c.local_pulse = lambda name: None
    state.active[c.key] = c

    pc = PC()
    session, code, tx_nonce, tx_public = await pc.open(c)
    check(code == P.PAIR_WAITING and SP.current is not None and SP.current.derived is None,
          "the ticket's hello: the sender answers with its values, no sequence yet (nothing to derive from)")

    pc.reveal(nonce=P.new_nonce())
    check(SP.current is not None and SP.current.derived is None, "a reveal with another nonce than committed: ignored, session kept")
    pc.reveal(public=P.Party().public)
    check(SP.current.derived is None, "a reveal with another public value than committed: ignored")

    out.clear()
    pc.reveal()
    expected = P.derive(pc.party.shared(tx_public), session, pc.nonce, pc.party.public, tx_nonce, tx_public).sequence
    check(SP.current.derived is not None and SP.current.derived.sequence == expected,
          "the matching reveal: both sides derive the same sequence")
    check([v[1] for v in packets(P.OP_STATUS)] == [P.PAIR_ARMED], "the reveal is acknowledged with PAIR_ARMED (the gesture came first)")
    out.clear(); pc.reveal()
    check([v[1] for v in packets(P.OP_STATUS)] == [P.PAIR_ARMED], "a repeated reveal only resends the status")

    # the budget: MAX_REVEALS completed exchanges per window, then PAIR_BUSY (a man in the middle cannot keep rolling the
    # sender's sequence until it matches the one on the screen)
    SP.reset(); out.clear()
    for n in range(P.MAX_REVEALS):
        p = PC(); await p.open(c); p.reveal()
        check(SP.current.derived is not None, f"exchange {n + 1} of {P.MAX_REVEALS} completes")
        SP._cancel(p.session)
    late = PC()
    reply = await late.open(c)
    check(reply is not None and reply[1] == P.PAIR_BUSY and SP.current is None, "one more within the window: refused with PAIR_BUSY")
    await asyncio.sleep(SP.REPLY_GAP_S)
    out.clear()
    SP.on_packet(P.pack(P.OP_HELLO, 0, reply[0], bytes(32)))
    check([v[1] for v in packets(P.OP_REPLY)] == [P.PAIR_BUSY], "the same hello again (the refusal was lost): PAIR_BUSY again, not PAIR_NEED_ARM")
    for i in range(len(SP._reveals)):
        SP._reveals[i] -= P.REVEAL_WINDOW_S
    fresh = PC(); await fresh.open(c); fresh.reveal()
    check(SP.current.session == fresh.session and SP.current.derived is not None, "after the window: exchanges complete again")
    SP.reset()

    # the hello carries nothing of the PC's values: whoever answers it has to commit to his own first
    pc = PC(); out.clear()
    hello = P.pack(P.OP_HELLO, 0, pc.session, P.commitment(pc.session, pc.nonce, pc.party.public))
    check(pc.nonce not in hello and pc.party.public[:32] not in hello, "the hello hides the PC's nonce and public value")


asyncio.run(main())
sys.exit(1 if fails else 0)
