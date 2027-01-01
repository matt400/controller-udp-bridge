"""Receiver: the settings (the gear icon, or the tray): a page of the main window, in full screen a window of its own.

Twelve tabs, in a column on the left (horizontal text, one under another):

  Console mode  the pad button is chosen by pressing it on the pad (rx_console.arm_capture), the audio devices are a list of
                active Windows outputs (rx_audio, Refresh); "Test" switches the console mode on for a few seconds
                with the values from the window (not saved yet) and returns to extend by itself
  Mouse         who serves the touchpad (receiver / HIDMaestro driver, rx_ptp), cursor sensitivity and click stabilisation
  Master        the master pad, features only for it, "PS + button" actions (rx_settings.MasterConfig, rx_master)
  Lightbar      the colour when a game set nothing (solid / by battery) and low battery blinking - per pad (MAC)
                or the default for all; the low battery threshold (the same drives the warning on the pad card)
  Haptics and speaker  intensities, game haptics, the pad's speaker and its equalizer - per pad or the default
  Wake-on-LAN   PS + button held on the pad when the receiver does not answer -> the sender wakes the PC; the MAC
                and broadcast typed in or automatic (detected by the sender - shown here)
  Pads          which pad cards the window shows (connected and known / a fixed number, rx_settings.UiConfig); virtual pads:
                HIDMaestro (download, the path to HIDMaestro.Core.dll, .NET 10, state), the kind of pad, the fixed order of players
                (rx_settings.VpadConfig, rx_vpad); without administrator rights - a restart as administrator
  Sender        the sender's own settings, changed over the network (rx_qt_sendercfg), including its update channel
  General       the receiver.toml options: update channel, PS shortcuts, confirmations, game profiles, silence timeouts, scrolling,
                the pad / DSU ports and addresses, window start options (rx_settings.GeneralConfig, rx_general)
  Window        the screen the window appears on (receiver_ui.ini, MainWindow.place_on_screen)
  Backups       copies of the settings files (settings.json, remap.json, pads.json, ...) from updates (rx_backup): restore (two clicks,
                then a receiver restart) or make a copy now
  Security      the HMAC key and the hardening of the receiver folder (rx_security)

"Save": mouse, master, lightbar, Wake-on-LAN, pads and most General options take effect at once (settings.json, no restart). A console
mode change, a new language or a General option that needs a restart (ports, addresses, window start) saves console.json and asks
the window owner to restart the receiver (the saved signal) - after the restart
startup_mode applies as with autostart.

ConsoleSettings itself holds the dialog, the Console / Mouse / Master / Window tabs and Save; the other tabs are mixins in their own
modules (rx_qt_console_vpad, _general, _haptics, _light, _safety; rx_qt_console_util has the shared base and helpers).
"""
import queue
import threading
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Any, TypeAlias

from rx_i18n import _
from PySide6.QtCore import QPoint, QRect, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QHideEvent, QPixmap, QShowEvent
from PySide6.QtWidgets import (QApplication, QDialog, QGridLayout, QHBoxLayout, QLayout, QPlainTextEdit, QVBoxLayout, QWidget)
from shiboken6 import isValid

import rx_audio
import rx_console
import rx_i18n
import rx_vpad
import rx_hm
import rx_pairing
import rx_ptp
import rx_settings
import rx_state as S
from rx_buttons import LABELS
from rx_config import C
from rx_console import DEFAULT_APPS, MINIMIZE_TARGETS, STARTUP_MODES, ConsoleConfig
from rx_display import DPI_VALUES
from rx_i18n import LANGS
from rx_qt_icons import icon
from rx_qt_screenpick import ScreenPicker
from rx_qt_screens import FIT_MARGIN, parse_size
from rx_qt_sendercfg import SenderCfgPanel
from rx_qt_style import set_prop
from rx_qt_number import NumberInput
from rx_qt_widgets import (Combo, SideTabs, SliderRow, ToggleRow, button, group, icon_label, input_items,
                           label, left, note, option, show_notes)
from rx_settings import (ABSENT, COMBO_BUTTONS, MASTER_ACTIONS, MASTER_FEATURES, MOUSE_LIMITS, TOUCHPAD_ENGINES,
                         HapticsConfig, LightbarConfig,
                         MasterConfig, MouseConfig, SpeakerConfig, UiConfig)
from rx_qt_console_general import GeneralTab
from rx_qt_console_haptics import HapticsTab
from rx_qt_console_light import LightWolTabs
from rx_qt_console_safety import SafetyTabs
from rx_qt_console_util import page, wrap
from rx_qt_console_vpad import VpadTab


AudioListing: TypeAlias = tuple[int, list[str], Exception | None]     # (generation, output names, error) from a listing thread

CAPTURE_TIMEOUT_MS = 15000
AUDIO_POLL_MS = 30       # how often the window looks for the result of a running audio listing
NO_AUDIO = "— nie zmieniaj dźwięku —"
TV_RESOLUTIONS = ((0, 0), (1920, 1080), (2560, 1440), (3840, 2160))
WINDOW_RESOLUTIONS = ((1280, 720), (1366, 768), (1600, 900), (1920, 1080), (2560, 1440))   # presets for the window size
STARTUP_LABELS = {"extend": "Rozszerz: oba ekrany aktywne", "internal": "Tylko monitor"}
MINIMIZE_LABELS = {"receiver": "Okno receivera", "desktop": "Pulpit", "steam": "Steam Big Picture"}
PREF_SIZE = QSize(1060, 780)  # the settings window size on a big screen (a smaller screen -> a smaller one, with scrolling)
FRAME_GUESS = QSize(16, 40)   # the Windows frame and title bar, before the window is shown


