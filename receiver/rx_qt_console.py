"""Receiver: the settings (the gear icon, or the tray): a page of the main window, in full screen a window of its own.

Eleven categories in a column at the left, in three groups:

  From the couch   Console mode (rx_qt_console_mode), Waking the computer
  Pads             Pads and players, Master and shortcuts, Touchpad and mouse, Pad light, Vibration and sound (the last two per pad)
  Program          Window and start, Updates and backups, Network and security, Sender (the sender's own settings, rx_qt_sendercfg)

Under the page a bar counts the unsaved changes and holds "Undo" and "Save". "Save" puts everything in effect at once - settings.json,
console.json (rx_console.Console.reconfigure) and what the sender keeps - except a new language and the options that count only at a
start (ports, addresses, window start, the number of pads): for those it asks the window owner to restart the receiver (``saved``).

ConsoleSettings holds the window, the Master and Touchpad pages, loading, Undo and Save; the other pages are mixins in their own
modules (rx_qt_console_mode, _vpad, _general, _haptics, _light, _safety; rx_qt_console_util has what they share).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields, is_dataclass, replace
from typing import Any

from PySide6.QtCore import QPoint, QRect, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QHideEvent, QShowEvent
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QVBoxLayout, QWidget
from shiboken6 import isValid

import rx_console
import rx_hm
import rx_i18n
import rx_pairing
import rx_ptp
import rx_settings
import rx_state as S
import rx_vpad
from rx_config import C
from rx_console import ConsoleConfig
from rx_i18n import _
from rx_qt_console_general import GeneralTab
from rx_qt_console_haptics import HapticsTab
from rx_qt_console_light import LightWolTabs
from rx_qt_console_mode import CAPTURE_TIMEOUT_MS, ConsoleModeTab, res_items
from rx_qt_console_safety import SafetyTabs
from rx_qt_console_vpad import VpadTab
from rx_qt_form import PAGE_W, Choice, Fold, NavTabs, Row, Slider, Toggle, page_body, section
from rx_qt_glyphs import ICONS, KeyLabel
from rx_qt_screens import FIT_MARGIN, parse_size
from rx_qt_sendercfg import SenderCfgPanel
from rx_qt_style import px, set_prop
from rx_qt_widgets import Combo, button
from rx_settings import (COMBO_BUTTONS, MASTER_ACTIONS, MASTER_FEATURES, MOUSE_LIMITS, HapticsConfig, LightbarConfig, MasterConfig,
                         MouseConfig, SpeakerConfig, UiConfig)

WINDOW_RESOLUTIONS = ((1280, 720), (1600, 900), (1920, 1080), (2560, 1440))   # presets for the window size
PREF_SIZE = QSize(1200, 860)  # the settings window size on a big screen (a smaller screen -> a smaller one, with scrolling)
FRAME_GUESS = QSize(16, 40)   # the Windows frame and title bar, before the window is shown
CHANGES_MS = 300              # how often the bar counts the unsaved changes while the settings are open
MESSAGE_MS = 8000             # how long a message stays in the bar before the count is back
ACTION_TEXT = {"pause": ("[PS] + … pauzuje grę", "Wysyła Esc."), "close_game": ("[PS] + … zamyka grę", "Przytrzymaj około 1 s."),
               "swap": ("[PS] + … zamienia graczy 1 i 2", "Gdy grają dwa pady."),
               "sleep": ("[PS] + … usypia komputer", "Przytrzymaj około 1 s."),
               "shutdown": ("[PS] + … wyłącza komputer", "Przytrzymaj około 1 s. Masz 10 s na anulowanie.")}
FEATURE_TEXT = {"console": ("Tryb konsoli", "Przełączanie obrazu i dźwięku."), "minimize": ("Chowanie gry", "Podwójny klik touchpada."),
                "keyboard": ("Klawiatura ekranowa", "Pisanie padem."),
                "actions": ("Skróty [PS] + przycisk", "Pauza, zamknięcie gry, uśpienie."),
                "ps_hold": ("Przytrzymanie [PS]", "Game Bar albo Big Picture."), "ps_game": ("[PS] w grze i w Steamie", "Menu i nakładka."),
                "screenshot": ("Zrzut ekranu", "[PS] + [share]."), "profile": ("Zmiana profilu", "[PS] + [lr]."),
                "mouse": ("Touchpad jako mysz", "[PS] + klik touchpada."), "sens": ("Szybkość kursora", "[PS] + [ud], w trybie myszy."),
                "vpad": ("Zmiana rodzaju pada w grze", "[PS] + [ud]."), "triggers": ("Efekty spustów", "Opór, klik i drgania."),
                "haptics": ("Wibracje HD z gry", "Dokładna haptyka DualSense."), "speaker": ("Głośnik pada", "Dźwięk gry w padzie.")}


def differences(a: Any, b: Any) -> int:
    """How many single values differ between two settings objects (dataclasses, dictionaries, plain values)."""
    if is_dataclass(a) and type(a) is type(b):
        return sum(differences(getattr(a, f.name), getattr(b, f.name)) for f in fields(a))
    if isinstance(a, dict) and isinstance(b, dict):
        return sum(differences(a[k], b[k]) if k in a and k in b else 1 for k in {**a, **b})
    return int(a != b)


def changes_text(n: int) -> str:
    """The bar's text for ``n`` unsaved changes (Polish has three plural forms)."""
    if not n:
        return _("Brak niezapisanych zmian")
    few = n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14)
    return (_("{n} zmiana do zapisania") if n == 1 else _("{n} zmiany do zapisania") if few else _("{n} zmian do zapisania")).format(n=n)


