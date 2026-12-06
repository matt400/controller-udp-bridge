"""Sender: systemd notifications - READY when the loop runs, the watchdog heartbeat from the loop, nothing outside systemd.

    python3 tests/test_sdnotify_tx.py sender
"""
import asyncio, os, socket, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import sender_sdnotify as N

for k in ("NOTIFY_SOCKET", "WATCHDOG_USEC", "WATCHDOG_PID"):
    os.environ.pop(k, None)
check(N.notify("READY=1") is False and N.watchdog_interval() is None, "outside systemd: nothing is sent, no watchdog")
asyncio.run(asyncio.wait_for(N.watchdog(), 1))
check(True, "outside systemd: the watchdog coroutine returns at once (no busy loop)")

name = f"dsb-notify-test-{os.getpid()}"
srv = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
srv.bind("\0" + name)
srv.settimeout(1)
os.environ.update(NOTIFY_SOCKET="@" + name, WATCHDOG_USEC="300000", WATCHDOG_PID=str(os.getpid()))
check(abs(N.watchdog_interval() - 0.1) < 1e-9, "the heartbeat runs three times per WatchdogSec")


async def beat_for(seconds):
    task = asyncio.create_task(N.watchdog())
    await asyncio.sleep(seconds)
    task.cancel()


asyncio.run(beat_for(0.35))
got = []
srv.settimeout(0.2)
try:
    while True:
        got.append(srv.recv(64).decode())
except OSError:
    pass
check(got[:1] == ["READY=1"] and got.count("WATCHDOG=1") >= 3, f"READY first, then WATCHDOG=1 from the loop ({got})")

os.environ["WATCHDOG_PID"] = str(os.getpid() + 1)
check(N.watchdog_interval() is None, "a watchdog meant for another process (WATCHDOG_PID) is not ours")
os.environ["NOTIFY_SOCKET"] = "@no-such-socket-" + name
check(N.notify("WATCHDOG=1") is False, "a missing socket: False, no exception")
srv.close()
sys.exit(1 if fails else 0)
