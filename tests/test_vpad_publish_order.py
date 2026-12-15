"""Receiver: a plugged virtual pad is published before its flag - whoever sees S.plugged[i] also finds rx_vpad.outs[i].

_publish used to raise S.plugged first and assign outs a few lines later; a thread reading in between (the window, a test
waiting for "both plugged") saw a plugged slot without a pad (test_vpad failed now and then on that).
    python3 tests/test_vpad_publish_order.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_vpad
import rx_state as S
from rx_report import build_ds5_report

from chk import check, fails

seen = []


class Watched(list):
    """S.plugged that records, at the moment a slot is flagged, whether its Out and its kind are already there."""

    def __setitem__(self, i, value):
        if value:
            seen.append(rx_vpad.outs[i] is not None and rx_vpad.outs[i].pad is pad and rx_vpad.kinds[i] == "ds5")
        super().__setitem__(i, value)


rx_vpad.init()
S.plugged = Watched(S.plugged)
pad = FakePad(0, None, "ds5", build_ds5_report)
rx_vpad._publish(0, pad, "ds5")
check(seen == [True], f"the Out and the kind are in place when the slot is flagged as plugged: {seen}")
check(S.plugged[0] and rx_vpad.outs[0].pad is pad and rx_vpad.kinds[0] == "ds5", "slot published")
o = rx_vpad.outs[0]
o.send(0)
check(len(pad.reports) == 1, "a plugged Out sends")
rx_vpad._release_slot(0)
check(not S.plugged[0] and rx_vpad.outs[0] is None, "release: flag down and the Out gone")
o.send(0)                                           # a push() that took the Out just before the release
check(len(pad.reports) == 1, "nothing is sent to a pad that is being closed")
sys.exit(1 if fails else 0)
