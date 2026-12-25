"""Receiver: pairing with the sender - the window's half of common/pairing.py (no Qt).

  start()          a new session: our Diffie-Hellman half, a hello carrying only the commitment to it (repeated by tick():
                   it is the request the sender keeps while the repeats come), the pads' game output blocked (the gesture
                   and the sequence are pressed on a pad and must not reach a game or the TV-mode navigation)
  on_packet()      a pairing packet from the sender (rx_net hands it over before the codec, with its source address: only
                   the address the session started with counts): PAIR_NEED_ARM -> the window asks for Create + Options;
                   OP_OPEN (the gesture was made) -> the session id becomes the ticket and the hello goes again with it; the
                   reply to that hello sends the reveal (our nonce + public value, only now); a status moves the progress
                   (PAIR_ARMED acknowledges the reveal: the sequence is shown); PAIR_DONE with a valid confirmation HMAC ->
                   the new key is only pending (CONFIRM): the codec checks packets with it, but nothing is saved and the
                   features beyond the game stay off (C.KEY_PENDING, rx_config.keyless)
  on_buttons()     a button change of a pad (rx_padin): in CONFIRM the presses are checked against the receiver's own
                   challenge - a short button sequence drawn here and shown only in the window, never sent anywhere. The
                   state packets that carry them are signed with the new key, so they come from whoever holds it; only the
                   right sequence saves the key (with the sender's IP address, pinned) and makes it the receiver's key
  tick()           the network thread's 0.1 s check: hello / reveal repeats, giving up without an answer, the timeouts
  repin()          a signed, fresh packet came from a new address of the paired sender: the pinned address follows it
  cancel()         the window cancels (also when the settings window closes)
  status()         a snapshot for the window
  refusal()        why pairing cannot start now (a key from the configuration, pairing off, the sender offline, its address
                   taken over only moments ago, no pad connected to it yet), or None; a sender whose packets are rejected
                   because the keys differ is not offline: pairing again is what fixes that
  notice()         what the main window's pairing bar says: pairing needed (no key), keys differ, or nothing
  pad_layouts()    the kinds of the connected pads, for the labels next to the sequence: the sender translates every pad to
                   the DualSense layout by position (bottom = cross, right = circle, top = triangle, left = square), so an
                   Xbox pad's cross is A and a Switch Pro's is B (hid-nintendo maps by position too: A right, B bottom)

Nothing is trusted before the confirmation: a reply or status from someone else at most shows a sequence the sender does
not expect (the first press fails) or a wrong count; only the sender that holds the new key can produce PAIR_DONE's HMAC.

The sender's sequence proves to the sender that the user sees our window; it proves nothing to us. With the real sender
switched off, someone on the network can answer as the sender (rx_net takes over the address of a silent sender), run the
whole exchange himself and send a valid PAIR_DONE - he holds the key he agreed with us. The receiver's challenge closes
that: he does not see the window, so he cannot press its sequence (one guess per session: the first wrong press ends it),
and until it is pressed the key gives him no more than the game input a keyless receiver allows.
OP_OPEN counts only with our random session id (someone who only sends packets does not know it), and only once: the
first ticket wins, as the first reply does.
The reveal goes out only after the first reply, never before: that order is what keeps whoever answered from choosing his
values to match ours (common/pairing.py).
"""
from __future__ import annotations

import itertools
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Final

import pairing
import rx_keyfile
import rx_console
import rx_hotkeys
import rx_known as known
import rx_master
import rx_minimize
import rx_mouse
import rx_state as S
from pairing import (HELLO_EVERY_S, OP_CANCEL, OP_HELLO, OP_OPEN, OP_REPLY, OP_REVEAL, OP_STATUS, PAIR_ARMED, PAIR_DONE,
                     PAIR_FINAL, PAIR_NEED_ARM, PAIR_TIMEOUT, PAIR_TIMEOUT_S, PAIR_WAITING, SAS_BITS, SAS_BITS_ALL)
