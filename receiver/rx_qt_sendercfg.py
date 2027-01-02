"""Receiver window: the Sender page - the sender's own settings (the ones from sender.toml) changed from here.

The sender applies a change at once (no restart) and keeps it in its remote_cfg.json; the receiver keeps the choice in
settings.json (``sender.values``) and pushes it again when the sender comes online (rx_sender_cfg). Only what differs from the
sender's sender.toml is stored, so "Back to the config file" simply drops the entry.

The tab edits a local copy; Save in the settings window sends the differences (rx_net._settings_changed -> rx_sender_cfg.sync).
Every row says what the setting does and, after a change, when it starts to count if that is not at once. Without an HMAC
key and protocol v3 the sender refuses changes,
so the tab says so instead of pretending.
"""
from __future__ import annotations

from typing import Any, NamedTuple

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

import cfgspec
import rx_sender_cfg
import rx_settings
import rx_state as S
from proto import CFGR_NO_KEY, CFGR_OFF
from rx_i18n import _
from rx_qt_form import Choice, Fold, Row, Toggle, page_body, section
from rx_qt_glyphs import KeyLabel
from rx_qt_number import NumberInput
from rx_qt_style import set_prop
from rx_qt_widgets import Combo, button

REFRESH_MS = 700


class Info(NamedTuple):
    """How a setting looks on the page."""

    title: str
    text: str                       # one line about what it does ("" = the title says it all)
    default: cfgspec.Value          # shown while the sender has not reported its own value
    unit: str = ""
    step: float = 1
    decimals: int = 0
    scale: float = 1                # shown = stored * scale (seconds shown as ms)


def _choices() -> dict[str, dict[cfgspec.Value, str]]:
    """The texts of the settings picked from a list."""
    return {
        "rumble": {"auto": _("Automatycznie"), "hidraw": _("Tylko hidraw"), "evdev": _("Tylko evdev"), "off": _("Wyłączone")},
        "haptics_motors": {"haptics": _("Wibracje HD"), "rumble": _("Zwykłe wibracje")},
        "speaker_opus_mode": {"hybrid": "Hybrid", "celt": "CELT"},
        "speaker_opus_complexity": {-1: _("Automatycznie"), **{n: str(n) for n in (0, 2, 4, 6, 8, 10)}},
        "update_channel": {"stable": _("Sprawdzone"), "main": _("Najnowsze")},
    }


COMMON: tuple[str, ...] = ("idle_off_min", "max_pads", "stick_deadzone", "autobias", "tap_click")     # the open section, in order


def folds() -> list[tuple[str, str, tuple[str, ...]]]:
    """The folded sections: (title, hint, setting names in order)."""
    return [
        (_("Pady i bateria"), "", ("grab_pad", "grab_touch", "battery_poll_s", "rescan_s")),
        (_("Żyroskop i touchpad"), "", ("motion_deadband_gyro", "motion_deadband_acc", "calibrate_s", "calibrate_max_range", "autobias_s",
                                        "autobias_range", "tap_max_s", "tap_max_move", "touch_coalesce_ms", "touch_deadzone",
                                        "touch_start_move", "gestures")),
        (_("Wibracje i dźwięk"), "", ("rumble", "haptics_motors", "haptics_buffer_ms", "speaker_buffer_ms", "speaker_volume",
                                      "speaker_opus_bytes", "speaker_opus_mode", "speaker_opus_complexity")),
        (_("Opóźnienia"), _("wymaga uprawnień root na nadajniku"), ("low_latency", "rt_priority", "cpu_latency_us", "heartbeat_s",
                                                                    "pad_min_dt", "motion_min_dt")),
    ]


