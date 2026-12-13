"""Receiver: force_foreground holds Alt across SetForegroundWindow instead of tapping it first (a tap reached the old window,
whose menu bar opened and stayed open when the switch still failed).
    python3 tests/test_winapi_foreground.py receiver
"""
import os, sys, types
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_winapi as W

log, answers = [], []


def set_foreground(hwnd):
    log.append(f"set {hwnd}")
    return answers.pop(0)


W.user32 = types.SimpleNamespace(
    GetForegroundWindow=lambda: 5, GetWindowThreadProcessId=lambda hwnd, pid: 9, AttachThreadInput=lambda a, b, on: 1,
    BringWindowToTop=lambda hwnd: 1, SetForegroundWindow=set_foreground)
W.k32 = types.SimpleNamespace(GetCurrentThreadId=lambda: 3)
W.send_key = lambda vk, up: log.append(f"alt {'up' if up else 'down'}" if vk == W.VK_MENU else f"key {vk}")
W.send_keys = lambda *vks: log.append(f"tap {vks}")

answers[:] = [1]
check(W.force_foreground(7) and log == ["set 7"], f"allowed at once: no key sent: {log}")

log.clear(); answers[:] = [0, 1]
check(W.force_foreground(7), "refused, then allowed with Alt held")
check(log == ["set 7", "alt down", "set 7", "alt up"], f"Alt held across the second try, released after it: {log}")

log.clear(); answers[:] = [0, 0]
check(not W.force_foreground(7), "refused twice: False")
check(log[-1] == "alt up", f"Alt released even when the switch fails: {log}")

print("ALL OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
