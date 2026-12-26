"""Sender: pairing with the receiver - the key agreed over the network, confirmed with the button sequence on a pad.

The protocol and the crypto are in common/pairing.py; this module is the sender's half of it:

  on_packet(data)   a pairing packet from the PC (Net.on_readable hands it over before the codec): a hello without the
                    ticket is a request - noted (no Diffie-Hellman) and answered PAIR_NEED_ARM; a hello with the ticket
                    starts the exchange (the reply is resent for a repeated hello, so a lost reply costs nothing); reveal
                    opens the PC's commitment - only then is the sequence derived (and acknowledged with a PAIR_ARMED status,
                    resent for a repeated reveal); a reveal that does not match is ignored; cancel ends the request, the
                    ticket or the session
  pad_gone(c)       pad c disconnected: the ticket or the session bound to it ends at once (its presses can never come)
  on_mask(c)        a button change of pad c (from the pad stream, next to Wake-on-LAN): while a request is alive,
                    Create + Options held for ARM_HOLD_S issue the ticket (OP_OPEN to the PC) and bind the attempt to that
                    pad; after the reveal every new press of a sequence button on it is checked at once - the first wrong
                    one ends the attempt (one guess per session)

  bt_pair_open(now) without an HMAC key and while the window's Bluetooth panel is open (bt_panel_open), the same
                    Create + Options hold on a connected pad also opens BT_PAIR_OPEN_S in which the window may pair a new
                    Bluetooth pad (sender_bt.pair_allowed_keyless): a request from the LAN alone must not add a trusted
                    device to the sender, and in a game (no panel open) the hold does nothing

Nothing happens before the gesture on a pad here, and the exchange runs only for the ticket that the gesture sent to the
PC: a hello from someone else (UDP from the PC's address is trivial to spoof on the LAN) cannot start an exchange, spend the
MAX_REVEALS budget or end the user's pairing, because he never sees the ticket nor the window's session id. The commitment
plus the budget keep a man in the middle (who does see them) from steering the sequence (common/pairing.py). The pad's
presses are observed, never swallowed (the receiver blocks the game output while its window pairs). A key from the
configuration (sender.toml, --key, PADKEY) is never replaced: the reply says PAIR_FIXED_KEY. On success the key goes to
pair_file (0600) and the codec switches to it at once; the PAIR_DONE status (with the confirmation HMAC) is repeated for a
few seconds.
"""
from __future__ import annotations

import itertools
import time
from collections import deque
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import pairing
import sender_net as net
import sender_state as state
from pairing import (ARM_BITS, ARM_HOLD_S, MAX_REVEALS, OP_CANCEL, OP_HELLO, OP_OPEN, OP_REPLY, OP_REVEAL, OP_STATUS,
                     OPEN_EVERY_S, OPEN_S, PAIR_ARMED, PAIR_BUSY, PAIR_CANCELLED, PAIR_DISABLED, PAIR_DONE, PAIR_FINAL,
                     PAIR_FIXED_KEY, PAIR_IN_USE, PAIR_NEED_ARM, PAIR_SAVE_FAILED, PAIR_TIMEOUT, PAIR_TIMEOUT_S, PAIR_WAITING,
                     PAIR_WRONG, REQUEST_ALIVE_S, REVEAL_WINDOW_S, SAS_BITS_ALL, SAS_LEN)
from sender_config import C

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Callable

    from sender_ctrl import Ctrl

# Answers to hellos without the ticket (PAIR_NEED_ARM, refusals) go out at most this often: a flood of spoofed hellos must
# not turn the sender into a reflector towards the PC (a 44-byte hello, a 300-byte reply). The window repeats its hello every
# HELLO_EVERY_S, so it still gets every answer it needs.
REPLY_GAP_S: Final = 0.25
DONE_REPEATS: Final = (0.05, 0.15, 0.3, 0.6, 1.0, 1.5, 2.0, 3.0)   # PAIR_DONE copies [s]: the receiver must not miss the switch
END_REPEATS: Final = (0.1, 0.3)      # copies of any other final status [s]: a lost one leaves the window waiting until its timeout
NO_KEY: Final = bytes(pairing.CONFIRM_LEN)
NO_PUBLIC: Final = bytes(pairing.PUB_LEN)
NO_NONCE: Final = bytes(pairing.NONCE_LEN)