from proto import PK_DS4, PK_OTHER, PK_XBOX
from rx_config import C

HELLO_GIVE_UP_S: Final = 6.0        # no reply (or no status after the reveal) this long: the sender is gone or too old
SLACK_S: Final = 5.0                # the window waits this much past the sender's own session timeout
CHALLENGE_LEN: Final = 4            # the receiver's own sequence: 6^4 = 1296 to one per session for someone guessing blind
CONFIRM_TIMEOUT_S: Final = 60.0     # the challenge must be pressed within this time after PAIR_DONE
PEER_SETTLE_S: Final = 10.0         # pairing is refused while the sender's address is newer than this
# for this long after PAIR_DONE button changes are only noted as held: the state packet with the last button of the sender's
# sequence still down can arrive after the status (the sender switches its key on that press), and it is no answer to ours
CONFIRM_GRACE_S: Final = 0.5

# phases of a session (status().phase): HELLO = talking to the sender (before PAIR_NEED_ARM, and from the ticket to the
# sequence), ARM = waiting for Create + Options on a pad, ARMED = the sequence is shown and pressed, CONFIRM = the sender
# took the key: the receiver's challenge is shown and pressed
IDLE, HELLO, ARM, ARMED, CONFIRM, DONE, FAILED = "idle", "hello", "arm", "armed", "confirm", "done", "failed"
RUNNING: Final = (HELLO, ARM, ARMED, CONFIRM)
NO_REPLY: Final = -1                # status().code when the sender never answered
CHALLENGE_WRONG: Final = -2         # status().code: a wrong press of the receiver's challenge (the key was not taken)


@dataclass(frozen=True, slots=True)
class Status:
    """What the window shows.

    Attributes:
        phase: IDLE / HELLO / ARM / ARMED / CONFIRM / DONE / FAILED.
        sequence: The buttons to press (bits of SAS_BITS) once known, else empty; in CONFIRM the receiver's own.
        presses: How many of them were counted (by the sender, in CONFIRM here).
        code: The PAIR_* status of a failure (NO_REPLY when the sender never answered, CHALLENGE_WRONG for a wrong press of the
            receiver's sequence), PAIR_DONE when done.
        fingerprint: A short label of the new key (done).
        error: A failure to save the key here (done on the sender, not here).
        peer: The IP address the session talks to (shown for the user to recognise the sender).
        pinned: The address of the sender paired before, when it differs from ``peer`` (a warning), else "".
    """

    phase: str = IDLE
    sequence: tuple[int, ...] = ()
    presses: int = 0
    code: int = 0
    fingerprint: str = ""
    error: str = ""
    peer: str = ""
    pinned: str = ""


@dataclass(slots=True)
class _Session:
    """One pairing attempt of the window."""

    session: bytes                                          # our request's id, after OP_OPEN the sender's ticket
    nonce: bytes
    party: pairing.Party
    started: float
    next_hello: float                                       # the next hello, or after the reply the next reveal
    asked: float                                            # since when we wait for an answer (start, OP_OPEN, the reply)
    opened: float = 0.0                                     # when OP_OPEN came (0 = not yet)
    derived: pairing.Derived | None = None
    state: Status = field(default_factory=Status)
    blocked: list[int] = field(default_factory=list)       # the slots this session blocked (and must unblock)
    peer: tuple[str, int] = ("", 0)                         # the sender's address when the session started: the only source
    challenge: tuple[int, ...] = ()                         # CONFIRM: the receiver's sequence (SAS_BITS), never sent
    confirmed: int = 0                                      # CONFIRM: how many of it were pressed
    held: dict[int, int] = field(default_factory=dict)      # CONFIRM: the sequence buttons each slot holds (press = new bit)
    confirm_at: float = 0.0                                 # CONFIRM: when PAIR_DONE came


