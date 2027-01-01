"""Receiver: virtual pads (HIDMaestro) - fixed player order (placeholder pad), the DualSense report, feedback from the output
report, a DLL change in the settings, no pad (and a clear reason) when HIDMaestro does not work, the retry on the next connection.
    python3 tests/test_vpad.py receiver"""
import os, sys, tempfile, threading, time, types
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_vpad, rx_events as ev, rx_feedback as F, rx_hm, rx_hm_update, rx_hm_state as HS, rx_settings, rx_hm_output
import rx_state as S
from rx_padstate import PadState

from chk import check, fails, wait_for


def vpad(**kw):
    rx_settings.apply(replace(rx_settings.cur, vpad=replace(rx_settings.VpadConfig(), **kw)))



# ---------- HIDMaestro (fake): creation order ----------
created = []                                       # pad numbers in creation order
alive_pads = set()
class VPad(FakePad):
    n = 0
    def __init__(self, *a):
        super().__init__(*a)
        VPad.n += 1
        self.id = VPad.n
        time.sleep(0.05)                           # creation takes time - a higher slot would have to wait
        created.append(self.id)
        alive_pads.add(self.id)
    def close(self):
        super().close()
        alive_pads.discard(self.id)

fake_hm(VPad)
rx_vpad.init()
vpad(slot_grace_ms=300)
threads = [threading.Thread(target=rx_vpad.slot_thread, args=(i,), daemon=True) for i in range(2)]
for t in threads:
    t.start()


def pad_id(i):
    o = rx_vpad.outs[i]
    return o.pad.id if o is not None and o.pad is not None else None


# pad 2 turned on first: slot 0 gets a placeholder pad BEFORE the slot 1 pad
S.want[1].set(); S.wake[1].set()
check(wait_for(lambda: S.plugged[0] and S.plugged[1]), "pad 2 alone: both slots have a virtual pad (0 the placeholder)")
first0, first1 = pad_id(0), pad_id(1)
check(created.index(first0) < created.index(first1), f"the placeholder slot 0 was created before slot 1: {created}")
check(rx_vpad.kinds[0] == rx_vpad.kinds[1] == "ds5", "pad kind in kinds (window)")
# pad 1 joins: slot 0 is the same virtual pad (player 1 without reconnecting)
S.want[0].set(); S.wake[0].set()
time.sleep(0.3)
check(pad_id(0) == first0 and pad_id(1) == first1, "pad 1 joins the existing placeholder - no switching")
# pad 2 leaves: slot 1 goes away, slot 0 stays (that is pad 1)
S.want[1].clear(); S.wake[1].set()
check(wait_for(lambda: not S.plugged[1]) and S.plugged[0] and pad_id(0) == first0, "pad 2 disconnected: slot 0 stays")
# pad 2 comes back, pad 1 leaves: slot 0 becomes the placeholder, does not vanish (pad 2 stays player 2)
S.want[1].set(); S.wake[1].set()
check(wait_for(lambda: S.plugged[1]), "pad 2 comes back")
S.want[0].clear(); S.wake[0].set()
time.sleep(0.3)
check(S.plugged[0] and pad_id(0) == first0, "pad 1 disconnected with 2 connected: slot 0 holds the place")
# pad 2 leaves too: nothing stays
S.want[1].clear(); S.wake[1].set()
check(wait_for(lambda: not S.plugged[0] and not S.plugged[1]), "both disconnected: no virtual pads")
check(wait_for(lambda: not alive_pads), f"all pads removed (HIDMaestro Dispose): {alive_pads}")

# without the fixed order: pad 2 alone = one virtual pad
vpad(fixed_slots=False, slot_grace_ms=300)
S.want[1].set(); S.wake[1].set()
check(wait_for(lambda: S.plugged[1]), "fixed_slots=false: slot 1 plugged")
time.sleep(0.2)                                    # a placeholder would come up right after slot 1
check(S.plugged[1] and not S.plugged[0], "fixed_slots=false: only slot 1 (the old behaviour)")
# turning the fixed order on midway: slot 0 gets the placeholder at once (the slot thread checks needed)
vpad(fixed_slots=True, slot_grace_ms=300)
check(wait_for(lambda: S.plugged[0]), "fixed_slots turned on midway: placeholder slot 0")
S.want[1].clear(); S.wake[1].set()
check(wait_for(lambda: not S.plugged[0] and not S.plugged[1]), "cleanup")

