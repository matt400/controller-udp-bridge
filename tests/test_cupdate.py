"""Receiver: the stages and the state of the Console update card (no Qt).
    python3 tests/test_cupdate.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_cupdate as U
import rx_update

from chk import check, fails

check([U.stage_of(p) for p in (0, 5, 59)] == [U.PULL] * 3, "up to the pull's report the pull is running")
check(U.stage_of(rx_update.PCT_PULLED) == U.BACKUP, "after the pull: the settings backup")
check(U.stage_of(rx_update.PCT_BACKED_UP) == U.LIBS, "after the backup: the libraries")
check(U.stage_of(rx_update.PCT_INSTALLED) == U.SENDER and U.stage_of(92) == U.SENDER, "the receiver is done: the sender")
check(U.stage_of(100) == U.RESTART, "100 % is the restart")
check(len(U.stage_names()) == U.STAGE_COUNT, "a caption for every stage")

v = U.UpdateView()
check(not v.active and not v.can_cancel, "idle: no card")
v.begin()
check(v.active and not v.ended and not v.can_cancel, "a run: the card is up, nothing to cancel yet")
v.pct = 75
check(not v.can_cancel, "pip cannot be cancelled")
v.left = 14
check(v.can_cancel, "the wait for the sender can be cancelled")
v.finish("ok", True, True, "abc1234", "def5678")
check(v.ended and v.restarting and not v.failed and not v.can_cancel and v.left is None, "success with new code: restarting")
check((v.old, v.new) == ("abc1234", "def5678"), "the versions are kept")
v.begin()
check(v.old == "" and not v.ended and not v.restarting, "a new run starts clean")
v.finish("git failed", False, False)
check(v.failed and v.ended and not v.restarting and v.text == "git failed", "a failure")
v.finish("latest", True, False)
check(not v.failed and not v.restarting, "up to date: nothing restarts")

import sys as _s
_s.exit(1 if fails else 0)