_lock = threading.Lock()
_cur: _Session | None = None
_last = Status()
_seq = itertools.count()
_confirming = False                 # a session is in CONFIRM (read on every button change: one global, no lock)


def _send(s: _Session, packet: bytes) -> None:
    """Send a pairing packet to the address the session started with (imported lazily: rx_net imports this module).

    Not to S.peer: that may move during the session, and our hello (with the ticket) must not follow it to another host.
    """
    import rx_net
    rx_net.send_to(packet, s.peer)


def _sender(now: float) -> tuple[tuple[str, int], float] | None:
    """The sender to pair with: (address, since when it is there), None = offline.

    While the keys differ (one side was reinstalled, or a pairing ended after the sender had saved its new key) no packet of
    the sender is valid, so it looks offline; then it is the source of the rejected packets.
    """
    import rx_net
    if S.peer is not None and S.sender_online(now):
        return S.peer, S.peer_since
    return rx_net.mismatch_source(now)


def refusal(now: float | None = None) -> str | None:
    """Why pairing cannot start now, or None.

    "fixed" (a key from the configuration), "disabled" (pair_file = ""), "offline", "recent" (the sender's address was taken
    over less than PEER_SETTLE_S ago: a host that just took a silent sender's place must not be offered the pairing at
    once), "no_pad" (no pad sends through that sender yet: the sequence is pressed on one, and a sender that never sent a
    pad's state is more likely an impostor). While the keys differ no pad state can be read, so "no_pad" is not checked then;
    the receiver's own challenge still decides whether the key is taken.
    """
    if C.KEY_FIXED:
        return "fixed"
    if not C.PAIR_FILE:
        return "disabled"
    now = time.monotonic() if now is None else now
    if (sender := _sender(now)) is None:
        return "offline"
    if now - sender[1] < PEER_SETTLE_S:
        return "recent"
    if S.sender_online(now) and not any(S.alive):
        return "no_pad"
    return None


# pad layouts (pad_layouts): which labels the window shows; the tables are in common/pairing.py (the sender's tests check them
# against its translation plans)
DUALSENSE, DS4, XBOX, NINTENDO, GENERIC = pairing.DUALSENSE, pairing.DS4, pairing.XBOX, pairing.NINTENDO, pairing.GENERIC
LAYOUT_ORDER: Final = (DUALSENSE, DS4, XBOX, NINTENDO, GENERIC)
NINTENDO_VENDOR: Final = 0x057E
ARM_LABELS: Final = pairing.ARM_LABELS


def layout(i: int) -> str:
    """The layout of the pad in slot i (from its padkind packet; none yet = a DualSense)."""
    kind = S.pad_kind[i] if i < len(S.pad_kind) else None
    family = kind[0] if kind else None
    vendor = S.pad_vendor[i] if i < len(S.pad_vendor) else 0
    if kind is None and i < len(S.ghost) and S.ghost[i] and (offline := known.get(S.ghost[i] or "")) is not None:
        family, vendor = offline.family, offline.vendor        # an offline pad: the kind seen on its last connection
    if family == PK_DS4:
        return DS4
    if family == PK_XBOX:
        return XBOX
    if family == PK_OTHER:
        return NINTENDO if vendor == NINTENDO_VENDOR else GENERIC
    return DUALSENSE


def pad_layouts() -> tuple[str, ...]:
    """The layouts of the connected pads in LAYOUT_ORDER (a DualSense when none is connected)."""
    found = {layout(i) for i in range(len(S.alive)) if S.alive[i]}
    return tuple(k for k in LAYOUT_ORDER if k in found) or (DUALSENSE,)


def seq_label(layout: str, bit: int) -> str:
    """The label of a sequence button on a pad of this layout ("" for a PlayStation pad: its icon says it)."""
    labels = pairing.SEQ_LABELS.get(layout)
    return labels[SAS_BITS.index(bit)] if labels else ""


