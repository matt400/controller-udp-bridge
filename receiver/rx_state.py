"""Receiver: the shared pad state. Modules use it as `S.xxx` (the lists are created in init())."""
from __future__ import annotations

import threading
import time
import traceback
from collections.abc import Callable
from typing import Any, Final, Literal

import rx_access
import rx_events as ev
import rx_padcal
from proto import EpochClock, SeqFilter
from rx_buttons import VPAD_AUTO, apply_remap, apply_sticks, input_pressed, is_game_key, profile_size
from rx_padstate import PadState
from rx_config import C, keyless
from rx_i18n import _
from rx_gstick import drive_state
from rx_buttons import RemapStore
from rx_shape import Profile, gyro_mouse_velocity, gyro_rates, gyro_stick, merge_triggers, shape_stick, shape_trigger


lock = threading.Lock()
profile_lock = threading.RLock()            # profile choice (game / editor / shortcuts / ident) from several threads

# The slot threads wait for each other while virtual pads are plugged (rx_vpad: lower slots first, the padkind packet, the next
# connection) and for a pad's identity (rx_haptics). They wait on this condition instead of polling: everything their waits look
# at - want, plugged, connected_at, alive, pad_id, pad_kind, sender_info, stop, rx_vpad's own holding / gen / failures - calls
# slots_touched() when it changes. Only transitions notify (a state packet that finds the pad already there does not).
slots_changed = threading.Condition()


def slots_touched() -> None:
    """Wake every thread waiting in wait_slots(), and every slot thread's S.wake: something they look at has changed.

    A plugged slot sleeps on its S.wake (rx_vpad._pump), so it re-checks whether it is still needed and of the right kind at
    once; the cost is one extra report per slot change, which is rare (a pad connects / leaves, a setting changes).
    """
    with slots_changed:
        slots_changed.notify_all()
    for w in wake:
        w.set()


def wait_slots(ready: Callable[[], Any], timeout: float | None = None) -> Any:
    """Wait until ready() returns something truthy (it is returned) or the timeout passes (ready()'s last value).

    ready() is checked under the condition, so a change between the check and the wait cannot be missed: slots_touched() has
    to take the same lock to notify. ready() must not take other locks a notifier may hold.
    """
    end = None if timeout is None else time.monotonic() + timeout
    with slots_changed:
        while True:
            r = ready()
            if r:
                return r
            left = None if end is None else end - time.monotonic()
            if left is not None and left <= 0:
                return r
            slots_changed.wait(left)


class SlotEvent(threading.Event):
    """A threading.Event that also wakes wait_slots() when it changes (S.want, S.stop)."""

    def set(self) -> None:
        """Set the flag; a real change notifies the slot waiters."""
        if not self.is_set():
            super().set()
            slots_touched()

    def clear(self) -> None:
        """Clear the flag; a real change notifies the slot waiters."""
        if self.is_set():
            super().clear()
            slots_touched()


stop = SlotEvent()
restart: bool | Literal["admin"] = False    # True = after a clean shutdown start the receiver again (saving settings in the window);
# "admin" = the same as administrator (UAC - HIDMaestro)
seen = SeqFilter(1.0)                      # dropping late / duplicated packets
MACS: Final = [bytes([0, 2, 3, 4, 5, 6 + s]) for s in range(5)]
SENDER_TIMEOUT: Final = 3.0                       # silence longer than this (12 pings) = the sender is offline

