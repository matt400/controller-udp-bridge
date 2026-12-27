"""Console layout, Bluetooth tab: the same as the side panel - state line, result of the last operation, adapter power, scan, devices
(Pair / Connect / Disconnect, Forget with a second press), the Controller category (mode, Use) and the device list kept alive."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
import rxenv
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_bt as RB
import rx_qt, rx_qt_cpages as pages
from proto import (BODY, BT_ADAPTER, BT_ADAPTER_USE, BT_CONNECT, BT_LIST, BT_PAIR, BT_POWER, BT_REMOVE, BTA_AUTO, BTA_MANUAL,
                   BTC_ACTIVE, BTC_BLOCKED, BTC_USB, BTD_CONNECTED, BTD_PAD, BTD_PAIRED, BTD_TRUSTED, BTF_HAS_BUILTIN,
                   BTF_HAS_USB, BTF_LIST, BTF_MODE_SHIFT, BTF_ON_USB, BTR_FAILED, BTR_OK, BTS_OFF, BTS_OK, T_BTCMD, T_BTCTRL,
                   T_BTDEV, T_BTSTATE, mac_bytes)
from chk import check, fails
pump = lambda ms=40: QTest.qWait(ms)
PAD, PAD2, PHONE = "aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02", "11:22:33:44:55:66"
gen = [0]


def bt_list(devs, st=BTS_OK, flags=0, op=0, res=0, mac=""):
    """A list round as from the sender: btstate with BTF_LIST, then the devices."""
    gen[0] += 1
    S.last_pkt = time.monotonic()
    RB.on_packet(T_BTSTATE, N.codec.pack(T_BTSTATE, 255, st, flags | BTF_LIST, 0, 0, len(devs), gen[0], op, res,
                                         mac_bytes(mac) or bytes(6)))
    for k, (m, name, rssi, f) in enumerate(devs):
        RB.on_packet(T_BTDEV, N.codec.pack(T_BTDEV, 255, gen[0], k, len(devs), mac_bytes(m), rssi, f, name.encode()))


def bt_ctrls(rows):
    gen[0] += 1
    for k, (f, n, name) in enumerate(rows):
        RB.on_packet(T_BTCTRL, N.codec.pack(T_BTCTRL, 255, gen[0], k, len(rows), f, n, name.encode()))


def cmds():
    out = [BODY[T_BTCMD].unpack_from(p, 4) for t, _i, _sq, p in rxenv.sent if t == T_BTCMD]
    rxenv.sent.clear()
    return out


def texts(rows):
    return [r.text for r in rows]


DEVS = [(PAD2, "Pad A", -128, BTD_PAIRED | BTD_CONNECTED | BTD_TRUSTED | BTD_PAD),
        (PAD, "Pad B", -58, BTD_PAD),
        (PHONE, "Telefon", -91, BTD_PAIRED)]
RB.STALE_S = 3600.0                   # the state is sent once per step: on a busy machine it must not become "no data" meanwhile
S.peer = ("127.0.0.1", 5005)

# ---------- no data from the sender ----------
rows = pages.categories(None, "bt")      # the categories do not need the window for this tab
check([c.name for c in rows] == ["Urządzenia", "Kontroler"], "two categories: devices and the controller")
r = pages._bt_rows()
check(len(r) == 1 and r[0].kind == "info" and "brak danych" in r[0].text, "no state yet: one info line")
check(pages._bt_adapter_rows()[0].kind == "info", "no state: the controller page only says it is unavailable")

# ---------- the list ----------
bt_list(DEVS)
r = pages._bt_rows()
check(r[0].tone == "ok" and "włączony" in r[0].text, "the state line first")
scan = next(x for x in r if x.kind == "toggle")
check(not scan.on and scan.act is not None, "the scan switch")
btn = [x.text for x in r if x.kind == "button"]
check(btn == ["Pad A  ·  połączony", "Pad B  ·  nowy", "Telefon  ·  sparowany", "Zapomnij  ·  Telefon"],
      f"a row per device, Forget only for the paired one that is not connected: {btn}")
a, b, tel, forget = (x for x in r if x.kind == "button")
check("-58" not in a.desc and "-128" not in a.desc, "no signal given for a dead measurement of the connected pad")
check(PAD in b.desc and "-58 dBm" in b.desc, "MAC and signal in the description")
rxenv.sent.clear()
a.act(); b.act(); tel.act()
got = [(op, mac) for op, _arg, mac in cmds() if op != BT_LIST]
check(set(got) == {(RB.BT_DISCONNECT, mac_bytes(PAD2)), (BT_PAIR, mac_bytes(PAD)), (BT_CONNECT, mac_bytes(PHONE))},
      f"disconnect / pair / connect by the state: {got}")
check(forget.confirm and forget.act is not None, "Forget asks for a second press")
forget.act()
check(any(op == BT_REMOVE and m == mac_bytes(PHONE) for op, _a, m in cmds()), "Forget removes the pairing")

# ---------- busy: one operation at a time, the running one shows it ----------
RB.send(BT_PAIR, 0, PAD)
r = pages._bt_rows()
b = next(x for x in r if x.text.startswith("Pad B"))
check(b.text == "Pad B  ·  Parowanie…" and b.act is None, f"the running device shows the operation: {b.text}")
check(all(x.act is None for x in r if x.kind == "button"), "no other button acts while one operation runs")
RB.pending = None

# ---------- result of the last operation ----------
bt_list(DEVS, op=BT_CONNECT, res=BTR_OK, mac=PHONE)
r = pages._bt_rows()
check(r[1].kind == "info" and r[1].tone == "ok" and "Telefon" in r[1].text, f"the result line: {r[1].text}")
bt_list(DEVS, op=BT_LIST, res=BTR_OK)
check(all("Łączenie" not in x.text for x in pages._bt_rows()), "the plain list shows no result")

# ---------- adapter off ----------
bt_list([], st=BTS_OFF)
r = pages._bt_rows()
power = next(x for x in r if x.text == "Włącz Bluetooth")
rxenv.sent.clear(); power.act()
check(any(op == BT_POWER for op, _a, _m in cmds()), "the power row asks the sender to switch Bluetooth on")
check(not any(x.text.startswith("Pad") for x in r), "no devices while the adapter is off")
RB.pending = None

# ---------- empty list ----------
bt_list([])
check("Brak urządzeń" in pages._bt_rows()[-1].text, "an empty list says what to do")

# ---------- controllers ----------
QC, TP = "Qualcomm WCN3990", "Realtek TP-Link UB5A Adapter"
bt_list(DEVS)
check("niedostępny" in pages._bt_adapter_rows()[0].text, "a sender without the controller choice")
both = BTF_HAS_BUILTIN | BTF_HAS_USB
bt_list(DEVS, flags=both | BTF_ON_USB | BTA_AUTO << BTF_MODE_SHIFT)
bt_ctrls([(BTC_BLOCKED, 0, QC), (BTC_USB | BTC_ACTIVE, 1, TP)])
rows = pages._bt_adapter_rows()
mode = rows[0]
check(mode.kind == "value" and mode.value == "Auto" and mode.desc, f"the mode row: {mode.value}")
check(f"{QC}  ·  wbudowany  ·  hci0  ·  wyłączony" == rows[1].text and rows[1].act is not None, rows[1].text)
check("używany" in rows[2].text and rows[2].act is None, "the controller in use needs no Use")
check(rows[-1].kind == "info" and "sparuj pady ponownie" in rows[-1].text, "a hint to pair again with more than one controller")
rxenv.sent.clear(); rows[1].act()
rxenv.sent.clear(); mode.adj(+1)
sent = [(op, arg) for op, arg, _m in cmds()]
check(sent == [(BT_ADAPTER_USE, 1)] * 3, f"next mode = Selected pins the controller in use: {sent}")
rxenv.sent.clear(); mode.adj(-1)
sent = [(op, arg) for op, arg, _m in cmds()]
check(sent == [(BT_ADAPTER, BTA_MANUAL)] * 3, f"the modes wrap around: {sent}")
rxenv.sent.clear(); rows[1].act()
check([(op, arg) for op, arg, _m in cmds()] == [(BT_ADAPTER_USE, 0)] * 3, "Use sends the controller's index")

bt_list(DEVS, flags=both | BTF_ON_USB | BTA_AUTO << BTF_MODE_SHIFT, op=BT_ADAPTER_USE, res=BTR_FAILED)
rows = pages._bt_adapter_rows()
check(rows[0].kind == "info" and rows[0].tone == "warn" and "Zmiana kontrolera" in rows[0].text and rows[1].kind == "value",
      f"a failed change of the controller is said on its own page: {rows[0].text}")
bt_list(DEVS, flags=both | BTF_ON_USB | BTA_AUTO << BTF_MODE_SHIFT, op=BT_CONNECT, res=BTR_FAILED, mac=PAD)
check(pages._bt_adapter_rows()[0].kind == "value", "... the result of a device's operation is not")

# ---------- in the window: the list is kept alive, Forget needs a second press ----------
RB.pending = None                              # the commands above left one "in progress"
win = rx_qt.create_window(os.path.join(TMP, "ui.ini")); win.resize(1280, 720); win.show(); win.activateWindow(); pump(150)
win.set_ui_mode("console"); pump(150)
win.cshell.open_tabs()
rxenv.sent.clear()
win.cshell.set_tab(pages.TABS.index("bt")); win.cshell.refresh(time.monotonic())
check(any(op == BT_LIST for op, _a, _m in cmds()), "opening the tab asks the sender for the list")
win.cshell.refresh(time.monotonic())
check(not any(op == BT_LIST for op, _a, _m in cmds()), "not on every refresh")
win.cshell.refresh(time.monotonic() + RB.KEEPALIVE_S + 0.1)
check(any(op == BT_LIST for op, _a, _m in cmds()), "again after the keepalive period")
win.cshell.set_tab(pages.TABS.index("pad")); win.cshell.refresh(time.monotonic() + 10)
check(not any(op == BT_LIST for op, _a, _m in cmds()), "other tabs do not ask")

win.cshell.set_tab(pages.TABS.index("bt")); win.cshell.activate()      # into the rows
rl = win.cshell.row_list
rl.sel = next(i for i, x in enumerate(rl.rows) if x.confirm)
rxenv.sent.clear()
win.cshell.activate()
check(rl.armed is not None and not any(op == BT_REMOVE for op, _a, _m in cmds()), "the first press only arms Forget")
win.cshell.activate()
check(any(op == BT_REMOVE for op, _a, _m in cmds()), "the second press forgets")
sys.exit(1 if fails else 0)
