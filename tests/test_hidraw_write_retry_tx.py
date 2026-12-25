"""Sender: a transient EAGAIN on a HID report write does not turn rumble off for good.
    python3 tests/test_hidraw_write_retry_tx.py sender"""
import asyncio, errno, os, sys, tempfile, time
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
import sender_rumble as R
from evdev import ecodes as ec

TMP = tempfile.mkdtemp()
from chk import check, fails


class Dev:
    """A pad without evdev FF (or with an FF that breaks)."""
    path = "/dev/input/event-test"
    def __init__(self, ff=False):
        self.ff = ff
    def capabilities(self):
        return {ec.EV_FF: [ec.FF_RUMBLE]} if self.ff else {}
    def upload_effect(self, eff):
        raise OSError(errno.ENOSYS, "Function not implemented")
    def write(self, *a):
        pass


async def main():
    # a transient EAGAIN while writing the HID report must not turn rumble off for good
    path = os.path.join(TMP, "hidraw")
    open(path, "wb").close()
    r = R.Rumble(0, Dev(), "hidraw", hidraw=(path, True))
    real = r._send_hidraw
    def busy(*_a, **_k):
        raise BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable")
    r._send_hidraw = busy
    r.set(100, 200)
    check(r.methods == ("hidraw",), f"EAGAIN on write: HID stays in use ({r.methods})")
    r._send_hidraw = real
    await asyncio.sleep(0.5)
    r.set(100, 200)
    check(os.path.getsize(path) > 0, "after a transient error the next refresh reaches the pad")
    r.close()

    # evdev FF breaks, the HID fallback raises too - the exception must not leave set() (it crashed the asyncio loop callback)
    path2 = os.path.join(TMP, "hidraw2")
    open(path2, "wb").close()
    r = R.Rumble(1, Dev(ff=True), "auto")           # HID fallback only in auto mode (in "evdev" the configured choice stays)
    check(r.methods == ("evdev",), "start: evdev FF only")
    r._open_hidraw = lambda given=None: (setattr(r, "fd", os.open(path2, os.O_RDWR)) or True)
    def broken(*_a, **_k):
        raise OSError(errno.EIO, "Input/output error")
    r._send_hidraw = broken
    try:
        r.set(50, 60)
        await asyncio.sleep(0.1)                    # the fallback is opened in a worker thread
        raised = None
    except OSError as e:
        raised = e
    check(raised is None, f"an evdev and HID fallback error does not leave set(): {raised!r}")
    check(r.methods == ("hidraw",), f"a single EIO does not turn the HID report off: {r.methods}")
    for k in range(R.FAIL_MAX):
        r.set(50 + k + 1, 60)                       # a change = a write (without one set() sends nothing)
    check(r.methods == () and r.fd is None, f"permanent EIO: both broken methods turned off, descriptor closed: {r.methods}")
    r.close()


async def short_outage():
    """The link refuses reports for a moment while the pad rests: our own retries must not use up FAIL_MAX (the PC refreshes after 5 s)."""
    real_write, real_refresh = os.write, R.REFRESH_S
    path = os.path.join(TMP, "hidraw4")
    open(path, "wb").close()
    log, end = [], [0.0]

    def write(fd, data):
        if len(data) != 78:
            return real_write(fd, data)
        log.append(time.monotonic() >= end[0])
        if not log[-1]:
            raise OSError(errno.EIO, "Input/output error")
        return len(data)

    os.write, R.REFRESH_S = write, 0.05
    try:
        r = R.Rumble(4, Dev(), "hidraw", hidraw=(path, True), writer_loop=asyncio.get_running_loop())
        end[0] = time.monotonic() + 5 * R.REFRESH_S
        r.set(0, 0, (9, 9, 9))
        await asyncio.sleep(16 * R.REFRESH_S)
        check(r.methods == ("hidraw",) and log.count(False) >= 2 and log[-1],
              f"an outage of 5 refresh periods does not switch the HID report off, the state goes out after it: {r.methods} {log}")
        r.close()
        await asyncio.sleep(0.05)
    finally:
        os.write, R.REFRESH_S = real_write, real_refresh


async def lost_release():
    """The report that releases the triggers after the PC went away fails (EIO in the writer thread): it is sent again, also by close()."""
    real_write, real_watchdog = os.write, R.TRIG_WATCHDOG_S
    path = os.path.join(TMP, "hidraw3")
    open(path, "wb").close()
    log, errors = [], [0]

    def l2_effect(data):
        """The L2 effect mode of a Bluetooth report, or None when it does not set the triggers."""
        common = data[3:50]
        return common[21] if common[0] & 0x08 else None

    def write(fd, data):
        data = bytes(data)
        if len(data) != 78:
            return real_write(fd, data)
        if errors[0] and log and l2_effect(data) != log[0][0]:
            errors[0] -= 1
            log.append((l2_effect(data), False))
            raise OSError(errno.EIO, "Input/output error")
        log.append((l2_effect(data), True))
        return len(data)

    hard = (1, 2, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    os.write, R.TRIG_WATCHDOG_S = write, 0.1
    try:
        r = R.Rumble(2, Dev(), "hidraw", hidraw=(path, True), writer_loop=asyncio.get_running_loop())
        r.set_triggers(hard)
        await asyncio.sleep(0.02)
        check(r.tfx.hard and log[-1][1] and log[-1][0] not in (None, 0x05), f"start: a hard trigger ({log})")
        errors[0] = 1
        await asyncio.sleep(0.1 + R.REFRESH_S + 0.2)
        released = [ok for mode, ok in log if mode == 0x05]
        check(released == [False, True], f"the failed release is sent again without the PC: {log}")
        check(not r.tfx.hard and r.methods == ("hidraw",), "after the retry the triggers are free")
        r.close()

        log.clear()
        R.TRIG_WATCHDOG_S = 5
        r = R.Rumble(3, Dev(), "hidraw", hidraw=(path, True), writer_loop=asyncio.get_running_loop())
        r.set_triggers(hard)
        await asyncio.sleep(0.02)
        errors[0] = 1
        r.set_triggers((0,) * 12)
        await asyncio.sleep(0.05)
        check(r.tfx.hard, "a failed release leaves the triggers unknown = hard")
        r.close()
        await asyncio.sleep(0.05)
        check(log[-1] == (0x05, True), f"close() releases them: {log}")
    finally:
        os.write, R.TRIG_WATCHDOG_S = real_write, real_watchdog

asyncio.run(main())
asyncio.run(lost_release())
asyncio.run(short_outage())

sys.exit(1 if fails else 0)