peer: tuple[str, int] | None = None   # address of the last sender (for feedback / pong)
peer_since = 0.0                       # monotonic time S.peer last changed (rx_pairing refuses to pair with a brand new one)
clock = EpochClock()     # the PC clock in pong2, in v3 tokens and in latency samples (a random offset per process)
sender_build: tuple[str, int, int, float] | None = None   # (commit, commit time, update state UPD_*, receive time) from build
sender_update_msg = ""  # the reason for the last sender update failure (the updmsg packet)
sender_batt: tuple[int, bool] | None = None   # (percent, charging) of the sender device's battery (build3); None = it has none
sender_cfg: dict[str, Any] = {}  # name -> rx_sender_cfg.Row: the sender's settings as it last reported them (cfgval)
sender_cfg_result: int | None = None  # None = no answer yet, CFGR_OK, or why the sender refuses (no key / not v3 / switched off)
sender_cfg_gen = 0                    # grows with every cfgval - the Sender tab refreshes when it changes
sender_cfg_count: int | None = None   # how many settings the sender knows (from CFGF_LAST); None = not known
sender_wol: tuple[str, str] | None = None   # (the PC's MAC, broadcast) the sender's Wake-on-LAN will use (build3); None = unknown
last_pkt = 0.0     # when the last valid packet arrived - for the online indicator
store: RemapStore              # the remap profiles (set by init; reading it earlier is a bug, so there is no placeholder)
dsu_wake = threading.Event()
dsu_active = False              # the DSU server has subscribers - without them state changes do not wake it (rx_dsu)
gyro_wake = threading.Event()   # wakes the gyro mouse thread (rx_gyro)
game: str | None = None         # the foreground program (lower case, e.g. "eldenring.exe") or None
profile_game: str | None = None # the program whose profile applies: the foreground one or the game this window covers (rx_games)
link_loss: float | None = None  # packet loss from the sender in the last second [%] (None = no data)

# Per-pad state, one entry per slot. The lists are empty until init() builds them with C.NUM_PADS entries (a few listeners
# that can fire earlier check `if S.states`).
states: list[PadState] = []             # the live state (rx_padstate)
_neutral: list[PadState] = []           # per slot: the neutral state a blocked slot gives the game (output())
wake: list[threading.Event] = []        # wakes the slot thread after a state change
want: list[SlotEvent] = []              # set = the virtual pad should exist
plugged: list[bool] = []                # the virtual pad is plugged in
last_seen: list[float] = []             # when the pad last sent a packet (monotonic)
connected_at: list[float | None] = []   # when the pad connected (monotonic; None = not connected) - the pad card shows how long ago
alive: list[bool] = []                  # the pad is sending
ignore_until: list[float] = []          # mute a slot until then (after a bye packet)
mouse_mode: list[bool] = []             # the touchpad drives the mouse
tp_down: list[int] = []                 # the last touchpad click value (0 / 1 / 2)
swallow: list[bool] = []                # the next touchpad release belongs to a shortcut
last_v: list[tuple[Any, ...] | None] = []         # the last state packet - repeats are skipped
last_touch: list[tuple[Any, ...] | None] = []     # the last touch packet
batt_info: list[tuple[int, int]] = []   # (percent, flags) for the window
pad_id: list[str | None] = []           # the pad identifier from the ident packet
remap_maps: list[Profile] = []          # the normalised button map in use
override: list[str | None] = []         # a profile chosen by hand, None = automatic
auto_off: set[str] = set()              # game profile keys that do not switch on by themselves any more in this run (Undo in the notice)
ghost: list[str | None] = []            # the offline pad (its MAC) shown in a slot nobody uses; rx_known.refresh_ghosts hands them out
active: list[str] = []                  # the profile key in use
info: list[tuple[Any, ...] | None] = []           # (ping ms | None, pad Hz, motion Hz, time)
pps: list[float] = []                   # state packets per second
sender_info: list[tuple[Any, ...] | None] = []    # (sender version, rumble ways, reason); None = not received yet
probe: list[list[tuple[int, ...]] | None] = []           # drift measurement samples (lx, ly, rx, ry) or None
gyro_cal: list[tuple[Any, ...] | None] = []       # the last calres packet
pad_kind: list[tuple[int, int] | None] = []   # (family PK_*, features PF_*) from the padkind packet; None = not known yet (a DualSense)
pad_fw: list[int] = []                # the pad's firmware version from the padkind packet (0 = not known)
pad_vendor: list[int] = []              # the pad's USB vendor id from the padkind packet (0 = not known): tells a Nintendo pad apart
osk_until: list[float] = []             # the on-screen keyboard holds the slot until then (monotonic); rx_osk refreshes it on
                                        # every tick, the network thread releases a slot whose time ran out (rx_padin)
