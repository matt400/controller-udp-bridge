"""Receiver: a log file that cannot be written must not stop the receiver's threads.

run_forever prints inside its ``except`` block, so an error from print used to end the thread for good (no pads until a restart).
    python3 tests/test_log_write_failure.py receiver"""
import contextlib, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails, wait_for
from rx_config import RotatingLog

TMP = tempfile.mkdtemp()
def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

# ---- a full disk ----
if os.path.exists("/dev/full"):
    log = RotatingLog("/dev/full")
    runs = []
    def worker():
        runs.append(1)
        if len(runs) < 3:
            raise RuntimeError("a bug")
    with contextlib.redirect_stdout(log):
        t = S.start_thread("worker", worker)
        alive = wait_for(lambda: len(runs) >= 3)
        t.join(1)
        print("still fine", flush=True)
    check(alive, f"a thread restarts after an error although the disk is full (runs: {len(runs)})")
    log.close()

# ---- the new file cannot be opened right after a rotation ----
path = os.path.join(TMP, "receiver.log")
log = RotatingLog(path, limit=10)
log.write("first line\n")
real_open, broken = log._open, [True]
def open_log():
    if broken[0]:
        raise PermissionError(13, "in use")
    return real_open()
log._open = open_log
check(log.write("lost\n") == 5 and log.write("lost too\n") == 9, "no exception while the file cannot be opened")
broken[0] = False
log.write("back\n")
log.flush()
check(read(path) == "back\n" and read(path + ".1") == "first line\n", "the log goes on once the file opens again")
log.close()
sys.exit(1 if fails else 0)