def infos() -> dict[str, Info]:
    """Title, description, default and number format of every setting (built per call: the texts follow the window language)."""
    i = Info
    off, more = _("0 wysyła każdą zmianę."), _("Większy: mniej przerw, większe opóźnienie.")
    return {
        "idle_off_min": i(_("Wyłącz nieużywanego pada po"),
                          _("Oszczędza baterię. 0 oznacza nigdy. Co potem z obrazem i dźwiękiem: Tryb konsoli."), 15.0, "min", 5, 1),
        "max_pads": i(_("Ile padów obsługuje"), _("Nie więcej, niż ustawisz w „Pady i gracze”."), 2),
        "stick_deadzone": i(_("Martwa strefa gałek"), _("Zwiększ, jeśli postać sama się rusza."), 3),
        "autobias": i(_("Poprawiaj żyroskop sam"), _("Gdy pad leży nieruchomo, kamera przestaje uciekać."), True),
        "tap_click": i(_("Stuknięcie w touchpad to klik"), _("Jak w laptopie."), True),
        "grab_pad": i(_("Pady tylko dla tego programu"), _("Przyciski nie sterują samym nadajnikiem."), True),
        "grab_touch": i(_("Touchpad tylko dla tego programu"), _("Nie rusza kursorem na nadajniku."), True),
        "battery_poll_s": i(_("Sprawdzaj baterię co"), "", 5.0, "s", 1, 1),
        "rescan_s": i(_("Szukaj nowych padów co"), _("Tylko zapas. Nowy pad i tak jest widoczny od razu."), 2.0, "s", 1, 1),
        "motion_deadband_gyro": i(_("Pomijaj drgania żyroskopu do"), off, 128, "", 16),
        "motion_deadband_acc": i(_("Pomijaj drgania akcelerometru do"), off, 16, "", 4),
        "calibrate_s": i(_("Pomiar żyroskopu po połączeniu"), _("Pad musi wtedy leżeć."), 1.0, "s", 0.5, 1),
        "calibrate_max_range": i(_("Uznaj, że pad leży, gdy zmiana jest poniżej"), _("Przy pomiarze po połączeniu."), 4096, "", 256),
        "autobias_s": i(_("Poprawiaj po bezruchu przez"), "", 1.0, "s", 0.5, 1),
        "autobias_range": i(_("Bezruch to zmiana poniżej"), _("Przy automatycznej poprawce."), 1024, "", 128),
        "tap_max_s": i(_("Stuknięcie trwa najwyżej"), "", 0.2, "s", 0.05, 2),
        "tap_max_move": i(_("Ruch palca przy stuknięciu"), _("Większy liczy się jako przesunięcie."), 40, "", 5),
        "touch_coalesce_ms": i(_("Łącz odczyty touchpada co"), _("Mniej pakietów, trochę później."), 2, "ms"),
        "touch_deadzone": i(_("Pomijaj drgania palca do"), "", 2),
        "touch_start_move": i(_("Kursor rusza po ruchu o"), "", 5),
        "gestures": i(_("Gesty dwoma palcami"), _("Przewijanie i prawy klik."), True),
        "rumble": i(_("Jak wysyłać wibracje"), _("Zmień tylko, gdy pad nie wibruje."), "auto"),
        "haptics_motors": i(_("Gdy gra wysyła oba rodzaje wibracji"), _("Zwykłe i HD naraz. Pierwszeństwo mają:"), "haptics"),
        "haptics_buffer_ms": i(_("Zapas wibracji HD"), more, 20, "ms", 5),
        "speaker_buffer_ms": i(_("Zapas dźwięku"), _("Większy: mniej trzasków, większe opóźnienie."), 30, "ms", 5),
        "speaker_volume": i(_("Głośność głośnika w padzie"), _("Poziom sprzętowy, od 0 do 255."), 100, "", 5),
        "speaker_opus_bytes": i(_("Jakość dźwięku"), _("Bajty Opus na 10 ms."), 80, "B", 10),
        "speaker_opus_mode": i(_("Tryb Opus"), _("Hybrid daje czysty głos. CELT to stary tryb."), "hybrid"),
        "speaker_opus_complexity": i(_("Dokładność kodowania"), _("Większa bardziej obciąża nadajnik."), -1),
        "low_latency": i(_("Tryb małego opóźnienia"), _("Procesor nadajnika nie zasypia w trakcie gry."), True),
        "rt_priority": i(_("Pierwszeństwo programu"), _("0 wyłącza."), 10, "", 5),
        "cpu_latency_us": i(_("Najdłuższe wybudzanie procesora"), _("Działa w trybie małego opóźnienia."), 50, "µs", 10),
        "heartbeat_s": i(_("Sygnał „jestem” co"), _("Gdy nic nie naciskasz."), 0.05, "ms", 10, 0, 1000),
        "pad_min_dt": i(_("Najkrótszy odstęp pakietów przycisków"), "", 0.001, "ms", 1, 1, 1000),
        "motion_min_dt": i(_("Najkrótszy odstęp pakietów ruchu"), "", 0.001, "ms", 1, 1, 1000),
        "update_channel": i(_("Nadajnik"), _("To samo dla urządzenia, z którym łączą się pady."), "stable"),
    }


SEGMENTS: tuple[str, ...] = ("haptics_motors", "speaker_opus_mode", "update_channel")     # short choices: a rail instead of a list


