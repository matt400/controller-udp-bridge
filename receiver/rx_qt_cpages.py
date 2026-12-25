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
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, Final

import rx_bt
import rx_buttons as B
import rx_console
import rx_diag
import rx_qt_diag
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
from proto import BT_ADAPTER, BT_ADAPTER_USE, BT_LIST, BTA_AUTO, BTR_NONE, BTR_OK, BTR_RUNNING, BTS_OFF, BTS_OK
from rx_i18n import _
from rx_qt_bt import ACTION, ADAPTER_MODES, ADAPTER_TIPS, CTRL_KIND
from rx_qt_home import tile_data

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

    from rx_qt import MainWindow

TABS: Final = ("pad", "pads", "settings", "diag", "bt", "keys", "log", "system")
LOG_ROWS: Final = 200                      # how many log lines the Log tab lists (the newest first)
SETTINGS_PAGES: Final = ("Tryb konsoli", "Mysz", "Master", "Lightbar", "Haptyka i głośnik", "Wake-on-LAN", "Pady", "Nadajnik",
                         "Ogólne", "Okno", "Kopie", "Bezpieczeństwo")     # the order of the tabs of the settings window


def tab_names() -> tuple[str, ...]:
    """The tab titles, in TABS order (translated at call time, so the language switch is honoured)."""
    return (_("Pad"), _("Pady"), _("Ustawienia"), _("Diagnostyka"), "Bluetooth", _("Skróty"), _("Dziennik"), "System")


def glyphs(kind: str) -> dict[str, str]:
    """The names of the buttons the hints use, as printed on the pad of this drawing kind (A / B on Xbox, ✕ / ○ on PlayStation)."""
    names = art.MODELS[kind].names
    return {k: names.get(k, k.upper()) for k in ("cross", "circle", "square", "triangle", "l1", "r1", "l2", "r2", "options")}


def _selected_glyphs(win: MainWindow) -> dict[str, str]:
    """``glyphs`` of the selected pad."""
    return glyphs(tile_data(win.ed.slot, time.monotonic(), False).kind)


@dataclass(slots=True)
class Row:
    """One row of the column: info (text only), title (a heading), button, toggle, value, pick (a value + button) or text.

    A text row is a text box of the settings: its text in a chip, cross types into it.
    """

    kind: str
    text: str
    value: str = ""                  # value: the text between ‹ ›
    on: bool = False                 # toggle: the state
    desc: str = ""                   # the description shown under the list while the row is selected
    act: Callable[[], object] | None = None
    adj: Callable[[int], object] | None = None   # value: -1 / +1
    confirm: str = ""                # button: the text of the second press ("Quit?"), empty = acts at once
    tone: str = ""                   # info: "", "ok", "warn", "bad"; chart: the line's colour
    plot: tuple[float | None, ...] = ()          # chart: the samples (gaps = None)
    scale: tuple[float, bool, tuple[float, float] | None] = (1.0, True, None)   # chart: floor span, zero based, fixed range
    keys: tuple[str, ...] = ()       # keys: the tokens of a shortcut (pad buttons by their ``rx_buttons`` name, "+", timings)
    big: str = ""                    # info heading a metric card: the current value, large and in the tone's colour
    head: str = ""                   # button that is a device: its name (``text`` stays the whole line, ``value`` the action)
    chip: str = ""                   # device: its state ("connected"), coloured by ``tone``
    meta: str = ""                   # device: the second line (address, signal)
    bars: int = -1                   # device: signal bars 0-4, -1 = none
    glyphs: tuple[tuple[str, str], ...] = ()     # value: coloured symbols (symbol, colour) drawn in the chip instead of the text
    key: str = ""                    # what the row is about when its text changes or repeats (a device's address)
    near: tuple[str, ...] = ()       # the rows (by ``ident``) that take the selection when this one is gone, the first that is there
    field: QWidget | None = None     # text: the settings window's text box the row edits (not part of sig: the value is)

    def focusable(self) -> bool:
        """Info lines, shortcuts, headings and charts are skipped by the selection."""
        return self.kind not in ("info", "title", "chart", "gap", "keys")

    def ident(self) -> str:
        """What stays the same about the row from one refresh to the next (the shell keeps the selection by it)."""
        return self.key or self.text

    def sig(self) -> tuple[object, ...]:
        """What a repaint depends on (the shell compares it to skip an unchanged refresh)."""
        return (self.kind, self.text, self.value, self.on, self.tone, hash(self.plot), self.keys, self.big, self.head, self.chip,
                self.meta, self.bars, self.glyphs, self.desc, self.act is None, self.adj is None)


