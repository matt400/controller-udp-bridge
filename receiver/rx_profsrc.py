"""Receiver: where a pad's profile comes from, and whether it already works (no Qt).

The pad tiles show one line per pad, "<profile> · <how it was chosen>" with a status dot, and a tooltip explains the choice. The
choice itself is rx_state.active_key (manual > the foreground game's profile > the pad profile); this module only describes
its result, so the window never re-implements the priority.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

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
    game: str = ""            # the program in the foreground (what the choice was made against), "" = none
    undone: bool = False      # the foreground game has a profile, but the user took its automatic switch back (rx_state.auto_off)
    auto: bool = True         # game profiles switch on by themselves (Settings -> General, game_profiles)


def resolve(active: str, override: str | None, alive: bool, described: bool, game: str | None,
            undone: bool = False, auto: bool = True) -> ProfileSource:
    """Describe the profile ``active`` (a profile key): a manual choice, a game profile or the pad profile.

    Args:
        active: the key in use ("<pad>" or "<pad>@<game.exe>").
        override: the manual choice of the pad, None = automatic.
        alive: the pad is connected.
        described: its sender has sent the version packet (the feedback parts of a profile can be applied).
        game: the foreground program, None when unknown.
        undone: the automatic switch to that program's profile was taken back.
        auto: game profiles switch on by themselves at all.
    """
    exe = S.profile_label(active) if "@" in active else ""
    kind = PINNED if override and override == active else GAME if exe else PAD
    state = (APPLIED if described else WAITING) if alive else OFFLINE
    return ProfileSource(kind=kind, exe=exe, state=state, game=game or "", undone=undone, auto=auto)


def source(slot: int) -> ProfileSource:
    """The source of the profile in use on a slot (reads the live state)."""
    return resolve(S.active[slot], S.override[slot], bool(S.alive[slot]), S.sender_info[slot] is not None, S.game,
                   bool(S.game) and S.game_key(S.profile_key(slot), S.game or "") in S.auto_off, C.GAME_PROFILES)


def name(src: ProfileSource) -> str:
    """The profile's display name: the program of a game profile, "domyślny" for the pad profile."""
    return src.exe or _("domyślny")


def how(src: ProfileSource) -> str:
    """The short reason shown after the name: "ręcznie", "auto" or "" for the plain pad profile."""
    return {PINNED: _("ręcznie"), GAME: _("auto"), PAD: ""}[src.kind]


def explain(src: ProfileSource) -> str:
    """The tooltip: the foreground program, the rule that chose the profile, the manual choice and what happens next."""
    lines = [_("Okno na wierzchu: {x}").format(x=src.game or _("brak"))]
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