vpad_kind: list[str | None] = []        # the virtual pad kind a profile asked for, None = follows the pad (sync_vpad)
vpad_game: list[str | None] = []        # the game whose profile asked for it (None = a pad profile): kept while that game runs
# rx_games: whether the foreground program is not a game (desktop, launcher, this window). Leaving a game for one of those
# keeps its virtual pad kind: unplugging the Xbox pad on every alt-tab would take the controller away from the game.
def _never() -> bool:
    """The default of not_in_game before rx_games installs the real check."""
    return False


not_in_game: Callable[[], bool] = _never


def new_state() -> PadState:
    """Return a neutral pad state: sticks centred, nothing pressed, no motion or touch."""
    return PadState()


def init(store_: RemapStore) -> None:
    """Create the per-slot lists for C.NUM_PADS pads and bind the remap store."""
    global states, wake, want, plugged, last_seen, connected_at, alive, ignore_until, mouse_mode
    global tp_down, swallow, last_v, last_touch, batt_info, pad_id, remap_maps, store
    global override, ghost, active, info, pps, sender_info, probe, gyro_cal, pad_kind, pad_vendor, pad_fw, _neutral, osk_until
    global vpad_kind, vpad_game
    n = C.NUM_PADS
    store = store_
    states = [new_state() for _ in range(n)]
    _neutral = [new_state() for _ in range(n)]
    wake = [threading.Event() for _ in range(n)]     # wakes the pad thread after a state change
    want = [SlotEvent() for _ in range(n)]           # set = the virtual pad should exist (a change wakes wait_slots)
    plugged = [False] * n                            # the slot's virtual pad is plugged in (HIDMaestro)
    last_seen = [0.0] * n
    connected_at = [None] * n
    alive = [False] * n
    ignore_until = [0.0] * n                         # a short "mute" of the slot after a bye packet
    mouse_mode = [i in C.MOUSE_PADS and not keyless() for i in range(n)]   # no mouse without a key (rx_master.KEY_FEATURES)
    tp_down = [0] * n                                # the last touchpad click value (0/1/2)
    swallow = [False] * n
    last_v = [None] * n                              # the last state / touch packet - repeats are skipped
    last_touch = [None] * n
    batt_info = [(255, 0)] * n                       # (%, flags) - for the window
    pad_id = [None] * n                              # pad identifier from the ident packet
    active = [store.key_for(None, i) for i in range(n)]   # the profile key in use
    remap_maps = [store.get(k) for k in active]
    override = [None] * n                            # a profile chosen manually (PS + d-pad), None = automatic
    auto_off.clear()
    ghost = [None] * n                               # no offline pads until rx_known.refresh_ghosts
    info = [None] * n                                # (ping ms | None, pad Hz, motion Hz, time) from the info packet
    pps = [0.0] * n                                  # state packets per second
    sender_info = [None] * n                         # (sender version, rumble ways, reason) from the version packet; None = not yet
    probe = [None] * n                               # drift measurement (rx_drift): a list of samples (lx, ly, rx, ry) or None
    gyro_cal = [None] * n                            # the last calres packet: (state, flags, saved, current, time, received)
    pad_kind = [None] * n                            # the padkind packet: (family, features); None = not known yet - a DualSense
    pad_vendor = [0] * n                             # the padkind packet: the USB vendor id (0 = not known)
    pad_fw = [0] * n                                 # the padkind packet: the pad's firmware version (0 = not known)
    osk_until = [0.0] * n                            # the on-screen keyboard's hold on the slot (rx_osk)
    vpad_kind = [None] * n
    vpad_game = [None] * n


RESTART_PAUSE_STEP_S: Final = 0.2            # the pause before restarting a failed thread grows by this much per error ...
RESTART_PAUSE_MAX_S: Final = 5.0              # ... up to this
STABLE_S: Final = 60.0                            # a thread ran this long without an error -> the next error is counted from scratch


