"""Receiver: what the window should tell the user after the foreground program changed (no Qt).

Two kinds of note, produced by the foreground watcher thread (rx_games) and picked up by the window's slow timer:
a pad switched to a game profile by itself (with an undo) and a game that has no profile yet on a connected pad (a one-click
offer to create it). The queue is a bounded deque, so the watcher never blocks and a window that is hidden for hours keeps
only the latest few notes; ``take`` drops the ones that are too old to be worth showing.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from typing import Final

import rx_state as S
from rx_config import C

SWITCHED: Final = "switched"    # a pad took the profile of the program that came to the front
SUGGEST: Final = "suggest"      # a game without a profile came to the front
MAX_AGE_S: Final = 20.0         # a note older than this is not shown any more (the user was away from the window)
QUEUE_MAX: Final = 8


@dataclass(frozen=True, slots=True)
class Note:
    """One thing to tell the user: what, which pad (-1 = none) and which program."""

    kind: str
    slot: int
    exe: str
    at: float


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
        _queue.append(Note(SUGGEST, slot, exe, now))


def take(now: float | None = None) -> list[Note]:
    """Hand over the queued notes, oldest first; the stale ones are dropped."""
    now = time.monotonic() if now is None else now
    out: list[Note] = []
    while _queue:
        n = _queue.popleft()
        if now - n.at <= MAX_AGE_S:
            out.append(n)
    return out


def requeue(notes: list[Note]) -> None:
    """Put notes that could not be shown yet back at the front of the queue, in their order (the window shows one at a time)."""
    _queue.extendleft(reversed(notes))


def undo(slot: int) -> bool:
    """Take back an automatic switch: the pad uses its own profile until the foreground program changes again."""
    return S.use_profile(slot, S.profile_key(slot))
