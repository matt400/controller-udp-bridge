"""Receiver: button tables, input remapping and saving profiles (remap.json).

17 "inputs" can be remapped: 11 buttons, 4 D-pad directions and the L2 / R2 triggers. A map is a dict
{source_input: target_input | None}; no entry = no change, None = disabled.
Trigger -> button works with a threshold (TRIG_ON), button -> trigger gives the full 255.
PS + touchpad click (mouse switching) uses RAW inputs, so it cannot be "remapped away".

Sticks: profile["sticks"] = {output: {"src": "left"|"right"|"both"|"none", "inv_x": bool, "inv_y": bool}}, where the output
is "left" / "right" (the stick as the game sees it), and src - which physical stick supplies the data ("none" = centre,
"both" = both physical sticks, the one deflected further wins: one stick set to act as the other while that one keeps working).
A profile = {"buttons", "sticks", "tuning", "gyro", "triggers", "feedback"} (all but the first two: rx_shape.py) + "vpad" when it asks for
a kind of virtual pad; the old format (a bare button map) is loaded as "buttons".

Game profiles: the key "<pad>@<game.exe>" (e.g. "aa:bb:cc:dd:ee:ff@eldenring.exe") - used automatically when that game
is in the foreground. A game profile exists even when empty (= "no changes in this game"), unlike a pad profile.
"""
from __future__ import annotations

import os
import threading
from collections.abc import Mapping
from typing import Any, Final

from proto import PAD_KEYS
from fileio import read_json_object, write_json
from rx_i18n import _
from rx_shape import (AXIS_CENTRE, BYTE_MAX, Profile, normalize_feedback, normalize_gyro, normalize_triggers, normalize_tuning, to_byte,
                      unit)

BTN_PS: Final = 316                  # evdev code of the PS button
BIT: Final = {c: 1 << k for k, c in enumerate(PAD_KEYS)}
MASK_ALL: Final = (1 << len(PAD_KEYS)) - 1
PS_BIT: Final = BIT[BTN_PS]
FILE_VERSION: Final = 3              # remap.json format version

ButtonMap = dict[str, str | None]    # {source input: target input | None (disabled)}

BUTTON_CODES = {"cross": 304, "circle": 305, "triangle": 307, "square": 308,
                "l1": 310, "r1": 311, "share": 314, "options": 315, "ps": 316, "l3": 317, "r3": 318}
DIRS = {"dpad_up": (0, -1), "dpad_down": (0, 1), "dpad_left": (-1, 0), "dpad_right": (1, 0)}   # (hx, hy)
TRIGGERS = ("l2", "r2")
INPUTS = tuple(BUTTON_CODES) + tuple(DIRS) + TRIGGERS
# input names in Polish - in the window always through rx_i18n._() (the English version in rx_i18n.EN)
LABELS = {"cross": "Krzyżyk (X)", "circle": "Kółko (O)", "triangle": "Trójkąt", "square": "Kwadrat",
          "l1": "L1", "r1": "R1", "share": "Share / Create", "options": "Options", "ps": "Przycisk PS",
          "l3": "L3 (wciśnięcie gałki)", "r3": "R3 (wciśnięcie gałki)",
          "dpad_up": "D-pad góra", "dpad_down": "D-pad dół", "dpad_left": "D-pad lewo", "dpad_right": "D-pad prawo",
          "l2": "L2 (spust)", "r2": "R2 (spust)"}
TRIG_ON = 40   # from this analog value a trigger counts as a pressed button
# bit of each D-pad direction in apply_remap's accumulator
DIR_BIT: Final = {"dpad_up": 1, "dpad_down": 2, "dpad_left": 4, "dpad_right": 8}


def bits_from(mask: int, *tables: Mapping[int, int]) -> tuple[int, ...]:
    """For a button mask, assemble report bytes from tables {evdev_code: bit}."""
    out = [0] * len(tables)
    for code, bit in BIT.items():
        if mask & bit:
            for n, t in enumerate(tables):
                out[n] |= t.get(code, 0)
    return tuple(out)


def normalize(m: Any) -> ButtonMap:
    """Clean a map: known names only, no identity entries."""
    out: ButtonMap = {}
    for src, dst in (m.items() if isinstance(m, dict) else ()):    # a wrong type (hand edit of remap.json, API) = an empty map
        if src not in INPUTS:
            continue
        if dst in (None, "", "none"):
            out[src] = None
        elif dst in INPUTS and dst != src:
            out[src] = dst
    return out


