"""Slot count 1-8: the saved choice, receiver.toml / --pads winning over it, DSU's four slots, the XInput limit."""
import os
import sys

sys.argv[1:] = sys.argv[1:2]

from rxenv import TMP, C, S                                            # noqa: F401
from chk import check

import rx_config
import rx_dsu
import rx_settings
import rx_vpad

cfg, source, pads, mouse = dict(C.cfg), C.PADS_SOURCE, C.NUM_PADS, C.MOUSE_PADS

C.PADS_SOURCE = ""
C.cfg["mouse_pads"] = [0, 6]
rx_config.use_saved_slots(8)
check(C.NUM_PADS == 8 and {0, 6} == C.MOUSE_PADS, "the saved count applies, mouse_pads above 4 survive it")
rx_config.refresh({})
check(C.NUM_PADS == 8, "a later refresh keeps the count")
check(rx_dsu.served() == 4, "DSU has four slots")
check(rx_dsu.shared(4)[1] == rx_dsu.STATE_DISCONNECTED, "slot 5 is not served by DSU")

C.PADS_SOURCE = "--pads"
rx_config.use_saved_slots(2)
check(C.NUM_PADS == 8, "--pads / receiver.toml win over the saved count")

args = rx_config._parse_args(["--pads", "6", "--config", ""])
rx_config._merge_settings(args)
check(C.PADS_SOURCE == "--pads", "the source of a fixed count: the command line")
rx_config._merge_settings(rx_config._parse_args(["--config", ""]))
check(C.PADS_SOURCE == "", "nothing fixes the count")
toml = os.path.join(TMP, "receiver.toml")
with open(toml, "w") as f:
    f.write("pads = 3\n")
merged, _used = rx_config._merge_settings(rx_config._parse_args(["--config", toml]))
check(C.PADS_SOURCE == "receiver.toml" and merged["pads"] == 3, "the source of a fixed count: the config file")
rx_config._merge_settings(rx_config._parse_args(["--config", toml, "--pads", "6"]))
check(C.PADS_SOURCE == "--pads", "the command line wins over the file")

read = rx_settings.VpadConfig.V["slot_count"]
check(read(8) == 8, "8 slots are valid")
for bad in (0, 9, 2.5):
    try:
        read(bad)
        check(False, f"slot_count {bad!r} refused")
    except (ValueError, TypeError):
        check(True, f"slot_count {bad!r} refused")

kinds = list(rx_vpad.kinds)
rx_vpad.kinds[:] = ["x360"] * 4 + ["ds5"] * 4
check(not rx_vpad.over_xinput(), "four Xbox pads fit, other kinds do not count")
rx_vpad.kinds[:] = ["x360"] * 5
check(rx_vpad.over_xinput(), "the fifth Xbox pad is over XInput's limit")
rx_vpad.kinds[:] = kinds

C.cfg.clear()
C.cfg.update(cfg)
C.PADS_SOURCE, C.NUM_PADS, C.MOUSE_PADS = source, pads, mouse
