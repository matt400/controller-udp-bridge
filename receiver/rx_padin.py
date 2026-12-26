"""Receiver: the packets of one pad - state (the hot path), touch, click, mouse, ident, pad kind, version, info, gyro calibration.

rx_net receives and authenticates the datagrams, then hands every per-pad packet to handle() here:

  handle(t, i, data, arr, now)   dispatch by type; any packet marks the pad alive (_mark_alive), bye unplugs it (_on_bye)
  _on_state                      sticks, triggers, buttons, battery and motion -> S.states[i] (recompute) -> the virtual pad
  _on_buttons                    on a button change only: the Test view exit, PS shortcuts, master, console mode, minimise
  clear_slot(i, forget_id)       forget everything about a slot (silence, bye, shutdown)
  batt_bytes(pct, flags)         the DSU / DS4 / DualSense battery codes of one reading (memoised)

The state packet arrives at up to ~1 kHz per pad: repeats are dropped first, shortcuts only run on a button change, and the
latency measurement only when a state2 packet carries one.
"""
from __future__ import annotations

import functools
import time
from collections.abc import Callable, Sequence
from typing import Final

import rx_console
import rx_diag
import rx_events as ev
import rx_feedback as F
import rx_hotkeys as hotkeys
import rx_known as known
import rx_latency
import rx_master as master
import rx_minimize
import rx_mouse as mouse
import rx_osk_focus
import rx_pairing
import rx_ptp
import rx_state as S
import rx_swap
import rx_testmode as testmode
from proto import (BATT_UNKNOWN, BODY, CAL_MOVED, CAL_OK, CLICK_PRESSED, CLICK_TWO_FINGERS, HEADER_LEN, LAT_NONE, MOUSE_TAP,
                   MOUSE_TAP_RIGHT,                    MUTE_BIT, PK_DS4,
                   PK_OTHER, PK_XBOX, RTT_NONE, SENDER_VERSION, STATE_CHARGING, STATE_FIELDS, T_BYE, T_CALRES, T_CLICK, T_IDENT, T_INFO,
                   T_MOUSE, T_PADKIND, T_STATE, T_STATE2, T_TOUCH, T_VERSION, TOUCH_MAX_X, TOUCH_MAX_Y, UINT32_MASK, pad_ident)
from rx_buttons import MASK_ALL, PS_BIT, TRIG_ON
from rx_config import MAX_PADS
from rx_i18n import _

STATES: Final = (T_STATE, T_STATE2)
ST_TOUCH: Final = BODY[T_TOUCH]
ST_MOUSE: Final = BODY[T_MOUSE]
ST_INFO: Final = BODY[T_INFO]
BATT_CACHE: Final = 1024              # battery readings memoised by batt_bytes (pct 0..255 x the flag bits that occur)
MAX_PROBE: Final = 20_000              # drift measurement: a safeguard on the length of the sample list
MAX_NET_US: Final = 1_000_000          # a network time over 1 s = a bad clock (e.g. right after a restart), not a measurement
# state fields before the motion block: sticks + triggers (6), hat (2), buttons, battery, flags
STATE_HEAD: Final = 11
STATE_ACC: Final = slice(11, 14)        # accelerometer and gyroscope inside a state packet
STATE_GYRO: Final = slice(14, 17)

# the last button state (mask, d-pad, triggers pressed) per slot - a change = shortcut handling
_digital: list[tuple[int, ...] | None] = [None] * MAX_PADS
# (mask, d-pad, L2 >= TRIG_ON, R2 >= TRIG_ON) per slot - a change = a "button -> game" sample
_pressed: list[tuple[int, ...] | None] = [None] * MAX_PADS
# the on-screen keyboard's hold as the shortcuts last saw it per slot - a change = the shortcuts start from a clean state
_osk_seen: list[bool] = [False] * MAX_PADS

