"""Receiver: a DSU request whose handling raises costs only that request - the receive thread keeps answering the next ones
(it would otherwise end and run_forever's restart pause would stall the emulator's data), and the error is logged once.
    python3 tests/test_dsu_request_error.py receiver"""
import contextlib, io, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_dsu as D

ADDR = ("127.0.0.1", 50000)


class Sock:
    """Hands out queued requests, then stops the receiver; records the answers."""

    def __init__(self, pkts):
        self.pkts, self.sent = list(pkts), []

    def recvfrom(self, n):
        if not self.pkts:
            S.stop.set()
            raise TimeoutError
        return self.pkts.pop(0), ADDR

    def sendto(self, data, addr):
        self.sent.append(data)


handled = []
real = D._handle_request


def handle(sock, data, addr):
    handled.append(data)
    if data == b"bad":
        raise KeyError("a bug in a request handler")


D._handle_request = handle
D.request_ok = lambda data, addr: True
out = io.StringIO()
with contextlib.redirect_stdout(out):
    D.rx_thread(Sock([b"ok1", b"bad", b"ok2", b"bad", b"ok3"]))
check(handled == [b"ok1", b"bad", b"ok2", b"bad", b"ok3"], f"every request after the failing one is still handled: {handled}")
check(out.getvalue().count("DSU request error") == 1 and "KeyError" in out.getvalue() and "127.0.0.1" in out.getvalue(),
      f"logged once with the client: {out.getvalue()!r}")
D._handle_request = real
S.stop.clear()
sys.exit(1 if fails else 0)