# placeholder mode, pad 1 joins within the grace time (slot_grace_ms): no placeholder device is ever created
vpad(slot_grace_ms=1500)
created.clear()
S.want[1].set(); S.wake[1].set()
time.sleep(0.2)
check(not created, f"grace: pad 2 waits, no placeholder yet: {created}")
S.want[0].set(); S.wake[0].set()
check(wait_for(lambda: S.plugged[0] and S.plugged[1]), "grace: both pads plugged in")
check(len(created) == 2 and created.index(pad_id(0)) < created.index(pad_id(1)), f"grace: exactly two devices, slot 0 first: {created}")
S.want[0].clear(); S.want[1].clear(); S.wake[0].set(); S.wake[1].set()
check(wait_for(lambda: not S.plugged[0] and not S.plugged[1]), "grace: cleanup")
check(not rx_vpad.holding, "grace: nothing left in holding")

# hold mode: no placeholder device ever; pad 2 waits for pad 1, then both are plugged in slot order
vpad(slot_mode="hold", slot_grace_ms=50)           # a short grace time: hold waits HOLD_WAIT, not that
created.clear()
S.want[1].set(); S.wake[1].set()
time.sleep(0.5)
check(not created and not S.plugged[0] and not S.plugged[1], "hold: pad 2 alone waits, no placeholder and no early pad 2")
S.want[0].set(); S.wake[0].set()
check(wait_for(lambda: S.plugged[0] and S.plugged[1]), "hold: pad 1 arrived, both plugged in")
check(created.index(pad_id(0)) < created.index(pad_id(1)), f"hold: slot 0 created before slot 1: {created}")
S.want[0].clear(); S.wake[0].set()
check(wait_for(lambda: not S.plugged[0]) and S.plugged[1], "hold: pad 1 leaving does not leave a placeholder behind")
S.want[1].clear(); S.wake[1].set()
check(wait_for(lambda: not S.plugged[1]), "hold: cleanup")
# pad 2 leaves while waiting: nothing is plugged afterwards, not even for a moment
created.clear()
S.want[1].set(); S.wake[1].set()
time.sleep(0.2)
S.want[1].clear(); S.wake[1].set()
time.sleep(0.3)
check(not created and not S.plugged[1], f"hold: pad 2 left while waiting - nothing plugged: {created}")
# the wait is bounded: pad 1 never comes -> pad 2 plugs in alone
rx_vpad.HOLD_WAIT = 0.4
S.want[1].set(); S.wake[1].set()
check(wait_for(lambda: S.plugged[1]) and not S.plugged[0], "hold: pad 1 never came - pad 2 plugs in alone after the timeout")
S.want[1].clear(); S.wake[1].set()
check(wait_for(lambda: not S.plugged[1]), "hold: cleanup 2")


# ---------- HIDMaestro (fake): DualSense report, feedback, DLL change ----------
hm = fake_hm()
vpad()
S.want[0].set(); S.wake[0].set()
check(wait_for(lambda: S.plugged[0]) and rx_vpad.kinds[0] == "ds5", "HIDMaestro loaded: DualSense")
with S.lock:
    s0 = S.states[0]
    s0.lx, s0.ly, s0.rx, s0.ry, s0.lt, s0.rt, s0.mask = 10, 20, 30, 40, 200, 0, BIT[304]
S.notify(0)
p = hm.pads[-1]
check(wait_for(lambda: p.reports and block(p.reports[-1]).lx == 10), "the state goes through the pad's submit() (pad buffer, no copy)")
check(rx_vpad.outs[0].ba is p.buf, "Out builds straight into the pad's own buffer")
r = block(p.reports[-1])
check((r.lx, r.ly, r.rx, r.ry, r.lt, r.rt, r.buttons) == (10, 20, 30, 40, 200, 0, HS.HM_A), f"sticks, triggers and buttons: {r}")

# game feedback: output report 0x02 (motors + lightbar with validity flags)
data = bytearray(47)
data[0], data[1], data[2], data[3] = 0x03, 0x04, 40, 200
data[44:47] = bytes((1, 2, 3))
motors, rgb, trig = rx_hm_output.parse_output(0x02, data)
check(motors == (200, 40) and rgb == (1, 2, 3) and trig is None, f"parse_output: left = big, right = small, colour: {motors} {rgb}")
check(rx_hm_output.parse_output(0x02, bytearray(47)) == (None, None, None), "without validity flags nothing changes")
check(rx_hm_output.parse_output(0x05, data) == (None, None, None), "another report ignored")
for flag in (0x01, 0x02):                           # compatible vibration / haptics select: games set either one
    check(rx_hm_output.parse_output(0x02, bytes((flag, 0)) + data[2:])[0] == (200, 40), f"motors with flag {flag:#x} alone")
