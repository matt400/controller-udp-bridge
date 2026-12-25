"""Receiver: the options of receiver.toml that the window's General tab changes (settings.json section ``general``, no Qt).

receiver.toml and the command line give the values at the start. ``from_cfg`` turns them into the section's defaults, so a toml
that was never touched in the window keeps working; settings.json overrides them once a value is saved from the window.
``apply`` pushes the section back into ``C`` through ``rx_config.refresh`` (the same functions as at the start compute C.*), and is
registered as a settings listener, so a change from the window reaches the code that reads C.* at once.

Some options only mean something at the start: a socket is bound, the window is created. ``RESTART_KEYS`` lists them. After the
first ``apply`` they are not pushed into C any more (C keeps what is really in use), and ``restart_needed`` tells which saved
values differ from the running ones, so the window can ask for a restart.
"""
from __future__ import annotations

from dataclasses import fields
from typing import Any, Final

import rx_settings
import rx_state as S
import rx_update
from rx_config import DEFAULTS, C, refresh

# numbers the receiver takes in a wider range than the window: from the toml they are moved to the nearest value the window allows
_LIMITS: Final = {"ps_hold_s": rx_settings.PS_HOLD_LIMITS, "scroll_sens": rx_settings.SCROLL_LIMITS, "stale_s": rx_settings.STALE_LIMITS,
                  "unplug_s": rx_settings.UNPLUG_LIMITS, "dsu_max_clients": rx_settings.DSU_CLIENT_LIMITS}
NO_CLIENT: Final = "0.0.0.0"        # no datagram comes from this address: a dsu_allow list that lets nobody in ([] lets everybody in)

# the sockets (pad events, DSU) are bound and the window is built at the start: a new value counts after a restart
RESTART_KEYS: Final = frozenset({"in_port", "in_bind", "dsu_port", "dsu_bind", "gui_topmost", "tray", "gui_start_visible",
                                 "gui_wait_pad"})

_running: dict[str, Any] | None = None      # the values of RESTART_KEYS in use (set by the first apply)


def names() -> tuple[str, ...]:
    """The toml keys of the section, in the order of the dataclass."""
    return tuple(f.name for f in fields(rx_settings.GeneralConfig))


def to_cfg(g: rx_settings.GeneralConfig) -> dict[str, Any]:
    """The section as toml values (a list for dsu_allow: what rx_config.DEFAULTS holds)."""
    out = {name: getattr(g, name) for name in names()}
    out["dsu_allow"] = list(g.dsu_allow)
    return out


def _dsu_allow(given: Any) -> list[str]:
    """The usable addresses of dsu_allow; a list with none of them allows nobody - an empty one would let everybody in."""
    allowed: list[str] = []
    for item in given:
        try:
            allowed += rx_settings.ip_list([item])
        except ValueError as e:
            print(f"WARNING: dsu_allow: {item!r} skipped ({e})")
    if given and not allowed:
        print("WARNING: dsu_allow has no usable address - no DSU client is allowed")
        return [NO_CLIENT]
    return allowed


def _coerce(name: str, value: Any) -> Any:
    """A toml value as the type and range the window keeps: the file may say confirm = 0, stale_s = "2.5" or unplug_s = 900."""
    default = DEFAULTS[name]
    if name == "dsu_allow":
        return _dsu_allow(value)
    if isinstance(default, bool):
        return bool(value) if value in (0, 1) else value
    if isinstance(default, int | float) and not isinstance(value, bool):
        number = type(default)(value)
        lo, hi = _LIMITS.get(name, (number, number))
        if not lo <= number <= hi:
            number = min(max(number, lo), hi)
            print(f"WARNING: {name} = {value!r} is outside {lo}..{hi} - using {number!r}")
        return number
    return value


def from_cfg(cfg: dict[str, Any]) -> rx_settings.GeneralConfig:
    """The section from the merged toml / command line values.

    The first ``apply`` puts the section into C, so what this returns is what the receiver runs with, not only what the window
    shows: a value is converted and limited (``_coerce``), and only one that means nothing here gives the built-in default.
    """
    values: dict[str, Any] = {}
    for name in names():
        try:
            values[name] = rx_settings.GeneralConfig.V[name](_coerce(name, cfg[name]))
        except (ValueError, TypeError, KeyError) as e:
            print(f"WARNING: {name} = {cfg.get(name)!r} from the configuration cannot be used ({e}) - using the default {DEFAULTS[name]!r}")
    return rx_settings.GeneralConfig(**values)


def apply(g: rx_settings.GeneralConfig) -> None:
    """Make C.* follow the section (the options that need a restart only the first time, at the start)."""
    global _running
    values = to_cfg(g)
    if _running is None:
        _running = {k: values[k] for k in RESTART_KEYS}
    else:
        values = {k: v for k, v in values.items() if k not in RESTART_KEYS}
    refresh(values)


def on_change(old: rx_settings.Settings, new: rx_settings.Settings) -> None:
    """Settings listener: pass the section on to C.* (the first time always, then only when the section changed)."""
    if _running is None or new.general != old.general:
        before, channel = C.GAME_PROFILES, C.UPDATE_CHANNEL
        apply(new.general)
        if channel != C.UPDATE_CHANNEL:
            rx_update.channel_changed()
        if before != C.GAME_PROFILES:          # otherwise the game's profile would stay (or wait) until another program comes to the front
            for i in range(len(S.states)):
                S.reload_profile(i)


def restart_needed(g: rx_settings.GeneralConfig) -> list[str]:
    """The options of ``g`` that need a restart and differ from the ones in use (empty before the first apply)."""
    if _running is None:
        return []
    now = to_cfg(g)
    return sorted(k for k in RESTART_KEYS if now[k] != _running[k])
