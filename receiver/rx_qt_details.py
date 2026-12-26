"""Receiver window: the Details view - everything the receiver knows about one pad on one screen.

It is the fourth view of the pad stage (Result / Physical / Test / Details) and shows the pad's identity (type, Bluetooth address,
firmware, battery), what the receiver makes of it (virtual pad, profile, touchpad, rumble) and how well it works: the pad -> game
latency as a number, a chart of the last minute and its split into the segments of the signal path. Nothing here is edited; the
actions are the two of the old pad card (a rumble test, switching the pad off).

One page per slot, all of them in one stack; the window refreshes the shown page on its slow timer.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

import rx_bt as BT
import rx_diag
import rx_feedback as F
import rx_known as known
import rx_latency
import rx_master
import rx_profiles as P
import rx_profsrc
import rx_qt_padart as art
import rx_selftest
import rx_state as S
import rx_status as ST
import rx_vpad
from proto import STATE_CHARGING
from rx_i18n import _
from rx_qt_diag import Pills, Tile, age_text
from rx_qt_pad import drawing_kind
from rx_qt_style import SEGMENT, px, set_prop
from rx_qt_widgets import ConfirmButton, SegmentBar, icon_button, label, plain_tip

LATENCY = rx_diag.Norm(ST.LAT_WARN_MS, ST.LAT_BAD_MS)       # the pad -> game latency graded like the card's number
PICTURE = (46, 32)                                          # the pad's picture in the header [px at scale 1]
PILLS_W = 240                                               # the connection pills beside it [px at scale 1]
KEEPALIVE_S = BT.KEEPALIVE_S
FACT_SLOTS = 14
SEGMENTS = (("bt", "Bluetooth (ponad minimum)"), ("phone", "Nadajnik (jądro → wysłanie)"), ("net", "Sieć"),
            ("pc", "PC (odbiór → wirtualny pad)"))      # the segments of rx_status.latency_parts: key, caption (translated where shown)


def _na() -> str:
    """A value that does not apply or is not reported; the fact's tooltip says why."""
    return _("b/d")


@dataclass(frozen=True, slots=True)
class Fact:
    """One line of the information card: the caption, the value, the level that colours it and the tooltip."""

    caption: str
    value: str
    level: str = ""
    tip: str = ""


