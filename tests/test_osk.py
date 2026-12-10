"""On-screen keyboard coordinator (rx_osk) with the real packet path: holding pads, typing guard, handing back, watchdog."""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_console, rx_osk, rx_padin, rx_pairing, rx_settings
from dataclasses import replace
from proto import T_MOUSE

sent_text, sent_keys, dismissed = [], [], []
W.send_text = lambda t: sent_text.append(t)
W.send_keys = lambda *vks: sent_keys.append(vks)
HWND = [111]
W.focus_window = lambda: HWND[0]
GEN, BEAT = [1], [time.monotonic()]

CROSS, CIRCLE, R2 = BIT[304], BIT[305], None
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
rx_console.ctl.on = True
console_calls = []
real_console_on_state = rx_console.on_state
rx_console.on_state = lambda *a: console_calls.append(a)

kb = rx_osk.Keyboard(generation=lambda: GEN[0], heartbeat=lambda: BEAT[0], dismiss=lambda: dismissed.append(True))


def tick():
    BEAT[0] = time.monotonic()
    kb.tick(time.monotonic())


state(0)                                         # pad 0 connected, nothing held
check(S.alive[0] and not S.alive[1], "pad 0 is connected")

# ---------- hidden: nothing held ----------
tick()
check(not kb.held and not S.states[0].osk and not kb.shown, "no text field: no pad held, window hidden")

# ---------- shown: pad 0 is held, the game gets a neutral state, shortcuts stop ----------
console_calls.clear()
kb.on_focus((True, 1, (10, 10, 200, 40), False), time.monotonic())
tick()
check(kb.held == [0] and S.states[0].osk and kb.shown and kb.focus_hwnd == 111, "a text field: pad 0 held, window shown")
state(0, mask=CROSS, sticks=(100, 128, 128, 128))      # a small tilt: no stick step
tick()
with S.lock:
    out = S.output(0)
    check(out.mask == 0 and out.lx == 128, "the game gets a neutral state while the keyboard holds the pad")
check(sent_text == ["g"], f"cross typed the grid key: {sent_text}")
check(console_calls == [], "no console-mode / shortcut handling while held")
state(0)
tick()

# ---------- the typing guard ----------
GEN[0] = 2                                       # the focus thread already sees another field
state(0, mask=CROSS); tick(); state(0); tick()
check(sent_text == ["g"], "another field (generation moved on): nothing sent")
GEN[0] = 1
HWND[0] = 222                                    # the focused window changed
state(0, mask=CROSS); tick(); state(0); tick()
check(sent_text == ["g"], "another focused window: nothing sent")
HWND[0] = 111
state(0, mask=BIT[308]); tick(); state(0); tick()
check(sent_keys == [(W.VK_BACK,)], "square: backspace sent as a plain key")

# ---------- the touchpad mouse keeps working ----------
calls.clear()
S.mouse_mode[0] = True
feed(T_MOUSE, 0, 30, 20, 0)
check([c for c in calls if c[0] == "m"], "touchpad mouse movement still moves the cursor while held")

# ---------- circle: closed, the pad goes back only once circle is up ----------
state(0, mask=CIRCLE)
tick()
check(dismissed == [True] and not kb.target[0] and not kb.shown, "circle closes the keyboard (and tells the focus thread)")
check(S.states[0].osk and 0 in kb.releasing, "circle still held: the pad stays held (the game must not get circle)")
state(0)
tick()
check(not S.states[0].osk and not kb.releasing, "circle up: the pad goes back to the game")
console_calls.clear()
state(0, mask=CROSS)
check(len(console_calls) == 1, "shortcuts / console mode work again")
state(0)

# ---------- the window thread stops renewing: the network thread lets go ----------
kb.on_focus((True, 3, None, False), time.monotonic())
tick()
check(S.states[0].osk, "held again for a new field")
S.osk_until[0] = time.monotonic() - 0.1          # as if the window thread hung for WATCHDOG_S
state(0, mask=CROSS)
check(not S.states[0].osk, "the next packet after the hold ran out frees the pad")
state(0)

# ---------- the focus thread goes silent: hidden ----------
tick()
check(S.states[0].osk, "the next tick holds it again")
BEAT[0] = time.monotonic() - rx_osk.STALE_FOCUS_S - 1
kb.tick(time.monotonic())
check(not kb.target[0] and not kb.held, "a silent focus thread hides the keyboard")
kb.tick(time.monotonic())
check(not S.states[0].osk, "and the pad is handed back")

# ---------- who may use it ----------
kb.on_focus((True, 4, None, False), time.monotonic())
rx_console.ctl.on = False
tick()
check(not kb.held and not S.states[0].osk, "console mode off: no pad held")
rx_console.ctl.on = True
C.KEY = b""
tick()
check(not kb.held, "no HMAC key: no pad held (anyone on the network could type)")
C.KEY = TEST_KEY
rx_settings.apply(replace(rx_settings.cur, master=replace(rx_settings.cur.master, pad="00:00:00:00:00:ff", when_absent="nobody")))
tick()
check(not kb.held, "a master that is not connected, nobody allowed: no pad held")
rx_settings.apply(replace(rx_settings.cur, master=replace(rx_settings.cur.master, pad="")))
S.set_blocked(0, True)
tick()
check(not kb.held, "Test view (blocked slot): not held")
S.set_blocked(0, False)
rx_pairing.active = lambda: True
tick()
check(not kb.held, "pairing in progress: not held")
rx_pairing.active = lambda: False
tick()
check(kb.held == [0] and S.states[0].osk, "all clear: held")

# ---------- the pad leaves ----------
rx_padin.clear_slot(0, forget_id=True)
check(not S.states[0].osk, "a leaving pad is let go at once")
tick()
check(not kb.held, "and forgotten by the keyboard")

# ---------- release_all ----------
state(0)
tick()
kb.release_all()
check(not S.states[0].osk and not kb.held, "release_all frees every pad")

# ---------- a held button never reaches the game while the keyboard hands back (up to RELEASE_S) ----------
kb.on_focus((True, 5, None, False), time.monotonic()); tick()
state(0, mask=CROSS)
kb.on_focus((False, 6, None, False), time.monotonic())
tick()
check(S.states[0].osk, "hidden with cross held: still held")
kb.releasing[0] = time.monotonic() - 0.01
tick()
check(not S.states[0].osk, "after RELEASE_S it goes back anyway (a stuck button never traps the pad)")

rx_console.on_state = real_console_on_state
sys.exit(1 if fails else 0)
