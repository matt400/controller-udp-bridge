"""Receiver: Settings -> Security suggests in_bind = the PC's address on the sender's network while the receiver listens on
every adapter (0.0.0.0 also takes VPNs and public Wi-Fi).
    python3 tests/test_bind_warning.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_security


def bind_issue():
    return next((i.text for i in rx_security.issues() if i.code == "bind"), "")


C.IN_BIND, S.peer = "0.0.0.0", None
check(bind_issue() == "", "the sender not known yet: nothing to suggest")
S.peer = ("127.0.0.1", 40000)
check(rx_security.sender_facing_ip() == "127.0.0.1" and all(x in bind_issue() for x in ("127.0.0.1", "Ustawienia → Ogólne")) and "receiver.toml" not in bind_issue(),
      f"every adapter + a known sender: the address it comes in through is suggested ({bind_issue()!r})")
S.peer = ("127.0.0.2", 40000)
check(rx_security.sender_facing_ip() == "127.0.0.1", "it is the PC's own address, not the sender's")
C.IN_BIND = "127.0.0.1"
check(bind_issue() == "", "in_bind set: no finding")
C.IN_BIND, S.peer = "0.0.0.0", ("fe80::1", 40000, 0, 0)
check(bind_issue() == "", "an IPv6 sender: nothing guessed")
S.peer = None
sys.exit(1 if fails else 0)