def pressed_inputs(mask: int, hx: int, hy: int, lt: int, rt: int) -> set[str]:
    """Return the set of currently active inputs (for highlighting in the remap window)."""
    out = {n for n, code in BUTTON_CODES.items() if mask & BIT[code]}
    if hy < 0:
        out.add("dpad_up")
    if hy > 0:
        out.add("dpad_down")
    if hx < 0:
        out.add("dpad_left")
    if hx > 0:
        out.add("dpad_right")
    if lt >= TRIG_ON:
        out.add("l2")
    if rt >= TRIG_ON:
        out.add("r2")
    return out


_BUTTON_OF_BIT: Final = {BIT[code]: name for name, code in BUTTON_CODES.items()}   # one mask bit -> the input name
_DIR_SOURCES: Final = tuple((name, dx, dy) for name, (dx, dy) in DIRS.items())


def input_pressed(name: str, mask: int, hx: int, hy: int, lt: int, rt: int) -> bool:
    """Tell whether one input is active; the same rule as ``name in pressed_inputs(...)`` without building the set.

    The hot path (S.recompute, every state packet) asks about a single input (the gyro "hold" button).
    """
    code = BUTTON_CODES.get(name)
    if code is not None:
        return bool(mask & BIT[code])
    if name == "l2":
        return lt >= TRIG_ON
    if name == "r2":
        return rt >= TRIG_ON
    d = DIRS.get(name)
    if d is None:
        return False
    return hx * d[0] > 0 if d[0] else hy * d[1] > 0


def _active_sources(mask: int, hx: int, hy: int, lt: int, rt: int) -> list[tuple[str, int]]:
    """List the inputs that are active right now as (name, value): buttons and D-pad directions 255, triggers their value.

    Walks only the set bits of the mask, so an idle pad costs a few comparisons instead of a pass over all 17 inputs.
    """
    act: list[tuple[str, int]] = []
    bits = mask
    while bits:
        low = bits & -bits                 # the lowest set bit
        bits ^= low
        if (name := _BUTTON_OF_BIT.get(low)) is not None:    # bits that are not remappable buttons (touchpad...) are skipped
            act.append((name, BYTE_MAX))
    if hx or hy:
        act.extend((name, BYTE_MAX) for name, dx, dy in _DIR_SOURCES if ((hx == dx) if dx else (hy == dy)))
    if lt:
        act.append(("l2", lt))
    if rt:
        act.append(("r2", rt))
    return act


def apply_remap(m: ButtonMap, mask: int, hx: int, hy: int, lt: int, rt: int) -> tuple[int, int, int, int, int]:
    """Remap the raw (mask, hatx, haty, l2, r2) with a normalised map ``m``.

    Every active source input is routed to its target. A button or D-pad target needs the source to be at least
    TRIG_ON (an analog source counts as pressed from there); a trigger target takes the strongest source value.
    """
    if not m:
        return mask, hx, hy, lt, rt
    out_mask = dirs = olt = ort = 0
    for src, v in _active_sources(mask, hx, hy, lt, rt):
        dst = m.get(src, src)
        if dst is None:
            continue
        if dst == "l2":
            olt = max(olt, v)
        elif dst == "r2":
            ort = max(ort, v)
        elif v >= TRIG_ON:
            if dst in BUTTON_CODES:
                out_mask |= BIT[BUTTON_CODES[dst]]
            else:
                dirs |= DIR_BIT[dst]
    hat_x = bool(dirs & DIR_BIT["dpad_right"]) - bool(dirs & DIR_BIT["dpad_left"])
    hat_y = bool(dirs & DIR_BIT["dpad_down"]) - bool(dirs & DIR_BIT["dpad_up"])
    return out_mask, hat_x, hat_y, olt, ort


STICKS = ("left", "right")
STICK_SRCS = (*STICKS, "both", "none")


def normalize_sticks(sm: Any) -> dict[str, dict[str, Any]]:
    """Clean the stick settings: only deviations from the defaults remain (src = the same output, no inversion)."""
    out: dict[str, dict[str, Any]] = {}
    sm = sm if isinstance(sm, dict) else {}
    for name in STICKS:
        e = sm.get(name)
        if not isinstance(e, dict):
            continue
        src = e.get("src", name)
        if src not in STICK_SRCS:
            src = name
        ne = {"src": src, "inv_x": bool(e.get("inv_x")), "inv_y": bool(e.get("inv_y"))}
        if ne != {"src": name, "inv_x": False, "inv_y": False}:
            out[name] = ne
    return out


PROFILE_PARTS = ("buttons", "sticks", "tuning", "gyro", "triggers", "feedback", "vpad")
VPAD_X360: Final = "x360"
# profile["vpad"]: the kind of virtual pad while this profile is in use (rx_state); the values are rx_vpad's kinds. Absent = the
# virtual pad follows the physical one (Settings -> Virtual pad).
VPAD_KINDS: Final = ("ds5", "ds4", VPAD_X360)
VPAD_AUTO: Final = "auto"           # a game profile only: follow the physical pad even when the pad profile fixes a kind
VPAD_NAMES: Final = {"ds5": "DualSense", "ds4": "DualShock 4", VPAD_X360: "Xbox 360"}   # the kinds by name (window, console)
HOLD_INPUTS = ("always", *INPUTS)      # what can activate the gyro