@dataclass(slots=True)
class Cat:
    """One category of the left list: its title and either rows (shown on the right) or an action (run when it is chosen)."""

    name: str
    rows: Callable[[], list[Row]] | None = None
    act: Callable[[], object] | None = None
    browse: bool = False             # the rows are all info lines: up / down scroll through them
    grid: bool = False               # the right side is the pad overview instead of rows
    slot: int | None = None          # a category that belongs to a pad slot (choosing it selects that pad)

    @property
    def key(self) -> str | None:
        """What the shell remembers a category by: its name, None for a pad's (that one follows the selected pad)."""
        return self.name if self.slot is None else None


def _shown(win: MainWindow) -> list[int]:
    """The slots listed in the pad strip right now."""
    return list(win.strip.shown)


def _pad_rows(win: MainWindow, slot: int) -> list[Row]:
    """The rows of one pad: what the pad card of the PC layout shows and does."""
    now = time.monotonic()
    d = tile_data(slot, now, True)
    card = win.cards[slot]
    g = glyphs(d.kind)
    rows = [Row("info", f"{rx_events.pad_name(slot)}  ·  {d.title}", tone="" if d.online else "warn")]
    if d.online:
        batt = f"{d.pct} %" if d.pct is not None else "?"
        rows.append(Row("info", _("Bateria {b}  ·  opóźnienie pad → gra {ms}").format(b=batt, ms=d.ms or "?"),
                        tone="warn" if d.low else "ok"))
    else:
        rows.append(Row("info", _("Pad nie jest połączony"), tone="warn"))
    if slot == win.ed.slot:
        rows.append(Row("info", _("Profil: {p}").format(p=rx_editor.profile_name(win.ed.key))))
        rows.append(Row("value", _("Gra widzi pada jako"), value=_(rx_editor.QUICK_VPAD_NAMES[win.ed.quick_vpad()]),
                        glyphs=rx_editor.QUICK_GLYPHS.get(win.ed.quick_vpad(), ()), adj=win.cycle_vpad,
                        desc=_("Dla tego profilu: taki pad, jaki trzymasz, PlayStation albo Xbox 360 (gry, które "
                               "nie znają PlayStation). Zapisuje się od razu. Skrót: PS + ↑ / ↓.")))
    master = rx_master.is_master(slot)
    rows.append(Row("toggle", _("Pad master"), on=master, desc=_("Ten pad może wszystko; pozostałe tylko to, na co mu pozwolisz."),
                    act=card.toggle_master if master or d.online or d.waiting else None))      # as the crown on the pad card
    if d.online:
        near = (_("Gra widzi pada jako"),)     # the pad goes away: not the row at that index, which would be the master switch
        rows.append(Row("button", _("Test wibracji"), near=near, desc=_("Krótka wibracja i mignięcie lightbara."), act=card.test_rumble))
        rows.append(Row("button", _("Zmierz dryf gałek"), act=lambda: win.cshell.calibrate("drift", slot), near=near,
                        desc=_("Puść obie gałki: receiver zmierzy ich dryf i ustawi strefę martwą. {circle} przerywa.").format(
                            circle=g["circle"])))
        if any(P.drift(slot).values()):
            rows.append(Row("button", _("Usuń korekcję dryfu"), act=partial(_clear_drift, win, slot),
                            near=(_("Zmierz dryf gałek"), *near),     # not the row after it: a gyro calibration cannot be taken back
                            desc=_("Wraca do ustawień profilu, bez korekty zmierzonej dla tego pada.")))
        rows.append(Row("button", _("Skalibruj żyroskop"), act=lambda: win.cshell.calibrate("gyro", slot), near=near,
                        desc=_("Połóż pad nieruchomo: nadajnik zmierzy i zapisze offset żyroskopu. {circle} przerywa.").format(
                            circle=g["circle"])))
        rows.append(Row("button", _("Wyłącz pad"), confirm=_sure(g), near=near, act=lambda: P.power_off(slot)))
    return rows


