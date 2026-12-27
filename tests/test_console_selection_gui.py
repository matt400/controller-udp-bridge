"""Window: the Console layout keeps the selection on the same thing - a Bluetooth device, a pad's category - when rows shift, L2 / R2
switch the pad or the mouse hovers; the text around the controls can be reached; unsaved settings are asked about each time."""
import os, sys, time
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_audio, rx_bt, rx_console, rx_diag, rx_known, rx_padcal, rx_pairing, rx_profiles, rx_qt, rx_qt_cpages as pages, rx_settings
from proto import BTD_CONNECTED, BTD_PAD, BTD_PAIRED, BTF_LIST, BTR_OK, BT_CONNECT, BT_REMOVE, BTS_OK, T_BTDEV, T_BTSTATE, T_IDENT, mac_bytes
from rx_qt_cpages import Row
from rx_qt_cshell import RowList
from rx_qt_style import px
from chk import check, fails, qwait_for

rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
rx_diag.init(C.NUM_PADS)
rx_qt.WARM_DELAY_MS = 3_600_000
rx_known.refresh_ghosts = dict
rx_bt.STALE_S = 3600.0                # the Bluetooth state is sent once per step: a stalled machine must not make it "no data" meanwhile
feed(T_IDENT, 1, b"bb:bb:bb:bb:bb:0b"); S.alive[1] = True; state(1)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); QTest.qWait(150)
win.set_ui_mode("console", animate=False)
win.slow_tick(); QTest.qWait(100)
win.live_timer.stop()
sh = win.cshell
rl = sh.row_list


def tab(name: str) -> None:
    sh.open_tabs()
    sh.set_tab(pages.TABS.index(name))


def hover(lst: RowList, i: int) -> None:
    at = QPointF(20, (i - lst.top) * px(62) + 10)
    lst.mouseMoveEvent(QMouseEvent(QMouseEvent.Type.MouseMove, at, at, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                   Qt.KeyboardModifier.NoModifier))


# ---------- Bluetooth: rows appear above the selected device ----------
A, B2, NEW = "aa:bb:cc:dd:ee:02", "aa:bb:cc:dd:ee:01", "11:22:33:44:55:66"
gen = 0


def bt(devs: list[tuple[str, int]], op: int = 0, res: int = 0, mac: str = "") -> None:
    global gen
    gen += 1
    S.last_pkt, S.peer = time.monotonic(), ("127.0.0.1", 5005)
    rx_bt.on_packet(T_BTSTATE, N.codec.pack(T_BTSTATE, 255, BTS_OK, BTF_LIST, 0, 0, len(devs), gen, op, res, mac_bytes(mac) or bytes(6)))
    for k, (m, flags) in enumerate(devs):
        rx_bt.on_packet(T_BTDEV, N.codec.pack(T_BTDEV, 255, gen, k, len(devs), mac_bytes(m), -60, flags | BTD_PAD, b"Pad"))


ON, OFF = BTD_PAIRED | BTD_CONNECTED, BTD_PAIRED
bt([(A, ON), (B2, OFF)])
tab("bt")
sh._enter_rows()
for _k in rl.rows:
    if rl.current().key != B2:
        sh.pad_input("dpad_down")
check(rl.current().key == B2, "the D-pad walks to the second device")
bt([(A, ON), (NEW, OFF), (B2, OFF)], BT_CONNECT, BTR_OK, B2)
sh.refresh(time.monotonic())
check(rl.current().key == B2, "a result line and a new device above: the selection stays on its device, not on another pad's Disconnect")
forget = [r for r in rl.rows if r.key.startswith("forget")]
check(len(forget) == 2 and forget[0].text == forget[1].text and forget[0].ident() != forget[1].ident(),
      "Forget of two devices with one name: a second press confirms only the armed one")

