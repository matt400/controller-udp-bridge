"""Receiver: the haptics / speaker test and the game's audio share one way out - the stream state between the two.

  - a game that keeps the endpoint open with silence does not chop the test tone, and the test is not reported as the game's haptics
  - a stream the test opened and the game continued ends when the game stops rendering
  - what was left of the game's sound when it stopped does not play when the game renders again
  - the numbers in the end-of-stream log line are those of that stream
    python3 tests/test_audio_test_tone.py receiver"""
import contextlib, io, os, sys
from array import array
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import proto
import rx_events as ev, rx_haptics as H, rx_settings, rx_speaker as K
from chk import check, fails

A = "aa:aa:aa:aa:aa:0a"
S.pad_id[0], S.alive[0] = A, True
S.sender_info[0] = (proto.SENDER_VERSION, proto.CAP_HAPTICS | proto.CAP_SPEAKER, 0)
rx_settings.apply(replace(rx_settings.cur, haptics=rx_settings.HapticsConfig(pads={A: rx_settings.PadHaptics(True, 100)}),
                          speaker=rx_settings.SpeakerConfig(pads={A: rx_settings.PadSpeaker(True, 100)})))
H.S.start_thread = lambda *a: None          # step() is driven here, on a fake clock
now = [100.0]


def links():
    """A fresh haptics link and speaker of slot 0 and what they send: [(flags, unit)]."""
    hapt, spk = [], []
    lk = H.Link(0, lambda _i, _c, f, d: hapt.append((f, d)), lambda: now[0])
    lk.configure(4, 48000, 16, ())
    sp = K.SpeakerLink(0, lambda _i, _c, f, d: spk.append((f, d)), lambda: now[0])
    sp.attach(lk)
    return lk, sp, hapt, spk


def run(lk, sp, seconds, pcm=None):
    for k in range(round(seconds * 1000)):
        now[0] += 0.001
        if pcm is not None and k % 10 == 0:
            lk.write(memoryview(pcm), len(pcm))
        lk.step(now[0])
        sp.step(now[0])


SILENCE = bytes(480 * 8)
LOUD = array("h", [9000] * 4 * 480).tobytes()


def shape(sent, zero):
    """The runs of sound and silence of a stream: "#." = one block of sound, then silence."""
    out = ""
    for _f, unit in sent:
        c = "." if unit == zero else "#"
        out += c if not out.endswith(c) else ""
    return out


for name, pcm in (("no game", None), ("a game rendering silence", SILENCE)):
    lk, sp, hapt, spk = links()
    seq = ev.since(0)[-1].seq if ev.since(0) else 0
    run(lk, sp, 0.3, pcm)
    lk.test(1.0); sp.test(1.0)
    run(lk, sp, 3, pcm)
    check(shape(hapt, H.ZERO_CHUNK) == "#." and shape(spk, K.ZERO_FRAME) == "#." and lk.dropped == sp.dropped == 0,
          f"{name}: the test plays in one piece ({shape(hapt, H.ZERO_CHUNK)!r} {shape(spk, K.ZERO_FRAME)!r}, {lk.dropped} / {sp.dropped} dropped)")
    check(not ev.since(seq) and "used" not in lk._noted, f"{name}: the test is not reported as the game's haptics")

lk, sp, hapt, spk = links()
lk.test(1.0); sp.test(1.0)
run(lk, sp, 2.0, LOUD)                      # the game's sound follows the test without a pause
check(lk._active and sp._active and "used" in lk._noted, "the game plays on after the test")
run(lk, sp, 1.0)
check(not lk._active and hapt[-1][0] & proto.HAPT_END, "the game stopped rendering: the haptics stream ends")
check(not sp._active and spk[-1][0] & proto.SPK_END, "... and so does the speaker's")

hapt.clear(); spk.clear()
run(lk, sp, 30)
run(lk, sp, 0.5, SILENCE)
check(not hapt and not spk, f"the game renders silence again: no leftover of the old sound ({len(hapt)} / {len(spk)} packets)")

rx_settings.apply(replace(rx_settings.cur, haptics=rx_settings.HapticsConfig()))
run(lk, sp, 0.5, LOUD)
check(not any(lk._pend) and not any(lk._dec._buf[0]), "haptics switched off: nothing of the sound waits for later")
rx_settings.apply(replace(rx_settings.cur, haptics=rx_settings.HapticsConfig(pads={A: rx_settings.PadHaptics(True, 100)})))

lk, sp, hapt, spk = links()
log = io.StringIO()
with contextlib.redirect_stdout(log):
    big = LOUD * 20
    lk.write(memoryview(big), len(big))     # 200 ms at once: the queue drops the oldest chunks
    run(lk, sp, 1.0)
    run(lk, sp, 0.5, LOUD)
    run(lk, sp, 1.0)
ended = [line for line in log.getvalue().splitlines() if "haptics stream ended" in line]
check(lk.dropped > 0 and len(ended) == 1, f"only the stream that dropped chunks is logged with its drops ({ended})")

print("FAILS:" if fails else "AUDIO TEST TONE OK", fails or "")
sys.exit(1 if fails else 0)