def _clear_drift(win: MainWindow, slot: int) -> None:
    """Remove the drift correction of a pad; the footer says so (its row is gone), or why the save failed.

    After a failed save the correction stays, and its row with it, for another try.
    """
    old = dict(P.drift(slot))
    ok, msg = P.set_drift(slot, {"left": 0, "right": 0})
    if not ok:
        P.set_drift(slot, old)
    win.note("✓ " + _("Korekcja dryfu usunięta") if ok else msg, "ok" if ok else "bad")


def _sure(g: dict[str, str]) -> str:
    """The text of a button that waits for its second press."""
    return _("Na pewno? Naciśnij {cross} jeszcze raz").format(cross=g["cross"])


def _update_row(win: MainWindow) -> Row:
    """The Update button; while the update runs it shows the progress ("Updating… 40%") and cannot be pressed twice.

    It stays a button (without an action): as a line of text it would pass the selection on to "Back to PC mode".
    """
    desc = _("Pobiera nową wersję z GitHuba dla receivera i nadajnika; oba uruchamiają się od nowa.")
    if win.update_ring.running():
        return Row("button", f"{_('Aktualizuję…')} {getattr(win, '_upd_pct', 0)}%", desc=desc, key="update")
    return Row("button", _("Aktualizuj"), confirm=_sure(_selected_glyphs(win)), act=win.start_update, desc=desc, key="update")


def _system_rows(win: MainWindow) -> list[Row]:
    """The system actions: the layout switch first, then what the icon rail's bottom group does."""
    tv: list[Row] = []
    g = _selected_glyphs(win)
    sure = _sure(g)
    if rx_console.is_on():
        tv.append(Row("button", _("Wyłącz tryb konsoli (TV)"), act=lambda: rx_console.switch_off(_("z okna")),
                      near=("update",),      # gone once pressed: a second press must not run the next row, which leaves this layout
                      desc=_("Wraca do ekranu i dźwięku komputera; ten sam efekt co dwuklik przycisku trybu na padzie.")))
    return [
        *tv,
        Row("button", _("Wróć do trybu PC"),
            desc=_("Przełącza okno na układ myszy. Skrót: PS + {options} przez 1,5 s.").format(options=g["options"]),
            act=lambda: win.set_ui_mode("pc")),
        Row("button", _("Pełny ekran (F11)"), act=win.toggle_fullscreen),
        _update_row(win),
        Row("button", "Restart", confirm=sure, act=win.restart,
            desc=_("Uruchamia receiver od nowa; pady na chwilę znikną.")),
        Row("button", _("Zakończ"), confirm=sure, act=win.quit,
            desc=_("Zatrzymuje receiver; wirtualne pady znikają.")),
    ]


def key_name(token: str) -> str:
    """One shortcut token as shown on a key: a pad button by its name (without the glyph in brackets), the rest as it is."""
    if token == "ps":
        return "PS"
    return _(B.LABELS[token]).split(" (")[0] if token in B.LABELS else token


def _shortcut_rows(group: rx_shortcuts.Group) -> list[Row]:
    """One group of the shortcut list: a line per shortcut and the group's note."""
    rows = [Row("keys", s.text, keys=s.keys, value=_("tylko master") if rx_shortcuts.master_only(s.feature) else "")
            for s in group.items]
    if group.note:
        rows.append(Row("info", group.note, tone="warn"))
    return rows


def _log_rows(level: str) -> list[Row]:
    """The newest log entries at or above ``level``, newest first."""
    events = [e for e in rx_events.since(0) if rx_events.visible(e, level)][-LOG_ROWS:]
    return [Row("info", rx_events.fmt(e), tone={"warn": "warn", "error": "bad"}.get(e.level, "")) for e in reversed(events)]


CHART_STEPS: Final = 2                     # a chart row covers this many list steps (the row itself + one "gap" row under it)


def _metric(title: str, series: rx_diag.Series, unit: str, level: str, floor: float,
            zero: bool = True, fixed: tuple[float, float] | None = None, digits: int | None = None) -> list[Row]:
    """A number with its last minute: a line with the current value, the statistics line and the chart under it."""
    tone = {"": "", "ok": "ok"}.get(level, level)
    head = Row("info", title, tone=tone, value=rx_qt_diag.stats_text(series, digits), big=rx_qt_diag.number(series.last(), unit, digits))
    rows = [head, Row("chart", "", tone=tone, plot=tuple(series.values), scale=(floor, zero, fixed))]
    return rows + [Row("gap", "")] * (CHART_STEPS - 1)