class ConsoleSettings(ConsoleModeTab, SafetyTabs, VpadTab, GeneralTab, HapticsTab, LightWolTabs, QDialog):
    """The settings: the pages built by the _*_page methods and the bar with the count of changes, Undo and Save."""
    saved = Signal()            # saved, and something counts only after a restart - the window owner restarts the receiver
    elevate = Signal()          # Pads: restart the receiver as administrator (HIDMaestro)
    restart = Signal()          # Pads: restart the receiver to load another HIDMaestro version (a newer one, or the rollback)
    applied = Signal()          # saved and in effect (no restart) - the window refreshes the pad cards
    dismissed = Signal()        # the embedded form wants to be left: the window goes back to the pad view
    captured = Signal(str)      # the button name from the network thread (Qt queues it to the window thread)

    def __init__(self, parent: QWidget | None = None, embedded: bool = False, lazy: bool = False) -> None:
        """Create the window: the capture timer (a pad button pick times out), the captured signal hookup and the pages.

        ``embedded``: a page of the main window (PC mode) instead of a window of its own - no frame, no placement.
        ``lazy``: only the empty shell now; the pages are built one per build_next() call (the window does that while idle),
        finish() builds whatever is left. The form is complete - and usable - only after that.
        """
        super().__init__(parent)
        self.embedded = embedded
        self.restarting = False             # a backup was restored: the receiver restarts in a moment
        self.setObjectName("root")
        self.setWindowTitle(_("Ustawienia"))
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
            self.setMinimumWidth(px(420))       # fixed: the window must not change its smallest size with a text in here
        else:
            self.setMinimumWidth(720)
            self.resize(PREF_SIZE)
        self._frame: QSize | None = None    # the window frame (title bar), known after the first showing
        # the main window's receiver_ui.ini: remembers which pad / "All pads" entry the per-pad pages showed last
        ui = getattr(parent, "settings", None)
        self._ui: QSettings | None = ui if isinstance(ui, QSettings) else None
        self._init_console()
        self.captured.connect(self._on_captured)
        self._cap_timer = QTimer(self, singleShot=True, interval=CAPTURE_TIMEOUT_MS)
        self._cap_timer.timeout.connect(self._stop_capture)
        # a child timer, not singleShot: open_settings may delete this window before the test is over
        self._test_timer = QTimer(self, singleShot=True, interval=int((rx_console.TEST_S + 5) * 1000))
        self._test_timer.timeout.connect(self._test_over)
        self._base: tuple[Any, ...] | None = None        # the values as loaded or saved: what the changes are counted from
        self._after_save = False                         # nothing was changed since Save
        self._message_timer = QTimer(self, singleShot=True, interval=MESSAGE_MS)
        self._message_timer.timeout.connect(lambda: self._status(""))
        self._changes_timer = QTimer(self, interval=CHANGES_MS)
        self._changes_timer.timeout.connect(self._count_changes)
        self._build()
        if not lazy:
            self.finish()

    # ---------- building ----------
    def _build(self) -> None:
        """The layout and the category column; the pages and the bottom bar are queued as steps (build_next / finish).

        Building all pages takes a noticeable moment; as steps the window can make them while nothing happens, a page at a time, so
        the first opening is instant. The steps keep the order of the categories, which is also the keyboard focus order.
        """
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabs = NavTabs()
        lay.addWidget(self.tabs)
        self._steps: list[Callable[[], object]] = [
            self._shared_controls,
            lambda: self._page("console", self._console_page(), _("Tryb konsoli"), _("Z kanapy")),
            lambda: self._page("wake", self._wake_page(), _("Budzenie komputera")),
            lambda: self._page("pads", self._pads_page(), _("Pady i gracze"), _("Pady")),
            lambda: self._page("master", self._master_page(), _("Master i skróty")),
            lambda: self._page("touch", self._touch_page(), _("Touchpad i mysz")),
            lambda: self._page("light", self._light_page(), _("Światło pada")),
            lambda: self._page("feel", self._feel_page(), _("Wibracje i dźwięk pada")),
            lambda: self._page("win", self._window_page(), _("Okno i start"), _("Program")),
            lambda: self._page("upd", self._updates_page(), _("Aktualizacje i kopie")),
            lambda: self._page("net", self._network_page(), _("Sieć i bezpieczeństwo")),
            lambda: self._page("sender", self.sender_cfg.page(), _("Nadajnik")),
            self._bottom_bar,
        ]

    def _shared_controls(self) -> None:
        """Controls that one section of the settings has on several pages."""
        self._general_controls()
        self.sender_cfg = SenderCfgPanel()

    def _page(self, key: str, page: QWidget, name: str, group: str = "") -> None:
        """Add a category; ``group`` starts a new group. The pages are kept as ``<key>_page`` (Save and links jump to them)."""
        if group:
            self.tabs.add_group(group)
        setattr(self, f"{key}_page", page)
        self.tabs.add(page, ICONS[key], name)

    def _bottom_bar(self) -> None:
        """The bar under the page: how many changes wait (or a message), Undo and Save."""
        foot = QWidget()
        foot.setObjectName("formfoot")
        foot.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        inner = QWidget()
        inner.setMaximumWidth(px(PAGE_W))
        self.count_note, self.status = KeyLabel(changes_text(0), "save"), KeyLabel("", "save")
        self.status.hide()
        for note in (self.count_note, self.status):
            note.setMinimumWidth(px(60))                   # a long message wraps: it must not make the window wider
        self.undo_btn = button(_("Cofnij zmiany"))
        self.undo_btn.clicked.connect(self._undo)
        self.save_btn = button(_("Zapisz"), primary=True)
        self.save_btn.clicked.connect(self._save)
        row = QHBoxLayout(inner)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(8))
        row.addWidget(self.count_note, 1)
        row.addWidget(self.status, 1)
        row.addSpacing(px(12))
        row.addWidget(self.undo_btn)
        row.addWidget(self.save_btn)
        outer = QHBoxLayout(foot)
        outer.setContentsMargins(px(32), px(14), px(32), px(14))
        outer.addWidget(inner, 1000)
        outer.addStretch(1)
        self.tabs.side.addWidget(foot)

    def build_next(self) -> bool:
        """Build the next queued part (a page or the bar); True while more remain."""
        if self._steps:
            self._steps.pop(0)()
        return bool(self._steps)

    def finish(self) -> None:
        """Build everything still queued (the form is needed now)."""
        while self.build_next():
            pass

    def built(self) -> bool:
        """Whether every page and the bar exist."""
        return not self._steps

    def _touch_page(self) -> QWidget:
        """The touchpad as a mouse: who serves it, the cursor and the scrolling, and the fixes for a click (folded)."""
        lim = MOUSE_LIMITS                  # the same ranges as settings.json - saving does not clip values
        self.tp_engine = Choice([("receiver", _("Ten program")), ("driver", "Windows")])
        self.tp_engine.changed.connect(lambda _v: self._touchpad_state())
        self.sens = Slider(_("Szybkość kursora"), _("Zmienisz ją też na padzie: [PS] + [ud]."), *lim["sens"], 0.05, "×")
        self.freeze = Slider(_("Zatrzymaj kursor przy kliknięciu"), _("Kursor stoi chwilę po wciśnięciu i puszczeniu."),
                             *lim["click_freeze_ms"], 10, "ms")
        self.rewind = Slider(_("Cofnij ruch tuż przed kliknięciem"), _("Docisk palca lekko przesuwa kursor. To go cofa."),
                             *lim["click_rewind_ms"], 5, "ms")
        self.drag = Slider(_("Przeciąganie zaczyna się po ruchu o"), _("Większa wartość: mniej przypadkowych przeciągnięć."),
                           *lim["drag_threshold"], 5)
        self.tp_note = KeyLabel("", "lead")
        set_prop(self.tp_note, "level", "warn")
        self._own_mouse_widgets: tuple[QWidget, ...] = (self.sens, self.g_scroll, self.g_natural, self.freeze, self.rewind, self.drag)
        return page_body(_("Touchpad i mysz"), _("Touchpad pada może ruszać kursorem. Włączasz to przez [PS] + klik touchpada."),
                         self.tp_note,
                         section(_("Kursor i przewijanie"),
                                 Row(_("Kto obsługuje touchpad"),
                                     _("Windows ma własne gesty i ustawienia touchpada. Suwaki z tej strony wtedy nie działają."),
                                     self.tp_engine),
                                 self.sens, self.g_scroll,
                                 Row(_("Kierunek przewijania"), _("Lewa strzałka to palce, prawa to treść na ekranie."), self.g_natural,
                                     stacked=True)),
                         Fold(_("Zaawansowane"), self.freeze, self.rewind, self.drag, hint=_("gdy kursor ucieka przy klikaniu")))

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
        self.tp_note.setText(text.format(why=why) if why else "")
        self.tp_note.setVisible(bool(why))
        for w in self._own_mouse_widgets:
            w.setEnabled(not (driver and not why))

    def _load_window(self, owner: Any) -> None:
        """Fill the window mode and resolution from the main window (a size dragged by hand stays on the list)."""
        size = owner.window_size() if hasattr(owner, "window_size") else QSize(*WINDOW_RESOLUTIONS[0])
        res = (size.width(), size.height())
        self.win_res.set_items(res_items((*WINDOW_RESOLUTIONS, *(() if res in WINDOW_RESOLUTIONS else (res,)))))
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
        from rx_qt_screens import screens
        owner = self.owner()
        cur = owner.screen_choice() if hasattr(owner, "screen_choice") else ""
        items: list[tuple[Any, ...]] = [("", _("Tam, gdzie ostatnio"))]       # (key, label[, icon])
        for n, (key, sc) in enumerate(screens(), 1):
            at = next((x for x in self.screens if x.here and x.box[:2] == (sc.geometry().x(), sc.geometry().y())), None)
            items.append((key, at.name if at is not None else f"{sc.model() or sc.name() or key} ({n})"))
        if cur and cur not in [it[0] for it in items]:
            items.append((cur, _("{key} (teraz niepodłączony)").format(key=cur)))
        self.screen_box.set_items(items)
        self.screen_box.set_data(cur)

    def _master_page(self) -> QWidget:
        """The master pad, what the PS button does, and who may use what."""
        self.master_pad = Combo()
        self._master_touched = False
        self.master_pad.changed.connect(lambda _v: setattr(self, "_master_touched", True))
        self.absent = Choice([("all", _("Mogą wszystko")), ("nobody", _("Tylko grać"))])
        self.claim = Toggle(_("Przejęcie roli na padzie"),
                            _("Przytrzymaj [PS] + [r3] przez {s} s, gdy master jest wyłączony.").format(s=_claim_s()))
        keys: list[str] = [b for b in ("options", "triangle", "square", "circle", "cross", "l1", "r1") if b in COMBO_BUTTONS]
        keys += [b for b in COMBO_BUTTONS if b not in keys]
        self.actions = {k: Choice([("", _("Nie używaj")), *((b, f"[{b}]") for b in keys)], pad=8) for k in MASTER_ACTIONS}
        self.features = {k: Choice([(False, _("Każdy pad")), (True, _("Tylko master"))]) for k in MASTER_FEATURES}
        return page_body(_("Master i skróty"), _("Master to jeden pad z dodatkowymi prawami, na przykład gdy grają dzieci."),
                         section(_("Pad master"),
                                 Row(_("Który pad jest masterem"), _("Możesz też kliknąć koronę na karcie pada."), self.master_pad),
                                 Row(_("Gdy master jest wyłączony"), _("Co mogą wtedy pozostałe pady."), self.absent), self.claim),
                         section(_("Przycisk [PS]"),
                                 Row(_("Przytrzymanie [PS]"), _("Otwiera wybrane okno."), self.g_ps_hold),
                                 Row(_("[PS] + [share]"), _("Zapisuje obraz z gry."), self.g_ps_share),
                                 *(Row(_(ACTION_TEXT[k][0]), _(ACTION_TEXT[k][1]), self.actions[k]) for k in ACTION_TEXT), self.g_confirm),
                         section(_("Kto może tego używać"),
                                 *(Row(_(name), _(desc), self.features[k]) for k, (name, desc) in FEATURE_TEXT.items())),
                         Fold(_("Zaawansowane"), self.g_ps_mod,
                              Row(_("Kiedy [PS] liczy się jako przytrzymany"), _("Po tym czasie otwiera się wybrane okno."),
                                  self.g_ps_hold_s)))

    # ---------- data ----------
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
        self._load_console(rx_console.ctl.cfg if rx_console.ctl else ConsoleConfig())
        self._load_screens()                 # after the console mode page: it numbers the screens
        self._load_window(self.owner())
        self.load_ui(rx_settings.cur.ui)
        self._status("")
        self._rebase()
        self._after_save = False
        self._changes_timer.start()
        self._screens_timer.start()

    def load_ui(self, ui: UiConfig) -> None:
        """Fill the window preferences that the Console layout also changes on its own page (saved there at once)."""
        self.lang.set_data(ui.lang)
        self._load_pads_view(ui)
        self.console_view.set_data(ui.console_view)

    def _load_mouse(self, m: MouseConfig) -> None:
        """Fill the Mouse tab from a MouseConfig (the engine is loaded separately: "Default" keeps it)."""
        self.sens.set(m.sens)
        self.freeze.set(m.click_freeze_ms)
        self.rewind.set(m.click_rewind_ms)
        self.drag.set(m.drag_threshold)

    def _load_master(self, m: MasterConfig) -> None:
        """Fill the Master tab from a MasterConfig; the pad list holds the identified pads and the configured one."""
        items: list[tuple[Any, ...]] = [("", _("Brak"))]     # (key, label[, icon])
        known = {""}
        for i in range(C.NUM_PADS):
            key = S.profile_key(i)
            # only a pad with an identifier (MAC) - a "slotN" key would be lost once the identifier arrives
            if key in known or not ((S.pad_id[i] and (S.alive[i] or S.want[i].is_set())) or key == m.pad):
                continue
            known.add(key)
            items.append((key, _("Pad {n}").format(n=i + 1)))
        if m.pad not in known:
            items.append((m.pad, _("{key} (niepodłączony)").format(key=m.pad[-5:])))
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
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.net_page))
            self.net_fold.set_open(True)
            self._status(str(e), "bad")
            return
        try:
            new = self.collect_settings()
        except ValueError as e:
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.wake_page))
            self.wol_fold.set_open(True)
            self._status(str(e), "bad")
            return
        used = [b for b in new.master.actions.values() if b]
        if len(used) != len(set(used)):
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.master_page))
            self._status(_("Ten sam przycisk przypisano do dwóch akcji mastera."), "bad")
            return
        cfg = self.collect()
        try:
            rx_settings.save(new, C.SETTINGS_PATH)
        except OSError as e:
            self._status(_("Nie udało się zapisać {path}: {err}").format(path=C.SETTINGS_PATH, err=e), "bad")
            return
        try:
            if rx_console.ctl is None or cfg != rx_console.ctl.cfg:
                rx_console.save(cfg, C.CONSOLE_PATH)
        except OSError as e:
            self._status(_("Nie udało się zapisać {path}: {err}").format(path=C.CONSOLE_PATH, err=e), "bad")
            return
        # the language, a socket address / port, a window start option or the number of pads; compared with the running one: a restart
        # that did not come is asked for again
        again = new.ui.lang != rx_i18n.lang or self._restart_changed(new.general) or self._slots_changed(new.vpad)
        rx_settings.apply(new)
        if rx_console.ctl is not None and cfg != rx_console.ctl.cfg:
            rx_console.ctl.reconfigure(cfg)
        self._master_touched = False         # saved: a master claimed on the pad from now on is the current one again
        self.sender_cfg.send_dropped()
        self._apply_window(self.owner())
        self.applied.emit()
        self._stop_capture()
        self._status("")                     # an earlier failed Save no longer holds
        self._rebase()
        self._after_save = True
        self._count_changes()
        if again:
            self.saved.emit()

    # ---------- the count of changes ----------
    def open_lists(self) -> None:
        """For the Console layout: what opens with a button here is listed there right away."""
        self._show_apps(True)
        self._show_backups(True)

    def _snapshot(self) -> tuple[Any, ...]:
        """Everything Save would write, as comparable values; a field that cannot be read (a bad address) stands for itself."""
        try:
            settings: Any = self.collect_settings()
        except ValueError as e:
            settings = str(e)
        return settings, self.collect(), self.screen_box.currentData(), self.win_mode.currentData(), self.win_res.currentData(), \
            len(self.sender_cfg.dropped)

    def _rebase(self) -> None:
        """The values on the pages are the saved ones."""
        self._base = self._snapshot()

    def changes(self) -> int:
        """How many values differ from the saved ones."""
        return 0 if self._base is None else sum(differences(a, b) for a, b in zip(self._base, self._snapshot(), strict=True))

    def _count_changes(self) -> None:
        """Bring the bar up to date."""
        n = self.changes()
        if n:
            self._after_save = False
        self.count_note.setText(_("Zapisano") if self._after_save else changes_text(n))

    def _undo(self) -> None:
        """Back to the saved values."""
        self._stop_capture()
        self.reload()
        self._count_changes()
        self.setProperty("cdirty", False)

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
        """Show a message in the bar for a while, with a level style ("" = back to the count of changes)."""
        self.status.setText(text)
        set_prop(self.status, "level", level)
        self.status.setVisible(bool(text))
        self.count_note.setVisible(not text)
        if text and level != "bad":
            self._message_timer.start()
        else:
            self._message_timer.stop()           # an error stays until something else is said

    def showEvent(self, e: QShowEvent) -> None:
        """Shown again without a reload (the window came back from the tray): the timers hideEvent stopped go on."""
        super().showEvent(e)
        if self.built():
            self.sender_cfg.start()
            self._vpad_state()                # restarts its timer while a download or an install runs
            self._safety_state()
            for timer in (self._safety_timer, self._changes_timer, self._screens_timer):
                timer.start()

    def hideEvent(self, e: QHideEvent) -> None:
        """On hiding: stop a pad button capture, the refresh timers (HIDMaestro, Security, Sender) and a running pairing."""
        super().hideEvent(e)
        # nothing runs yet in a form still being built in the background (the main window was minimised right after startup), and
        # a page that hides while the window is being destroyed has no children left
        if not isValid(self._cap_timer) or not self.built():
            return
        if self._cap_timer.isActive():
            self._stop_capture()
        for timer in (self._hm_timer, self._safety_timer, self._changes_timer, self._screens_timer):
            timer.stop()
        self.sender_cfg.stop()
        if rx_pairing.active():           # a pairing must not keep the pads blocked after the window is gone
            self._pair_stop()


def _claim_s() -> str:
    """The master claim hold time in seconds as text (imported lazily)."""
    import rx_master
    return f"{rx_master.CLAIM_S:g}"