_seq = itertools.count()


@dataclass(slots=True)
class _Request:
    """The window's request: its hellos before the gesture (no exchange yet, nothing costly)."""

    session: bytes
    seen: float                                     # monotonic time of its last hello
    replied: float = float("-inf")                  # of the last PAIR_NEED_ARM sent for it


@dataclass(slots=True)
class _Ticket:
    """Issued by the gesture: the session id the window's hello must carry now (sent to the PC only, OP_OPEN)."""

    request: bytes
    ticket: bytes
    pad: Ctrl
    until: float
    timer: asyncio.TimerHandle | None = None        # the next OP_OPEN copy, or the expiry


@dataclass(slots=True)
class _Session:
    """One exchange started by the ticket's hello; derived (the sequence) exists only after a matching reveal."""

    session: bytes
    commit: bytes                                   # the hello's commitment to the PC nonce + public value
    party: pairing.Party
    nonce: bytes
    reply: bytes                                    # the packed reply, resent for a repeated hello
    pad: Ctrl                                       # the pad that made the gesture; only its presses count
    derived: pairing.Derived | None = None
    bad_reveal_logged: bool = False                 # one log line per session for reveals that miss the commitment
    status: int = PAIR_WAITING
    presses: int = 0
    prev_mask: int = 0
    timeout: asyncio.TimerHandle | None = None
    timers: list[asyncio.TimerHandle] = field(default_factory=list)


current: _Session | None = None
_request: _Request | None = None
_ticket: _Ticket | None = None
_hold: tuple[Ctrl, asyncio.TimerHandle] | None = None     # the pad holding Create + Options and its ARM_HOLD_S timer
BT_PAIR_OPEN_S: Final = 120.0     # without a key: how long after the gesture the window may pair a new Bluetooth pad
_bt_hold: tuple[Ctrl, asyncio.TimerHandle] | None = None  # the pad holding Create + Options for the Bluetooth pairing window
_bt_open_until = float("-inf")      # monotonic end of that window
# whether the window's Bluetooth panel is open now (sender_bt.Bluetooth.active, wired by sender_controller); None = never
bt_panel_open: Callable[[float], bool] | None = None
_refused: bytes | None = None       # the ticket whose hello got PAIR_BUSY: its repeats get the same answer (the first may be lost)
_other_replied = float("-inf")      # monotonic time of the last answer to any other hello without the ticket
_reveals: deque[float] = deque()    # monotonic times of the completed exchanges (sequences derived), for MAX_REVEALS


def _send(op: int, *vals: bytes | int) -> None:
    """Send one pairing packet to the receiver."""
    net.send_raw(pairing.pack(op, next(_seq), *vals))


def _send_status(s: _Session, confirm: bytes = NO_KEY) -> None:
    """Report the session's status and the presses so far."""
    _send(OP_STATUS, s.session, s.status, s.presses, confirm)


def _cancel_timers(s: _Session) -> None:
    """Stop every timer of a session."""
    for t in (s.timeout, *s.timers):
        if t is not None:
            t.cancel()
    s.timeout = None
    s.timers.clear()


def _end(s: _Session, status: int) -> None:
    """End a session with a final status, tell the receiver, and flash the pad red unless it succeeded."""
    global current
    _cancel_timers(s)
    s.status = status
    _send_status(s)
    for delay in END_REPEATS:
        if (t := state.call_later_if_running(delay, _send_status, s)) is not None:
            s.timers.append(t)
    if status not in (PAIR_DONE, PAIR_CANCELLED):
        s.pad.local_pulse("fail")
    if current is s:
        current = None
    print(f"Pairing ended: status {status}, {s.presses} of {SAS_LEN} presses")


def _drop_hold() -> None:
    """Forget a Create + Options hold in progress."""
    global _hold
    if _hold is not None:
        _hold[1].cancel()
        _hold = None


def _drop_ticket() -> None:
    """Withdraw the ticket (used, expired or cancelled)."""
    global _ticket
    if _ticket is not None and _ticket.timer is not None:
        _ticket.timer.cancel()
    _ticket = None


