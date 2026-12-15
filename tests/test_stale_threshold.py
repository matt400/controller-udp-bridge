"""Receiver: the stale-state threshold (stale_s, default 1 s) - a Wi-Fi hiccup shorter than it keeps the held input, a
longer silence releases it (the slot stays plugged in until unplug_s).
    python3 tests/test_stale_threshold.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_config
from proto import BTN_SOUTH

check(rx_config.DEFAULTS["stale_s"] == 1.0 == C.STALE_S, "the default threshold is 1 s")
S.want[0].set()                                            # the virtual pad is plugged in
state(0, mask=BIT[BTN_SOUTH], rt=255)
check(S.states[0].raw[0] and S.alive[0], "a held cross and a full throttle")
now = time.monotonic()
S.last_seen[0] = now - (C.STALE_S - 0.01)                  # just below the threshold
N.check_stale(now)
check(S.alive[0] and S.states[0].raw[0] and S.output(0).rt == 255 and S.output(0).mask, "a gap below stale_s keeps the held buttons and triggers")
S.last_seen[0] = now - (C.STALE_S + 0.01)
N.check_stale(now)
check(not S.alive[0] and not S.states[0].raw[0] and S.output(0).rt == 0 and not S.output(0).mask and S.want[0].is_set(),
      "a longer silence releases everything, the virtual pad stays (unplug_s)")
sys.exit(1 if fails else 0)