MISMATCH_RECENT_S: Final = 5.0      # the codec rejected a packet for a different key this recently -> "pair again"
NEEDED, MISMATCH = "needed", "mismatch"


def notice(now: float | None = None) -> str | None:
    """What the main window's pairing bar should say, or None to hide it.

    NEEDED: no key at all - the receiver runs fail-closed, pairing fixes it. MISMATCH: the sender signs with another key
    (or has none while we do) - the pads do nothing until the two sides pair again. Shown only while no valid packet
    arrives (the sender looks offline): a rejected packet costs nothing to spoof, and a lone forged one must not make the
    window ask for pairing while the real sender works. Nothing while a pairing runs (the settings window shows it), nor
    when the key comes from the configuration (pairing cannot change it; the event log already reports a mismatch) or
    pairing is switched off.
    """
    if C.KEY_FIXED or not C.PAIR_FILE or active():
        return None
    if not C.KEY:
        return NEEDED
    import rx_net
    now = time.monotonic() if now is None else now
    if S.sender_online(now):
        return None
    return MISMATCH if now - rx_net.codec.mismatch_t < MISMATCH_RECENT_S else None


def active() -> bool:
    """True while a session waits for the sender or the pad (the pads' output is blocked), the challenge included."""
    s = _cur
    return s is not None and s.state.phase in RUNNING


def status() -> Status:
    """The current session's state, or the outcome of the last one."""
    s = _cur
    return s.state if s is not None else _last


def holds(i: int) -> bool:
    """Whether the running session keeps slot i's output neutral (nobody else may give it back to the game meanwhile)."""
    s = _cur
    return s is not None and i in s.blocked


def _boundary(i: int) -> None:
    """Start the slot's shortcuts from the inputs held right now.

    During a session its buttons never reach the shortcuts (rx_padin), so a PS or a mode button held when it starts would count as
    held until the next press after it, and its hold timer would fire in the middle of the sequence.
    """
    rx_hotkeys.reset(i, keep=True)
    rx_master.reset(i, keep=True)
    rx_console.resync(i)
    rx_minimize.reset(i)


def _block(s: _Session) -> None:
    """Make every live slot's game output neutral (S.set_blocked), remembering which ones this session blocked."""
    for i in range(len(S.states)):
        if S.set_blocked(i, True):
            s.blocked.append(i)
            _boundary(i)
            rx_mouse.reset(i)           # a held touchpad click would stay pressed


def _unblock(s: _Session) -> None:
    """Give the slots this session blocked back to the game."""
    for i in s.blocked:
        _boundary(i)
        S.set_blocked(i, False)
    s.blocked.clear()


def _status(s: _Session, phase: str, sequence: tuple[int, ...] = (), presses: int = 0, code: int = 0) -> Status:
    """A Status of session s with its addresses (the one it talks to, and the pinned one when that differs)."""
    ip = s.peer[0]
    return Status(phase, sequence, presses, code, peer=ip, pinned=C.PEER_PIN if C.PEER_PIN and ip != C.PEER_PIN else "")


def start(now: float | None = None) -> bool:
    """Start a new session (a running one is cancelled first); False when refusal() says no."""
    global _cur
    if refusal(now) is not None:
        return False
    cancel()
    now = time.monotonic() if now is None else now
    if (sender := _sender(now)) is None:
        return False
    peer = sender[0]
    s = _Session(pairing.new_session(), pairing.new_nonce(), pairing.Party(), now, now, now, peer=peer)
    s.state = _status(s, HELLO)
    with _lock:
        _cur = s
    _block(s)
    _hello(s, now)
    print(f"Pairing: hello sent to the sender at {peer[0]}")
    return True


def _hello(s: _Session, now: float) -> None:
    """Send (or repeat) the hello: only the commitment to our nonce and public value (bound to the current session id)."""
    s.next_hello = now + HELLO_EVERY_S
    _send(s, pairing.pack(OP_HELLO, next(_seq), s.session, pairing.commitment(s.session, s.nonce, s.party.public)))


