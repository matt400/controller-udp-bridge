"""Receiver window: the Console mode page of the settings.

Which screen you play on, what happens with the picture and sound in each situation (rx_qt_scenes), when the mode switches and what
is different while it is on. The screens are read again every few seconds while the page is open, so a TV that is switched on
appears by itself; the sound outputs follow, listed in a thread (the enumeration can take a while for a TV that is waking up).
"""
from __future__ import annotations

import queue
import threading
from collections.abc import Iterable
from typing import Any, Final, TypeAlias

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

import rx_audio
import rx_console
import rx_settings
import rx_state as S
from rx_console import DEFAULT_APPS, MINIMIZE_TARGETS, PAD_LOST, ConsoleConfig
from rx_display import DPI_VALUES, Monitor
from rx_i18n import _
from rx_qt_console_util import TabBase
from rx_qt_form import Choice, Fold, Row, Toggle, page_body, section, stack
from rx_qt_glyphs import ICONS, KEYS, KeyLabel, line_icon
from rx_qt_number import NumberInput
from rx_qt_scenes import (NUMBERS_MS, Look, MapView, ModeList, SceneCard, Screen, ScreenCards, connected, look, number, output_screen,
                          show_numbers, sound_names)
from rx_qt_style import px
from rx_qt_widgets import Combo, button, set_desc
import rx_qt_tokens as T

AudioListing: TypeAlias = tuple[int, list[tuple[str, str]], Exception | None]     # (generation, outputs as (stored, label), error)

CAPTURE_TIMEOUT_MS: Final = 15000
AUDIO_POLL_MS: Final = 30       # how often the window looks for the result of a running audio listing
SCREENS_MS: Final = 2000        # how often the connected screens are read while the page is open
TV_RESOLUTIONS: Final = ((0, 0), (1920, 1080), (2560, 1440), (3840, 2160))
WAITS: Final = ((30, "30 s"), (60, "1 min"), (300, "5 min"))
PAD_LOST_LABELS: Final = {"stay": "Nic nie zmieniaj", "off": "To samo, co przy wyłączaniu", "own": "Wybiorę osobno"}
MINIMIZE_LABELS: Final = {"receiver": "Okno receivera", "desktop": "Pulpit", "steam": "Steam Big Picture"}
PICKED_BUTTONS: Final = ("r2", "l2", "share")      # the mode buttons with a picture of their own; any other is picked on the pad


def res_items(resolutions: Iterable[tuple[int, int]]) -> list[tuple[str, str]]:
    """List items ("WxH", "W × H") for resolutions; (0, 0) means unchanged."""
    return [("{}x{}".format(*r), f"{r[0]} × {r[1]}" if r[0] else _("Bez zmiany")) for r in resolutions]


def capital(text: str) -> str:
    """The text with a capital first letter."""
    return text[:1].upper() + text[1:]


