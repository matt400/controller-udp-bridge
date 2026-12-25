"""Receiver: an address or a port that is not available at startup must not end the receiver.

in_bind = the PC's address is what Settings -> Security suggests, and the autostart runs before DHCP has assigned it; the DSU
port may be held by another program although the pads do not need it.
    python3 tests/test_bind_retry.py receiver"""
import contextlib, io, os, socket, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails, raises, wait_for
import receiver_controller
import rx_dsu
import rx_events as ev
from proto import T_PING

MISSING = "192.0.2.77"             # TEST-NET-1: no machine has it
udp = lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
warnings = lambda: [e.text for e in ev.since(0) if e.level == "warn"]
N.BIND_RETRY_S = rx_dsu.BIND_RETRY_S = 0.05

# ---- the pad socket: the address appears later ----
C.IN_BIND, C.IN_PORT = MISSING, 0
N.init()
check(N.in_sock is None and any(MISSING in w for w in warnings()), "in_bind not there yet: no socket, a warning, no exit")
log = io.StringIO()
with contextlib.redirect_stdout(log):
    receiver_controller._announce_listening()
check("Listening for events" not in log.getvalue(), f"the startup line does not claim to listen ({log.getvalue().strip()})")
check(N._receive() == (None, ("", 0), 0) and N.in_sock is None, "still missing: the loop goes on as after a receive timeout")
net = S.start_thread("net", N.net_loop)
C.IN_BIND = "127.0.0.1"            # the address "appeared"
check(wait_for(lambda: N.in_sock is not None), "the network loop binds the socket once the address is there")
peer = udp(); peer.settimeout(2.0)
peer.sendto(N.codec.pack(T_PING, 0, 1), N.in_sock.getsockname())
try: answer = peer.recv(100)
except TimeoutError: answer = b""
check(answer, "and answers a ping on it")

# ---- a taken pad port is still an error: a second receiver must not run ----
busy = udp(); busy.bind(("127.0.0.1", 0))
S.stop.set(); net.join(2); S.stop.clear()
N.close()
C.IN_PORT = busy.getsockname()[1]
raises(SystemExit, N.init, "the pad port is taken: the receiver ends with a message")

# ---- the DSU server is optional ----
C.DSU_BIND, C.DSU_PORT = "127.0.0.1", busy.getsockname()[1]
rx_dsu.start()
check(rx_dsu.dsu is None and any(str(C.DSU_PORT) in w for w in warnings()), "the DSU port is taken: a warning, no exit")
busy.close()
check(wait_for(lambda: rx_dsu.dsu is not None), "the DSU server starts once the port is free")
S.stop.set(); rx_dsu.close(); S.stop.clear()
check(not any(t.is_alive() for t in rx_dsu._threads) and len(rx_dsu._threads) == 3, "close() waits for every DSU thread")

rx_dsu.dsu, C.DSU_BIND = None, MISSING
rx_dsu.start()
S.stop.set(); rx_dsu.close(); S.stop.clear()
check(rx_dsu.dsu is None and not rx_dsu._threads[0].is_alive(), "closing while the address is still missing")
sys.exit(1 if fails else 0)