def _reveal(s: _Session, now: float) -> None:
    """Send (or repeat) the reveal: our nonce and public value, after the reply fixed the sender's."""
    s.next_hello = now + HELLO_EVERY_S
    _send(s, pairing.pack(OP_REVEAL, next(_seq), s.session, s.nonce, s.party.public))


def _finish(s: _Session, state: Status) -> None:
    """End a session (caller holds the lock): store the outcome, unblock the pads; a pending key is dropped."""
    global _cur, _last
    if s.state.phase == CONFIRM and state.phase != DONE:
        _drop_pending()
    s.state = _last = state
    _unblock(s)
    if _cur is s:
        _cur = None


def cancel() -> None:
    """Cancel the running session, if any, and tell the sender."""
    with _lock:
        s = _cur
        if s is None or s.state.phase not in RUNNING:
            return
        confirming = s.state.phase == CONFIRM
        _finish(s, _status(s, IDLE))
    if confirming:
        _restore_mouse()
    else:                                        # after PAIR_DONE the sender has finished: nothing to cancel there
        _send(s, pairing.pack(OP_CANCEL, next(_seq), s.session))
    print("Pairing cancelled in the window")


def tick(now: float) -> None:
    """The network thread's periodic check: repeat the hello / reveal, give up without an answer, end an expired session.

    The request's hello repeats in ARM too: the sender keeps the request only while they come (REQUEST_ALIVE_S).
    """
    with _lock:
        s = _cur
        if s is None:
            return
        phase = s.state.phase
        revealing = s.derived is not None                   # HELLO after the reply: the reveal waits for its status
        if phase == HELLO and now - s.asked > HELLO_GIVE_UP_S:
            _finish(s, _status(s, FAILED, code=NO_REPLY))
            return
        if phase in (ARM, ARMED) and now - (s.opened or s.started) > PAIR_TIMEOUT_S + SLACK_S:
            _finish(s, _status(s, FAILED, s.state.sequence, s.state.presses, PAIR_TIMEOUT))
            return
        if phase == CONFIRM and now - s.confirm_at > CONFIRM_TIMEOUT_S:
            _finish(s, _status(s, FAILED, s.challenge, s.confirmed, PAIR_TIMEOUT))
            timed_out = True
        else:
            timed_out = False
        repeat = phase in (HELLO, ARM) and now >= s.next_hello
    if timed_out:
        print("Pairing: the receiver's sequence was not pressed in time - the new key is dropped")
        _restore_mouse()
    if repeat:
        (_reveal if revealing else _hello)(s, now)


def _on_reply(s: _Session, code: int, tx_nonce: bytes, tx_public: bytes) -> None:
    """The sender's reply (caller holds the lock): the gesture is needed, a refusal, or the ticket's hello accepted.

    The first acceptance wins: from then on our values are revealed, and a later reply (from anyone) changes nothing. An
    acceptance before the ticket is not from our sender (an old one answers so): ignored, the window gives up as for no
    reply. The sequence is shown only when the sender acknowledges the reveal (_on_status).
    """
    if s.state.phase not in (HELLO, ARM) or s.derived is not None:
        return                                   # a repeated reply (our hello was repeated), or anyone's after the first
    if code == PAIR_NEED_ARM:
        if not s.opened and s.state.phase == HELLO:
            s.state = _status(s, ARM)
        return
    if code in PAIR_FINAL:
        _finish(s, _status(s, FAILED, code=code))
        return
    if code != PAIR_WAITING or not s.opened:
        return
    secret = s.party.shared(tx_public)
    if secret is None:
        return                                   # not a usable public value: not our sender
    s.derived = pairing.derive(secret, s.session, s.nonce, s.party.public, tx_nonce, tx_public)
    s.asked = time.monotonic()
    _reveal(s, s.asked)


