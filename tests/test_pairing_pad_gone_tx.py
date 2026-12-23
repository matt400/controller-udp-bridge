"""Sender pairing: the pad bound to a ticket or a session disconnects. Its presses can never come (a pad that returns is a new
Ctrl), so the attempt ends at once instead of leaving the window waiting for PAIR_TIMEOUT_S; other pads change nothing.
    python3 tests/test_pairing_pad_gone_tx.py sender"""
import asyncio, tempfile, time
import os, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import C
import pairing as P
import sender_net as net, sender_pairing as SP, sender_supervisor as sup
from sender_ctrl import Ctrl

C.PAIR_FILE = os.path.join(tempfile.mkdtemp(), "paired.json")
C.KEY, C.KEY_FIXED = b"", False
out = []
net.send_raw = net.link.send_raw = out.append


def pad(i):
    return Ctrl(i, f"k{i}", None, None, None)


async def main():
    a, b = pad(0), pad(1)
    SP.reset()
    s = SP.current = SP._Session(P.new_session(), b"", P.Party(), P.new_nonce(), b"", a)
    s.status = P.PAIR_ARMED
    await sup._teardown(b, [])
    check(SP.current is s, "another pad disconnected: the pairing goes on")
    await sup._teardown(a, [])
    sent = [v for o, v in (P.parse(p) for p in out if P.parse(p)) if o == P.OP_STATUS]
    check(SP.current is None and sent and sent[-1][1] == P.PAIR_CANCELLED, "the pad of the session disconnected: ended, the window told")

    SP.reset()
    a = pad(0)
    SP._on_request(P.new_session(), time.monotonic())
    a.mask = SP.ARM_BITS
    SP._issue(a)
    check(SP._ticket is not None, "the gesture issued a ticket")
    await sup._teardown(a, [])
    check(SP._ticket is None and SP.request_alive(time.monotonic()), "the pad disconnected: the ticket is withdrawn, the request stays")
    SP.reset()


asyncio.run(main())
sys.exit(1 if fails else 0)