def normalize_profile(p: Any) -> Profile:
    """Return {"buttons", "sticks", "tuning", "gyro", "triggers", "feedback"} (+ "vpad" when set); also accepts the old flat format."""
    if not isinstance(p, dict):
        p = {}
    elif not any(k in p for k in PROFILE_PARTS):
        p = {"buttons": p}
    out: Profile = {"buttons": normalize(p.get("buttons")), "sticks": normalize_sticks(p.get("sticks")),
                    "tuning": normalize_tuning(p.get("tuning")), "gyro": normalize_gyro(p.get("gyro"), HOLD_INPUTS),
                    "triggers": normalize_triggers(p.get("triggers")), "feedback": normalize_feedback(p.get("feedback"))}
    if p.get("vpad") in (*VPAD_KINDS, VPAD_AUTO):
        out["vpad"] = p["vpad"]
    return out


def stick_targets(sm: Mapping[str, Any]) -> dict[str, str]:
    """Where each PHYSICAL stick goes: {physical: output stick | "none"}.

    A profile stores the mapping per output (which physical stick feeds it, "both" = both of them); the window works per physical
    stick, like the buttons ("this stick acts as"), so this is the inverse view.
    """
    srcs = {out: sm[out]["src"] if out in sm else out for out in STICKS}
    return {phys: next((out for out in STICKS if srcs[out] in (phys, "both")), "none") for phys in STICKS}


def stick_changes(sm: Mapping[str, Any]) -> int:
    """The number of changes in a profile's stick settings: the physical sticks sent elsewhere and the outputs with an inverted axis."""
    return (sum(target != phys for phys, target in stick_targets(sm).items())
            + sum(bool(e["inv_x"] or e["inv_y"]) for e in sm.values()))


def profile_size(p: Profile) -> int:
    """The number of changes in a profile, the same as the editor lists (rx_editor.Editor.changes).

    0 does not mean an empty profile: settings of a gyro that is off are kept but change nothing.
    """
    return (len(p["buttons"]) + stick_changes(p["sticks"]) + len(p["tuning"]) + int(p["gyro"].get("mode", "off") != "off")
            + len(p["triggers"]) + len(p.get("feedback", ())) + (1 if p.get("vpad") else 0))


def is_game_key(key: str) -> bool:
    """Whether a profile key belongs to a game ("<pad>@<game.exe>") rather than to a pad."""
    return "@" in key


def _inv(v: float) -> int:
    """Mirror an axis around the centre 128.

    0 <-> 255, 128 stays 128 (like unit/to_byte in rx_shape - a full deflection in both directions gives a full
    deflection, not 1).
    """
    return to_byte(-unit(v))


def apply_sticks(sm: Mapping[str, Any], lx: int, ly: int, rx: int, ry: int) -> tuple[int, ...]:
    """Remap raw deflections (0..255, centre 128) to (lx, ly, rx, ry) after stick remapping."""
    if not sm:
        return lx, ly, rx, ry
    phys = {"left": (lx, ly), "right": (rx, ry), "none": (AXIS_CENTRE, AXIS_CENTRE)}
    out: list[int] = []
    for name in STICKS:
        e = sm.get(name)
        if e is None:
            out.extend(phys[name])
            continue
        src = e["src"]
        if src == "both":       # both physical sticks feed this output: the one deflected further from the centre wins
            dl = (lx - AXIS_CENTRE) ** 2 + (ly - AXIS_CENTRE) ** 2
            dr = (rx - AXIS_CENTRE) ** 2 + (ry - AXIS_CENTRE) ** 2
            src = "left" if dl >= dr else "right"
        x, y = phys[src]
        out.append(_inv(x) if e["inv_x"] else x)
        out.append(_inv(y) if e["inv_y"] else y)
    return tuple(out)


