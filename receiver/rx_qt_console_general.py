"""Receiver window: the settings pages built mostly from the ``general`` section - network, window, updates.

The section itself (rx_general, settings.json) is spread over the pages where people look for an option: the touchpad's scrolling is
on the touchpad page, the PS shortcuts on the master page. ``_general_controls`` makes every control of the section, the pages place
them, ``_load_general`` / ``_collect_general`` fill and read them together. Most take effect at once; the ones listed in
rx_general.RESTART_KEYS (sockets, window start) count after a restart, and Save asks for it like it does for the language.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QLineEdit, QWidget

import rx_general
from rx_i18n import LANGS, _
from rx_qt_console_util import TabBase
from rx_qt_form import Choice, Fold, Row, Slider, Toggle, fit_width, page_body, section
from rx_qt_number import NumberInput
from rx_qt_widgets import Combo, button
from rx_settings import (DSU_CLIENT_LIMITS, PORT_LIMITS, PS_HOLD_LIMITS, SCROLL_LIMITS,
                         STALE_LIMITS, UNPLUG_LIMITS, GeneralConfig, ip_list)

HOLD_TEXT = {"gamebar": "Game Bar", "bigpicture": "Steam Big Picture", "none": "Nic"}
SHARE_TEXT = {"screenshot": "Zrzut ekranu (Windows)", "capture": "Zrzut ekranu (Game Bar)", "none": "Nic"}
CHANNEL_TEXT = {"stable": "Sprawdzone", "main": "Najnowsze"}


class GeneralTab(TabBase):
    """The controls of the ``general`` section and the pages that hold mostly those."""

    if TYPE_CHECKING:
        def _window_state(self) -> None:
            """The list of sizes counts only for a window of a chosen size."""

    def _general_controls(self) -> None:
        """Every control of the section; the pages put them where they belong."""
        self.g_channel = Choice([(k, _(v)) for k, v in CHANNEL_TEXT.items()])
        self.g_game_profiles = Toggle(_("Zmieniaj profil razem z grą"), _("Włączasz grę, a pad sam dostaje jej profil."))
        self.g_confirm = Toggle(_("Potwierdzaj skróty na padzie"), _("Krótka wibracja i błysk światła."))
        self.g_low_notify = Toggle(_("Pokaż powiadomienie w Windows"), _("Przy zegarze."))
        self.g_ps_mod = Toggle(_("[PS] działa jako klawisz skrótów"), _("Krótkie [PS] trafia do gry dopiero po puszczeniu."))
        self.g_ps_hold = Choice([(k, _(v)) for k, v in HOLD_TEXT.items()])
        self.g_ps_hold_s = NumberInput(*PS_HOLD_LIMITS, 0.1, "s", 2, plain=True)
        self.g_ps_share = Combo([(k, _(v)) for k, v in SHARE_TEXT.items()])
        self.g_stale = NumberInput(*STALE_LIMITS, 0.5, "s", 2, plain=True)
        self.g_unplug = NumberInput(*UNPLUG_LIMITS, 1.0, "s", 2, plain=True)
        self.g_scroll = Slider(_("Szybkość przewijania"), _("Dwoma palcami."), *SCROLL_LIMITS, 0.05, "×")
        self.g_natural = Choice([(False, _("Jak kółko myszy"), "scroll_wheel"), (True, _("Jak w telefonie"), "scroll_phone")])
        self.g_in_port = NumberInput(*PORT_LIMITS, steppers=False, plain=True)
        self.g_in_bind = fit_width(QLineEdit(), 220)
        self.g_dsu_port = NumberInput(*PORT_LIMITS, steppers=False, plain=True)
        self.g_dsu_bind = fit_width(QLineEdit(), 220)
        self.g_dsu_clients = NumberInput(*DSU_CLIENT_LIMITS, plain=True)
        self.g_dsu_allow = fit_width(QLineEdit(), 220)
        self.g_dsu_allow.setPlaceholderText(_("bez wyjątków"))
        self.g_topmost = Toggle(_("Zawsze na wierzchu"), _("Okno nie chowa się za innymi."))
        self.g_tray = Toggle(_("Zamknięcie chowa okno do ikony"), _("Program działa dalej. Zakończysz go z menu ikony."))
        self.g_start = Choice([("show", _("Pokaż okno"), "start_show"), ("tray", _("Tylko ikona przy zegarze"), "start_tray"),
                               ("wait", _("Czekaj na pada"), "start_wait")])

    def _window_page(self) -> QWidget:
        """The window: language, screen, size, and what happens after the start."""
        self.lang = Choice(list(LANGS.items()))
        self.screen_box = Combo()
        self.win_mode = Choice([("maximized", _("Cały ekran z paskiem zadań"), "win_max"), ("size", _("Wybrany rozmiar"), "win_size"),
                                ("full", _("Pełny ekran"), "win_full")])
        self.win_mode.changed.connect(lambda _v: self._window_state())
        self.win_res = Combo()
        return page_body(_("Okno i start"), _("Jak wygląda to okno i co robi po włączeniu komputera."),
                         section(_("Okno"),
                                 Row(_("Język"), _("Zmiana wymaga ponownego uruchomienia."), self.lang),
                                 Row(_("Na którym ekranie się otwiera"), _("Gdy ekranu nie ma, okno pojawi się na dostępnym."),
                                     self.screen_box),
                                 Row(_("Wielkość okna"), _("Pełny ekran włączysz też klawiszem F11."), self.win_mode, stacked=True),
                                 Row(_("Wybrany rozmiar"), _("Działa przy „Wybrany rozmiar”."), self.win_res),
                                 self.g_topmost),
                         section(_("Po uruchomieniu"),
                                 Row(_("Zaraz po starcie"), _("Trzecia opcja: bez okna i ikony, dopóki nie włączysz pada."), self.g_start,
                                     stacked=True),
                                 self.g_tray))

    def _network_fold(self) -> Fold:
        """Ports, addresses and the emulator server."""
        self.sec_key_btn = button(_("Kopiuj nowy klucz"))
        return Fold(_("Zaawansowane"),
                    Row(_("Klucz do wpisania ręcznie"), _("Zamiast parowania. Ten sam klucz musi być na nadajniku."), self.sec_key_btn),
                    Row(_("Port pada (UDP)"), _("Taki sam jak na nadajniku."), self.g_in_port),
                    Row(_("Przyjmuj pady tylko z sieci"), _("0.0.0.0 oznacza każdą sieć, także VPN."), self.g_in_bind),
                    Row(_("Port dla emulatorów (DSU)"), _("Np. Cemu i Dolphin."), self.g_dsu_port),
                    Row(_("Adres dla emulatorów"), _("127.0.0.1 oznacza tylko ten komputer."), self.g_dsu_bind),
                    Row(_("Ile emulatorów naraz"), _("Największa liczba połączeń."), self.g_dsu_clients),
                    Row(_("Dozwolone inne komputery"), _("Adresy po przecinku. Puste: bez wyjątków."), self.g_dsu_allow),
                    hint=_("porty, adresy, emulatory (DSU)"))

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
        self._start_visible = g.gui_start_visible       # kept while "wait for a pad" is chosen: then it decides what comes up
        self.g_start.set_data("wait" if g.gui_wait_pad else "show" if g.gui_start_visible else "tray")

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
            raise ValueError(_("Adres IPv4 jest nieprawidłowy ({err}).").format(err=e)) from None
        return GeneralConfig(
            update_channel=self.g_channel.currentData(), ps_modifier=self.g_ps_mod.isChecked(),
            ps_hold_s=round(self.g_ps_hold_s.value(), 2), ps_hold_action=self.g_ps_hold.currentData(),
            ps_share_action=self.g_ps_share.currentData(), confirm=self.g_confirm.isChecked(),
            game_profiles=self.g_game_profiles.isChecked(), low_batt_notify=self.g_low_notify.isChecked(),
            scroll_sens=round(self.g_scroll.value(), 2), scroll_natural=self.g_natural.isChecked(),
            stale_s=round(self.g_stale.value(), 2), unplug_s=round(self.g_unplug.value(), 2),
            in_port=self.g_in_port.value(), in_bind=in_bind, dsu_port=self.g_dsu_port.value(), dsu_bind=dsu_bind,
            dsu_max_clients=self.g_dsu_clients.value(), dsu_allow=allow, gui_topmost=self.g_topmost.isChecked(),
            tray=self.g_tray.isChecked(),
            gui_start_visible=self._start_visible if self.g_start.value() == "wait" else self.g_start.value() == "show",
            gui_wait_pad=self.g_start.value() == "wait")

    def _restart_changed(self, g: GeneralConfig) -> bool:
        """True when a saved option that only counts after a restart differs from the one in use."""
        return bool(rx_general.restart_needed(g))
