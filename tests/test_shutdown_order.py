"""Receiver: receiver_controller._shutdown stops things in an order that leaves no stuck state behind.
Every step is replaced by a recorder, so the test checks the real call order, not the source text.
    python3 tests/test_shutdown_order.py receiver"""
import os, sys, threading, types
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import receiver_controller as RC
import rx_console, rx_dsu, rx_haptics, rx_winapi
import rx_feedback as F
import rx_net as N
import rx_state as S

from chk import check, fails

log: list[str] = []
guards: list[tuple] = []          # (interval, function, arguments) of every restart guard
fb_woken: list[bool] = []         # whether the feedback thread was woken before it was joined
restarts: list[tuple] = []        # the arguments of every _restart_now call
closed: list[dict] = []           # the keyword arguments of every rx_console.close call
real_restart_now = RC._restart_now
rec = lambda name: (lambda *a, **k: log.append(name))


class Thread:
    """A worker thread that only records its join."""
    def __init__(self, name):
        self.name = name

    def join(self, timeout=None):
        log.append(f"{self.name}.join")
        if self.name == "fb":
            fb_woken.append(F.fb_event.is_set())


class Timer:
    """The restart guard: records start / cancel instead of running."""
    def __init__(self, interval, fn, args):
        self.daemon = False
        guards.append((interval, fn, args))

    def start(self):
        log.append("guard.start")

    def cancel(self):
        log.append("guard.cancel")


F.release_triggers = rec("release_triggers")
rx_haptics.stop_all = rec("haptics.stop_all")
PI.clear_slot = rec("clear_slot")
N.close = rec("net.close")
rx_console.is_on = lambda: True
rx_console.close = lambda **k: (log.append("console.close"), closed.append(k))
rx_dsu.close = rec("dsu.close")
rx_winapi.release_single_instance = rec("release_single_instance")
rx_winapi.end_timer = rec("end_timer")
RC._restart_now = lambda *a: (log.append("restart_now"), restarts.append(a))
RC.threading = types.SimpleNamespace(Timer=Timer, Thread=Thread)


class Log:
    """The log file: records when it is closed."""
    def flush(self):
        pass

    def close(self):
        log.append("log.close")


C.log_handle = Log()


def shutdown(restart):
    log.clear()
    S.restart = restart
    S.stop.clear()
    F.fb_event.clear()
    RC._shutdown([Thread("slot0"), Thread("slot1")], Thread("fb"))
    return log[:]


def before(order, *names):
    """Each name is in the log, in this order."""
    return all(n in order for n in names) and [order.index(n) for n in names] == sorted(order.index(n) for n in names)


order = shutdown(None)
check(S.stop.is_set(), "the stop flag is set")
check(fb_woken == [True], "the feedback thread is woken before it is joined (not waited for a whole second)")
check(before(order, "fb.join", "release_triggers", "haptics.stop_all", "net.close"),
      f"triggers released after the feedback thread stops, haptics ended, both before the socket closes: {order}")
check(before(order, "clear_slot", "slot1.join", "console.close") and order.count("clear_slot") == C.NUM_PADS,
      "every slot cleared and its thread joined before the screens are restored")
check(before(order, "net.close", "dsu.close", "release_single_instance", "end_timer"), "sockets, instance lock, timer last")
check("guard.start" not in order and "restart_now" not in order, "a plain exit has no restart guard and no new process")
check(closed == [{"restart": False}], "a plain exit: the console mode restores the screens")

order = shutdown(True)
check(order[0] == "guard.start", f"restart: the guard starts before any cleanup step: {order[:2]}")
check(before(order, "end_timer", "guard.cancel", "restart_now"),
      "restart: the guard is cancelled after the cleanup, before the new process starts")
check(closed[-1] == {"restart": True}, "restart: the console mode knows it (the screens stay as they are)")
check(restarts == [(True,)], f"the new process is told that the console mode was on: {restarts}")
check(order[-1] == "log.close", "the log file is closed last: the restart still prints to it")
check(len(guards) == 1 and guards[0][0] == RC.RESTART_GUARD_S and guards[0][1:] == (RC._restart_now, (True, True)),
      "the guard restarts by force, with the console mode state")

# ---------- _restart_now: one new process, and the guard's forced way out ----------
started: list[tuple] = []
exits: list[int] = []
rx_winapi.relaunch = lambda env=None, admin=False: started.append((env, admin, "release_single_instance" in log))
RC.os = types.SimpleNamespace(_exit=exits.append)
log.clear()
S.restart = "admin"
real_restart_now(False)
check(started == [({rx_console.RESTART_ENV: "0"}, True, False)] and not exits, f"restart as administrator, console mode off: {started}")
real_restart_now(True, True)
check(len(started) == 1 and not exits, "the guard that fires after the normal restart does nothing")

RC._restart_once = threading.Lock()
started.clear()
S.restart = True
real_restart_now(True, True)
check(started == [({rx_console.RESTART_ENV: "1"}, False, True)], "a hung cleanup: the instance lock is released before the new process starts")
check(exits == [0], "and the old process ends at once")
S.restart = False

sys.exit(1 if fails else 0)
