"""Receiver window: pad calibration started from the Console layout - the drift measurement and the gyroscope calibration.

The PC layout does both in the Test view (progress bars, a result block with Apply). The Console layout has no such block, so a
run here is a full-screen card (``rx_qt_cpair.PairCard``) with the instruction and a progress bar, and the result is applied at
once: a drift measurement saves the proposed dead zones (not after one in which a stick moved), the gyro calibration is stored by
the sender. No Qt in this module: ``CalFlow`` is a small state machine, polled by the shell's 33 ms tick; it returns the
``Screen`` to draw while a run is on and ``(text, level)`` once, when it ends. The run is cancelled by a button (circle) or Escape,
and when the pad disconnects.
"""
from __future__ import annotations

import time
from typing import Final

import rx_drift as D
import rx_profiles as P
import rx_state as S
from proto import CAL_FEW, CAL_MOVED, CAL_OK, CAL_RUNNING, CAL_STATUS, CALF_STORED
from rx_i18n import _
from rx_qt_cpair import Screen

GYRO_S: Final = 3                 # the gyro calibration time asked of the sender [s]
GYRO_WAIT_S: Final = 3.0          # on top of that: how long the sender's answer is awaited
LATE_S: Final = 0.3               # the repeats of an answer come within this time after it
DRIFT, GYRO = "drift", "gyro"


def pct(v: float) -> str:
    """A fraction 0..1 -> "6%"."""
    return f"{v * 100:.0f}%"


class CalFlow:
    """One calibration at a time: ``start`` it, then ``poll`` until it ends."""

    def __init__(self) -> None:
        """Nothing running."""
        self.kind = ""
        self.slot = 0
        self.t0 = 0.0
        self.run: D.DriftRun | None = None
        self.measured: dict[str, dict[str, float]] = {}     # pad key -> the last measured drift (also from the Test view)
        self.dropped: dict[str, float] = {}                 # pad key -> when the cancelled gyro run that may still answer began

    def active(self) -> bool:
        """Whether a calibration is running (the card is shown)."""
        return bool(self.kind)

    def start(self, kind: str, slot: int, now: float | None = None) -> str:
        """Begin a ``DRIFT`` or ``GYRO`` calibration of a pad; returns "" or why it cannot start (a message for the footer)."""
        if self.kind:
            return ""
        if not S.alive[slot]:
            return _("Pad nie jest połączony.")
        if not P.sender_calib(slot) and kind == GYRO:
            return _("Nadajnik jeszcze nie opisał tego pada - spróbuj za chwilę.")
        now = time.monotonic() if now is None else now
        if kind == DRIFT:
            self.run = D.DriftRun(slot, now, P.raw_sticks if P.sender_calib(slot) else None)
        elif self._unanswered(slot, now):
            return _("Nadajnik kończy poprzednią kalibrację - spróbuj za chwilę.")
        elif not P.calibrate_gyro(slot, GYRO_S):
            return _("Nadajnik jeszcze nie opisał tego pada - spróbuj za chwilę.")
        self.kind, self.slot, self.t0 = kind, slot, now
        return ""

    def _unanswered(self, slot: int, now: float) -> bool:
        """Whether the sender may still answer a cancelled gyro run of this pad: a new run would take that answer for its own."""
        key = S.profile_key(slot)
        if (t0 := self.dropped.get(key)) is None:
            return False
        end = t0 + GYRO_S + GYRO_WAIT_S
        if self._answered(slot, t0) and (r := S.gyro_cal[slot]) is not None:
            end = r[5] + LATE_S
        if now <= end:
            return True
        del self.dropped[key]
        return False

    @staticmethod
    def _answered(slot: int, since: float) -> bool:
        """Whether a calibration result (not a progress or status report) of the pad came at or after ``since``."""
        r = S.gyro_cal[slot]
        return r is not None and r[5] >= since and r[0] not in (CAL_RUNNING, CAL_STATUS)

    def cancel(self) -> None:
        """Abort the run (no result); the protocol cannot stop a gyro calibration, so the sender may still finish and store it."""
        if self.kind == GYRO:
            self.dropped[S.profile_key(self.slot)] = self.t0
        if self.run is not None:
            self.run.cancel()
        self.kind, self.run = "", None

    def poll(self, now: float) -> tuple[Screen | None, tuple[str, str] | None]:
        """(the card to draw while running, the outcome ``(text, level)`` on the poll in which the run ended)."""
        if not self.kind:
            return None, None
        if not S.alive[self.slot]:
            self.cancel()
            return None, (_("Pad się rozłączył - kalibracja przerwana."), "bad")
        return self._drift(now) if self.kind == DRIFT else self._gyro(now)

    def _drift(self, now: float) -> tuple[Screen | None, tuple[str, str] | None]:
        """Follow the drift measurement; apply its result when it ends."""
        run = self.run
        if run is None:
            self.kind = ""
            return None, None
        res = run.tick(now)
        if res is None and run.phase != "done":
            return Screen(_("Dryf gałek"), _("Puść obie gałki i nie dotykaj pada przez chwilę."), "", (), run.progress(now)), None
        self.kind, self.run = "", None
        return None, self._drift_outcome(res)

    def _drift_outcome(self, res: D.DriftResult | None) -> tuple[str, str]:
        """Apply a finished measurement (unless a stick moved) and describe it."""
        if res is None:
            return _("Brak próbek - pad niepodłączony?"), "bad"
        if res.moved:
            return _("Gałka się ruszała - puść obie gałki i zmierz jeszcze raz."), "bad"
        self.measured[S.profile_key(self.slot)] = {n: res.stick(n).peak for n in ("left", "right")}
        vals = {n: res.stick(n).dz for n in ("left", "right")}
        ok, msg = P.set_drift(self.slot, vals)
        if not ok:
            return msg, "bad"
        return "✓ " + _("Zastosowano: L {l}, R {r}").format(l=pct(vals["left"]), r=pct(vals["right"])), "ok"

    def _gyro(self, now: float) -> tuple[Screen | None, tuple[str, str] | None]:
        """Follow the gyro calibration: a progress bar, then the sender's answer (or its absence)."""
        r = S.gyro_cal[self.slot]
        done = self._answered(self.slot, self.t0)
        if not done and now - self.t0 <= GYRO_S + GYRO_WAIT_S:
            return Screen(_("Żyroskop"), _("Połóż pad nieruchomo na płaskiej powierzchni."), "", (),
                          min(1.0, (now - self.t0) / GYRO_S)), None
        self.kind = ""
        if not done or r is None:
            return None, (_("Brak odpowiedzi nadajnika."), "bad")
        saved = bool(r[1] & CALF_STORED)
        ok = "✓ " + (_("Skalibrowano i zapisano w nadajniku.") if saved else
                     _("Skalibrowano (pad bez MAC - bez zapisu, do restartu nadajnika)."))
        return None, {CAL_OK: (ok, "ok"),
                      CAL_MOVED: (_("Pad się ruszał - połóż go nieruchomo i spróbuj jeszcze raz."), "bad"),
                      CAL_FEW: (_("Brak danych z czujnika ruchu pada."), "bad")}.get(r[0], (_("Kalibracja nie powiodła się."), "bad"))
