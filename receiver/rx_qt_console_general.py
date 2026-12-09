"""Receiver window: the General tab of the settings window - the options that used to be only in receiver.toml.

Updates, PS shortcuts and confirmations, game profiles, silence timeouts, touchpad scrolling, the pad / DSU ports and addresses
and the window start options (rx_general, settings.json section ``general``). Most take effect at once; the ones listed in
rx_general.RESTART_KEYS (sockets, window start) count after a restart, and Save asks for it like it does for the language.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QLayout, QLineEdit, QWidget

import rx_general
from rx_i18n import _
from rx_qt_console_util import TabBase
from rx_qt_widgets import Combo, field, group, label, spinbox
from rx_settings import (DSU_CLIENT_LIMITS, PORT_LIMITS, PS_HOLD_LIMITS, SCROLL_LIMITS,
                         STALE_LIMITS, UNPLUG_LIMITS, GeneralConfig, ip_list)

CHANNEL_TEXT = {"stable": "stable: tylko podpisane wydania (zalecane)", "main": "main: gałąź main, bez weryfikacji podpisu"}
HOLD_TEXT = {"gamebar": "Game Bar (Win + G)", "bigpicture": "Steam Big Picture", "none": "nic"}
SHARE_TEXT = {"screenshot": "Zrzut ekranu (Win + PrtScr)", "capture": "Nagrywanie Game Bar", "none": "nic"}


def _decimal(lo: float, hi: float, step: float, suffix: str = "") -> QDoubleSpinBox:
    """A decimal field; like the Sender tab's, it takes the wheel only when it has the focus (no change while scrolling the page)."""
    box = QDoubleSpinBox()
    box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    box.setDecimals(2)
    box.setRange(lo, hi)
    box.setSingleStep(step)
    box.setSuffix(suffix)
    return box


