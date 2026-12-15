"""Receiver: a packet handler that raises on every packet is reported at most every HANDLE_ERR_LOG_S, with a count of the
ones skipped - not up to a thousand lines a second in the console and the event log (security audit 2026-12-04, N6)."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_events as ev
from chk import check, fails

logged = []
real_error = ev.error
ev.error = logged.append
t0 = 1000.0
for k in range(500):
    N._handle_error(ValueError("boom"), t0 + k * 0.001)          # 500 errors in half a second
check(len(logged) == 1 and "boom" in logged[0], f"a burst: one report ({len(logged)})")
N._handle_error(ValueError("boom"), t0 + N.HANDLE_ERR_LOG_S - 0.01)
check(len(logged) == 1, "still quiet just before the gap ends")
N._handle_error(ValueError("boom"), t0 + N.HANDLE_ERR_LOG_S + 0.1)
check(len(logged) == 2 and "500" in logged[1], f"the next one after the gap carries the count of the skipped: {logged[-1]!r}")
N._handle_error(ValueError("again"), t0 + 2 * N.HANDLE_ERR_LOG_S + 0.2)
check(len(logged) == 3 and "again" in logged[2] and "kolejnych" not in logged[2] and "more" not in logged[2],
      "nothing skipped in between: no count")

# two bugs at once: the noisy one does not hide the other, and each keeps its own count
def noisy(n: int) -> None:
    raise ValueError(f"noisy {n}")


def rare() -> None:
    raise ValueError("rare")


def report(fn, now: float, *args) -> None:
    """Report what fn raises, as the network loop does."""
    try:
        fn(*args)
    except ValueError as e:
        N._handle_error(e, now)


logged.clear()
known = len(N._times.handle_errs)
t1 = t0 + 100.0
for k in range(100):
    report(noisy, t1 + k * 0.001, k)
report(rare, t1 + 0.2)
check(len(logged) == 2 and "rare" in logged[1] and "kolejnych" not in logged[1] and "more" not in logged[1],
      f"a different error is reported at once, without the other's count ({logged})")
report(noisy, t1 + N.HANDLE_ERR_LOG_S + 0.1, 100)
check(len(logged) == 3 and "99" in logged[2], f"the noisy one keeps its own count: {logged[-1]!r}")
check(len(N._times.handle_errs) == known + 2, "the table grows with the places that fail, not with the messages")
ev.error = real_error
sys.exit(1 if fails else 0)