class _Row:
    """One setting: its row, and how a change of it counts ("saved, waits for the sender")."""

    def __init__(self, name: str, info: Info, panel: SenderCfgPanel) -> None:
        """Build the row's widgets for the setting ``name``."""
        self.name, self.spec, self.info = name, cfgspec.SPECS[cfgspec.BY_KEY[name]], info
        self.panel = panel
        self._stored: cfgspec.Value | None = None      # the value shown, exactly as stored, until the user changes it
        self.control = self._make_control()
        self.widget: Row | Toggle = self.control if isinstance(self.control, Toggle) else Row(info.title, info.text, self.control)

    def _make_control(self) -> QWidget:
        """The control for the setting's kind: a switch, a number, a list or a rail."""
        spec, info = self.spec, self.info
        control: QWidget
        if spec.kind == cfgspec.KIND_BOOL:
            control = Toggle(info.title, info.text)
            control.toggled.connect(self._edited)
        elif self.name in (names := _choices()):
            options = list(names[self.name].items())
            control = Choice(options) if self.name in SEGMENTS else Combo(options)
            control.changed.connect(self._edited)
        else:
            k = info.scale
            control = NumberInput(spec.lo * k, spec.hi * k, info.step, info.unit, info.decimals, plain=True)
            control.changed.connect(self._edited)
        return control

    def value(self) -> cfgspec.Value:
        """The value of the control; one that was not touched comes back exactly as it was stored."""
        if self._stored is not None:
            return self._stored
        c = self.control
        if isinstance(c, Toggle):
            return c.isChecked()
        if isinstance(c, (Combo, Choice)):
            picked: cfgspec.Value = c.currentData()
            return picked
        assert isinstance(c, NumberInput)
        number: float = c.value() / self.info.scale
        return round(number) if self.spec.kind == cfgspec.KIND_INT else round(number, 6)

    def show(self, value: cfgspec.Value) -> None:
        """Put ``value`` into the control without raising an edit."""
        c = self.control
        c.blockSignals(True)
        if isinstance(c, Toggle):
            c.setChecked(bool(value))
        elif isinstance(c, Combo):
            if c.findData(value) < 0:              # a value between the listed ones, set in sender.toml
                c.addItem(str(value), value)
            c.set_data(value)
        elif isinstance(c, Choice):
            c.set_data(value)
        elif isinstance(c, NumberInput):
            c.setValue(float(value) * self.info.scale)
        c.blockSignals(False)
        self._stored = value

    def _edited(self, *_args: Any) -> None:
        """The user changed the control."""
        self._stored = None
        self.panel.edited(self.name, self.value())


