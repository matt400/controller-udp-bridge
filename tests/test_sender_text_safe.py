"""Receiver: names and texts from the sender's packets (build, update failure, event, Bluetooth names) reach the log and the window
without control characters: no forged log lines, no terminal escapes.
    python3 tests/test_sender_text_safe.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import gitupdate, proto, rx_bt, rx_events
from chk import check, fails

BAD = "x\n12:00 forged\x1b[2J"
HEAD = b"\0" * proto.HEADER_LEN
safe = lambda text: text.isprintable() and "forged" in text

e = rx_events.on_sender_event(255, HEAD + proto.BODY[proto.T_EVENT].pack(5, 2, proto.E_ERROR, 0, BAD.encode()))
check(e is not None and safe(e.text), "an event's text")
N.on_build(HEAD + proto.BODY[proto.T_BUILD3].pack(b"a\nb\x1b[1", 0, 0, bytes(6), bytes(4), 255), 0.0)
check(S.sender_build[0].isprintable(), "the sender's commit")
N.on_update_msg(gitupdate.ROLLBACK_PREFIX + BAD)
check(safe(S.sender_update_msg) and safe(rx_events.since(0)[-1].text), "why an update was rolled back")

now = time.monotonic()
rx_bt._on_state((proto.BTS_OK, proto.BTF_LIST | proto.BTF_HAS_USB, 0, 0, 1, 1, proto.BT_LIST, proto.BTR_NONE, bytes(6)), now)
rx_bt._on_dev((1, 0, 1, b"\1\2\3\4\5\6", proto.BT_RSSI_NONE, 0, BAD.encode()))
rx_bt._on_ctrl((1, 0, 1, 0, 0, BAD.encode()))
check(safe(rx_bt.devices[0].name) and safe(rx_bt.controllers[0].name), "the names of Bluetooth devices and controllers")

# ---------- the sender's last Bluetooth operation when the receiver starts ----------
MAC = b"\1\2\3\4\5\6"
done = lambda op: rx_bt._on_state((proto.BTS_OK, 0, 0, 0, 0, 1, op, proto.BTR_OK, MAC), now)
rx_bt.reset()
n = len(rx_events.since(0))
done(proto.BT_DISCONNECT)
check(len(rx_events.since(0)) == n, "an operation from before the receiver's start is not logged as new")
done(proto.BT_CONNECT)
check(len(rx_events.since(0)) == n + 1, "the next one is")
sys.exit(1 if fails else 0)