def run_forever(name: str, fn: Callable[..., None], *args: Any) -> None:
    """Run a background thread loop whose unexpected exception does not disable it for good.

    The error is printed (the first one with a full trace) and the loop starts again after a moment. It ends when fn
    returns on S.stop. The error counter resets after STABLE_S of calm work - rare errors do not grow into a 5 s pause
    (network thread: 5 s without pads).
    """
    errors = 0
    while not stop.is_set():
        t0 = time.monotonic()
        try:
            fn(*args)
            return
        except Exception as e:  # noqa: BLE001 - the whole point: a thread loop must survive any bug
            if time.monotonic() - t0 >= STABLE_S:
                errors = 0
            errors += 1
            if errors == 1:
                print(f"{name} thread error - restarting:\n{traceback.format_exc()}")
            else:
                print(f"{name} thread error #{errors} - restarting: {e!r}")
            # the window's event log too: an autostart runs pythonw, where print may reach no file at all
            ev.error(_("Wątek {name} uległ awarii i startuje ponownie: {err}").format(name=name, err=repr(e)))
            stop.wait(min(RESTART_PAUSE_MAX_S, RESTART_PAUSE_STEP_S * errors))


def start_thread(name: str, fn: Callable[..., None], *args: Any) -> threading.Thread:
    """Start a daemon thread running fn under run_forever and return it."""
    t = threading.Thread(target=run_forever, args=(name, fn, *args), name=name, daemon=True)
    t.start()
    return t


def sender_online(now: float | None = None) -> bool:
    """Tell whether a packet from the sender arrived within SENDER_TIMEOUT."""
    return (now or time.monotonic()) - last_pkt < SENDER_TIMEOUT


# rx_vpad.push: a report to the virtual pad at once in the changing thread (without rx_vpad - only a wake-up)
push: Callable[[int], None] | None = None
# rx_feedback: a new slot profile -> send the trigger resistance at once (without waiting for the loop)
on_remap: Callable[[], None] | None = None


def notify(i: int) -> None:
    """A change of slot i state: a virtual pad report at once (rx_vpad.push), the DSU server sends from its own thread."""
    if push is not None:
        push(i)
    else:
        wake[i].set()
    # without DSU clients: no ~1000 empty wake-ups/s of the DSU thread (it fought the network thread for the GIL)
    if dsu_active:
        dsu_wake.set()


def recompute(s: PadState, prof: Profile) -> None:
    """Recompute the output state from the raw inputs according to the profile; call under lock.

    The steps: accessibility mode (physical sticks) -> button remap -> stick swap / inversion -> stick and trigger shaping
    -> gyro.
    """
    tun, g = prof["tuning"], prof["gyro"]
    lt, rt = s.raw[3:5]
    fwd_mask, fwd_hx, fwd_hy = s.fwd
    s.mask, s.hx, s.hy, lt, rt = apply_remap(prof["buttons"], fwd_mask, fwd_hx, fwd_hy, lt, rt)
    s.lt, s.rt = shape_trigger(lt, tun.get("l2")), shape_trigger(rt, tun.get("r2"))
    st = s.rawst
    if acc := prof.get("access"):           # only while the pad's accessibility mode is on (rx_padcal.apply_corrections)
        st = rx_access.apply(acc, st, s.ast)
    s.ast = st
    lx, ly, rx, ry = apply_sticks(prof["sticks"], *st)
    lx, ly = shape_stick(lx, ly, tun.get("left"))
    rx, ry = shape_stick(rx, ry, tun.get("right"))
    s.gyro_on = (bool(g) and g["mode"] != "off" and not s.blocked and not s.osk
                    and (g["hold"] == "always" or input_pressed(g["hold"], *s.raw)))
    s.gyro_vel = None
    if s.gyro_on:
        rates = gyro_rates(s.gyro, g, C.GYRO_RES)
        if g["mode"] == "stick":
            rx, ry = gyro_stick(rx, ry, rates, g)
        elif not keyless():                 # no mouse without a key (rx_master.KEY_FEATURES), the gyro one included
            vel = gyro_mouse_velocity(rates, g)
            s.gyro_vel = vel if vel[0] or vel[1] else None       # a pad at rest: the mouse thread sleeps (rx_gyro)
    s.lx, s.ly, s.rx, s.ry = lx, ly, rx, ry
    if s.gs is not None:          # pad tilt takes over the chosen input (after the remap and shaping)
        drive_state(s, s.gs)


