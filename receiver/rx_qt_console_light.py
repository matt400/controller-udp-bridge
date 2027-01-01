"""Receiver window: the Lightbar and Wake-on-LAN tabs of the settings window."""
from __future__ import annotations

from typing import Any

from rx_i18n import _
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QLineEdit, QWidget

import rx_lightbar
import rx_settings
import rx_state as S
from rx_config import C
from rx_qt_form import Choice, Fold, Row, Toggle, fit_width, page_body, section
from rx_qt_number import NumberInput
from rx_qt_padscope import PadScope
from rx_settings import (DEFAULT_PAD, LOW_PCT, WOL_BUTTONS, WOL_HOLD_MS, LightbarConfig,
                         PadLight, WolConfig)
from rx_qt_console_util import TabBase


SCOPE_LIGHT = "scope_lightbar"       # receiver_ui.ini key: the entry picked last on the tab
COLOURS = {"#1e7bff": "Niebieski", "#22b04b": "Zielony", "#8b3fd9": "Fioletowy"}       # the samples besides the default one


class LightWolTabs(TabBase):
    """The Lightbar and Wake-on-LAN tabs of the settings window."""

    def _light_page(self) -> QWidget:
        """The colour of the light bar (per pad or for all) and the low battery warning."""
        self._lights: dict[str, PadLight] = {}
        self._color, self._light_key, self._loading = "", self._saved_scope(SCOPE_LIGHT), False
        self.light_scope = PadScope()
        self.light_scope.changed.connect(self._light_scope_changed)
        self.light_scope.reset.connect(self._reset_light_pad)
        self.light_mode = Choice([("solid", _("Stały kolor"), "light_solid"), ("battery", _("Stan baterii"), "light_battery")])
        self.light_mode.changed.connect(self._light_edited)
        default = rx_lightbar.rgb_hex(C.IDLE_RGB)
        self.light_color = Choice([("", f"[{default}]\u00a0" + _("Granatowy"))]
                                  + [(rgb, f"[{rgb}]\u00a0" + _(name)) for rgb, name in COLOURS.items()] + [("own", _("Własny…"))])
        self.light_color.changed.connect(self._colour_picked)
        self.light_game = Toggle(_("Gra może zmienić kolor"), _("Tylko w trakcie gry. Na pulpicie i w Steamie zostaje Twój kolor."))
        self.light_game.toggled.connect(self._light_edited)
        self.low_pct = NumberInput(*LOW_PCT, 5, "%", plain=True)
        self.light_blink = Toggle(_("Migaj na czerwono"), _("Także w grze."))
        self.light_blink.toggled.connect(self._light_edited)
        return page_body(_("Światło pada"), _("Kolor paska świetlnego i ostrzeżenie o słabej baterii."), self.light_scope,
                         section(_("Kolor"),
                                 Row(_("Co pokazuje światło"), _("Kolor baterii przechodzi od zielonego do czerwonego."), self.light_mode,
                                     stacked=True),
                                 Row(_("Kolor"), _("Działa przy stałym kolorze."), self.light_color), self.light_game),
                         section(_("Słaba bateria"),
                                 Row(_("Ostrzegaj poniżej"), _("Jeden próg dla wszystkich padów i wszystkich ostrzeżeń."), self.low_pct),
                                 self.light_blink, self.g_low_notify))

    def _light_scope_changed(self, key: str) -> None:
        """The user flipped "Default settings" or picked another pad on the Lightbar tab: remember it and show that entry."""
        self._remember_scope(SCOPE_LIGHT, key)
        self._pick_light_pad(key)

    def _load_light(self, cfg: LightbarConfig) -> None:
        """Fill the Lightbar tab from a LightbarConfig.

        The pad list (connected pads, remembered ones) and the values of the entry that was picked last.
        """
        self.low_pct.setValue(cfg.low_pct)
        self._lights = dict(cfg.pads)
        # reopening the window keeps the entry that was picked last (it would look like its setting was lost otherwise)
        self.light_scope.set_pads(self._scope_items(self._lights), self._saved_scope(SCOPE_LIGHT, self._light_key))
        self._pick_light_pad(self.light_scope.key())

    def _pick_light_pad(self, key: str) -> None:
        """Show the lightbar settings of the chosen entry (a pad without its own one shows the defaults); loading is not an edit."""
        self._light_key = key
        light = self._lights.get(key) or self._lights.get(DEFAULT_PAD) or PadLight()
        self._loading = True
        self.light_mode.set_data(light.mode)
        self.light_blink.setChecked(light.blink)
        self.light_game.setChecked(light.game)
        self._set_color(light.color, store=False)
        self._loading = False
        self.light_scope.show_state(key in self._lights)
        self._light_enable()

    def _reset_light_pad(self) -> None:
        """Drop the chosen pad's own lightbar entry: it uses the defaults again."""
        key = self._light_key
        if key != DEFAULT_PAD:
            self._lights.pop(key, None)
            self._pick_light_pad(key)

    def _light_enable(self) -> None:
        """The colour counts only in the solid mode."""
        self.light_color.setEnabled(self.light_mode.currentData() == "solid")

    def _set_color(self, hex_color: str, store: bool = True) -> None:
        """Show the chosen colour ("" = the default of receiver.toml); ``store=False`` skips recording the edit."""
        self._color = hex_color
        known = hex_color in self.light_color.buttons
        self.light_color.buttons["own"].label(_("Własny…") if known else f"[{hex_color}]\u00a0" + _("Własny…"))
        self.light_color.set_data(hex_color if known else "own")
        if store:
            self._light_edited()
            self.setProperty("cdirty", True)         # the Console layout warns about unsaved changes (rx_qt_cdlg)

    def _colour_picked(self, key: object) -> None:
        """A sample was chosen, or "own": then the colour dialog opens (closed without a colour = the one from before)."""
        if key != "own":
            self._set_color(str(key))
            return
        self._pick_color()
        self._set_color(self._color, store=False)

    def _pick_color(self) -> None:
        """Open the colour dialog and apply the picked colour."""
        start = QColor(*(rx_lightbar.hex_rgb(self._color) if self._color else C.IDLE_RGB))
        c = QColorDialog.getColor(start, self, _("Kolor światła"))
        if c.isValid():
            self._set_color(c.name())

    def _light_edited(self, *_args: Any) -> None:
        """Record the edited fields under the current entry: for a pad without one this is the copy of the defaults plus the change."""
        if self._loading:
            return
        key = self._light_key
        self._lights[key] = PadLight(mode=self.light_mode.currentData(), color=self._color,
                                     blink=self.light_blink.isChecked(), game=self.light_game.isChecked())
        self.light_scope.show_state(True)
        self._light_enable()

    def _wake_page(self) -> QWidget:
        """Waking the computer from the pad: the switch, the buttons and the time; the addresses are folded."""
        self.wol_on = Toggle(_("Pad może obudzić komputer"), _("Nadajnik wysyła sygnał, gdy komputer nie odpowiada."))
        first = ("options", "triangle", "square", "circle", "cross", "l1", "r1")
        self.wol_btn = Choice([(b, f"[{b}]") for b in (*first, *(b for b in WOL_BUTTONS if b not in first))], pad=8)
        self.wol_hold = NumberInput(WOL_HOLD_MS[0] / 1000, WOL_HOLD_MS[1] / 1000, 0.5, "s", 2, plain=True)
        self.wol_mac, self.wol_bcast = fit_width(QLineEdit(), 220), fit_width(QLineEdit(), 220)
        for field in (self.wol_mac, self.wol_bcast):
            field.setPlaceholderText(_("automatycznie"))
        self.wol_mac_row = Row(_("Adres MAC komputera"), _("Puste: nadajnik zapamięta go sam."), self.wol_mac)
        self.wol_bcast_row = Row(_("Adres rozgłoszeniowy (broadcast)"), _("Puste: nadajnik wyliczy go sam."), self.wol_bcast)
        self.wol_fold = Fold(_("Zaawansowane"), self.wol_mac_row, self.wol_bcast_row)
        return page_body(_("Budzenie komputera"), _("Włącz uśpiony lub wyłączony komputer przyciskami na padzie (Wake-on-LAN)."),
                         section(_("Budzenie z pada"), self.wol_on, Row(_("Przytrzymaj [PS] i"), _("Oba przyciski naraz."), self.wol_btn),
                                 Row(_("Jak długo trzymać"), _("Dłużej oznacza mniej przypadkowych pobudek."), self.wol_hold)),
                         self.wol_fold)

    def _load_wol(self, w: WolConfig) -> None:
        """Fill the Wake-on-LAN tab from a WolConfig."""
        self.wol_on.setChecked(w.enabled)
        self.wol_btn.set_data(w.button)
        self.wol_hold.setValue(w.hold_ms / 1000)
        self.wol_mac.setText(w.mac)
        self.wol_bcast.setText(w.bcast)
        self._wol_seen()

    def _wol_seen(self) -> None:
        """What the sender detected by itself (the build3 packet): in the empty fields, a missing MAC as a warning."""
        seen = S.sender_wol
        mac, bcast = seen if seen else ("", "")
        self.wol_mac.setPlaceholderText(mac or _("automatycznie"))
        self.wol_bcast.setPlaceholderText(bcast or _("automatycznie"))
        missing = seen is not None and not mac
        self.wol_mac_row.describe(_("Nadajnik jeszcze go nie zna. Wpisz go albo uruchom ten program, gdy nadajnik działa.") if missing else
                                  _("Puste: nadajnik zapamięta go sam."), "warn" if missing else "")

    def _collect_wol(self) -> WolConfig:
        """-> WolConfig, or a ValueError naming the field."""
        try:
            mac = rx_settings.WolConfig.V["mac"](self.wol_mac.text().strip())
        except ValueError:
            raise ValueError(_("Zły adres MAC - wpisz np. aa:bb:cc:dd:ee:ff albo zostaw puste.")) from None
        try:
            bcast = rx_settings.WolConfig.V["bcast"](self.wol_bcast.text().strip())
        except ValueError:
            raise ValueError(_("Zły adres broadcast - wpisz np. 192.168.1.255 albo zostaw puste.")) from None
        return WolConfig(enabled=self.wol_on.isChecked(), mac=mac, bcast=bcast, button=self.wol_btn.currentData(),
                         hold_ms=round(self.wol_hold.value() * 1000))
