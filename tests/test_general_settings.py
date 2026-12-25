"""Settings: the General section (the receiver.toml options changed in the window) - defaults, validation, seeding from the toml,
settings.json round trip, and how a change reaches C.* (the options that need a restart only after one).
    python3 tests/test_general_settings.py receiver"""
import json, os, sys
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import gitupdate
import rx_config, rx_general, rx_settings, rx_update
from rx_config import C, DEFAULTS
from rx_settings import GeneralConfig, Settings
from chk import check, raises

G = GeneralConfig

# ---------- the section agrees with rx_config: same names, same defaults, same choices and limits ----------
names = rx_general.names()
check(all(n in DEFAULTS for n in names), "every option of the section is a receiver.toml option")
bad = [n for n in names if rx_general.to_cfg(G())[n] != DEFAULTS[n]]
check(not bad, f"the section's defaults are rx_config.DEFAULTS (different: {bad})")
check(rx_config.CHOICES["ps_hold_action"] == rx_settings.PS_HOLD_ACTIONS and rx_config.CHOICES["ps_share_action"] == rx_settings.PS_SHARE_ACTIONS
      and rx_config.CHOICES["update_channel"] == gitupdate.CHANNELS, "the choices of the window are the ones rx_config accepts")
check(rx_settings.PS_HOLD_LIMITS[0] == rx_config.MIN_PS_HOLD_S, "the lowest PS hold of the window is the lowest the receiver takes")
check(set(names) >= rx_general.RESTART_KEYS, "the options that need a restart belong to the section")

# ---------- validation: a bad value is refused, never half-accepted ----------
V = G.V
for name, values in {"update_channel": ("dev", "", None, 1), "ps_hold_s": (0.1, 99, True, "1"), "in_port": (0, 70000, True, 5.5, "5005"),
                     "dsu_port": (0, 65536), "in_bind": ("host", "1.2.3", 5), "dsu_allow": ("1.2.3.4", ["x"], [5], [""]),
                     "dsu_max_clients": (0, 100), "stale_s": (0.0, 31), "unplug_s": (0, 601), "scroll_sens": (0.0, 9),
                     "confirm": (1, "yes", None), "ps_hold_action": ("steam",), "ps_share_action": ("gif",)}.items():
    for v in values:
        raises((ValueError, TypeError), lambda name=name, v=v: V[name](v), f"{name} accepted {v!r}")
check(V["dsu_allow"](["192.168.1.30", "192.168.1.30", " 10.0.0.2 "]) == ("192.168.1.30", "10.0.0.2"), "dsu_allow: stripped, no repeats, order kept")
check(V["in_bind"]("") == "" and V["update_channel"]("main") == "main" and V["ps_hold_s"](1) == 1.0, "the usual values pass")

# ---------- from receiver.toml: the toml seeds the section, converted and limited to what the window allows ----------
cfg = {**DEFAULTS, "update_channel": "main", "ps_hold_s": 2.5, "dsu_allow": ["192.168.1.30"], "in_port": 6000, "unplug_s": 5000}
g = rx_general.from_cfg(cfg)
check(g.update_channel == "main" and g.ps_hold_s == 2.5 and g.dsu_allow == ("192.168.1.30",) and g.in_port == 6000,
      "from_cfg: the toml values become the section")
check(g.unplug_s == 600.0, "from_cfg: a value outside the window's range becomes the nearest allowed one, not the default")
g = rx_general.from_cfg({**DEFAULTS, "in_port": "6000", "stale_s": "2.5", "confirm": 0, "game_profiles": 0, "dsu_max_clients": 40, "ps_hold_s": 0.1})
check((g.in_port, g.stale_s, g.confirm, g.game_profiles, g.dsu_max_clients, g.ps_hold_s) == (6000, 2.5, False, False, 32, 0.3),
      f"from_cfg: a number written as text and 0 / 1 for a flag keep their meaning ({g})")