def _refusal() -> int | None:
    """The status that refuses any pairing, or None when pairing is possible."""
    if not C.PAIR_FILE:
        return PAIR_DISABLED
    if C.KEY_FIXED:
        return PAIR_FIXED_KEY
    return None


def _budget_left(now: float) -> bool:
    """Tell whether another exchange may complete now (fewer than MAX_REVEALS within REVEAL_WINDOW_S)."""
    while _reveals and now - _reveals[0] >= REVEAL_WINDOW_S:
        _reveals.popleft()
    return len(_reveals) < MAX_REVEALS


def _answer(session: bytes, status: int, now: float) -> None:
    """Answer a hello without the ticket with a bare status (no values), at most once per REPLY_GAP_S."""
    global _other_replied
    r = _request
    if r is not None and r.session == session:
        if now - r.replied < REPLY_GAP_S:
            return
        r.replied = now
    else:
        if now - _other_replied < REPLY_GAP_S:
            return
        _other_replied = now
    _send(OP_REPLY, session, status, NO_NONCE, NO_PUBLIC)


def request_alive(now: float) -> bool:
    """True while the window's request keeps sending hellos (the gesture can issue a ticket)."""
    return _request is not None and now - _request.seen <= REQUEST_ALIVE_S


def _on_request(session: bytes, now: float) -> None:
    """A hello without the ticket: note it as the request (unless another one is alive) and ask for the gesture.

    Only the window's repeats keep a request alive, so a spoofed hello cannot push the user's request out; a stale one
    (its window gone) gives way at once. After the gesture the request's hellos get no answer: OP_OPEN carries the ticket.
    """
    global _request
    r = _request
    if r is not None and r.session != session and request_alive(now):
        _answer(session, PAIR_IN_USE, now)
        return
    if r is None or r.session != session:
        _drop_hold()
        r = _request = _Request(session, now)
    r.seen = now
    if _ticket is None or _ticket.request != session:
        _answer(session, PAIR_NEED_ARM, now)


def _start(t: _Ticket, commit: bytes, now: float) -> None:
    """The ticket's hello: start the exchange on the pad that made the gesture.

    Our nonce and public value go out now, before the PC reveals its own. The ticket is single-use.
    """
    global current, _request, _refused
    _drop_ticket()
    _request = None
    if not _budget_left(now):
        _refused = t.ticket
        _send(OP_REPLY, t.ticket, PAIR_BUSY, NO_NONCE, NO_PUBLIC)
        t.pad.local_pulse("fail")
        return
    if current is not None:                          # an older attempt the window never cancelled (its cancel was lost)
        _end(current, PAIR_CANCELLED)
    party, nonce = pairing.Party(), pairing.new_nonce()
    reply = pairing.pack(OP_REPLY, next(_seq), t.ticket, PAIR_WAITING, nonce, party.public)
    s = current = _Session(t.ticket, commit, party, nonce, reply, t.pad)
    s.timeout = state.call_later_if_running(PAIR_TIMEOUT_S, _expire, s)
    net.send_raw(reply)


def _on_hello(session: bytes, commit: bytes) -> None:
    """A hello: a repeat of the running exchange's (resend the reply), the ticket's (start the exchange) or a request."""
    if current is not None and current.session == session:
        net.send_raw(current.reply)
        return
    now = time.monotonic()
    if (refused := _refusal()) is not None:
        _answer(session, refused, now)
    elif _ticket is not None and session == _ticket.ticket:
        _start(_ticket, commit, now)
    elif session == _refused:
        _answer(session, PAIR_BUSY, now)
    else:
        _on_request(session, now)


def _on_reveal(session: bytes, pc_nonce: bytes, pc_public: bytes) -> None:
    """The PC's nonce and public value: checked against the hello's commitment, then the key and the sequence are derived.

    A repeated reveal resends the acknowledgement. One that does not match the commitment (or carries an unusable public
    value) is ignored rather than ending the session: whoever can spoof it should not be able to cancel the user's pairing.
    """
    s = current
    if s is None or s.session != session or s.status in PAIR_FINAL:
        return
    if s.derived is not None:
        _send_status(s)                              # the PC did not get the acknowledgement yet
        return
    if not pairing.commitment_ok(s.commit, session, pc_nonce, pc_public):
        if not s.bad_reveal_logged:                  # spoofed copies may come in a flood: one line is enough
            s.bad_reveal_logged = True
            print("Pairing: a reveal that does not match the hello's commitment - ignored")
        return
    secret = s.party.shared(pc_public)
    if secret is None:
        return                                       # not a usable public value: not from our receiver
    _reveals.append(time.monotonic())
    s.derived = pairing.derive(secret, session, pc_nonce, pc_public, s.nonce, s.party.public)
    s.status, s.prev_mask, s.presses = PAIR_ARMED, s.pad.mask, 0    # counted from the buttons held now
    _send_status(s)                                  # the window shows the sequence
    print("Pairing: waiting for the sequence shown in the receiver window, on the pad that held Create + Options")