class SenderCfgPanel:
    """The Sender page: ``page()`` builds it, ``load`` / ``collect`` for the settings window, ``refresh`` on a timer."""

    def __init__(self) -> None:
        """Build the rows; nothing is loaded yet."""
        self.pending: dict[str, cfgspec.Value] = {}
        self.dropped: set[str] = set()              # settings to give back to sender.toml on Save (the sender holds another value)
        self.rows = {name: _Row(name, info, self) for name, info in infos().items()}
        self.status = KeyLabel("", "lead")
        self.refresh_btn = button(_("Odczytaj"))
        self.refresh_btn.clicked.connect(self._reread)
        self.reset_all_btn = button(_("Przywróć"))
        self.reset_all_btn.setProperty("cedits", True)        # the Console layout: sent on Save, so pressing it leaves unsaved changes
        self.reset_all_btn.clicked.connect(lambda: self.reset())
        self._gen = -1
        # owned by the status label: a form can be deleted without ever being hidden (stop() never called), and a timer of its
        # own would go on refreshing the deleted widgets
        self.timer = QTimer(self.status)
        self.timer.setInterval(REFRESH_MS)
        self.timer.timeout.connect(self.refresh)

    def page(self) -> QWidget:
        """The Sender page: what is changed most often, then the folded sections."""
        return page_body(_("Nadajnik"), _("Urządzenie, z którym łączą się pady. Zmiany działają od razu i zostają na nadajniku."),
                         self.status,
                         section(_("Najczęściej zmieniane"), *(self.rows[n].widget for n in COMMON),
                                 Row(_("Ustawienia z nadajnika"), _("Pokaż to, co jest na nim zapisane."), self.refresh_btn),
                                 Row(_("Ustawienia początkowe"), _("Wszystko z tej strony wraca do sender.toml."), self.reset_all_btn)),
                         *(Fold(title, *(self.rows[n].widget for n in names), hint=hint) for title, hint, names in folds()))

    def load(self, cfg: rx_settings.SenderConfig) -> None:
        """Fill the tab from the stored choices."""
        self.pending = dict(cfg.values)
        self.dropped.clear()
        self._gen = -1
        self.start()

    def collect(self) -> rx_settings.SenderConfig:
        """The choices made in the tab."""
        return rx_settings.SenderConfig(values=dict(self.pending))

    def start(self) -> None:
        """Refresh now and on the timer (the settings are open)."""
        self.refresh()
        self.timer.start()

    def stop(self) -> None:
        """Stop refreshing (the window closes; at exit the timer may be gone with the window already)."""
        if isValid(self.timer):
            self.timer.stop()

    def edited(self, name: str, value: cfgspec.Value) -> None:
        """The user set a control: keep it, or drop the entry when it equals the sender.toml value."""
        row = S.sender_cfg.get(name)
        if row is not None and row.base == value:
            self._drop(name)
        else:
            self.pending[name] = value
            self.dropped.discard(name)
        self._badge(name)

    def _drop(self, name: str) -> None:
        """Forget the choice; a value the sender still holds (also one set from another computer) is reset on Save."""
        self.pending.pop(name, None)
        row = S.sender_cfg.get(name)
        if row is not None and row.remote:
            self.dropped.add(name)

    def send_dropped(self) -> None:
        """Save: ask the sender to go back to sender.toml (rx_sender_cfg.sync resets only what this computer had set)."""
        for name in sorted(self.dropped):
            rx_sender_cfg.reset(name)
        self.dropped.clear()
        for name in self.rows:
            self._badge(name)                       # "save to send" no longer holds

    def reset(self, name: str | None = None) -> None:
        """Drop the choice for one setting (``None``: all) - the control shows the sender.toml value again."""
        everything = [n for n in self.rows if n in self.pending or ((row := S.sender_cfg.get(n)) is not None and row.remote)]
        for n in [name] if name else everything:
            self._drop(n)
            self._show_current(n)
            self._badge(n)

    def _reread(self) -> None:
        """Ask the sender for its values again."""
        rx_sender_cfg.clear()
        rx_sender_cfg.request_all()
        self._gen = -1
        self.refresh()

    def _show_current(self, name: str) -> None:
        """Show the user's choice (a dropped one = the sender.toml value), else what the sender reports, else the built-in default."""
        row = S.sender_cfg.get(name)
        if name in self.pending:
            value = self.pending[name]
        elif row is None:
            value = self.rows[name].info.default
        else:
            value = row.base if name in self.dropped or name in rx_sender_cfg.unsent_resets else row.value
        self.rows[name].show(value)

    def _badge(self, name: str) -> None:
        """The description of a row, with a note while a saved change has not reached the sender or counts only later."""
        r, row = self.rows[name], S.sender_cfg.get(name)
        note = ""
        saved = rx_settings.cur.sender.values.get(name) == self.pending.get(name)
        if name in rx_sender_cfg.unsent_resets or (name in self.pending and saved and (row is None or row.value != self.pending[name])):
            note = _("Zapisane, czeka na nadajnik.")
        elif name in self.pending and not saved and r.spec.when == cfgspec.WHEN_PAD:
            note = _("Zadziała po ponownym połączeniu pada.")
        elif name in self.pending and not saved and r.spec.when == cfgspec.WHEN_STREAM:
            note = _("Zadziała od następnego dźwięku.")
        r.widget.describe(" ".join(t for t in (r.info.text, note) if t))

    def _state_text(self) -> tuple[str, str]:
        """The status line and its colour role: why changes are impossible, or how many settings the sender reported."""
        result = S.sender_cfg_result
        if not S.sender_online():
            return _("Nadajnik offline - ustawienia zostaną wysłane, gdy wróci."), ""
        if not rx_sender_cfg.can_send():
            return _("Zmiana ustawień nadajnika wymaga klucza HMAC w odbiorniku i protokołu v3 (klucz w obu miejscach, "
                     "ten sam)."), "warn"
        refusals = {CFGR_NO_KEY: _("Nadajnik nie ma klucza HMAC, więc odmawia zmian."),
                    CFGR_OFF: _("Nadajnik ma wyłączone zmiany z odbiornika (remote_cfg_file = \"\")."),
                    }
        if result in refusals:
            return refusals[result], "warn"
        if not S.sender_cfg:
            return _("Brak odpowiedzi nadajnika - starsza wersja nie zna tych pakietów, albo odpowiedź jeszcze nie dotarła."), ""
        total = len(cfgspec.SPECS)
        if rx_sender_cfg.complete() and rx_sender_cfg.expected() < total:
            return _("Nadajnik zna {n} z {total} ustawień - pozostałe wymagają nowszej wersji nadajnika (kliknij Aktualizuj).").format(
                n=rx_sender_cfg.expected(), total=total), "warn"
        return "", ""

    def refresh(self) -> None:
        """Bring the rows in line with what the sender reported (only when something arrived) and update the status line."""
        text, role = self._state_text()
        self.status.setText(text)
        self.status.setVisible(bool(text))
        set_prop(self.status, "level", role)
        self.refresh_btn.setEnabled(rx_sender_cfg.can_send())
        gen = S.sender_cfg_gen
        if gen == self._gen:
            return
        self._gen = gen
        for name, row_ in self.rows.items():
            if not (isinstance(row_.control, NumberInput) and row_.control.field.isModified()):    # never overwrite typing
                self._show_current(name)
            self._badge(name)