def set_remap(i: int, prof: Profile) -> None:
    """Set the profile of slot i and immediately recompute the current state from the raw inputs.

    Whether the gyro mouse has to wake is read with the recomputed state, under the lock: the network thread recomputes
    gyro_vel on every packet, so read after the lock it could belong to a newer state than the one this change produced.
    """
    with lock:
        remap_maps[i] = prof
        s = states[i]
        recompute(s, prof)
        s.ver += 1
        gyro = bool(s.gyro_vel)
    notify(i)
    if gyro:
        gyro_wake.set()
    if on_remap is not None:
        on_remap()


def profile_key(i: int) -> str:
    """The profile key of a pad (without a game).

    A slot nobody uses can stand for an offline pad (``ghost``): its profiles are edited and chosen there like a connected
    pad's. A slot with a pad coming up never does - the pad's first packets must not run through another pad's profile.
    """
    offline = None if alive[i] or want[i].is_set() else ghost[i]
    return store.key_for(pad_id[i] or offline, i)


def game_key(base: str, exe: str) -> str:
    """The game profile key "<pad>@<game.exe>"."""
    return f"{base}@{exe}"


def profile_label(key: str) -> str:
    """The label of a profile key: the game executable for a game profile, "default" otherwise."""
    return key.split("@", 1)[1] if "@" in key else "default"


def active_key(i: int) -> str:
    """The profile to use: manually chosen > the profile of the game played (profile_game, unless undone: auto_off) > the pad profile."""
    base = profile_key(i)
    chosen = override[i]
    if chosen and chosen in store.keys_for(base):
        return chosen
    if profile_game and C.GAME_PROFILES and store.has(key := game_key(base, profile_game)) and key not in auto_off:
        return key
    return base


def effective_profile(i: int, key: str, drift: bool = True) -> Profile:
    """Return the profile to use on a pad.

    A game profile inherits from the pad profile the trigger effects and the feedback overrides it does not set itself (the
    other parts of a game profile replace the pad profile as a whole, as before); this pad's stick drift correction (rx_padcal)
    works in every profile as a minimum deadzone and so does its accessibility mode, which reshapes the physical sticks before
    the profile (drift=False - without both: the number of profile changes).
    """
    prof = store.get(key)
    base = profile_key(i)
    if key != base:
        pad = store.get(base)
        prof["triggers"] = merge_triggers(pad["triggers"], prof["triggers"])
        prof["feedback"] = {**pad.get("feedback", {}), **prof.get("feedback", {})}
        if "vpad" in pad and "vpad" not in prof:     # a pad whose profile fixes the virtual pad kind keeps it in its game profiles
            prof["vpad"] = pad["vpad"]
    return rx_padcal.apply_corrections(prof, base) if drift else prof


_changes: dict[int, tuple[tuple[int, int, str, str], int]] = {}      # slot -> (what the count was computed for, the count)


def profile_changes(i: int) -> int:
    """Return the number of changes of the profile in use (pad card, log), without the drift correction (not part of the profile).

    Cached: the pad card asks on every refresh, and building the effective profile copies and merges profile dicts. The count
    only depends on the store (its version counts every change), the profile in use and the pad's profile key.
    """
    token = (id(store), store.version, active[i], profile_key(i))
    hit = _changes.get(i)
    if hit is not None and hit[0] == token:
        return hit[1]
    n = profile_size(effective_profile(i, active[i], drift=False))
    _changes[i] = (token, n)
    return n


