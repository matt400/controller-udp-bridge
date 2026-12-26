"""Sender pairing: a final status other than PAIR_DONE is repeated (one lost datagram left the window waiting for its own
timeout), and a pad that disappears while Create + Options are held neither gets a ticket nor opens Bluetooth pairing - its
removal reports no button release.
    python3 tests/test_pairing_lost_end_tx.py sender"""
import asyncio, os, sys, tempfile, time
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import C
import pairing as P
import sender_net as net, sender_pairing as SP
from sender_ctrl import Ctrl

C.PAIR_FILE = os.path.join(tempfile.mkdtemp(), "paired.json")
C.KEY, C.KEY_FIXED = b"", False
out = []
net.send_raw = net.link.send_raw = out.append
SP.ARM_HOLD_S = 0.05
SP.END_REPEATS = (0.02, 0.04)


def statuses(want):
    return [v for o, v in (P.parse(p) for p in out) if o == P.OP_STATUS and want in v]


async def final_status(status):
    SP.reset()
    c = Ctrl(0, "k", None, None, None)
    s = SP._Session(P.new_session(), b"", P.Party(), P.new_nonce(), b"", c)
    SP.current = s
    out.clear()
    SP._end(s, status)
    await asyncio.sleep(0.15)
    check(len(statuses(status)) == 1 + len(SP.END_REPEATS), f"final status {status}: sent {len(statuses(status))} times")
    check(SP.current is None, "the session is over at once, the copies do not hold it")


async def pad_gone(gone):
    SP.reset()
    c = Ctrl(0, "k", None, None, None)
    SP._on_request(P.new_session(), time.monotonic())
    SP._bt_open_until, SP.bt_panel_open = 0.0, lambda _now: True          # the Bluetooth panel is open, no key yet
    c.mask = SP.ARM_BITS
    SP.on_mask(c)
    if gone:
        c.closing = True
    await asyncio.sleep(0.15)
    opened = SP._bt_open_until > time.monotonic()
    ticket = SP._ticket is not None
    SP.reset()
    return ticket, opened


async def abandoned():
    # the receiver was restarted while the sequence was on the screen: no cancel came, the old exchange still waits for presses
    SP.reset()
    c = Ctrl(0, "k", None, None, None)
    s = SP.current = SP._Session(P.new_session(), b"", P.Party(), P.new_nonce(), b"", c)
    s.status, s.derived = P.PAIR_ARMED, P.Derived("x" * 43, P.SAS_BITS)
    SP.on_packet(P.pack(P.OP_HELLO, 0, P.new_session(), bytes(P.COMMIT_LEN)))
    c.mask = SP.ARM_BITS
    SP.on_mask(c)
    await asyncio.sleep(0.15)
    check(SP._ticket is not None, "a new window request next to an abandoned exchange: the gesture issues its ticket")
    if SP._ticket is not None:
        SP.on_packet(P.pack(P.OP_HELLO, 0, SP._ticket.ticket, bytes(P.COMMIT_LEN)))
        check(SP.current is not None and SP.current is not s, "... and its hello replaces the old exchange")
    SP.reset()


asyncio.run(final_status(P.PAIR_WRONG))
asyncio.run(abandoned())
asyncio.run(final_status(P.PAIR_TIMEOUT))
ticket, opened = asyncio.run(pad_gone(False))
check(ticket and opened, "held on a connected pad: the ticket is issued and Bluetooth pairing opens")
ticket, opened = asyncio.run(pad_gone(True))
check(not ticket and not opened, "the pad went away during the hold: no ticket, Bluetooth pairing stays closed")
sys.exit(1 if fails else 0)