bt([(B2, OFF), (A, ON)])
sh.refresh(time.monotonic())
rl.select(next(i for i, r in enumerate(rl.rows) if r.key == f"forget {B2}"))
sh.pad_input("cross"); sh.pad_input("cross")
bt([(A, ON)], BT_REMOVE, BTR_OK, B2)
sh.refresh(time.monotonic())
check(rl.current().key == "scan", f"a forgotten device: the selection goes to the scan switch, not to another pad's Disconnect ({rl.current().text})")
check(B2 not in rl.rows[1].text and "Pad" in rl.rows[1].text, f"... and the result names it: {rl.rows[1].text}")
bt([(B2, OFF), (A, ON)])
sh.refresh(time.monotonic())
rl.select(next(i for i, r in enumerate(rl.rows) if r.key == f"forget {B2}"))
bt([(B2, ON), (A, ON)])
sh.refresh(time.monotonic())
check(rl.current().key == B2, "the device connects by itself, so its Forget is gone: the selection stays on that device")

pings: list[str] = []
real_keepalive, rx_bt.keepalive = rx_bt.keepalive, lambda: pings.append(pages.TABS[sh.tab]) is None
tab("diag")
sh.refresh(time.monotonic() + 100)
check(pings == ["diag"], "the Diagnostics tab asks the sender for the signal too")
rx_bt.keepalive = real_keepalive

# ---------- pads: another one joins, L2 / R2 ----------
tab("pads")
win.select_pad(1)
sh.refresh(time.monotonic())
check(sh.cat().slot is None, "the overview does not follow the pad")
sh.cat_list.sel = 1
sh._show_cat(); sh._enter_rows()
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); S.alive[0] = True; state(0)
win.slow_tick()
check((sh.cat().slot, sh.focus, win.ed.slot) == (1, "rows", 1), "pad 1 joins: pad 2 stays selected, in its rows")
sh.pad_input("l2")
check((sh.cat().slot, win.ed.slot, sh.focus) == (0, 0, "rows"), "L2: the category of the pad it switched to")
check(sh.row_list.rows[0].text.startswith("Pad 1"), "... with its rows")
sh.grid.set_slots([1], 0.0)
sh.grid.set_slots([0, 1], 0.0)
check(sh.grid.sel == 1, "the overview keeps its card when a pad joins before it")
sh.grid.sel = 0

S.alive[1] = False; S.want[1].clear(); S.pad_id[1], S.ghost[1] = None, "bb:bb:bb:bb:bb:0b"
win.slow_tick()
sh.pad_input("r2")
check(win.ed.slot == 1 and sh.cat().slot == 1, "R2 reaches an offline pad that is on the strip")
sh._head(0.0)
check("2 z 2" in sh.header.right and "P2" in sh.header.right, f"the header: the pad and its place among the pads: {sh.header.right}")
S.ghost[1] = None
win.slow_tick()
check(sh.cat().slot is None and sh.focus == "cats", "the pad of the category is gone: the overview, not another pad")
feed(T_IDENT, 1, b"bb:bb:bb:bb:bb:0b"); S.alive[1] = True; state(1)
S.alive[0] = False; S.want[0].clear(); S.pad_id[0] = None
win.slow_tick(); win.select_pad(1); sh._head(0.0)
check(" z " not in sh.header.right and "P2" in sh.header.right, f"one pad: no 'P2 of 1': {sh.header.right}")

# ---------- a row that is gone after its own action ----------
rx_profiles.set_drift(1, {"left": 0.05, "right": 0.06})
tab("pads")
sh.cat_list.sel = 1
sh._show_cat(); sh._enter_rows()
rl.select(next(i for i, r in enumerate(rl.rows) if r.text == "Usuń korekcję dryfu"))
real_write, rx_padcal._write = rx_padcal._write, lambda: (False, "disk full")
sh.pad_input("cross")
check(rl.current().text == "Usuń korekcję dryfu" and rx_profiles.drift(1) == {"left": 0.05, "right": 0.06} and "disk full" in sh._note(),
      "a failed save: the correction and its row stay for another try")
rx_padcal._write = real_write
sh.pad_input("cross")
check(not any(rx_profiles.drift(1).values()) and rl.current().text == "Zmierz dryf gałek",
      f"the drift correction removed: the selection stays by the drift, not on the gyro calibration ({rl.current().text})")
check("Korekcja dryfu usunięta" in sh._note(), f"... and the footer says so: {sh._note()!r}")