improved = bytearray(data)
improved[0], improved[38] = 0, 0x04                 # the improved rumble of newer firmware, without a flag in byte 0
check(rx_hm_output.parse_output(0x02, improved)[0] == (200, 40) and not rx_hm_output.ends_rumble(0x02, improved), "motors with flag 2 bit 2 alone")
check(rx_hm_output.ends_rumble(0x02, bytes((0x0C, 0xF7)) + data[2:]), "every flag but the motors': the report ends a rumble")
check(not rx_hm_output.ends_rumble(0x02, data) and not rx_hm_output.ends_rumble(0x05, bytearray(47)) and not rx_hm_output.ends_rumble(0x02, bytearray(46)),
      "a motor report, another report and a short one end nothing")
check(rx_hm_output.parse_output(0x02, data[:46]) == (None, None, None), "one byte short of the fields we read: ignored")
tdata = bytearray(47)
tdata[0] = 0x08                                     # only the left trigger (L2)
tdata[21:32] = bytes([0x25, 0x30, 0, 5] + [0] * 7)
tdata[10:21] = bytes([0x21] + [9] * 10)             # no right flag - not read
check(rx_hm_output.parse_output(0x02, tdata) == (None, None, (bytes(tdata[21:32]), None)),
      "parse_output: L2 effect with the 0x08 flag, R2 without the flag = None")
tdata[0] = 0x0C
check(rx_hm_output.parse_output(0x02, tdata)[2] == (bytes(tdata[21:32]), bytes(tdata[10:21])), "both triggers (0x04 = R2, 0x08 = L2)")
class OutPkt:
    Source, ReportId = rx_hm.HID_OUTPUT, rx_hm_output.OUT_REPORT
    def __init__(self, raw):
        self.Data = bytes(raw)
class OutEvent:
    def __iadd__(self, h): return self
    def __isub__(self, h): return self
got_fb, extra, copy = [], [], mem_copy()
hm_pad = rx_hm.Pad(types.SimpleNamespace(IntPtr=int, new_axes=dict, mem_copy=lambda: copy),
                   types.SimpleNamespace(OutputReceived=OutEvent(), Dispose=lambda: None), lambda m, c, t, *rest: (got_fb.append((m, c, t)), extra.append(rest)), lambda c, p, axes: None)
hm_pad._on_output(None, OutPkt(list(data) + [0] * 16))
check(got_fb == [((200, 40), (1, 2, 3), None)] and copy.calls == 1, f"HIDMaestro output: one copy call per packet - {got_fb}")
got_fb.clear()
hm_pad._on_output(None, OutPkt(list(tdata) + [0] * 16))
check(got_fb == [(None, None, (bytes(tdata[21:32]), bytes(tdata[10:21])))] and copy.calls == 2,
      f"HIDMaestro output: trigger effects from the same copy ({got_fb})")
got_fb.clear()
extra.clear()
more = bytearray(63)                                # the other parts of report 0x02, each with its validity flag
more[1], more[8], more[43] = 0x11, 2, 0x15          # the mute LED and the player LEDs
hm_pad._on_output(None, OutPkt(more))
more[1], more[36] = 0x40, 0x7F                      # reduce motor power (only the bits 0x77 count)
hm_pad._on_output(None, OutPkt(more))
more[0], more[1], more[2], more[3] = 0x01, 0, 40, 200     # motors with the legacy rumble emulation
hm_pad._on_output(None, OutPkt(more))
more[38] = 0x04                                     # the improved rumble of newer firmware: not legacy
hm_pad._on_output(None, OutPkt(more))
check(extra == [((2, 0x15), None, False, True), (None, 0x77, False, True), (None, None, True, False), ()],
      f"LEDs, motor power, legacy rumble and the end of a rumble (no motor flag) reach the callback: {extra}")
got_fb.clear()
copy.calls = 2
xinput = OutPkt(list(data) + [0] * 16)
xinput.Source = rx_hm.XINPUT_OUTPUT
hm_pad._on_output(None, xinput)
check(got_fb == [] and copy.calls == 2, "a packet from another source is not read")
hm_pad._on_output(None, OutPkt(list(data[:10])))
check(got_fb == [], "too short an output report - no feedback and no exception")
p.on_fb(motors, rgb)
f = F.fb[0]
check((f.large, f.small, f.r, f.g, f.b, f.has_rgb, f.seen) == (200, 40, 1, 2, 3, True, True), f"F.game: {f}")
p.on_fb(None, (9, 9, 9))
check((f.large, f.small, f.r) == (200, 40, 9), "the colour alone does not zero the rumble")