check(rx_general.from_cfg({**DEFAULTS, "in_port": 70000}).in_port == 5005, "from_cfg: no port at all gives the default one")
allow = rx_general.from_cfg({**DEFAULTS, "dsu_allow": ["192.168.1.30", "htpc.local", 5]}).dsu_allow
check(allow == ("192.168.1.30",), f"from_cfg: dsu_allow keeps the usable addresses ({allow})")
allow = rx_general.from_cfg({**DEFAULTS, "dsu_allow": ["htpc.local"]}).dsu_allow
check(bool(allow) and "192.168.1.30" not in allow, f"from_cfg: a dsu_allow with nothing usable lets nobody in, not everybody ({allow})")
check(rx_general.from_cfg({}) == G(), "from_cfg: an empty configuration is the defaults")

# ---------- settings.json: written, read back, repaired ----------
path = os.path.join(TMP, "settings.json")
s = Settings(general=G(update_channel="main", dsu_allow=("10.0.0.2", "10.0.0.3"), ps_hold_s=1.5, tray=False))
rx_settings.save(s, path)
with open(path) as f:
    raw = json.load(f)
check(raw["general"]["update_channel"] == "main" and raw["general"]["dsu_allow"] == ["10.0.0.2", "10.0.0.3"], "saved as plain JSON (a list for dsu_allow)")
check(rx_settings.load(path).general == s.general, "save -> load gives the same section")
seed = rx_settings.defaults(general=rx_general.from_cfg(cfg))
check(rx_settings.load(os.path.join(TMP, "nie-ma.json"), seed).general.update_channel == "main", "no settings.json: the toml's channel is in force")
raw["general"].update({"update_channel": "dev", "in_port": "x", "ps_hold_s": 2.0})
with open(path, "w") as f:
    json.dump(raw, f)
loaded = rx_settings.load(path, seed).general
check(loaded.update_channel == "main" and loaded.in_port == 6000 and loaded.ps_hold_s == 2.0,
      "settings.json wins over the toml; a bad value keeps the toml's one, the good ones are taken")
with open(path, "w") as f:
    json.dump({"version": 2, "mouse": {"sens": 1.0}}, f)
check(rx_settings.load(path, seed).general == seed.general, "a settings.json from before the section keeps the toml's options")

# ---------- reaching C.*: the listener, live options at once, restart options only after a restart ----------
rx_settings._listeners.clear()
rx_settings.on_change(rx_general.on_change)
rx_general._running = None                                    # a fresh start
rx_settings.apply(Settings(general=G(update_channel="main", in_port=6000, tray=False, ps_hold_s=2.0, stale_s=3.0,
                                      low_batt_notify=False, dsu_allow=("10.0.0.2",))))
check(C.UPDATE_CHANNEL == "main" and rx_update.channel() == "main", "the first apply: the update channel reaches the Update button's code")
check(C.IN_PORT == 6000 and C.cfg["tray"] is False, "the first apply (the start): the port and the window options are taken")
check(C.PS_HOLD_S == 2.0 and C.STALE_S == 3.0 and C.LOW_BATT_NOTIFY is False and frozenset({"10.0.0.2"}) == C.DSU_ALLOW,
      "the live options are in C.*")
check(rx_general.restart_needed(rx_settings.cur.general) == [], "nothing to restart for what is in use")

rx_settings.apply(Settings(general=G(update_channel="stable", in_port=7000, tray=True, ps_hold_s=0.5, stale_s=3.0,
                                      low_batt_notify=False, dsu_allow=("10.0.0.2",), dsu_max_clients=2)))
check(C.UPDATE_CHANNEL == "stable" and rx_update.channel() == "stable", "a change from the window: the channel counts at once")
check(C.PS_HOLD_S == 0.5 and C.DSU_MAX_CLIENTS == 2, "live options change at once (PS hold, DSU clients)")
check(C.IN_PORT == 6000 and C.cfg["in_port"] == 6000 and C.cfg["tray"] is False, "the port and the tray stay as the running receiver has them")
check(rx_general.restart_needed(rx_settings.cur.general) == ["in_port", "tray"], "restart_needed names what differs from the running values")

