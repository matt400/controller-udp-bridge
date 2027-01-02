"""Receiver: one window for everything (PySide6).

A rail of icons on the left, a tile per pad with the battery and latency on top, the pad drawing in the centre (a click =
remapping), the profile editor or the Test view in a panel on the right, an icon in the tray. Full screen = the TV mode: a
bigger interface (readable from a couch) and controlling the window with the pad (rx_qt_tv).

Speed: the pad drawing refreshes 30 times a second only while the window is visible and only when the pad state
changed; the rest (cards, tray) every 400 ms, with a hidden window too (the tray tooltip, a low battery).
Profile changes reach the pad live 150 ms after the last slider move, saving to remap.json is separate (Save).
"""
from rx_i18n import _
import os
import signal
from collections.abc import Iterable, Sequence
from functools import cache
import sys
import time
import traceback
from typing import Any

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QHideEvent, QIcon, QKeySequence, QPixmap, QResizeEvent, QShortcut, QShowEvent
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QMenu, QScrollArea, QSplitter, QStackedWidget,
                               QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget)

import rx_cnav
import rx_console
import rx_diag
import rx_events as ev
import rx_autonote
import rx_games
import rx_profsrc
import rx_known as known
import rx_minimize
import rx_pairing
import rx_profiles as P
import rx_state as S
import rx_settings
import rx_hm_update
import rx_update
import rx_status as ST
import rx_testmode
import rx_winapi as W
from rx_config import C
from rx_editor import L3_OF, QUICK_VPAD, Editor
from rx_icon import ICON_LOW, ICON_OK, icon_png, render_icon
from rx_qt_access import AccessPanel
from rx_qt_bt import BtDrawer, indicator_button
from rx_qt_details import DetailsView
from rx_qt_diag import DiagPage
from rx_qt_keys import KeysDrawer
from rx_qt_console import ConsoleSettings
from rx_qt_cshell import ConsoleShell
from rx_qt_icons import icon
from rx_qt_log import LogPanel
from rx_qt_mode import ModeSwitch
from rx_qt_gstick import TiltPreview
from rx_qt_gyro import GyroPreview
from rx_qt_battery import ChargeBadge
from rx_qt_home import Chip, HomeBar, PadStrip, RemapChips, SidePanel, WorkArea, tile_data
from rx_qt_pad import PadView, drawing_kind
from rx_qt_padcard import PadCard, n_changes
from rx_qt_panels import ChangesPage, GyroPage, PartPage, ProfileBar, RumblePage, scrolled
from rx_qt_screens import ScreenPlacement, parse_size
from rx_qt_sidebar import SideMenu
from rx_qt_style import LEVEL, TV_SCALE, apply_theme, px, set_prop
from rx_qt_test import TestPanel
import rx_qt_tokens as T
from rx_qt_sections import SectionRail
from rx_qt_toast import Toast
from rx_qt_update import UpdateFlow
from rx_qt_tv import PadNav
from rx_qt_widgets import (PREVIEW_GAP, BatteryPill, ConfirmButton, ProgressRing, Segmented, button, icon_button,
                           label, plain_tip)

LIVE_MS, SLOW_MS, APPLY_MS = 33, 400, 150
NOTE_S = 6.0           # for this many seconds a message (e.g. "Saved") covers the profile status


WARM_DELAY_MS = 2500   # after startup, the settings form starts being built in the background (one tab per step)
WARM_STEP_MS = 40      # the pause between two tabs: the window stays responsive while the form is made
WARM_RETRY_MS = 15000  # a game is in front: try again later (the window is not worth any CPU then)
VIEWS = (("out", "Po zmianach"), ("in", "Wejście"), ("test", "Test"), ("details", "Szczegóły"))
EXIT_HOLD_S = 1.0      # the Test view in TV mode: how long ○ of the pad under test must be held to leave the test
DEFAULT_SIZE = QSize(1160, 720)
PANEL_ROOM = 560       # window width kept for the icon rail and a usable pad stage next to the wide Test panel [px at scale 1]
PAD_STAGE_MIN = 520    # the narrowest pad stage worth keeping next to the side panel; narrower, the panel lies over it [px at scale 1]
MIN_TOP = 220          # the area above the log keeps at least this height [px at scale 1]; below its minimum it scrolls


@cache
def make_icon(rgb: tuple[int, int, int]) -> QIcon:
    """The pad icon at several sizes - sharp in the tray, on the taskbar and with 150-200 % scaling."""
    ic = QIcon()
    for size in (16, 24, 32, 48, 64):
        pm = QPixmap()
        pm.loadFromData(icon_png(render_icon(rgb, size)))
        ic.addPixmap(pm)
    return ic




def _receiver_tip() -> str:
    """The receiver's own version and its last change, for the sender pill's tooltip (the version label beside it is gone)."""
    commit, ts, subject = rx_update.version()
    if not commit:
        return _("Wersja nieznana - folder nie jest klonem git")
    text = _("Receiver: wersja {v}").format(v=rx_update.describe(commit, ts))
    return text + ("\n" + _("Ostatnia zmiana: {s}").format(s=subject) if subject else "")

QUIT_GUARD_MS = 600     # the second click on Quit counts only after this: a double click must not stop the receiver


class WorkScroll(QScrollArea):
    """The scroll area above the log: as wide as its content needs (the window keeps its minimum width), short when needed.

    Only the height gives way (down to MIN_TOP), so a short window scrolls the pad area instead of pushing the log out. On a
    short screen (TV scale, a maximized window, the settings page) the log used to end up past the window edge, so opening
    it looked like doing nothing. The width scrolls only when the Test view, whose panel always takes a place of its own, does
    not fit a narrow window: its right part (the output lock's switch, the right stick) would be out of reach otherwise.
    """

    def __init__(self, content: QWidget) -> None:
        """Wrap ``content`` (the rail, the pad strip and the pages), no frame."""
        super().__init__()
        self.setObjectName("worksc")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidget(content)

    def minimumSizeHint(self) -> QSize:
        """The content's minimum width, MIN_TOP of height."""
        w = self.widget()
        width = w.minimumSizeHint().width() if w is not None else 0
        return QSize(width + self.verticalScrollBar().sizeHint().width(), px(MIN_TOP))


