"""Receiver: what the window should tell the user after the foreground program changed (no Qt).

Two kinds of note, produced by the foreground watcher thread (rx_games) and picked up by the window's slow timer:
a pad switched to a game profile by itself (with an undo) and a game that has no profile yet on a connected pad (a one-click
offer to create it). The queue is a bounded deque, so the watcher never blocks and a window that is hidden for hours keeps
only the latest few notes; ``take`` drops the switches that are too old to be worth showing. An offer is made once per game,
so it waits for as long as it takes the user to come back to the window, and it follows its pad: by then the pad may be off
(an offline pad in some slot, rx_known) or in another slot.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, replace
from typing import Final

import rx_state as S
from rx_config import C

SWITCHED: Final = "switched"    # a pad took the profile of the program that came to the front
SUGGEST: Final = "suggest"      # a game without a profile came to the front
MAX_AGE_S: Final = 20.0         # a switch older than this is not shown any more (the user was away from the window)
QUEUE_MAX: Final = 8


@dataclass(frozen=True, slots=True)
class Note:
    """One thing to tell the user: what, which pad (-1 = none) and which program."""

    kind: str
    slot: int
    exe: str
    at: float
    pad: str = ""            # an offer: the profile key of the pad it is about (rx_state.profile_key)


_queue: deque[Note] = deque(maxlen=QUEUE_MAX)
_asked: set[str] = set()        # programs already offered a profile in this run: each is offered once


def reset() -> None:
    """Forget the queue and the programs already offered (tests)."""
    _queue.clear()
    _asked.clear()


def missing_slot(exe: str) -> int | None:
    """The first connected pad that has no profile for ``exe``, None when every connected pad has one (or none is connected)."""
    for i in range(len(S.alive)):
        if S.alive[i] and not S.store.has(S.game_key(S.profile_key(i), exe)):
            return i
    return None


def after_change(exe: str, changed: list[int], is_game: bool, now: float | None = None) -> None:
    """Queue the notes for a program change: one SWITCHED per pad that took a game profile, a SUGGEST for a game without one.

    Args:
        exe: the program that came to the front.
        changed: the slots whose profile changed (rx_state.set_game).
        is_game: whether ``exe`` counts as a game (rx_games.in_game).
        now: the time of the note (tests).
    """
    now = time.monotonic() if now is None else now
    if not C.GAME_PROFILES:
        return
    for i in changed:
        if S.alive[i] and "@" in S.active[i]:
            _queue.append(Note(SWITCHED, i, exe, now))
    if is_game and exe not in _asked and (slot := missing_slot(exe)) is not None:
        _asked.add(exe)
        _queue.append(Note(SUGGEST, slot, exe, now, S.profile_key(slot)))


def take(now: float | None = None) -> list[Note]:
    """Hand over the queued notes, oldest first, without the old switches and the offers that no longer apply (_current_offer)."""
    now = time.monotonic() if now is None else now
    out: list[Note] = []
    while _queue:
        n = _queue.popleft()
        if n.kind == SUGGEST:
            if (offer := _current_offer(n)) is not None:
                out.append(offer)
        elif now - n.at <= MAX_AGE_S:
            out.append(n)
    return out


def _current_offer(n: Note) -> Note | None:
    """The offer with the slot its pad has now; None when the profile was made meanwhile or no slot stands for that pad.

    Without the check the profile would be created for whatever the old slot holds now ("slotN" for an empty one), which the pad
    never uses. An offer lost that way may be made again when the game comes to the front.
    """
    slot = next((i for i in range(len(S.alive)) if S.profile_key(i) == n.pad), None)
    if slot is None:
        _asked.discard(n.exe)
        return None
    return None if S.store.has(S.game_key(n.pad, n.exe)) else replace(n, slot=slot)


def requeue(notes: list[Note]) -> None:
    """Put notes that could not be shown yet back at the front of the queue, in their order (the window shows one at a time)."""
    _queue.extendleft(reversed(notes))


def undo(slot: int, exe: str) -> None:
    """Take back an automatic switch: the profile of ``exe`` no longer switches on by itself on this pad in this run.

    The notice is read with the receiver's window in front, where the pad is already back on its own profile, so the undo has to
    hold when the game comes to the front again.
    """
    S.undo_auto(slot, exe)