def _on_open(s: _Session, ticket: bytes) -> None:
    """The gesture was made on a pad (caller holds the lock): from now on the session id is the sender's ticket.

    Only the first OP_OPEN of a session counts (its later copies still carry the old id and no longer match).
    """
    if s.opened or s.state.phase not in (HELLO, ARM):
        return
    now = time.monotonic()
    s.session, s.opened, s.asked = ticket, now, now
    s.state = _status(s, HELLO)
    _hello(s, now)


def _on_status(s: _Session, code: int, presses: int, confirm: bytes) -> bool:
    """A status from the sender (caller holds the lock): progress, a failure, or the confirmed key.

    Returns:
        True when the key is now pending (the caller switches the mouse off, outside the lock).
    """
    d = s.derived
    if d is None or s.state.phase not in (HELLO, ARMED):
        return False                             # before our reveal (not from a sender that has it), or PAIR_DONE's repeats
    if code == PAIR_DONE:
        if pairing.confirmation_ok(d.key, s.session, confirm):
            _pending(s, d.key)
            return True
        return False                             # without a valid HMAC it is not from the sender that has the key
    if code in PAIR_FINAL:
        _finish(s, _status(s, FAILED, d.sequence, presses, code))
    elif code == PAIR_ARMED:                     # the sender has our reveal: now the sequence can be pressed
        s.state = _status(s, ARMED, d.sequence, min(presses, len(d.sequence)))
    return False


def _pending(s: _Session, key: str) -> None:
    """The sender proved it holds the key (caller holds the lock): check packets with it, show the receiver's challenge.

    The key goes to the codec only: C.KEY (what the receiver trusts) and the key file stay as they were, and C.KEY_PENDING
    keeps rx_master.KEY_FEATURES off. The pads stay blocked from the game while the challenge is pressed.
    """
    import rx_net
    global _confirming
    s.challenge = tuple(secrets.choice(SAS_BITS) for _ in range(CHALLENGE_LEN))
    s.confirm_at = time.monotonic()
    s.held = {i: (S.states[i].raw[0] & SAS_BITS_ALL) for i in range(len(S.states))}   # already held: not a press
    C.KEY_PENDING = True
    rx_net.codec.key = key.encode()
    _confirming = True
    s.state = _status(s, CONFIRM, s.challenge, 0)
    print(f"Pairing: the sender at {s.peer[0]} took the key {pairing.fingerprint(key)}; waiting for the receiver's sequence")


def _drop_pending() -> None:
    """Forget a pending key (caller holds the lock): the codec goes back to the receiver's own key (or none)."""
    import rx_net
    global _confirming
    _confirming = False
    C.KEY_PENDING = False
    rx_net.codec.key = C.KEY


def _mouse_off() -> None:
    """Switch every pad's touchpad mouse off while a key is pending (not under the lock: rx_mouse takes S.lock)."""
    import rx_mouse
    for i in range(len(S.mouse_mode)):
        rx_mouse.set_mode(i, False)


def _restore_mouse() -> None:
    """Give the touchpad mouse back per mouse_pads / the master, when the receiver has a key (after the pending one)."""
    if C.KEY:
        import rx_master
        rx_master.mouse_follows_master(force=True)


