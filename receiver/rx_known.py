"""Receiver: the pads this receiver has seen, so their profiles can be viewed and edited while they are not connected.

A profile belongs to a pad (its MAC, rx_buttons.RemapStore), not to a slot, so it can be edited at any time. What was missing
was a pad to point at while it is switched off. This module keeps that list in ``pads.json`` (next to remap.json):
    {"version": 1, "pads": {"aa:bb:cc:dd:ee:ff": {"family": 0, "vendor": 1356, "seen": 1765000000.0, "active": "<profile key>"}}}
``family`` / ``vendor`` come from the padkind packet (they pick the drawing), ``seen`` is the last connection, ``active`` is the
profile the user chose by hand for that pad: it is applied again when the pad connects.

Pads that have profiles in remap.json but were never seen by this version are known too (their MAC is the key prefix), so an
existing installation needs no migration step.

An *offline pad* is shown in a slot that no pad uses (``S.ghost``): the window and the editor work on slots, and the profile
key of such a slot is the offline pad's MAC (``S.profile_key``). ``refresh_ghosts`` hands those slots out; it never touches a
slot that has a pad connected or announced.

The file is written by ``flush`` (the window's periodic pass), never from the network thread: a change only marks it dirty.
"""
from __future__ import annotations

import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Final

import rx_state as S
from fileio import read_json_object, write_json
from rx_config import C

FILE_VERSION: Final = 1
MAX_OFFLINE: Final = 8        # the most offline pads shown at once (the most recently seen first)

_lock = threading.Lock()
_pads: dict[str, dict[str, Any]] | None = None      # mac -> {"family", "vendor", "seen", "active"}; None = not loaded yet
_dirty = False


@dataclass(frozen=True, slots=True)
class KnownPad:
    """One known pad: its MAC, what kind of pad it is (padkind packet values; 0 = a DualSense) and when it was last seen."""

    mac: str
    family: int = 0
    vendor: int = 0
    seen: float = 0.0


def path() -> str:
    """The file path: next to remap.json (remap_file can be changed in the configuration - this file follows it)."""
    return os.path.join(os.path.dirname(C.REMAP_PATH), "pads.json")


def _entry(raw: Any) -> dict[str, Any] | None:
    """Normalise one file entry (None = not an object); unknown keys are dropped, bad values fall back to the defaults."""
    if not isinstance(raw, dict):
        return None
    def num(key: str, kind: type) -> Any:
        v = raw.get(key, 0)
        try:                                    # NaN, 1e999 and whole numbers too big for a float pass json.load
            usable = isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)
        except OverflowError:
            usable = False
        return kind(v) if usable else kind(0)
    active = raw.get("active")
    return {"family": num("family", int), "vendor": num("vendor", int), "seen": num("seen", float),
            "active": active if isinstance(active, str) else ""}


def _load() -> dict[str, dict[str, Any]]:
    """Load the file once (a missing file = no known pads, an unreadable one is reported and ignored); call with _lock held."""
    global _pads
    if _pads is None:
        _pads = {}
        try:
            raw = read_json_object(path()).get("pads", {})
            if not isinstance(raw, dict):
                raise ValueError("'pads' is not an object")
        except FileNotFoundError:
            raw = {}
        except (OSError, ValueError) as e:
            print(f"Known pads file {path()}: cannot read ({e}) - starting with none")
            raw = {}
        for mac, v in raw.items():
            if (entry := _entry(v)) is not None and (key := str(mac).lower()) and "@" not in key:
                _pads[key] = entry
    return _pads


def reset() -> None:
    """Forget the loaded state (the next call reads the file again); for tests and for a restored backup."""
    global _pads, _dirty
    with _lock:
        _pads, _dirty = None, False


def _store_macs() -> set[str]:
    """The pads that only have profiles: the part before "@" of every profile key that is not the "slotN" of an unnamed pad."""
    return {k.split("@", 1)[0] for k in S.store.all_keys() if not k.startswith("slot")}


def pads() -> list[KnownPad]:
    """Every known pad, the most recently seen first (ties and never-seen pads by MAC)."""
    with _lock:
        reg = _load()
        out = {mac: KnownPad(mac, e["family"], e["vendor"], e["seen"]) for mac, e in reg.items()}
    for mac in _store_macs() - out.keys():
        out[mac] = KnownPad(mac)
    return sorted(out.values(), key=lambda p: (-p.seen, p.mac))