NEUTRAL_OUT: Final = PadState()   # a neutral state (the first report of a new virtual pad); never mutated


def output(i: int) -> PadState:
    """Return the state of a slot for the game (virtual pad report, DSU); call under lock and use it before releasing the lock.

    A blocked slot (Test view) or one the on-screen keyboard drives = a neutral state: released buttons, sticks centred, no
    motion and touch; battery and sample time as they really are. It is a per-slot object that is reused (no allocation
    per report).
    """
    s = states[i]
    if not (s.blocked or s.osk):
        return s
    return s.neutral_of(_neutral[i])


def set_blocked(i: int, on: bool) -> bool:
    """Make the slot output to the game neutral (on) or live again (Test view).

    Returns:
        True when it changed.
    """
    with lock:
        s = states[i]
        if s.blocked == on:
            return False
        s.blocked = on
        recompute(s, remap_maps[i])
        s.lat = s.blat = None
        s.ver += 1
        gyro = bool(s.gyro_vel)             # read with the state it belongs to (see set_remap)
    notify(i)
    if gyro:
        gyro_wake.set()
    return True


def set_osk(i: int, on: bool, until: float = 0.0) -> bool:
    """The on-screen keyboard takes slot i (on, held until `until`) or gives it back to the game.

    Like set_blocked, but its own flag: the Test view and pairing never lift the keyboard's hold, nor the keyboard theirs.

    Returns:
        True when it changed.
    """
    osk_until[i] = until
    with lock:
        s = states[i]
        if s.osk == on:
            return False
        s.osk = on
        recompute(s, remap_maps[i])
        s.lat = s.blat = None
        s.ver += 1
        gyro = bool(s.gyro_vel)
    notify(i)
    if gyro:
        gyro_wake.set()
    return True


def reload_profile(i: int) -> bool:
    """Set the profile per active_key().

    Returns:
        True when the profile key changed.
    """
    with profile_lock:
        key = active_key(i)
        changed, active[i] = key != active[i], key
        prof = effective_profile(i, key)
        set_remap(i, prof)
        sync_vpad(i, prof, profile_label(key) if is_game_key(key) else None)
        return changed


def drop_offline(i: int) -> None:
    """A pad comes up in a slot that stood for an offline pad: its packets must not run through that pad's profile.

    The slot's profile, manual choice and virtual pad kind go back to those of a pad that has not said who it is yet (its ident
    follows). Call it with alive[i] already set. ghost[i] itself stays: rx_known.refresh_ghosts clears it and tells the window.
    """
    if ghost[i] is None or pad_id[i] is not None:
        return
    with profile_lock:
        override[i] = None
        vpad_kind[i], vpad_game[i] = None, None     # before the reload: sync_vpad may keep a kind that belongs to a game
        reload_profile(i)


def sync_vpad(i: int, prof: Profile, from_game: str | None) -> None:
    """Make the slot's virtual pad the kind the profile in use asks for (call under profile_lock).

    Some games read only XInput pads, which a virtual DualSense is not; their profile can ask for an Xbox 360 pad instead
    (rx_vpad.virtual_family re-plugs the slot when this changes), or fix a DualSense / DualShock 4 whatever pad is held.
    Switching away from such a game to a program that is not a game keeps the kind - otherwise every alt-tab would unplug the
    game's controller; it goes back when another game comes to the front, when the game exits (release_vpad) or when the pad
    leaves.
    """
    new, owner = prof.get("vpad"), from_game
    if new == VPAD_AUTO:                    # a game profile that explicitly follows the pad: no kind to keep over an alt-tab
        new, owner = None, None
    elif new is None:
        if vpad_kind[i] and vpad_game[i] is not None and not_in_game():
            return
        owner = None
    changed = new != vpad_kind[i]
    vpad_kind[i], vpad_game[i] = new, owner
    if changed:
        print(f"Controller {i}: virtual pad " + (f"{new} (profile)" if new else "follows the pad again"))
        slots_touched()             # the slot thread re-plugs the virtual pad as the other kind