class ConsoleSettings(SafetyTabs, VpadTab, GeneralTab, HapticsTab, LightWolTabs, QDialog):
    """The settings dialog: tabs built by the _*_tab methods, the Test / Cancel / Save row and the status line."""
    saved = Signal()            # console.json saved - the window owner restarts the receiver
    elevate = Signal()          # Pads: restart the receiver as administrator (HIDMaestro)
    restart = Signal()          # Pads: restart the receiver to load another HIDMaestro version (a newer one, or the rollback)
    applied = Signal()          # mouse / master saved and in effect (no restart) - the window refreshes the pad cards
    dismissed = Signal()        # Cancel in the embedded form: the window goes back to the pad view
    captured = Signal(str)      # the button name from the network thread (Qt queues it to the window thread)

    def __init__(self, parent: QWidget | None = None, embedded: bool = False, lazy: bool = False) -> None:
        """Create the dialog: the capture timer (a pad button pick times out), the captured signal hookup and the tabs.

        ``embedded``: a page of the main window (PC mode) instead of a window of its own - no frame, no placement.
        ``lazy``: only the empty shell now; the tabs are built one per build_next() call (the window does that while idle),
        finish() builds whatever is left. The form is complete - and usable - only after that.
        """
        super().__init__(parent)
        self.embedded = embedded
        self.restarting = False             # a backup was restored: the receiver restarts in a moment
        self.setObjectName("root")
        self.setWindowTitle(_("Ustawienia"))
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        else:
            self.setMinimumWidth(720)
            self.resize(PREF_SIZE)
        self._frame: QSize | None = None    # the window frame (title bar), known after the first showing
        # the main window's receiver_ui.ini: remembers which pad / "Default settings" entry the per-pad tabs showed last
        ui = getattr(parent, "settings", None)
        self._ui: QSettings | None = ui if isinstance(ui, QSettings) else None
        self.toggle_button = ConsoleConfig().toggle_button
        self.captured.connect(self._on_captured)
        self._cap_timer = QTimer(self, singleShot=True, interval=CAPTURE_TIMEOUT_MS)
        self._cap_timer.timeout.connect(self._stop_capture)
        # a child timer, not singleShot: open_settings may delete this window before the test is over
        self._test_timer = QTimer(self, singleShot=True, interval=int((rx_console.TEST_S + 5) * 1000))
        self._test_timer.timeout.connect(lambda: self.test_btn.setEnabled(True))
        self._audio_gen = 0         # the newest audio listing; an older one that finishes late is dropped
        self._audio_err = False     # the status line shows the audio listing error (only that one is cleared by a later listing)
        self._audio_results: queue.SimpleQueue[AudioListing] = queue.SimpleQueue()     # from the listing threads (refresh_async)
        self._audio_timer = QTimer(self, interval=AUDIO_POLL_MS)
        self._audio_timer.timeout.connect(self._poll_outputs)
        self._build()
        if not lazy:
            self.finish()

    # ---------- building ----------
    def _build(self) -> None:
        """The layout and the tab widget; the pages and the bottom row are queued as steps (build_next / finish).

        Building all twelve tabs is about 1300 widgets and takes a noticeable moment; as steps the window can make them
        while nothing happens, a tab at a time, so the first opening is instant. The steps keep the old creation order
        (tabs, then the Test / Cancel / Save row), which is also the keyboard focus order.
        """
        self._root_lay = lay = QVBoxLayout(self)
        lay.setContentsMargins(*((0, 0, 0, 0) if self.embedded else (18, 12, 18, 12)))
        lay.setSpacing(8)
        self.tabs = SideTabs()
        lay.addWidget(self.tabs, 1)
        self._steps: list[Callable[[], object]] = [
            lambda: self.tabs.addTab(page(self._console_tab()), icon("tv"), _("Tryb konsoli")),
            lambda: self.tabs.addTab(page(self._mouse_tab()), icon("mouse"), _("Mysz")),
            lambda: self.tabs.addTab(page(self._master_tab()), icon("crown"), _("Master")),
            lambda: self.tabs.addTab(page(self._light_tab()), icon("lightbar"), _("Lightbar")),
            lambda: self.tabs.addTab(page(self._haptics_tab()), icon("rumble"), _("Haptyka i głośnik")),
            self._wol_step,
            lambda: self.tabs.addTab(page(self._vpad_tab()), icon("ps"), _("Pady")),
            self._sender_step,
            self._general_step,
            lambda: self.tabs.addTab(page(self._window_tab()), icon("window"), _("Okno")),
            lambda: self.tabs.addTab(page(self._backup_tab()), icon("backup"), _("Kopie")),
            lambda: self.tabs.addTab(page(self._security_tab()), icon("shield"), _("Bezpieczeństwo")),
            self._button_row,
        ]

    def _wol_step(self) -> None:
        """The Wake-on-LAN tab (kept: Save jumps to it on an address error)."""
        self.wol_page = page(self._wol_tab())
        self.tabs.addTab(self.wol_page, icon("wake"), _("Wake-on-LAN"))

    def _sender_step(self) -> None:
        """The Sender tab (its panel is kept: reload / save talk to it)."""
        self.sender_cfg = SenderCfgPanel()
        self.tabs.addTab(page(self.sender_cfg.sections()), icon("phone"), _("Nadajnik"))

    def _general_step(self) -> None:
        """The General tab (kept: Save jumps to it on a parse error)."""
        self.general_page = page(self._general_tab())
        self.tabs.addTab(self.general_page, icon("gear"), _("Ogólne"))

    def _button_row(self) -> None:
        """The bottom row: Test (console tab only), the hint / status line, Cancel and Save."""
        self.status = label("", wrap=True)      # in the button row - a separate line left an empty strip above Save
        self.test_btn = button(_("Przetestuj"))
        self.test_btn.setIcon(icon("tv"))
        self.test_btn.setToolTip(_("Włącza tryb konsoli na kilka sekund z wartościami z tego okna, potem wraca do trybu rozszerzonego"))
        self.test_btn.clicked.connect(self._test)
        self.cancel_btn = cancel = button(_("Anuluj"))
        cancel.clicked.connect(self._cancel)
        self.save_btn = button(_("Zapisz"), primary=True)
        self.save_btn.clicked.connect(self._save)
        # the options' explanations are tooltips; this line says so, and gives way to a status message
        self.hint = label(_("Opisy opcji: najedź na wiersz, aby zobaczyć wyjaśnienie."), "dim")
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.test_btn)
        row.addWidget(self.hint)
        row.addWidget(self.status, 1)
        row.addWidget(cancel)
        row.addWidget(self.save_btn)
        self._root_lay.addLayout(row)
        self.tabs.currentChanged.connect(lambda i: self.test_btn.setVisible(i == 0))

    def build_next(self) -> bool:
        """Build the next queued part (a tab or the button row); True while more remain."""
        if self._steps:
            self._steps.pop(0)()
            if not self._steps:
                self._done()
        return bool(self._steps)

    def finish(self) -> None:
        """Build everything still queued (the form is needed now)."""
        while self.build_next():
            pass

    def built(self) -> bool:
        """Whether every tab and the button row exist."""
        return not self._steps

    def _done(self) -> None:
        """The last part was built: the window form turns its descriptions into lines."""
        if not self.embedded:
            show_notes(self)        # a pad cannot hover: the window form keeps the descriptions as lines
            self.hint.setText("")   # ... so nothing has to be hovered over

    def _console_tab(self) -> list[QWidget | QLayout]:
        """The Console mode tab.

        The toggle button pick, the double click interval, auto-OFF, auto-ON, the TV / audio, and the program list that
        blocks switching in a game.
        """
        self.pick = button("", small=True)
        self.pick.clicked.connect(self._toggle_capture)
        self.pick_icon = label("")
        self.pick_name = label("", "val")
        self.pick_name.setProperty("cvalue", True)         # the Console layout shows it as the value of the pick button's row
        pick = QHBoxLayout()
        pick.setSpacing(8)
        pick.addWidget(self.pick_icon)
        pick.addWidget(self.pick_name, 1)
        pick.addWidget(self.pick)
        self.dbl = NumberInput(rx_console.MIN_DOUBLE_CLICK_MS, 2000, 50, "ms", presets=(300, 400, 600))
        self.timeout = NumberInput(5, 3600, 5, "s", presets=(30, 60, 300))
        self.auto_on = ToggleRow(_("Włącz po połączeniu pada master (bez mastera: pierwszego pada)"))
        self.auto_on.setIcon(icon("crown"))
        switching = group(_("PRZEŁĄCZANIE"),
                          note(_("Podwójne kliknięcie wybranego przycisku pada przełącza ekran i dźwięk między monitorem "
                                  "a telewizorem. Brak sygnału z pada przez ustawiony czas wraca do trybu rozszerzonego (oba ekrany).")),
                          option(_("Przycisk pada (podwójne kliknięcie)"), wrap(pick)),
                          option(_("Odstęp między kliknięciami"), self.dbl),
                               option(_("Auto-OFF po braku sygnału z pada"), self.timeout),
                          self.auto_on,
                          note(_("Wyłączasz go tym samym podwójnym kliknięciem; zostaje wyłączony do następnego połączenia mastera.")))

        self.tv_res = Combo(_res_items(TV_RESOLUTIONS))
        self.tv_scale = Combo([(v, f"{v} %" if v else _("— bez zmiany —")) for v in (0, *DPI_VALUES)])
        self.tv, self.pc = Combo(), Combo()
        refresh = button(_("Odśwież listę urządzeń"), small=True)
        refresh.clicked.connect(lambda: self.refresh_async())     # clicked passes `checked` - not as a device
        self.startup = Combo([(m, _(STARTUP_LABELS[m])) for m in STARTUP_MODES])
        self.tv_screen = ScreenPicker()
        tv = group(_("TELEWIZOR I DŹWIĘK"),
                   option(_("Ekran trybu konsoli (po włączeniu zostaje tylko on)"), self.tv_screen, stacked=True),
                   option(_("Rozdzielczość TV po włączeniu"), self.tv_res), option(_("Skalowanie TV"), self.tv_scale),
                   option(_("Dźwięk po włączeniu (TV)"), self.tv),
                   option(_("Dźwięk po wyłączeniu (komputer)"), self.pc),
                   left(refresh),
                   option(_("Ekran przy starcie receivera"), self.startup))

        self.minimize = ToggleRow(_("Minimalizacja gry z pada"))
        self.minimize.setIcon(icon("tv"))
        self.min_target = Combo([(t, _(MINIMIZE_LABELS[t])) for t in MINIMIZE_TARGETS])
        self.minimize.toggled.connect(self.min_target.setEnabled)
        minimize = group(_("MINIMALIZACJA GRY"),
                         note(_("Przy włączonym trybie konsoli podwójne kliknięcie touchpada (pady bez touchpada: "
                                 "Share / View) minimalizuje grę i pokazuje wybrany ekran; to samo ponownie wraca do gry. "
                                 "Kto może: Ustawienia → Master.")),
                         self.minimize,
                         option(_("Zamiast gry pokaż"), self.min_target))

        self.keyboard = ToggleRow(_("Klawiatura ekranowa w polach tekstowych"))
        keyboard = group(_("KLAWIATURA EKRANOWA"),
                         note(_("Przy włączonym trybie konsoli klawiatura sterowana padem pojawia się, gdy fokus trafi do pola "
                                 "tekstowego (pulpit, przeglądarka), i znika, gdy je opuści.")),
                         self.keyboard)

        self.apps = QPlainTextEdit()
        self.apps.setFixedHeight(120)
        apps_reset = button(_("Przywróć domyślną listę"), small=True)
        apps_reset.setProperty("cedits", True)             # the Console layout: pressing it leaves unsaved changes
        apps_reset.clicked.connect(lambda: self.apps.setPlainText("\n".join(DEFAULT_APPS)))
        games = group(_("BLOKADA W GRZE"),
                      note(_("Przełączanie działa tylko, gdy na pierwszym planie jest jeden z tych programów (jeden w linii) - "
                              "w grze podwójne kliknięcie nic nie robi, a włączenie po połączeniu mastera czeka na wyjście z gry. "
                              "Pusta lista = bez blokady.")),
                      option(_("Dozwolone programy (pulpit, Steam, launchery)"), self.apps, stacked=True),
                      left(apps_reset))
        self.console_view = Combo([("console", _("Console (duże elementy, sterowanie padem)")), ("pc", _("PC (mysz)")),
                                   ("keep", _("Bez zmiany układu"))])
        view = group(_("WIDOK OKNA"),
                     note(_("Jaki widok przyjmuje okno, gdy tryb konsoli (TV) się włącza. Po wyłączeniu wraca do poprzedniego. "
                             "Widok można zmienić w każdej chwili: plakietką PC / Console (mysz) albo zakładką System.")),
                     option(_("Przy włączeniu trybu konsoli"), self.console_view))
        restart_note = label(_("Zmiana trybu konsoli lub języka uruchamia receiver od nowa (pady na chwilę znikną). Niezapisane "
                       "zmiany profilu (Zapisz w oknie głównym) zostaną utracone."), "dim", wrap=True)
        return [switching, view, tv, minimize, keyboard, games, restart_note]

    def _mouse_tab(self) -> list[QWidget | QLayout]:
        """The Mouse tab: cursor sensitivity and the click stabilisation sliders (ranges shared with settings.json)."""
        lim = MOUSE_LIMITS                  # the same ranges as settings.json - saving does not clip values
        self.sens = SliderRow(_("Czułość kursora"), *lim["sens"], 0.05, "x")
        self.freeze = SliderRow(_("Kursor stoi po wciśnięciu i puszczeniu kliku"), *lim["click_freeze_ms"], 10, "ms")
        self.rewind = SliderRow(_("Cofnij ruch sprzed kliknięcia (docisk palca przesuwa kursor)"), *lim["click_rewind_ms"], 5, "ms")
        self.drag = SliderRow(_("Przeciąganie z wciśniętym klikiem zaczyna się po (jednostki touchpada)"), *lim["drag_threshold"], 5)
        dflt = button(_("Domyślne"), small=True)
        dflt.setProperty("cedits", True)
        dflt.clicked.connect(lambda: self._load_mouse(MouseConfig(sens=C.MOUSE_SENS)))
        self.tp_engine = Combo([(k, _(v)) for k, v in TOUCHPAD_ENGINES.items()])
        self.tp_engine.changed.connect(lambda _v: self._touchpad_state())
        self.tp_note = label("", wrap=True)
        set_prop(self.tp_note, "level", "warn")
        self.tp_info = label(_("Kursor, stuknięcia, przewijanie i gesty obsługuje Windows: Ustawienia → Bluetooth i urządzenia "
                               "→ Touchpad. Poniższe suwaki i PS + ↑ / ↓ dotyczą tylko obsługi receivera."), "dim", wrap=True)
        engine = group(_("OBSŁUGA TOUCHPADA"), option(_("Touchpad w trybie myszy obsługuje"), self.tp_engine),
                       self.tp_note, self.tp_info)
        cursor = group(_("KURSOR"),
                       note(_("Touchpad jako mysz (PS + klik touchpada przełącza). Zmiany działają od razu po zapisie.")),
                       self.sens)
        click = group(_("KLIKNIĘCIE"), self.freeze, self.rewind, self.drag,
                      note(_("0 ms wyłącza daną poprawkę. Gdy kursor wciąż ucieka przy kliknięciu - zwiększ oba czasy; "
                              "gdy przeciąganie (np. okna) rusza za późno - zmniejsz ostatni suwak.")))
        self._own_mouse_widgets: tuple[QWidget, ...] = (cursor, click, dflt)
        return [engine, cursor, click, left(dflt)]

    def _touchpad_state(self) -> None:
        """Warn about what does not work and grey what has no effect.

        Without HIDMaestro the pad does not move the cursor; when only the driver's touchpad failed, the receiver's own mouse works.
        The driver cannot be picked without HIDMaestro; a stored "driver" choice stays changeable. The sliders are grey only
        while the driver really would serve the touchpad.
        """
        why, text = rx_vpad.no_hm_reason(), _("Pad nie steruje kursorem. Powód: {why}")
        if not why and rx_hm.find_dll(self.vpad_dll.text().strip()) is None:
            why = _("brak HIDMaestro.Core.dll")
        driver = self.tp_engine.currentData() == "driver"
        if not why and driver:
            why, text = rx_ptp.error, _("Sterownik HIDMaestro jest niedostępny - touchpad obsługuje receiver. Powód: {why}")
        self.tp_engine.setEnabled(not why or driver)
        self.tp_note.setText("⚠  " + text.format(why=why) if why else "")
        self.tp_note.setVisible(bool(why))
        self.tp_info.setVisible(driver and not why)
        for w in self._own_mouse_widgets:
            w.setEnabled(not (driver and not why))

    def _window_tab(self) -> list[QWidget | QLayout]:
        """The Window tab: the screen to open on, window / full screen, and the language."""
        self.screen_box = Combo()
        self.win_mode = Combo([("maximized", _("Okno na cały ekran roboczy"), "window"),
                               ("size", _("Okno o wybranej rozdzielczości"), "window"),
                               ("full", _("Pełny ekran (F11)"), "fullscreen")])
        self.win_mode.changed.connect(lambda _v: self._window_state())
        self.win_res = Combo(_res_items(WINDOW_RESOLUTIONS))
        self.lang = Combo(list(LANGS.items()))
        window = group(_("OKNO"),
                       option(_("Ekran, na którym pojawia się okno DualSense bridge"), self.screen_box),
                       note(_("Okno otwiera się (z ikony w zasobniku, przy starcie) na środku wybranego ekranu. Gdy tego "
                               "ekranu nie ma (np. monitor wyłączony w trybie konsoli), okno zostaje na dostępnym ekranie.")),
                       option(_("Wygląd okna"), self.win_mode),
                       option(_("Rozdzielczość okna"), self.win_res))
        lang = group(_("JĘZYK"), option(_("Język"), self.lang),
                     note(_("Zmiana języka działa po restarcie receivera.")))
        return [window, lang]

    def _load_window(self, owner: Any) -> None:
        """Fill the window mode and resolution from the main window (a size dragged by hand stays on the list)."""
        size = owner.window_size() if hasattr(owner, "window_size") else QSize(*WINDOW_RESOLUTIONS[0])
        res = (size.width(), size.height())
        self.win_res.set_items(_res_items((*WINDOW_RESOLUTIONS, *(() if res in WINDOW_RESOLUTIONS else (res,)))))
        self.win_res.set_data("{}x{}".format(*res))
        if getattr(owner, "fullscreen", lambda: False)():
            self.win_mode.set_data("full")
        else:
            self.win_mode.set_data(owner.window_mode() if hasattr(owner, "window_mode") else "maximized")
        self._window_state()

    def _chosen_size(self) -> QSize:
        """The resolution picked in the list."""
        size = parse_size(self.win_res.currentData())
        return size or QSize(*WINDOW_RESOLUTIONS[0])

    def _window_state(self) -> None:
        """The resolution list matters only for the fixed-size window mode."""
        self.win_res.setEnabled(self.win_mode.currentData() == "size")

    def _load_screens(self) -> None:
        """Fill the screen choice with the connected screens (and the stored one if it is not connected now)."""
        from PySide6.QtGui import QGuiApplication
        from rx_qt_screens import screens
        owner = self.owner()
        cur = owner.screen_choice() if hasattr(owner, "screen_choice") else ""
        items: list[tuple[Any, ...]] = [("", _("Tam, gdzie okno było ostatnio"))]       # (key, label[, icon])
        for n, (key, sc) in enumerate(screens(), 1):
            g = sc.geometry()
            model = " ".join(x for x in (sc.manufacturer(), sc.model()) if x).strip()
            prim = _("  · główny") if sc is QGuiApplication.primaryScreen() else ""
            items.append((key, _("Ekran {n}: {name}  ({w}×{h}){prim}").format(
                n=n, name=model or sc.name() or key, w=g.width(), h=g.height(), prim=prim), "window"))
        if cur and cur not in [it[0] for it in items]:
            items.append((cur, _("{key} (teraz niepodłączony)").format(key=cur), "window"))
        self.screen_box.set_items(items)
        self.screen_box.set_data(cur)

    def _master_tab(self) -> list[QWidget | QLayout]:
        """The Master tab: the master pad, claiming with PS + R3, the master-only features.

        The behaviour without a master and the PS + button actions.
        """
        self.master_pad = Combo()
        self._master_touched = False
        self.master_pad.changed.connect(lambda _v: setattr(self, "_master_touched", True))
        self.claim = ToggleRow(_("Przejęcie na padzie: PS + R3 przez {s} s").format(s=_claim_s()))
        self.claim.setIcon(icon("r3"))
        who = group(_("PAD MASTER"),
                    note(_("Master to jeden pad z dodatkowymi uprawnieniami (np. gdy grają dzieci). Szybka zmiana: korona na karcie "
                            "pada w oknie głównym albo przytrzymanie PS + R3 na padzie, gdy master nie jest połączony.")),
                    option(_("Pad master"), self.master_pad),
                    self.claim)

        self.features = {}
        boxes = []
        for k, (text, ic) in MASTER_FEATURES.items():
            cb = ToggleRow(_(text))
            cb.setIcon(icon(ic))
            self.features[k] = cb
            boxes.append(cb)
        self.absent = Combo([(k, _(v)) for k, v in ABSENT.items()])
        rights = group(_("TYLKO MASTER MOŻE"), *boxes, option(_("Gdy master nie jest podłączony"), self.absent))

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.actions = {}
        for r, (k, (text, hold)) in enumerate(MASTER_ACTIONS.items()):
            combo = Combo([("", "—"), *input_items(COMBO_BUTTONS)])
            combo.setFixedWidth(96)
            what = label(_(text) + (_("  (przytrzymaj)") if hold else ""), wrap=True)
            combo.setProperty("ccaption", what.text())     # the Console layout's row: the action, without the texts around it
            plus = label("+")
            for lb in (plus, what):
                lb.setProperty("cskip", True)
            self.actions[k] = combo
            grid.addWidget(icon_label("ps"), r, 0)
            grid.addWidget(plus, r, 1)
            grid.addWidget(combo, r, 2)
            grid.addWidget(what, r, 3)
        grid.setColumnStretch(3, 1)
        actions = group(_("AKCJE: PS + PRZYCISK"), grid,
                        note(_("Przycisk z kombinacji nie trafia do gry. Akcje z dopiskiem \"przytrzymaj\" wymagają trzymania ok. 1 s "
                                "(krótka wibracja = trzymaj dalej). Wyłączenie PC daje 10 s na \"shutdown /a\".")))
        return [who, rights, actions]

    # ---------- data ----------
    def _cancel(self) -> None:
        """Cancel: close the window, or (embedded) ask the main window to go back to the pad view."""
        if self.embedded:
            self.dismissed.emit()
        else:
            self.close()

    def present(self) -> None:
        """Show the window; a freshly opened one holds the running configuration's values (not a previous, cancelled edit).

        Embedded, the main window shows the page itself (``dismissed`` / its settings button bring it back); here only the values
        are loaded.
        """
        if self.embedded:
            self.reload()
            return
        if not self.isVisible():
            self.reload()
            self._fit()
        self.show()
        if self._frame is None:
            self._fit()                     # the first opening: the real window frame is known only now
        self.raise_()
        self.activateWindow()

    def _fit(self) -> None:
        """Centre on the main window's screen and fully inside the work area (without the taskbar).

        A fixed size cannot work: 860x780 on 1080p with 150 % scaling (720 px of height) would put the Save buttons under
        the taskbar. The window frame (the title bar) is known only after showing - remembered, so later openings place the
        window once, before showing it (without moving a visible window).
        """
        if self.isVisible():
            self._frame = self.frameGeometry().size() - self.geometry().size()
        frame = self._frame if self._frame is not None else FRAME_GUESS
        owner = self.owner()
        scr = (owner.screen() if owner is not None else None) or self.screen() or QApplication.primaryScreen()
        area = scr.availableGeometry()
        size = PREF_SIZE.boundedTo(area.size() - frame - QSize(FIT_MARGIN, FIT_MARGIN)).expandedTo(self.minimumSizeHint())
        size = size.boundedTo(area.size() - frame)
        if size != self.size():
            self.resize(size)
        g = QRect(QPoint(0, 0), size + frame)
        g.moveCenter(area.center())
        pos = QPoint(max(g.left(), area.left()), max(g.top(), area.top()))
        if pos != self.pos():
            self.move(pos)

    def reload(self) -> None:
        """Reload every tab from the running configuration (used when the window opens)."""
        self.save_btn.setEnabled(not self.restarting)
        self._load_screens()
        self._load_backups()
        self._load_mouse(rx_settings.cur.mouse)
        self.tp_engine.set_data(rx_settings.cur.mouse.engine)
        self._load_master(rx_settings.cur.master)
        self._load_light(rx_settings.cur.lightbar)
        self._load_haptics(rx_settings.cur.haptics, rx_settings.cur.speaker)
        self._load_wol(rx_settings.cur.wol)
        self._load_vpad(rx_settings.cur.vpad)
        self._load_general(rx_settings.cur.general)
        self.sender_cfg.load(rx_settings.cur.sender)
        self._safety_state()
        self._safety_timer.start()
        cfg = rx_console.ctl.cfg if rx_console.ctl else ConsoleConfig()
        self.set_button(cfg.toggle_button)
        self.dbl.setValue(cfg.double_click_ms)
        self.timeout.setValue(cfg.timeout_s)
        self.startup.set_data(cfg.startup_mode)
        self.tv_screen.load(cfg.tv_screen)
        self.auto_on.setChecked(cfg.auto_on_master)
        self.minimize.setChecked(cfg.minimize)
        self.min_target.set_data(cfg.minimize_target)
        self.min_target.setEnabled(cfg.minimize)
        self.keyboard.setChecked(cfg.keyboard)
        res = (cfg.tv_width, cfg.tv_height) if cfg.tv_width and cfg.tv_height else (0, 0)
        extra = () if res in TV_RESOLUTIONS else (res,)     # typed by hand in console.json - stays on the list
        self.tv_res.set_items(_res_items((*TV_RESOLUTIONS, *extra)))
        self.tv_res.set_data("{}x{}".format(*res))
        self.tv_scale.set_data(cfg.tv_scale)
        self.apps.setPlainText("\n".join(cfg.allowed_apps))
        owner = self.owner()
        self._load_window(owner)
        self.load_ui(rx_settings.cur.ui)
        self.pick.setEnabled(rx_console.ctl is not None)
        self.refresh_async(cfg.audio_tv, cfg.audio_pc)
        self._status("")

    def load_ui(self, ui: UiConfig) -> None:
        """Fill the window preferences that the Console layout also changes on its own page (saved there at once)."""
        self.lang.set_data(ui.lang)
        self._load_pads_view(ui)
        self.console_view.set_data(ui.console_view)

    def refresh(self, tv: str | None = None, pc: str | None = None) -> None:
        """Read the active audio outputs.

        A device chosen earlier that is absent now (e.g. the TV is off) stays on the list as "unavailable", so that saving
        does not lose it.
        """
        tv = self.tv.currentData() if tv is None else tv
        pc = self.pc.currentData() if pc is None else pc
        self._audio_gen += 1                # a listing still running in the background is now stale
        self._audio_timer.stop()
        try:
            names = [name for _, name in rx_audio.list_outputs()]
            err = None
        except Exception as e:      # noqa: BLE001 - any audio backend failure is shown, not fatal
            names, err = [], e
        self._show_outputs(tv, pc, names, err)

    def refresh_async(self, tv: str | None = None, pc: str | None = None) -> None:
        """refresh() without blocking the window: the COM enumeration (can take a while, e.g. a TV that is waking up) runs in a thread.

        The thread only fills a queue that a timer of this window empties. It must not emit a signal of the window: the window
        may be deleted (settings opened in the other form, the receiver exits) in the middle of the emit, and what that raises
        varies (RuntimeError, TypeError).

        `tv` / `pc` (the saved devices when the window opens) are put on the lists at once: a save before the result arrives
        reads the lists, and an empty one would clear the setting. The result then fills in the rest around whatever is
        chosen by that time.
        """
        for combo, saved in ((self.tv, tv), (self.pc, pc)):
            if saved is not None:
                combo.set_items([("", _(NO_AUDIO)), *([(saved, saved)] if saved else [])])
                combo.set_data(saved)
        self._audio_gen += 1
        gen, results = self._audio_gen, self._audio_results

        def run() -> None:
            try:
                names, err = [name for _, name in rx_audio.list_outputs()], None
            except Exception as e:      # noqa: BLE001 - reported in the window like in refresh()
                names, err = [], e
            results.put((gen, names, err))

        threading.Thread(target=run, name="audio outputs", daemon=True).start()
        self._audio_timer.start()

    def _poll_outputs(self) -> None:
        """Take what the audio listing threads left; the timer runs until the newest listing is in."""
        while not self._audio_results.empty():          # only this thread takes, so get() cannot block
            self._outputs_ready(self._audio_results.get())

    def _outputs_ready(self, result: AudioListing) -> None:
        """An audio listing thread finished: show the result, unless a newer listing was started meanwhile."""
        gen, names, err = result
        if gen == self._audio_gen:
            self._audio_timer.stop()
            self._show_outputs(self.tv.currentData(), self.pc.currentData(), names, err)

    def _show_outputs(self, tv: str | None, pc: str | None, names: list[str], err: Exception | None) -> None:
        """Fill both audio combos (or show the error); a device chosen earlier but absent stays as "unavailable"."""
        if err is None:
            if self._audio_err:                # a listing that finishes late must not wipe an unrelated message (a save error)
                self._status("")
        else:
            self._status(_("Nie można odczytać urządzeń audio: {err} (pip install pycaw)").format(err=repr(err)), "bad")
        self._audio_err = err is not None
        for combo, current in ((self.tv, tv), (self.pc, pc)):
            items = [("", _(NO_AUDIO)), *((n, n) for n in names)]
            if current and current not in names:
                items.append((current, _("{name} (niedostępne)").format(name=current)))
            combo.set_items(items)
            combo.set_data(current or "")

    def _load_mouse(self, m: MouseConfig) -> None:
        """Fill the Mouse tab from a MouseConfig (the engine is loaded separately: "Default" keeps it)."""
        self.sens.set(m.sens)
        self.freeze.set(m.click_freeze_ms)
        self.rewind.set(m.click_rewind_ms)
        self.drag.set(m.drag_threshold)

    def _load_master(self, m: MasterConfig) -> None:
        """Fill the Master tab from a MasterConfig; the pad list holds the identified pads and the configured one."""
        items: list[tuple[Any, ...]] = [("", _("— brak mastera (każdy pad może wszystko) —"))]     # (key, label[, icon])
        known = {""}
        for i in range(C.NUM_PADS):
            key = S.profile_key(i)
            # only a pad with an identifier (MAC) - a "slotN" key would be lost once the identifier arrives
            if key in known or not ((S.pad_id[i] and (S.alive[i] or S.want[i].is_set())) or key == m.pad):
                continue
            known.add(key)
            items.append((key, _("Pad {n}  ·  {key}").format(n=i + 1, key=key), "crown" if key == m.pad else None))
        if m.pad not in known:
            items.append((m.pad, _("{key}  (niepodłączony)").format(key=m.pad), "crown"))
        self.master_pad.set_items(items)
        self.master_pad.set_data(m.pad)
        self._master_touched = False          # the master list touched in this window (the changed signal - from the user only)
        self.claim.setChecked(m.claim_hold)
        for k, cb in self.features.items():
            cb.setChecked(k in m.only_master)
        self.absent.set_data(m.when_absent)
        for k, combo in self.actions.items():
            combo.set_data(m.actions.get(k, ""))

    def collect_settings(self) -> rx_settings.Settings:
        """-> the Settings described by the window (mouse, master, language, pad cards, lightbar, Wake-on-LAN, pads).

        The log settings stay as they are.
        """
        mouse = MouseConfig(sens=round(self.sens.value(), 2), click_freeze_ms=round(self.freeze.value()),
                            click_rewind_ms=round(self.rewind.value()), drag_threshold=round(self.drag.value()),
                            engine=self.tp_engine.currentData())
        # a master left unchanged in this window stays the current one: the crown on the pad card or PS + R3 while Settings is open
        # must not be undone by Save (e.g. when only the mouse is changed)
        pad = (self.master_pad.currentData() or "") if self._master_touched else rx_settings.cur.master.pad
        master = MasterConfig(pad=pad, when_absent=self.absent.currentData(),
                              only_master=tuple(k for k, cb in self.features.items() if cb.isChecked()),
                              actions={k: c.currentData() or "" for k, c in self.actions.items()},
                              claim_hold=self.claim.isChecked())
        ui = replace(rx_settings.cur.ui, lang=self.lang.currentData(), pads_mode=self.pads_mode.currentData(),
                     pads_count=self.pads_count.value(), console_view=self.console_view.currentData())
        return rx_settings.Settings(mouse, master, ui,
                                    LightbarConfig(low_pct=self.low_pct.value(), pads=dict(self._lights)),
                                    self._collect_wol(), rx_settings.cur.log, self._collect_vpad(),
                                    HapticsConfig(pads=dict(self._haptics)), SpeakerConfig(pads=dict(self._speaker)),
                                    self.sender_cfg.collect(), self._collect_general())

    def collect(self) -> ConsoleConfig:
        """-> the ConsoleConfig described by the Console mode tab."""
        return ConsoleConfig(toggle_button=self.toggle_button, double_click_ms=self.dbl.value(),
                             audio_tv=self.tv.currentData() or "", audio_pc=self.pc.currentData() or "",
                             timeout_s=self.timeout.value(), startup_mode=self.startup.currentData(),
                             tv_screen=self.tv_screen.value(),
                             **dict(zip(("tv_width", "tv_height"), map(int, self.tv_res.currentData().split("x")), strict=True)),
                             tv_scale=self.tv_scale.currentData(), auto_on_master=self.auto_on.isChecked(),
                             minimize=self.minimize.isChecked(), minimize_target=self.min_target.currentData(),
                             keyboard=self.keyboard.isChecked(),
                             allowed_apps=tuple(dict.fromkeys(x.strip().lower() for x in self.apps.toPlainText().splitlines()
                                                              if x.strip())))

    # ---------- pad button ----------
    def set_button(self, name: str) -> None:
        """Show the chosen toggle button (name and icon) and leave the capture state."""
        self.toggle_button = name
        self.pick_name.setText(_(LABELS.get(name, name)))
        self.pick_icon.setPixmap(_hidpi(name, 26))
        self.pick.setText(_("Wybierz na padzie"))
        set_prop(self.pick, "armed", False)

    def _toggle_capture(self) -> None:
        """Start waiting for a pad button press (with a timeout), or cancel the wait."""
        if self._cap_timer.isActive():
            self._stop_capture()
            return
        if rx_console.ctl is None:                           # console mode not started (no settings loaded yet)
            return
        rx_console.ctl.arm_capture(self.captured.emit)       # called from the network thread; emit is safe between threads
        self._cap_timer.start()
        self.pick.setText(_("Naciśnij przycisk na padzie… (klik = anuluj)"))
        set_prop(self.pick, "armed", True)

    def _stop_capture(self) -> None:
        """Stop waiting for a pad button and restore the button caption."""
        self._cap_timer.stop()
        if rx_console.ctl:
            rx_console.ctl.cancel_capture()
        self.set_button(self.toggle_button)

    def _on_captured(self, name: str) -> None:
        """A pad button arrived from the network thread: take it as the toggle button (only while still waiting)."""
        if self._cap_timer.isActive():                       # a late signal after cancelling changes nothing
            self._cap_timer.stop()
            self.set_button(name)
            self.setProperty("cdirty", True)                 # the Console layout warns about unsaved changes (rx_qt_cdlg)

    # ---------- actions ----------
    def _test(self) -> None:
        """The Test button: switch the console mode on for a few seconds with the values in the window."""
        if rx_console.ctl is None:
            self._status(_("Tryb konsoli nie działa w tym uruchomieniu."), "bad")
            return
        rx_console.ctl.test(self.collect())
        self._status(_("Test: TV i dźwięk TV na {s} s, potem powrót do trybu rozszerzonego.").format(
            s=f"{rx_console.TEST_S:.0f}"), "ok")
        self.test_btn.setEnabled(False)
        self._test_timer.start()

    def _save(self) -> None:
        """Validate and save everything.

        Settings.json (in effect at once) and, when the console mode or the language changed, console.json plus a restart
        request. Nothing while a restored backup waits for its restart: it would be overwritten.
        """
        if self.restarting:
            return
        try:
            general = self._collect_general()
            if general.in_port == general.dsu_port:          # one of the two servers could not start
                raise ValueError(_("Port pada i port serwera DSU muszą być różne."))
        except ValueError as e:
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.general_page))
            self._status(str(e), "bad")
            return
        try:
            new = self.collect_settings()
        except ValueError as e:
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.wol_page))
            self._status(str(e), "bad")
            return
        used = [b for b in new.master.actions.values() if b]
        if len(used) != len(set(used)):
            self.tabs.setCurrentIndex(2)
            self._status(_("Ten sam przycisk przypisano do dwóch akcji mastera."), "bad")
            return
        try:
            rx_settings.save(new, C.SETTINGS_PATH)
        except OSError as e:
            self._status(_("Nie udało się zapisać {path}: {err}").format(path=C.SETTINGS_PATH, err=e), "bad")
            return
        lang_changed = new.ui.lang != rx_i18n.lang         # the running one: a restart that did not come is asked for again
        # a socket address / port, a window start option or the slot count
        restart_changed = self._restart_changed(new.general) or self._slots_changed(new.vpad)
        rx_settings.apply(new)
        self._master_touched = False         # saved: a master claimed on the pad from now on is the current one again
        self.sender_cfg.send_dropped()
        self._apply_window(self.owner())
        self.applied.emit()
        cfg = self.collect()
        running = rx_console.ctl.cfg if rx_console.ctl else None
        if cfg == running and not lang_changed and not restart_changed:    # nothing that needs a restart changed
            self._stop_capture()
            self._status(_("✓ Zapisano - działa od razu."), "ok")
            return
        try:
            rx_console.save(cfg, C.CONSOLE_PATH)
        except OSError as e:
            self._status(_("Nie udało się zapisać {path}: {err}").format(path=C.CONSOLE_PATH, err=e), "bad")
            return
        self._stop_capture()
        self._status("")                     # an earlier failed Save no longer holds
        self.saved.emit()

    def _apply_window(self, owner: Any) -> None:
        """Save: hand the screen, the size and full screen to the main window."""
        if hasattr(owner, "set_screen_choice"):
            # both setters re-place the window and raise it, so call them only for what actually changed
            screen = self.screen_box.currentData() or ""
            mode = self.win_mode.currentData()
            full = mode == "full"
            if screen != owner.screen_choice():
                owner.set_screen_choice(screen)
            if not full and (mode != owner.window_mode() or self._chosen_size() != owner.window_size()):
                owner.set_window_mode(mode, self._chosen_size())
            if full != owner.fullscreen():
                owner.set_fullscreen(full)

    def owner(self) -> Any:
        """The main window: the parent of the dialog form, the window holding the page when embedded."""
        return self.window() if self.embedded else self.parentWidget()

    def _status(self, text: str, level: str = "") -> None:
        """Show a status message with a level style."""
        self.status.setText(text)
        self.hint.setVisible(not text)
        set_prop(self.status, "level", level)

    def showEvent(self, e: QShowEvent) -> None:
        """Shown again without a reload (the window came back from the tray): the timers hideEvent stopped go on."""
        super().showEvent(e)
        if self.built():
            self.sender_cfg.start()
            self._vpad_state()                # restarts its timer while a download or an install runs
            self._safety_state()
            self._safety_timer.start()

    def hideEvent(self, e: QHideEvent) -> None:
        """On hiding: stop a pad button capture, the refresh timers (HIDMaestro, Security, Sender) and a running pairing."""
        super().hideEvent(e)
        # nothing runs yet in a form still being built in the background (the main window was minimised right after startup), and
        # a page that hides while the window is being destroyed has no children left
        if not isValid(self._cap_timer) or not self.built():
            return
        if self._cap_timer.isActive():
            self._stop_capture()
        self._hm_timer.stop()
        self._safety_timer.stop()
        self.sender_cfg.stop()
        if rx_pairing.active():           # a pairing must not keep the pads blocked after the window is gone
            self._pair_stop()

def _res_items(resolutions: Iterable[tuple[int, int]]) -> list[tuple[str, str]]:
    """Combo items ("WxH" value, "W × H" text) for the TV resolutions; (0, 0) means unchanged."""
    return [("{}x{}".format(*r), f"{r[0]} × {r[1]}" if r[0] else _("— bez zmiany —")) for r in resolutions]

def _claim_s() -> str:
    """The master claim hold time in seconds as text (imported lazily)."""
    import rx_master
    return f"{rx_master.CLAIM_S:g}"


def _hidpi(name: str, size: int) -> QPixmap:
    """A pad icon pixmap rendered for a 2x device pixel ratio."""
    from rx_qt_icons import pixmap
    pm = pixmap(name, size * 2)
    pm.setDevicePixelRatio(2)
    return pm