# another DLL in the window: the loaded one stays until a restart, so the pad stays plugged and the user is told
own = tempfile.mkdtemp()
open(os.path.join(own, rx_hm.DLL), "wb").close()
rx_hm._loaded = types.SimpleNamespace(path=os.path.join(TMP, "v2.4.1", rx_hm.DLL))
seq = ev.since(0)[-1].seq if ev.since(0) else 0
vpad(hm_dll=own)
vpad(mirror=False)
vpad()
time.sleep(0.2)                                    # a re-plug would take a moment
check(len(hm.pads) == 1 and S.plugged[0] and not p.closed, "a DLL change and the mirror switch leave a working DualSense alone")
check([e.text for e in ev.since(seq)] == [f"Uruchom ponownie, by użyć HIDMaestro {own}"], f"the log says a restart is needed: {ev.since(seq)}")
rx_hm._loaded = None

# a HIDMaestro create error: no pad, the reason in the log and on the pad card, the next connection tries again
S.want[0].clear(); S.wake[0].set()
check(wait_for(lambda: not S.plugged[0]), "detached")
tries = []
class BadPad(FakePad):
    def __init__(self, *a):
        tries.append(1)
        raise OSError("PnP timeout")
fake_hm(BadPad)
seq = ev.since(0)[-1].seq if ev.since(0) else 0
S.connected_at[0] = 1.0
S.want[0].set(); S.wake[0].set()
check(wait_for(lambda: rx_vpad.failing[0] and rx_vpad.errors[0]) and not S.plugged[0], "create error: no virtual pad, no fallback")
check("PnP timeout" in rx_vpad.errors[0], f"the reason for the pad card: {rx_vpad.errors[0]!r}")
# waited for: the slot thread sets errors[] first and logs right after
check(wait_for(lambda: any(e.level == "error" and "PnP timeout" in e.text and "Następne połączenie" in e.text for e in ev.since(seq))),
      "an error in the log with the reason and what happens next")
time.sleep(0.6)
check(len(tries) == 1, f"no retry loop while the pad stays connected ({len(tries)} tries)")
hm = fake_hm()
S.connected_at[0] = 2.0                            # the pad's next connection (rx_net sets the time) - even without a gap in want
S.slots_touched()                                  # ... and wakes the slot waits with it (PI._mark_alive)
check(wait_for(lambda: S.plugged[0]) and not rx_vpad.failing[0] and not rx_vpad.errors[0], "the next connection: the pad is created")
S.want[0].clear(); S.wake[0].set()
check(wait_for(lambda: not S.plugged[0]), "detached")

# HIDMaestro does not load: the same, and a download / .NET install retries at once (retry_failed)
no_hm("administrator rights required")
seq = ev.since(0)[-1].seq if ev.since(0) else 0
S.connected_at[0] = 3.0
S.want[0].set(); S.wake[0].set()
check(wait_for(lambda: rx_vpad.errors[0]) and "administrator" in rx_vpad.errors[0] and "administrator" in rx_vpad.no_hm_reason(),
      f"no HIDMaestro: the reason on the card and in the window ({rx_vpad.errors[0]!r})")
check(wait_for(lambda: any(e.level == "error" and "administrator" in e.text for e in ev.since(seq))), "no HIDMaestro: an error in the log")
hm = fake_hm()
rx_vpad.retry_failed()
check(wait_for(lambda: S.plugged[0]) and rx_vpad.hm_note is None and rx_vpad.no_hm_reason() == "",
      "retry_failed: the waiting slot creates its pad at once, the reason is gone")
S.want[0].clear(); S.wake[0].set()
check(wait_for(lambda: not S.plugged[0]), "detached")
rx_hm.get = REAL_HM_GET

# no DLL: the reason says the download is still running (auto) or that the file is missing (own path / download off)
vpad(hm_dll="/nie/ma/tego")
rx_hm.reset()
check(rx_vpad.hm_backend() is None and "not found" in rx_vpad.hm_note, f"an own path without the DLL: {rx_vpad.hm_note}")
vpad()
rx_hm.reset()
real_find = rx_hm.find_dll
rx_hm.find_dll = lambda cfg_path="": None
check(rx_vpad.hm_backend() is None and rx_vpad.hm_note == "HIDMaestro jest jeszcze pobierany", f"auto-download: {rx_vpad.hm_note}")
rx_hm_update.status = rx_hm_update.Status(error="HTTP 404")
retried = rx_vpad.retry_gen
rx_vpad.hm_download_failed()
check(rx_vpad.retry_gen == retried + 1 and rx_vpad.hm_backend() is None and "HTTP 404" in rx_vpad.hm_note,
      f"the download failed: the waiting slots get the reason: {rx_vpad.hm_note}")