def _expire(s: _Session) -> None:
    """Session timer: nothing finished in time."""
    s.timeout = None
    if current is s:
        _end(s, PAIR_TIMEOUT)


def _cancel(session: bytes) -> None:
    """The window cancelled: whatever of ours carries its session id (the request, the ticket or the exchange) ends."""
    global _request
    if current is not None and current.session == session:
        _end(current, PAIR_CANCELLED)
    if _ticket is not None and session in (_ticket.request, _ticket.ticket):
        _drop_ticket()
    if _request is not None and _request.session == session:
        _request = None
        _drop_hold()


def on_packet(data: bytes) -> None:
    """Handle a pairing packet from the receiver (hello, reveal or cancel; anything else is ignored)."""
    p = pairing.parse(data)
    if p is None:
        return
    op, vals = p
    if op == OP_HELLO:
        _on_hello(*vals)
    elif op == OP_REVEAL:
        _on_reveal(*vals)
    elif op == OP_CANCEL:
        _cancel(vals[0])


def _open_tick(t: _Ticket) -> None:
    """Send the ticket again until its hello arrives; withdraw it (red pulse) after OPEN_S."""
    t.timer = None
    if _ticket is not t:
        return
    if time.monotonic() >= t.until:
        _drop_ticket()
        t.pad.local_pulse("fail")
        print("Pairing: the window did not answer the gesture in time")
        return
    _send(OP_OPEN, t.request, t.ticket)
    t.timer = state.call_later_if_running(OPEN_EVERY_S, _open_tick, t)


def _still_held(c: Ctrl) -> bool:
    """Whether pad c is connected with Create + Options down: a pad that went away during the hold reports no release."""
    return not c.closing and c.mask & ARM_BITS == ARM_BITS


def _issue(c: Ctrl) -> None:
    """Create + Options were held long enough on pad c: a fresh ticket for the window's request, sent to the PC."""
    global _ticket, _hold
    _hold = None
    now = time.monotonic()
    r = _request
    if r is None or not _still_held(c):
        return
    if not request_alive(now):          # its hellos stopped (a network gap): the hold goes on and counts once they are back
        if (h := state.call_later_if_running(OPEN_EVERY_S, _issue, c)) is not None:
            _hold = (c, h)
        return
    _drop_ticket()
    t = _ticket = _Ticket(r.session, pairing.new_session(), c, now + OPEN_S)
    c.local_pulse("pair_armed")
    print("Pairing: Create + Options held - ticket sent to the receiver")
    _open_tick(t)


def _watch_hold(c: Ctrl) -> None:
    """While a request is alive: start the hold timer when Create + Options are both down on a pad, cancel it on release."""
    global _hold
    held = c.mask & ARM_BITS == ARM_BITS
    if held and _hold is None:
        if (h := state.call_later_if_running(ARM_HOLD_S, _issue, c)) is not None:
            _hold = (c, h)
    elif not held and _hold is not None and _hold[0] is c:
        _drop_hold()


def _finish(s: _Session) -> None:
    """The whole sequence matched: save the key, switch the codec to it, confirm to the receiver (repeated)."""
    global current
    if s.derived is None:                            # _armed runs only after the reveal
        return
    key = s.derived.key
    try:
        pairing.save_key(C.PAIR_FILE, key)
    except OSError as e:
        print(f"Pairing: cannot save the key to {C.PAIR_FILE}: {e}")
        _end(s, PAIR_SAVE_FAILED)
        return
    _cancel_timers(s)
    s.status = PAIR_DONE
    C.KEY = key.encode()
    net.link.codec.key = C.KEY
    confirm = pairing.confirmation(key, s.session)
    _send_status(s, confirm)
    for delay in DONE_REPEATS:
        if (t := state.call_later_if_running(delay, _send_status, s, confirm)) is not None:
            s.timers.append(t)
    s.pad.local_pulse("pair_ok")
    current = None
    print(f"Pairing done: new HMAC key {pairing.fingerprint(key)} saved to {C.PAIR_FILE}")


