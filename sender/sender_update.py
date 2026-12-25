"""Sender: update on a command from the receiver (the "Update" button in the PC window).

CMD_UPDATE -> gitupdate.git_update in the repository folder (the parent of sender/), as the repository owner when the
sender runs as root (the service): update_channel "stable" = the newest release tag signed with a key from
common/allowed_signers, "main" = git pull --ff-only of the default branch, unverified -> build packet carrying the state
(UPD_*) -> once new code is in place the sender notes the probation (gitupdate.begin_probation) and restarts (os.execv:
same PID, so systemd notices nothing; a manually started sender comes back too).
Only the default branch is updated: a side branch or a detached HEAD is reported as a failure with the fix.
The build packet (commit, commit time, state) is sent every 5 s - the receiver window shows the sender's version.

Probation (init / note_alive): the new code counts as healthy once its ping loop has run for gitupdate.HEALTHY_S. A
watchdog thread (independent of the event loop) rolls the repository back to the previous commit and re-executes the
sender if that has not happened within gitupdate.PROBATION_S; a start that finds the probation note from an earlier start
of the new code (it died before it was healthy) rolls back at once. New code that cannot even import is rolled back by
the service's OnFailure unit (sender/service/rollback.py). After a rollback the next start reports it to the window
("rolled back: ...", the updmsg packet with UPD_FAILED).
"""
import asyncio
import contextlib
import os
import socket
import sys
import threading
import time
from collections.abc import Callable

import gitupdate
import proto
import sender_batt
import sender_net as net
import sender_rt
import sender_state as state
from proto import BATT_UNKNOWN, T_BUILD3, T_UPDMSG, UPD_DONE, UPD_NONE, UPD_RUNNING, utf8_field
from sender_config import C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIREMENTS = "sender/requirements.txt"
T_UPDMSG_MAX = proto.BODY[T_UPDMSG].size
INTERRUPTED = "update interrupted by an error"
REPEAT_GUARD_S = 30.0          # the command arrives 3x (UDP) - further ones within this time are ignored
TEXT = {proto.UPD_NO_CHANGE: "already up to date", UPD_DONE: "updated - restarting",
        proto.UPD_NOT_GIT: "folder is not a git clone (git clone https://github.com/matt400/controller-udp-bridge)",
        proto.UPD_NO_GIT: "git not installed (doas apk add git)", proto.UPD_FAILED: "update failed"}

version = ("", 0, "")          # (commit, commit time, title) - set in init()
status = UPD_NONE
fail_msg = ""                  # reason of the last git pull failure - sent with every build packet while the state is a failure
_last = float("-inf")           # time of the last update; -inf = never (monotonic() can be below the guard time after boot)
_probation_t: float | None = None    # monotonic start of this process while its code is on probation, else None
_pinged = False                      # the ping loop ran at least once during the probation
_probation_lock = threading.Lock()
_watchdog: threading.Timer | None = None
_exec: Callable[[str, list[str]], object] = os.execv     # tests replace it


def init() -> None:
    """Read the current git version of the sender's checkout once at startup and log it; then the probation note."""
    global version
    version = gitupdate.git_version(ROOT)
    if version[0]:
        print(f"Sender version {version[0]} ({time.strftime('%Y-%m-%d', time.localtime(version[1]))}): {version[2]}")
    check_probation()


def check_probation() -> None:
    """Act on the note an update left (gitupdate.UPDATE_STATE).

    A rollback note: report it to the window from now on and drop it. A probation note: the first start of the new code
    starts the watchdog; a later one means the new code died before it was healthy - roll back at once.
    """
    global status, fail_msg, _probation_t, _watchdog
    st = gitupdate.note_boot(ROOT)
    kind = st.get("state")
    if kind == gitupdate.ROLLED_BACK:
        status, fail_msg = proto.UPD_FAILED, gitupdate.ROLLBACK_PREFIX + gitupdate.rollback_text(st)
        print(f"Update: {fail_msg}")
        gitupdate.clear_update_state(ROOT)
    elif kind == gitupdate.PROBATION:
        if st.get("boots", 1) > 1:
            if not roll_back("the new version stopped before it was healthy"):
                _probation_t = time.monotonic()      # it runs on: once healthy the note goes, or a later start would undo it
            return
        _probation_t = time.monotonic()
        _watchdog = threading.Timer(gitupdate.PROBATION_S, _probation_expired)
        _watchdog.daemon = True
        _watchdog.start()
        print(f"Update: the new version is on probation - rolled back unless healthy within {gitupdate.PROBATION_S:g} s")


def note_alive() -> None:
    """The ping loop ran once more (sender_net.pinger): after HEALTHY_S of that the new code is healthy, the note goes."""
    global _probation_t, _pinged
    if _probation_t is None:
        return
    _pinged = True
    with _probation_lock:
        if _probation_t is None or time.monotonic() - _probation_t < gitupdate.HEALTHY_S:
            return
        _probation_t = None
        if _watchdog is not None:
            _watchdog.cancel()
    gitupdate.clear_update_state(ROOT)
    print("Update: the new version is healthy")


def on_exit() -> None:
    """The sender stops on purpose (SIGTERM, a restart): a new version whose ping loop already ran is not a failed update.

    Without this a quick service restart during the probation would look, at the next start, like new code that died.
    """
    global _probation_t
    if _probation_t is not None and _pinged and not state.restart:
        _probation_t = None
        gitupdate.clear_update_state(ROOT)


def _probation_expired() -> None:
    """The watchdog: the ping loop never ran long enough (a hang, a stuck start) - roll back."""
    with _probation_lock:
        if _probation_t is None:
            return
    roll_back(f"no ping loop within {gitupdate.PROBATION_S:g} s of the start")


