"""Receiver: the profile editing model for the window (no Qt): choosing a profile, changes of buttons / sticks / gyro, saving.

Changes take effect live (the window calls apply(save=False) after a short debounce), saving to remap.json is separate.
A profile is {"buttons", "sticks", "tuning", "gyro", "triggers", "feedback"} (+ "vpad" when set) - as in rx_buttons.normalize_profile.
"""
import copy
from collections.abc import Callable, Mapping
from functools import partial
from typing import Any

import rx_buttons as B
import rx_profiles as P
import rx_state as S
import rx_i18n
from rx_config import C
from rx_i18n import _
from rx_shape import FEEDBACK_LIMITS, GYRO_DEF, RUMBLE_DEF, STICK_DEF, TRIG_DEF, TRIG_FX_DEF, TRIG_PARAMS, Profile

SHORT = {"cross": "✕", "circle": "○", "triangle": "△", "square": "□", "l1": "L1", "r1": "R1", "share": "SHARE",
         "options": "OPT", "ps": "PS", "l3": "L3", "r3": "R3", "dpad_up": "↑", "dpad_down": "↓", "dpad_left": "←",
         "dpad_right": "→", "l2": "L2", "r2": "R2"}
STICK_NAME = {"left": "Lewa gałka", "right": "Prawa gałka", "none": "Wyłączona (środek)"}   # translated through _() in the window
STICK_OF = {"left_stick": "left", "right_stick": "right"}     # drawing part -> stick output
L3_OF = {"left_stick": "l3", "right_stick": "r3"}             # stick click
CLICK_OF = {"left": "l3", "right": "r3"}                      # physical stick -> its click
GYRO_MODES = {"off": "Wyłączone", "stick": "Prawa gałka (działa w każdej grze)", "mouse": "Mysz (strzelanki na PC, menu)"}
QUICK_VPAD = ("auto", "ds5", "x360")      # the quick virtual pad switch, in the order a button cycles it
QUICK_VPAD_NAMES = {"auto": "Auto", "ds5": "PlayStation", "x360": "Xbox"}   # translated through _() where shown
# The face buttons that stand for PlayStation and Xbox in the quick switch (symbol, colour), in the colours the real pads use.
# No manufacturer logos; "auto" has none.
QUICK_GLYPHS: dict[str, tuple[tuple[str, str], ...]] = {
    "ds5": (("✕", "#5b8def"), ("○", "#e8606d"), ("△", "#3fbf9a"), ("□", "#d880b8")),
    "x360": (("A", "#6bbf3a"), ("B", "#e0463f"), ("X", "#3a86e0"), ("Y", "#eeb421")),
}
NEW_GAME_HINT = "Wpisz nazwę pliku .exe gry, np. eldenring.exe"


def empty() -> Profile:
    """An empty profile."""
    return {"buttons": {}, "sticks": {}, "tuning": {}, "gyro": {}, "triggers": {}, "feedback": {}}


def profile_name(key: str) -> str:
    """Display name of a profile: the game label for a game profile, "Default" otherwise."""
    return S.profile_label(key) if B.is_game_key(key) else _("Domyślny")


def describe_trigger(name: str, e: Mapping[str, Any]) -> str:
    """A profile trigger effect entry ("l2" / "r2" / "rumble") -> its description in the change list."""
    if name == "rumble":
        if not e["on"]:
            return _("Wibracja z gry na spustach: wyłączona")
        return _("Wibracja z gry na spustach: siła {gain}%, {freq} Hz").format(gain=e["gain"], freq=e["freq"])
    b = SHORT[name]
    match e["mode"]:
        case "res":
            return _("Opór {b}: od {start}%, siła {force}/8").format(b=b, start=e["start"] * 10, force=e["force"])
        case "click":
            return _("Klik {b}: w {pos}%, siła {force}/8").format(b=b, pos=e["pos"] * 10, force=e["force"])
        case "vib":
            return _("Wibracja {b}: od {start}%, siła {amp}/8, {freq} Hz").format(
                b=b, start=e["start"] * 10, amp=e["amp"], freq=e["freq"])
    return _("Efekt {b}: wyłączony").format(b=b)