def _armed(s: _Session, c: Ctrl) -> None:
    """After the reveal: check each newly pressed sequence button of the arming pad against the next expected one."""
    if c is not s.pad or s.derived is None:
        return
    rising = c.mask & ~s.prev_mask & SAS_BITS_ALL
    s.prev_mask = c.mask
    if not rising:
        return
    if rising != s.derived.sequence[s.presses]:     # a wrong button, or two at once: the attempt is over
        _end(s, PAIR_WRONG)
        return
    s.presses += 1
    if s.presses == SAS_LEN:
        _finish(s)
    else:
        _send_status(s)


def bt_pair_open(now: float) -> bool:
    """Whether Create + Options were held on a connected pad within the last BT_PAIR_OPEN_S (keyless Bluetooth pairing)."""
    return now < _bt_open_until


def _bt_opened(c: Ctrl) -> None:
    """The hold lasted ARM_HOLD_S: open the Bluetooth pairing window (a pulse unless the receiver pairing just pulsed)."""
    global _bt_hold, _bt_open_until
    _bt_hold = None
    if not _still_held(c):
        return
    _bt_open_until = time.monotonic() + BT_PAIR_OPEN_S
    if _ticket is None and current is None:
        c.local_pulse("pair_armed")
    print(f"Bluetooth: Create + Options held - the window may pair a new pad for {BT_PAIR_OPEN_S:g} s")


def _watch_bt_hold(c: Ctrl) -> None:
    """Without a key: start the Bluetooth window's hold timer when Create + Options are both down, cancel it on release."""
    global _bt_hold
    held = c.mask & ARM_BITS == ARM_BITS
    if held and _bt_hold is None:
        if (h := state.call_later_if_running(ARM_HOLD_S, _bt_opened, c)) is not None:
            _bt_hold = (c, h)
    elif not held and _bt_hold is not None and _bt_hold[0] is c:
        _bt_hold[1].cancel()
        _bt_hold = None


def pad_gone(c: Ctrl) -> None:
    """Pad c disconnected (called when its Ctrl is closed): a pairing bound to it can never finish, so it ends now.

    A pad that comes back is a new Ctrl, whose presses do not count; without this the window waited for the sequence until
    PAIR_TIMEOUT_S. After the ticket alone the window's request goes on: the gesture can be made again, on any pad.
    """
    if _hold is not None and _hold[0] is c:
        _drop_hold()
    if _ticket is not None and _ticket.pad is c:
        _drop_ticket()
    if current is not None and current.pad is c:
        _end(current, PAIR_CANCELLED)


def on_mask(c: Ctrl) -> None:
    """A button change of pad c (called after every button change; returns at once when nothing is pairing)."""
    s = current
    if s is not None and s.status == PAIR_ARMED:
        _armed(s, c)
    # also next to a running exchange: the window that started it may be gone (a receiver restart), and its new request must not
    # wait for PAIR_TIMEOUT_S - the ticket's hello ends the old one (_start)
    if _request is not None and _ticket is None and request_alive(time.monotonic()):
        _watch_hold(c)
    if not net.link.keyed() and (_bt_hold is not None or ((p := bt_panel_open) is not None and p(time.monotonic()))):
        _watch_bt_hold(c)             # after the receiver pairing's own timer: one pulse when both fire together


def reset() -> None:
    """Forget any request, ticket and session, the budget and the Bluetooth pairing window (tests, shutdown)."""
    global current, _request, _refused, _other_replied, _bt_hold, _bt_open_until
    if current is not None:
        _cancel_timers(current)
    _drop_ticket()
    _drop_hold()
    if _bt_hold is not None:
        _bt_hold[1].cancel()
    _bt_hold, _bt_open_until = None, float("-inf")
    current, _request, _refused, _other_replied = None, None, None, float("-inf")
    _reveals.clear()
