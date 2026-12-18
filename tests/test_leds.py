"""Receiver: the mute button and the LEDs - the game's mute LED / player LEDs from the output report (flags, bytes), what the feedback
thread sends to the sender (gating by version, repeats, refresh), and the mute button from the state packet to the DualSense report.
    python3 tests/test_leds.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import proto
import rx_hm_output
import rx_report
from rx_buttons import BUTTON_CODES
from proto import LEDS_MUTE, LEDS_PLAYER, MUTE_BIT, MUTE_ON, MUTE_PULSE, T_FB, T_LEDS, Codec

import rx_events as ev
from chk import check, fails, wait_for

# ---------- parse_leds: the bytes of hid-playstation's struct dualsense_output_report_common ----------
data = bytearray(47)
check(rx_hm_output.parse_leds(0x02, data) is None, "without validity flags no LED changes")
data[1], data[8], data[43] = 0x01, 2, 0x15
check(rx_hm_output.parse_leds(0x02, data) == (2, None), "flag 0x01 = mute LED (byte 8), player LEDs without a flag = None")
data[1] = 0x10
check(rx_hm_output.parse_leds(0x02, data) == (None, 0x15), "flag 0x10 = player LEDs (byte 43)")
data[1] = 0x11 | 0x04
check(rx_hm_output.parse_leds(0x02, data) == (2, 0x15), "both flags (together with the lightbar colour)")
check(rx_hm_output.parse_leds(0x05, data) is None and rx_hm_output.parse_leds(0x02, data[:46]) is None, "another report / too short: ignored")
pw = bytearray(47); pw[36] = 0xB5
check(rx_hm_output.parse_power(0x02, pw) is None, "without its flag the game sets no motor power")
pw[1] = 0x40
check(rx_hm_output.parse_power(0x02, pw) == 0x35, "flag 0x40 = the motor power byte (byte 36), the two 3-bit levels")
lg = bytearray(47); lg[0] = 0x03
check(rx_hm_output.parse_legacy(0x02, lg), "flag 0 bit 0 = legacy rumble emulation")
lg[38] = 0x04
check(not rx_hm_output.parse_legacy(0x02, lg), "the improved rumble flag wins")
check(rx_hm_output.parse_output(0x02, bytearray([0, 0x11]) + bytearray(45)) == (None, None, None), "the LEDs do not pose as motors, colour or triggers")

# ---------- F.game: LEDs are stored, merged, wake the thread only on a change ----------
F.reset(0)
check(F.fb[0].leds == F.NO_LEDS and F.leds_target(0) is None, "start: the game set nothing")
F.fb_event.clear()
F.game(0, leds=(MUTE_ON, None))
check(F.fb_event.is_set() and F.fb[0].leds == (MUTE_ON, None), "the mute LED from the game wakes the thread")
check(F.leds_target(0) == (LEDS_MUTE, MUTE_ON, 0), "packet: only the mute flag")
F.fb_event.clear()
F.game(0, leds=(MUTE_ON, None))
check(not F.fb_event.is_set(), "the same report (games repeat them every frame) does not wake the thread")
F.game(0, leds=(None, 0x0A))
check(F.fb[0].leds == (MUTE_ON, 0x0A) and F.leds_target(0) == (LEDS_MUTE | LEDS_PLAYER, MUTE_ON, 0x0A), "None leaves the other LED")
check(F.fb_event.is_set(), "player LEDs wake the thread")
F.game(0, large=10, small=10)
check(F.fb[0].leds == (MUTE_ON, 0x0A), "a report with motors and no LEDs does not clear them")

# ---------- leds_tick: sender info gate, repeats, refresh, reset ----------
sent = []
send = lambda i, vals, repeat: sent.append((i, tuple(vals), repeat))
F.leds_sent[0] = None
S.sender_info[0] = None
F.leds_tick(0, 100.0, send)
check(not sent, "no sender info: nothing")
S.sender_info[0] = (proto.SENDER_VERSION, 3, 0)
F.leds_tick(0, 100.0, send)
check(sent == [(0, (LEDS_MUTE | LEDS_PLAYER, MUTE_ON, 0x0A), 3)], f"a change goes at once, TRIG_REPEAT times: {sent}")
F.leds_tick(0, 101.0, send)
check(len(sent) == 1, "no change: nothing before the refresh")
F.leds_tick(0, 100.0 + F.IDLE_REFRESH_S - 0.01, send)
check(len(sent) == 1, "no refresh just before IDLE_REFRESH_S")
F.leds_tick(0, 100.0 + F.IDLE_REFRESH_S + 0.1, send)
check(len(sent) == 2 and sent[-1][2] == 1, "refresh every IDLE_REFRESH_S, once (lost packet, new pad connection)")
F.game(0, leds=(MUTE_PULSE, None))
F.leds_tick(0, 111.0, send)
check(sent[-1] == (0, (LEDS_MUTE | LEDS_PLAYER, MUTE_PULSE, 0x0A), 3), "a new value: at once again")
F.leds_sent[0] = None
F.leds_tick(0, 112.0, send)
check(len(sent) == 4, "after leds_sent is cleared (the pad disconnected) the values go out at once")
F.reset(0)
n = len(sent)
F.leds_tick(0, 120.0, send)
check(len(sent) == n and F.fb[0].leds == F.NO_LEDS, "reset (new virtual pad): the game set nothing, nothing goes out")

# ---------- the thread: LEDs go out through the send_leds callback, a dead pad forgets what was sent ----------
F.reset(0)
S.alive[0] = True
got, fbs, trigs = [], [], []
th = S.start_thread("feedback", F.feedback_thread, lambda i, v: fbs.append(i), lambda i, v, r: trigs.append(i),
                    lambda i, v, r: got.append((i, tuple(v), r)))       # as receiver_controller starts it
F.game(0, leds=(MUTE_ON, 0x04))
wait_for(lambda: got and fbs and trigs, 3)
check(got and got[0] == (0, (LEDS_MUTE | LEDS_PLAYER, MUTE_ON, 0x04), 3), f"the feedback thread sends the LEDs: {got[:1]}")
S.alive[0] = False
F.fb_event.set()
check(wait_for(lambda: F.leds_sent[0] is None and F.fb_sent[0] is None and F.trig_sent[0] is None),
      f"pad without a signal: everything sent is forgotten ({F.leds_sent[0]}, {F.fb_sent[0]}, {F.trig_sent[0]})")
n_got, n_fb, n_trig = len(got), len(fbs), len(trigs)
S.alive[0] = True
F.fb_event.set()
check(wait_for(lambda: len(got) > n_got and len(fbs) > n_fb and len(trigs) > n_trig),
      "the pad is back: LEDs, feedback and trigger effects go out again at once")
S.stop.set(); F.fb_event.set(); th.join(2); S.stop.clear()
check(not [e for e in ev.since(0) if "uległ awarii" in e.text], "the feedback thread never crashed")

# ---------- the packet from rx_net.send_leds ----------
pkts = []
N.send_repeat = lambda pkt, n: pkts.append((bytes(pkt), n))
N.send_leds(2, (LEDS_MUTE, MUTE_ON, 0), 3)
check(pkts and pkts[0][1] == 3 and pkts[0][0][0] & 0x0F == T_FB and len(pkts[0][0]) == 4 + 3 + (8 if N.codec.key else 0)
      and pkts[0][0][1] == 2 and pkts[0][0][4:7] == bytes([LEDS_MUTE, MUTE_ON, 0]), f"leds packet: fb type, length 3, idx 2: {pkts[:1]}")
check(Codec().parse(pkts[0][0])[0] == T_LEDS if not N.codec.key else True, "recognized as T_LEDS")

# ---------- the mute button: state packet -> s.mute -> bit 2 of buttons[2] in the DualSense report ----------
state(0)
check(S.states[0].mute is False, "start: mute released")
state(0, mask=MUTE_BIT)
check(S.states[0].mute is True and S.states[0].mask == 0 and S.states[0].raw[0] == 0,
      "mute bit from the sender: s.mute = True, and the button mask (remap, shortcuts, master) does not see it")
rep = rx_report.build_ds5_report(S.output(0), 0, False)
check(rep[9] & 0x04 == 0x04 and rep[9] & 0x03 == 0, f"DualSense report: buttons[2] bit 2 = mute ({rep[9]:#x})")
state(0, mask=BIT[BUTTON_CODES["cross"]] | MUTE_BIT)
rep = rx_report.build_ds5_report(S.output(0), 0, False)
check(rep[9] == 0x04 and rep[7] & 0xF0, f"mute together with a button: the mute bit in buttons[2], the button in buttons[0] ({rep[7]:#x} {rep[9]:#x})")
state(0)
check(S.states[0].mute is False and rx_report.build_ds5_report(S.output(0), 0, False)[9] & 0x04 == 0, "a released mute leaves the report")
check(rx_report.build_ds5_report(S.NEUTRAL_OUT, 0, False)[9] == 0, "neutral report (Test view, new pad) without mute")
state(0, mask=MUTE_BIT)
with_mute = bytes(rx_report.build_report(S.output(0), 5, False))
state(0)
check(with_mute[:7] == bytes(rx_report.build_report(S.output(0), 5, False))[:7], "DS4 has no mute button: sticks and buttons unchanged")
state(0, mask=0x7FF)
check(S.states[0].mask != 0 and S.states[0].mute is False, "all plain buttons without mute: mute is a separate bit above them")

sys.exit(1 if fails else 0)