class RemapStore:
    """Remap profiles: `saved` (from the file) and `live` (currently used, may be unsaved).

    A profile key = the pad identifier (the MAC from the sender, lower case) or "slotN" for a pad
    whose identifier has not arrived yet.
    """

    def __init__(self, path: str) -> None:
        """Create the store and load ``path`` (remap.json)."""
        self.path = path
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()      # file writes only; never taken while holding _lock
        self.saved: dict[str, Profile] = {}
        self.live: dict[str, Profile] = {}
        self.version = 0          # +1 on every change of a profile: cached values derived from the profiles go stale by comparing it
        self.load()

    @staticmethod
    def key_for(pad_id: str | None, slot: int) -> str:
        """The profile key of a pad: its id, or "slotN" when the sender has not sent one."""
        return pad_id or f"slot{slot}"

    def load(self) -> None:
        """Load remap.json (a missing or broken file = no remaps), normalising every profile; resets the live profiles."""
        try:
            data = read_json_object(self.path)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as e:
            print(f"Remap file {self.path}: cannot read ({e}) - starting with no remaps")
            return
        profiles = data.get("profiles", {})
        if not isinstance(profiles, dict):
            print(f"Remap file {self.path}: 'profiles' is not an object - starting with no remaps")
            profiles = {}
        with self._lock:
            self.saved = {}
            for k, v in profiles.items():
                k = str(k) if str(k).startswith("slot") else str(k).lower()
                p = normalize_profile(v)
                if any(p.values()) or is_game_key(k):
                    self.saved[k] = p
            self.live = {}
            self.version += 1
        print(f"Remap profiles loaded from {self.path}: {sorted(self.saved) or 'none'}")

    def get(self, key: str) -> Profile:
        """Return a copy of the profile in use (live, and when there is none - the saved one)."""
        with self._lock:
            p = self.live.get(key)
            if p is None:
                p = self.saved.get(key)
            return normalize_profile(p)

    def all_keys(self) -> set[str]:
        """Every profile key, live or saved."""
        with self._lock:
            return self.live.keys() | self.saved.keys()

    def has(self, key: str) -> bool:
        """Whether a profile exists, live or saved."""
        with self._lock:
            return key in self.live or key in self.saved

    def keys_for(self, base: str) -> list[str]:
        """Return [the pad profile, the game profiles of this pad (alphabetically)]."""
        prefix = base + "@"
        with self._lock:
            games = {k for k in self.live.keys() | self.saved.keys() if k.startswith(prefix)}
        return [base, *sorted(games)]

    def in_file(self, key: str) -> bool:
        """Whether a profile is saved in the file."""
        with self._lock:
            return key in self.saved

    def get_saved(self, key: str) -> Profile:
        """Return a copy of the saved version of a profile (an empty profile when it is not saved)."""
        with self._lock:
            return normalize_profile(self.saved.get(key))

    def set_live(self, key: str, p: Any) -> None:
        """Set the live (unsaved) version of a profile."""
        with self._lock:
            self.live[key] = normalize_profile(p)
            self.version += 1

    def save(self, key: str, p: Any, live: Any = None) -> tuple[bool, str]:
        """Save the profile to the file (atomically) and return (ok, message).

        live: the version to use meanwhile when it is not the saved one (it has unsaved edits); None = the saved one.
        """
        p = normalize_profile(p)
        with self._lock:
            self.version += 1
            self.live[key] = p if live is None else normalize_profile(live)
            before = self.saved.get(key)
            if any(p.values()) or is_game_key(key):
                self.saved[key] = p
            else:
                self.saved.pop(key, None)
        ok, msg = self._write()
        if not ok:                       # the file still has the old one: the window must go on saying "not saved"
            self._restore(self.saved, key, before)
        return ok, msg

    def delete(self, key: str) -> tuple[bool, str]:
        """Delete a profile (from memory and from the file) and return (ok, message)."""
        with self._lock:
            self.version += 1
            live, before = self.live.pop(key, None), self.saved.pop(key, None)
            if before is None:
                return True, _("Usunięto")
        ok, msg = self._write("Usunięto - {file}")
        if not ok:
            self._restore(self.saved, key, before)
            self._restore(self.live, key, live)
        return ok, msg

    def _restore(self, table: dict[str, Profile], key: str, p: Profile | None) -> None:
        """Put a profile back as it was before a write that failed (None = there was none)."""
        with self._lock:
            self.version += 1
            if p is None:
                table.pop(key, None)
            else:
                table[key] = p

    def _write(self, done: str = "Zapisano - {file}") -> tuple[bool, str]:
        """Write atomically (temporary file + replace) - an interruption does not corrupt remap.json.

        Call WITHOUT _lock: write_json fsyncs, and the network thread waits on that lock in get() for every identification
        packet - a save from the window would show up as a latency spike. _write_lock serialises the writers and the
        snapshot of `saved` is taken inside it, so the file always ends up holding the latest state. Profiles are only
        ever replaced, never edited in place, so a shallow copy is a consistent snapshot.
        """
        try:
            with self._write_lock:
                with self._lock:
                    snapshot = dict(self.saved)
                write_json(self.path, {"version": FILE_VERSION, "profiles": snapshot}, indent=2, sort_keys=True)
        except OSError as e:
            return False, _("Zapis nieudany: {err}").format(err=e)
        return True, _(done).format(file=os.path.basename(self.path))