def get(mac: str) -> KnownPad | None:
    """The known pad with this MAC, None when unknown."""
    return next((p for p in pads() if p.mac == mac), None)


def remember(mac: str, family: int | None = None, vendor: int | None = None) -> None:
    """Record that this pad is connected now (its kind too, when known). Cheap: the file is written later by flush()."""
    global _dirty
    with _lock:
        e = _load().setdefault(mac, {"family": 0, "vendor": 0, "seen": 0.0, "active": ""})
        if family is not None:
            e["family"] = int(family)
        if vendor is not None:
            e["vendor"] = int(vendor)
        e["seen"] = time.time()
        _dirty = True


def active(mac: str) -> str:
    """The profile key the user last chose by hand for this pad ("" = none)."""
    with _lock:
        e = _load().get(mac)
        return e["active"] if e else ""


def set_active(mac: str, key: str) -> None:
    """Keep the manual profile choice of a pad ("" = back to automatic); applied the next time the pad connects."""
    global _dirty
    with _lock:
        reg = _load()
        e = reg.get(mac)
        if e is None:
            if not key:
                return
            e = reg[mac] = {"family": 0, "vendor": 0, "seen": 0.0, "active": ""}
        if e["active"] != key:
            e["active"], _dirty = key, True


def flush() -> bool:
    """Write the file when something changed; True when the file is up to date (False: the write failed, tried again next time)."""
    global _dirty
    with _lock:
        if not _dirty or _pads is None:
            return True
        snapshot = {mac: dict(e) for mac, e in _pads.items()}
        _dirty = False
    try:
        write_json(path(), {"version": FILE_VERSION, "pads": snapshot}, indent=2, sort_keys=True)
    except OSError as e:
        print(f"Known pads file {path()}: cannot write ({e})")
        with _lock:
            _dirty = True
        return False
    return True


def install() -> None:
    """Remember the profile the user chooses by hand for a pad (rx_state calls the hook; the hotkeys thread does too)."""
    S.profile_chosen = _chosen


def _chosen(base: str, key: str) -> None:
    """A manual choice on the pad profile ``base``: keep it for the next connection (the pad profile itself = automatic)."""
    if not base.startswith("slot"):
        set_active(base, "" if key == base else key)


# ---------- offline pads in unused slots ----------
def in_use(i: int) -> bool:
    """Whether a pad is connected (or about to be) in slot i: such a slot never shows an offline pad."""
    return bool(S.alive[i]) or S.want[i].is_set()


def identity(i: int) -> str | None:
    """The MAC the slot stands for: its pad's, or the offline pad shown there (None = an empty slot)."""
    return S.pad_id[i] or S.ghost[i]


def shown(i: int) -> bool:
    """Whether slot i has something to show in the pad strip: a pad connected (or coming up) or an offline pad."""
    return in_use(i) or identity(i) is not None


def refresh_ghosts() -> dict[int, int]:
    """Show the known pads that are not connected in the slots nobody uses; -> {old slot: new slot} for pads that connected.

    A slot keeps its offline pad while it stays unused, so the selection does not jump around. A slot that gets a pad drops
    its offline pad; the profile in use there is already the connected pad's (S.drop_offline, then its ident), so it is left
    alone. The returned map tells the window where the offline pad it was editing went when that pad connected in another slot.
    """
    moved: dict[int, int] = {}
    owner = {S.pad_id[i]: i for i in range(len(S.pad_id)) if S.pad_id[i]}
    with S.profile_lock:
        for i, mac in enumerate(S.ghost):
            if mac and (in_use(i) or S.pad_id[i] or mac in owner):
                S.ghost[i] = None
                if mac in owner and owner[mac] != i:
                    moved[i] = owner[mac]
                if not (in_use(i) or S.pad_id[i]):      # still an empty slot: nothing of the offline pad may stay
                    S.override[i] = None
                    S.reload_profile(i)
        shown = {m for m in S.ghost if m} | owner.keys()
        free = [i for i in range(len(S.ghost)) if not in_use(i) and not S.pad_id[i] and S.ghost[i] is None]
        for p in [p for p in pads() if p.mac not in shown][:MAX_OFFLINE]:
            if not free:
                break
            i = free.pop(0)
            S.ghost[i] = p.mac
            S.override[i] = None
            S.reload_profile(i)
            if saved := active(p.mac):
                S.use_profile(i, saved)
    return moved