def release_vpad(running: Callable[[str], bool]) -> None:
    """Let slots whose virtual pad kind belonged to a game that has exited follow their pad again (rx_games, every poll).

    A profile chosen by hand may be that of a game that does not run: its kind stays while the profile is in use.
    """
    with profile_lock:
        for i, exe in enumerate(vpad_game):
            if (exe is not None and vpad_kind[i] and exe != game and remap_maps[i].get("vpad") != vpad_kind[i]
                    and not running(exe)):
                vpad_kind[i], vpad_game[i] = None, None
                print(f"Controller {i}: {exe} exited - the virtual pad follows the pad again")
                slots_touched()


# rx_known.install: the manual profile choice of a pad (its pad profile key, the profile chosen) - kept for its next connection
profile_chosen: Callable[[str, str], None] | None = None


def use_profile(i: int, key: str) -> bool:
    """Choose a profile by hand (editor, shortcut) until the next window change.

    Returns:
        False when the profile does not exist.
    """
    with profile_lock:
        if key not in store.keys_for(profile_key(i)):
            return False
        override[i] = key
        reload_profile(i)
        if profile_chosen is not None:
            profile_chosen(profile_key(i), key)
        return True


def undo_auto(i: int, exe: str) -> None:
    """Stop the profile of ``exe`` from switching on by itself on this pad until the receiver restarts or it is chosen in the window."""
    with profile_lock:
        auto_off.add(game_key(profile_key(i), exe))
        reload_profile(i)


def quick_vpad(i: int, choice: str) -> tuple[bool, str]:
    """The quick switch of the virtual pad kind: save it into the profile in use and apply it; -> (ok, message).

    choice: "auto" (follow the physical pad), "ds5" or "x360" - any kind of VPAD_KINDS. The pad shortcut and the window use it, so
    it works on the stored profile; a pad that is not connected is no obstacle. A game profile in use gets its own entry (an
    explicit "auto" overrides a kind the pad profile fixes), a pad profile simply gets or loses it. Only the kind is saved: edits
    the window has not saved yet stay live and unsaved.
    """
    key = active[i]
    saved, live = store.get_saved(key), store.get(key)
    for prof in (saved, live):
        if choice == VPAD_AUTO and not is_game_key(key):
            prof.pop("vpad", None)
        else:
            prof["vpad"] = choice
    ok, msg = store.save(key, saved, live)    # the fsync stays outside profile_lock: the network thread takes it on every ident
    reload_profile(i)
    return ok, msg


def cycle_profile(i: int, step: int) -> str:
    """Switch to the next / previous pad profile (manually, until the game changes) and return the new key."""
    with profile_lock:
        keys = store.keys_for(profile_key(i))
        cur = active[i] if active[i] in keys else keys[0]
        use_profile(i, keys[(keys.index(cur) + step) % len(keys)])
        return active[i]


def set_game(exe: str | None, played: str | None = None) -> list[int]:
    """Record the new foreground program and return the slots whose profile changed.

    Args:
        exe: the foreground program.
        played: the program whose profile applies when it is not ``exe`` itself (a game behind the receiver's window). While it
            stays the same the profiles and the manual choices stay too.
    """
    global game, profile_game
    with profile_lock:
        game = exe
        if (played or exe) == profile_game:
            return []
        profile_game = played or exe
        changed: list[int] = []
        for i in range(len(states)):
            override[i] = None
            if reload_profile(i):
                changed.append(i)
        return changed


def reset_state(i: int) -> None:
    """A neutral pad state (released buttons, centred sticks); the version counter and the block / keyboard flags are kept."""
    with lock:
        s = states[i]
        ver, blocked, osk = s.ver + 1, s.blocked, s.osk
        s.reset()
        s.ver, s.blocked, s.osk = ver, blocked, osk
        s.ts = time.monotonic_ns() // 1000
    notify(i)
