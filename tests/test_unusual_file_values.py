"""Receiver: numbers that pass the type check of a settings file but do not work later - ports outside 1-65535, axis signs and
colours written as text, whole numbers too big for a float, times that are no date. Each falls back instead of stopping the
start or a thread.
    python3 tests/test_unusual_file_values.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import fileio, rx_backup, rx_known
from chk import check, fails

HUGE = 10 ** 400


def cfg(**changes):
    return {**rx_config.DEFAULTS, **changes}


check(not fileio._fits_default("in_port", "9" * 400, 5005), "a 400-digit number as text: refused, no OverflowError")
for bad in (70000, -1, 0):
    rx_config._apply_network(cfg(in_port=bad, dsu_port=bad))
    check((rx_config.DEFAULTS["in_port"], rx_config.DEFAULTS["dsu_port"]) == (C.IN_PORT, C.DSU_PORT), f"port {bad}: the defaults")
rx_config._apply_network(cfg(in_port=65535, dsu_port="1"))
check((C.IN_PORT, C.DSU_PORT) == (65535, 1), "the ends of the range are ports, also written as text")
check(rx_config._signs(cfg(acc_sign=["1", "-1", 1]), "acc_sign") == (1.0, -1.0, 1.0), "axis signs written as text become numbers")
rx_config._apply_shortcuts(cfg(idle_lightbar=["12.5", 300, -4]))
check(C.IDLE_RGB == (12, 255, 0), f"the idle colour: text, too big, negative -> {C.IDLE_RGB}")

entry = rx_known._entry({"family": HUGE, "vendor": 1, "seen": HUGE, "active": "x"})
check(entry == {"family": 0, "vendor": 1, "seen": 0.0, "active": "x"}, f"pads.json with a huge number: {entry}")

folder = os.path.join(TMP, "backup")
os.makedirs(folder)
fileio.write_file(os.path.join(folder, rx_backup.META), f'{{"time": {HUGE}}}'.encode())
fileio.write_file(os.path.join(folder, next(iter(rx_backup.files()))), b"{}")
b = rx_backup._read(folder)
check(b is not None and b.time == 0.0, "a backup with a huge time stays on the list")
check([rx_backup.describe_time(t) for t in (0.0, 1e30, float("inf"), float("nan"))] == ["?"] * 4, "a time that is no date is shown as ?")
check(rx_backup.describe_time(1.7e9) != "?", "a normal time is shown")
sys.exit(1 if fails else 0)
