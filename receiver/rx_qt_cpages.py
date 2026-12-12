"""Receiver window: what the pages of the Console layout show - rows and categories built from the receiver's own data. No widgets.

``Row`` is one line of the single column of big rows (an info line, a button, a switch, a ``‹ value ›`` pick); ``Cat`` is one entry of
the category list on the left. ``categories(win, tab)`` lists the categories of a tab, ``Cat.rows()`` builds the rows of one
(called again on every 400 ms refresh while it is on screen; the shell repaints only when the rows changed).
Actions go through the window's own methods and the same models as the PC layout (``rx_master``, ``rx_bt``, ``rx_shortcuts``,
``rx_events``, ``rx_diag``), so nothing here keeps state of its own.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from functools import partial
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Final

import rx_bt
import rx_buttons as B
import rx_console
import rx_diag
import rx_editor
import rx_events
import rx_master
import rx_profiles as P
import rx_qt_padart as art
import rx_settings
import rx_shortcuts
import rx_state as S
import rx_status as ST
from rx_config import C
from rx_i18n import _
from rx_qt_home import tile_data

if TYPE_CHECKING:
    from rx_qt import MainWindow

TABS: Final = ("pad", "settings", "diag", "bt", "keys", "log", "system")
LOG_ROWS: Final = 200                      # how many log lines the Log tab lists (the newest first)
SETTINGS_PAGES: Final = ("Tryb konsoli", "Mysz", "Master", "Lightbar", "Haptyka i głośnik", "Wake-on-LAN", "Pady", "Nadajnik",
                         "Ogólne", "Okno", "Kopie", "Bezpieczeństwo")     # the order of the tabs of the settings window


def tab_names() -> tuple[str, ...]:
    """The tab titles, in TABS order (translated at call time, so the language switch is honoured)."""
    return (_("Pad"), _("Ustawienia"), _("Diagnostyka"), "Bluetooth", _("Skróty"), _("Dziennik"), "System")


@dataclass(slots=True)
class Row:
    """One row of the column: kind info (text only), title (a group heading), button, toggle or value."""

    kind: str
    text: str
    value: str = ""                  # value: the text between ‹ ›
    on: bool = False                 # toggle: the state
    desc: str = ""                   # the description shown under the list while the row is selected
    act: Callable[[], object] | None = None
    adj: Callable[[int], None] | None = None     # value: -1 / +1
    confirm: str = ""                # button: the text of the second press ("Quit?"), empty = acts at once
    tone: str = ""                   # info: "", "ok", "warn", "bad"

    def focusable(self) -> bool:
        """Info lines and headings are skipped by the selection."""
        return self.kind not in ("info", "title")

    def sig(self) -> tuple[str, str, str, bool, str]:
        """What a repaint depends on (the shell compares it to skip an unchanged refresh)."""
        return self.kind, self.text, self.value, self.on, self.tone


@dataclass(slots=True)
class Cat:
    """One category of the left list: its title and either rows (shown on the right) or an action (run when it is chosen)."""

    name: str
    rows: Callable[[], list[Row]] | None = None
    act: Callable[[], object] | None = None
    browse: bool = False             # the rows are all info lines: up / down scroll through them
    grid: bool = False               # the right side is the pad overview instead of rows
    reset: Callable[[], None] | None = None      # the square button
    slot: int | None = None          # a category that belongs to a pad slot (choosing it selects that pad)
    extra: list[str] = field(default_factory=list)


def _shown(win: MainWindow) -> list[int]:
    """The slots listed in the pad strip right now."""
    return list(win.strip.shown)


def _pad_rows(win: MainWindow, slot: int) -> list[Row]:
    """The rows of one pad: what the pad card of the PC layout shows and does."""
    now = time.monotonic()
    d = tile_data(slot, now, True)
    card = win.cards[slot]
    rows = [Row("info", f"{rx_events.pad_name(slot)}  ·  {d.title}", tone="" if d.online else "warn")]
    if d.online:
        batt = f"{d.pct} %" if d.pct is not None else "?"
        rows.append(Row("info", _("Bateria {b}  ·  opóźnienie pad → gra {ms}").format(b=batt, ms=d.ms or "?"),
                        tone="warn" if d.low else "ok"))
    else:
        rows.append(Row("info", _("Pad nie jest połączony"), tone="warn"))
    if slot == win.ed.slot:
        rows.append(Row("info", _("Profil: {p}").format(p=rx_editor.profile_name(win.ed.key))))
    master = rx_master.is_master(slot)
    rows.append(Row("toggle", _("Pad master"), on=master, desc=_("Ten pad może wszystko; pozostałe tylko to, na co mu pozwolisz."),
                    act=card.toggle_master))
    if d.online:
        rows.append(Row("button", _("Test wibracji"), desc=_("Krótka wibracja i mignięcie lightbara."), act=card.test_rumble))
        rows.append(Row("button", _("Zmierz dryf gałek"), act=lambda: win.cshell.calibrate("drift", slot),
                        desc=_("Puść obie gałki: receiver zmierzy ich dryf i ustawi strefę martwą. ○ przerywa.")))
        if any(P.drift(slot).values()):
            rows.append(Row("button", _("Usuń korekcję dryfu"), act=lambda: P.set_drift(slot, {"left": 0, "right": 0}),
                            desc=_("Wraca do ustawień profilu, bez korekty zmierzonej dla tego pada.")))
        rows.append(Row("button", _("Skalibruj żyroskop"), act=lambda: win.cshell.calibrate("gyro", slot),
                        desc=_("Połóż pad nieruchomo: nadajnik zmierzy i zapisze offset żyroskopu. ○ przerywa.")))
        rows.append(Row("button", _("Wyłącz pad"), confirm=_("Na pewno? Naciśnij ✕ jeszcze raz"),
                        act=lambda: P.power_off(slot)))
    return rows


def _update_row(win: MainWindow) -> Row:
    """The Update button; while the update runs it is a progress line ("Updating… 40%") that cannot be pressed twice."""
    if win.update_ring.running():
        return Row("info", f"{_('Aktualizuję…')} {getattr(win, '_upd_pct', 0)}%", tone="warn")
    return Row("button", _("Aktualizuj"), confirm=_("Na pewno? Naciśnij ✕ jeszcze raz"), act=win.start_update,
               desc=_("Pobiera nową wersję z GitHuba dla receivera i nadajnika; oba uruchamiają się od nowa."))


def _system_rows(win: MainWindow) -> list[Row]:
    """The system actions: the layout switch first, then what the icon rail's bottom group does."""
    tv: list[Row] = []
    if rx_console.is_on():
        tv.append(Row("button", _("Wyłącz tryb konsoli (TV)"), act=lambda: rx_console.switch_off(_("z okna")),
                      desc=_("Wraca do ekranu i dźwięku komputera; ten sam efekt co dwuklik przycisku trybu na padzie.")))
    return [
        *tv,
        Row("button", _("Wróć do trybu PC"), desc=_("Przełącza okno na układ myszy. Skrót: PS + Options przez 1,5 s."),
            act=lambda: win.set_ui_mode("pc")),
        Row("button", _("Pełny ekran (F11)"), act=win.toggle_fullscreen),
        _update_row(win),
        Row("button", "Restart", confirm=_("Na pewno? Naciśnij ✕ jeszcze raz"), act=win.restart,
            desc=_("Uruchamia receiver od nowa; pady na chwilę znikną.")),
        Row("button", _("Zakończ"), confirm=_("Na pewno? Naciśnij ✕ jeszcze raz"), act=win.quit,
            desc=_("Zatrzymuje receiver; wirtualne pady znikają.")),
    ]


