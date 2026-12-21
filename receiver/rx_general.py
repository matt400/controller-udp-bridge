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
from rx_config import DEFAULTS, C, refresh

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


def from_cfg(cfg: dict[str, Any]) -> rx_settings.GeneralConfig:
    """The section from the merged toml / command line values; a value the window could not hold (out of its range) is skipped.

    The receiver does not refuse to start over such a value (rx_config clamps what it needs to), so it only stays out of the window
    and settings.json takes the built-in default there.
    """
    values: dict[str, Any] = {}
    for name in names():
        try:
            values[name] = rx_settings.GeneralConfig.V[name](cfg[name])
        except (ValueError, TypeError, KeyError) as e:
            print(f"Settings: {name} = {cfg.get(name)!r} from the configuration is outside what the window allows ({e}) - "
                  f"the window shows the default {DEFAULTS[name]!r}")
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
        before = C.GAME_PROFILES
        apply(new.general)
        if before != C.GAME_PROFILES:          # otherwise the game's profile would stay (or wait) until another program comes to the front
            for i in range(len(S.states)):
                S.reload_profile(i)


def restart_needed(g: rx_settings.GeneralConfig) -> list[str]:
    """The options of ``g`` that need a restart and differ from the ones in use (empty before the first apply)."""
    if _running is None:
        return []
    now = to_cfg(g)
    return sorted(k for k in RESTART_KEYS if now[k] != _running[k])
