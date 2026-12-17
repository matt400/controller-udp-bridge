"""Minimise the game from the pad (rx_minimize): double press detection, console mode / master gating, toggle logic, settings."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from dataclasses import replace
import rx_console, rx_minimize as MZ, rx_settings
from rx_console import Console, ConsoleConfig
from rx_settings import MasterConfig, MouseConfig, Settings
from proto import PF_RUMBLE, PF_TOUCHPAD, PK_DUALSENSE, PK_XBOX, T_CLICK, T_IDENT
from chk import check, fails, ok, wait_for
from fakeclock import FakeClock
import rx_testmode as TM

C.CONSOLE_PATH = os.path.join(TMP, "console.json")
A, B = "aa:aa:aa:aa:aa:01", "bb:bb:bb:bb:bb:02"
pulses = []
F.pulse = lambda i, kind: pulses.append((i, kind))

# ---------- console.json: the new fields ----------
cfg, fixed = ConsoleConfig.from_dict({"version": rx_console.CONFIG_VERSION, "minimize_target": "nope", "minimize": 0})
check(cfg.minimize is True and cfg.minimize_target == "receiver" and fixed, "bad minimize values -> defaults (receiver window)")
cfg, _f = ConsoleConfig.from_dict({"version": rx_console.CONFIG_VERSION, "minimize": False, "minimize_target": "steam"})
check(cfg.minimize is False and cfg.minimize_target == "steam", "minimize settings loaded")

# ---------- settings.json: minimize is master-only by default, also in older files ----------
check("minimize" in MasterConfig().only_master, "a new install: minimize restricted to the master")
path = os.path.join(TMP, "s.json")
json.dump({"master": {"pad": A, "only_master": ["console"]}}, open(path, "w"))
check(rx_settings.load(path).master.only_master == ("console", "minimize", "keyboard"),
      "a file from before the feature: minimize (and the later keyboard) join only_master")
json.dump({"version": 2, "master": {"pad": A, "only_master": ["console"]}}, open(path, "w"))
check(rx_settings.load(path).master.only_master == ("console", "keyboard"),
      "a v2 file without minimize: minimize stays open to all pads (only the later keyboard joins)")
json.dump({"version": 3, "master": {"pad": A, "only_master": ["console"]}}, open(path, "w"))
check(rx_settings.load(path).master.only_master == ("console",), "a current file without them: opened to all pads, stays so")
check("keyboard" in MasterConfig().only_master, "a new install: the on-screen keyboard restricted to the master")
rx_settings.save(rx_settings.load(path), path)
check(json.load(open(path))["version"] == rx_settings.FILE_VERSION, "save writes the current file version")
ok("settings")

# ---------- toggle: fake windows ----------
WIN = {}                  # hwnd -> [exe, minimized]
fg = [0]
log = []
W.foreground_window = lambda: (fg[0], WIN[fg[0]][0] if fg[0] in WIN else None)
W.is_window = lambda h: h in WIN
W.window_exe = lambda h: WIN[h][0] if h in WIN else None
W.is_minimized = lambda h: WIN[h][1]
def show(h, cmd):
    log.append(("show", h, cmd)); WIN[h][1] = cmd == W.SW_MINIMIZE
    return True
W.show_window = show
def front(h):
    log.append(("front", h))
    if h in WIN:
        fg[0] = h
    return True
W.force_foreground = front
W.shell_window = lambda: 2
MZ.SETTLE_S = MZ.RETAKE_S = 0
shown = []
MZ.on_show_receiver = lambda: (shown.append(1), front(3))
WIN.update({1: ["game.exe", False], 2: ["explorer.exe", False], 3: ["python.exe", False]})
rx_console.ctl = Console(ConsoleConfig())          # not started: no worker, no screen commands

fg[0] = 1
check(MZ.toggle(0, "receiver") == "minimized" and shown and WIN[1][1] and fg[0] == 3,
      "a game in front -> receiver window in front, the game minimised")
check(MZ.toggle(0, "receiver") == "restored" and not WIN[1][1] and fg[0] == 1, "again (receiver in front) -> the game restored and in front")
fg[0] = 1; log.clear()
check(MZ.toggle(0, "desktop") == "minimized" and ("front", 2) in log and WIN[1][1], "target desktop: the shell window takes the front")
del WIN[1]; fg[0] = 2
check(MZ.toggle(0, "receiver") == "none" and MZ._game == 0, "the game closed meanwhile -> nothing, forgotten")
WIN[1] = ["game.exe", False]; fg[0] = 1; MZ.toggle(0, "receiver")
WIN[1] = ["elevated_tool.exe", False]; fg[0] = 3; log.clear()     # the game closed, Windows gave its handle to another window
check(MZ.toggle(0, "receiver") == "none" and ("front", 1) not in log and MZ._game == 0,
      "the remembered handle now names another program's window: not brought to the front, forgotten")
del WIN[1]; fg[0] = 2
WIN[1] = ["game.exe", False]; WIN[4] = ["other.exe", False]
fg[0] = 1; MZ.toggle(0, "receiver"); fg[0] = 4
check(MZ.toggle(0, "receiver") == "minimized" and MZ._game == 4, "another game in front is minimised (replaces the remembered one)")
fg[0] = 3; MZ.toggle(0, "receiver")
calls_bp = []
MZ.W.open_as_user = lambda url: calls_bp.append(url)
fg[0] = 1
check(MZ.toggle(0, "steam") == "minimized" and calls_bp == [MZ.STEAM_BP] and WIN[1][1], "target Steam: Big Picture opened, game minimised")
def no_steam(url):
    raise OSError("no handler")
MZ.W.open_as_user = no_steam
fg[0] = 3; MZ.toggle(0, "receiver"); fg[0] = 1; log.clear()
check(MZ.toggle(0, "steam") == "minimized" and ("front", 2) in log, "no Steam -> the desktop instead")
# Big Picture running behind the game takes the foreground back after the minimise -> the target is shown again
WIN[5] = ["steamwebhelper.exe", False]
real_show = MZ.W.show_window
def steam_grabs(h, cmd):
    r = real_show(h, cmd)
    fg[0] = 5
    return r
MZ.W.show_window = steam_grabs
WIN[1] = ["game.exe", False]; fg[0] = 1; shown.clear()
check(MZ.toggle(0, "receiver") == "minimized" and len(shown) == 2 and fg[0] == 3, "Steam grabs the foreground back -> the receiver window again")
MZ.W.show_window = real_show
ok("toggle")

# ---------- detection: double touchpad click, console mode, master ----------
fired = []
MZ.toggle = lambda i, target: fired.append((i, target)) or "minimized"
feed(T_IDENT, 0, A.encode()); feed(T_IDENT, 1, B.encode())
state(0); state(1)
rx_settings.apply(Settings(MouseConfig(), MasterConfig(pad=A)))
S.mouse_mode[0] = S.mouse_mode[1] = False

def dbl_click(i):
    for _ in range(2):
        feed(T_CLICK, i, 1); feed(T_CLICK, i, 0)

rx_console.ctl.on = False
dbl_click(0); time.sleep(0.05)
check(not fired, "console mode off -> a double click does nothing")
rx_console.ctl.on = True
dbl_click(0)
check(wait_for(lambda: fired == [(0, "receiver")]), f"console mode on, master pad -> toggle: {fired}")
fired.clear(); pulses.clear()
dbl_click(1); time.sleep(0.05)
check(not fired and (1, "denied") in pulses, "not the master -> refused with the red blink")
rx_settings.apply(Settings(MouseConfig(), MasterConfig(pad=A, only_master=("console",))))
dbl_click(1)
check(wait_for(lambda: fired == [(1, "receiver")]), "minimize opened to all pads -> the other pad may")
fired.clear()
MZ.time = clock = FakeClock()                             # the gap between the clicks, without sleeping
window = rx_console.ctl.cfg.double_click_ms / 1000
def click(i):
    feed(T_CLICK, i, 1); feed(T_CLICK, i, 0)
MZ.reset(0); click(0); clock.advance(window + 0.01); click(0); time.sleep(0.05)
check(not fired, "two clicks just outside the double-click window are not a double click")
clock.advance(1.0); click(0); clock.advance(window - 0.01); click(0)
check(wait_for(lambda: fired == [(0, "receiver")]), f"just inside the window they are: {fired}")
fired.clear(); S.game = "game.exe"; MZ.reset(0)
state(0, mask=BIT[316]); click(0); click(0); state(0); time.sleep(0.05)
check(not fired and not S.mouse_mode[0], "PS + click switches the mouse mode (twice here), it is not a press of the series")
S.mouse_mode[0] = True; MZ.reset(0); click(0)
S.game = "explorer.exe"; click(0)
S.game = "game.exe"; click(0); time.sleep(0.05)
check(not fired, "a click on the desktop breaks the series started in the game")
S.game = None; MZ.time = time
S.mouse_mode[0] = True
MZ.reset(0); dbl_click(0); time.sleep(0.05)
check(not fired, "the touchpad in the mouse mode, no game in front: a double click is a mouse double click, not the shortcut")
S.game = "game.exe"                                       # a game in the foreground (the poller's last reading)
MZ.reset(0); calls.clear(); dbl_click(0)
check(wait_for(lambda: fired == [(0, "receiver")]), f"the touchpad in the mouse mode, a game in front -> toggle: {fired}")
buttons = [c[1] for c in calls if c[0] == "m" and c[1] != M.MOVE]
check(buttons == [M.LDOWN, M.LUP], f"the first click reaches Windows, the one that fired it and its release do not: {buttons}")
fired.clear(); MZ._busy.acquire(blocking=False) and MZ._busy.release()
S.game = "explorer.exe"
MZ.reset(0); dbl_click(0); time.sleep(0.05)
check(not fired, "the mouse mode, the desktop in front (not a game) -> a mouse double click again")
S.game = None
S.mouse_mode[0] = False
rx_console.ctl = replace_ctl = Console(replace(ConsoleConfig(), minimize=False)); replace_ctl.on = True
MZ.reset(0); dbl_click(0); time.sleep(0.05)
check(not fired, "minimize switched off in console.json -> nothing")
rx_console.ctl = Console(ConsoleConfig(minimize_target="desktop")); rx_console.ctl.on = True
ok("touchpad detection")

# ---------- pads without a touchpad: double Share ----------
S.pad_kind[0] = (PK_XBOX, PF_RUMBLE)
MZ.reset(0); fired.clear()
dbl_click(0); time.sleep(0.05)
check(not fired, "an Xbox pad: touchpad clicks are ignored")
SHARE = BIT[rx_buttons.BUTTON_CODES["share"]]
PSB = BIT[rx_buttons.BUTTON_CODES["ps"]]
state(0, mask=PSB | SHARE); state(0, mask=PSB); state(0, mask=PSB | SHARE); state(0); time.sleep(0.05)
check(not fired, "PS + Share (screenshot) twice is not the shortcut")
MZ.reset(0)
state(0, mask=SHARE); state(0); state(0, mask=PSB | SHARE); state(0); state(0, mask=SHARE); state(0); time.sleep(0.05)
check(not fired, "PS + Share between two Share presses breaks the series")
MZ.reset(0)
state(0, mask=SHARE); state(0); state(0, mask=SHARE); state(0)
check(wait_for(lambda: fired == [(0, "desktop")]), f"an Xbox pad: double Share (View) -> toggle: {fired}")
fired.clear()
MZ.time = clock
state(0, mask=SHARE); TM.set_active(True); state(0); TM.set_active(False)     # released in the Test view, which the shortcut does not see
clock.advance(1.0)
state(0, mask=SHARE); state(0); state(0, mask=SHARE); state(0)
check(wait_for(lambda: fired == [(0, "desktop")]), f"Share released in the Test view: the first press after it counts: {fired}")
MZ.time = time
S.pad_kind[0] = (PK_DUALSENSE, PF_TOUCHPAD | PF_RUMBLE); fired.clear()
state(0, mask=SHARE); state(0); state(0, mask=SHARE); state(0); time.sleep(0.05)
check(not fired, "a pad with a touchpad: double Share is not the shortcut")
ok("Share detection")

sys.exit(1 if fails else 0)