def _key_text(keys: tuple[str, ...]) -> str:
    """A shortcut's key tokens as text: icon names become the button names, the rest stays."""
    return " ".join(_(B.LABELS[k]).split(" (")[0] if k in B.LABELS else k for k in keys)


def _shortcut_rows(group: rx_shortcuts.Group) -> list[Row]:
    """One group of the shortcut list: a line per shortcut and the group's note."""
    rows = [Row("info", f"{_key_text(s.keys)}   —   {s.text}") for s in group.items]
    if group.note:
        rows.append(Row("info", group.note, tone="warn"))
    return rows


def _log_rows(level: str) -> list[Row]:
    """The newest log entries at or above ``level``, newest first."""
    events = [e for e in rx_events.since(0) if rx_events.visible(e, level)][-LOG_ROWS:]
    return [Row("info", rx_events.fmt(e), tone={"warn": "warn", "error": "bad"}.get(e.level, "")) for e in reversed(events)]


def _diag_net() -> list[Row]:
    """The sender link numbers of the Diagnostics tab (text only; the charts stay in the PC layout)."""
    n = rx_diag.net

    def f(v: float | None, unit: str, level: str) -> Row:
        return Row("info", "—" if v is None else f"{v:.1f} {unit}", tone={"": "ok", "ok": "ok"}.get(level, level))

    rtt, jit = rx_diag.rtt_ms(), n.jitter_ms
    loss = n.loss_pct
    rows = [f(rtt, "ms", rx_diag.rtt_level(rtt)), f(jit, "ms", rx_diag.jitter_level(jit)), f(loss, "%", rx_diag.loss_level(loss))]
    for row, name in zip(rows, (_("Opóźnienie sieci (ping)"), _("Jitter"), _("Utracone pakiety")), strict=True):
        row.text = f"{name}:  {row.text}"
    rows.append(Row("info", _("Pakiety stanu: {n:.0f} / s").format(n=n.pps.last() or 0.0)))
    return rows