def _diag_net() -> list[Row]:
    """The sender link of the Diagnostics tab: round trip, jitter, loss and packet rate, each with the chart of the last minute."""
    n = rx_diag.net
    rtt, jit, loss = n.rtt.last(), n.jitter.last(), n.loss.last()
    rows = [Row("info", _("Nadajnik online") if S.sender_online(time.monotonic()) else _("Nadajnik offline"),
                tone="ok" if S.sender_online(time.monotonic()) else "bad")]
    rows += _metric(_("Opóźnienie sieci (ping)"), n.rtt, "ms", rx_diag.rtt_level(rtt), 4.0)
    rows += _metric(_("Jitter"), n.jitter, "ms", rx_diag.jitter_level(jit), 2.0)
    rows += _metric(_("Utracone pakiety"), n.loss, "%", rx_diag.loss_level(loss), 1.0, digits=1)
    rows.append(Row("info", _("utracone {lost} · spóźnione {late} · zdublowane {dup}").format(lost=n.lost, late=n.late, dup=n.dup)))
    rows += _metric(_("Pakiety stanu"), n.pps, "/ s", "", 100.0, digits=0)
    return rows


def _diag_pad(slot: int) -> list[Row]:
    """One pad's link: how long it has been connected, report rate, signal and link quality with their charts."""
    d = rx_diag.pads[slot] if slot < len(rx_diag.pads) else None
    if d is None:
        return []
    now = time.monotonic()
    since = S.connected_at[slot]
    parts = [_("połączony od {t}").format(t=rx_qt_diag.age_text(now - since))] if since is not None else []
    if d.connects > 1:
        parts.append(_("ponowne połączenia: {n}").format(n=d.connects - 1))
    rows = [Row("info", "  ·  ".join(parts))] if parts else []
    rows += _metric(_("Raport pada (Bluetooth)"), d.hz, "Hz", "", 50.0, digits=0)
    rows += _metric(_("Sygnał Bluetooth (RSSI)"), d.rssi, "dBm", rx_diag.rssi_level(d.rssi.last()), 6.0, zero=False, digits=0)
    rows += _metric(_("Jakość łącza Bluetooth"), d.quality, "%", rx_diag.quality_level(d.quality.last()), 100.0,
                    fixed=(0.0, 100.0), digits=0)
    return rows


def _dialog_rows(win: MainWindow, index: int) -> list[Row]:
    """The rows of one page of the settings window (see ``rx_qt_cdlg``; imported here because that module builds ``Row``s)."""
    import rx_qt_cdlg
    return rx_qt_cdlg.rows(win, index)


def _cycle(options: tuple[str, ...], cur: str, step: int) -> str:
    """The option ``step`` places after ``cur`` (wraps around)."""
    return options[(options.index(cur) + step) % len(options)] if cur in options else options[0]


def _set_ui(win: MainWindow, **kw: Any) -> None:
    """Change window preferences and persist them (same path as the settings window)."""
    ok, msg = rx_settings.update(C.SETTINGS_PATH, ui=replace(rx_settings.cur.ui, **kw))
    if not ok:
        win.note(msg, "bad")
        return
    import rx_qt_cdlg
    rx_qt_cdlg.sync_ui(win)


def _ui_row(win: MainWindow, label: str, key: str, options: tuple[str, ...], names: dict[str, str], desc: str = "") -> Row:
    """A ``‹ value ›`` row over one choice of the window preferences."""
    cur = str(getattr(rx_settings.cur.ui, key))
    return Row("value", label, value=names.get(cur, cur), desc=desc,
               adj=lambda step: _set_ui(win, **{key: _cycle(options, cur, step)}))


def _window_rows(win: MainWindow) -> list[Row]:
    """The window preferences as big rows: the layout the console mode picks, the pad strip, the language."""
    ui = rx_settings.cur.ui
    views = {"console": _("Console (duże elementy, sterowanie padem)"), "pc": _("PC (mysz)"), "keep": _("Bez zmiany układu")}
    rows = [_ui_row(win, _("Przy włączeniu trybu konsoli"), "console_view", rx_settings.CONSOLE_VIEWS, views),
            _ui_row(win, _("Pasek padów"), "pads_mode", rx_settings.PADS_MODES,
                    {"dynamic": _("połączone i znane"), "fixed": _("stała liczba")}),
            _ui_row(win, _("Język"), "lang", ("pl", "en"), {"pl": "Polski", "en": "English"},
                    desc=_("Zmiana działa po ponownym uruchomieniu receivera."))]
    if ui.pads_mode == "fixed":
        lo, hi = rx_settings.PADS_COUNT
        rows.insert(2, Row("value", _("Liczba padów"), value=str(ui.pads_count),
                           adj=lambda step: _set_ui(win, pads_count=min(hi, max(lo, ui.pads_count + step)))))
    return rows