rx_settings.apply(Settings(general=G(ps_hold_s=0.5, in_port=6000, tray=False, stale_s=3.0, low_batt_notify=False,
                                      dsu_allow=("10.0.0.2",), dsu_max_clients=2)))
check(rx_general.restart_needed(rx_settings.cur.general) == [], "back to the running values: no restart")
rx_settings.apply(Settings(mouse=rx_settings.MouseConfig(sens=2.0), general=rx_settings.cur.general))
check(C.UPDATE_CHANNEL == "stable", "a change in another section leaves the options as they are")

# the "update available" note belongs to the channel it was found on
rx_update.available = rx_update.Available(3, "x", "abc1234")
rx_settings.apply(replace(rx_settings.cur, general=replace(rx_settings.cur.general, scroll_sens=1.1)))
check(rx_update.available is not None, "another option changed: the note stays")
rx_settings.apply(replace(rx_settings.cur, general=replace(rx_settings.cur.general, update_channel="main")))
check(rx_update.available is None, "another channel: what the old one offered is gone")
def late():
    was, C.UPDATE_CHANNEL = C.UPDATE_CHANNEL, "stable"         # the channel changes while the first check runs
    return rx_update.Available(3, was, "abc1234")
rx_update.check_available, real_check = late, rx_update.check_available
rx_update._check_once()
check(rx_update.available == rx_update.Available(3, "stable", "abc1234"), "a check of the channel left meanwhile is done again for the new one")
rx_update.available = None
rx_update.check_available = real_check

# every live option, each with a value other than its default: the code that reads C.* gets all of them
LIVE = {"update_channel": ("main", "UPDATE_CHANNEL"), "ps_modifier": (False, "PS_MODIFIER"), "ps_hold_s": (2.0, "PS_HOLD_S"),
        "ps_hold_action": ("none", "PS_HOLD_ACTION"), "ps_share_action": ("capture", "PS_SHARE_ACTION"), "confirm": (False, "CONFIRM"),
        "game_profiles": (False, "GAME_PROFILES"), "low_batt_notify": (False, "LOW_BATT_NOTIFY"), "scroll_sens": (1.5, "SCROLL_SENS"),
        "scroll_natural": (True, "SCROLL_NATURAL"), "stale_s": (2.0, "STALE_S"), "unplug_s": (30.0, "UNPLUG_S"),
        "dsu_max_clients": (7, "DSU_MAX_CLIENTS"), "dsu_allow": (("10.0.0.9",), "DSU_ALLOW")}
RESTART = {"in_port": 6001, "in_bind": "10.0.0.1", "dsu_port": 6002, "dsu_bind": "10.0.0.1", "gui_topmost": True, "tray": False,
           "gui_start_visible": True, "gui_wait_pad": True}
check(LIVE.keys() | RESTART.keys() == set(names) and RESTART.keys() == rx_general.RESTART_KEYS,
      "every option is either live or needs a restart")
rx_settings.apply(Settings())
rx_general._running = None
rx_settings.apply(Settings())                                  # a fresh start with nothing but the defaults
rx_settings.apply(Settings(general=G(**{k: v for k, (v, _c) in LIVE.items()}, **RESTART)))
wrong = [k for k, (v, c) in LIVE.items() if getattr(C, c) != (frozenset(v) if k == "dsu_allow" else v)]
check(not wrong, f"every live option reaches C.* (not there: {wrong})")
early = [k for k in RESTART if C.cfg[k] != DEFAULTS[k]]
check(not early and DEFAULTS["in_port"] == C.IN_PORT, f"after a start with the defaults the restart options wait too (changed: {early})")
check(rx_general.restart_needed(rx_settings.cur.general) == sorted(RESTART), "and every one of them asks for a restart")
rx_settings.apply(Settings())
rx_settings._listeners.clear()

print("GENERAL SETTINGS OK")