def _diag_pad(slot: int) -> list[Row]:
    """One pad's link numbers."""
    d = rx_diag.pads[slot] if slot < len(rx_diag.pads) else None
    link = rx_diag.link_of(slot)
    hz, pps = (d.hz.last(), d.pps.last()) if d is not None else (None, None)
    rows = [Row("info", _("Raport pada: {v} Hz").format(v="—" if hz is None else f"{hz:.0f}")),
            Row("info", _("Pakiety do PC: {v} / s").format(v="—" if pps is None else f"{pps:.0f}"))]
    if link is not None and link.rssi is not None:
        rows.append(Row("info", f"RSSI: {link.rssi} dBm", tone=rx_diag.rssi_level(float(link.rssi))))
    if d is not None:
        rows.append(Row("info", _("Połączeń od startu: {n}").format(n=d.connects)))
    return rows


def _dialog_rows(win: MainWindow, index: int) -> list[Row]:
    """The rows of one page of the settings window (see ``rx_qt_cdlg``; imported here because that module builds ``Row``s)."""
    import rx_qt_cdlg
    return rx_qt_cdlg.rows(win, index)


def _cycle(options: tuple[str, ...], cur: str, step: int) -> str:
    """The option ``step`` places after ``cur`` (wraps around)."""
    return options[(options.index(cur) + step) % len(options)] if cur in options else options[0]


def _set_ui(**kw: Any) -> None:
    """Change window preferences and persist them (same path as the settings window)."""
    ok, msg = rx_settings.update(C.SETTINGS_PATH, ui=replace(rx_settings.cur.ui, **kw))
    if not ok:
        print(f"Console settings: {msg}")


def _ui_row(label: str, key: str, options: tuple[str, ...], names: dict[str, str], desc: str = "") -> Row:
    """A ``‹ value ›`` row over one choice of the window preferences."""
    cur = str(getattr(rx_settings.cur.ui, key))
    return Row("value", label, value=names.get(cur, cur), desc=desc,
               adj=lambda step: _set_ui(**{key: _cycle(options, cur, step)}))