class MainWindow(UpdateFlow, ModeSwitch, ScreenPlacement):
    """The main window.

    The pad cards, the pad drawing, the profile editor, the Test view, the drawers (Bluetooth, shortcuts), the log and
    the tray icon.
    """
    update_done = Signal(object)          # rx_update.Result from the update thread
    update_progress = Signal(int)         # the update stage (percent) from the update thread
    test_escaped = Signal()               # Options + Create on the pad ended the Test view (the network thread, rx_testmode)
    show_requested = Signal()             # the game was minimised from the pad (rx_minimize worker thread) - window to the front
    console_changed = Signal(bool)        # the console mode (the TV) switched on / off (rx_console worker thread) - the layout follows
    _settings_model: ConsoleSettings | None = None    # the settings window kept hidden for the Console layout's rows
    settings_dlg: ConsoleSettings | None = None       # the settings page / window in use (made in the background or on opening)
    note_text: tuple[str, str] | None     # a message (text, level) shown until note_until
    _bar_state: tuple[Any, ...] | None    # what the profile bar shows (update_profile_bar skips an unchanged state)
    _in_force: tuple[int, str] = (-1, "")  # (slot, the profile in use) at the last pass: _follow_game acts on a change
    _followed: str = ""                    # the game profile _follow_game put in the list, "" = the user's own pick

    def __init__(self, settings: QSettings) -> None:
        """Restore the saved state (pad, view, geometry), create the timers, build the UI and the tray.

        Then fit the window to its screen and start the slow refresh.
        """
        super().__init__()
        self.settings = settings
        self.setWindowTitle("DualSense bridge")
        self.icons = {False: make_icon(ICON_OK), True: make_icon(ICON_LOW)}
        self.setWindowIcon(self.icons[False])
        if C.cfg["gui_topmost"]:
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        slot = _int(settings.value("slot", 0), 0)
        self.ed = Editor(slot if 0 <= slot < C.NUM_PADS else 0)
        view = settings.value("view", "out")
        self.view = view if view in dict(VIEWS) and view != "test" else "out"     # the test (with the lock) not from startup
        self.edit_view = self.view             # the last Result / Physical view - leaving the test returns to it
        self.exit_hold = None                  # the Test view in TV mode: since when ○ has been held
        self.part: str | None = None           # the selected pad part (name) or None
        self.battery = ST.BatteryWatch(C.NUM_PADS)     # a low battery notification sent once per discharge
        self.note_text, self.note_until = None, 0.0
        self.low_any, self.tip, self.online, self._bar_state = False, None, None, None
        # the update banner state and the percent shown while updating (never goes back)
        # _upd_run numbers the update attempts: the stuck guard of an older attempt does nothing
        self.panel_page: str | None = None     # the page of the side panel ("edit", "test") or None when it is closed
        self._banner_sig, self._upd_notified, self._sender_stale, self._upd_pct, self._upd_run, self._upd_result = (
            None, None, None, 0, 0, None)
        self._init_warm()

        self.apply_timer = QTimer(self)
        self.apply_timer.setSingleShot(True)
        self.apply_timer.setInterval(APPLY_MS)
        self.apply_timer.timeout.connect(lambda: self.do_apply(False))
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(LIVE_MS)
        self.live_timer.timeout.connect(self.live_tick)
        self.slow_timer = QTimer(self)
        self.slow_timer.setInterval(SLOW_MS)
        self.slow_timer.timeout.connect(self.slow_tick)

        # set before anything is built: building / scaling can already deliver resize events to resizeEvent
        self._fitting = False                  # place_on_screen resizes the window - this is not the user's choice
        self._place_pending = False            # the screens changed during a game - the window goes to the centre after leaving it

        if self.fullscreen():                  # TV mode from startup: the scale before building (sizes in px())
            apply_theme(QApplication.instance(), TV_SCALE)
        self._build()
        self.nav = PadNav(self)                # controlling the window with the pad in TV mode
        self.tray = self._make_tray()
        self.update_done.connect(self._update_finished)
        self.update_progress.connect(self._set_progress)
        self._wire_pad_signals()
        QShortcut(QKeySequence.StandardKey.Save, self).activated.connect(self.save)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self).activated.connect(self.toggle_fullscreen)
        self.select_pad(self.ed.slot)
        self.pad.set_selected(None)
        self.root.setFocus()
        self._connected = (False,) * C.NUM_PADS   # pads connected at the previous refresh (the window comes to the front)
        self._restore_layout(settings)
        self.slow_tick()
        self.slow_timer.start()                # works with a hidden window too (the tray, battery, Ctrl+C)

    def _restore_layout(self, settings: QSettings) -> None:
        """Restore the saved geometry, splitter and log state, then fit the window to its screen and watch the screens."""
        geo = settings.value("geometry")
        if not (geo and self.restoreGeometry(geo)):
            self.resize(DEFAULT_SIZE)
        normal = self.normalGeometry().size()
        saved = parse_size(settings.value("window_size", ""))    # the resolution chosen in Settings / last dragged to
        self._pref = saved or (normal if normal.isValid() and not normal.isEmpty() else DEFAULT_SIZE)   # the size chosen by the user
        self.place_on_screen()
        self._watch_screens()
        split = settings.value("split")
        if split:
            self.split.restoreState(split)
        else:
            self.split.setSizes([px(560), px(190)])
        self.log_btn.setChecked(settings.value("log_open", "false") in (True, "true"))
        self.log_panel.setVisible(self.log_btn.isChecked())
        self.restore_ui_mode()

    # ---------- building ----------
    def _build(self) -> None:
        """Build the layout.

        The update and pairing bars on top, then the icon rail, and next to it the pad strip over the stage (the pad, the
        bar with the profile, the remap chips and the view switch) with the side panel on the right (the profile editor or
        the Test view); the log under a splitter and the drawers over the window.
        """
        self.init_mode_state()                   # the layout (PC / Console) and the Console button listening, see rx_qt_mode
        root = QWidget()
        root.setObjectName("root")
        root.setFocusPolicy(Qt.FocusPolicy.ClickFocus)   # the startup focus on the background: no focus frame on the first button
        self.root = root
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._banner())
        outer.addWidget(self._pair_bar())
        main = QWidget()
        body = QHBoxLayout(main)
        body.setContentsMargins(px(T.PC.gap), px(T.PC.gap), px(T.PC.gap), px(T.PC.gap))
        body.setSpacing(px(T.PC.gap))
        self.side = self._side_menu()            # first: the creation order of the buttons is the keyboard / pad focus order
        body.addWidget(self.side)
        column = QVBoxLayout()
        column.setSpacing(px(T.PC.gap))
        column.addWidget(self._strip())
        center = self._center()
        work = self.work = WorkArea(self._right(), PAD_STAGE_MIN)      # the pad stage + the side panel lying over it ...
        work.lay.addLayout(center, 1)
        work.set_anchors(self.profile_bar, self.home_bar)
        self.diag_page = self._diag()            # ... or the diagnostics (the side menu's icon), which also hold the pad's details
        self.main_stack = QStackedWidget()
        self.main_stack.addWidget(work)
        self.main_stack.addWidget(self.diag_page)
        column.addWidget(self.main_stack, 1)
        # the settings are a page of their own: the pads are chosen inside them
        self.main_stack.currentChanged.connect(
            lambda _i: self.strip.setVisible(not isinstance(self.main_stack.currentWidget(), ConsoleSettings)))
        body.addLayout(column, 1)
        self.log_panel = LogPanel()             # the event log: slides out from the bottom (the side menu icon), the height can be set
        self.split = QSplitter(Qt.Orientation.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(px(4))
        top = WorkScroll(main)
        self.split.addWidget(top)
        self.split.addWidget(self.log_panel)
        self.split.setStretchFactor(0, 1)
        self.log_panel.setMinimumHeight(px(120))
        outer.addWidget(self.split, 1)
        self.bt_drawer = BtDrawer(root)          # slides out of the side menu over the window (its Bluetooth icon)
        self.keys_drawer = KeysDrawer(root)      # the list of pad shortcuts (the pad icon in the side menu)
        self.drawers = {self.bt_drawer: self.bt_btn, self.keys_drawer: self.keys_btn}
        for d in self.drawers:
            d.set_anchor(self.side)              # next to the icons: the shortest way for the pointer
            d.opened.connect(lambda on, d=d: self._drawer_opened(d, on))
        self.profile_bar.form_host = root        # the new-profile form floats over the window
        self._make_toast(root)
        self._mode_stack(root)
        # the minimum size comes from the layout (rail + the smallest pad drawing) - an explicit minimum smaller than that
        # allowed squeezing the window so that the side panel overlapped the drawing

    def _make_toast(self, root: QWidget) -> None:
        """The notice that floats over the window: the switch of a pad to a game profile and the offer of a profile for a new game."""
        self._offer: rx_autonote.Note | None = None       # the offer shown last (note() puts it back when it covers it)
        self.toast = Toast(root, self._can_slide)
        self.toast.acted.connect(self._toast_acted)

    def _mode_stack(self, pc: QWidget) -> None:
        """The central widget: the PC layout (``pc``, the root built above) and the Console layout (rx_qt_cshell), one on top."""
        self.mode_stack = QStackedWidget()
        self.mode_stack.addWidget(pc)
        self.cshell = ConsoleShell(self)
        self.mode_stack.addWidget(self.cshell)
        self.setCentralWidget(self.mode_stack)

    def _stage_info(self, stage: QWidget) -> None:
        """The sender pill in the top-left corner of the stage (the old header's content), the hint at its bottom."""
        box = self.stage_box = QWidget(stage)       # hidden in the Test view: the stage is small there and the pill would cover L2
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(8))
        self.sender = BatteryPill(lambda: not rx_games.in_game())     # no wave animation while a game is in the foreground
        row.addWidget(self.sender)              # the receiver's version is in the pill's tooltip (see _receiver_tip)
        self.pad_hint = label(_("Kliknij część pada, aby ją zremapować."), "dim")
        self.pad_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)     # the stage under it stays clickable
        self.charge_badge = ChargeBadge()        # top right: the shown pad is on the cable
        over = QVBoxLayout(stage)               # the stage paints itself; this layout only keeps the boxes in their corners
        over.setContentsMargins(px(16), px(14), px(16), px(10))
        top = QHBoxLayout()
        top.addWidget(box, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        top.addStretch(1)
        top.addWidget(self.charge_badge, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        over.addLayout(top)
        over.addStretch(1)
        over.addWidget(self.pad_hint, 0, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom)

    def _side_menu(self) -> SideMenu:
        """The vertical icon menu: panels and views, then the window, then (pinned to the bottom) update, restart and quit.

        Icon-only buttons with tooltips; the confirming ones (update, restart, quit) never grow a label in the narrow column.
        """
        self.diag_btn = icon_button("diag", _("Diagnostyka") + " - " + _("Opóźnienie, jitter i straty pakietów w sieci oraz jakość "
                                                                         "łącza Bluetooth każdego pada na żywo"))
        self.diag_btn.setCheckable(True)
        self.diag_btn.toggled.connect(self.show_diag)
        self.bt_btn, self._bt_refresh = indicator_button(self.toggle_bt)   # the sender's Bluetooth: a status dot + the panel
        self.keys_btn = icon_button("keys", _("Skróty pada") + " - " + _("Wszystkie skróty pada w tym receiverze"))
        self.keys_btn.clicked.connect(self.toggle_keys)
        self.log_btn = icon_button("log", _("Dziennik zdarzeń") + " - " + _("Połączenia padów, master, tryb konsoli, błędy, aktualizacje"))
        self.log_btn.setCheckable(True)
        self.log_btn.toggled.connect(self.show_log)
        self.fs_btn = icon_button("fullscreen", _("Wyjdź z pełnego ekranu (F11)") if self.fullscreen() else _("Pełny ekran (F11)"))
        self.fs_btn.clicked.connect(self.toggle_fullscreen)
        self.settings_btn = icon_button("gear", _("Ustawienia") + " - " + _("Tryb konsoli, mysz touchpada, pad master, okno, język"))
        self.settings_btn.setCheckable(True)
        self.settings_btn.clicked.connect(self.toggle_settings)
        self.update_btn = ConfirmButton(_("Aktualizuj"), _("Aktualizować?"), iconic="update", compact=True,
                                        tip=_("Aktualizuj") + " - " + _("Pobiera nową wersję z GitHuba (git pull) dla "
                                                                        "receivera i nadajnika; oba uruchamiają się od nowa"))
        self.update_btn.confirmed.connect(self.start_update)
        self.update_ring = ProgressRing(self.update_btn)      # turns next to "Updating… 40%" while the update runs
        self.restart_btn = ConfirmButton("Restart", "Restart?", iconic="restart", compact=True,
                                         tip="Restart - " + _("Uruchamia receiver od nowa (pady na chwilę znikną, niezapisane "
                                                              "zmiany profilu przepadną)"))
        self.restart_btn.confirmed.connect(self.restart)
        self.quit_btn = ConfirmButton(_("Zakończ"), _("Zakończyć?"), iconic="power", compact=True, guard_ms=QUIT_GUARD_MS,
                                      tip=_("Zakończ") + " - " + _("Zatrzymuje receiver - wirtualne pady znikają"))
        self.quit_btn.confirmed.connect(self.quit)
        menu = SideMenu()
        menu.group(self.diag_btn, self.bt_btn, self.keys_btn, self.log_btn,
                   captions=(_("Diagnostyka"), "Bluetooth", _("Skróty"), _("Dziennik")))
        menu.group(self.fs_btn, self.settings_btn, captions=(_("Pełny ekran"), _("Ustawienia")))
        menu.bottom(self.update_btn, self.restart_btn, self.quit_btn, captions=(_("Aktualizuj"), "Restart", _("Zakończ")))
        menu.badge.setToolTip(_("Przełącz na układ Console (duże elementy, sterowanie padem)"))
        menu.badge.clicked.connect(lambda: self.set_ui_mode("console"))
        return menu

    def _banner(self) -> QFrame:
        """A bar on top of the window, visible only when there is something to do.

        A new version on GitHub (of the project or of HIDMaestro) and / or a sender on a different version than the
        receiver. A text with a description (not colour alone). The update itself is started with the side menu's button.
        """
        bar = QFrame()
        bar.setObjectName("banner")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(px(20), px(7), px(16), px(7))
        lay.setSpacing(px(10))
        self.banner_text = label("", wrap=True)
        set_prop(self.banner_text, "level", "warn")
        lay.addWidget(self.banner_text, 1)
        bar.hide()
        self.banner = bar
        return bar

    def _pair_bar(self) -> QFrame:
        """A bar on top of the window while the receiver and the sender are not paired (no key, or the keys differ).

        Its button opens Settings on the Security tab and starts pairing at once, so the sequence to press is right there.
        """
        bar = QFrame()
        bar.setObjectName("banner")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(px(20), px(7), px(16), px(7))
        lay.setSpacing(px(10))
        self.pair_text = label("", wrap=True)
        set_prop(self.pair_text, "level", "warn")
        lay.addWidget(self.pair_text, 1)
        self.pair_now = button(_("Sparuj teraz"), primary=True, small=True)
        self.pair_now.setIcon(icon("shield"))
        self.pair_now.clicked.connect(self.open_pairing)
        lay.addWidget(self.pair_now, 0, Qt.AlignmentFlag.AlignVCenter)
        bar.hide()
        self.pair_bar = bar
        self._pair_sig: tuple[str | None, bool] | None = None
        return bar

    def _refresh_pair_bar(self) -> None:
        """Show or hide the pairing bar (rx_pairing.notice); the button works only while there is a sender to pair with."""
        kind = rx_pairing.notice()
        online = rx_pairing.refusal() != "offline"          # not S.sender_online(): with different keys the sender looks offline
        sig = (kind, online)
        if sig == self._pair_sig:
            return
        self._pair_sig = sig
        if kind == rx_pairing.MISMATCH:
            text = _("Receiver i nadajnik mają różne klucze - pady nie działają. Sparuj je ponownie.")
        else:
            text = _("Bez klucza każdy w Twojej sieci może sterować padami w grach. Wymagane sparowanie z nadajnikiem: do "
                     "tego czasu mysz z touchpada, akcje systemowe padów i tryb konsoli są wyłączone.")
        if kind is not None and not online:
            text += "  " + _("(Nadajnik offline - sparujesz, gdy się połączy.)")
        self.pair_text.setText("🔒  " + text)
        self.pair_now.setEnabled(online)
        self.pair_bar.setVisible(kind is not None)

    def open_pairing(self) -> None:
        """Open the settings window on the Security tab and start pairing."""
        self.open_settings()
        if self.settings_dlg is not None:
            self.settings_dlg.show_pairing()

    def _refresh_banner(self) -> None:
        """Show the update banner when a newer version exists or the sender runs a different one.

        Rebuilt only on change; notifies through the tray once per new version.
        """
        av, stale = rx_update.available, self._sender_stale
        lines = []
        if av is not None and av.behind:
            lines.append("⬆  " + _("Dostępna aktualizacja: {n}").format(n=n_changes(av.behind))
                         + (f"  -  {av.subject}" if av.subject else ""))
        if stale:
            lines.append("⚠  " + _("Nadajnik ma inną wersję ({s}) niż receiver ({r}) - Aktualizuj pobierze tę samą na obu")
                         .format(s=stale[0], r=stale[1]))
        if hm := rx_hm_update.newer_release():
            lines.append("⬆  " + _("Nowa wersja HIDMaestro: {v} (receiver używa przypiętej {p}) - przyjdzie z aktualizacją "
                                   "receivera").format(v=hm, p=rx_hm_update.PINNED_TAG))
        sig = tuple(lines)
        if sig == self._banner_sig:
            return
        self._banner_sig = sig
        self.banner_text.setText("\n".join(lines))
        self.banner.setVisible(bool(lines))
        if self.tray and av is not None and av.behind and av.commit != self._upd_notified:
            self._upd_notified = av.commit       # one notification per new version, not every 30 minutes
            self.tray.showMessage(_("Dostępna aktualizacja: {n}").format(n=n_changes(av.behind)),
                                  av.subject or _("Kliknij Aktualizuj w oknie"), QSystemTrayIcon.MessageIcon.Information, 8000)

    def _strip(self) -> PadStrip:
        """The strip of pad tiles on top: one tile per slot, only the ones that belong there are shown (update_pad_column)."""
        self._pads_sig: tuple[Any, ...] | None = None    # what the strip shows now (update_pad_column skips an unchanged state)
        self.strip = PadStrip(C.NUM_PADS)
        for t in self.strip.tiles:
            t.clicked.connect(self._tile_clicked)
        return self.strip

    def update_pad_column(self) -> None:
        """Show the tiles of the pads that belong in the strip.

        Which pads is a setting (Settings -> Pads): only the connected ones, or a fixed number of slots (a connected pad
        beyond them is always shown); the known pads that are not connected are shown too (dimmed) so they can be edited.
        The 400 ms pass calls this; widgets are touched only when the shown set changed.
        """
        moved = known.refresh_ghosts()
        known.flush()
        if (live_slot := moved.get(self.ed.slot)) is not None:
            self.select_pad(live_slot)         # the offline pad being edited has just connected in another slot
        connected = [known.shown(c.slot) for c in self.cards]
        shown = rx_settings.cur.ui.slots(connected)
        sig = tuple(shown)
        if sig == self._pads_sig:
            return
        self._pads_sig = sig
        self.strip.set_shown(list(shown))
        self.strip.ensure_visible(self.ed.slot)

    def _center(self) -> QVBoxLayout:
        """The centre: the profile bar, the pad stage (or the Details view) and, under it, the remap chips with the view switch."""
        lay = QVBoxLayout()
        lay.setSpacing(px(T.PC.gap))
        self.center_lay = lay
        self.pad = PadView()
        self.pad.part_clicked.connect(self.on_part)
        self.pad_lay = lay                       # the Console layout borrows the pad drawing and gives it back here
        lay.addWidget(self.profile_bar_make())
        lay.addWidget(self.pad, 1)
        self.details_view = DetailsView(len(rx_diag.pads))      # the Details view: it takes the stage's place
        self.details_view.hide()
        lay.addWidget(self.details_view, 1)
        self._stage_info(self.pad)
        self.tilt_preview = TiltPreview(self.pad)     # over the pad's top-right corner while a tilt category is expanded
        self.gyro_preview = GyroPreview(self.pad)     # the same corner while the gyro aim section is expanded (the tilt one goes under)
        self.chips = RemapChips()
        self.chips.picked.connect(self.on_part)
        self.seg = Segmented([(k, _(t)) for k, t in VIEWS], equal=False)      # leaves the room to the remap chips
        self.seg.set(self.view)
        self.seg.setToolTip(_("Po zmianach = to, co dostaje gra po remapowaniu. Wejście = to, co robi sam pad. "
                              "Test = przyciski, spusty, gałki, touchpad i ruch na żywo, dryf gałek, kalibracja żyroskopu."))
        self.seg.changed.connect(self.set_view)
        self.home_bar = HomeBar(self.chips, self.seg)
        lay.addWidget(self.home_bar)
        return lay

    def profile_bar_make(self) -> ProfileBar:
        """The bar above the pad stage: the profile, the quick virtual pad choice and which profile is in force."""
        bar = self.profile_bar = ProfileBar()
        bar.selected.connect(self.on_profile)
        bar.edit.connect(self.open_editor)
        bar.create.connect(self.on_create)
        bar.delete.connect(self.on_delete)
        bar.vpad_picked.connect(self.on_vpad)
        return bar

    def open_editor(self) -> None:
        """The Edit button: the profile editor over the pad (from the Details and Test views the pad comes back first)."""
        if self.view in ("details", "test"):       # Test holds the side panel and the output lock: the editor cannot share it
            self.set_view(self.edit_view)
        self.open_panel("edit")

    def _build_tabs(self) -> None:
        """The profile editor's tabs (Selected, Rumble, Gyro, Accessibility, Changes), chosen on the rail left of the pages."""
        self.part_page, self.rumble_page, self.gyro_page = PartPage(self.ed), RumblePage(self.ed), GyroPage(self.ed)
        self.changes_page = ChangesPage(self.ed)
        self.access_page = AccessPanel()        # per pad, not per profile; its range ring is drawn in the Test view's stick scope
        self.access_page.reach_changed.connect(self.test_panel.scope.set_reach)
        self.access_page.busy_changed.connect(lambda _busy: self.sync_block())     # the wizard locks the output to the game
        self.access_scroll = scrolled(self.access_page)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()                                    # the sections are chosen on the rail left of the pages
        names = []
        for page, name in ((self.part_page, _("Przyciski")), (self.rumble_page, _("Wibracje")), (self.gyro_page, _("Gyro")),
                           (self.access_scroll, _("Dostępność")), (self.changes_page, _("Zmiany"))):
            self.tabs.addTab(page, name)
            names.append(name)
        self.rail = SectionRail(names, self._can_slide, _("Zmienione ustawienia w tej sekcji (w całym profilu): {n}"))
        self.rail.picked.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.rail.set_current)
        self.tabs.currentChanged.connect(self.on_tab)
        for page in (self.part_page, self.rumble_page, self.gyro_page):
            page.edited.connect(self.on_edit)
        self.changes_page.undone.connect(self.on_undone)
        self.changes_page.reset.confirmed.connect(self.reset)       # "Delete all" - on the list of changes, not in the footer

    def _test_header(self, test_lay: QVBoxLayout) -> None:
        """The head of the Test panel: the mode's name with an "Active" badge and the way out as a badge of its own."""
        test_lay.setSpacing(px(8))
        head_row = QHBoxLayout()
        head_row.setSpacing(px(8))
        head_row.addWidget(label(_("Tryb testu"), "h3"))
        self.test_badge = label(_("Aktywny"))
        self.test_badge.setObjectName("chip")
        set_prop(self.test_badge, "level", "ok")
        head_row.addWidget(self.test_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        head_row.addStretch(1)
        test_lay.addLayout(head_row)
        self.test_exit = label(_("Wyjście: Options + Create"))
        self.test_exit.setObjectName("chip")
        set_prop(self.test_exit, "level", "warn")
        exit_row = QHBoxLayout()
        exit_row.addWidget(self.test_exit)
        exit_row.addStretch(1)
        test_lay.addLayout(exit_row)

    def _right(self) -> SidePanel:
        """The side panel: the profile editor (tabs, status, Save / Revert), and the Test panel; closed by default."""
        panel = SidePanel(self._can_slide)
        panel.closed.connect(self.close_panel)
        self.right_col = panel
        self.right_stack = panel.stack           # 0 = the editor, 1 = the Test panel
        edit = QWidget()
        lay = QVBoxLayout(edit)
        lay.setContentsMargins(px(8), px(10), px(10), px(12))
        lay.setSpacing(px(10))
        self.right_stack.addWidget(edit)
        self.test_panel = TestPanel(str(self.settings.value("test_block", "true")).lower() == "true")
        self.test_panel.block_changed.connect(self.on_block_toggled)
        self.test_panel.drift_measured.connect(lambda key, peaks: self.cshell.cal.measured.update({key: peaks}))
        self.test_panel.selftest.busy_changed.connect(lambda _busy: self.sync_block())
        test_box = QWidget()
        test_lay = QVBoxLayout(test_box)
        test_lay.setContentsMargins(px(14), px(8), px(14), px(14))
        self._test_header(test_lay)
        self.test_hint = label("", "dim", wrap=True)      # what the Test view does (it used to sit under the pad)
        test_lay.addWidget(self.test_hint)
        test_lay.addWidget(self.test_panel, 1)
        self.right_stack.addWidget(test_box)
        self.center_lay.insertWidget(3, self.test_panel.motion_card)     # the motion charts under the pad drawing (Test view only)
        self.test_panel.motion_card.hide()
        self._build_tabs()
        self.ed_name = label("", "name")           # which profile the panel edits (the name) and when it is used
        head = QVBoxLayout()
        head.setContentsMargins(px(4), 0, 0, 0)
        head.addWidget(self.ed_name)
        lay.addLayout(head)
        sections = QHBoxLayout()
        sections.setSpacing(px(4))
        sections.addWidget(self.rail, 0, Qt.AlignmentFlag.AlignTop)
        sections.addWidget(self.tabs, 1)
        lay.addLayout(sections, 1)
        self.status = label("", wrap=True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        row.setSpacing(px(8))
        self.save_btn = button(_("Zapisz"), primary=True)
        self.save_btn.setToolTip(_("Zapisz profil do remap.json (Ctrl+S)"))
        self.save_btn.clicked.connect(self.save)
        self.revert_btn = button(_("Cofnij"))
        self.revert_btn.setToolTip(_("Wróć do zapisanej wersji tego profilu"))
        self.revert_btn.clicked.connect(self.revert)
        for b in (self.save_btn, self.revert_btn):
            b.setProperty("footer", True)
        self.revert_btn.setProperty("outline", True)
        row.addWidget(self.save_btn, 2)
        row.addWidget(self.revert_btn, 1)
        lay.addLayout(row)
        return panel

    def _diag(self) -> DiagPage:
        """Build the Diagnostics tab with the pad details on top.

        The details are the full card of the selected pad (battery, latency, profile, master, rumble test, power off); a click
        on the selected pad's tile opens them, so every number about a pad lives in one place.
        """
        page = DiagPage()
        self.details_stack = QStackedWidget()
        self.cards = [PadCard(i) for i in range(C.NUM_PADS)]
        for c in self.cards:
            c.master_changed.connect(self.slow_tick)
            c.refused.connect(lambda why: self.note(why, "bad"))
            self.details_stack.addWidget(c)
        page.set_details(self.details_stack)
        return page

    def _can_slide(self) -> bool:
        """A slide is only drawn for a window that is shown and in front, and not while a game is in the foreground."""
        return self.isVisible() and self.isActiveWindow() and not rx_games.in_game()

    def open_panel(self, page: str) -> None:
        """Open the side panel on a page: "edit" or "test"."""
        index, title = {"edit": (0, _("Edytor profilu")), "test": (1, _("Test"))}[page]
        self.panel_page = page
        self.work.solid = page == "test"         # the Test view is the panel: it gets its place, the editor lies over the stage
        set_prop(self.right_col, "overlay", page == "edit")
        # both pages have a heading of their own
        self.right_col.show_page(index, self._panel_width(page), title, closable=page != "test", titled=False)

    def _panel_width(self, page: str) -> int:
        """The side panel's width: the Test panel is wide only next to a usable pad stage; in a small window it is editor-wide."""
        wide = px(T.PC.editor_wide)
        return wide if page == "test" and wide <= self.width() - px(PANEL_ROOM) else px(T.PC.editor)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """The width of an open Test panel follows the window (the editor's is constant)."""
        super().resizeEvent(e)
        if self.panel_page == "test" and self.right_col.width() != (width := self._panel_width("test")):
            self.right_col.setFixedWidth(width)
            self.work.place()

    def close_panel(self) -> None:
        """Close the side panel (not in the Test view, where the panel is the view) and drop the selected pad part."""
        if self.view == "test":
            return
        self.right_col.close_panel()
        self.leave_access()                    # the wizard must not go on (with the output locked) in a panel that is closed
        self.panel_page = None
        if self.part is not None:
            self.part = None
            self.pad.set_selected(None)
            self.part_page.show_part(None)     # the Edit button opens the editor again: no part of the pad is marked then

    def _make_tray(self) -> QSystemTrayIcon | None:
        """Create the tray icon and its menu (None when the tray is disabled or unavailable)."""
        if not C.cfg["tray"]:
            return None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            print("Tray unavailable - continuing without tray icon.")
            return None
        tray = QSystemTrayIcon(self.icons[False], self)
        menu = QMenu()
        menu.addAction(_("Pokaż okno"), self.bring_to_front)
        off = menu.addAction(icon("tv"), _("Wyłącz tryb konsoli (TV)"), lambda: rx_console.switch_off(_("z ikony w zasobniku")))
        # the way out without a pad (a dead battery with the picture on the TV only): listed only while the mode is on
        menu.aboutToShow.connect(lambda: off.setVisible(rx_console.is_on()))
        menu.addAction(_("Ustawienia"), self._tray_settings)
        menu.addAction(icon("update"), _("Aktualizuj"), self.start_update)
        menu.addAction(icon("restart"), "Restart", self.restart)
        menu.addAction(_("Zakończ"), self.quit)
        tray.setContextMenu(menu)
        self._tray_menu = menu                 # Qt does not take ownership of the menu - it must be kept
        tray.setToolTip("DualSense bridge")
        tray.activated.connect(self._tray_clicked)
        tray.show()
        return tray

    # ---------- scale ----------
    def apply_scale(self, k: float) -> None:
        """The interface scale (TV mode): the whole application's QSS + fixed column widths and icon sizes."""
        from rx_qt_style import scale
        if k == scale:
            return
        apply_theme(QApplication.instance(), k)
        self.strip.setFixedHeight(px(T.PC.pad_strip))
        self.strip.relayout()
        self.home_bar.rescale()
        if self.panel_page:
            self.open_panel(self.panel_page)
        self.side.rescale()
        self.diag_page.rescale()
        self.details_view.rescale()
        self.rail.rescale()
        self.cshell.rescale()
        for c in self.cards:
            c.lat_bar.setFixedHeight(px(5))
            c.crown.setIconSize(QSize(px(18), px(18)))
            c._key = None
        self.test_panel.rescale()
        self.access_page.rescale()
        for d in self.drawers:
            d.rescale()
        self._apply_view()
        self.slow_tick()

    def _pads_connected(self) -> None:
        """A newly connected pad -> the window to the front, but not during a game (the same program list as the console mode).

        A connection = S.want (like the "connected" log entry and the console mode auto-ON), not S.alive: alive fades after
        stale_s (1 s by default) of silence - a momentary signal gap pulled the window to the front, e.g. over Steam Big Picture.
        """
        conn = tuple(w.is_set() for w in S.want)
        new = [i for i, (now, before) in enumerate(zip(conn, self._connected, strict=False)) if now and not before]
        self._connected = conn
        if not new:
            return
        hwnd, exe = W.foreground_window()
        if (hwnd and exe is None) or rx_games.in_game(exe or ""):  # no access to the program = maybe a game - do not touch
            print(f"Pad {new[0] + 1} connected - window stays in the background ({exe or 'unknown program'} in front)")
            return
        print(f"Pad {new[0] + 1} connected - window to the front")
        if not self.slow_timer.isActive():     # the first pass, still in __init__: shown now, the window would stay blank (white)
                                               # until the event loop runs, with the pad's profile not even loaded yet
            QTimer.singleShot(0, self, self.bring_to_front)
        else:
            self.bring_to_front()

    def _tray_clicked(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """A click on the tray icon toggles the window: hide it when it is active, otherwise bring it to the front."""
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and self.isActiveWindow():
                self.hide()
            else:
                self.bring_to_front()

    def _tray_settings(self) -> None:
        """Settings from the tray menu: as a page of this window they need the window itself, which is usually hidden then."""
        if not self.fullscreen() and self.ui_mode != "console":
            self.bring_to_front()
        self.open_settings()

    def closeEvent(self, e: QCloseEvent) -> None:
        """The X hides the window to the tray (the receiver keeps running); without a tray - an ordinary minimise."""
        e.ignore()
        self.save_settings()
        if self.tray:
            self.hide()
        else:
            self.showMinimized()

    def changeEvent(self, e: QEvent) -> None:
        """Minimising goes to the tray; any state or activation change re-evaluates the Test lock."""
        if e.type() == QEvent.Type.WindowStateChange and self.tray and self.isMinimized():
            QTimer.singleShot(0, self.hide)    # minimising = to the tray, without a taskbar button
        if e.type() in (QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange):
            self.sync_block()                  # the test lock only while the window is active (a click into the game = the pad returns)
        super().changeEvent(e)

    def showEvent(self, e: QShowEvent) -> None:
        """On showing: apply the Test lock and start the live pad drawing."""
        super().showEvent(e)
        self.sync_block()
        self.nav.arm()                         # the pads were not followed while hidden: a button held now is not a press
        self.live_tick()
        self.live_timer.start()

    def hideEvent(self, e: QHideEvent) -> None:
        """On hiding: stop the live drawing, cancel a drift measurement and release the Test lock."""
        super().hideEvent(e)
        self.live_timer.stop()                 # a hidden window does not repaint the pad
        self.tilt_preview.idle()               # ... and the tilt preview does not keep the engine busy
        self.test_panel.cancel()               # a drift measurement does not run in the background
        self.cshell.cal.cancel()               # ... neither the one started from the Console layout
        self.leave_access()                    # ... nor the accessibility wizard; a pending slider edit is saved
        self.sync_block()                      # a hidden window (the tray) - the game gets the pad again

    def toggle_bt(self) -> None:
        """Open / close the Bluetooth panel."""
        self.bt_drawer.toggle()

    def toggle_keys(self) -> None:
        """Open / close the shortcuts panel."""
        self.keys_drawer.toggle()

    def _drawer_opened(self, drawer: BtDrawer | KeysDrawer, on: bool) -> None:
        """Only one panel open at a time; when closed, the focus returns to its icon (TV mode - the pad still knows where it is)."""
        if on:
            for other in self.drawers:
                if other is not drawer:
                    other.close_drawer()
        elif self.fullscreen() and not any(d.is_open() for d in self.drawers):     # not when the other panel has just replaced it
            self.drawers[drawer].setFocus(Qt.FocusReason.TabFocusReason)

    def show_log(self, on: bool) -> None:
        """The log panel at the bottom of the window (the side menu icon)."""
        self.log_panel.setVisible(on)
        self.log_btn.setToolTip(_("Schowaj dziennik zdarzeń") if on else
                                _("Dziennik zdarzeń") + " - " + _("Połączenia padów, master, tryb konsoli, błędy, aktualizacje"))

    def save_settings(self) -> None:
        """Store the window geometry, splitter and log state, selected pad, view and the Test lock in receiver_ui.ini."""
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("split", self.split.saveState())
        self.settings.setValue("log_open", self.log_btn.isChecked())
        self.settings.setValue("slot", self.ed.slot)
        self.settings.setValue("view", self.edit_view)
        self.settings.setValue("test_block", self.test_panel.block.isChecked())
        self.settings.sync()

    def open_settings(self) -> None:
        """Open the settings (created on first use): a page of this window, or a window of its own (full screen, Console layout)."""
        embedded = not self.fullscreen() and self.ui_mode != "console"
        dlg = self.settings_dlg
        if dlg is not None and dlg.embedded != embedded:       # the other form was asked for (full screen was switched): build it anew
            if dlg.restarting:                                 # deleting it would lose the restart it is waiting for
                self.settings_btn.setChecked(False)
                return
            dlg.hide()
            if self.main_stack.currentWidget() is dlg:
                self.main_stack.setCurrentIndex(0)             # else the stack would show the page before it, the Diagnostics
            self.main_stack.removeWidget(dlg)
            dlg.deleteLater()
            self.settings_dlg = dlg = None
        if dlg is None:
            dlg = self._take_settings("page" if embedded else "window")
        if not (embedded and dlg.isVisible()):     # the page is open already (the pairing bar, the tray): its unsaved edits stay
            dlg.present()
        if embedded:
            if self.diag_btn.isChecked():
                self.diag_btn.setChecked(False)
            self.main_stack.setCurrentWidget(dlg)
        self.settings_btn.setChecked(embedded)     # a click checked it; with the settings in their own window no page is open here

    def _new_settings(self, embedded: bool, lazy: bool = False) -> ConsoleSettings:
        """A settings window wired to this window (saving restarts the receiver when something needs it)."""
        dlg = ConsoleSettings(self, embedded=embedded, lazy=lazy)
        dlg.saved.connect(self.restart)
        dlg.elevate.connect(lambda: self.restart(admin=True))
        dlg.restart.connect(self.restart)
        dlg.applied.connect(self.slow_tick)
        dlg.applied.connect(self.rumble_page.refresh)      # it shows the main settings a profile inherits
        return dlg

    def _init_warm(self) -> None:
        """The settings forms: the one in use, the one built in the background for its use, and the build's one timer.

        The build starts a little after startup (see warm_settings).
        """
        self.settings_dlg = None
        self._warming: tuple[str, ConsoleSettings] | None = None
        self._warm_timer = QTimer(self, singleShot=True)    # one timer: a second warm_settings call restarts it, never doubles it
        self._warm_timer.timeout.connect(self.warm_settings)
        self._warm_timer.start(WARM_DELAY_MS)

    def _warm_kind(self) -> str:
        """Which settings form the window will need next: the Console layout's model, the page (PC) or the window (full screen)."""
        if self.ui_mode == "console":
            return "model"
        return "window" if self.fullscreen() else "page"

    def _has_settings(self, kind: str) -> bool:
        """Whether the form for ``kind`` is already made."""
        if kind == "model":
            return self._settings_model is not None
        dlg = self.settings_dlg
        return dlg is not None and dlg.embedded == (kind == "page")

    def warm_settings(self) -> None:
        """Build the settings form the window will need, one tab per call, chained on a short timer while nothing happens.

        The whole form at once is over a second of widgets on a slow PC - the window froze on the first opening. In steps,
        nobody notices, and opening is instant. Never while a game is in front; a layout change (PC / Console / full
        screen) switches to the form that layout needs.
        """
        kind = self._warm_kind()
        if self._has_settings(kind):
            self._drop_warming()                # a form for another layout is no longer needed
            return
        if rx_games.in_game():
            self._warm_timer.start(WARM_RETRY_MS)
            return
        if self._warming is None or self._warming[0] != kind:
            self._drop_warming()
            self._warming = (kind, self._new_settings(kind != "window", lazy=True))
            self._warming[1].hide()             # explicitly: made while this window is hidden (the tray), it would show up with it
        if self._warming[1].build_next():
            self._warm_timer.start(WARM_STEP_MS)
        else:
            self._take_settings(kind)

    def _drop_warming(self) -> None:
        """Throw away a half-built form that is no longer the one needed."""
        if self._warming is not None:
            self._warming[1].deleteLater()
            self._warming = None

    def _take_settings(self, kind: str) -> ConsoleSettings:
        """The form for ``kind``: the background one (finished now if needed - with a busy cursor) or a new one; then put in place."""
        if self._warming is not None and self._warming[0] == kind:
            dlg = self._warming[1]
            self._warming = None
        else:
            dlg = self._new_settings(kind != "window", lazy=True)
        if not dlg.built():
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                dlg.finish()
            finally:
                QApplication.restoreOverrideCursor()
        if kind == "model":
            self._settings_model = dlg
            dlg.hide()                          # explicitly hidden: showing the main window again must not reveal it
        else:
            self.settings_dlg = dlg
            if dlg.embedded:
                dlg.dismissed.connect(self.close_settings)
                self.main_stack.addWidget(dlg)
        return dlg

    def settings_model(self) -> ConsoleSettings:
        """The settings window the Console layout reads and writes: the page form, made on first use and kept hidden."""
        if self._settings_model is None:
            return self._take_settings("model")
        return self._settings_model

    def settings_model_or_none(self) -> ConsoleSettings | None:
        """The hidden settings window, or None before the Console layout first needed it."""
        return self._settings_model

    def close_settings(self) -> None:
        """Leave the embedded settings page for the pad view (the changes that were not saved are dropped, as a closed window does)."""
        self.main_stack.setCurrentIndex(0)
        self.settings_btn.setChecked(False)

    def toggle_settings(self) -> None:
        """The Settings icon: open the page, or - while it is shown - go back."""
        if self.settings_dlg is not None and self.settings_dlg.embedded and self.main_stack.currentWidget() is self.settings_dlg:
            self.close_settings()
        else:
            self.open_settings()

    def _sender_label(self, online: bool, build: tuple[Any, ...] | None, batt: tuple[int, bool] | None = None) -> None:
        """"● Sender online · a1b2c3d" (+ the battery glyph); a different version than the receiver -> yellow and a hint to update.

        `batt` = (percent, charging) of the sender device's own battery, None when it has none (a Raspberry Pi): the pill
        then shows no percentage and no charge fill.
        """
        if not online:
            self._sender_stale = None
            self.sender.setText(_("●  Nadajnik offline"))
            self.sender.setToolTip(plain_tip(_receiver_tip()))
            self.sender.set_battery(None)
            set_prop(self.sender, "level", "bad")
            return
        src = S.peer[0] if S.peer else ""
        mine = rx_update.version()[0]
        text = _("●  Nadajnik online")                 # the address is in the tooltip; the battery is the pill's own glyph
        if build and build[0]:
            text += f"  ·  {build[0]}"
        stale = bool(build and build[0] and mine and build[0] != mine)
        self._sender_stale = (build[0], mine) if build and stale else None   # the description in the update banner (not only colour)
        tip = (_("Nadajnik: wersja {s}, receiver: {r} - kliknij Aktualizuj").format(
                   s=rx_update.describe(*build), r=rx_update.describe(*rx_update.version()[:2])) if build and stale else
               _("Nadajnik: wersja {s}").format(s=rx_update.describe(*build)) if build and build[0] else
               _("Nadajnik nie podaje wersji (starsza wersja albo nie klon git)"))
        if batt:
            tip = _("Bateria nadajnika: {pct}%").format(pct=batt[0]) + (_(" (ładuje się)") if batt[1] else "") + "\n" + tip
            fill = LEVEL[ST.battery_level(batt[0], False, ST.low_pct())]      # the fill follows the level, not "charging"
            self.sender.set_battery(batt[0], fill, batt[1])
        else:
            self.sender.set_battery(None)
        self.sender.setText(text)
        self.sender.setToolTip(plain_tip((_("Adres nadajnika: {ip}").format(ip=src) + "\n" if src else "") + tip + "\n" + _receiver_tip()))
        set_prop(self.sender, "level", "warn" if stale else "ok")

    def restart(self, admin: bool = False) -> None:
        """A restart (the button, the tray, saved settings).

        An ordinary window close, and the receiver starts again by itself after releasing the ports and virtual pads. admin:
        the new process as administrator (UAC, HIDMaestro).
        """
        print("Restart requested from the window" + (" (as administrator)" if admin else ""))
        S.restart = "admin" if admin else True
        self.quit()

    def quit(self) -> None:
        """Shut the window down: flush edits, release the Test lock and shortcuts, save the state and leave the application."""
        self.flush()
        self.test_panel.cancel()
        self.leave_access()
        rx_testmode.set_active(False)          # the pad shortcuts return
        for i in range(C.NUM_PADS):            # closing from the Test view: the output to the game returns before cleanup
            P.block(i, False)
        self.save_settings()
        if self.tray:
            self.tray.hide()
        QApplication.instance().quit()

    # ---------- selection and changes ----------
    def _tile_clicked(self, slot: int) -> None:
        """A click on a pad tile selects that pad; a click on the selected one opens its details (the Diagnostics), another click closes.

        While the Diagnostics are open a click on another tile only changes the pad shown there.
        """
        if self.diag_btn.isChecked():
            if slot == self.ed.slot:
                self.diag_btn.setChecked(False)
            else:
                self.select_pad(slot)
        elif slot != self.ed.slot:
            self.select_pad(slot)
        elif self.view != "test":
            self.diag_btn.setChecked(True)

    def show_diag(self, on: bool) -> None:
        """The Diagnostics icon: swap the pad drawing + editor for the diagnostics tab (and back)."""
        if on:
            self.settings_btn.setChecked(False)
        self.main_stack.setCurrentIndex(1 if on else 0)
        if on:
            self.diag_page.refresh()
        self.diag_btn.setToolTip(_("Zamknij diagnostykę") if on else
                                 _("Diagnostyka") + " - " + _("Opóźnienie, jitter i straty pakietów w sieci oraz jakość "
                                                              "łącza Bluetooth każdego pada na żywo"))

    def on_tab(self, i: int) -> None:
        """Another editor tab (the panel keeps its width).

        Entering Dostępność reloads the stored values, leaving it saves an edit and stops the wizard.
        """
        if self.tabs.widget(i) is self.access_scroll:
            self.access_page.refresh()
        else:
            self.leave_access()

    def leave_access(self) -> None:
        """Stop the accessibility wizard and save a slider edit still waiting (a tab change, closing the panel, hiding, quitting)."""
        self.access_page.cancel()
        self.access_page.flush()

    def select_pad(self, slot: int) -> None:
        """Edit another pad: apply pending changes, switch the editor and the Test panel, then refresh everything."""
        self.flush()
        if slot != self.ed.slot:
            self.ed.set_slot(slot)
            self.profile_bar.close_new()
        for t in self.strip.tiles:
            t.set_selected(t.slot == slot)
        self.details_stack.setCurrentIndex(slot)
        self.details_view.set_slot(slot)
        self.strip.ensure_visible(slot)
        self.test_panel.set_slot(slot)
        self.access_page.set_slot(slot)
        self.sync_block()
        self.refresh_all()
        if self.view == "details":
            self.details_view.refresh()        # its page may never have been filled: not empty until the next slow pass
        elif self.diag_btn.isChecked():
            self.cards[slot].update_state(time.monotonic())    # the same for the latency on its card in the Diagnostics

    def set_view(self, view: str) -> None:
        """Switch between Result, Physical and Test; entering or leaving Test activates / cancels the Test panel and updates the lock."""
        was_test, self.view = self.view == "test", view
        if view in ("out", "in"):
            self.edit_view = view
        elif not was_test:
            rx_testmode.rearm()                # entering Test after leaving from the pad (Options + Create) - works again
        self.seg.set(view)
        self.exit_hold = None
        self._apply_view()
        if was_test and view != "test" and self.ui_mode == "console" and self.cshell.home_mode == "test":
            self.cshell.open_home("remap")     # the Console shell's own Test screen must follow, or it stays up and ignores the pad
        if was_test != (view == "test"):
            self.test_panel.activate(view == "test")
        self.sync_block()
        self.live_tick()

    def _apply_view(self) -> None:
        """The Test view: the test panel on the right, the drawing without badges and clicking, the hint under the pad."""
        test, details = self.view == "test", self.view == "details"
        self.pad.set_test(test)
        self.pad.setVisible(not details)
        self.details_view.setVisible(details)
        if details:
            self.details_view.set_slot(self.ed.slot)
            self.details_view.refresh()
            self.close_panel()
            hint = ""
        elif test:
            self.open_panel("test")
            hint = _("Naciskaj przyciski, ruszaj gałkami, dotykaj touchpada - wszystko widać na żywo.")
            if self.fullscreen():
                hint += " " + _("Przytrzymaj ○, aby wyjść z testu.")
            hint += " " + _("Skróty padów są wyłączone.")
            self.test_exit.setToolTip(_("Naciśnij Options + Create na padzie master, aby zakończyć test.")
                                      if rx_settings.cur.master.pad else
                                      _("Naciśnij Options + Create na dowolnym padzie, aby zakończyć test."))
        else:
            hint = _("Kliknij część pada, aby ją zremapować.")
            self.pad.set_selected(self.part)
            if self.panel_page == "test":         # leaving the Test view: back to the editor of the chosen part, or no panel
                if self.part is not None:
                    self.open_panel("edit")
                else:
                    self.close_panel()
        self.pad_hint.setText("" if test else hint)
        self.test_hint.setText(hint if test else "")
        self.test_panel.motion_card.setVisible(test)
        self.stage_box.setVisible(not test and self.ui_mode != "console")

    def sync_block(self) -> None:
        """The output lock to the game.

        Only the pad under test, only in the Test view, with the option on and the window active - going to a game (another
        window in front), minimising or hiding gives the pad back at once.
        """
        test = (self.view == "test" and not rx_testmode.escaped and self.isVisible() and not self.isMinimized()
                and self.isActiveWindow())
        self.test_badge.setVisible(test)
        rx_testmode.set_active(test)           # all pads' shortcuts stand still, the master's Options + Create leaves
        on = test and (self.test_panel.block.isChecked() or self.test_panel.selftest.busy)     # the self-test always locks
        if self.listening and self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            on = True                          # binding a button in the Console layout: the pressed one must not reach the game
        if self.access_page.wiz is not None and self.isVisible() and not self.isMinimized() and self.isActiveWindow():
            on = True                          # the accessibility wizard: circling the sticks must not move the game
        for i in range(C.NUM_PADS):
            if not rx_pairing.holds(i):        # the pairing sequence is pressed on it: only the session gives it back to the game
                P.block(i, on and i == self.ed.slot)

    def _wire_pad_signals(self) -> None:
        """Connect the signals that pad threads emit: the Test view escape (rx_testmode) and the minimised game (rx_minimize)."""
        self.test_escaped.connect(self._test_escaped)
        rx_testmode.on_escape = self.test_escaped.emit
        self.show_requested.connect(self.bring_to_front)
        rx_minimize.on_show_receiver = self.show_requested.emit
        self.console_changed.connect(self.console_mode_changed)       # the console mode (the TV) on / off -> the layout follows
        rx_console.on_mode = self.console_changed.emit

    def _test_escaped(self) -> None:
        """Options + Create from the pad (rx_testmode).

        The lock is already lifted on the network thread - the window returns to the previous view.
        """
        if self.view == "test":
            self.set_view(self.edit_view)
            self.note(_("Wyjście z widoku Test z pada (Options + Create)"), "ok")

    def on_block_toggled(self, _on: bool) -> None:
        """The Test lock option was toggled: remember it and apply it."""
        self.save_settings()
        self.sync_block()

    def on_part(self, name: str) -> None:
        """A pad part or a remap chip was clicked: show its editor (ignored in the Test view; the Details give way to the pad)."""
        if self.view == "test":
            return
        if self.ui_mode == "console":
            self.cshell.part_clicked(name)
            return
        if self.view == "details":
            self.set_view(self.edit_view)
        self.show_part(next((stick for stick, press in L3_OF.items() if press == name), name))     # the chip of L3 / R3 = its stick
        self.tabs.setCurrentIndex(0)
        self.open_panel("edit")

    def show_part(self, name: str | None) -> None:
        """Select a pad part (None = none) on the drawing and load it in the editor (without opening the panel)."""
        self.part = name
        self.pad.set_selected(name)
        self.part_page.show_part(name)

    def on_profile(self, key: str) -> None:
        """Another profile was chosen in the list."""
        self.flush()
        self.ed.select(key)
        self.refresh_all()

    def on_create(self, text: str, copy_current: bool) -> None:
        """Create a game profile for the typed program."""
        self.flush()
        ok, msg = self.ed.new_game(text, copy_current)
        if ok:
            self.profile_bar.close_new()
            self.refresh_all()
            self.tabs.setCurrentIndex(0)
            self.diag_btn.setChecked(False)     # the notice and the form lie over the Diagnostics too, which would hide the editor
            self.open_editor()             # creating and editing are one flow: the new profile opens in the editor
        self.note(msg, "warn" if ok else "bad")

    def on_delete(self) -> None:
        """Delete the current game profile."""
        self.flush()
        ok, msg = self.ed.delete_current()
        self.refresh_all()
        self.note(("✓ " if ok else "") + msg, "ok" if ok else "bad")

    def on_vpad(self, choice: str) -> bool:
        """The quick virtual pad switch (profile bar, Console): set it on the edited profile and save it at once; -> saved."""
        self.ed.set_vpad_kind(choice)
        return self.do_apply(True)

    def cycle_vpad(self, step: int) -> bool:
        """The quick switch one step further (Console: a button): Like the pad -> PlayStation -> Xbox -> ...; -> saved."""
        return self.on_vpad(QUICK_VPAD[(QUICK_VPAD.index(self.ed.quick_vpad()) + step) % len(QUICK_VPAD)])

    def on_edit(self) -> None:
        """A change from a panel: refresh the badges and the list of changes; it reaches the pad after a short delay.

        The send is scheduled first, so a failure while refreshing the window can never keep the change from the pad.
        """
        self.apply_timer.start()
        self.pad.set_profile(self.ed.prof)
        self.update_chips()
        self.update_changes()
        self.update_status()

    def on_undone(self) -> None:
        """A change was undone from the list: refresh the panels and send the profile."""
        self.refresh_all()
        self.apply_timer.start()

    def flush(self) -> None:
        """A change waiting to be sent must reach the old profile before switching."""
        if self.apply_timer.isActive():
            self.do_apply(False)

    def do_apply(self, save: bool) -> bool:
        """Send the edited profile to the pad (and save it to remap.json when `save`); -> False and a message on failure."""
        self.apply_timer.stop()
        ok, msg = self.ed.apply(save)
        if not ok:
            self.note(msg, "bad")
            return False
        if save:
            self.refresh_all()
            self.note("✓ " + msg, "ok")
        else:
            self.update_profile_bar()
            self.update_status()
        return True

    def save(self) -> None:
        """Save the profile (Ctrl+S)."""
        self.do_apply(True)

    def revert(self) -> None:
        """Go back to the saved version of the profile."""
        self.ed.revert()
        self.refresh_all()
        self.do_apply(False)

    def reset(self) -> None:
        """Remove all changes of the profile (Delete all)."""
        self.ed.reset_all()
        self.refresh_all()
        self.do_apply(False)

    # ---------- refreshing the view ----------
    def refresh_all(self) -> None:
        """Reload every panel from the current profile."""
        self.update_profile_bar(force=True)
        self.part_page.refresh()
        self.rumble_page.refresh()
        self.gyro_page.refresh()
        self.pad.set_pad(self.ed.slot, drawing_kind(self.ed.slot))   # first: another pad's arrows do not grow
        self.pad.set_profile(self.ed.prof)
        self.update_chips()
        self.update_changes()
        self.update_status()

    def update_chips(self) -> None:
        """The remap chips under the stage: the links the pad draws as arrows, with their colours."""
        chips = []
        for link in self.pad.links:
            src = self.pad.name_of(link.src)
            if link.dst is None:
                text = f"{src} → {_('wył.')}"
            else:
                text = f"{src} {'⇄' if link.swap else '→'} {self.pad.name_of(link.dst)}"
            chips.append(Chip(link.colour, text, link.src))
        self.chips.set_chips(tuple(chips))

    def update_profile_bar(self, force: bool = False) -> None:
        """Refresh the profile list (with the programs seen recently).

        The 400 ms pass calls this all the time; the widgets are touched only when something they show changed (force: after
        an edit, when the combo may have been changed by the user).
        """
        src = rx_profsrc.source(self.ed.slot)
        state = (tuple(self.ed.profiles()), self.ed.key, self.ed.info(), tuple(rx_games.recent), self.ed.quick_vpad(), src,
                 S.active[self.ed.slot])
        if force or state != self._bar_state:
            self._bar_state = state
            self.profile_bar.reload(list(state[0]), state[1], state[2], list(state[3]), state[4])
            names = {k: n for k, n, _use in state[0]}
            self.ed_name.setText(_("Edytujesz profil: {name}").format(name=names.get(state[1], "")))
            self.profile_bar.set_state(*self._profile_line(src, names, state[1], state[6]))
            has = S.store.has(S.game_key(S.profile_key(self.ed.slot), src.played))
            self.profile_bar.set_now(rx_profsrc.now_line(src, has), rx_profsrc.explain(src))

    @staticmethod
    def _profile_line(src: rx_profsrc.ProfileSource, names: dict[str, str], edited: str, active: str) -> tuple[str, str, str]:
        """The pill by the profile: is it in force on the pad now -> (text, level, tooltip with the reason).

        A game profile takes over by itself while its game is in front, so the line says which one applies instead of leaving
        the user to guess whether the chosen profile is the one the game gets.
        """
        use = names.get(active) or rx_profsrc.name(src)
        if edited != active:
            why = _("Edytujesz „{edit}”, ale teraz obowiązuje „{use}”").format(edit=names.get(edited, ""), use=use)
            return _("Nie obowiązuje"), "warn", why
        text = {rx_profsrc.PINNED: _("Obowiązuje · ręcznie"), rx_profsrc.GAME: _("Obowiązuje · auto")}.get(src.kind, _("Obowiązuje"))
        return text, "ok", rx_profsrc.explain(src) + "\n" + _("Profile gier włączają się same, gdy dana gra jest na wierzchu.")

    def update_changes(self) -> None:
        """Refresh the list of changes and the tab title with their count."""
        n = self.changes_page.refresh()
        self.tabs.setTabText(self.tabs.indexOf(self.changes_page), _("Zmiany ({n})").format(n=n) if n else _("Zmiany"))
        by = self.ed.change_counts()
        self.rail.set_counts([by["part"], by["rumble"], by["gyro"], 0, n])

    def note(self, text: str, level: str) -> None:
        """A message covering the profile status for a few seconds (saved, an error, a profile created).

        The status line is in the editor; while the editor is closed, the PC layout shows the message as a notice (the Console
        layout has its own place for it). An offer it covers goes back to the queue: it is made only once per game.
        """
        self.note_text, self.note_until = (text, level), time.monotonic() + NOTE_S
        self.update_status()
        if self.ui_mode == "pc" and self.isVisible() and not self.status.isVisible():
            if self._offer is not None and self.toast.isVisible() and self.toast.tag.startswith("offer:"):
                rx_autonote.requeue([self._offer])
            self.toast.show_note("note", text, [], NOTE_S)

    def update_status(self) -> None:
        """Show the transient note, or else the profile status, and enable Save / Revert accordingly."""
        if self.note_text and time.monotonic() < self.note_until:
            level, text = self.note_text[1], self.note_text[0]
        else:
            level, text = self.ed.status()
        self.status.setText(text)
        set_prop(self.status, "level", level)
        modified = self.ed.modified()
        set_prop(self.save_btn, "primary", modified or level == "warn")
        self.revert_btn.setEnabled(modified)

    def live_tick(self) -> None:
        """The live pad drawing (30 Hz, only a visible window); in TV mode also controlling the window with the pad."""
        self.pad.set_editing_aids(self.ui_mode != "console")
        now = time.monotonic()
        self.nav.tick(now)
        if self.ui_mode == "console":
            self.cshell.pair_poll()
        live = P.live(self.ed.slot)
        s = "_out" if self.view == "out" else ""
        pressed, ls, rs = live["pressed" + s], live["ls" + s], live["rs" + s]
        if live["tilt"] and not s:             # the tilt drives an input: draw what the game gets for it, not the pad's own input
            pressed, ls, rs = self._with_tilt(live, pressed, ls, rs)
        kind = drawing_kind(self.ed.slot)
        renamed = kind != self.pad.kind        # the pad's kind arrived after its id: its buttons have other names
        self.pad.set_pad(self.ed.slot, kind)
        if renamed:
            self.update_chips()
        self.pad.set_live(pressed, ls, rs, live["l2" + s], live["r2" + s])
        self.pad.tick(now)
        if self.ui_mode == "console":
            self.cshell.tick(now)
        if self.view == "test":
            t = self.test_panel.tick(now, live)
            self.pad.set_touch(t["touch"], t["tp"])
            self._exit_hold(now, set(live["pressed"]) >= rx_cnav.TEST_EXIT if self.ui_mode == "console" else "circle" in live["pressed"])
        else:
            self.gyro_page.set_live(self.ed.key == live["active"], live["gyro_on"])
        self.access_page.tick(now)             # the wizard runs on the window clock, in whichever view
        on_gyro = self.gyro_page.isVisible()   # the open editor on its Gyro tab: a closed one must not leave a preview over the pad
        if on_gyro:
            self.gyro_page.tilt.tick()
        tilt = self.gyro_page.tilt
        aim = on_gyro and self.gyro_page.aim_cat.is_open() and self.ed.gyro()["mode"] != "off"    # no preview of a feature that is off
        self.gyro_preview.tick(aim, self.ed.gyro(), S.states[self.ed.slot].gyro,
                               self.ed.key == live["active"] and live["gyro_on"], live["rs_out"])
        self.tilt_preview.set_offset(self.gyro_preview.height() + PREVIEW_GAP if aim else 0)    # both open: the tilt one under the aim one
        self.tilt_preview.tick(on_gyro and tilt.any_open() and tilt.cfg.enabled, self.ed.slot, tilt.cfg)

    @staticmethod
    def _with_tilt(live: dict[str, Any], pressed: Iterable[str], ls: Sequence[int],
                   rs: Sequence[int]) -> tuple[list[str], Sequence[int], Sequence[int]]:
        """The view of the pad's own input, with the stick / d-pad / button that the tilt drives replaced by the output."""
        target = live["tilt"]
        if target == "left":
            ls = live["ls_out"]
        elif target == "right":
            rs = live["rs_out"]
        keep = {n for n in live["pressed_out"] if n in ("l3", "r3") or (target == "dpad" and n.startswith("dpad"))}
        return sorted(set(pressed) | keep), ls, rs

    def _exit_hold(self, now: float, held: bool) -> None:
        """Leave the Test view with the pad under test (it does not control the window then).

        PC layout in TV mode: ○ held EXIT_HOLD_S. Console layout: L1 + R1 held rx_cnav.TEST_EXIT_S (``held`` says whether they are).
        """
        console = self.ui_mode == "console"
        if not (held and (console or self.fullscreen())):
            self.exit_hold = None
        elif self.exit_hold is None:
            self.exit_hold = now
        elif now - self.exit_hold >= (rx_cnav.TEST_EXIT_S if console else EXIT_HOLD_S):
            self.set_view(self.edit_view)

    def slow_tick(self) -> None:
        """Every 400 ms; an error in one pass must not stop the refreshing forever."""
        try:
            self._slow()
        except Exception:           # noqa: BLE001 - one bad pass must not stop the refresh timer
            print("GUI refresh error:")
            traceback.print_exc()

    def _slow(self) -> None:
        """The 400 ms pass.

        Place the window after a game, bring it forward for a new pad, refresh the sender label, banner, Bluetooth
        indicator, pad cards, low battery notices, the window title, the editor sync and the tray tooltip / icon.
        """
        now = time.monotonic()
        if self._place_pending and not rx_games.in_game():
            self._screens_settled()
        self._pads_connected()
        self.update_pad_column()
        rx_diag.sample(now)                        # the history behind the Diagnostics tab fills also while the tab is closed
        if self.diag_btn.isChecked() and self.isVisible():
            self.diag_page.refresh(now)
        if self.view == "details" and self.isVisible():
            self.details_view.refresh(now)
        online = S.sender_online(now)
        self._refresh_sender_label(online)
        self._refresh_banner()
        self._refresh_pair_bar()
        self._bt_refresh(now)
        low_any, tips = self._refresh_cards(now)
        title = _("DualSense bridge - NISKA BATERIA") if low_any else "DualSense bridge"
        if title != self.windowTitle():
            self.setWindowTitle(title)
        self._refresh_editor()
        self._refresh_notes()
        self._refresh_tray(online, tips, low_any)
        self.log_panel.tick()

    def _refresh_notes(self) -> None:
        """Show what the foreground watcher queued: a pad took a game profile (with an undo), a game has no profile yet (an offer).

        Notes wait while the window is not in front (the user is in the game), in the Console layout (the notice lies over the PC
        layout and needs the mouse) and while another notice is up; they are shown one at a time, oldest first (the switch
        before the offer). A switch that got old meanwhile (rx_autonote.MAX_AGE_S) is not shown.
        """
        if not self.isActiveWindow() or self.ui_mode == "console" or self.toast.isVisible():
            return
        notes = rx_autonote.take()
        if not notes:
            return
        n = notes[0]
        rx_autonote.requeue(notes[1:])
        pad = _("Pad {n}").format(n=n.slot + 1)
        if n.kind == rx_autonote.SUGGEST:
            self._offer = n
            self.toast.show_note(f"offer:{n.slot}:{n.exe}", _("{pad}: {exe} nie ma jeszcze profilu.").format(pad=pad, exe=n.exe),
                                 [("create", _("Utwórz profil"), True), ("later", _("Nie teraz"), False)], 20)
        else:
            self.toast.show_note(f"switch:{n.slot}:{n.exe}",
                                 _("{pad} → {exe}. W innym oknie wraca profil domyślny.").format(pad=pad, exe=n.exe),
                                 [("undo", _("Cofnij"), False)], 6)

    def _toast_acted(self, tag: str, ident: str) -> None:
        """A button of the notice: take the automatic switch back, or create the game's profile and open its editor."""
        kind, slot_s, exe = tag.split(":", 2)
        slot = int(slot_s)
        if kind == "switch" and ident == "undo":
            rx_autonote.undo(slot, exe)
            self.refresh_all()
            self.note(_("Profil gry {exe} nie włączy się sam do restartu receivera.").format(exe=exe), "ok")
        elif kind == "offer" and ident == "create":
            self.select_pad(slot)
            self.on_create(exe, True)

    def _refresh_sender_label(self, online: bool) -> None:
        """Redraw the sender label when its online state, build, battery (or the low battery threshold) or address changed."""
        build = S.sender_build[:2] if S.sender_build else None
        batt = S.sender_batt if online else None
        state = (online, build, batt, S.peer[0] if S.peer else None, ST.low_pct())
        if state != self.online:
            self.online = state
            self._sender_label(online, build, batt)

    def _refresh_cards(self, now: float) -> tuple[bool, list[str]]:
        """Update every pad card; return (some pad is low, the tooltip lines of the pads that are wanted or connected)."""
        low_any, tips = False, []
        for c in self.cards:
            i = c.slot
            low_any = c.update_state(now) or low_any
            pct, flags = S.batt_info[i]
            if S.want[i].is_set() or S.alive[i]:
                tips.append(ST.battery_tip(i, pct, flags))
            if self.battery.check(i, pct, flags):
                self._warn_low_battery(i, pct)
        measure = self.isVisible()               # a window in the tray does not compute the latency medians
        for slot in self.strip.shown:
            self.strip.tiles[slot].set_data(tile_data(slot, now, measure))
        shown = tile_data(self.ed.slot, now, False)
        self.charge_badge.set_state(shown.pct, shown.charging and self.view != "test")   # the Test view's small stage: no room
        if self.ui_mode == "console" and measure:
            self.cshell.refresh(now)
        return low_any, tips

    def _warn_low_battery(self, i: int, pct: int) -> None:
        """The first low reading of a discharge: a log line and (if enabled) a tray notification."""
        ev.warn(_("{pad}: niska bateria ({pct}%)").format(pad=ev.pad_name(i), pct=pct))
        if self.tray and C.LOW_BATT_NOTIFY:
            self.tray.showMessage(_("Niska bateria"), _("Pad {n}").format(n=i + 1) + f": {pct}%",
                                  QSystemTrayIcon.MessageIcon.Warning, 8000)

    def _refresh_editor(self) -> None:
        """Sync the profile editor with the pad ids; otherwise refresh the bars that depend on the sender."""
        if self.ed.sync() or self._follow_game():     # e.g. the pad id arrived - the pad's profile changed its key
            self.refresh_all()
        else:
            self.update_profile_bar()
            self.update_status()
            self.part_page.update_caps()       # the sender arrived / updated - the trigger resistance warning

    def _follow_game(self) -> bool:
        """Show a game's profile in the list when it takes over, and the pad's own again after the game; -> True when switched.

        Only while the list shows the profile that was in use: a profile picked to be edited, unsaved changes and an open editor
        stay as they are.
        """
        slot, before = self.ed.slot, self._in_force
        now = S.active[slot]
        self._in_force = (slot, now)
        if before == self._in_force or before != (slot, self.ed.key):
            return False
        game = rx_profsrc.source(slot).kind == rx_profsrc.GAME
        if not (game or self.ed.key == self._followed) or self.ed.modified() or (self.right_col.isVisible() and self.panel_page == "edit"):
            return False
        self._followed = now if game else ""
        self.ed.select()
        return True

    def _refresh_tray(self, online: bool, tips: list[str], low_any: bool) -> None:
        """Update the tray tooltip and icon when they changed."""
        tip = (f"DualSense bridge\n{_('Nadajnik')}: " + ("online" if online else "offline") + "\n"
               + ("\n".join(tips) if tips else _("Brak podłączonych padów")))
        if not C.KEY:                          # fail-closed, but game input is open to the whole network: say so
            tip += "\n" + _("⚠ Bez klucza: każdy w sieci może sterować padami w grach - sparuj nadajnik")
        if self.tray and (tip != self.tip or low_any != self.low_any):
            self.tray.setToolTip(tip)
            self.tray.setIcon(self.icons[low_any])
        self.tip, self.low_any = tip, low_any


def _int(v: Any, default: int) -> int:
    """int(v), or `default` when it is not a number."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


WM_QUERYENDSESSION = 0x0011


def session_end(*_args: Any) -> None:
    """Windows is shutting down / restarting / logging off (Start, Big Picture, shutdown.exe).

    The console mode on -> OFF before the process is closed, so that after startup the picture is not on the TV only.
    """
    if rx_console.power_off(_("wyłączanie Windows")):
        print("Windows session ending - console mode switched off")


NATIVE_MSG_TYPES = (b"windows_generic_MSG", "windows_generic_MSG")


class SessionEndFilter(QAbstractNativeEventFilter):
    """WM_QUERYENDSESSION straight from the message loop - works also when Qt does not raise commitDataRequest."""

    def __init__(self) -> None:
        """Resolve the MSG structure lazily, once: the filter sees every native message of the process."""
        super().__init__()
        self._msg: Any = None

    def nativeEventFilter(self, event_type: Any, message: Any) -> tuple[bool, int]:
        """Look for WM_QUERYENDSESSION in native Windows messages and run session_end; never swallows the message."""
        if event_type in NATIVE_MSG_TYPES:
            if self._msg is None:
                import ctypes.wintypes
                self._msg = ctypes.wintypes.MSG
            if self._msg.from_address(int(message)).message == WM_QUERYENDSESSION:
                session_end()
        return False, 0


_session_filter = None      # a reference - the filter must not be garbage collected


def _watch_session_end(app: QApplication) -> None:
    """Hook the Windows session end (Qt's commitDataRequest and, on Windows, the native filter) once."""
    global _session_filter
    if _session_filter is not None:
        return
    _session_filter = SessionEndFilter()
    app.commitDataRequest.connect(session_end)
    if sys.platform == "win32":
        app.installNativeEventFilter(_session_filter)


def create_window(settings_path: str | None = None) -> MainWindow:
    """A QApplication (if there is none yet) + the window. Separate from run_gui so that tests can drive the window without a loop."""
    W.set_app_id()                             # the pad icon on the taskbar instead of Python's
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("DualSense bridge")
    app.setWindowIcon(make_icon(ICON_OK))      # the settings window and notifications too
    app.setQuitOnLastWindowClosed(False)       # closing the window = to the tray
    _watch_session_end(app)                    # Windows shutdown with the console mode -> both screens first
    apply_theme(app)
    path = settings_path or os.path.join(os.path.dirname(C.REMAP_PATH), "receiver_ui.ini")
    return MainWindow(QSettings(path, QSettings.Format.IniFormat))


def run_gui() -> None:
    """Run the GUI: optionally wait for the first pad, create the window and the update checker.

    Handle Ctrl+C, then run the Qt loop and hide the tray icon on exit.
    """
    if C.cfg["gui_wait_pad"]:      # an option: do not create the window or the icon until some pad connects
        while not S.stop.is_set() and not any(w.is_set() for w in S.want):
            S.stop.wait(0.25)
        if S.stop.is_set():
            return
    win = create_window()
    import rx_qt_osk
    rx_qt_osk.install()                      # the on-screen keyboard's window (console mode; Windows with UI Automation only)
    rx_update.mark_up("gui")                 # the probation after an update: the window came up
    rx_update.start_checker(S.stop)          # in the background: whether GitHub has a newer version (the banner)
    app = QApplication.instance()
    try:
        signal.signal(signal.SIGINT, lambda *_: app.quit())   # Ctrl+C in the console = an ordinary close (pad cleanup)
    except ValueError:
        pass                                                   # not the main thread
    if win.tray is None or C.cfg["gui_start_visible"]:        # without the icon the window is the only way to operate
        win.bring_to_front()
    try:
        app.exec()
    finally:
        if win.tray:
            win.tray.hide()