class ConsoleModeTab(TabBase):
    """The Console mode page: ``_console_page`` builds it, ``_load_console`` fills it, ``collect`` reads it."""

    toggle_button: str
    captured: Any
    _test_timer: QTimer

    def _init_console(self) -> None:
        """The state behind the page: the screens, the sound outputs and the timers."""
        self.toggle_button = ConsoleConfig().toggle_button
        self._play = ""                                     # the screen you play on, "" = Windows' second screen
        self._audio_tv = ""                                 # an output picked by hand in an older version for the play screen
        self._monitors: list[Monitor] = []
        self.screens: list[Screen] = []
        self._outputs: list[tuple[str, str]] = []           # the sound outputs: (stored, label)
        self._sounds: dict[str, str] = {}                   # the chosen sound of each situation
        self._picks: dict[str, tuple[str, ...]] = {"off": (), "lost": (), "start": ()}
        self._before: tuple[str, ...] = ()                  # the screens lit before the mode went on
        self._badges: list[QWidget] = []
        self._audio_gen = 0                                 # the newest audio listing; an older one that finishes late is dropped
        self._audio_err = False                             # the status line shows the listing error (only that is cleared later)
        self._audio_results: queue.SimpleQueue[AudioListing] = queue.SimpleQueue()
        self._audio_timer = QTimer(self, interval=AUDIO_POLL_MS)
        self._audio_timer.timeout.connect(self._poll_outputs)
        self._screens_timer = QTimer(self, interval=SCREENS_MS)
        self._screens_timer.timeout.connect(self._watch_screens)

    # ---------- building ----------
    def _console_page(self) -> QWidget:
        """The sections from top to bottom."""
        self.test_btn = button(_("Wypróbuj na {s} s").format(s=f"{rx_console.TEST_S:.0f}"))
        self.test_btn.clicked.connect(self._test)
        self.test_btn.setProperty("cskip", True)           # from the couch it is the last row (rx_qt_cdlg)
        return page_body(_("Tryb konsoli"),
                         _("Granie z kanapy: obraz i dźwięk idą na wybrany ekran. Tu ustawiasz, co dzieje się w każdej sytuacji."),
                         self._screens_section(), self._scenes_section(), self._switch_section(), self._during_section(),
                         self._console_fold(), action=self.test_btn)

    def _screens_section(self) -> QWidget:
        """1. The screen you play on: the map, the numbers on the real screens and a card per screen."""
        self.screens_note = KeyLabel("", "lead")
        self.screens_note.setProperty("note", True)
        self.identify = QPushButton(_("Pokaż numery na ekranach"))
        self.identify.setIcon(line_icon(ICONS["numbers"], (T.FG, T.FG), gap=6))
        self.identify.setIconSize(QSize(px(26), px(20)))
        self.identify.setProperty("quiet", True)
        self.identify.setCursor(Qt.CursorShape.PointingHandCursor)
        self.identify.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.identify.clicked.connect(self._identify)
        self.map = MapView(290, 93, 16)
        left = QVBoxLayout()
        left.setSpacing(0)
        left.addWidget(KeyLabel(_("1. Na którym ekranie grasz"), "h2", leading=1.45))
        left.addWidget(self.screens_note)
        left.addSpacing(px(12))
        left.addWidget(self.identify, 0, Qt.AlignmentFlag.AlignLeft)
        top = QWidget()
        row = QHBoxLayout(top)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(24))
        row.addLayout(left, 1)
        row.addWidget(self.map, 0, Qt.AlignmentFlag.AlignVCenter)
        self.cards = ScreenCards()
        self.cards.picked.connect(self._pick_screen)
        box = stack(12, top, self.cards)
        box.setProperty("cskip", True)                     # the Console layout: the first situation has the same choice
        return box

    def _scenes_section(self) -> QWidget:
        """2. The four situations."""
        self.scenes = {"on": SceneCard("on", _("Włączasz tryb konsoli")), "off": SceneCard("off", _("Wyłączasz tryb konsoli")),
                       "lost": SceneCard("lost", _("Pad się rozłączy")), "start": SceneCard("start", _("Startuje komputer"))}
        for key, card in self.scenes.items():
            card.changed.connect(lambda k=key: self._scene_edited(k))
        self.scenes["on"].play.changed.connect(self._pick_screen)
        lost = self.scenes["lost"]
        self.pad_lost = ModeList([(m, _(PAD_LOST_LABELS[m])) for m in PAD_LOST])
        self.pad_lost.setAccessibleName(_("Gdy pad się rozłączy"))
        self.pad_lost.setProperty("ccaption", _("Pad się rozłączy"))
        self.pad_lost.changed.connect(lambda _v: self._scene_edited("lost"))
        lost.controls.insertWidget(0, self.pad_lost)
        self.timeout = Combo([(s, text) for s, text in WAITS])
        self.timeout.setAccessibleName(_("Poczekaj, czy pad nie wróci"))
        self.timeout_row = QWidget()
        wait = QHBoxLayout(self.timeout_row)
        wait.setContentsMargins(0, 0, 0, 0)
        wait.addWidget(KeyLabel(_("Poczekaj, czy pad nie wróci"), "lead"), 1)
        wait.addWidget(self.timeout)
        lost.controls.addWidget(self.timeout_row)
        self.film = KeyLabel(_("Film leci dalej."), "lead")
        self.idle_note = KeyLabel("", "lead")
        self.idle_note.set_link(_("Zmień ten czas"))
        self.idle_note.linked.connect(lambda: self.tabs.setCurrentIndex(self.tabs.indexOf(self.sender_page)))
        for w in (self.film, self.idle_note):
            w.setProperty("cskip", True)
            lost.words.addWidget(w)
        intro = stack(2, KeyLabel(_("2. Co się dzieje z obrazem i dźwiękiem"), "h2", leading=1.45),
                      KeyLabel(_("Rysunek pokazuje wynik: świecą ekrany z obrazem, fale oznaczają dźwięk z ekranu."), "lead"))
        intro.setProperty("cskip", True)                   # the Console layout has this as the name of the page
        return stack(12, intro, *self.scenes.values())

    def _switch_section(self) -> QWidget:
        """3. When the mode switches."""
        self.pick = Choice([(name, f"[{name}]", f"btn_{name}") for name in PICKED_BUTTONS]
                           + [("", _("Inny: wybierz na padzie"), "btn_other")])
        self.pick.setProperty("clisten", True)
        self.pick.changed.connect(self._button_picked)
        self.auto_on = Toggle(_("Włącz, gdy połączy się pad master"), _("Bez ustawionego mastera: gdy połączy się pierwszy pad."))
        self.apps = QPlainTextEdit()
        self.apps.setFixedHeight(px(150))
        self.apps.textChanged.connect(self._apps_state)
        reset = button(_("Przywróć domyślną listę"))
        reset.setProperty("cedits", True)
        set_desc(reset, _("Lista, z którą zaczyna program."))
        reset.clicked.connect(lambda: self.apps.setPlainText("\n".join(DEFAULT_APPS)))
        self.apps_btn = button(_("Edytuj listę"))
        self.apps_btn.setProperty("cskip", True)           # the Console layout edits the list in place
        self.apps_row = Row(_("Nie przełączaj w trakcie gry"), "", self.apps_btn)
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(px(8))
        lay.addWidget(self.apps)
        lay.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft)
        self.apps_edit = Row(_("Programy, przy których wolno przełączać"),
                             _("Po jednym w linii. Pusta lista: przełączaj zawsze, także w grze."), box, stacked=True)
        self.apps_edit.hide()
        self.apps_btn.clicked.connect(lambda: self._show_apps(self.apps_edit.isHidden()))
        return section(_("3. Kiedy się przełącza"),
                       Row(_("Przycisk na padzie"), _("Dwa szybkie naciśnięcia włączają i wyłączają tryb konsoli."), self.pick,
                           stacked=True),
                       self.auto_on, self.apps_row, self.apps_edit)

    def _during_section(self) -> QWidget:
        """4. What is different while the mode is on."""
        self.console_view = Choice([("console", _("Duży, na pada"), "view_big"), ("pc", _("Zwykły"), "view_pc"),
                                    ("keep", _("Nie zmieniaj"), "view_keep")])
        self.keyboard = Toggle(_("Klawiatura ekranowa"), _("Pojawia się, gdy wejdziesz w pole tekstowe."))
        self.minimize = Choice([(t, _(MINIMIZE_LABELS[t]), f"min_{t}") for t in MINIMIZE_TARGETS] + [("", _("Nic nie rób"), "min_none")])
        return section(_("4. W trybie konsoli"),
                       Row(_("Wygląd tego okna"), _("Duży układ obsłużysz padem z kanapy."), self.console_view, stacked=True),
                       self.keyboard,
                       Row(_("Podwójny klik touchpada w grze"), _("Chowa grę i pokazuje wybrane okno. Drugi raz wraca do gry."),
                           self.minimize, stacked=True))

    def _console_fold(self) -> QWidget:
        """The rarely needed options."""
        self.tv_res = Combo(res_items(TV_RESOLUTIONS))
        self.tv_scale = Combo([(v, f"{v} %" if v else _("Bez zmiany")) for v in (0, *DPI_VALUES)])
        self.dbl = NumberInput(rx_console.MIN_DOUBLE_CLICK_MS, 2000, 50, "ms", plain=True)
        return Fold(_("Zaawansowane"),
                    Row(_("Rozdzielczość w trybie konsoli"), _("Ustawiana tylko na ekranie, na którym grasz."), self.tv_res),
                    Row(_("Powiększenie w trybie konsoli"), _("Większe litery i ikony Windows z daleka."), self.tv_scale),
                    Row(_("Najdłuższa przerwa między naciśnięciami"), _("Zwiększ, jeśli podwójne naciśnięcie nie zawsze działa."),
                        self.dbl))

    # ---------- screens ----------
    def _watch_screens(self) -> None:
        """A screen was connected, switched on or off: number them again (the choices stay), and ask for its sound output."""
        if connected() != self._monitors:
            self._load_screens_now()
            self.refresh_async()

    def _load_screens_now(self) -> None:
        """Read the connected screens and show them everywhere."""
        self._monitors = connected()
        before = rx_console.remembered()
        lit = tuple(m.id for m in self._monitors if m.active)
        self._before = before.screens if before is not None and before.screens else lit
        self._show_screens()

    def _show_screens(self) -> None:
        """Number the screens and fill the cards, the lists and the maps."""
        self.screens = number(self._monitors, (self._play, *(i for ids in self._picks.values() for i in ids)))
        self.screens_note.setText(_("Wykryte ekrany: {n}. Nazwy podaje Windows, a numery odpowiadają mapie.").format(
            n=sum(s.here for s in self.screens)))
        items = [(s.id, _("Tylko {name}").format(name=s.name)) for s in self.screens]
        if not self._play:
            items.insert(0, ("", _("Drugi ekran Windows")))
        play = self.scenes["on"].play
        play.set_items(items)
        play.set_data(self._play)
        for key, card in self.scenes.items():
            if key != "on":
                card.picks.load(self.screens, self._picks[key] or self._first_pick())
        self._fill_sounds()

    def _first_pick(self) -> tuple[str, ...]:
        """What "chosen screens" starts from: the first screen that is not the one you play on."""
        rest = [s.id for s in self.screens if s.id != self._played()]
        return tuple(rest[:1] or [s.id for s in self.screens[:1]])

    def _played(self) -> str:
        """The screen the mode uses: the picked one, else the second one (what Windows takes as "second screen only")."""
        if self._play:
            return self._play
        side = [s.id for s in self.screens if s.box[:2] != (0, 0)]
        return side[0] if side else self.screens[0].id if self.screens else ""

    def _pick_screen(self, key: Any) -> None:
        """Another screen to play on, from a card or from the first situation."""
        if key != self._play:
            self._play, self._audio_tv = str(key), ""      # the old screen's output does not belong to the new one
        self._show_screens()

    def _identify(self) -> None:
        """Put the numbers on the real screens for a few seconds."""
        self._badges = show_numbers(self.screens)
        self.identify.setText(_("Numery są na ekranach…"))
        QTimer.singleShot(NUMBERS_MS, self.identify, lambda: self.identify.setText(_("Pokaż numery na ekranach")))

    # ---------- situations ----------
    def _scene_edited(self, key: str) -> None:
        """A picture, a set of screens or a sound was chosen in a situation."""
        card = self.scenes[key]
        self._sounds[key] = card.sound.currentData()
        if key != "on" and card.picture.value() == "pick" and (key != "lost" or self.pad_lost.value() == "own"):
            self._picks[key] = card.picks.value()
        self._show_screens()

    def _fill_sounds(self) -> None:
        """The sounds to choose from: the play screen's, every output, no change (or the one from before the mode)."""
        outputs = sound_names(self._outputs, self.screens)
        for key, card in self.scenes.items():
            items = [] if key == "start" else [("tv", _("Z ekranu, na którym grasz"))]
            if key in ("off", "lost"):
                items.append(("prev", _("Ten sam, co przed trybem konsoli")))
            card.set_sounds([*items, *outputs, ("keep", _("Nie zmieniaj"))], self._sounds.get(key, "keep"))
        self._scenes_changed()

    def _lit(self, key: str) -> tuple[str, ...]:
        """The screens with a picture after a situation."""
        if key == "on":
            return (self._played(),)
        return self._picks[key] or self._first_pick() if self.scenes[key].picture.value() == "pick" else self._before

    def _picture_text(self, key: str) -> str:
        """The same in words."""
        if key != "on" and self.scenes[key].picture.value() == "prev":
            return _("bez zmian") if key == "start" else _("układ sprzed trybu konsoli")
        names = [s for s in self.screens if s.id in self._lit(key)]
        if len(names) == 1:
            return _("tylko {name}").format(name=names[0].name)
        if len(names) == len(self.screens):
            return _("wszystkie ekrany")
        return _("ekrany {n}").format(n=", ".join(str(s.n) for s in names))

    def _heard(self, sound: str) -> tuple[str, str]:
        """(the screen that plays a sound or "", the sound in words)."""
        if sound == "keep":
            return "", _("bez zmian")
        if sound == "prev":
            return "", _("ten sam, co przed trybem konsoli")
        if sound == "tv" and not self._audio_tv:
            play = next((s for s in self.screens if s.id == self._played()), None)
            return (play.id, play.name) if play is not None else ("", "")
        stored = self._audio_tv if sound == "tv" else sound
        at = self._played() if sound == "tv" else ""
        screen = output_screen(stored, self._outputs, self.screens)
        name = dict(sound_names(self._outputs, self.screens)).get(stored, stored)
        return (screen.id if screen is not None else at), (screen.name if screen is not None else name)

    def _result(self, key: str) -> tuple[Look, str, str]:
        """A situation's map, picture and sound in words."""
        at, text = self._heard(self._sounds.get(key, "keep"))
        return look(self.screens, self._lit(key), at), capital(self._picture_text(key)), capital(text)

    def _scenes_changed(self) -> None:
        """Show what every situation ends in now, and only the choices that count."""
        mode, lost = self.pad_lost.value(), self.scenes["lost"]
        results = {key: self._result(key) for key in self.scenes}
        on, off, own = results["on"], results["off"], results["lost"]
        played = next((s.name for s in self.screens if s.id == self._played()), "")
        at, heard = self._heard(self._sounds.get("on", "keep"))
        stay = (on[0], _("Zostaje na {name}").format(name=played),
                _("Zostaje na {name}").format(name=heard) if at else _("Bez zmian"))
        results["lost"] = {"stay": stay, "off": off}.get(mode, own)
        for key, card in self.scenes.items():
            card.show_result(*results[key])
            card.picks.setVisible(key != "on" and card.picture.value() == "pick")
        for key, result in (("stay", on), ("off", off), ("own", own)):
            self.pad_lost.buttons[key].show_look(Look(tuple((*s[:5], False, s[6]) for s in result[0].screens)))
        lost.show_summary(mode != "own")
        lost.choice.setVisible(mode == "own")
        self.film.setVisible(mode == "stay")
        self.timeout_row.setVisible(mode != "stay")
        self.map.show_look(look(self.screens, (self._played(),)))
        self.map.setAccessibleName(_("Układ ekranów. Grasz na: {name}").format(name=played))
        self.cards.load(self.screens, self._played())

    def couch_step(self, key: str, part: str, step: int) -> None:
        """The previous / next option of a situation, from the Console layout: of its ``part`` ("picture", "sound" or "mode")."""
        card = self.scenes[key]
        if part == "mode":
            modes = list(self.pad_lost.buttons)
            self.pad_lost.set(modes[(modes.index(self.pad_lost.value()) + step) % len(modes)])
        elif part == "sound":
            card.sound.setCurrentIndex((card.sound.currentIndex() + step) % card.sound.count())
        elif key == "on":
            ids = [s.id for s in self.screens]
            if ids:
                self._pick_screen(ids[(ids.index(self._played()) + step) % len(ids)])
            return
        else:
            every = tuple(s.id for s in self.screens)
            sets: list[tuple[str, ...]] = [(), *((i,) for i in every), *([every] if len(every) > 1 else [])]
            now = self._lit(key) if card.picture.value() == "pick" else ()
            at = sets.index(now) if now in sets else 0
            picked = sets[(at + step) % len(sets)]
            card.picture.set_data("pick" if picked else "prev")
            self._picks[key] = picked or self._picks[key]
            card.picks.load(self.screens, self._picks[key] or self._first_pick())
        self._scene_edited(key)

    def couch_scene(self, key: str) -> tuple[Look, tuple[str, str], tuple[tuple[str, Look | None, bool], ...]]:
        """What the Console layout shows of a situation: the map, the result in words and, for a lost pad, its options."""
        card = self.scenes[key]
        mode = self.pad_lost.value()
        # what one would choose apart is not known until it is chosen: no map, the layout draws an empty one
        options = tuple((b.text(), None if k == "own" != mode else b.look if k != "stay" else self.scenes["on"].map.shown(), k == mode)
                        for k, b in self.pad_lost.buttons.items()) if key == "lost" else ()
        return card.property("clook"), card.property("cresult"), options

    @staticmethod
    def idle_minutes() -> float | None:
        """After how long the sender switches off a pad that is not used (0 = never), None while it has not said."""
        minutes = rx_settings.cur.sender.values.get("idle_off_min")
        if minutes is None and (row := S.sender_cfg.get("idle_off_min")) is not None:
            minutes = row.value
        return None if minutes is None else float(minutes)

    def _idle_state(self) -> None:
        """Why a pad disconnects by itself."""
        minutes = self.idle_minutes()
        if minutes is None:
            text = _("Pad może wyłączyć się sam, gdy go nie używasz.")
        elif minutes > 0:
            text = _("Pad wyłącza się sam po {n} min bez ruchu.").format(n=f"{minutes:g}")
        else:
            text = _("Nieużywany pad nie wyłącza się sam.")
        self.idle_note.setText(text)

    # ---------- programs ----------
    def _show_apps(self, on: bool) -> None:
        """Open or close the list of programs."""
        self.apps_edit.setVisible(on)
        self.apps_btn.setText(_("Gotowe") if on else _("Edytuj listę"))
        self.apps_edit.parentWidget().update()

    def _app_list(self) -> tuple[str, ...]:
        """The programs in the list."""
        return tuple(dict.fromkeys(x.strip().lower() for x in self.apps.toPlainText().splitlines() if x.strip()))

    def _apps_state(self) -> None:
        """Say how the list works now."""
        n = len(self._app_list())
        self.apps_row.describe(_("Działa na pulpicie, w Steamie i w launcherach z listy (programów: {n}).").format(n=n) if n
                               else _("Lista jest pusta: przełącza się zawsze, także w grze."))

    # ---------- data ----------
    def _load_console(self, cfg: ConsoleConfig) -> None:
        """Fill the page."""
        self.set_button(cfg.toggle_button)
        self.dbl.setValue(cfg.double_click_ms)
        waits = list(WAITS) if cfg.timeout_s in dict(WAITS) else [*WAITS, (cfg.timeout_s, f"{cfg.timeout_s} s")]
        self.timeout.set_items(sorted(waits))
        self.timeout.set_data(cfg.timeout_s)
        self._idle_state()
        self.auto_on.setChecked(cfg.auto_on_master)
        self._min_target = cfg.minimize_target          # kept while minimising is off
        self.minimize.set_data(cfg.minimize_target if cfg.minimize else "")
        self.keyboard.setChecked(cfg.keyboard)
        res = (cfg.tv_width, cfg.tv_height) if cfg.tv_width and cfg.tv_height else (0, 0)
        extra = () if res in TV_RESOLUTIONS else (res,)     # typed by hand in console.json - stays on the list
        self.tv_res.set_items(res_items((*TV_RESOLUTIONS, *extra)))
        self.tv_res.set_data("{}x{}".format(*res))
        self.tv_scale.set_data(cfg.tv_scale)
        self.apps.setPlainText("\n".join(cfg.allowed_apps))
        self._apps_state()
        self._show_apps(False)
        self.pick.setEnabled(rx_console.ctl is not None)
        self._play, self._audio_tv = cfg.tv_screen, cfg.audio_tv
        self._picks = {"off": cfg.off_screens, "lost": cfg.lost_screens, "start": cfg.startup_screens}
        self._sounds = {"on": cfg.on_sound, "off": cfg.off_sound, "lost": cfg.lost_sound, "start": cfg.startup_sound}
        for key, picture in (("off", cfg.off_picture), ("lost", cfg.lost_picture), ("start", cfg.startup_mode)):
            self.scenes[key].picture.set_data(picture)
        self.pad_lost.set(cfg.pad_lost)
        self._load_screens_now()
        self.refresh_async()

    def collect(self) -> ConsoleConfig:
        """The ConsoleConfig described by the page."""
        picks = self._picks
        return ConsoleConfig(toggle_button=self.toggle_button, double_click_ms=self.dbl.value(), audio_tv=self._audio_tv,
                             pad_lost=self.pad_lost.value(), timeout_s=self.timeout.currentData(), tv_screen=self._play,
                             on_sound=self._sounds["on"], off_picture=self.scenes["off"].picture.value(), off_screens=picks["off"],
                             off_sound=self._sounds["off"], lost_picture=self.scenes["lost"].picture.value(), lost_screens=picks["lost"],
                             lost_sound=self._sounds["lost"], startup_mode=self.scenes["start"].picture.value(),
                             startup_screens=picks["start"], startup_sound=self._sounds["start"],
                             **dict(zip(("tv_width", "tv_height"), map(int, self.tv_res.currentData().split("x")), strict=True)),
                             tv_scale=self.tv_scale.currentData(), auto_on_master=self.auto_on.isChecked(),
                             minimize=bool(self.minimize.currentData()),
                             minimize_target=self.minimize.currentData() or self._min_target,
                             keyboard=self.keyboard.isChecked(), allowed_apps=self._app_list())

    # ---------- sound outputs ----------
    def refresh(self) -> None:
        """Read the active sound outputs now."""
        self._audio_gen += 1                # a listing still running in the background is now stale
        self._audio_timer.stop()
        self._show_outputs(*self._list_outputs())

    @staticmethod
    def _list_outputs() -> tuple[list[tuple[str, str]], Exception | None]:
        """The outputs as (stored, label), or the error."""
        try:
            return rx_audio.choices(rx_audio.list_outputs()), None
        except Exception as e:      # noqa: BLE001 - any audio backend failure is shown, not fatal
            return [], e

    def refresh_async(self) -> None:
        """refresh() without blocking the window.

        The thread only fills a queue that a timer of this window empties. It must not emit a signal of the window: the window
        may be deleted in the middle of the emit, and what that raises varies.
        """
        self._audio_gen += 1
        gen, results = self._audio_gen, self._audio_results
        threading.Thread(target=lambda: results.put((gen, *self._list_outputs())), name="audio outputs", daemon=True).start()
        self._audio_timer.start()

    def _poll_outputs(self) -> None:
        """Take what the listing threads left; the timer runs until the newest listing is in."""
        while not self._audio_results.empty():          # only this thread takes, so get() cannot block
            gen, outputs, err = self._audio_results.get()
            if gen == self._audio_gen:
                self._audio_timer.stop()
                self._show_outputs(outputs, err)

    def _show_outputs(self, outputs: list[tuple[str, str]], err: Exception | None) -> None:
        """Fill the sound lists (or show the error); a chosen output that is absent stays."""
        if err is None:
            self._outputs = outputs
            if self._audio_err:                # a listing that finishes late must not wipe an unrelated message (a save error)
                self._status("")
        else:
            self._status(_("Nie można odczytać urządzeń audio: {err} (pip install pycaw)").format(err=repr(err)), "bad")
        self._audio_err = err is not None
        self._fill_sounds()

    # ---------- pad button ----------
    def set_button(self, name: str) -> None:
        """Show the chosen mode button and leave the capture state."""
        self.toggle_button = name
        other = self.pick.buttons[""]
        if name in PICKED_BUTTONS:
            other.label(_("Inny: wybierz na padzie"))
            self.pick.set_data(name)
        else:
            other.label(_("Inny: {key}").format(key=f"[{'PS' if name == 'ps' else name}]" if name == "ps" or name in KEYS else name))
            self.pick.set_data("")

    def _button_picked(self, name: object) -> None:
        """A tile was chosen: a button, or "another one" (then the next press on the pad is it)."""
        if name:
            self._stop_capture()
            self.set_button(str(name))
        else:
            self._toggle_capture()

    def _toggle_capture(self) -> None:
        """Start waiting for a pad button press (with a timeout), or cancel the wait."""
        if self._cap_timer.isActive() or rx_console.ctl is None:
            self._stop_capture()
            return
        rx_console.ctl.arm_capture(self.captured.emit)       # called from the network thread; emit is safe between threads
        self._cap_timer.start()
        self.pick.buttons[""].label(_("Naciśnij przycisk na padzie…"))

    def _stop_capture(self) -> None:
        """Stop waiting for a pad button and show the button in use."""
        self._cap_timer.stop()
        if rx_console.ctl:
            rx_console.ctl.cancel_capture()
        self.set_button(self.toggle_button)

    def _on_captured(self, name: str) -> None:
        """A pad button arrived from the network thread: take it (only while still waiting)."""
        if self._cap_timer.isActive():                       # a late signal after cancelling changes nothing
            self._cap_timer.stop()
            self.set_button(name)
            self.setProperty("cdirty", True)                 # the Console layout warns about unsaved changes (rx_qt_cdlg)

    # ---------- trying it ----------
    def _test(self) -> None:
        """Switch the console mode on for a few seconds with the values in the window."""
        if rx_console.ctl is None:
            self._status(_("Tryb konsoli nie działa w tym uruchomieniu."), "bad")
            return
        rx_console.ctl.test(self.collect())
        name = next((s.name for s in self.screens if s.id == self._played()), _("Drugi ekran Windows"))
        self.test_btn.setText(_("Trwa test: {name}…").format(name=name))
        self.test_btn.setEnabled(False)
        self._test_timer.start()

    def _test_over(self) -> None:
        """The test ended by itself."""
        self.test_btn.setText(_("Wypróbuj na {s} s").format(s=f"{rx_console.TEST_S:.0f}"))
        self.test_btn.setEnabled(True)

