"""Receiver: a pad that takes over a placeholder keeps its HD haptics - the placeholder already is the USB composite.

The placeholder is not re-plugged when its pad arrives (the player order would change), so one made without the audio device
left that pad without game haptics and speaker until every pad was switched off.
    python3 tests/test_haptics_placeholder.py receiver"""
import os, sys, threading, time
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_haptics, rx_hm, rx_settings, rx_vpad
import rx_state as S
from proto import CAP_HAPTICS, PK_DUALSENSE, SENDER_VERSION
from rx_config import C

from chk import check, fails, wait_for


class AudioPad(FakePad):
    composite = False

    def attach_audio(self, sink):
        return 4, 48000, 16, ("speakerLeft", "speakerRight", "hapticLeft", "hapticRight")

    def attach_audio_controls(self, sink):
        return True


class AudioHM(FakeHM):
    def create(self, slot, on_fb, composite=False):
        pad = super().create(slot, on_fb)
        pad.composite = composite
        return pad


hm = AudioHM(AudioPad)
rx_hm.get = lambda cfg_path="": hm
rx_haptics._clean_defaults = dict                  # no Windows audio here
rx_haptics.init()
rx_vpad.init()


def haptics(on):
    pads = {"*": rx_settings.PadHaptics(enabled=on)}
    rx_settings.apply(replace(rx_settings.cur, vpad=replace(rx_settings.VpadConfig(), slot_grace_ms=100),
                              haptics=rx_settings.HapticsConfig(pads=pads)))


def connect(i):
    S.pad_id[i], S.pad_kind[i] = f"aa:aa:aa:aa:aa:0{i}", (PK_DUALSENSE, 0)
    S.sender_info[i] = (SENDER_VERSION, 3 | CAP_HAPTICS, 0)
    S.alive[i], S.connected_at[i] = True, time.monotonic()
    S.want[i].set(); S.slots_touched()


def leave(i):
    S.alive[i] = False
    S.pad_id[i] = S.pad_kind[i] = S.sender_info[i] = S.connected_at[i] = None
    S.want[i].clear(); S.slots_touched()


haptics(True)
for i in range(C.NUM_PADS):
    threading.Thread(target=rx_vpad.slot_thread, args=(i,), daemon=True).start()

connect(1)
check(wait_for(lambda: all(S.plugged)), f"pad 2 alone: slot 1 gets a placeholder {S.plugged}")
check([p.composite for p in hm.pads] == [True, True], "haptics on: the placeholder has the audio device too")
connect(0)
time.sleep(0.3)
check(len(hm.pads) == 2 and rx_vpad.outs[0].pad is hm.pads[0], "pad 1 takes the placeholder over without a re-plug")

leave(0); leave(1)
check(wait_for(lambda: not any(S.plugged)), "both pads left")
hm.pads.clear()
haptics(False)
connect(1)
check(wait_for(lambda: all(S.plugged)), "haptics off: pad 2 alone again")
check([p.composite for p in hm.pads] == [False, False], "haptics off everywhere: no pad is a composite (no kernel driver)")
S.stop.set()
print("HAPTICS PLACEHOLDER", "OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
