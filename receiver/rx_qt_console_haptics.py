"""Receiver window: the Haptics and speaker tab of the settings window (per pad, with the speaker equalizer).

These are the main values: a pad profile and a game profile may override the intensities and the strength / volume
(editor -> Vibration tab, rx_fbcfg); what a profile does not set comes from here.
"""
from __future__ import annotations

from typing import Any

from rx_i18n import _
from PySide6.QtWidgets import QWidget

import rx_vpad
import rx_eq
import rx_haptics
import rx_speaker
import rx_state as S
from rx_config import C
from rx_qt_padscope import PadScope
from rx_qt_form import Fold, Row, Slider, Toggle, page_body, section
from rx_qt_glyphs import KeyLabel
from rx_qt_style import set_prop
from rx_qt_number import NumberInput
from rx_qt_widgets import Combo, button
from rx_settings import (DEFAULT_PAD, HAPTICS_GAIN, INTENSITY, SPEAKER_GAIN, HapticsConfig, PadHaptics,
                         PadSpeaker, SpeakerConfig)

from rx_qt_console_util import TabBase

SCOPE_HAPTICS = "scope_haptics"     # receiver_ui.ini key: the entry picked last on the tab


def _percent(level: float) -> str:
    """An intensity level 0-8 in percent of what the game sends (12.5 % a level)."""
    return f"{level * 12.5:g} %".replace(".", _(","))