# ---------- the selected pad's own row turns it off ----------
state(1); S.alive[1] = True
rx_settings.cur = replace(rx_settings.cur, master=replace(rx_settings.cur.master, pad=S.profile_key(1)))
sh.refresh(time.monotonic())
rl.select(next(i for i, r in enumerate(rl.rows) if r.text == "Wyłącz pad"))
S.alive[1] = False; S.want[1].clear(); S.pad_id[1], S.ghost[1] = None, "bb:bb:bb:bb:bb:0b"
sh.refresh(time.monotonic())
check(next(r for r in rl.rows if r.text == "Pad master").act is not None and rl.current().text == "Gra widzi pada jako",
      f"the master pad turned off: the selection does not land on the master switch ({rl.current().text})")
rx_settings.cur = replace(rx_settings.cur, master=replace(rx_settings.cur.master, pad=""))
S.ghost[1] = None; feed(T_IDENT, 1, b"bb:bb:bb:bb:bb:0b"); S.alive[1] = True; state(1)
sh.refresh(time.monotonic())

# ---------- the sender signs with another key ----------
check(sh._sender_state()[0].startswith("Nadajnik"), "the pill names the sender")
real_key, C.KEY, last = C.KEY, b"k" * 32, S.last_pkt
S.last_pkt = 0.0
check(sh._sender_state()[:2] == ("Nadajnik offline", "bad"), f"no packets: offline: {sh._sender_state()}")
C.PAIR_FILE, real_file = os.path.join(TMP, "paired.json"), C.PAIR_FILE
N.codec.mismatch_t = time.monotonic()
check(sh._sender_state()[:2] == ("Różne klucze - sparuj ponownie", "bad"), f"keys differ: the pill says what to do: {sh._sender_state()}")
C.KEY, C.PAIR_FILE, S.last_pkt, N.codec.mismatch_t = real_key, real_file, last, -1e9

# ---------- button names of an Xbox pad ----------
real_layout, rx_pairing.layout = rx_pairing.layout, lambda i: "xbox"
rows = pages._pad_rows(win, 1) + pages._system_rows(win) + pages._bt_rows(sh.kind())
check(sh.kind() == "xbox" and not [r for r in rows if set("✕○") & set(r.confirm + r.desc)], "no ✕ / ○ in the rows of an Xbox pad")
rx_pairing.layout = real_layout

# ---------- the mouse ----------
tab("pads")
sh.cat_list.sel = 1
sh._show_cat(); sh._enter_rows()
sh.set_source("mouse")
hover(sh.cat_list, 0)
check(sh.cat().slot == 1, "hovering a category does not switch to it")
i = next(k for k, r in enumerate(rl.rows) if r.text == "Pad master")
rl.sel = i
sh._desc()
hover(rl, i + 1)
check(rl.sel == i + 1 and sh.desc.text() == rl.current().desc, "hovering a row shows its own description")

# ---------- a click on a line between the controls, another category ----------
tab("settings")
sh.cat_list.sel = 1
sh._show_cat()
sh.focus = "rows"
for _k in range(40):
    sh._move(1)
last, top = rl.sel, rl.top
title = next(k for k in range(top, top + rl.visible_rows()) if rl.rows[k].kind == "title")
QTest.mouseClick(rl, Qt.MouseButton.LeftButton, pos=rl.row_rect(title).center().toPoint())
sh.refresh(time.monotonic())
check((rl.sel, rl.top) == (last, top), f"a click on a heading keeps the selection: {(rl.sel, rl.top)}, was {(last, top)}")
for _k in range(40):
    sh._move(1)
sh.pad_input("circle")
sh.pad_input("dpad_down")
sh.pad_input("cross")
first = next(k for k, r in enumerate(rl.rows) if r.focusable())
check(rl.sel == first and rl.top == 0, f"another category starts at its first control, not at the old place: {rl.sel}")

# ---------- text before the first and after the last control ----------
lst = RowList()
lst.resize(300, px(62) * 4)
lst.set_rows([Row("title", "T"), Row("info", "i"), *[Row("button", f"b{k}") for k in range(6)], Row("info", "end")])
for _k in range(9):
    lst.walk(1)
