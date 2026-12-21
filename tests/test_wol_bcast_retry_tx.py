"""Sender: Wake-on-LAN - a failed read of the network's broadcast address is repeated after a while, not remembered for good."""
import sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
import sender_wol as W
from chk import check, fails

answers, calls = [None, "10.0.0.255"], []
W.local_ip = lambda: "10.0.0.2"
W.subnet_broadcast = lambda ip: (calls.append(ip), answers[min(len(calls) - 1, 1)])[1]
clock = [100.0]
W.time = type("T", (), {"monotonic": staticmethod(lambda: clock[0])})
check(W.auto_bcast() is None and W.auto_bcast() is None and len(calls) == 1, "`ip` failed: no address, and not asked again at once")
clock[0] += 60.0
check(W.auto_bcast() == "10.0.0.255", "a minute later it is read again")
clock[0] += 600.0
check(W.auto_bcast() == "10.0.0.255" and len(calls) == 2, "a known address is not read again")
sys.exit(1 if fails else 0)