class GeneralTab(TabBase):
    """The General tab: ``_general_tab`` builds it, ``_load_general`` fills it, ``_collect_general`` reads it."""

    def _general_tab(self) -> list[QWidget | QLayout]:
        """Sections: updates, shortcuts and confirmations, signal timeouts, touchpad scrolling, network, window start."""
        self.g_channel = Combo([(k, _(v)) for k, v in CHANNEL_TEXT.items()])
        self.g_game_profiles = QCheckBox(_("Profil wybierany automatycznie według gry na pierwszym planie"))
        self.g_confirm = QCheckBox(_("Potwierdzenia na padzie (krótka wibracja i błysk lightbara przy skrótach)"))
        self.g_low_notify = QCheckBox(_("Powiadomienie w zasobniku o niskiej baterii"))
        self.g_ps_mod = QCheckBox(_("PS jako klawisz skrótów (krótkie PS trafia do gry dopiero po puszczeniu)"))
        self.g_ps_hold = Combo([(k, _(v)) for k, v in HOLD_TEXT.items()])
        self.g_ps_hold_s = _decimal(*PS_HOLD_LIMITS, 0.1, " s")
        self.g_ps_share = Combo([(k, _(v)) for k, v in SHARE_TEXT.items()])
        self.g_stale = _decimal(*STALE_LIMITS, 0.1, " s")
        self.g_unplug = _decimal(*UNPLUG_LIMITS, 1.0, " s")
        self.g_scroll = _decimal(*SCROLL_LIMITS, 0.05)
        self.g_natural = QCheckBox(_("Przewijanie naturalne (treść idzie za palcami)"))
        self.g_in_port = spinbox(*PORT_LIMITS)
        self.g_in_bind = QLineEdit()
        self.g_dsu_port = spinbox(*PORT_LIMITS)
        self.g_dsu_bind = QLineEdit()
        self.g_dsu_clients = spinbox(*DSU_CLIENT_LIMITS)
        self.g_dsu_allow = QLineEdit()
        self.g_dsu_allow.setPlaceholderText(_("puste = każdy"))
        self.g_topmost = QCheckBox(_("Okno zawsze na wierzchu"))
        self.g_tray = QCheckBox(_("Minimalizuj do zasobnika systemowego"))
        self.g_visible = QCheckBox(_("Pokaż okno od razu po starcie"))
        self.g_wait_pad = QCheckBox(_("Nie twórz okna ani ikony, dopóki nie połączy się pad"))
        restart = _("Zmiana działa po restarcie receivera.")
        updates = group(_("AKTUALIZACJE"),
                        field(_("Kanał aktualizacji receivera"), self.g_channel),
                        label(_("Dokąd prowadzi przycisk Aktualizuj na tym komputerze: stable przechodzi tylko na najnowsze wydanie "
                                "v* podpisane kluczem z common/allowed_signers, main na gałąź main bez weryfikacji podpisu. Kanał "
                                "nadajnika ustawia się osobno, w zakładce Nadajnik. Działa od następnego sprawdzenia."),
                              "dim", wrap=True))
        shortcuts = group(_("SKRÓTY I POTWIERDZENIA"),
                          self.g_ps_mod,
                          field(_("Przytrzymanie PS robi"), self.g_ps_hold),
                          field(_("Czas przytrzymania PS"), self.g_ps_hold_s),
                          field(_("PS + Share robi"), self.g_ps_share),
                          self.g_confirm, self.g_game_profiles, self.g_low_notify)
        timeouts = group(_("BRAK SYGNAŁU"),
                         field(_("Reset stanu pada (przyciski „zawieszone”) po ciszy dłuższej niż"), self.g_stale),
                         field(_("Usunięcie wirtualnego pada po ciszy dłuższej niż"), self.g_unplug),
                         label(_("Wi-Fi potrafi zająć sekundę - krótsza cisza niż reset stanu nic nie zmienia."), "dim", wrap=True))
        scroll = group(_("PRZEWIJANIE PANELEM DOTYKOWYM"),
                       field(_("Szybkość przewijania dwoma palcami"), self.g_scroll), self.g_natural)
        network = group(_("SIEĆ I SERWER DSU"),
                        label(_("Adres i port, na których receiver słucha pada, oraz serwer DSU dla emulatorów. Port pada musi być "
                                "taki sam w nadajniku (port w sender.toml). Zmiany adresów i portów działają po restarcie "
                                "receivera; limit klientów i lista dozwolonych adresów DSU - od razu."), "dim", wrap=True),
                        field(_("Port pada (UDP)"), self.g_in_port),
                        field(_("Adres, na którym receiver słucha pada (0.0.0.0 = każda sieć)"), self.g_in_bind),
                        field(_("Port serwera DSU (UDP)"), self.g_dsu_port),
                        field(_("Adres serwera DSU (127.0.0.1 = tylko ten komputer)"), self.g_dsu_bind),
                        field(_("Najwięcej klientów DSU naraz"), self.g_dsu_clients),
                        field(_("Dozwolone adresy klientów DSU (po przecinku)"), self.g_dsu_allow))
        start = group(_("OKNO PRZY STARCIE"), self.g_topmost, self.g_tray, self.g_visible, self.g_wait_pad,
                      label(restart, "dim", wrap=True))
        return [updates, shortcuts, timeouts, scroll, network, start]

    def _load_general(self, g: GeneralConfig) -> None:
        """Fill the tab from the section."""
        self.g_channel.set_data(g.update_channel)
        self.g_ps_mod.setChecked(g.ps_modifier)
        self.g_ps_hold.set_data(g.ps_hold_action)
        self.g_ps_hold_s.setValue(g.ps_hold_s)
        self.g_ps_share.set_data(g.ps_share_action)
        self.g_confirm.setChecked(g.confirm)
        self.g_game_profiles.setChecked(g.game_profiles)
        self.g_low_notify.setChecked(g.low_batt_notify)
        self.g_stale.setValue(g.stale_s)
        self.g_unplug.setValue(g.unplug_s)
        self.g_scroll.setValue(g.scroll_sens)
        self.g_natural.setChecked(g.scroll_natural)
        self.g_in_port.setValue(g.in_port)
        self.g_in_bind.setText(g.in_bind)
        self.g_dsu_port.setValue(g.dsu_port)
        self.g_dsu_bind.setText(g.dsu_bind)
        self.g_dsu_clients.setValue(g.dsu_max_clients)
        self.g_dsu_allow.setText(", ".join(g.dsu_allow))
        self.g_topmost.setChecked(g.gui_topmost)
        self.g_tray.setChecked(g.tray)
        self.g_visible.setChecked(g.gui_start_visible)
        self.g_wait_pad.setChecked(g.gui_wait_pad)

    def _collect_general(self) -> GeneralConfig:
        """The section described by the tab.

        Raises:
            ValueError: An address or a list of addresses is not valid IPv4 (the message names the field).
        """
        try:
            in_bind = GeneralConfig.V["in_bind"](self.g_in_bind.text().strip())
            dsu_bind = GeneralConfig.V["dsu_bind"](self.g_dsu_bind.text().strip())
            allow = ip_list([x.strip() for x in self.g_dsu_allow.text().split(",") if x.strip()])
        except ValueError as e:
            raise ValueError(_("Adres IPv4 w zakładce Ogólne jest nieprawidłowy ({err}).").format(err=e)) from None
        return GeneralConfig(
            update_channel=self.g_channel.currentData(), ps_modifier=self.g_ps_mod.isChecked(),
            ps_hold_s=round(self.g_ps_hold_s.value(), 2), ps_hold_action=self.g_ps_hold.currentData(),
            ps_share_action=self.g_ps_share.currentData(), confirm=self.g_confirm.isChecked(),
            game_profiles=self.g_game_profiles.isChecked(), low_batt_notify=self.g_low_notify.isChecked(),
            scroll_sens=round(self.g_scroll.value(), 2), scroll_natural=self.g_natural.isChecked(),
            stale_s=round(self.g_stale.value(), 2), unplug_s=round(self.g_unplug.value(), 2),
            in_port=self.g_in_port.value(), in_bind=in_bind, dsu_port=self.g_dsu_port.value(), dsu_bind=dsu_bind,
            dsu_max_clients=self.g_dsu_clients.value(), dsu_allow=allow, gui_topmost=self.g_topmost.isChecked(),
            tray=self.g_tray.isChecked(), gui_start_visible=self.g_visible.isChecked(),
            gui_wait_pad=self.g_wait_pad.isChecked())

    def _restart_changed(self, g: GeneralConfig) -> bool:
        """True when a saved option that only counts after a restart differs from the one in use."""
        return bool(rx_general.restart_needed(g))