def _card(title: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    """A rounded card with a heading row (the caller may add widgets on its right) and a body layout."""
    box = QFrame()
    box.setObjectName("group")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(px(14), px(12), px(14), px(14))
    lay.setSpacing(px(10))
    head = QHBoxLayout()
    head.setSpacing(px(8))
    head.addWidget(label(title, "h2"))
    head.addStretch(1)
    lay.addLayout(head)
    return box, lay, head


class FactGrid(QWidget):
    """Captions and values in two columns of pairs; the labels are made once and only change their text."""

    def __init__(self, slots: int) -> None:
        """``slots`` pairs, filled column by column (the first half left, the rest right)."""
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(px(14))
        self.grid.setVerticalSpacing(px(9))
        self.grid.setColumnStretch(1, 1)
        self.grid.setColumnStretch(4, 1)
        self.grid.setColumnMinimumWidth(2, px(10))
        half = (slots + 1) // 2
        self.captions: list[QLabel] = []
        self.values: list[QLabel] = []
        for n in range(slots):
            col, row = (0, n) if n < half else (3, n - half)
            cap, val = label("", "dim"), label("", "val", wrap=True)
            cap.setAlignment(Qt.AlignmentFlag.AlignTop)
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.grid.addWidget(cap, row, col, Qt.AlignmentFlag.AlignTop)
            self.grid.addWidget(val, row, col + 1)
            self.captions.append(cap)
            self.values.append(val)
        self._sig: tuple[Fact, ...] = ()

    def show_facts(self, facts: list[Fact]) -> None:
        """New content; the labels are touched only when something changed."""
        sig = tuple(facts)
        if sig == self._sig:
            return
        self._sig = sig
        for n, (cap, val) in enumerate(zip(self.captions, self.values, strict=True)):
            fact = facts[n] if n < len(facts) else None
            cap.setVisible(fact is not None)
            val.setVisible(fact is not None)
            if fact is None:
                continue
            cap.setText(fact.caption)
            val.setText(fact.value)
            for w in (cap, val):
                w.setToolTip(plain_tip(fact.tip))
            set_prop(val, "level", fact.level)


class DetailsPage(QWidget):
    """The details of one pad slot: header, facts, latency."""

    def __init__(self, slot: int) -> None:
        """Build the three cards of slot ``slot``."""
        super().__init__()
        self.slot = slot
        self._kind = ""
        self._keep = 0.0                                     # when the sender was last asked for the radio readings
        self._parts: tuple[tuple[str, float], ...] | None = None      # None: not drawn yet (no measurement hides the legend)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, px(4), 0)
        lay.setSpacing(px(12))
        lay.addWidget(self._header())
        lay.addWidget(self._facts())
        lay.addWidget(self._latency())
        lay.addStretch(1)

    def _header(self) -> QFrame:
        """The pad's picture, its name and address, how long it has been connected, the rumble test and the power-off button."""
        box, lay, head = _card("")
        self.picture = QLabel()
        self.name = label("", "name")
        self.mac = label("", "small")
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.name)
        names.addWidget(self.mac)
        head.insertWidget(0, self.picture)
        head.insertLayout(1, names)
        self.pills = Pills(right=True)
        self.pills.setFixedWidth(px(PILLS_W))
        self.rumble = icon_button("rumble", _("Test wibracji") + " - "
                                  + _("Krótka wibracja i mignięcie lightbara - sprawdza, czy wibracja dochodzi do pada"), 18)
        self.rumble.clicked.connect(lambda: F.pulse(self.slot, "test", force=True))
        self.off = ConfirmButton(_("Wyłącz"), _("Wyłączyć?"), iconic="power",
                                 tip=_("Wyłącz") + " - " + _("Rozłącza pada przez Bluetooth - pad się wyłącza"))
        self.off.confirmed.connect(lambda: P.power_off(self.slot))
        head.addWidget(self.pills)
        head.addWidget(self.rumble)
        head.addWidget(self.off)
        self.offline = label("", "dim")              # the pad is not connected: the facts below are what was last known
        lay.addWidget(self.offline)
        return box

    def _facts(self) -> QFrame:
        """The information card."""
        box, lay, _head = _card(_("Informacje o padzie"))
        self.grid = FactGrid(FACT_SLOTS)
        lay.addWidget(self.grid)
        return box

    def _latency(self) -> QFrame:
        """The latency card: the chart of the last minute, the split into segments, the button -> game line."""
        box, lay, _head = _card(_("Opóźnienie pad → gra"))
        d = rx_diag.pads[self.slot]
        self.tile = Tile(_("Pad → gra (średnia z ostatnich sekund)"), d.lat, "ms", 3.0,
                         _("Czas od odebrania raportu pada przez nadajnik do oddania go wirtualnemu padowi, średnia z ostatnich "
                           "5 sekund; linia pokazuje ostatnią minutę. Stała część radia Bluetooth (~1–2 ms) jest niemierzalna."),
                         digits=1, norm=LATENCY)
        lay.addWidget(self.tile)
        self.bar = SegmentBar(px(8))
        lay.addWidget(self.bar)
        self.legend = QGridLayout()
        self.legend.setHorizontalSpacing(px(16))
        self.legend.setVerticalSpacing(px(6))
        self.legend.setColumnStretch(1, 1)
        self.legend_rows: dict[str, tuple[QLabel, QLabel, QLabel]] = {}
        for n, (key, text) in enumerate(SEGMENTS):
            dot, name, value = label("■"), label(_(text), "dim"), label("", "val")
            dot.setStyleSheet(f"color: {SEGMENT[key]};")
            self.legend.addWidget(dot, n, 0)
            self.legend.addWidget(name, n, 1)
            self.legend.addWidget(value, n, 2, Qt.AlignmentFlag.AlignRight)
            self.legend_rows[key] = (dot, name, value)
        lay.addLayout(self.legend)
        self.buttons = label("", "dim", wrap=True)
        lay.addWidget(self.buttons)
        return box

    # ---------- refresh ----------

    def refresh(self, now: float) -> None:
        """Update everything from the live state (the window's slow timer, only while this page is shown)."""
        self._head(now)
        self.grid.show_facts(self._facts_list(now))
        self._latency_now()

    def _head(self, now: float) -> None:
        """The picture (drawn again only when the kind or the scale changes), the name, the address, the connection pills."""
        i = self.slot
        kind = drawing_kind(i)
        if kind != self._kind:
            self._kind = kind
            w, h = px(PICTURE[0]), px(PICTURE[1])
            img: QImage = art.static_layer(kind, w * 2, h * 2)
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(2)
            self.picture.setPixmap(pm)
        self.name.setText(_("Pad {n}").format(n=i + 1) + "  ·  " + art.MODELS[kind].title)
        pid = known.identity(i)
        self.mac.setText(pid.upper() if pid else "")
        self.mac.setVisible(bool(pid))
        alive = bool(S.alive[i])
        since = S.connected_at[i]
        d = rx_diag.pads[i]
        pairs = [(_("połączony"), age_text(now - since))] if alive and since is not None else []
        if alive and d.connects > 1:
            pairs.append((_("ponownie"), str(d.connects - 1)))
        self.pills.set_pairs(pairs)
        self.rumble.setEnabled(alive)
        self.off.setEnabled(alive)
        self.offline.setText("" if alive else _("Pad nie jest teraz połączony - poniżej to, co o nim wiadomo."))
        self.offline.setVisible(not alive)

    def _facts_list(self, now: float) -> list[Fact]:
        """The lines of the information card, in the order they are read: the pad, how it is used, the link."""
        i = self.slot
        alive = bool(S.alive[i])
        kind = drawing_kind(i)
        pid = known.identity(i)                      # also of an offline pad shown in the slot
        d = rx_diag.pads[i]
        facts = [
            Fact(_("Typ pada"), art.MODELS[kind].title),
            Fact(_("Adres Bluetooth"), pid.upper() if pid else _na(), tip="" if pid else _("Pad nie przysłał jeszcze swojego adresu.")),
            Fact(_("Firmware"), *self._firmware(i, pid)),
            Fact(_("Bateria"), *self._battery(i)),
            Fact(_("Rola"), _("pad master") if rx_master.is_master(i) else _("zwykły pad"),
                 tip=_("Funkcje zastrzeżone w Ustawienia → Master działają tylko na padzie master.")),
            Fact(_("Wirtualny pad"), *self._virtual(i, alive)),
            Fact(_("Profil"), *self._profile(i)),
            Fact(_("Touchpad"), _("mysz") if S.mouse_mode[i] else _("dotyk w grze")),
            Fact(_("Wibracje"), *self._rumble(i)),
            Fact(_("Spusty adaptacyjne"), *self._triggers(i)),
            Fact(_("Nadajnik"), *self._sender(i)),
            Fact(_("Raport pada"), self._number(d.hz.last(), "Hz"),
                 tip=_("Ile raportów na sekundę nadajnik dostaje od pada przez Bluetooth.") + self._why(d.hz.last(), alive)),
            Fact(_("Sygnał Bluetooth"), self._number(d.rssi.last(), "dBm"), rx_diag.RSSI.level(d.rssi.last()),
                 self._why(d.rssi.last(), alive).strip()),
            Fact(_("Jakość łącza"), self._number(d.quality.last(), "%"), rx_diag.QUALITY.level(d.quality.last()),
                 self._why(d.quality.last(), alive).strip()),
        ]
        if alive and BT.supported(now) and now - self._keep >= KEEPALIVE_S:
            self._keep = now                                   # the radio readings come only while someone asks for them
            BT.keepalive()
        return facts

    @staticmethod
    def _number(v: float | None, unit: str) -> str:
        """A reading with its unit, "n/a" for none."""
        return _na() if v is None else f"{v:.0f} {unit}"

    @staticmethod
    def _why(v: float | None, alive: bool) -> str:
        """The tooltip line explaining a missing reading, "" when there is one."""
        if v is not None:
            return ""
        return "\n" + (_("Nadajnik nie raportuje teraz tej wartości.") if alive else _("Pad nie jest połączony."))

    @staticmethod
    def _firmware(i: int, pid: str | None) -> tuple[str, str, str]:
        """The firmware version the pad reported on connecting (else the last self-test's) -> (value, level, tooltip)."""
        if S.pad_fw[i]:
            return f"0x{S.pad_fw[i]:04x}", "", _("Odczytane z pada przy połączeniu.")
        fw = rx_selftest.known_firmware.get(pid or "")
        if fw:
            return fw, "", _("Odczytane podczas ostatniego samotestu pada.")
        return _na(), "", _("Nadajnik nie odczytał wersji firmware tego pada (to nie DualSense albo brak dostępu do hidraw).")

    @staticmethod
    def _battery(i: int) -> tuple[str, str, str]:
        """The battery level and whether it charges -> (value, level, tooltip)."""
        pct, flags = S.batt_info[i]
        if pct > ST.PCT_MAX:
            return _na(), "", _("Pad nie zgłosił poziomu baterii.")
        charging = bool(flags & STATE_CHARGING)
        text = f"{pct} %" + (" · " + _("ładuje się") if charging else "")
        return text, ST.battery_level(pct, charging, ST.low_pct()), ST.battery_tip(i, pct, flags)

    @staticmethod
    def _virtual(i: int, alive: bool) -> tuple[str, str, str]:
        """The virtual pad the game sees -> (value, level, tooltip)."""
        kind = rx_vpad.kinds[i] if i < len(rx_vpad.kinds) else None
        if alive and S.plugged[i] and kind:
            return rx_vpad.LABELS[kind], "", _("Za jaki pad gra uważa tego pada (ustawia się to na pasku nad padem).")
        err = rx_vpad.errors[i] if alive and i < len(rx_vpad.errors) else ""
        return (_("brak - gra go nie widzi"), "bad", err) if err else (_na(), "", _("Wirtualny pad nie jest teraz utworzony."))

    @staticmethod
    def _profile(i: int) -> tuple[str, str, str]:
        """The profile in force and how it was chosen -> (value, level, tooltip)."""
        src = rx_profsrc.source(i)
        how = rx_profsrc.how(src)
        return rx_profsrc.name(src) + (f" · {how}" if how else ""), "", rx_profsrc.explain(src)

    @staticmethod
    def _rumble(i: int) -> tuple[str, str, str]:
        """What the sender says about rumble -> (value, level, tooltip)."""
        text, level, tip = ST.rumble_status(i)
        return text.split(": ", 1)[-1], level, tip

    @staticmethod
    def _triggers(i: int) -> tuple[str, str, str]:
        """Whether the pad's adaptive trigger effects work -> (value, level, tooltip: the reason when they do not)."""
        text, level = ST.triggers_status(i)
        if S.sender_info[i] is None:
            return _na(), "", _("Nadajnik nie przysłał jeszcze opisu tego pada.")
        return (_("niedostępne"), level, text) if text else (_("działają"), "", "")

    @staticmethod
    def _sender(i: int) -> tuple[str, str, str]:
        """The sender's version for this pad; a mismatch is flagged -> (value, level, tooltip)."""
        info = S.sender_info[i]
        if info is None:
            return _na(), "", _("Nadajnik nie przysłał jeszcze opisu tego pada.")
        build = S.sender_build
        commit = f" · {build[0][:7]}" if build and build[0] else ""
        text = _("wersja {v}").format(v=info[0]) + commit
        if ST.sender_mismatch(i):
            return text + " · " + _("inna niż receiver"), "warn", ST.version_text()
        return text, "", ""

    def _latency_now(self) -> None:
        """The latency card: the tile, the bar and the legend of the segments, the button -> game line."""
        i = self.slot
        d = rx_diag.pads[i]
        self.tile.show_value(d.lat.last())
        summ = ST.latency(i)
        parts = ST.latency_parts(summ) if summ is not None else []
        sig = tuple((k, round(v, 2)) for k, _t, v in parts)
        if sig != self._parts:
            self._parts = sig
            self.bar.set([(v, SEGMENT[k]) for k, v in sig])
            shown = dict(sig)
            for key, (dot, name, value) in self.legend_rows.items():
                on = key in shown
                for w in (dot, name, value):
                    w.setVisible(on)
                value.setText(f"{shown[key]:.2f} ms" if on else "")
        press = ST.button_latency(i)
        if press is None:
            self.buttons.setText(_("Przycisk → gra: brak pomiaru - naciśnij kilka przycisków."))
        else:
            self.buttons.setText(_("Przycisk → gra: {avg} ms · {stats} · {n} z ostatnich {keep} naciśnięć").format(
                avg=f"{press.avg:.1f}", stats=ST.stats_text(press), n=press.n, keep=rx_latency.BUTTON_KEEP))

    def rescale(self) -> None:
        """Sizes for the current scale (TV mode)."""
        self._kind = ""
        self.tile.rescale()
        self.pills.rescale()
        self.pills.setFixedWidth(px(PILLS_W))
        self.bar.setFixedHeight(px(8))


class DetailsView(QScrollArea):
    """The Details view: a page per pad slot in one stack, scrolling when the window is low."""

    def __init__(self, count: int) -> None:
        """One page for each of ``count`` slots (the records of rx_diag.pads); the first is shown."""
        super().__init__()
        self.setObjectName("diag")                       # the Diagnostics tab's scroll area style: no frame, transparent
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        self.pages = [DetailsPage(i) for i in range(count)]
        for page in self.pages:
            self.stack.addWidget(page)
        self.setWidget(self.stack)

    def set_slot(self, slot: int) -> None:
        """Show the pad of ``slot``."""
        if 0 <= slot < len(self.pages):
            self.stack.setCurrentIndex(slot)

    def refresh(self, now: float | None = None) -> None:
        """Update the shown page."""
        page = self.stack.currentWidget()
        if isinstance(page, DetailsPage):
            page.refresh(time.monotonic() if now is None else now)

    def rescale(self) -> None:
        """Sizes for the current scale (TV mode)."""
        for page in self.pages:
            page.rescale()

    def sizeHint(self) -> QSize:
        """A roomy default; the pad stage gives it its real size."""
        return QSize(px(640), px(520))
