"""Receiver: the sender's own settings, changed from the Sender tab (no Qt; the window is rx_qt_sendercfg).

What the user chose lives in settings.json (``sender.values``: only what differs from the sender's sender.toml). The sender keeps
its own copy in remote_cfg.json and applies a change at once, so this module only has to
  * ask for every setting (cfgset CFG_GET) when the sender comes online, and fill ``S.sender_cfg`` from the cfgval answers,
  * push the differences once after that ("reconcile"): a sender with a fresh system, or one whose remote_cfg.json was deleted,
    gets the settings from this PC back, and a return to the file's value saved while it was away goes out,
  * send a change (CFG_SET) or a return to the file's value (CFG_RESET) when the user saves the Sender tab.

Only possible with an HMAC key and protocol v3 (``can_send``): the sender refuses anything else, so we do not even try, and the
tab says why.

UDP loses packets: a request goes out three times (the same number, the sender handles it once), a read is repeated by the sender
and, if some settings are still missing after RETRY_S, asked for again (at most MAX_TRIES times). A change that got no answer
within RETRY_S (all its copies fell into one short network gap, too short for the sender to count as offline) starts a new read,
and the reconcile after it sends the change again.

Versions: the setting ids are append-only, so a sender of another version knows a prefix of this receiver's list or more. The
sender marks the last setting of a read (CFGF_LAST), which tells how many it knows: the read is complete without the settings it
lacks, and the push of the differences runs instead of waiting for them forever.
"""
from __future__ import annotations

import itertools
from typing import Any, Final, NamedTuple

import cfgspec
import rx_events as ev
import rx_net
import rx_settings
import rx_state as S
from proto import (BODY, HEADER_LEN, CFG_ALL, CFG_GET, CFG_RESET, CFG_SET, CFGF_LAST, CFGF_REMOTE, CFGR_INVALID, CFGR_NO_KEY,
                   CFGR_OFF, CFGR_OK, CFGR_UNKNOWN, NO_PAD, T_CFGSET, T_CFGVAL)
from rx_i18n import _

RETRY_S: Final = 2.0            # a read that is still incomplete after this long is asked for again
MAX_TRIES: Final = 5
SEND_COPIES: Final = 3
REF_MASK: Final = 0xFFFF
_ref = itertools.count(1)
unsent_resets: set[str] = set()   # "back to the file" chosen while the sender could not get it: goes out in reconcile()
_unanswered: set[str] = set()     # settings changed on an online sender that has not answered yet (Watch._check_answers)


class Row(NamedTuple):
    """The last cfgval of one setting."""

    value: cfgspec.Value        # in use now
    base: cfgspec.Value         # the value from sender.toml (or the default): "reset" goes back to it
    remote: bool                # a change from the window is in force
    result: int                 # CFGR_* of the last answer
    t: float                    # when it arrived (monotonic)


def can_send() -> bool:
    """True when the sender would obey us: we have an HMAC key (so every packet is v3)."""
    return bool(rx_net.codec.key)


def _request(op: int, key: int, value: float = 0.0) -> None:
    """Send one cfgset (three copies of the same packet)."""
    if not can_send() or S.peer is None:
        return
    rx_net.send_repeat(rx_net.codec.pack(T_CFGSET, NO_PAD, op, key, next(_ref) & REF_MASK, value), SEND_COPIES)


def request_all() -> None:
    """Ask the sender for the value of every setting."""
    _request(CFG_GET, CFG_ALL)


def set_value(name: str, value: Any) -> None:
    """Change a setting on the sender (the value is checked first; a bad one raises ValueError)."""
    spec = cfgspec.SPECS[cfgspec.BY_KEY[name]]
    unsent_resets.discard(name)
    if can_send() and S.sender_online():
        _unanswered.add(name)
    _request(CFG_SET, cfgspec.BY_KEY[name], cfgspec.to_wire(spec, cfgspec.check(spec, value)))


def reset(name: str | None = None) -> None:
    """Drop the change of one setting (``None``: of all) - the sender uses the value from its sender.toml again.

    A sender that is away (or no key yet) gets it when it comes online: nothing else would tell it, the entry is gone from
    settings.json by then.
    """
    waiting = _unanswered if can_send() and S.sender_online() else unsent_resets
    waiting.update(cfgspec.BY_KEY if name is None else (name,))
    _request(CFG_RESET, CFG_ALL if name is None else cfgspec.BY_KEY[name])


def sync(old: rx_settings.SenderConfig, new: rx_settings.SenderConfig) -> None:
    """Send what the user changed in the Sender tab: new or changed values as SET, removed ones as RESET."""
    for name, value in new.values.items():
        if old.values.get(name) != value:
            set_value(name, value)
    for name in old.values.keys() - new.values.keys():
        reset(name)


def expected() -> int:
    """How many settings a complete read holds: the ones both sides know (all of ours while the sender's count is unknown)."""
    n = len(cfgspec.SPECS)
    return n if S.sender_cfg_count is None else min(n, S.sender_cfg_count)


