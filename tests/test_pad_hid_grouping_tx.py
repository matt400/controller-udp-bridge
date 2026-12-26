"""Sender discovery groups a pad's evdev devices by their sysfs HID device, not only by the serial (uniq) they report.

A USB device can report any serial, including the MAC of a connected Bluetooth pad. Grouped by uniq alone it joined that pad
as its motion sensors or touchpad (or took its remembered slot); now only one HID device per pad id is used - the running pad's,
or the oldest one - and the other is closed with one log line (security audit 2026-12-05, batch 3, open low).
    python3 tests/test_pad_hid_grouping_tx.py sender"""
import contextlib, io, os, sys, tempfile, types
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
import sender_config; sender_config.init(["127.0.0.1"])
import sender_supervisor as sup, sender_state as state
from chk import check, fails

MAC = "aa:bb:cc:dd:ee:01"
SYS = tempfile.mkdtemp()
os.makedirs(os.path.join(SYS, "class", "input"))
sup.SYS_ROOT = SYS
closed = []


class Dev:
    def __init__(self, n, name, hid, uniq=MAC):
        self.path, self.name, self.uniq, self.phys = f"/dev/input/event{n}", name, uniq, ""
        self.info = types.SimpleNamespace(vendor=0x054C, product=0x0CE6, bustype=5)
        node = os.path.join(SYS, "devices", "platform", hid, "input", f"input{n}", f"event{n}")
        os.makedirs(node)
        os.symlink(node, os.path.join(SYS, "class", "input", f"event{n}"))

    def close(self):
        closed.append(self.path)


devs = {}


def plug(*new):
    for d in new:
        devs[d.path] = d


def scan():
    closed.clear()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        got = sup.discover()
    return {k: {kind: d.path for kind, d in g.items()} for k, g in got.items()}, out.getvalue()


sup.evdev.list_devices = lambda: list(devs)
sup.evdev.InputDevice = lambda p: devs[p]
sup._node_id = lambda p: None
sup.padtype.classify = lambda d: "ds"
state.active.clear()

BT, USB = "0005:054C:0CE6.0001", "0003:054C:0CE6.0002"
plug(Dev(1, "Wireless Controller", BT), Dev(2, "Wireless Controller Motion Sensors", BT), Dev(3, "Wireless Controller Touchpad", BT))
check(sup.hid_of("/dev/input/event2") == BT and sup.hid_of("/dev/input/event9") is None, "a node's HID device from sysfs (None without one)")
got, _ = scan()
check(got == {MAC: {"pad": "/dev/input/event1", "motion": "/dev/input/event2", "touch": "/dev/input/event3"}}, f"one pad, one group {got}")

# a USB device with the same serial, plugged in after the pad: its nodes have higher event numbers
plug(Dev(4, "Wireless Controller", USB), Dev(5, "Wireless Controller Motion Sensors", USB))
got, log = scan()
check(got[MAC] == {"pad": "/dev/input/event1", "motion": "/dev/input/event2", "touch": "/dev/input/event3"},
      f"a second device with the pad's MAC does not join it {got}")
check(sorted(closed) == ["/dev/input/event4", "/dev/input/event5"], f"its devices are closed {closed}")
check(log.count("reports the id") == 1 and USB in log, f"logged once per device: {log!r}")
_, log = scan()
check("reports the id" not in log, "not logged again on the next scan")

# the pad is running: a lone touchpad node of the impostor must not become its late touchpad
running = (devs["/dev/input/event1"], devs["/dev/input/event2"])
state.active[MAC] = types.SimpleNamespace(pad_dev=running[0], devices=lambda: list(running))   # a Ctrl as discover sees it
del devs["/dev/input/event1"], devs["/dev/input/event2"], devs["/dev/input/event4"]   # in use by the pad / gone
plug(Dev(6, "Wireless Controller Touchpad", USB))
got, _ = scan()
check(got.get(MAC) == {"touch": "/dev/input/event3"}, f"the running pad gets only its own late touchpad {got}")
check("/dev/input/event6" in closed and "/dev/input/event5" in closed, f"the impostor's nodes are closed {closed}")

# the impostor alone while the pad runs: nothing to attach
del devs["/dev/input/event3"]
got, _ = scan()
check(MAC not in got, f"nothing for the running pad from another HID device {got}")

# the running pad's own node is gone (it reconnected before its Ctrl was torn down): the new node waits without a message
os.remove(os.path.join(SYS, "class", "input", "event1"))
devs.clear()
plug(Dev(7, "Wireless Controller", "0005:054C:0CE6.0003"))
got, log = scan()
check(MAC not in got and closed == ["/dev/input/event7"] and "reports the id" not in log, f"a quick reconnect is not called another pad {log!r}")

# a device without a sysfs HID parent keeps the old behaviour (one group per serial)
state.active.clear(); devs.clear(); sup._dup_warned.clear()
for n, name in ((20, "Wireless Controller"), (21, "Wireless Controller Motion Sensors")):
    d = types.SimpleNamespace(path=f"/dev/input/event{n}", name=name, uniq="11:22:33:44:55:66", phys="",
                              info=types.SimpleNamespace(vendor=0x054C, product=0x0CE6, bustype=5), close=lambda: None)
    devs[d.path] = d
got, _ = scan()
check(got == {"11:22:33:44:55:66": {"pad": "/dev/input/event20", "motion": "/dev/input/event21"}}, f"no sysfs: grouped by serial {got}")

sys.exit(1 if fails else 0)
