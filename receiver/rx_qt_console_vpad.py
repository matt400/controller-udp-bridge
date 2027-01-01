"""Receiver window: the Pads and players page: how many pads, the order of players, what a game sees, the driver (HIDMaestro)."""
from __future__ import annotations

import importlib
import threading

from rx_i18n import _
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

import rx_vpad
import rx_settings
import rx_hm
import rx_hm_update
import rx_update
import rx_winapi
from rx_config import C, MAX_PADS
from rx_qt_form import Choice, Fold, Row, Toggle, fit_width, page_body, section
from rx_qt_glyphs import KeyLabel
from rx_qt_number import NumberInput
from rx_qt_style import set_prop
from rx_qt_widgets import Combo, button
from rx_settings import PADS_COUNT, SLOT_GRACE_MS, UiConfig, VpadConfig
from rx_qt_console_util import TabBase


class VpadTab(TabBase):
    """The Pads and players page."""

    def _pads_page(self) -> QWidget:
        """The players, what a game sees, and the driver (folded: it takes care of itself; what is wrong with it shows on top)."""
        self.slot_count = NumberInput(1, MAX_PADS, plain=True)
        self.slot_row = Row(_("Ile padów może grać naraz"), "", self.slot_count)
        self.vpad_fixed = Toggle(_("Stałe miejsca graczy"), _("Ten sam pad jest zawsze graczem 1, bez względu na kolejność włączenia."))
        self.vpad_mode = Combo([("placeholder", _("Zajmij miejsce gracza 1")), ("hold", _("Poczekaj na pad 1 (do 6 s)"))])
        self.vpad_grace = NumberInput(SLOT_GRACE_MS[0] / 1000, SLOT_GRACE_MS[1] / 1000, 0.5, "s", 2, plain=True)
        self.vpad_mode.changed.connect(lambda _v: self._vpad_state())
        self.vpad_fixed.toggled.connect(lambda _on: self._vpad_state())
        self.vpad_mirror = Choice([(True, _("Taki jak w ręce")), (False, _("Zawsze DualSense"))])
        self.pads_mode = Combo([("dynamic", _("Podłączone i znane")), ("fixed", _("Stała liczba miejsc"))])
        self.pads_mode.changed.connect(lambda _v: self._pads_view_state())
        self.pads_count = NumberInput(*PADS_COUNT, plain=True)       # not capped by the running slots: Save would lower the stored number
        self.vpad_limits = KeyLabel("", "lead")
        set_prop(self.vpad_limits, "level", "warn")
        return page_body(_("Pady i gracze"), _("Ile padów może grać, w jakiej kolejności i jak widzą je gry."), self.vpad_limits,
                         section(_("Gracze"), self.slot_row, self.vpad_fixed,
                                 Row(_("Gdy gracz 2 włączy się pierwszy"), _("Miejsce gracza 1 musi być zajęte, żeby numery się zgadzały."),
                                     self.vpad_mode),
                                 self.g_game_profiles),
                         section(_("Jak gra widzi pada"),
                                 Row(_("Rodzaj pada w grze"), _("DualShock 4 jako DS4, Xbox i inne jako Xbox 360."), self.vpad_mirror),
                                 Row(_("Pasek padów w oknie"), _("Przygaszone to znane pady, które są teraz wyłączone."), self.pads_mode),
                                 Row(_("Ile miejsc pokazywać"), _("Działa przy stałej liczbie miejsc."), self.pads_count)),
                         self._driver_fold())

    def _driver_fold(self) -> Fold:
        """Timeouts and the driver; the buttons of a broken driver show only while they help."""
        self.vpad_dll = fit_width(QLineEdit(), 220)
        self.vpad_dll.setPlaceholderText(_("automatycznie"))
        self.vpad_auto = Toggle(_("Pobieraj sterownik padów sam"), _("HIDMaestro z GitHuba, wersja sprawdzona z tym programem."))
        self.vpad_auto.toggled.connect(lambda _on: self._vpad_state())
        self.vpad_check = button(_("Sprawdź teraz"))
        self.vpad_check.clicked.connect(lambda: self._hm_check())
        self.vpad_now = Row(_("Sterownik HIDMaestro"), "", self.vpad_check)
        self.vpad_net = button(_("Kopiuj polecenie"))
        self.vpad_net.clicked.connect(self._net_copy)
        self.vpad_net_row = Row(".NET 10", "", self.vpad_net)
        self._net_msg = ""
        self.vpad_deps = button(_("Zainstaluj"))
        self.vpad_deps.clicked.connect(self._deps_install)
        self.vpad_deps_row = Row(_("Biblioteki programu"), _("Sprawdzone wersje z listy receivera. Bez nich sterownik się nie uruchomi."),
                                 self.vpad_deps)
        self.vpad_admin = button(_("Uruchom ponownie"))
        self.vpad_admin.clicked.connect(self.elevate.emit)
        self.vpad_admin_row = Row(_("Uprawnienia administratora"), _("Sterownik działa tylko w programie uruchomionym jako administrator."),
                                  self.vpad_admin)
        self.vpad_restart = button("")
        self.vpad_restart.clicked.connect(self.restart.emit)
        self.vpad_restart_row = Row(_("Nowa wersja sterownika"), _("Pierwszy start instaluje ją, trwa to chwilę."), self.vpad_restart)
        self._deps_msg = ""
        self._deps_busy = False
        self._hm_busy = False
        self._hm_timer = QTimer(self, interval=500)
        self._hm_timer.timeout.connect(self._vpad_state)
        self.vpad_fold = Fold(_("Zaawansowane"),
                              Row(_("Ile czekać na pad 1"), _("Po tym czasie jego miejsce zajmuje pad zastępczy."), self.vpad_grace),
                              Row(_("Puść wciśnięte przyciski po ciszy"), _("Chroni przed „zawieszonym” przyciskiem, gdy sieć się zatnie."),
                                  self.g_stale),
                              Row(_("Odłącz pada od gry po ciszy"), _("Gra zobaczy wtedy odłączony pad."), self.g_unplug),
                              self.vpad_auto,
                              Row(_("Własny plik HIDMaestro.Core.dll"), _("Puste: używaj pobranego."), self.vpad_dll),
                              self.vpad_now, self.vpad_net_row, self.vpad_deps_row, self.vpad_admin_row, self.vpad_restart_row)
        return self.vpad_fold

    def _load_vpad(self, v: VpadConfig) -> None:
        """Fill the Pads tab from a VpadConfig."""
        self.vpad_dll.setText(v.hm_dll)
        self.vpad_fixed.setChecked(v.fixed_slots)
        self.vpad_mode.set_data(v.slot_mode)
        self.vpad_grace.setValue(v.slot_grace_ms / 1000)
        self.vpad_mirror.setChecked(v.mirror)
        self.vpad_auto.setChecked(v.hm_auto)
        self._load_slot_count(v)
        self._vpad_state()

    def _load_slot_count(self, v: VpadConfig) -> None:
        """Show the slot count: the saved one, or the running one (locked) when receiver.toml / --pads fixed it."""
        source = C.PADS_SOURCE
        self.slot_count.setValue(C.NUM_PADS if source else v.slot_count)
        self.slot_count.setEnabled(not source)
        self.slot_row.describe(
            _("Ustawione przez {source} - tutaj nie da się tego zmienić.").format(source=source) if source else
            _("Gry Xbox widzą najwyżej 4. Zmiana wymaga ponownego uruchomienia."))

    def _slots_changed(self, v: VpadConfig) -> bool:
        """True when the saved slot count is not the running one and a restart would apply it."""
        return not C.PADS_SOURCE and v.slot_count != C.NUM_PADS

    def _load_pads_view(self, ui: UiConfig) -> None:
        """Fill the "pads in the window" group from the UI settings (the count field only matters for the fixed mode)."""
        self.pads_mode.set_data(ui.pads_mode)
        self.pads_count.setValue(ui.pads_count)
        self._pads_view_state()

    def _pads_view_state(self) -> None:
        """The number of pads is asked for only in the fixed mode."""
        self.pads_count.setEnabled(self.pads_mode.currentData() == "fixed")

    def _hm_check(self) -> None:
        """Download the pinned HIDMaestro in the background if it is not on disk (minutes); the state is refreshed every 0.5 s.

        Looks for .NET 10 again too (installed by the user meanwhile): when it is there, the pads without a virtual pad retry.
        """
        def run() -> None:
            try:
                if rx_hm.need_dotnet() and rx_hm.recheck_dotnet():
                    self._net_msg = _("✓ .NET 10 zainstalowany - wirtualne pady powstają teraz")
                    rx_vpad.retry_failed()
                rx_hm_update.refresh()
            finally:
                self._hm_busy = False
        self._hm_busy = True                    # the timer goes on until the thread is done, also before the download itself starts
        threading.Thread(target=run, name="hidmaestro check", daemon=True).start()
        self._hm_timer.start()
        self._vpad_state()

    def _deps_install(self) -> None:
        """Install the locked dependencies (pythonnet is missing for this Python) in the background, then let the pads retry.

        The same hash-checked pip run as after an update (rx_update.pip_install_cmd), into the site-packages this receiver sees
        (-s: not the user's). Success is judged by pythonnet importing afterwards, not by pip's exit code alone.
        """
        def run() -> None:
            msg = rx_update.install_requirements()
            importlib.invalidate_caches()           # the new package folder must be found by the next import
            if rx_hm.pythonnet_missing():
                self._deps_msg = msg
            else:
                self._deps_msg = _("✓ Zależności zainstalowane - wirtualne pady powstają teraz")
                rx_vpad.retry_failed()
            self._deps_busy = False
        self._deps_busy = True
        self._deps_msg = _("Instalowanie zależności (pip)…")
        threading.Thread(target=run, name="pip install", daemon=True).start()
        self._hm_timer.start()
        self._vpad_state()

    def _net_copy(self) -> None:
        """Put the .NET 10 install command on the clipboard: the user runs it in an ordinary terminal (see rx_hm.DOTNET_CMD).

        The receiver does not run it: it is an administrator process, and winget sits in a folder any program of the user
        can change. "Check now" looks for .NET again once it is installed.
        """
        QApplication.clipboard().setText(rx_hm.DOTNET_CMD)
        self._net_msg = _("Skopiowano: {cmd} - wklej w zwykłym terminalu (bez administratora), potem „Sprawdź teraz”.").format(
            cmd=rx_hm.DOTNET_CMD)
        self._vpad_state()

    def _vpad_limits(self) -> None:
        """Say what HIDMaestro not working means: no virtual pad at all, and when the pads try again."""
        text = _("Dopóki HIDMaestro nie działa, gry nie widzą żadnego pada. Pad spróbuje ponownie przy następnym połączeniu "
                 "(albo od razu po pobraniu HIDMaestro / instalacji .NET 10).") if rx_vpad.no_hm_reason() else ""
        self.vpad_limits.setText(text)
        self.vpad_limits.setVisible(bool(text))

    def _vpad_state(self) -> None:
        """What works now: the kind of plugged pads.

        The HIDMaestro version (downloaded / newest / downloading / error), the reason for working without HIDMaestro, the
        restart-as-administrator button.
        """
        fixed = self.vpad_fixed.isChecked()
        self.vpad_mode.setEnabled(fixed)
        self.vpad_grace.setEnabled(fixed and self.vpad_mode.currentData() == "placeholder")
        lines: list[str] = []
        st = rx_hm_update.refresh_status() if not rx_hm_update.status.busy else rx_hm_update.status
        busy = self._hm_busy or st.busy
        lines += self._hm_download_lines(st, busy)
        if bad := rx_hm_update.bad_versions():
            lines.append(_("Wersje HIDMaestro, które nie zadziałały: {v}").format(v=", ".join(sorted(bad))))
        need_net = rx_hm.need_dotnet()
        net = self._net_lines(need_net)
        self.vpad_net_row.describe("\n".join(net) or _("Potrzebny sterownikowi. Zainstalowany."), "warn" if need_net else "")
        self.vpad_net.setEnabled(need_net)
        need_deps = rx_hm.pythonnet_missing()
        if self._deps_msg and (need_deps or self._deps_busy or self._deps_msg.startswith("✓")):
            lines.append(self._deps_msg)
        self.vpad_deps_row.setVisible(need_deps)
        self.vpad_deps.setEnabled(not self._deps_busy)
        busy = busy or self._deps_busy
        if not busy:
            self._hm_timer.stop()
        elif not self._hm_timer.isActive():
            self._hm_timer.start()
        self.vpad_check.setEnabled(not busy)
        self._vpad_limits()
        self._haptics_hm_state()
        self._touchpad_state()
        if over := rx_vpad.over_xinput():
            lines.append(_("Więcej niż 4 pady Xbox: gry XInput mogą nie widzieć któregoś z nich."))
        if why := rx_vpad.no_hm_reason():
            lines.append(why)
        need_admin = not rx_winapi.is_admin()
        if need_admin:
            lines.append(_("Receiver działa bez uprawnień administratora - HIDMaestro nie utworzy padów."))
        self.vpad_now.describe("\n".join(lines) or _("Zainstalowany i aktualny."), "warn" if need_admin or why or over else "")
        self.vpad_admin_row.setVisible(need_admin)
        again = rx_hm_update.restart_tag()
        self.vpad_restart_row.setVisible(bool(again))
        self.vpad_restart.setText(_("Uruchom z {v}").format(v=again))

    @staticmethod
    def _hm_download_lines(st: rx_hm_update.Status, busy: bool) -> list[str]:
        """The state of the HIDMaestro download worth a line: running, a newer version known, the last error."""
        if busy:
            return [_("HIDMaestro: sprawdzanie / pobieranie…")]
        lines = []
        if st.version and st.latest and rx_hm_update.version_tuple(st.latest) > rx_hm_update.version_tuple(st.version):
            lines.append(_("HIDMaestro {v} pobrany").format(v=st.version) + _(" (przypięta wersja: {v})").format(v=st.latest))
        if st.error:
            lines.append(_("Pobieranie HIDMaestro: {err}").format(err=st.error))
        return lines

    def _net_lines(self, need_net: bool) -> list[str]:
        """The .NET 10 line: the last message (copied command, found after a check), or that it is missing and how to get it."""
        if self._net_msg and (need_net or self._net_msg.startswith("✓")):
            return [self._net_msg]
        return [_("Brakuje .NET 10 - HIDMaestro go wymaga. Zainstaluj go poleceniem (przycisk niżej) albo ze strony {url}.").format(
            url=rx_hm.DOTNET_URL)] if need_net else []

    def _collect_vpad(self) -> VpadConfig:
        """-> the VpadConfig described by the Pads tab."""
        return VpadConfig(fixed_slots=self.vpad_fixed.isChecked(),
                          slot_mode=self.vpad_mode.currentData(), slot_grace_ms=round(self.vpad_grace.value() * 1000),
                          hm_dll=self.vpad_dll.text().strip(), hm_auto=self.vpad_auto.isChecked(), mirror=self.vpad_mirror.isChecked(),
                          # a locked field shows the toml / --pads value - the saved choice stays for when that is removed
                          slot_count=rx_settings.cur.vpad.slot_count if C.PADS_SOURCE else self.slot_count.value())
