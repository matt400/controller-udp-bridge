"""Receiver: a config file value of the wrong type is reported and replaced by the default, it does not end the start with a
bare ValueError (an autostarted receiver has no console to show it in).
    python3 tests/test_config_types.py receiver"""
import contextlib, ctypes, io, os, sys, tempfile, types
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
class _F:
    def __getattr__(s, n): return _F()
    def __call__(s, *a, **k): return 1
ctypes.windll = types.SimpleNamespace(kernel32=_F(), user32=_F(), winmm=_F(), shcore=_F())
import rx_config
from chk import check, fails

tmp = tempfile.mkdtemp()
printed = io.StringIO()
def load(text):
    """The configuration computed from this receiver.toml; what it printed is in `printed`."""
    path = os.path.join(tmp, "t.toml")
    with open(path, "w") as f:
        f.write(text)
    printed.seek(0); printed.truncate()
    with contextlib.redirect_stdout(printed):
        return rx_config.init(["--config", path])

D = rx_config.DEFAULTS
base = dict(vars(load("")))                     # every value the receiver computes from the defaults
for key, bad in (("in_port", '"abc"'), ("in_port", '"5.5"'), ("in_port", "true"), ("dsu_port", "nan"), ("pads", '""'), ("pad_hz", "[1]"), ("stale_s", '"x"'), ("mouse_sens", "1e999"),
                 ("low_batt", "{a = 1}"), ("scroll_natural", '"no"'), ("remap_file", "[1]"), ("log_file", "5"), ("acc_sign", "-1"),
                 ("gyro_sign", '["a", 1, 1]'), ("idle_lightbar", '["x"]'), ("game_ignore", '"obs64.exe"'), ("mouse_pads", '"ab"')):
    try:
        c = load(f"{key} = {bad}\n")
    except Exception as e:                                       # noqa: BLE001
        check(False, f"{key} = {bad} does not raise (got {e!r})")
        continue
    changed = [k for k, v in vars(c).items() if v != base.get(k)]
    check(not changed, f"{key} = {bad}: the defaults are used (different: {changed})")
    check(f"WARNING: {key} = " in printed.getvalue(), f"{key} = {bad}: reported by its name")

c = load("pads = 3\nstale_s = 1\nmouse_sens = 0.25\ngyro_sign = [1, -1, 1]\nscroll_natural = true\nlow_batt = 20\nmouse_pads = [0, 1]\n")
check(c.NUM_PADS == 3 and c.STALE_S == 1 and c.MOUSE_SENS == 0.25 and c.GYRO_SIGN == (1, -1, 1) and c.SCROLL_NATURAL and c.LOW_BATT == 20
      and {0, 1} == c.MOUSE_PADS, "valid values pass unchanged")
c = load('in_port = "5006"\nkey = 1234\nidle_lightbar = [1, 2]\n')
check(c.IN_PORT == 5006 and c.KEY == b"1234" and c.IDLE_RGB == (1, 2, 0), "a number in quotes, a numeric key and a short colour list still pass")
c = load("gyro_res = 0\n")
check(D["gyro_res"] == c.GYRO_RES, "gyro_res = 0 (a divisor) falls back to the default")
c = load("gyro_sign = [1, 1]\n")
check(tuple(D["gyro_sign"]) == c.GYRO_SIGN, "a sign list of the wrong length falls back to the default")
c = load('ps_hold_action = "steam"\nps_share_action = "capture"\n')
check(D["ps_hold_action"] == c.PS_HOLD_ACTION and c.PS_SHARE_ACTION == "capture" and "ps_hold_action" in printed.getvalue(),
      "an unknown choice falls back to the default, a known one is taken")
c = load("pads = 2\nmouse_pads = [1, 2, -1]\n")
check({1} == c.MOUSE_PADS and "mouse_pads" in printed.getvalue(), "mouse_pads: slots that do not exist are dropped")
load("mouse_sense = 2.0\n")
check("'mouse_sense'" in printed.getvalue(), "a misspelled key is reported")

sys.exit(1 if fails else 0)
