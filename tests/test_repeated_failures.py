"""Receiver: things that repeat - a virtual pad failing every second is logged once, a HID mouse whose driver refuses every report gives
way to SendInput, a gyro mouse at rest lets its thread sleep, a restored pads.json is not overwritten, low battery warns per pad.
    python3 tests/test_repeated_failures.py receiver"""
import json, os, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_backup, rx_events as ev, rx_hidmouse as HM, rx_i18n, rx_known, rx_shortcuts, rx_status, rx_vpad
from proto import T_IDENT
from chk import check, fails, wait_for

# ---------- the HID mouse ----------
class Ctrl:
    def Dispose(self) -> None:
        pass


def refuse(*_a: object) -> None:
    raise OSError("driver gone")


sendinput = []
W.send_mouse = lambda *a: sendinput.append(a)
real_backend, rx_vpad.hm_backend = rx_vpad.hm_backend, lambda: object()
HM.create = lambda _b: HM.Device(Ctrl(), refuse)
S.alive[0] = True
HM.sync()
HM.send(HM.MOVE, 5, 0)
HM.drain(HM.device)
check(HM.active(), "one refused report: only that report is lost")
for _ in range(10):
    HM.send(HM.MOVE, 5, 0)
    if HM.device is not None:
        HM.drain(HM.device)
check(not HM.active() and sendinput, "a device that refuses every report: the cursor goes through SendInput")
HM.sync()
check(not HM.active(), "not created again at once (like a failed create: on the next connection)")

# ---------- the gyro mouse ----------
S.states[0].gyro_vel = (1.0, 1.0)
S.set_remap(0, {**S.remap_maps[0], "gyro": {"mode": "mouse", "hold": "always", "sens": 1.0, "deadzone": 2.0, "inv_x": False,
                                           "inv_y": False}})
state(0, gyro=(0, 0, 0))
check(S.states[0].gyro_on and S.states[0].gyro_vel is None, "gyro mouse always on, the pad at rest: no velocity, the thread sleeps")

# ---------- low battery ----------
watch = rx_status.BatteryWatch(C.NUM_PADS)
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a"); S.batt_info[0] = (10, 0)
check(watch.check(0, 10, 0) and not watch.check(0, 10, 0), "one warning per discharge")
S.pad_id[0] = None
watch.check(0, 10, 0)
S.pad_id[0] = "aa:aa:aa:aa:aa:0a"
check(not watch.check(0, 10, 0), "the same pad coming back: no second warning")
S.pad_id[0] = "bb:aa:aa:aa:aa:0a"
check(watch.check(0, 10, 0), "another pad in the same slot has its own")

# ---------- a restored backup ----------
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
rx_backup.backup_dir = lambda: os.path.join(TMP, "backups")
rx_known.reset()
pads = rx_backup.files()["pads.json"]
with open(pads, "w", encoding="utf-8") as f:
    json.dump({"version": 1, "pads": {"cc:cc:cc:cc:cc:cc": {"family": 0, "vendor": 0, "seen": 5.0, "active": ""}}}, f)
b = rx_backup.create("manual", "")
os.remove(pads)
rx_known.reset()
rx_known.remember("dd:dd:dd:dd:dd:dd", family=0)          # not written yet: the shutdown would do it
check(rx_backup.restore(b.name)[0], "restored")
rx_known.flush()
check("cc:cc:cc:cc:cc:cc" in open(pads, encoding="utf-8").read(), "the table in memory does not replace the restored file")

# ---------- seconds ----------
rx_i18n.set_lang("en")
check(rx_shortcuts._s(1.2) == "1.2 s", "English: a decimal point")
rx_i18n.set_lang("pl")
check(rx_shortcuts._s(1.2) == "1,2 s" and rx_shortcuts._s(1.0) == "1 s", "Polish: a decimal comma")

# ---------- the virtual pad ----------
class DeadPad(FakePad):
    def submit(self) -> None:
        raise OSError("device lost")


rx_vpad.hm_backend = real_backend
hm = fake_hm(DeadPad)
rx_vpad.init()
last = ev.since(0)[-1].seq if ev.since(0) else 0
thread = threading.Thread(target=rx_vpad.slot_thread, args=(0,), daemon=True)
thread.start()
check(wait_for(lambda: len(hm.pads) >= 3, 8.0), "a failing pad is created again and again")
errors = [e.text for e in ev.since(last) if "device lost" in e.text]
check(len(errors) == 1, f"the same failure is logged once: {len(errors)}")
S.stop.set(); S.wake[0].set()
thread.join(3)
sys.exit(1 if fails else 0)