def complete() -> bool:
    """True when the sender has answered for every setting it knows (of the ones this receiver knows)."""
    return all(spec.key in S.sender_cfg for spec in cfgspec.SPECS[:expected()])


def clear() -> None:
    """Forget what the sender reported (it came online again, or the window asks for a fresh read)."""
    S.sender_cfg.clear()
    S.sender_cfg_result = None
    S.sender_cfg_count = None


def reconcile() -> int:
    """Push the settings chosen here that the sender does not have; returns how many were sent."""
    sent = 0
    for name, value in rx_settings.cur.sender.values.items():
        row = S.sender_cfg.get(name)
        if row is not None and (row.value != value or not row.remote):
            set_value(name, value)
            sent += 1
    resets = sorted(unsent_resets - rx_settings.cur.sender.values.keys())
    unsent_resets.clear()
    for name in resets:
        row = S.sender_cfg.get(name)
        if row is not None and row.remote:
            reset(name)
            sent += 1
    if resets:
        S.sender_cfg_gen += 1        # the Sender tab's rows still say "waiting for the sender", also when nothing had to be sent
    if sent:
        ev.info(_("Ustawienia nadajnika z tego komputera wysłane ponownie ({n})").format(n=sent))
    return sent


def _value(spec: cfgspec.Spec, number: float) -> cfgspec.Value:
    """The value of a packet as the setting's type; one the sender should not send becomes the nearest limit (the first choice)."""
    try:
        return cfgspec.from_wire(spec, number)
    except ValueError:
        if spec.kind == cfgspec.KIND_CHOICE:
            return spec.choices[0]
        return spec.hi if number > spec.hi else spec.lo


def on_packet(data: bytes, now: float) -> None:
    """Handle a cfgval: remember the row, or the reason the sender refuses all of it (no key / switched off)."""
    key, result, _echo, flags, number, base = BODY[T_CFGVAL].unpack_from(data, HEADER_LEN)
    if flags & CFGF_LAST and key != CFG_ALL:
        S.sender_cfg_count = key + 1    # the last setting of a read: the sender knows this many (more than ours is fine)
    if key == CFG_ALL:                  # an answer about the whole request: the sender refuses it
        _unanswered.clear()
        S.sender_cfg_result = result if result in (CFGR_NO_KEY, CFGR_OFF, CFGR_UNKNOWN) else CFGR_UNKNOWN
        return
    if key >= len(cfgspec.SPECS):
        return                          # a newer sender's setting this receiver does not know (the ids are append-only): skip it
    spec = cfgspec.SPECS[key]
    _unanswered.discard(spec.key)
    if result == CFGR_UNKNOWN:          # an older sender that does not know this setting: no row (its numbers are zeros, not values)
        S.sender_cfg.pop(spec.key, None)
        S.sender_cfg_gen += 1
        return
    S.sender_cfg_result = CFGR_OK
    S.sender_cfg[spec.key] = Row(_value(spec, number), _value(spec, base), bool(flags & CFGF_REMOTE), result, now)
    if result == CFGR_INVALID:
        ev.warn(_("Nadajnik odrzucił wartość ustawienia {name}").format(name=spec.key))
    S.sender_cfg_gen += 1


def _keep_resets() -> None:
    """Changes nobody answered: a return to the file's value waits in unsent_resets (reconcile() finds the others in settings.json)."""
    names = list(_unanswered)           # a copy: the window's thread may add one meanwhile
    _unanswered.difference_update(names)
    unsent_resets.update(n for n in names if n not in rx_settings.cur.sender.values)


class Watch:
    """Asks for the settings when the sender comes online and pushes the differences once the answer is complete."""

    def __init__(self) -> None:
        """Start idle."""
        self.pending = False
        self.tries = 0
        self.t_ask = 0.0
        self.t_change: float | None = None      # when tick() first saw a change without an answer

    def online(self) -> None:
        """The sender came online: forget the old answers and read again."""
        clear()
        self.pending, self.tries, self.t_ask = True, 0, 0.0

    def offline(self) -> None:
        """The sender went away: nothing is pending (the next online starts again)."""
        self.pending = False
        _keep_resets()

    def tick(self, now: float) -> None:
        """Ask (again) until every setting has arrived, then reconcile once.

        Without a key it waits: the first pairing usually happens while the sender is already online, and what was chosen
        in the Sender tab before it has to go out then, not after the sender's next restart.
        """
        if not self.pending:
            self._check_answers(now)
        if not self.pending or not can_send():
            return
        if complete():
            self.pending = False
            reconcile()
        elif S.sender_cfg_result not in (None, CFGR_OK):
            self.pending = False            # a refusal: nothing to retry
        elif now - self.t_ask >= RETRY_S and self.tries < MAX_TRIES:
            self.tries += 1
            self.t_ask = now
            request_all()

    def _check_answers(self, now: float) -> None:
        """Read the settings again when a change has had no answer for RETRY_S: reconcile() then sends what is still missing."""
        if not _unanswered or not S.sender_online(now):
            self.t_change = None
        elif self.t_change is None:
            self.t_change = now
        elif now - self.t_change >= RETRY_S:
            self.t_change = None
            _keep_resets()
            self.online()
