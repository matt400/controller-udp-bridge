"""Sender: systemd notifications (sd_notify) - READY once the loop runs, then the watchdog heartbeat from that loop.

The service is ``Type=notify`` with ``WatchdogSec=``: systemd restarts a sender that stops sending ``WATCHDOG=1``. The
heartbeat is a coroutine on the same asyncio loop that reads the pads, so a loop that hangs (a blocking call, a deadlock)
stops the heartbeat and gets the sender restarted - a crash was already covered by ``Restart=always``, a hang was not.

No libsystemd: the protocol is one datagram on the AF_UNIX socket named by ``NOTIFY_SOCKET`` (a leading ``@`` = the abstract
namespace). Outside systemd the variable is unset and every call does nothing.
"""
from __future__ import annotations

import asyncio
import os
import socket
from typing import Final

WATCHDOG_FRACTION: Final = 3     # beat three times per WatchdogSec: one late or lost datagram is not a restart


def _address(path: str) -> str:
    """The socket address of ``path``: an ``@`` prefix means the abstract namespace (a leading NUL byte)."""
    return "\0" + path[1:] if path.startswith("@") else path


def notify(message: str) -> bool:
    """Send one sd_notify ``message`` (e.g. ``READY=1``); True when it went out, False outside systemd or on an error."""
    path = os.environ.get("NOTIFY_SOCKET")
    if not path:
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC) as s:
            s.setblocking(False)            # a datagram to a local socket: never waits; a full queue is just a lost beat
            s.sendto(message.encode(), _address(path))
        return True
    except OSError:
        return False


def watchdog_interval() -> float | None:
    """Seconds between heartbeats, from ``WATCHDOG_USEC`` (None when the watchdog is off or meant for another process)."""
    usec, pid = os.environ.get("WATCHDOG_USEC", ""), os.environ.get("WATCHDOG_PID", "")
    if not usec.isdigit() or int(usec) == 0 or (pid.isdigit() and int(pid) != os.getpid()):
        return None
    return int(usec) / 1_000_000 / WATCHDOG_FRACTION


async def watchdog() -> None:
    """Tell systemd the sender is up, then beat the watchdog for as long as the loop runs (returns at once without one)."""
    notify("READY=1")
    interval = watchdog_interval()
    if interval is None:
        return
    while True:
        notify("WATCHDOG=1")
        await asyncio.sleep(interval)