def level_text(level: int) -> str:
    """An intensity level 0-8 as the window shows it: "wył." for 0, else the pad's power in percent (12.5 % per level)."""
    if level <= 0:
        return _("wył.")
    pct = f"{level * 12.5:g}"
    return f"{pct.replace('.', ',') if rx_i18n.lang == 'pl' else pct} %"


def describe_feedback(name: str, value: int) -> str:
    """A feedback override of a profile -> its description in the change list."""
    match name:
        case "vib":
            return _("Intensywność wibracji: {v}").format(v=level_text(value))
        case "trig":
            return _("Intensywność efektów spustów: {v}").format(v=level_text(value))
        case "haptics":
            return _("Siła haptyki gry: {v}%").format(v=value)
    return _("Głośność głośnika pada: {v}%").format(v=value)


def _tuning_defaults(name: str) -> Mapping[str, Any]:
    """The default values a tuning entry is compared with: triggers and sticks differ."""
    return TRIG_DEF if name in B.TRIGGERS else STICK_DEF


class Editor:
    """The edited profile of one pad (slot). The window calls the methods and refreshes its widgets."""

    def __init__(self, slot: int = 0) -> None:
        """Start on the pad `slot` with its profile in use selected."""
        self.slot = slot
        self.base: str = ""         # key of the pad profile the state was loaded for (changes when the pad id arrives)
        self.key: str = ""
        self.prof, self.saved, self.in_file = empty(), empty(), False
        self._live_vpad: str | None = None      # the virtual pad kind of the live profile when last looked at (_follow_store)
        self._fx_mem: dict[str, dict[str, Any]] = {}   # last values of the trigger effect sliders (a mode change keeps them)
        self.select()

    # ---------- loading ----------
    def profiles(self) -> list[tuple[str, str, bool]]:
        """[(key, name, in use)] - the pad profile and the game profiles of this pad."""
        active = S.active[self.slot]
        return [(k, profile_name(k), k == active) for k in S.store.keys_for(S.profile_key(self.slot))]

    def select(self, key: str | None = None) -> None:
        """Load profile `key` (default: the one in use).

        The edited profile takes effect on the pad at once (preview and testing in a game).
        """
        s = self.slot
        self.base = S.profile_key(s)
        keys = S.store.keys_for(self.base)
        key = key if key in keys else S.active[s] if S.active[s] in keys else self.base
        self.key = key
        self.prof, self.saved, self.in_file = S.store.get(key), S.store.get_saved(key), S.store.in_file(key)
        self._live_vpad = self.vpad_kind()
        if key != S.active[s]:
            P.use(s, key)

    def set_slot(self, slot: int) -> None:
        """Switch to another pad slot and load its profile."""
        self.slot = slot
        self.select()

    def sync(self) -> bool:
        """Periodic refresh. -> True when the selected profile changed (e.g. the pad id arrived)."""
        if S.profile_key(self.slot) != self.base or self.key not in S.store.keys_for(self.base):
            self.select()
            return True
        return self._follow_store()

    def _follow_store(self) -> bool:
        """Take over what changed behind the window's back (the quick virtual pad switch). -> True when the edited profile changed.

        An unedited profile follows the saved one as a whole. Otherwise only the virtual pad kind of the live profile is taken
        over - unsaved edits stay, and the next apply() does not put the old kind back. The live one, as the saved one does not
        change when the shortcut takes back an unsaved kind or when its write fails.
        """
        clean, before = not self.modified(), self.saved
        self.saved, self.in_file = S.store.get_saved(self.key), S.store.in_file(self.key)
        known, self._live_vpad = self._live_vpad, S.store.get(self.key).get("vpad")
        if clean and self.saved not in (before, self.prof):     # our own save changes `saved` too: that is not external
            self.prof = copy.deepcopy(self.saved)
            return True
        if self._live_vpad in (known, self.vpad_kind()):
            return False
        self.set_vpad_kind(self._live_vpad)
        return True

    # ---------- changes ----------
    def target_of(self, src: str) -> str | None:
        """What input `src` is replaced with (an input name, or None = disabled)."""
        target: str | None = self.prof["buttons"].get(src, src)
        return target

    def set_button(self, src: str, dst: str | None) -> None:
        """Remap input `src` to `dst`; mapping an input to itself removes the entry."""
        if dst == src:
            self.prof["buttons"].pop(src, None)
        else:
            self.prof["buttons"][src] = dst

    def clear_button(self, src: str) -> None:
        """Remove the remap of button `src`."""
        self.prof["buttons"].pop(src, None)

    def stick(self, out: str) -> dict[str, Any]:
        """The stick output `out` with defaults filled in: {"src", "inv_x", "inv_y"}."""
        return {"src": out, "inv_x": False, "inv_y": False, **self.prof["sticks"].get(out, {})}

    def set_stick(self, out: str, **patch: Any) -> None:
        """Change fields of a stick output; an entry equal to the default is removed."""
        e = {**self.stick(out), **patch}
        if e == {"src": out, "inv_x": False, "inv_y": False}:
            self.prof["sticks"].pop(out, None)
        else:
            self.prof["sticks"][out] = e

    def _stick_targets(self) -> dict[str, str]:
        """Where each PHYSICAL stick goes (rx_buttons.stick_targets)."""
        return B.stick_targets(self.prof["sticks"])

    def stick_target(self, phys: str) -> str:
        """What the physical stick `phys` acts as: an output stick ("left" / "right") or "none" (it drives nothing)."""
        return self._stick_targets()[phys]

    def set_stick_target(self, phys: str, target: str) -> None:
        """Make the physical stick `phys` act as `target` ("left" / "right" / "none"), one way, like a button remap.

        Only this stick changes: pointed at the other stick it drives that output too (the other stick keeps working there,
        the one deflected further wins) and its own output stays centred; the other stick is not touched. Both pointed at
        each other is a swap. The stick's press (L3 / R3) is a setting of its own (``set_button``): moving a stick never touches it.
        Axis inversion stays with the output.
        """
        targets = self._stick_targets()
        targets[phys] = target
        for out in B.STICKS:
            feeding = [p for p in B.STICKS if targets[p] == out]
            self.set_stick(out, src="none" if not feeding else feeding[0] if len(feeding) == 1 else "both")

    def set_stick_click(self, phys: str, dst: str | None) -> None:
        """What the press of the physical stick `phys` acts as (L3 / R3): independent of where the stick's movement goes."""
        self.set_button(CLICK_OF[phys], dst)

    def tuning(self, name: str) -> dict[str, Any]:
        """The tuning of a stick or trigger with defaults filled in."""
        return {**_tuning_defaults(name), **self.prof["tuning"].get(name, {})}

    def set_tuning(self, name: str, **patch: Any) -> None:
        """Change fields of a tuning entry; an entry equal to the defaults is removed."""
        e = {**self.tuning(name), **patch}
        if e == _tuning_defaults(name):
            self.prof["tuning"].pop(name, None)
        else:
            self.prof["tuning"][name] = e

    def clear_tuning(self, name: str) -> None:
        """Remove the tuning entry."""
        self.prof["tuning"].pop(name, None)

    def is_game(self) -> bool:
        """Whether the edited profile is a game profile."""
        return B.is_game_key(self.key)

    def trigger_fx(self, name: str) -> dict[str, Any]:
        """A trigger effect of L2 / R2: {"mode", parameters of all modes} - the sliders remember the values of other modes.

        mode "inherit" = a game profile without an entry (as in the pad profile).
        """
        e = self.prof["triggers"].get(name)
        mode = e["mode"] if e else "inherit" if self.is_game() else "off"
        return {**self._fx_mem.get(name, TRIG_FX_DEF), **(e or {}), "mode": mode}

    def set_trigger_fx(self, name: str, **patch: Any) -> None:
        """Change a trigger effect.

        The values of the sliders are remembered, and an "inherit" / default-off entry is removed from the profile.
        """
        e = {**self.trigger_fx(name), **patch}
        self._fx_mem[name] = {k: v for k, v in e.items() if k != "mode"}
        mode = e["mode"]
        if mode == "inherit" or (mode == "off" and not self.is_game()):
            self.prof["triggers"].pop(name, None)     # pad profile: no entry = disabled
        else:
            self.prof["triggers"][name] = {"mode": mode, **{k: e[k] for k in TRIG_PARAMS[mode]}}

    def clear_trigger_fx(self, name: str) -> None:
        """Remove the trigger effect entry."""
        self.prof["triggers"].pop(name, None)

    def rumble_fx(self) -> dict[str, Any]:
        """Game rumble on the triggers: {"on": True / False / None, "gain", "freq"}.

        None = no entry: a game profile takes it from the pad profile, the pad profile from the main settings (Settings ->
        Haptics and speaker, rx_fbcfg). An explicit off is stored, so it wins over a main setting that is on.
        """
        e = self.prof["triggers"].get("rumble")
        on = e["on"] if e else None
        return {**self._fx_mem.get("rumble", RUMBLE_DEF), **(e or {}), "on": on}

    def set_rumble_fx(self, **patch: Any) -> None:
        """Change game rumble on the triggers; None removes the entry (inherited again)."""
        e = {**self.rumble_fx(), **patch}
        self._fx_mem["rumble"] = {k: v for k, v in e.items() if k != "on"}
        if e["on"] is None:
            self.prof["triggers"].pop("rumble", None)
        else:
            self.prof["triggers"]["rumble"] = {"on": bool(e["on"]), "gain": e["gain"], "freq": e["freq"]}

    def feedback(self, name: str) -> int | None:
        """A feedback override of the profile ("vib", "trig", "haptics", "speaker"), or None = inherited."""
        value: int | None = self.prof.setdefault("feedback", {}).get(name)
        return value

    def set_feedback(self, name: str, value: int | None) -> None:
        """Set a feedback override; None removes it (the pad profile / the main settings decide again)."""
        fb = self.prof.setdefault("feedback", {})
        if value is None:
            fb.pop(name, None)
        else:
            lo, hi = FEEDBACK_LIMITS[name]
            fb[name] = min(max(round(value), lo), hi)

    def vpad_kind(self) -> str | None:
        """The virtual pad kind this profile asks for (one of B.VPAD_KINDS), None = it follows the physical pad."""
        kind: str | None = self.prof.get("vpad")
        return kind

    def set_vpad_kind(self, kind: str | None) -> None:
        """Make the virtual pad this kind while the profile is in use (an Xbox 360 pad for games that read only XInput, say).

        None removes the entry (a game profile then takes the pad profile's); "auto" is "follow the physical pad" - in a pad
        profile that is the same as no entry, in a game profile it overrides a kind the pad profile fixes.
        """
        if kind == B.VPAD_AUTO and not self.is_game():
            kind = None
        if kind in (*B.VPAD_KINDS, B.VPAD_AUTO):
            self.prof["vpad"] = kind
        else:
            self.prof.pop("vpad", None)

    def quick_vpad(self) -> str:
        """The quick switch's state for this profile: "auto" (follows the pad), "ds5" (PlayStation) or "x360" (Xbox)."""
        kind = self.vpad_kind()
        return B.VPAD_X360 if kind == B.VPAD_X360 else "auto" if kind in (None, B.VPAD_AUTO) else "ds5"

    def gyro(self) -> dict[str, Any]:
        """The gyro settings with defaults filled in."""
        return {**GYRO_DEF, **self.prof["gyro"]}

    def set_gyro(self, **patch: Any) -> None:
        """Change gyro settings; settings equal to the defaults are stored as an empty dict."""
        e = {**self.gyro(), **patch}
        self.prof["gyro"] = {} if e == GYRO_DEF else e

    def clear_gyro(self) -> None:
        """Disable gyro."""
        self.prof["gyro"] = {}

    def reset_all(self) -> None:
        """Reset the whole edited profile to empty."""
        self.prof = empty()

    def revert(self) -> None:
        """Throw away the unsaved changes (go back to the saved profile)."""
        self.prof = copy.deepcopy(self.saved)

    def clear_stick(self, phys: str) -> None:
        """Undo the remap of the physical stick `phys`: it acts as itself again (its press is a separate setting and stays)."""
        self.set_stick_target(phys, phys)

    def clear_stick_inversion(self, out: str) -> None:
        """Remove the axis inversion of the output stick `out`."""
        self.set_stick(out, inv_x=False, inv_y=False)

    # ---------- state ----------
    def modified(self) -> bool:
        """Whether the edited profile differs from the saved one."""
        return B.normalize_profile(self.prof) != B.normalize_profile(self.saved)

    def status(self) -> tuple[str, str]:
        """-> ("ok" | "warn", text) for the status bar."""
        if self.modified():
            return "warn", _("● Zastosowano na żywo - jeszcze niezapisane")
        if B.is_game_key(self.key) and not self.in_file:
            return "warn", _("● Profil gry jeszcze niezapisany")
        return "ok", _("✓ Zgodny z zapisanym profilem")

    def info(self) -> str:
        """Description of the selected profile under the list."""
        if self.key == S.active[self.slot]:
            text = _("Używany teraz.")
        elif B.is_game_key(self.key) and not C.GAME_PROFILES:
            text = _("Używany tylko po wybraniu ręcznie (automatyczny wybór profilu gry jest wyłączony).")
        elif self.key in S.auto_off:
            text = _("Cofnięty: do restartu receivera nie włączy się sam.")
        elif B.is_game_key(self.key):
            text = _("Używany automatycznie, gdy aktywnym oknem jest {name}.").format(name=profile_name(self.key))
        else:
            text = _("Używany, gdy żaden profil gry nie pasuje do aktywnego okna.")
        return _("{text}  Aktywne okno: {game}.").format(text=text, game=S.game or "—")

    def changes(self) -> list[tuple[str, Callable[[], None]]]:
        """[(description, undo)] - the list of changes against the defaults; undo removes one entry."""
        labels = {k: _(v) for k, v in B.LABELS.items()}
        out: list[tuple[str, Callable[[], None]]] = []
        for src, dst in self.prof["buttons"].items():
            out.append((f"{labels[src]} → {_('wyłączony') if dst is None else labels[dst]}", partial(self.clear_button, src)))
        for phys, target in self._stick_targets().items():
            if target != phys:
                dst = _("wyłączona") if target == "none" else _(STICK_NAME[target])
                out.append((f"{_(STICK_NAME[phys])} → {dst}", partial(self.clear_stick, phys)))
        for name in B.STICKS:
            e = self.stick(name)
            if inv := ", ".join(t for t, on in ((_("odwróć X"), e["inv_x"]), (_("odwróć Y"), e["inv_y"])) if on):
                out.append((f"{_(STICK_NAME[name])}: {inv}", partial(self.clear_stick_inversion, name)))
        out += [(self._describe_tuning(name), partial(self.clear_tuning, name)) for name in self.prof["tuning"]]
        out += [(describe_trigger(name, e), partial(self.clear_trigger_fx, name))
                for name, e in self.prof["triggers"].items()]
        out += [(describe_feedback(name, v), partial(self.set_feedback, name, None))
                for name, v in self.prof.get("feedback", {}).items()]
        if (kind := self.vpad_kind()) is not None:
            name = B.VPAD_NAMES.get(kind, _("jak fizyczny pad"))
            out.append((_("Wirtualny pad: {kind}").format(kind=name), partial(self.set_vpad_kind, None)))
        g = self.gyro()
        if g["mode"] != "off":
            hold = _("zawsze") if g["hold"] == "always" else _("przytrzymaj {b}").format(b=labels[g["hold"]])
            mode = _("prawa gałka") if g["mode"] == "stick" else _("mysz")
            out.append((_("Gyro: {mode}, {hold}, czułość {sens}×").format(mode=mode, hold=hold, sens=f"{g['sens']:g}"),
                        self.clear_gyro))
        return out

    def change_counts(self) -> dict[str, int]:
        """The number of changes per editor section ("part": buttons, sticks, triggers; "rumble": feedback and the virtual pad; "gyro").

        The same entries as changes(), counted without building their texts (the window asks on every refresh).
        """
        game_rumble = int("rumble" in self.prof["triggers"])        # "Wibracja z gry na spustach": on the rumble page
        return {"part": (len(self.prof["buttons"]) + B.stick_changes(self.prof["sticks"]) + len(self.prof["tuning"])
                         + len(self.prof["triggers"]) - game_rumble),
                "rumble": len(self.prof.get("feedback", {})) + game_rumble + (self.vpad_kind() is not None),
                "gyro": int(self.gyro()["mode"] != "off")}

    def _describe_tuning(self, name: str) -> str:
        """Describe a tuning entry for the change list (only the non-default parts of a stick)."""
        t = self.tuning(name)
        if name in B.TRIGGERS:
            return _("Reakcja {b}: strefa martwa {dz}, pełne od {mx}").format(b=SHORT[name], dz=t["dz"], mx=t["max"])
        parts = [f"{label} {fmt}" for label, fmt, on in (
            (_("strefa martwa"), f"{round(t['dz'] * 100)}%", t["dz"]),
            (_("pełne od"), f"{round(t['outer'] * 100)}%", t["outer"] != 1),
            (_("krzywa"), f"{t['curve']:.2f}", t["curve"] != 1),
            (_("anty-strefa martwa"), f"{round(t['anti'] * 100)}%", t["anti"])) if on]
        return _("{stick} - reakcja: {parts}").format(stick=_(STICK_NAME[name]), parts=", ".join(parts))

    # ---------- saving and game profiles ----------
    def apply(self, save: bool = False) -> tuple[bool, str]:
        """Send the profile to the pad (save=True: also to remap.json). -> (ok, message)."""
        self._follow_store()            # the quick switch may have come after the last sync()
        ok, msg = P.apply(self.slot, self.key, self.prof, save)
        self._live_vpad = self.vpad_kind()
        if ok and save:
            self.prof = S.store.get(self.key)
        self.saved, self.in_file = S.store.get_saved(self.key), S.store.in_file(self.key)
        return ok, msg

    def new_game(self, text: str, copy_current: bool = True) -> tuple[bool, str]:
        """Create a game profile (in memory only, to be saved) and select it; an existing one is only selected. -> (ok, message)."""
        key = P.game_key(self.slot, text)
        if key is None:
            return False, _(NEW_GAME_HINT)
        exists = key in S.store.keys_for(self.base)
        if not exists:
            P.apply(self.slot, key, copy.deepcopy(self.prof) if copy_current else empty(), save=False)
        self.select(key)
        if exists:
            return True, _("Profil dla {exe} już istnieje - otwarty do edycji").format(exe=key.split("@", 1)[1])
        return True, _("Utworzono profil dla {exe} - zapisz go, żeby go zachować").format(exe=key.split("@", 1)[1])

    def delete_current(self) -> tuple[bool, str]:
        """Delete the selected game profile. -> (ok, message)."""
        ok, msg = P.delete(self.slot, self.key)
        if ok:
            self.select()
        return ok, _("Profil usunięty") if ok else msg