def _window_rows() -> list[Row]:
    """The window preferences as big rows: the layout the console mode picks, the pad strip, the language."""
    ui = rx_settings.cur.ui
    rows = [_ui_row(_("Przy włączeniu trybu konsoli"), "console_view", rx_settings.CONSOLE_VIEWS,
                    {"console": _("Console (duże elementy, sterowanie padem)"), "pc": _("PC (mysz)"), "keep": _("Bez zmiany układu")}),
            _ui_row(_("Pasek padów"), "pads_mode", rx_settings.PADS_MODES,
                    {"dynamic": _("tylko połączone"), "fixed": _("stała liczba")}),
            _ui_row(_("Język"), "lang", ("pl", "en"), {"pl": "Polski", "en": "English"},
                    desc=_("Zmiana działa po ponownym uruchomieniu receivera."))]
    if ui.pads_mode == "fixed":
        lo, hi = rx_settings.PADS_COUNT
        rows.insert(2, Row("value", _("Liczba padów"), value=str(ui.pads_count),
                           adj=lambda step: _set_ui(pads_count=min(hi, max(lo, ui.pads_count + step)))))
    return rows


def _bt_rows() -> list[Row]:
    """Bluetooth of the sender: the scan switch and one row per device (Pair / Connect / Disconnect by its state)."""
    if not rx_bt.supported():
        return [Row("info", _("Nadajnik nie odpowiada (Bluetooth niedostępny)"), tone="warn")]
    st = rx_bt.status
    scanning = bool(st is not None and st.scanning)
    rows = [Row("toggle", _("Szukaj nowych padów"), on=scanning, act=lambda: rx_bt.scan(not scanning),
                desc=_("Skanowanie na chwilę odbiera radio podłączonym padom (skoki opóźnienia)."))]
    for d in rx_bt.devices:
        if d.connected:
            rows.append(Row("button", f"{d.name}  ·  {_('połączony')}", act=partial(rx_bt.disconnect, d.mac),
                            desc=_("✕ rozłącza to urządzenie.")))
        elif d.paired:
            rows.append(Row("button", f"{d.name}  ·  {_('sparowany')}", act=partial(rx_bt.connect, d.mac)))
        else:
            rows.append(Row("button", f"{d.name}  ·  {_('nowy')}", act=partial(rx_bt.pair, d.mac),
                            desc=_("✕ paruje i łączy; włącz najpierw tryb parowania na padzie.")))
    return rows


def categories(win: MainWindow, tab: str) -> list[Cat]:
    """The categories of a tab, in the order of the left list."""
    if tab == "pad":
        cats = [Cat(_("Przyciski"), act=lambda: win.cshell.open_home("remap")),
                Cat(_("Test wejść"), act=lambda: win.cshell.open_home("test")),
                Cat(_("Wszystkie pady"), grid=True)]
        cats += [Cat(rx_events.pad_name(i), rows=partial(_pad_rows, win, i), slot=i) for i in _shown(win)]
        return cats
    if tab == "settings":
        return [Cat(_("Widok i okno"), rows=_window_rows)] + [
            Cat(_(name), rows=partial(_dialog_rows, win, i)) for i, name in enumerate(SETTINGS_PAGES)]
    if tab == "diag":
        return [Cat(_("Sieć"), rows=_diag_net, browse=True)] + [
            Cat(rx_events.pad_name(i), rows=partial(_diag_pad, i), browse=True, slot=i) for i in _shown(win)]
    if tab == "bt":
        return [Cat(_("Urządzenia"), rows=_bt_rows)]
    if tab == "keys":
        return [Cat(g.title, rows=partial(_shortcut_rows, g), browse=True) for g in rx_shortcuts.groups()]
    if tab == "log":
        return [Cat(_("Wszystko"), rows=lambda: _log_rows("info"), browse=True),
                Cat(_("Ostrzeżenia i błędy"), rows=lambda: _log_rows("warn"), browse=True),
                Cat(_("Tylko błędy"), rows=lambda: _log_rows("error"), browse=True)]
    return [Cat("Receiver", rows=lambda: _system_rows(win))]


def drawing_title(slot: int) -> str:
    """The name of the drawing kind of a slot ("DualSense", "Xbox Wireless", ...), for the pad header."""
    return art.MODELS[tile_data(slot, time.monotonic(), False).kind].title


def pad_battery(slot: int) -> str:
    """The battery of a slot as text for the header ("84%"), empty when unknown."""
    pct, _flags = S.batt_info[slot]
    return "" if pct > ST.PCT_MAX else f"{pct}%"
