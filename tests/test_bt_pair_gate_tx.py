"""Sender, Bluetooth pairing from the network without an HMAC key: only after a physical gesture or for the first pad.

    python3 tests/test_bt_pair_gate_tx.py sender

Before the fix a keyless BT_PAIR from any host on the LAN paired and trusted whatever device announced itself as a gamepad
(the class / icon come from the device). Now BT_PAIR without a key runs only within BT_PAIR_OPEN_S after Create + Options
were held on a connected pad, or while no pad is paired on any adapter (the first pad of a sender without a screen);
otherwise the window gets BTR_NO_KEY. The gesture counts only while the window's Bluetooth panel is open, so in a game it
does nothing. With a key, and for the other keyless operations, nothing changes.
"""
import asyncio, json, os, sys, time
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
from fakenet import PacketSock
import sender_config; sender_config.init(["127.0.0.1"])
import pairing as P
import sender_bt, sender_net as net, sender_pairing as SP, sender_state as state
from proto import BT_CONNECT, BT_LIST, BT_PAIR, BTR_NO_KEY, T_BTCMD, Codec, SeqFilter
from sender_bluez import parse_objects
from sender_ctrl import Ctrl

MAC = b"\xaa\xbb\xcc\xdd\xee\x01"
b = sender_bt.Bluetooth(run=None)
ran = []
net.handlers.bt = lambda op, arg, mac: ran.append(op)
net.handlers.bt_refused = b.refuse
net.handlers.bt_pair_ok = b.pair_allowed_keyless
SP.ARM_HOLD_S = 0.05


def request(*ops, codec=None, pc=None):
    """Deliver btcmd packets for the ops to the sender's receive path; return the ops that reached the Bluetooth handler."""
    net.link.codec, net.link.fb_filter = codec or Codec(), SeqFilter(1.0)
    ran.clear()
    net.link.sock = PacketSock([(pc or Codec()).pack(T_BTCMD, 255, op, 0, MAC) for op in ops])
    net.on_readable()
    return list(ran)


# ---------- the count of paired pads, on every adapter ----------
def var(sig, v): return {"type": sig, "data": v}
objs = {"/org/bluez/hci0": {"org.bluez.Adapter1": {"Powered": var("b", True)}},
        "/org/bluez/hci1": {"org.bluez.Adapter1": {"Powered": var("b", False)}},
        "/org/bluez/hci1/dev_AA": {"org.bluez.Device1": {"Address": var("s", "AA:00:00:00:00:01"), "Name": var("s", "DualSense"),
                                                         "Paired": var("b", True), "Class": var("u", 0x002508)}},
        "/org/bluez/hci0/dev_BB": {"org.bluez.Device1": {"Address": var("s", "BB:00:00:00:00:01"), "Name": var("s", "Keyboard"),
                                                         "Paired": var("b", True), "Class": var("u", 0x002540)}},
        "/org/bluez/hci0/dev_CC": {"org.bluez.Device1": {"Address": var("s", "CC:00:00:00:00:01"), "Name": var("s", "Pad"),
                                                         "Icon": var("s", "input-gaming")}}}
info = {}
parse_objects(json.dumps({"data": [objs]}), "/org/bluez/hci0", info)
check(info["paired_pads"] == 1, f"paired pads counted on every adapter, not the keyboard nor an unpaired pad ({info['paired_pads']})")

# ---------- the gate in the network layer ----------
b.paired_pads = None
check(request(BT_PAIR) == [] and b.last == (BT_PAIR, BTR_NO_KEY, MAC), "no key, paired pads not read yet, no gesture: BTR_NO_KEY")
b.paired_pads = 1
check(request(BT_PAIR) == [] and b.last == (BT_PAIR, BTR_NO_KEY, MAC), "no key, a pad already paired, no gesture: BTR_NO_KEY")
check(request(BT_LIST, BT_CONNECT) == [BT_LIST, BT_CONNECT], "the other keyless operations still run")
b.paired_pads = 0
check(request(BT_PAIR) == [BT_PAIR], "no key, no pad paired yet (first setup): pairing runs")
b.paired_pads = 1
KEY = b"bt-pair-gate-key"
check(request(BT_PAIR, codec=Codec(KEY, token=lambda: 0, now_ms=lambda: 0), pc=Codec(KEY, token=lambda: 0, now_ms=lambda: 0))
      == [BT_PAIR], "with a key pairing runs without the gesture")


# ---------- the gesture: Create + Options held on a connected pad ----------
async def hold(c, seconds):
    c.mask = P.ARM_BITS; SP.on_mask(c)
    await asyncio.sleep(seconds)
    c.mask = 0; SP.on_mask(c)


async def main():
    net.link.codec = Codec()
    c = Ctrl(0, "aa:bb:cc:dd:ee:06", None, None, None)
    pulses = []
    c.local_pulse = pulses.append
    state.active[c.key] = c
    await hold(c, SP.ARM_HOLD_S + 0.05)
    check(not SP.bt_pair_open(time.monotonic()) and not pulses, "Bluetooth panel not open in the window (a game): the hold does nothing")
    SP.bt_panel_open = b.active
    b.active_until = time.monotonic() + 60          # the window polls BT_LIST while its Bluetooth panel is open
    await hold(c, SP.ARM_HOLD_S / 3)
    check(not SP.bt_pair_open(time.monotonic()) and not pulses, "a short press of Create + Options opens nothing")
    await hold(c, SP.ARM_HOLD_S + 0.05)
    check(SP.bt_pair_open(time.monotonic()) and pulses == ["pair_armed"], "held long enough: the window opens, one pulse")
    check(request(BT_PAIR) == [BT_PAIR], "no key, a pad paired, after the gesture: pairing runs")
    SP._bt_open_until = time.monotonic() - 0.01
    check(request(BT_PAIR) == [] and b.last[1] == BTR_NO_KEY, "after BT_PAIR_OPEN_S the window is closed again")

    net.link.codec = Codec(KEY, token=lambda: 0, now_ms=lambda: 0)
    pulses.clear()
    await hold(c, SP.ARM_HOLD_S + 0.05)
    check(not SP.bt_pair_open(time.monotonic()) and not pulses, "with a key the gesture is not needed and not tracked")
    SP.reset()

asyncio.run(main())
sys.exit(1 if fails else 0)