U32_HALF: Final = 0x80000000
U32_WRAP: Final = 1 << 32
PCT_MAX: Final = 100                   # a battery level above this means "unknown"
DSU_BATT_UNKNOWN: Final = 5
DS4_BATT_UNKNOWN: Final = 0x1B
DSU_BATT_CHARGING: Final = 0xEE
DSU_BATT_FULL: Final = 0xEF
DS4_CABLE_BIT: Final = 0x10            # the DS4 battery byte: a cable is plugged in
DS4_CABLE_FULL_LEVEL: Final = 11       # ... and the level scale is 0..10, 11 = full
DS4_CABLE_MAX_LEVEL: Final = 10
DS4_BATT_MAX: Final = 8                # without a cable the level is 0..8
DS5_BATT_FULL_LEVEL: Final = 10        # the DualSense battery byte: level 0..10 in the low nibble ...
DS5_BATT_CHARGING: Final = 0x10        # ... state in the high nibble: discharging 0x00 / charging / full
DS5_BATT_FULL: Final = 0x20
DSU_BATT_STEPS: Final = ((90, 5), (60, 4), (30, 3), (10, 2))     # (battery % from, DSU level); below the last: 1


def batt_codes(pct: int, flags: int) -> tuple[int, int]:
    """Return (the DSU battery code, the DS4 battery status byte)."""
    if pct > PCT_MAX:
        return DSU_BATT_UNKNOWN, DS4_BATT_UNKNOWN
    if flags & STATE_CHARGING:
        full = pct >= PCT_MAX
        level = DS4_CABLE_FULL_LEVEL if full else min(DS4_CABLE_MAX_LEVEL, pct // 10)
        return (DSU_BATT_FULL if full else DSU_BATT_CHARGING), DS4_CABLE_BIT | level
    dsu = next((level for threshold, level in DSU_BATT_STEPS if pct >= threshold), 1)
    return dsu, min(DS4_BATT_MAX, pct * DS4_BATT_MAX // PCT_MAX)


def ds5_batt_byte(pct: int, flags: int) -> int:
    """Return the DualSense battery byte (level 0..10 + state) straight from the pad's percentage.

    The pad itself reports a 0..10 level and the sender's value is level * 10 + 5 (hid-playstation), so pct // 10 gives
    the level back exactly; the DS4 0..8 scale (batt_codes) cannot (35 % would come out as 25 %, 75 % as 85 %).
    An unknown level (a USB pad) looks like a full pad on a cable.
    """
    if pct > PCT_MAX:
        return DS5_BATT_FULL_LEVEL | DS5_BATT_FULL
    level = min(DS5_BATT_FULL_LEVEL, pct // 10)
    if not flags & STATE_CHARGING:
        return level
    return level | (DS5_BATT_FULL if pct >= PCT_MAX else DS5_BATT_CHARGING)


@functools.lru_cache(maxsize=BATT_CACHE)
def batt_bytes(pct: int, flags: int) -> tuple[int, int, int]:
    """Return (the DSU battery code, the DS4 battery byte, the DualSense battery byte) of one battery reading.

    Memoised: every state packet (up to ~1 kHz per pad) carries the battery, and it changes a few times an hour, so the hot path
    gets the three codes from one cache hit instead of recomputing them.
    """
    return (*batt_codes(pct, flags), ds5_batt_byte(pct, flags))


def clear_slot(i: int, forget_id: bool = False) -> None:
    """Reset everything known about the pad in slot i (state, profile effects, shortcuts, latency, mouse).

    Forget_id also forgets the pad identity - for a pad that really left. The inputs are released first and once more at the end:
    a step in between that raises must not leave the game with the last buttons held until the pad is unplugged.
    """
    S.reset_state(i)
    S.alive[i] = False
    S.tp_down[i] = 0
    S.swallow[i] = False
    S.last_v[i] = None
    S.last_touch[i] = None
    S.batt_info[i] = (BATT_UNKNOWN, 0)
    S.info[i] = None
    S.seen.forget(lambda k: k[1] == i)
    _digital[i] = _pressed[i] = None   # the next state is a first one again (_on_buttons: fresh, not a boundary)
    S.set_osk(i, False)                # the on-screen keyboard lets a leaving pad go (rx_osk forgets it on its next tick)
    hotkeys.reset(i)
    master.reset(i)
    rx_latency.clear(i)                # the previous pad's latency measurements do not mix with the next one's
    with S.lock:
        S.states[i].lat = S.states[i].blat = None
    if forget_id:                      # the pad physically left - the next one in this slot will send its own ident
        rx_latency.reset_buttons(i)    # the last presses (no time limit) belonged to that pad
        S.sender_info[i] = None
        rx_minimize.reset(i)
        S.pad_kind[i] = None           # the next pad in this slot may be another kind: its padkind packet comes with its ident
        S.pad_vendor[i] = 0
        S.pad_fw[i] = 0
        S.gyro_cal[i] = None           # the gyro calibration belonged to that pad
        with S.profile_lock:
            S.pad_id[i] = None
            S.override[i] = None
            S.active[i] = S.active_key(i)
            S.remap_maps[i] = S.effective_profile(i, S.active[i])
            S.vpad_kind[i], S.vpad_game[i] = None, None    # the next pad starts as its own kind (its profile decides at ident)
    S.reset_state(i)                   # again: a PS pulse that ended in between may have recomputed the output
    mouse.reset(i)
    S.slots_touched()                  # alive / identity changed: rx_vpad and rx_haptics waits look again
    if forget_id:
        master.mouse_follows_master()  # the master left -> the mouse follows mouse_pads


def _latency(lat: Sequence[int], arr: int) -> tuple[int, int, int, int] | None:
    """Combine the measurement fields of a state2 packet with the arrival time [ns] into (arrival, phone, bt, net), or None."""
    pc_us, phone, bt = lat
    if not arr or not pc_us or phone == LAT_NONE:
        return None
    net = ((arr + S.clock.base) // 1000 - pc_us) & UINT32_MASK      # pc_us in the pong2 clock (with the offset)
    if net >= U32_HALF:          # received "before" it was sent: a clock offset error (up to half the RTT) - this is ~0
        net -= U32_WRAP
    if not -MAX_NET_US < net < MAX_NET_US:
        return None
    return arr, phone, bt, max(0, net)


def unplug(i: int) -> None:
    """The pad in slot i is gone (bye, silence): forget it and have the slot thread remove the virtual pad.

    The virtual pad goes whatever fails on the way: the exception reaches the caller after the slot has been released, so a
    broken step can neither keep a pad nobody holds plugged in nor be retried on every silence check.
    """
    try:
        rx_swap.end(_("pad się rozłączył"))  # before the virtual pad goes away: the routing and the game feedback return first
    finally:
        try:
            # the next pad in this slot (maybe another) must send its identifier - otherwise it would get the previous one's
            # profile, and if that was the master, it would switch on the console mode and the master's rights
            clear_slot(i, forget_id=True)
        finally:
            S.connected_at[i] = None
            S.want[i].clear()
            S.slots_touched()
            S.wake[i].set()


def _on_bye(i: int) -> None:
    """The sender reports that the pad disconnected: unplug the virtual pad and ignore late packets for a moment."""
    was = S.want[i].is_set() or S.alive[i]
    S.ignore_until[i] = time.monotonic() + 1.0   # late packets must not recreate it
    unplug(i)
    if was:
        print(f"Controller {i}: disconnected by sender")
        ev.info(_("{pad} rozłączony").format(pad=ev.pad_name(i)))


def _mark_alive(i: int, now: float) -> None:
    """Any packet from a pad proves it is there: refresh the silence timer and ask the slot thread for a virtual pad.

    now = time.monotonic() of the packet.
    """
    S.last_seen[i] = now
    if not S.alive[i]:
        S.alive[i] = True
        S.drop_offline(i)                        # before the first state and before the slot thread picks the virtual pad
        S.slots_touched()
        print(f"Controller {i}: data stream started")
    if not S.want[i].is_set():
        S.connected_at[i] = now                  # the pad card shows how long ago
        try:
            rx_swap.end(_("połączył się pad"))    # the swap was made for the pair that was connected then
        finally:
            S.want[i].set()   # the slot thread will create the virtual pad; set even after a failure, or every packet would retry
        rx_diag.pad_connected(i)
        ev.info(_("{pad} połączony").format(pad=ev.pad_name(i)))   # after a short silence the virtual pad stays: not a new connection
        rx_console.pad_connected(i)       # the master pad with an already known id -> auto-ON of the console mode


def _buttons_changed(i: int, dig: tuple[int, ...], inputs: tuple[int, int, int, int, int], blocked: bool) -> tuple[bool, Exception | None]:
    """Run the button-change side effects (shortcuts, master, console mode) when `dig` differs from the slot's last one.

    Returns (the change ended the Test view, the exception a side effect raised or None). The exception is handed back, not
    raised: S.last_v is already set, so the sender's repeats of this very state are dropped as "unchanged", and a release
    whose shortcut handling failed would otherwise never reach the pad (a stuck button). The caller raises it after the state
    went out.
    """
    if dig == _digital[i]:
        return False, None
    first = _digital[i] is None         # not on every gyro and stick sample (250 Hz)
    _digital[i] = dig
    try:
        return _on_buttons(i, *inputs, blocked, first), None
    except Exception as e:  # noqa: BLE001 - see above
        return False, e


def _on_state(t: int, i: int, data: bytes, arr: int, now: float) -> Exception | None:
    """A state / state2 packet (the hot path, up to ~1 kHz per pad): sticks, triggers, buttons, battery and motion.

    now = time.monotonic() at the packet's arrival; the sample time (us, s.ts) is derived from it.

    Shortcuts run only on a button change, the latency measurement only when state2 carries one.

    Returns the exception of a failed shortcut: the state itself went out, so the sender's repeats of it are still dropped.
    """
    full = BODY[t].unpack_from(data, HEADER_LEN)
    v = full[:STATE_FIELDS]
    if v == S.last_v[i]:
        return None      # a repeat (heartbeat) - nothing changed, no latency sample to compute either
    S.last_v[i] = v
    lat = _latency(full[STATE_FIELDS:], arr) if t == T_STATE2 else None
    now_us = int(now * 1_000_000)
    lx, ly, lt, rx, ry, rt, hat_x, hat_y, buttons, batt_pct, batt_flags = v[:STATE_HEAD]
    mask = buttons & MASK_ALL
    mute = bool(buttons & MUTE_BIT)         # not a remappable button: straight to the virtual DualSense's report
    batt_dsu, batt_ds4, batt_ds5 = batt_bytes(batt_pct, batt_flags)
    bi = S.batt_info[i]
    if bi[0] != batt_pct or bi[1] != batt_flags:     # changes a few times an hour: no new tuple per packet
        S.batt_info[i] = (batt_pct, batt_flags)
    hx, hy = max(-1, min(1, hat_x)), max(-1, min(1, hat_y))
    dig = (mask, hx, hy, lt >> 5, rt >> 5)   # triggers to 1/8 precision (the trigger hysteresis in the console mode)
    btn = (mask, hx, hy, lt >= TRIG_ON, rt >= TRIG_ON)
    blocked = S.states[i].blocked    # the Test view: the game gets a neutral state, shortcuts and the master do not work
    if S.states[i].osk and now > S.osk_until[i]:     # the keyboard's window stopped refreshing its hold: the pad is free again
        S.set_osk(i, False)
        print(f"Controller {i}: on-screen keyboard did not renew its hold - controller released")
    measured = not blocked or testmode.latency_probe    # the self-test measures the path with the output still blocked
    pressed = (lat is not None and measured and _pressed[i] is not None   # the first state after connecting
               and btn != _pressed[i])                                       # is not a press
    _pressed[i] = btn
    unblocked, side_effect_error = _buttons_changed(i, dig, (mask, hx, hy, lt, rt), blocked)
    if unblocked:
        blocked = False
    with S.lock:
        s = S.states[i]
        s.raw = (mask, hx, hy, lt, rt)
        s.mute = mute
        s.fwd = hotkeys.forward(i, mask, hx, hy)
        s.rawst = (lx, ly, rx, ry)
        if (p := S.probe[i]) is not None and len(p) < MAX_PROBE:   # drift measurement (rx_drift)
            p.append(s.rawst)
        s.acc, s.gyro = v[STATE_ACC], v[STATE_GYRO]      # before recompute - the gyro affects the right stick / the mouse
        S.recompute(s, S.remap_maps[i])
        s.batt_dsu, s.batt_ds4, s.batt_ds5 = batt_dsu, batt_ds4, batt_ds5
        s.ts = now_us         # the arrival time of the sample - better for DSU than the packet build time (jitter)
        if s.lat is None and measured:   # measuring the oldest change waiting for a report (rx_vpad - HIDMaestro)
            s.lat = lat
        if pressed and s.blat is None:   # separately: the oldest waiting button / trigger change
            s.blat = lat
        s.ver += 1
        gyro = s.gyro_vel                 # read with this state (a reference, nothing allocated): see S.set_remap
    S.notify(i)
    if gyro:
        S.gyro_wake.set()
    return side_effect_error


def _on_buttons(i: int, mask: int, hx: int, hy: int, lt: int, rt: int, blocked: bool, first: bool = False) -> bool:
    """A button / D-pad / trigger change: the pairing challenge, the Test view exit, shortcuts, master, console mode, minimise.

    first = the slot's first state since it was cleared (a pad connected): the shortcuts already start as after a connection
    (clear_slot reset them), so a Test view boundary or a keyboard hold that happened before this pad is not replayed onto it.
    Replayed, it restarted them "kept" from the cleared state, and a PS held since the pad was switched on became a new press
    (the long-PS action: Game Bar / Big Picture).

    Returns:
        True when the change ended the Test view (the master's Options + Create, also from the pad under test): the inputs
        have already been swallowed and the slot is no longer blocked.
    """
    if first:
        _osk_seen[i] = S.states[i].osk
        testmode.forget(i, mask)
    if rx_pairing.on_buttons(i, mask):  # the receiver's pairing challenge (the slot is blocked meanwhile): nothing else
        return False
    testmode.sync(i)                    # the Test view opened / closed - the slot's shortcuts start from a clean state
    if testmode.on_state(i, (mask, hx, hy, lt, rt)):
        return True
    osk = S.states[i].osk
    if osk != _osk_seen[i]:             # the keyboard took / gave back the pad: shortcuts start from what is held now
        _osk_seen[i] = osk
        hotkeys.reset(i, keep=True)
        master.reset(i, keep=True)
        rx_console.resync(i)
        rx_minimize.reset(i)
    if osk:                             # the keyboard owns the pad (rx_osk reads its raw state): no shortcuts, no console mode
        return False
    if not blocked and testmode.shortcuts_on():        # the Test view: no pad's shortcuts work
        hotkeys.on_state(i, mask, hx, hy)          # PS shortcuts first (a new PS press), then the master,
        master.on_state(i, mask, hx, hy, lt, rt)   # which may mark that PS as used in a combination
        rx_console.on_state(i, mask, hx, hy, lt, rt)
        rx_minimize.on_state(i, mask, hx, hy, lt, rt)
    return False


def _on_touch(i: int, data: bytes) -> None:
    """Touchpad finger positions (two fingers); in the mouse mode they are only remembered, the pointer comes from T_MOUSE."""
    v = ST_TOUCH.unpack_from(data, HEADER_LEN)
    if v == S.last_touch[i]:
        return
    S.last_touch[i] = v
    testmode.touched(i)                 # a touchpad capture of the Test view ends after a while without a touch
    touch = ((v[0] & 1, v[1], min(v[2], TOUCH_MAX_X), min(v[3], TOUCH_MAX_Y)),
             (v[4] & 1, v[5], min(v[6], TOUCH_MAX_X), min(v[7], TOUCH_MAX_Y)))
    with S.lock:
        s = S.states[i]
        s.touch = touch
        if not S.mouse_mode[i]:   # in the mouse mode the touch is only remembered
            s.ver += 1
    if not S.mouse_mode[i]:
        S.notify(i)
    elif testmode.capturing(i):
        rx_ptp.release(i)               # the capture freezes the cursor: the driver's touchpad sees no finger
    else:
        rx_ptp.touch(i, touch)


def _on_click(i: int, data: bytes) -> None:
    """The touchpad click: PS + click toggles the mouse mode, otherwise it is a mouse button or the DS4 touchpad press."""
    raw = data[HEADER_LEN]                       # 0 = released, 1 = click, 2 = a two-finger click (right button)
    down = raw if raw <= CLICK_TWO_FINGERS else CLICK_PRESSED
    if down == S.tp_down[i]:
        return
    S.tp_down[i] = down
    S.states[i].rtp = down          # the Test view: the click is visible in the mouse mode and under the lock too
    testmode.touched(i)
    if S.states[i].blocked or S.states[i].osk:     # Test view / on-screen keyboard: the mouse only, no shortcuts
        _click_blocked(i, down)
        return
    shortcuts = testmode.shortcuts_on()           # the Test view: a click stays a click, no shortcuts
    if down and shortcuts:
        rx_console.on_touch_click(i)
        if rx_minimize.on_touch_click(i) and S.mouse_mode[i]:   # a double click with the console mode on = minimise the game
            S.swallow[i] = True         # the click that fired it is not a mouse press (its release is swallowed too)
            return
        if S.states[i].raw[0] & PS_BIT:     # PS + touchpad click = a mode change (raw PS)
            _toggle_mouse_mode(i)
            return
    if not down and S.swallow[i]:
        S.swallow[i] = False
        return
    if S.mouse_mode[i]:
        if not testmode.capturing(i):          # the Test view (lock off): a captured touchpad does not click
            _mouse_click(i, down)
    else:
        with S.lock:
            S.states[i].tp = bool(down)
            S.states[i].ver += 1
        S.notify(i)


def _click_blocked(i: int, down: int) -> None:
    """A click while the slot is blocked (Test view) or held by the keyboard: only the mouse works, the game state is kept."""
    S.swallow[i] = False
    if S.mouse_mode[i]:
        if not testmode.capturing(i):      # the Test view: the touchpad mouse still operates the window,
            _mouse_click(i, down)          # only the "Test touchpad" capture freezes it
        return
    # the live state also under the lock (the game gets a neutral report anyway): a click held before the test
    # and released during it stayed "pressed" in the state - after the test the game saw a pressed touchpad
    # until it was clicked once more (the sender's repeats are rejected by the comparison with tp_down)
    with S.lock:
        S.states[i].tp = bool(down)


def _mouse_click(i: int, down: int) -> None:
    """A mouse-mode click; its release may reopen a keyboard closed by hand (the click leaves the focus where it was)."""
    mouse.mouse_button(i, down)
    if not down:
        rx_osk_focus.clicked()


def _toggle_mouse_mode(i: int) -> None:
    """PS + touchpad click: switch the touchpad between the mouse and the game's touchpad (the release is swallowed)."""
    S.swallow[i] = True
    hotkeys.mark_used(i)
    if not master.check(i, "mouse"):
        return
    mouse.set_mode(i, not S.mouse_mode[i])
    F.pulse(i, "mouse" if S.mouse_mode[i] else "ds4")
    print(f"Controller {i}: touchpad -> {'MOUSE' if S.mouse_mode[i] else 'DS4 touch'} mode")


def _on_mouse(i: int, data: bytes) -> None:
    """Relative pointer movement from the touchpad (only meaningful in the mouse mode).

    It works in the Test view too, so the window can be operated with the master's touchpad; only the Test panel's
    "Test touchpad" capture freezes the cursor (the activity still keeps that capture alive).
    """
    if S.mouse_mode[i]:
        if testmode.capturing(i):
            testmode.touched(i)
            return
        dx, dy, fl = ST_MOUSE.unpack_from(data, HEADER_LEN)
        mouse.mouse_rel(i, dx, dy, fl)
        if fl & (MOUSE_TAP | MOUSE_TAP_RIGHT):
            rx_osk_focus.clicked()


def _on_ident(i: int, data: bytes) -> None:
    """The pad's identity (its id): a new pad in the slot switches the per-pad profile and may enable the console mode."""
    raw = BODY[T_IDENT].unpack_from(data, HEADER_LEN)[0].rstrip(b"\0").decode("ascii", "replace")
    pid = pad_ident(raw) if raw else ""   # never "@" (game profile keys are "<pad>@<game.exe>"): anything odd becomes a hash
    if pid and pid != S.pad_id[i]:
        with S.profile_lock:              # the game thread (set_game) must not recompute the profile halfway through a pad change
            S.pad_id[i] = pid
            S.override[i] = known.active(pid) or None    # the profile chosen by hand for this pad earlier (checked by active_key)
            try:
                S.reload_profile(i)
            except Exception:
                S.pad_id[i] = None        # not taken over: the sender's next ident (every few heartbeats) tries again
                raise
            _remember(i)
        S.slots_touched()                 # rx_haptics waits for the identity of a pad that just connected
        rx_console.pad_connected(i, ident=True)   # a new pad in the slot - if it is the master, auto-ON of the console mode
        master.mouse_follows_master()  # touchpad as a mouse: the master pad (it may have just arrived or changed slot)
        n = S.profile_changes(i)
        print(f"Controller {i}: id {pid}, profile {S.profile_label(S.active[i])}"
              + (f" ({n} changes)" if n else ""))
        ev.info(_("{pad}: pad {id}").format(pad=ev.pad_name(i), id=pid))


def _remember(i: int) -> None:
    """Record the slot's pad (id and kind, whichever of the two packets came first) in the known pads (rx_known)."""
    if pid := S.pad_id[i]:
        kind = S.pad_kind[i]
        known.remember(pid, kind[0] if kind else None, S.pad_vendor[i] or None)


def _on_padkind(i: int, data: bytes) -> None:
    """What kind of pad is in the slot (DualSense / DualShock 4 / Xbox / other): the virtual pad is chosen to match (rx_vpad)."""
    family, features, vendor, product, firmware = BODY[T_PADKIND].unpack_from(data, HEADER_LEN)
    kind = (family, features)
    S.pad_fw[i] = firmware            # 0 = the sender could not read it (the Details view shows it)
    S.pad_vendor[i] = vendor          # a Nintendo pad is "other" by family: the vendor tells its labels (the pairing sequence)
    if kind != S.pad_kind[i]:
        S.pad_kind[i] = kind
        _remember(i)
        S.slots_touched()             # rx_vpad.wait_kind
        print(f"Controller {i}: pad kind {family}, features {features:#x}, usb {vendor:04x}:{product:04x}")
        ev.info(_("{pad}: rodzaj pada: {kind}").format(pad=ev.pad_name(i), kind=pad_kind_name(family)))
        S.wake[i].set()               # the slot thread re-checks which virtual pad this pad needs


def pad_kind_name(family: int) -> str:
    """The name of a pad family for the log and the window."""
    return {PK_DS4: "DualShock 4", PK_XBOX: "Xbox", PK_OTHER: _("inny pad")}.get(family, "DualSense")


def _on_version(i: int, data: bytes) -> None:
    """The sender's version, the rumble methods it found and the reason for the choice - logged once per change."""
    v = BODY[T_VERSION].unpack_from(data, HEADER_LEN)
    if v != S.sender_info[i]:
        old = S.sender_info[i]
        S.sender_info[i] = v
        S.slots_touched()                 # rx_haptics waits for the version (the pad's capabilities)
        print(f"Controller {i}: sender v{v[0]}, rumble methods {v[1]}, reason {v[2]}")
        if v[0] != SENDER_VERSION and (old is None or old[0] != v[0]):
            print(f"Controller {i}: the sender speaks protocol v{v[0]}, this receiver v{SENDER_VERSION} - update both sides")
            ev.warn(_("{pad}: nadajnik w innej wersji (v{tx}, odbiornik v{rx}) - kliknij Aktualizuj").format(
                pad=ev.pad_name(i), tx=v[0], rx=SENDER_VERSION))


def _on_info(i: int, data: bytes) -> None:
    """The sender's periodic health report: round trip [0.1 ms], pad and motion rates."""
    rtt, pad_hz, motion_hz = ST_INFO.unpack_from(data, HEADER_LEN)
    S.info[i] = (None if rtt == RTT_NONE else rtt / 10, pad_hz, motion_hz, time.monotonic())


# Per-pad packet types other than the state packets, which have their own fast path in handle().
_HANDLERS: Final[dict[int, Callable[[int, bytes], None]]] = {
    T_TOUCH: _on_touch, T_CLICK: _on_click, T_MOUSE: _on_mouse, T_IDENT: _on_ident, T_PADKIND: _on_padkind, T_VERSION: _on_version,
    T_INFO: _on_info}


def handle(t: int, i: int, data: bytes, arr: int = 0, now: float | None = None) -> None:
    """A packet from the sender for slot i; arr = the arrival time (perf_counter_ns) - for latency measurement.

    now = time.monotonic() taken by the receive loop for this packet (None = read it here, for callers outside the loop):
    one clock read serves the silence timer and the state's sample time.
    """
    if t == T_BYE:   # the sender: the pad disconnected -> unplug the virtual pad
        _on_bye(i)
        return
    if now is None:
        now = time.monotonic()
    _mark_alive(i, now)
    if t in STATES:
        try:
            failed = _on_state(t, i, data, arr, now)
        except Exception:
            S.last_v[i] = None      # not handled: the sender's repeat of this very state must not be dropped as "unchanged"
            raise
        if failed is not None:
            raise failed            # reported by the network loop (rate limited), after the state went out
    elif t == T_CALRES:
        on_calres(i, data)
    elif (handler := _HANDLERS.get(t)) is not None:
        handler(i, data)


def on_calres(i: int, data: bytes) -> None:
    """The sender's answer to a gyro calibration -> S.gyro_cal (the window); the calibration result goes to the log too."""
    v = BODY[T_CALRES].unpack_from(data, HEADER_LEN)
    prev = S.gyro_cal[i]
    cur = (v[0], v[1], v[2:5], v[5:8], v[8], time.monotonic())
    S.gyro_cal[i] = cur
    if prev is not None and prev[:5] == cur[:5]:
        return                          # a repeat (the command goes 3x - so does the answer)
    if v[0] == CAL_OK:
        print(f"Controller {i}: gyro calibrated, bias {list(v[2:5])}")
        ev.info(_("{pad}: żyroskop skalibrowany").format(pad=ev.pad_name(i)))
    elif v[0] == CAL_MOVED:
        print(f"Controller {i}: gyro calibration rejected - pad was moving")
        ev.warn(_("{pad}: kalibracja żyroskopu przerwana - pad się ruszał").format(pad=ev.pad_name(i)))