def on_buttons(i: int, mask: int) -> bool:
    """A button change of pad i (rx_padin, before shortcuts): in CONFIRM, check it against the receiver's challenge.

    A press is a sequence button (SAS_BITS) that was not held before, once CONFIRM_GRACE_S has passed since PAIR_DONE.
    Exactly the expected one moves on; any other, or two at once, ends the session with the key dropped. Other buttons
    (sticks, PS, the D-pad) are not presses.

    Returns:
        True when the change was taken by the challenge (it must not reach shortcuts or the Test view).
    """
    if not _confirming:
        return False
    with _lock:
        s = _cur
        if s is None or s.state.phase != CONFIRM:
            return False
        sas = mask & SAS_BITS_ALL
        new = sas & ~s.held.get(i, 0)
        s.held[i] = sas
        if not new or time.monotonic() - s.confirm_at < CONFIRM_GRACE_S:
            return True
        if new != s.challenge[s.confirmed]:
            _finish(s, _status(s, FAILED, s.challenge, s.confirmed, CHALLENGE_WRONG))
            done = False
            print("Pairing: a wrong button of the receiver's sequence - the new key is dropped")
        else:
            s.confirmed += 1
            done = s.confirmed == len(s.challenge)
            if done:
                _adopt(s)
            else:
                s.state = _status(s, CONFIRM, s.challenge, s.confirmed)
                return True
    _restore_mouse()
    return True


def _adopt(s: _Session) -> None:
    """The user pressed the receiver's challenge (caller holds the lock): save the key and the sender's address, trust them."""
    global _confirming
    d = s.derived
    if d is None:
        return
    key, ip = d.key, s.peer[0]
    error = ""
    try:
        rx_keyfile.save(C.PAIR_FILE, key, ip)
    except OSError as e:
        error = str(e)
        print(f"Pairing: cannot save the key to {C.PAIR_FILE}: {e} - it works until the receiver restarts")
    C.KEY, C.PEER_PIN, C.KEY_PENDING = key.encode(), ip, False
    _confirming = False
    fp = pairing.fingerprint(key)
    print(f"Pairing done: new HMAC key {fp}, sender {ip}" + (f" saved to {C.PAIR_FILE}" if not error else ""))
    _finish(s, Status(DONE, s.challenge, len(s.challenge), PAIR_DONE, fp, error, ip))


def repin(ip: str) -> None:
    """The paired sender sent a signed, fresh packet from a new IP address: the pinned address (and the key file) follow it.

    Called by rx_net only for fresh packets authenticated with the receiver's own key (never for a pending key or a ping with a
    stale token), so a host that merely sends from another address cannot move the pin.
    """
    if not C.PEER_PIN or ip == C.PEER_PIN or not C.KEY or C.KEY_PENDING:
        return
    old, C.PEER_PIN = C.PEER_PIN, ip
    print(f"Pairing: the sender moved from {old} to {ip} (signed packets) - pinned address updated")
    key, path = C.KEY.decode("ascii", "replace"), C.PAIR_FILE
    if path and pairing.valid_key(key):
        threading.Thread(target=_save_pin, args=(path, key, ip), name="repin", daemon=True).start()   # off the network thread


def _save_pin(path: str, key: str, ip: str) -> None:
    """Write the key file with the new pinned address (a thread: DPAPI and the file write stay off the network loop)."""
    try:
        rx_keyfile.save(path, key, ip)
    except OSError as e:
        print(f"Pairing: cannot save the sender's new address to {path}: {e}")


def on_packet(data: bytes, addr: tuple[str, int] | None = None) -> None:
    """Handle a pairing packet from the sender (reply, open or status of the running session; anything else is dropped).

    Only packets from the address the session started with count (``addr`` None = tests that feed packets directly).
    """
    p = pairing.parse(data)
    if p is None:
        return
    op, vals = p
    pended = False
    with _lock:
        s = _cur
        if s is None or vals[0] != s.session or (addr is not None and addr != s.peer):
            return
        if op == OP_REPLY:
            _on_reply(s, vals[1], vals[2], vals[3])
        elif op == OP_STATUS:
            pended = _on_status(s, vals[1], vals[2], vals[3])
        elif op == OP_OPEN:
            _on_open(s, vals[1])
    if pended:
        _mouse_off()


def reset() -> None:
    """Forget everything (tests)."""
    global _cur, _last
    with _lock:
        if _cur is not None:
            if _cur.state.phase == CONFIRM:
                _drop_pending()
            _unblock(_cur)
        _cur, _last = None, Status()