_BT_TONE: Final = {"ok": "ok", "scan": "ok", "warn": "warn", "bad": "bad"}      # the Bluetooth icon's level -> the info line's tone


def _bt_guard(fn: Callable[[], object], busy: bool) -> Callable[[], object] | None:
    """The action of a Bluetooth row; none while another operation runs (the sender takes one at a time)."""
    return None if busy else fn


def _bt_device_rows(d: rx_bt.Device, now: float, busy: bool, g: dict[str, str]) -> list[Row]:
    """A device: Pair / Connect / Disconnect by its state, and Forget for a paired one that is not connected.

    When a device leaves the list, the selection goes to the scan switch: the next row would be another pad's Disconnect.
    """
    op = rx_bt.busy_op(d.mac, now)
    wait = busy and op is None
    state = _("połączony") if d.connected else _("sparowany") if d.paired else _("nowy")
    where = d.mac + (f"  ·  {d.rssi} dBm" if d.rssi is not None else "")
    if d.connected:
        act, hint = partial(rx_bt.disconnect, d.mac), _("{cross} rozłącza to urządzenie.").format(cross=g["cross"])
    elif d.paired:
        act, hint = partial(rx_bt.connect, d.mac), ""
    else:
        act, hint = partial(rx_bt.pair, d.mac), _("{cross} paruje i łączy; włącz najpierw tryb parowania na padzie.").format(
            cross=g["cross"])
    text = f"{d.name}  ·  {_(rx_bt.OP_TEXT.get(op, 'Operacja'))}…" if op is not None else f"{d.name}  ·  {state}"
    kind = "disconnect" if d.connected else "connect" if d.paired else "pair"
    rows = [Row("button", text, act=None if op is not None else _bt_guard(act, wait), desc=where + ("  ·  " + hint if hint else ""),
                head=d.name, chip=state, tone="ok" if d.connected else "" if d.paired else "warn", meta=where, bars=d.bars(),
                value=_(rx_bt.OP_TEXT.get(op, "Operacja")) + "…" if op is not None else _(ACTION[kind]), key=d.mac, near=("scan",))]
    if d.paired and not d.connected:
        rows.append(Row("button", f"{_('Zapomnij')}  ·  {d.name}", act=_bt_guard(partial(rx_bt.remove, d.mac), busy or wait),
                        confirm=_("Zapomnieć?"), key=f"forget {d.mac}", near=(d.mac, "scan"),
                        desc=_("Usuwa parowanie z nadajnika (np. pad sparowany potem z konsolą trzeba sparować od nowa)")))
    return rows


def _bt_result(st: rx_bt.Status) -> list[Row]:
    """The result of the last operation (or the one that runs) as an info line; none for a plain listing."""
    if st.op == BT_LIST or st.result == BTR_NONE:
        return []
    return [Row("info", rx_bt.result_text(st.op, st.result, st.mac),
                tone="ok" if st.result == BTR_OK else "" if st.result == BTR_RUNNING else "warn")]


def _bt_rows(kind: str = art.DUALSENSE) -> list[Row]:
    """Bluetooth of the sender, as in the window's side panel.

    The state, the result of the last operation, the adapter power, the scan switch and the devices.
    """
    now = time.monotonic()
    level, text = rx_bt.indicator(now)
    rows = [Row("info", text, tone=_BT_TONE.get(level, ""))]
    st = rx_bt.status
    if st is None or not rx_bt.supported(now):
        return rows
    rows += _bt_result(st)
    busy = rx_bt.any_busy(now)
    if st.state == BTS_OFF:
        rows.append(Row("button", _("Włącz Bluetooth"), act=_bt_guard(partial(rx_bt.power, True), busy)))
    if st.state not in (BTS_OK, BTS_OFF):
        return rows
    scanning = st.scanning
    rows.append(Row("toggle", _("Szukaj nowych padów"), on=scanning, act=_bt_guard(lambda: rx_bt.scan(not scanning),
                                                                                   busy and not scanning),
                    desc=_("Skanowanie na chwilę odbiera radio podłączonym padom (skoki opóźnienia)."), key="scan"))
    if st.state != BTS_OK:
        return rows
    for d in rx_bt.devices:
        rows += _bt_device_rows(d, now, busy, glyphs(kind))
    if not rx_bt.devices:
        rows.append(Row("info", _("Brak urządzeń - uruchom skanowanie i włącz tryb parowania na padzie.")))
    return rows


