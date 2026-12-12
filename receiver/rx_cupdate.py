"""Receiver: what the Console layout's update card shows - the stages of an update and the state of one run (no Qt).

``UpdateFlow`` (rx_qt_update) keeps one ``UpdateView`` up to date while an update runs; the shell only reads it and paints
(``rx_qt_cupdate``). The stages follow the percents ``rx_update.update`` reports: a stage is "running" from the moment the previous
one reported until it reports itself, so 5 % = pulling, 60 % = backing the settings up, 75 % = libraries, 90 % = the receiver is
done and the sender is pulling, 100 % = restarting.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import rx_update
from rx_i18n import _

PULL, BACKUP, LIBS, SENDER, RESTART = range(5)
STAGE_COUNT: Final = 5
DONE_PCT: Final = 100


def stage_names() -> tuple[str, ...]:
    """The stage captions, in stage order (translated at call time)."""
    return (_("Pobieranie zmian (git pull)"), _("Kopia ustawień"), _("Biblioteki (pip)"), _("Nadajnik"), _("Restart receivera"))


def stage_of(pct: int) -> int:
    """The stage that is running at a reported percent."""
    if pct < rx_update.PCT_PULLED:
        return PULL
    if pct < rx_update.PCT_BACKED_UP:
        return BACKUP
    if pct < rx_update.PCT_INSTALLED:
        return LIBS
    return SENDER if pct < DONE_PCT else RESTART


@dataclass(slots=True)
class UpdateView:
    """One update run as the card shows it."""

    active: bool = False        # the card is up (a run is going, or its outcome waits to be closed)
    pct: int = 0
    left: int | None = None     # seconds left of the wait for the sender (None = not waiting)
    old: str = ""               # the versions, known when the receiver's part is done
    new: str = ""
    text: str = ""              # the outcome (or the reason it failed)
    ended: bool = False         # the run is over: the card only waits for "Zamknij" (or the restart)
    failed: bool = False
    restarting: bool = False    # new code is in: the receiver restarts by itself, the card stays until it does

    @property
    def stage(self) -> int:
        """The stage that is running now."""
        return stage_of(self.pct)

    @property
    def can_cancel(self) -> bool:
        """Only the wait for the sender can be stopped: git and pip cannot be interrupted without leaving the code half done."""
        return self.active and not self.ended and self.left is not None

    def begin(self) -> None:
        """A new run."""
        self.active, self.pct, self.left, self.old, self.new, self.text = True, 0, None, "", "", ""
        self.ended = self.failed = self.restarting = False

    def finish(self, text: str, ok: bool, changed: bool, old: str = "", new: str = "") -> None:
        """The run is over."""
        self.ended, self.failed, self.restarting = True, not ok, ok and changed
        self.text, self.left = text, None
        if old or new:
            self.old, self.new = old, new
