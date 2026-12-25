"""Receiver: configuration (DEFAULTS + CLI), enabling autostart with Windows (rx_autostart), logging to a file.

The computed values end up in the object C; call init() once at startup.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import sys
import threading
from collections.abc import Mapping, Sequence
from types import SimpleNamespace
from typing import Any, Final, TextIO

import pairing
import proto
import rx_keyfile
from fileio import ConfigError, load_config

DEFAULTS: dict[str, Any] = {
    "in_port": 5005,
    "in_bind": "0.0.0.0",    # address the pad socket listens on: "0.0.0.0" = every network; the PC's address on the sender's
                             # network (e.g. "192.168.1.10") = packets from other networks / adapters never reach it
    "dsu_port": 26760,
    "dsu_bind": "127.0.0.1", # DSU server address: this computer only; "0.0.0.0" = the emulator runs on another device in the network
    "dsu_max_clients": 4,    # the most DSU subscribers at once (each gets a stream of up to dsu_hz packets/s)
    "dsu_allow": [],         # with dsu_bind open to the network: only these client IPs (e.g. ["192.168.1.30"]); [] = any
    "pads": 4,               # number of slots (1-8); virtual pads are created only for connected pads. Set here or with --pads it
                             # overrides Settings -> Pads -> slot count
    "mouse_pads": [0],       # which controllers start in mouse mode (when there is a master pad: the master has the mouse)
    "pad_hz": 1000,          # max rate of virtual pad reports (merging bursts of packets, like the sender's pad_min_dt = 1 ms);
                             # the report is sent at once from the network thread, too early -> the slot thread sends it later; 0 = no limit
    "dsu_hz": 1000,          # as above, for DSU; 0 = no limit
    "dsu_tx_interval": 0.5,  # do not send unchanged DSU more often than this
    "dsu_batch": False,      # many DSU packets in one datagram - not every client accepts that
    "acc_res": 8192.0,
    "gyro_res": 1024.0,
    "acc_sign": [1, 1, 1],
    "gyro_sign": [1, 1, 1],
    "mouse_sens": 0.5,       # initial value 0.05-5 (too fast -> 0.35, too slow -> 0.8); later Settings -> Mouse
    "scroll_sens": 0.6,      # two-finger scrolling (wheel units per touchpad unit); 120 = 1 notch
    "scroll_natural": False, # True = the content follows the fingers (like on a phone)
    "stale_s": 1.0,          # silence longer than this -> reset the state (anti "stuck buttons"); 1 s rides out a Wi-Fi hiccup
    "unplug_s": 10.0,        # silence longer than this -> remove the virtual pad
    "allow": "",             # e.g. "192.168.1.50" - only packets from this IP
    "key": "",               # shared HMAC key (or the PADKEY environment variable)
    "update_channel": "stable",   # the Update button: stable (signed release tags v*) | main (the main branch, unverified)
    "pair_file": "paired.json",  # the key agreed by pairing with the pad (Settings -> Security); used only without key; "" = no pairing
    "stats": False,          # print packet statistics every 1 s
    "log_file": "",          # e.g. "receiver.log"; "" without a console (pythonw / autostart) = receiver.log anyway
    "remap_file": "remap.json",  # remap profiles (the Save button in the window)
    "gui": True,             # the window (pads, battery, remapping; --no-gui disables it)
    "tray": True,            # minimise to the system tray
    "gui_topmost": False,    # keep the window always on top
    "gui_start_visible": False,  # True = show the window right after startup
    "gui_wait_pad": False,   # True = do not create the window or icon until a pad connects
    "low_batt": 15,          # low battery threshold (%)
    "low_batt_notify": True, # tray notification on low battery
    "ps_modifier": True,     # PS as the shortcut key: a short PS goes to the game on release (+~0.1 s), PS + button = shortcut
    "ps_hold_s": 1.0,        # this long a PS hold (with no other buttons) = ps_hold_action
    "ps_hold_action": "gamebar",      # gamebar (Win+G) | bigpicture (Steam Big Picture) | none
    "ps_share_action": "screenshot",  # screenshot (Win+PrtScr, to Pictures\Screenshots) | capture (Game Bar) | none
    "confirm": True,         # confirmations on the pad: a short rumble / lightbar flash on shortcuts
    "idle_lightbar": [0, 0, 128],     # lightbar colour after the flash, when the game does not set one itself
    "game_profiles": True,   # automatic profile by the foreground game
    "game_ignore": [],       # extra programs skipped in the "recent games" list in the editor (e.g. "obs64.exe")
    "osk_debug": False,      # the on-screen keyboard: log the text-field verdict of every focused control (with its name),
                             # also with the console mode off - for testing the detection (rx_osk_focus)
}

CHOICES: Final = {"ps_hold_action": ("gamebar", "bigpicture", "none"), "ps_share_action": ("screenshot", "capture", "none"),
                  "update_channel": ("stable", "main")}

# Every Python the receiver starts (itself after a restart / elevation, the autostart tasks, pip) gets these: -E ignores
# PYTHON* variables (PYTHONPATH, PYTHONSTARTUP...), -s skips the user's site-packages in %APPDATA% (with its .pth files,
# which run code at startup). Both are writable by any program of the user, so without the flags they would run inside
# the elevated receiver - a silent way from user to administrator through the DualSenseBridgeAdmin / autostart tasks.
# Not -I: it also drops the script's folder from sys.path, and the receiver's modules import each other from it.
PY_FLAGS: Final = ("-E", "-s")
# A restart hands the console mode state ("1" / "0") to the new process in this variable. UAC starts a process with the user's
# own environment, so there it travels as an argument, taken off the command line again at once (take_restart_args).
CONSOLE_ENV: Final = "DSB_CONSOLE_ON"
CONSOLE_ARG: Final = "--restart-console="
# the receiver's locked dependencies installed by hand, as administrator in the repository folder (rx_update.pip_install_cmd
# does the same from the window): -s and no --user, so they land where a receiver running as administrator (-E -s) looks
PIP_HINT: Final = "python -s -m pip install --require-hashes --only-binary :all: -r receiver\\requirements.txt"

C = SimpleNamespace()


def keyless() -> bool:
    """Tell whether the receiver runs without an HMAC key (fail-closed: the features in rx_master.KEY_FEATURES are off).

    Read live: pairing sets C.KEY while the receiver runs, which lifts the restriction at once.

    A key that pairing has agreed but the user has not yet confirmed on the pad (C.KEY_PENDING, rx_pairing's last step)
    counts as no key: whoever holds it may still be someone on the network posing as the sender.
    """
    return not getattr(C, "KEY", b"") or getattr(C, "KEY_PENDING", False)


HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG = "receiver.toml"     # loaded without --config when it lies next to the receiver
# The interpreter of the elevated receiver, written by it at startup for update.bat: run as administrator, the batch file
# must not start "python" from PATH or the current folder (a user's folder could come first) - it starts this one, with
# PY_FLAGS. Inside the receiver folder: when the folder is secured only administrators can change it.
INTERPRETER_FILE: Final = os.path.join(HERE, "interpreter.txt")


def interpreter(windowed: bool | None = None) -> str:
    """The full path of the Python the receiver starts itself and its helpers with (one place for every elevated start).

    Args:
        windowed: None = the kind running now (sys.executable: a restart keeps python / pythonw); True = pythonw.exe next
            to it (autostart: no console); False = python.exe next to it (update.bat: a console for git / pip output).
            The other kind is used only when it exists in the same folder.
    """
    exe = os.path.abspath(sys.executable)
    if windowed is None:
        return exe
    alt = os.path.join(os.path.dirname(exe), "pythonw.exe" if windowed else "python.exe")
    return alt if os.path.isfile(alt) else exe


def elevated_command(script: str, *args: str) -> list[str]:
    """The command that runs ``script`` (made absolute) with :func:`interpreter` and PY_FLAGS (restart, elevation)."""
    return [interpreter(), *PY_FLAGS, os.path.abspath(script), *args]


def record_interpreter(path: str = INTERPRETER_FILE) -> bool:
    """Write the console interpreter for update.bat when it changed; True when written.

    Called only by a receiver running as administrator, so the file names the same Python every elevated start uses. A
    failed write (a folder the process cannot write to) is not an error: update.bat then falls back to the py launcher.
    """
    exe = interpreter(windowed=False)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read().strip() == exe:
                return False
    except OSError:
        pass
    from fileio import write_file
    try:
        write_file(path, exe + "\r\n")
    except OSError as e:
        print(f"Cannot record the interpreter for update.bat in {path}: {e}")
        return False
    return True


LOG_ROTATE_BYTES: Final = 1_000_000   # a log larger than this is moved to <log>.1 (at startup and while running)
WINDOWLESS_LOG: Final = "receiver.log"  # log_file when none is set and there is no console (pythonw: the autostart)
MAX_PADS: Final = 8
PORT_MAX: Final = 65535          # the highest UDP port
MIN_PS_HOLD_S: Final = 0.3            # a shorter PS hold would fire by accident
RGB_LEN: Final = 3
COLOR_MAX: Final = 255
DEFAULT_DSU_BIND: Final = "127.0.0.1"
GYRO_DS4_RAW: Final = 16.0            # raw gyro counts per DS4 report unit at gyro_res 1.0 (see GYRO_TO_DS4)


def default_config(folder: str | None = None) -> str | None:
    """Return the receiver.toml next to the receiver, or None.

    So the file is read also without --config: a normal start and an autostart take entries such as log_file from
    receiver.toml.
    """
    path = os.path.join(folder or HERE, DEFAULT_CONFIG)
    return path if os.path.isfile(path) else None


def autostart_command(argv: Sequence[str] | None = None) -> tuple[str, str]:
    """Return (program, arguments) for autostart.

    Pythonw instead of python (no console), PY_FLAGS (the task runs it as administrator: no PYTHON* variables, no user
    site-packages), the script and the arguments without --autostart, the --config path made absolute (an empty one = no
    file stays empty).
    """
    import subprocess

    exe = interpreter(windowed=True)
    args = list(sys.argv[1:] if argv is None else argv)
    extra: list[str] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--autostart":
            i += 2                    # the flag and its on/off value
            continue
        if a.startswith("--autostart="):
            i += 1
            continue
        if a.startswith("--config="):
            path = a.split("=", 1)[1]
            extra.append("--config=" + (os.path.abspath(path) if path else ""))
            i += 1
            continue
        if a == "--config" and i + 1 < len(args):
            extra += [a, os.path.abspath(args[i + 1]) if args[i + 1] else ""]
            i += 2
            continue
        extra.append(a)
        i += 1
    return exe, subprocess.list2cmdline([*PY_FLAGS, os.path.abspath(sys.argv[0]), *extra])


def set_autostart(on: bool) -> None:
    """Enable or disable autostart with Windows: a Task Scheduler task at logon (no delay - rx_autostart)."""
    import rx_autostart
    if on:
        import rx_security
        import rx_winapi
        exe, args = autostart_command()
        # as administrator = HIDMaestro at startup; never while a regular user can change what that start would load
        elevated = rx_winapi.is_admin() and not rx_security.elevation_exposed()
        print(rx_autostart.enable(exe, args, elevated=elevated))
    else:
        print(rx_autostart.disable())


def restart_args(env: Mapping[str, str]) -> list[str]:
    """The arguments that carry the restart state of ``env`` through UAC ([] when there is none)."""
    value = env.get(CONSOLE_ENV)
    return [CONSOLE_ARG + value] if value in ("0", "1") else []


def take_restart_args() -> None:
    """Move the restart state from the command line to the environment.

    It is for this start only: left in sys.argv it would be repeated by the next restart and saved in the autostart task.
    """
    for arg in [a for a in sys.argv[1:] if a.startswith(CONSOLE_ARG)]:
        sys.argv.remove(arg)
        if (value := arg.removeprefix(CONSOLE_ARG)) in ("0", "1"):
            os.environ[CONSOLE_ENV] = value


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Define and parse the command line."""
    ap = argparse.ArgumentParser(description="DualSense UDP receiver -> HIDMaestro virtual pads + DSU")
    ap.add_argument("--config", help=f"configuration file (.toml / .json; default: {DEFAULT_CONFIG} next to the receiver "
                                     "if present; --config \"\" = no file)")
    ap.add_argument("--allow", help="accept packets only from this IP")
    ap.add_argument("--key", help="shared HMAC key (packet authentication)")
    ap.add_argument("--pads", type=int, help="number of pad slots (1-8)")
    ap.add_argument("--remap-file", dest="remap_file", help="remap profiles file (default: remap.json)")
    ap.add_argument("--stats", action="store_true", default=None, help="print packet statistics")
    ap.add_argument("--no-gui", action="store_true", default=None, help="run without the window")
    ap.add_argument("--no-elevate", action="store_true", help="do not relaunch as administrator (UAC)")
    ap.add_argument("--autostart", choices=["on", "off"], help="turn starting with Windows on / off and exit")
    return ap.parse_args(argv)


def _merge_settings(args: argparse.Namespace) -> tuple[dict[str, Any], str | None]:
    """Merge DEFAULTS <- config file <- CLI flags (and the PADKEY variable for an empty key).

    Returns:
        The merged settings and the config file that was used (None = defaults only).
    """
    cfg = dict(DEFAULTS)
    config = default_config() if args.config is None else args.config
    from_file = load_config(config, DEFAULTS)
    cfg.update(from_file)
    # who fixed the slot count ("" = nobody, so Settings -> Pads decides); the window locks its field and names the source
    C.PADS_SOURCE = "--pads" if args.pads is not None else "receiver.toml" if "pads" in from_file else ""
    for k in ("allow", "key", "pads", "stats", "remap_file"):
        v = getattr(args, k)
        if v is not None:
            cfg[k] = v
    if args.no_gui:
        cfg["gui"] = False
    if not cfg["key"]:
        cfg["key"] = os.environ.get("PADKEY", "")
    return cfg, config


class RotatingLog(io.TextIOBase):
    """A text log file that moves itself to <path>.1 once it grows past ``limit`` characters (also while running).

    stdout and stderr of the receiver point here; print comes from many threads, so writes and the rotation take a lock.
    A failed rotation (Windows: a log viewer holds the file) keeps writing to the same file and tries again after another
    ``limit`` characters.

    Writing never raises: ``print`` is called from ``except`` blocks that keep the threads alive (rx_state.run_forever, the
    network loop), so an error here (a full disk, the file locked by another program) would end them for good. The text is
    lost and the next write tries again, with the file opened anew when it had to be closed.
    """

    def __init__(self, path: str, limit: int = LOG_ROTATE_BYTES) -> None:
        """Open ``path`` for appending (line buffered, UTF-8); its current size counts toward the limit."""
        super().__init__()
        self.path, self.limit = path, limit
        self._lock = threading.Lock()
        self._f = self._open()
        try:
            self._size = os.path.getsize(path)
        except OSError:
            self._size = 0

    def _open(self) -> TextIO:
        """Open the file for appending (line buffered, UTF-8)."""
        return open(self.path, "a", buffering=1, encoding="utf-8")

    @property
    def name(self) -> str:
        """The log file's path (like a file object's name)."""
        return self.path

    def writable(self) -> bool:
        """A log is written to."""
        return True

    def write(self, s: str) -> int:
        """Append ``s``; rotate first when the file has grown past the limit."""
        with self._lock, contextlib.suppress(OSError, ValueError):     # ValueError: the file is closed
            if self._size >= self.limit:
                self._rotate()
            elif self._f.closed:
                self._f = self._open()             # an earlier rotation could not open the new file
            self._size += self._f.write(s)
        return len(s)

    def _rotate(self) -> None:
        """Move the file to <path>.1 and start a new one; on failure carry on in the same file."""
        self._size = 0
        with contextlib.suppress(OSError):
            self._f.close()     # closing flushes what is left: the disk may be full (the file is closed even then)
        with contextlib.suppress(OSError):      # another process holds the file: keep this one, try again after another `limit`
            os.replace(self.path, self.path + ".1")
        self._f = self._open()

    def flush(self) -> None:
        """Flush the file."""
        with self._lock, contextlib.suppress(OSError, AttributeError):    # AttributeError: see close
            if not self._f.closed:
                self._f.flush()

    def close(self) -> None:
        """Close the file."""
        with self._lock, contextlib.suppress(OSError, AttributeError):    # AttributeError: the file never opened (__init__ raised)
            self._f.close()
        super().close()


def _open_log(log_file: str, script_dir: str) -> None:
    """Log to a file (rotated by size, at startup and while running) and redirect stdout / stderr to it.

    Without log_file a start with no console (pythonw - the autostart) still logs to WINDOWLESS_LOG: otherwise a thread that
    keeps failing would leave no trace anywhere.
    """
    C.log_handle = None
    windowless = [WINDOWLESS_LOG] if sys.stdout is None else []       # also the second try when log_file cannot be opened
    failed: OSError | None = None
    for name in [log_file, *windowless] if log_file else windowless:
        try:
            C.log_handle = RotatingLog(os.path.join(script_dir, name))     # a file already over the limit rotates on the first line
            sys.stdout = sys.stderr = C.log_handle
            break
        except OSError as e:
            failed = failed or e
    if failed is not None:
        print(f"WARNING: cannot open the log file {log_file or WINDOWLESS_LOG}: {failed}")


def _apply_slots(cfg: dict[str, Any]) -> None:
    """Fill C with the slot count and the slots that start in the mouse mode."""
    C.NUM_PADS = max(1, min(MAX_PADS, int(cfg["pads"])))
    given = list(cfg["mouse_pads"])
    C.MOUSE_PADS = {p for p in given if isinstance(p, int) and not isinstance(p, bool) and 0 <= p < C.NUM_PADS}    # a text is no slot
    if len(C.MOUSE_PADS) != len({repr(p) for p in given}):
        print(f"Note: mouse_pads restricted to slots 0..{C.NUM_PADS - 1} -> {sorted(C.MOUSE_PADS)}")


def use_saved_slots(count: int) -> None:
    """Take the slot count from settings.json unless receiver.toml or --pads fixed it.

    Only before the per-slot lists and threads are created: they keep their size until the next start.
    """
    if not C.PADS_SOURCE:
        C.cfg["pads"] = count          # kept in C.cfg: a later refresh() computes the same number
        _apply_slots(C.cfg)


def _port(cfg: dict[str, Any], key: str) -> int:
    """Return a UDP port setting; one outside 1-65535 = the default (bind() raises OverflowError for it, not an OSError)."""
    port = int(cfg[key])
    if not 1 <= port <= PORT_MAX:
        print(f"WARNING: {key} = {port} is not a port (1-{PORT_MAX}) - using the default {DEFAULTS[key]!r}")
        return int(DEFAULTS[key])
    return port


def _apply_network(cfg: dict[str, Any]) -> None:
    """Fill C with the network, DSU and report-rate settings."""
    C.IN_PORT = _port(cfg, "in_port")
    C.IN_BIND = str(cfg["in_bind"] or "0.0.0.0")
    C.DSU_PORT = _port(cfg, "dsu_port")
    C.DSU_BIND = str(cfg["dsu_bind"] or DEFAULT_DSU_BIND)
    C.DSU_MAX_CLIENTS = max(1, int(cfg["dsu_max_clients"]))
    C.DSU_ALLOW = frozenset(str(a) for a in cfg["dsu_allow"])
    _apply_slots(cfg)
    C.PAD_HZ = max(0.0, float(cfg["pad_hz"]))
    C.DSU_HZ = max(0.0, float(cfg["dsu_hz"]))
    C.DSU_TX_INTERVAL = float(cfg["dsu_tx_interval"])
    C.DSU_BATCH = bool(cfg["dsu_batch"])


def _signs(cfg: dict[str, Any], key: str) -> tuple[float, ...]:
    """Return the x, y, z factors of a sensor axis setting; a list of another length (the DSU code unpacks three) = the default."""
    signs = tuple(float(v) for v in cfg[key])         # load_config also accepts numbers written as text
    if len(signs) != len(DEFAULTS[key]):
        print(f"WARNING: {key} = {list(signs)!r} needs {len(DEFAULTS[key])} values - using the default {DEFAULTS[key]!r}")
        return tuple(DEFAULTS[key])
    return signs


def _divisor(cfg: dict[str, Any], key: str) -> float:
    """A sensor resolution from the settings: raw values are divided by it, so 0 gives the default (with a warning)."""
    value = float(cfg[key])
    if value == 0:
        print(f"WARNING: {key} = 0 is not usable - using the default {DEFAULTS[key]!r}")
        return float(DEFAULTS[key])
    return value


def _apply_motion(cfg: dict[str, Any]) -> None:
    """Fill C with the motion-sensor scaling, mouse and timeout settings."""
    C.ACC_RES, C.GYRO_RES = _divisor(cfg, "acc_res"), _divisor(cfg, "gyro_res")
    C.GYRO_TO_DS4 = GYRO_DS4_RAW / C.GYRO_RES          # raw gyro -> DS4 report units
    C.ACC_SIGN, C.GYRO_SIGN = _signs(cfg, "acc_sign"), _signs(cfg, "gyro_sign")
    C.MOUSE_SENS = float(cfg["mouse_sens"])
    C.SCROLL_SENS = float(cfg["scroll_sens"])
    C.SCROLL_NATURAL = bool(cfg["scroll_natural"])
    C.STALE_S = float(cfg["stale_s"])
    C.UNPLUG_S = float(cfg["unplug_s"])


def _apply_paths_and_ui(cfg: dict[str, Any], script_dir: str) -> None:
    """Fill C with the key, window and file-path settings."""
    C.ALLOWED_IP = cfg["allow"]
    C.KEY = str(cfg["key"]).encode() if cfg["key"] else b""     # key = 1234 (a number in .toml) - same as in the sender
    C.KEY_FIXED = bool(C.KEY)                                    # from the configuration / --key / PADKEY: pairing does not replace it
    if C.KEY_FIXED and proto.key_is_weak(C.KEY):
        print(f"WARNING: the HMAC key (key / --key / PADKEY) is weak (~{proto.key_bits(C.KEY):.0f} bits, at least "
              f"{proto.KEY_MIN_BITS} wanted): one captured packet lets anyone on the network guess it offline. Pair from "
              f"the window instead, or set a random key on both sides: {proto.KEY_HINT}")
    pair_file = str(cfg["pair_file"] or "")
    C.PAIR_FILE = os.path.join(script_dir, pair_file) if pair_file else ""
    C.KEY_PENDING = False                                        # rx_pairing: a new key waiting for the pad's confirmation
    C.PEER_PIN = ""                                              # the sender's IP address pinned at pairing (rx_pairing / rx_net)
    if not C.KEY_FIXED and (paired := rx_keyfile.load(C.PAIR_FILE)):
        C.KEY = paired.encode()
        C.PEER_PIN = rx_keyfile.load_peer(C.PAIR_FILE)
        print(f"HMAC key from pairing ({C.PAIR_FILE}, {pairing.fingerprint(paired)}"
              + (f", sender {C.PEER_PIN})" if C.PEER_PIN else ")"))
    C.DEBUG = bool(cfg["stats"])
    C.OSK_DEBUG = bool(cfg["osk_debug"])
    C.USE_GUI = bool(cfg["gui"])
    C.LOW_BATT = int(cfg["low_batt"])
    C.REMAP_PATH = os.path.join(script_dir, cfg["remap_file"])
    C.CONSOLE_PATH = os.path.join(script_dir, "console.json")   # console mode settings (rx_console.py)
    C.SETTINGS_PATH = os.path.join(script_dir, "settings.json")  # mouse and master pad settings (rx_settings.py, window -> Settings)


def _apply_shortcuts(cfg: dict[str, Any]) -> None:
    """Validate the PS-shortcut choices (an unknown value falls back to the default) and fill C with them."""
    for k, allowed in CHOICES.items():
        if cfg[k] not in allowed:
            print(f"WARNING: {k} = {cfg[k]!r} is not one of {allowed} - using {DEFAULTS[k]!r}")
            cfg[k] = DEFAULTS[k]
    C.PS_MODIFIER = bool(cfg["ps_modifier"])
    C.PS_HOLD_S = max(MIN_PS_HOLD_S, float(cfg["ps_hold_s"]))
    C.PS_HOLD_ACTION, C.PS_SHARE_ACTION = cfg["ps_hold_action"], cfg["ps_share_action"]
    C.UPDATE_CHANNEL = cfg["update_channel"]
    C.CONFIRM = bool(cfg["confirm"])
    C.LOW_BATT_NOTIFY = bool(cfg["low_batt_notify"])
    C.IDLE_RGB = tuple(max(0, min(COLOR_MAX, int(float(v)))) for v in ([*list(cfg["idle_lightbar"]), 0, 0, 0])[:RGB_LEN])
    C.GAME_PROFILES = bool(cfg["game_profiles"])
    C.GAME_IGNORE = {str(x).lower() for x in cfg["game_ignore"]}


def refresh(overrides: dict[str, Any]) -> None:
    """Take new values for toml options while the receiver runs (the window's General tab, rx_general).

    The same functions as at the start recompute C.*, so a value is coerced and clamped in one place only. The key, the pairing
    and the file paths are not touched: they are not on the list of options that the window changes.
    """
    C.cfg.update(overrides)
    _apply_network(C.cfg)
    _apply_motion(C.cfg)
    _apply_shortcuts(C.cfg)


def init(argv: Sequence[str] | None = None) -> SimpleNamespace:
    """Parse the command line, merge DEFAULTS <- config file <- CLI flags, validate and convert the values into C.

    Also opens the log file (rotating it past 1 MB) and redirects stdout / stderr to it when log_file is set. With
    --autostart it only enables / disables autostart and exits.

    Returns:
        The namespace C.
    """
    args = _parse_args(argv)
    if args.autostart:
        set_autostart(args.autostart == "on")
        sys.exit(0)
    script_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    try:
        cfg, config = _merge_settings(args)
    except ConfigError as e:
        _open_log("", script_dir)              # pythonw (the autostart) has no console: the reason goes to its log
        print(f"ERROR: {e}")
        sys.exit(2)
    _open_log(cfg["log_file"], script_dir)
    print(f"Config: {config or 'defaults (no config file)'}")
    C.cfg = cfg
    _apply_network(cfg)
    _apply_motion(cfg)
    _apply_paths_and_ui(cfg, script_dir)
    _apply_shortcuts(cfg)
    return C