rx_vpad.hm_download_failed()
check(rx_vpad.retry_gen == retried + 1, "the next failed check (hourly) does not repeat it")
rx_hm_update.status = rx_hm_update.Status()
rx_hm.find_dll = real_find

# a folder in hm_dll = the DLL in that folder
d = tempfile.mkdtemp()
open(os.path.join(d, rx_hm.DLL), "wb").close()
check(rx_hm.find_dll(d) == os.path.join(d, rx_hm.DLL), "hm_dll may point to a folder")


# ---------- the state of a virtual DualSense / DS4 ----------
s = PadState(lx=1, ly=2, rx=3, ry=4, lt=5, rt=255, hx=1, hy=0, mask=BIT[304] | BIT[310] | BIT[316],
             gyro=(0, 0, 0), acc=(1, 2, 3), touch=((1, 7, 1919, 1079), (0, 0, 0, 0)), tp=True, batt_vpad=(5, 1, 0))
v = block(HS.build_ds5(s, 300, False))
check((v.lx, v.ly, v.rx, v.ry, v.lt, v.rt, v.counter) == (1, 2, 3, 4, 5, 255, 300 & 0xFF), f"sticks, triggers, counter: {v}")
check(v.hat == 3 and v.buttons == HS.HM_A | HS.HM_LB | HS.HM_GUIDE | HS.HM_TOUCHPAD, f"D-pad right, cross, L1, PS + click: {v.hat} {v.buttons:#x}")
check((v.ax, v.ay, v.az) == (1, 2, 3), "accelerometer")
check((v.on0, v.id0, v.x0, v.y0) == (1, 7, 1919, 1079), "the touch goes to the DualSense as it is (1920x1080)")
v4 = block(HS.build_ds4(s, 1, False))
check((v4.id0, v4.x0, v4.y0) == (7, 1919, HS.DS4_TOUCH_MAX_Y), "the DS4 gets the touch scaled down to its 1920x943 panel")
check(v.on1 == 0, "second finger inactive")
check((v.level, v.charging, v.full) == (5, 1, 0), "battery: level 5, charging")
x = block(HS.build_x360(s, 1, False))
check(x.buttons == HS.HM_A | HS.HM_LB | HS.HM_GUIDE and (x.on0, x.ax, x.level) == (0, 0, 0), "an Xbox 360 pad: no touchpad click, touch, motion, battery")
check(all(round(HS.STICK[n] * 255) == n for n in range(256)), "every stick value comes back unchanged from the 0..1 scale")
check(PI.vpad_batt(100, 1) == (10, 0, 1), "full on the cable")
# the pad battery in 10 % steps (kernel: level * 10 + 5) comes back unchanged in the game: 35 % does not drop to 25 %, 75 % does not rise to 85 %
check([PI.vpad_batt(p, 0) for p in range(5, 100, 10)] == [(n, 0, 0) for n in range(10)], "level = pct // 10 for every pad step")
check(PI.vpad_batt(100, 0) == (10, 0, 0) and PI.vpad_batt(0, 0) == (0, 0, 0), "100 % = level 10, 0 % = level 0")
check(PI.vpad_batt(55, 1) == (5, 1, 0) and PI.vpad_batt(255, 0) == (10, 0, 1), "charging; unknown level (pad on USB) = full")
v = block(HS.build_ds5(s, 1, True))
check(v.buttons == HS.HM_A | HS.HM_LB | HS.HM_GUIDE and v.on0 == 0, "mouse mode: no touchpad click and no touch in the game")


# ---------- settings.json ----------
path = os.path.join(TMP, "s_vpad.json")
cur = replace(rx_settings.defaults(), vpad=rx_settings.VpadConfig(fixed_slots=False, hm_dll="C:\\HM"))
rx_settings.save(cur, path)
check(rx_settings.load(path).vpad == cur.vpad, "vpad write / read (path without case change)")
import json
json.dump({"vpad": {"unknown": 1, "fixed_slots": False, "hm_dll": "C:\\HM", "mirror": False}}, open(path, "w"))
check(rx_settings.load(path).vpad == rx_settings.VpadConfig(fixed_slots=False, hm_dll="C:\\HM", mirror=False),
      "an unknown vpad key is skipped, the other vpad values are kept")
json.dump({"vpad": {"slot_mode": 5, "fixed_slots": "tak"}}, open(path, "w"))
check(rx_settings.load(path).vpad == rx_settings.VpadConfig(), "bad values -> defaults")

S.stop.set()
for t in threads:
    t.join(3)
print("VPAD", "OK" if not fails else f"FAILURES: {len(fails)}")
if fails:
    sys.exit(1)
