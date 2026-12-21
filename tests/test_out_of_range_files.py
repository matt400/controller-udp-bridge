"""Receiver: hand-edited or damaged settings files with numbers that do not fit a float, an infinite gain, letters outside ASCII in the
encrypted key, or a list where an object belongs: a default and a message, never an exception that ends the start.
    python3 tests/test_out_of_range_files.py receiver"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import cfgspec
import rx_console, rx_gstick, rx_keyfile, rx_padcal, rx_sender_cfg, rx_settings, rx_shape
from chk import check, fails, raises

HUGE = 10 ** 400
P = os.path.join(TMP, "x.json")


def settings(text: str) -> rx_settings.Settings:
    with open(P, "w", encoding="utf-8") as f:
        f.write(text)
    return rx_settings.load(P)


check(rx_shape.clamp_num(HUGE, 0, 1, 0.5) == 0.5, "stick / trigger shaping: the default")
check(rx_padcal._clean({"left": HUGE, "right": 0.1}) == {"right": 0.1}, "drift: the bad stick is skipped, the other one stays")
check(rx_gstick.normalize({"deadzone": HUGE}).deadzone == rx_gstick.Config().deadzone, "tilt to stick: the default")
check(rx_gstick.normalize({"center": [HUGE, 0, 1]}).center is None, "tilt to stick: a bad centre = not calibrated")
raises(ValueError, lambda: cfgspec.check(cfgspec.SPECS[cfgspec.BY_KEY["max_pads"]], HUGE), "a sender setting: a ValueError")
check(settings(json.dumps({"sender": {"values": {"max_pads": HUGE}}})).sender.values == {}, "settings.json: that value is skipped")
eq = settings('{"speaker": {"pads": {"*": {"enabled": true, "gain": 100, "eq": [1e999, -1e999, 0, 0, 0]}}}}').speaker.pads["*"].eq
check(eq == (12, -12, 0, 0, 0), f"an infinite equalizer gain becomes the limit: {eq}")

rx_keyfile._windows = lambda: True
with open(P, "w", encoding="utf-8") as f:
    f.write('{"key_dpapi": "zażółć"}')
check(rx_keyfile.load(P) == "", "an encrypted key that is not base64: no key, the receiver starts")

console = os.path.join(TMP, "console.json")
with open(console, "w", encoding="utf-8") as f:
    f.write('[{"toggle_button": "l2"}]')
rx_console.load(console)
check(os.path.exists(console + ".bad") and "l2" in open(console + ".bad", encoding="utf-8").read(),
      "console.json that is not an object is kept as .bad before the defaults are written")

# ---------- a value from the sender outside the range ----------
spec = cfgspec.SPECS[cfgspec.BY_KEY["max_pads"]]
check([rx_sender_cfg._value(spec, n) for n in (12.0, -3.0, 4.0, float("nan"))] == [8, 1, 4, 1], "shown as the nearest limit")
sys.exit(1 if fails else 0)