def _bt_adapter_rows(kind: str = art.DUALSENSE) -> list[Row]:
    """The sender's Bluetooth controllers: the result of the last change, the choice mode (Auto / Selected / Manual) and the controllers."""
    now = time.monotonic()
    st = rx_bt.status
    if st is None or not rx_bt.supported(now) or st.mode == 0:
        return [Row("info", _("Wybór kontrolera Bluetooth jest niedostępny (brak danych z nadajnika albo starsza wersja)"),
                    tone="warn")]
    busy = rx_bt.any_busy(now)
    modes = [m for m, _name in ADAPTER_MODES]

    def step(by: int) -> None:
        if not busy and st.mode in modes:
            rx_bt.choose_mode(modes[(modes.index(st.mode) + by) % len(modes)])

    names = dict(ADAPTER_MODES)
    rows = _bt_result(st) if st.op in (BT_ADAPTER, BT_ADAPTER_USE) else []       # the other operations belong to the devices
    rows += [Row("value", _("Tryb kontrolera"), value=_(names.get(st.mode, "Auto")), adj=step,
                 desc=_(ADAPTER_TIPS[st.mode]) if st.mode in ADAPTER_TIPS else "")]
    for c in rx_bt.controllers:
        place = "fixed" if c.fixed else "usb" if c.usb else "builtin"
        state = _("używany") if c.active else _("wyłączony") if c.blocked else _("włączony")
        pin = "  ·  " + _("wybrany") if c.picked else ""
        rows.append(Row("button", f"{c.name}  ·  {_(CTRL_KIND[place])}  ·  hci{c.index}  ·  {state}{pin}",
                        act=None if c.active else _bt_guard(partial(rx_bt.use_controller, c.index), busy),
                        desc="" if c.active else _("{cross} przełącza nadajnik na ten kontroler.").format(
                            cross=glyphs(kind)["cross"]), key=f"controller {c.index}"))
    if len(rx_bt.controllers) > 1:
        rows.append(Row("info", _("Po zmianie kontrolera sparuj pady ponownie (każdy ma własny adres)"), tone="warn"))
    elif st.mode == BTA_AUTO and not st.has_usb:
        rows.append(Row("info", _("Dongle Bluetooth USB zwykle zmniejsza opóźnienie padów")))
    return rows


def categories(win: MainWindow, tab: str) -> list[Cat]:
    """The categories of a tab, in the order of the left list."""
    if tab == "pad":          # choosing this tab by hand opens the pad view at once (``ConsoleShell.goto_tab``); this is the fallback
        return [Cat(_("Przyciski"), act=lambda: win.cshell.open_home("remap"))]
    if tab == "pads":
        cats = [Cat(_("Wszystkie pady"), grid=True)]
        cats += [Cat(rx_events.pad_name(i), rows=partial(_pad_rows, win, i), slot=i) for i in _shown(win)]
        cats.append(Cat(_("Test wejść"), act=lambda: win.cshell.open_home("test")))
        return cats
    if tab == "settings":
        return [Cat(_("Widok i okno"), rows=partial(_window_rows, win))] + [
            Cat(_(name), rows=partial(_dialog_rows, win, i)) for i, name in enumerate(SETTINGS_PAGES)]
    if tab == "diag":
        return [Cat(_("Sieć"), rows=_diag_net, browse=True)] + [
            Cat(rx_events.pad_name(i), rows=partial(_diag_pad, i), browse=True, slot=i) for i in _shown(win)]
    if tab == "bt":
        def kind() -> str:
            return tile_data(win.ed.slot, time.monotonic(), False).kind
        return [Cat(_("Urządzenia"), rows=lambda: _bt_rows(kind())), Cat(_("Kontroler"), rows=lambda: _bt_adapter_rows(kind()))]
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