def roll_back(reason: str) -> bool:
    """Reset the repository to the commit before the update and run the previous version in this process (os.execv).

    Returns False when it could not be undone; after a rollback it does not return (outside the tests).
    """
    global _probation_t
    err = gitupdate.rollback(ROOT, reason)
    if err:
        print(f"Update: cannot roll back ({reason}): {err}")
        return False
    _probation_t = None
    print(f"Update: rolled back ({reason}) - restarting with the previous version")
    sys.stdout.flush()
    sender_rt.before_exec()
    _exec(sys.executable, [sys.executable, *sys.orig_argv[1:]])
    return True


def send_build() -> None:
    """Send the build3 packet: commit, commit time, update status, the Wake-on-LAN target and the device's battery.

    After a failed update the failure reason (updmsg) goes first - the window shows it even if the build packet is
    lost, and also after the user clicks Update again within REPEAT_GUARD_S (the sender then does not try twice).
    The Wake-on-LAN MAC and broadcast address let the window show what was detected; a device without a battery sends
    BATT_UNKNOWN.
    """
    if status == proto.UPD_FAILED and fail_msg:
        net.emit(T_UPDMSG, 255, utf8_field(fail_msg, T_UPDMSG_MAX, "…"))   # git speaks Polish here: no half letters
    commit = version[0].encode("ascii", "replace")[:7]
    import sender_wol                 # sender_wol imports sender_net, which imports this module
    mac = sender_wol.target_mac() or bytes(6)
    bcast = sender_wol.cfg.bcast or sender_wol.auto_bcast()
    addr = socket.inet_aton(bcast) if bcast else bytes(4)
    batt = sender_batt.read()
    net.emit(T_BUILD3, 255, commit, version[1], status, mac, addr, BATT_UNKNOWN if batt is None else batt)


async def run() -> None:
    """Perform an update requested by the receiver.

    The command arrives several times (UDP redundancy), so a call is ignored while an update is running or within
    REPEAT_GUARD_S of the previous one. Steps: mark the state as running and tell the receiver, run the blocking
    `git pull` in a worker thread (so the event loop keeps serving the pads), log the outcome, warn if the
    requirements file changed or the repository needs credentials, then send the final state three times (UDP) so it
    reaches the receiver before a possible restart. If new code was pulled, the sender restarts.
    """
    global status, _last, fail_msg
    now = time.monotonic()
    if status == UPD_RUNNING or now - _last < REPEAT_GUARD_S:
        return
    _last, status = now, UPD_RUNNING
    try:
        await _pull_and_report()
    finally:
        if status == UPD_RUNNING:            # an exception or a cancel in the middle: never leave "running" behind (the window shows it)
            status, fail_msg = proto.UPD_FAILED, INTERRUPTED
            with contextlib.suppress(Exception):
                send_build()


def _update_running() -> gitupdate.PullResult:
    """gitupdate.git_update measured from the RUNNING code, not from HEAD (blocking: git).

    The code on disk can be newer than this process (a git pull by hand, a restart that failed): "no change" would then leave the
    old code running for good, and a rollback would go to a commit that never ran here.
    """
    st, msg, old, new, files = gitupdate.git_update(ROOT, C.UPDATE_CHANNEL, default_branch_only=True)
    cur = version[0]
    if st in (UPD_DONE, proto.UPD_NO_CHANGE) and cur and new and not old.startswith(cur):
        ran = gitupdate.git(ROOT, "rev-parse", cur).stdout.strip()
        if ran and ran != new:
            print(f"Update: this process runs {cur}, the code on disk was already at {old[:gitupdate.COMMIT_ABBREV_LEN]}")
            st, old, files = UPD_DONE, ran, gitupdate.git(ROOT, "diff", "--name-only", ran, new).stdout.splitlines()
    return gitupdate.PullResult(st, msg, old, new, files)


async def _pull_and_report() -> None:
    """The body of run(): git pull in a worker thread, log the outcome, send the final state, restart after new code."""
    global status, fail_msg
    print(f"Update requested from PC - channel {C.UPDATE_CHANNEL}")
    send_build()
    st, msg, old, new, files = await asyncio.to_thread(_update_running)
    status, fail_msg = st, msg if st == proto.UPD_FAILED else ""
    detail = msg or (f"{old[:7]} -> {new[:7]}" if st == UPD_DONE else ROOT if st == proto.UPD_NOT_GIT else "")
    print(f"Update: {TEXT.get(st, st)}" + (f" ({detail})" if detail else ""))
    if st == proto.UPD_FAILED and gitupdate.is_auth_error(msg):
        print("Update: no access to the private repository from the service - run once on the phone: "
              f"{os.path.join(ROOT, 'sender', 'setup-update-key.sh')}")
    if st == UPD_DONE and REQUIREMENTS in files:
        print(f"Update: {REQUIREMENTS} changed - install new packages (doas apk add ... / pip install --require-hashes -r)")
    for _ in range(3):                       # the result must reach the receiver before the restart (failure reason: send_build)
        send_build()
        await asyncio.sleep(0.05)
    if st == UPD_DONE:
        try:
            gitupdate.begin_probation(ROOT, old, new)
        except OSError as e:
            print(f"Update: cannot note the probation ({e}) - no automatic rollback for this update")
        restart()


def restart() -> None:
    """End main() (pads are cleaned up as on SIGTERM); afterwards the __main__ block performs os.execv.

    Cancelling the main task is enough: state.restart tells the entry point to re-exec the process instead of exiting.
    """
    state.restart = True
    if state.main_task is not None:
        state.main_task.cancel()