class HapticsTab(TabBase):
    """The Haptics and speaker tab of the settings window (per pad, with the speaker equalizer)."""

    def _feel_page(self) -> QWidget:
        """Vibration, HD haptics, the pad's speaker and its equalizer, per pad or for all."""
        self._haptics: dict[str, PadHaptics] = {}
        self._haptics_key, self._haptics_loading = self._saved_scope(SCOPE_HAPTICS), False
        self._speaker: dict[str, PadSpeaker] = {}
        self.hap_scope = PadScope()
        self.hap_scope.changed.connect(self._haptics_scope_changed)
        self.hap_scope.reset.connect(self._reset_haptics_pad)
        self.vib_level = Slider(_("Siła wibracji"), _("100 % to tyle, ile wysyła gra. 0 % wyłącza."), *INTENSITY, 1, fmt=_percent)
        self.trig_level = Slider(_("Siła efektów spustów"), _("Opór i klik w [l2] i [r2]."), *INTENSITY, 1, fmt=_percent)
        self.hap_on = Toggle(_("Wibracje HD"), _("Dokładna haptyka w grach z obsługą DualSense. Od następnego połączenia pada."))
        self.hap_gain = Slider(_("Siła wibracji HD"), _("Działa przy włączonych wibracjach HD."), *HAPTICS_GAIN, 10, "%")
        self.hap_test = button(_("Zawibruj"))
        self.hap_test.clicked.connect(self._test_haptics)
        self.hap_row = Row(_("Sprawdź wibracje"), _("Pad zawibruje przez chwilę."), self.hap_test)
        self.hap_hm_note = KeyLabel("", "lead")
        set_prop(self.hap_hm_note, "level", "warn")
        self.spk_on = Toggle(_("Dźwięk gry w padzie"), _("Od następnego połączenia pada."))
        self.spk_gain = NumberInput(*SPEAKER_GAIN, 10, "%", plain=True)
        self.spk_test = button(_("Zagraj"))
        self.spk_test.clicked.connect(self._test_speaker)
        self.spk_row = Row(_("Sprawdź głośnik"), _("Pad zagra krótki dźwięk."), self.spk_test)
        self.eq_preset = Combo([("flat", _("Płaski")), ("voice", _("Głos")), ("bass", _("Bas")), ("custom", _("Własne"))])
        self.eq_preset.changed.connect(self._eq_preset_picked)
        names = (_("Bas"), _("Niski środek"), _("Środek"), _("Wysoki środek"), _("Góra"))
        self.eq_rows = [Slider(f"{name}, {rx_eq.band_name(hz)}", "", *rx_eq.GAIN_DB, 1, fmt=rx_eq.db_text)
                        for name, (hz, _kind) in zip(names, rx_eq.BANDS, strict=True)]
        for sl in self.eq_rows:
            sl.changed.connect(self._eq_moved)
        for row in (self.vib_level, self.trig_level, self.hap_gain, self.spk_gain):
            row.changed.connect(self._haptics_edited)
        for sw in (self.hap_on, self.spk_on):
            sw.toggled.connect(self._haptics_edited)
        return page_body(_("Wibracje i dźwięk pada"), _("Domyślnie pad dostaje dokładnie to, co wysyła gra."), self.hap_scope,
                         self.hap_hm_note,
                         section(_("Wibracje"), self.vib_level, self.trig_level, self.hap_on, self.hap_gain, self.hap_row),
                         section(_("Głośnik w padzie"), self.spk_on,
                                 Row(_("Głośność"), _("Powyżej 100 % dźwięk może być zniekształcony."), self.spk_gain), self.spk_row),
                         Fold(_("Korektor głośnika"),
                              Row(_("Gotowe ustawienie"), _("Suwaki niżej zmieniają je na własne."), self.eq_preset), *self.eq_rows,
                              hint=_("barwa dźwięku")))

    def _haptics_scope_changed(self, key: str) -> None:
        """The user flipped "Default settings" or picked another pad on the Haptics tab: remember it and show that entry."""
        self._remember_scope(SCOPE_HAPTICS, key)
        self._pick_haptics_pad(key)

    def _load_haptics(self, cfg: HapticsConfig, speaker: SpeakerConfig) -> None:
        """Fill the Haptics tab: the pad list (connected, remembered) and the values of the entry that was picked last."""
        self._haptics = dict(cfg.pads)
        self._speaker = dict(speaker.pads)
        # reopening the window keeps the entry that was picked last (it would look like its setting was lost otherwise)
        self.hap_scope.set_pads(self._scope_items({**self._haptics, **self._speaker}), self._saved_scope(SCOPE_HAPTICS, self._haptics_key))
        self._pick_haptics_pad(self.hap_scope.key())

    def _pick_haptics_pad(self, key: str) -> None:
        """Show the haptics settings of the chosen entry (a pad without its own one shows the defaults); loading is not an edit."""
        self._haptics_key = key
        cfg = self._haptics.get(key) or self._haptics.get(DEFAULT_PAD) or PadHaptics()
        spk = self._speaker.get(key) or self._speaker.get(DEFAULT_PAD) or PadSpeaker()
        self._haptics_loading = True
        self.hap_on.setChecked(cfg.enabled)
        self.hap_gain.set(cfg.gain)
        self.vib_level.set(cfg.vib)
        self.trig_level.set(cfg.trig)
        self.spk_on.setChecked(spk.enabled)
        self.spk_gain.setValue(spk.gain)
        self._show_eq(spk.eq)
        self._haptics_loading = False
        self.hap_scope.show_state(key in self._haptics or key in self._speaker)
        self._haptics_enable()

    def _reset_haptics_pad(self) -> None:
        """Drop the chosen pad's own haptics / speaker entry: it uses the defaults again."""
        key = self._haptics_key
        if key != DEFAULT_PAD:
            self._haptics.pop(key, None)
            self._speaker.pop(key, None)
            self._pick_haptics_pad(key)

    def _haptics_pad_slot(self) -> int | None:
        """The slot of the pad chosen in the combo (None for the default entry or a pad that is not connected)."""
        for i in range(C.NUM_PADS):
            if S.pad_id[i] and S.alive[i] and S.profile_key(i) == self._haptics_key:
                return i
        return None

    def _haptics_hm_state(self) -> None:
        """Game haptics and the speaker need HIDMaestro's composite pad: without it grey their settings and say why.

        The test buttons stay usable: their sound goes straight to the sender, no virtual pad is involved.
        """
        why = rx_vpad.no_hm_reason()
        game: tuple[QWidget, ...] = (self.hap_on, self.hap_gain, self.spk_on, self.spk_gain, self.eq_preset, *self.eq_rows)
        for w in game:
            w.setEnabled(not why)
        self.hap_hm_note.setText(_("Haptyka i głośnik z gry wymagają HIDMaestro (pad USB composite) - {why}. Testy działają.")
                                      .format(why=why) if why else "")
        self.hap_hm_note.setVisible(bool(why))

    def _haptics_enable(self) -> None:
        """Enable the test buttons only for a connected pad; say when the pad cannot play haptics / the speaker."""
        slot = self._haptics_pad_slot()
        pick = _("Wybierz u góry podłączony pad.")
        self.hap_test.setEnabled(slot is not None)
        self.spk_test.setEnabled(slot is not None)
        old = slot is not None and not rx_haptics.sender_haptics(slot)
        self.hap_row.describe(rx_haptics.no_haptics_text() if old else _("Pad zawibruje przez chwilę.") if slot is not None else pick,
                              "warn" if old else "")
        old = slot is not None and not rx_speaker.sender_speaker(slot)
        self.spk_row.describe(rx_speaker.no_speaker_text() if old else _("Pad zagra krótki dźwięk.") if slot is not None else pick,
                              "warn" if old else "")

    def _haptics_edited(self, *_args: Any) -> None:
        """Record the edited fields under the current entry: for a pad without one this is the copy of the defaults plus the change."""
        if self._haptics_loading:
            return
        key = self._haptics_key
        self._haptics[key] = PadHaptics(enabled=self.hap_on.isChecked(), gain=round(self.hap_gain.value()),
                                        vib=round(self.vib_level.value()), trig=round(self.trig_level.value()))
        self._speaker[key] = PadSpeaker(enabled=self.spk_on.isChecked(), gain=self.spk_gain.value(), eq=self._eq_values())
        self.hap_scope.show_state(True)
        self._haptics_enable()

    def _eq_values(self) -> tuple[int, ...]:
        """The equalizer gains (dB per band) the sliders show."""
        return tuple(round(row.value()) for row in self.eq_rows)

    def _show_eq(self, gains: tuple[int, ...]) -> None:
        """Put gains on the sliders and the matching preset name in the list (no signals: loading is not an edit)."""
        for row, db in zip(self.eq_rows, gains, strict=True):
            row.set(db)
        self.eq_preset.set_data(rx_eq.preset_of(gains))

    def _eq_preset_picked(self, name: str) -> None:
        """A preset was chosen: its gains go to the sliders ("custom" keeps what the sliders show)."""
        if name in rx_eq.PRESETS:
            self._show_eq(rx_eq.PRESETS[name])
        self._haptics_edited()

    def _eq_moved(self, _value: float) -> None:
        """A slider was moved: the preset list follows (a preset whose numbers match, else "custom")."""
        self.eq_preset.set_data(rx_eq.preset_of(self._eq_values()))
        self._haptics_edited()

    def _test_haptics(self) -> None:
        """Send a short tone through the haptics path to the chosen pad (with the strength shown, not the saved one)."""
        slot = self._haptics_pad_slot()
        if slot is None:                    # it left since the button was last refreshed
            self._haptics_enable()
            self._status(_("Pad nie jest podłączony."), "warn")
            return
        why = rx_haptics.test(slot, self.hap_gain.value() / 100)
        self._status(why or _("Ton próbny wysłany do pada."), "warn" if why else "ok")

    def _test_speaker(self) -> None:
        """Send the test jingle through the speaker path to the chosen pad (with the volume shown, not the saved one)."""
        slot = self._haptics_pad_slot()
        if slot is None:                    # it left since the button was last refreshed
            self._haptics_enable()
            self._status(_("Pad nie jest podłączony."), "warn")
            return
        why = rx_speaker.test(slot, self.spk_gain.value() / 100, self._eq_values())
        self._status(why or _("Jingiel wysłany do pada."), "warn" if why else "ok")