check(lst.rows[lst.sel].text == "b5" and lst.top + lst.visible_rows() == 9, "down on the last control: the line after it is on screen")
for _k in range(9):
    lst.walk(-1)
check(lst.rows[lst.sel].text == "b0" and lst.top == 0, "up on the first control: the heading is on screen")

# ---------- a long category list left scrolled down, then a tab with a short one ----------
tab("settings")
cl = sh.cat_list
for _k in range(len(sh.cats)):
    sh.pad_input("dpad_down")
check(cl.top > 0 and cl.sel == len(sh.cats) - 1, "the settings categories scroll to the last one")
sh.pad_input("r1")
check(cl.top == 0, f"the short list of the next tab starts at its top, not scrolled out of sight ({cl.top})")
sh.pad_input("l1")
check(cl.top <= cl.sel < cl.top + cl.visible_rows(), "back: the remembered category is on screen")

# ---------- a listing of the audio devices that fails after the press ----------
def broken() -> list[tuple[str, str]]:
    time.sleep(0.2)
    raise OSError("no audio service")


def listed() -> bool:
    """Wait until the settings form has taken the result of the listing that is running."""
    return qwait_for(lambda: not win.settings_model()._audio_timer.isActive(), 20)


rx_audio.list_outputs, win.note_text = broken, None
sh.open_home("remap")
tab("settings")
assert listed(), "the listing did not end"
sh.refresh(time.monotonic())
check(sh._note() == "", f"opening the settings: the listing nobody asked for says nothing: {sh._note()!r}")
sh.cat_list.select(next(i for i, c in enumerate(sh.cats) if c.name == "Tryb konsoli"))
sh._show_cat(); sh._enter_rows()
for _k in range(2):
    rl.select(next(i for i, r in enumerate(rl.rows) if r.text == "Odśwież listę urządzeń"))
    sh.flash = None
    sh.pad_input("cross")
    assert listed(), "the listing did not end"
    sh.refresh(time.monotonic())
    check("no audio service" in sh._note(), f"Refresh device list failed: the footer says so ({_k + 1}): {sh._note()!r}")
sh.flash = None
sh.refresh(time.monotonic())
check(sh._note() == "", "... once per press")
sh.open_home("remap")

# ---------- leaving unsaved settings ----------
tab("settings")
dlg = win.settings_model()
dlg.setProperty("cdirty", True)
check(not sh._leave_ok() and sh._leave_ok(), "the second press leaves")
check(not sh._leave_ok(), "a later change is asked about again")
sh.pad_input("dpad_down")
sh.pad_input("r1")
check(pages.TABS[sh.tab] == "settings", "another button in between: the next try asks again")
sh.pad_input("r1")
check(pages.TABS[sh.tab] == "diag", "twice in a row leaves")

# ---------- System: the Update row stays selected while the update runs (an extra press must not leave the layout) ----------
tab("system")
sh.pad_input("cross")
at = next(i for i, r in enumerate(rl.rows) if r.text == "Aktualizuj")
rl.select(at)
win.update_ring.start(); win._set_progress(40)
sh.refresh(time.monotonic())
check(rl.sel == at and "40%" in rl.rows[at].text, f"the progress is shown on the selected row: {rl.current().text}")
sh.pad_input("cross"); sh.pad_input("cross")
check(win.ui_mode == "console" and rl.armed is None, "pressing it again does nothing")
win.update_ring.stop()
sh.refresh(time.monotonic())
check(rl.current().text == "Aktualizuj", "after the update the row can be pressed again")
rx_console.ctl.on = True
sh.refresh(time.monotonic())
rl.select(0)
check(rl.current().text == "Wyłącz tryb konsoli (TV)", "the console mode is on: its row comes first")
rx_console.ctl.on = False
sh.refresh(time.monotonic())
sh.pad_input("cross")
check(win.ui_mode == "console", f"the console mode went off: a second press does not leave the layout ({rl.current().text})")
win.close()
sys.exit(1 if fails else 0)
