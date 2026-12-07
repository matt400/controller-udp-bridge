"""Sender: an exception in one packet's handler does not stop the reception of the other packets of the same burst; it is
logged once with the packet it came from, the next ones within HANDLE_ERR_LOG_S only counted.
    python3 tests/test_handler_error_tx.py sender"""
import contextlib, io, os, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(2, os.path.dirname(__file__))
import sender_config; sender_config.init(["127.0.0.1"])
import sender_net as net
from chk import check, fails
from fakenet import PacketSock
from proto import CMD_POWER_OFF, T_CMD, Codec

KEY = b"handler-error-test-key-0123456789"
sender_config.C.KEY = KEY                                  # a command from the network needs the key
pc = Codec(KEY, token=lambda: 0)
link = net.Net()
link.codec = Codec(KEY)
got = []


def handler(i, cmd, arg):
    got.append(arg)
    if arg == 1:
        raise RuntimeError("handler bug")


link.handlers.command = handler
link.sock = PacketSock([pc.pack(T_CMD, 255, CMD_POWER_OFF, k) for k in range(4)] + [pc.pack(T_CMD, 255, CMD_POWER_OFF, 1)])
out = io.StringIO()
with contextlib.redirect_stdout(out):
    link.on_readable()
log = out.getvalue()
check(got == [0, 1, 2, 3, 1], f"the packets after the one whose handler raised are still handled: {got}")
check(log.count("Packet handler error") == 1 and "RuntimeError('handler bug')" in log and f"header 0x{0x30 | T_CMD & 0xF:02x}" in log
      and "Traceback" in log and "handler" in log, f"logged once, with the packet's header, length and the traceback:\n{log}")
check(link.handle_err_skipped == 1, "a second error within HANDLE_ERR_LOG_S is only counted")
sys.exit(1 if fails else 0)
