"""Receiver: where a pad's profile comes from, and whether it already works (no Qt).

The pad tiles show one line per pad, "<profile> · <how it was chosen>" with a status dot, and a tooltip explains the choice. The
choice itself is rx_state.active_key (manual > the foreground game's profile > the pad profile); this module only describes
its result, so the window never re-implements the priority.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import rx_games
import rx_state as S
from rx_config import C
from rx_i18n import _

PINNED: Final = "pinned"      # chosen by hand (editor, PS + d-pad) - until the foreground program changes
GAME: Final = "game"          # the foreground program's own profile
PAD: Final = "pad"            # the pad's profile (nothing more specific applies)

APPLIED: Final = "applied"    # the pad is connected and its sender has described itself: remap and feedback both reach it
WAITING: Final = "waiting"    # connected, but the sender has not answered yet: the remap works, trigger / lightbar parts wait
OFFLINE: Final = "offline"    # the pad is not connected (its profile can still be edited)


@dataclass(frozen=True, slots=True)
class ProfileSource:
    """The profile in use on one pad: how it was chosen, its name and the state of the pad."""

    kind: str = PAD
    exe: str = ""             # the game's program for a game profile, "" otherwise
    state: str = OFFLINE
    game: str = ""            # the program in the foreground, "" = none
    undone: bool = False      # the game has a profile, but the user took its automatic switch back (rx_state.auto_off)
    auto: bool = True         # game profiles switch on by themselves (Settings -> General, game_profiles)
    played: str = ""          # the game the profile is chosen for: in front, or behind the receiver's window; "" = no game


def resolve(active: str, override: str | None, alive: bool, described: bool, game: str | None,
            undone: bool = False, auto: bool = True, played: str = "") -> ProfileSource:
    """Describe the profile ``active`` (a profile key): a manual choice, a game profile or the pad profile.

    Args:
        active: the key in use ("<pad>" or "<pad>@<game.exe>").
        override: the manual choice of the pad, None = automatic.
        alive: the pad is connected.
        described: its sender has sent the version packet (the feedback parts of a profile can be applied).
        game: the foreground program, None when unknown.
        undone: the automatic switch to that program's profile was taken back.
        auto: game profiles switch on by themselves at all.
        played: the game the choice was made for, "" when no game runs.
    """
    exe = S.profile_label(active) if "@" in active else ""
    kind = PINNED if override and override == active else GAME if exe else PAD
    state = (APPLIED if described else WAITING) if alive else OFFLINE
    return ProfileSource(kind=kind, exe=exe, state=state, game=game or "", undone=undone, auto=auto, played=played)


def source(slot: int) -> ProfileSource:
    """The source of the profile in use on a slot (reads the live state)."""
    exe = S.profile_game or ""
    key = S.game_key(S.profile_key(slot), exe)
    played = exe if exe and (rx_games.in_game(exe) or S.store.has(key)) else ""      # a program with a profile counts as a game
    return resolve(S.active[slot], S.override[slot], bool(S.alive[slot]), S.sender_info[slot] is not None, S.game,
                   bool(exe) and key in S.auto_off, C.GAME_PROFILES, played)


def name(src: ProfileSource) -> str:
    """The profile's display name: the program of a game profile, "domyślny" for the pad profile."""
    return src.exe or _("domyślny")


def how(src: ProfileSource) -> str:
    """The short reason shown after the name: "ręcznie", "auto" or "" for the plain pad profile."""
    return {PINNED: _("ręcznie"), GAME: _("auto"), PAD: ""}[src.kind]


def explain(src: ProfileSource) -> str:
    """The tooltip: the foreground program, the rule that chose the profile, the manual choice and what happens next."""
    lines = [_("Okno na wierzchu: {x}").format(x=src.game or _("brak"))]
    if src.played and src.played != src.game:
        lines.append(_("Gra w tle: {x} (jej profil zostaje, gdy patrzysz na to okno)").format(x=src.played))
    if src.kind == PINNED:
        lines.append(_("Wybrany ręcznie: {x}").format(x=name(src)))
        lines.append(_("Do zmiany okna: potem wraca wybór automatyczny"))
    elif src.kind == GAME:
        lines.append(_("Reguła: profil gry {x}").format(x=src.exe))
        lines.append(_("Gdy na wierzchu będzie inne okno: profil domyślny pada"))
    elif not src.auto:
        lines.append(_("Reguła: automatyczny wybór profilu gry jest wyłączony, profil domyślny pada"))
    elif src.undone:
        lines.append(_("Reguła: profil tej gry cofnięty do restartu receivera, profil domyślny pada"))
    else:
        lines.append(_("Reguła: brak profilu dla tego okna, profil domyślny pada"))
    if src.state == OFFLINE:
        lines.append(_("Pad niepodłączony: profil zadziała po połączeniu"))
    elif src.state == WAITING:
        lines.append(_("Czekam na nadajnik: remap działa, efekty spustów i lightbar dojdą po jego odpowiedzi"))
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class NowLine:
    """The line above the profile list: which game runs and which profile it gets."""

    text: str
    level: str                # ok = the game has its own profile in use, warn = it does not, dim = no game or no pad
    offer: str = ""           # a game without a profile: its program, for the "create" button


def now_line(src: ProfileSource, has_profile: bool) -> NowLine:
    """Say in one line which game runs and which profile the pad uses for it (``has_profile``: the game has its own on this pad)."""
    if not src.played:
        text = _("Brak gry") + " · " + _("działa profil: {x}").format(x=name(src)) + (f" ({how(src)})" if how(src) else "")
        return NowLine(text, "dim")
    if src.exe == src.played:
        text, level = _("profil tej gry działa ({x})").format(x=how(src)), "ok"
    elif src.kind == PINNED:
        text, level = _("działa profil: {x}").format(x=name(src)) + f" ({how(src)})", "warn"
    elif not has_profile:
        text, level = _("ta gra nie ma profilu, działa domyślny"), "warn"
    elif src.undone and src.auto:
        text, level = _("profil tej gry cofnięty, działa domyślny"), "warn"
    else:
        text, level = _("automatyczne profile gier wyłączone, działa domyślny"), "warn"
    if src.state == OFFLINE:
        text, level = text + " · " + _("pad niepodłączony"), "dim"
    return NowLine(f"{src.played} · {text}", level, "" if has_profile else src.played)
