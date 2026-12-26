r"""Receiver: update from GitHub (git pull) - the "Update" button in the window, the tray menu or update.bat.

update() -> Result:
  1. the repository folder (the parent of receiver/) must be a git clone - a downloaded ZIP has no history; an elevated
     receiver refuses git while a regular user can change the folder or its .git (rx_security.code_exposed)
  2. gitupdate.git_update by update_channel: "stable" (the default) = a fast-forward to the newest release tag v* signed
     with a key from common/allowed_signers (nothing signed = refused, with the reason); "main" = git pull --ff-only of the
     main branch, unverified. Only a fast-forward: local changes in code files or own commits -> git's message, nothing is
     overwritten or merged. Without login windows (QUIET_ENV) and with a time limit - a pull from a background process
     could otherwise wait for an invisible Git Credential Manager window, the button stuck on "Updating..."
  2a. code downloaded earlier but not started (a failed restart, a git pull from the console): the pull finds nothing new, but
     the running receiver is older than HEAD -> a restart as well (not "You have the latest version" with the old code running on)
  3. receiver/requirements.txt changed -> pip install -r (new libraries; the file is a lock with hashes generated from
     requirements.in, installed with --require-hashes and wheels only)
The user's settings (console.json, settings.json, remap.json, receiver_ui.ini) are in .gitignore - a pull does not touch them.
After the new code is downloaded (before the restart) a copy of the settings files (rx_backup.files) is made in receiver/backups/
(rx_backup, the last 5, restore in the window: Settings -> Backups) - the new version may fix them at startup.
After a successful update the window restarts the receiver (the new code only runs in a new process). The new code is on
probation (gitupdate.begin_probation): startup_check() at the next start counts the start and watches it - the network
thread (and the window, unless it waits for a pad) must be up for gitupdate.HEALTHY_S within gitupdate.PROBATION_S, and a
start that finds an earlier start of the new code never became healthy rolls back at once. A rollback resets the
repository to the previous commit and starts the receiver again; that start reports "update rolled back" in the window.
New code that fails before startup_check() (a module that does not import) is undone by rx_rescue.

Running without a window: python receiver\rx_update.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))   # proto.py is shared, it lives in common/

import gitupdate
import rx_backup
import rx_events as ev
import rx_security
from proto import UPD_DONE, UPD_FAILED, UPD_NO_CHANGE, UPD_NO_GIT, UPD_NONE, UPD_NOT_GIT, UPD_RUNNING
from fileio import ConfigError, load_config
from rx_config import DEFAULTS, HERE, C, default_config
from rx_i18n import _, set_lang

ROOT: Final = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIREMENTS: Final = "receiver/requirements.txt"
PULL_TIMEOUT_S: Final = 90            # git pull (network); longer = an error instead of a hanging button

PIP_TIMEOUT_S: Final = 600
FETCH_TIMEOUT_S: Final = 60
SHORT_HASH: Final = 7
# the percentages reported by update(): fixed stages (the window adds the sender wait above PCT_INSTALLED and 100 before the restart)
PCT_PULL, PCT_PULLED, PCT_BACKED_UP, PCT_INSTALLED = 5, 60, 75, 90


@dataclass(frozen=True)
class Result:
    """The outcome of an update."""

    ok: bool                  # no error (also "no changes")
    changed: bool             # new code downloaded - a restart is needed
    text: str                 # message for the window / console
    old: str = ""
    new: str = ""


# result of the sender update (the build packet) -> text in the window
SENDER_TEXT: Final = {
    UPD_NO_CHANGE: "nadajnik: najnowsza wersja",
    UPD_DONE: "nadajnik: zaktualizowany, uruchamia się od nowa",
    UPD_NOT_GIT: "nadajnik: jego folder to nie klon git - na urządzeniu nadajnika: "
                 "git clone https://github.com/matt400/controller-udp-bridge i doas ./install-service.sh z nowego folderu",
    UPD_NO_GIT: "nadajnik: brak git na urządzeniu nadajnika (doas apk add git)",
    UPD_FAILED: "nadajnik: git pull nie powiódł się (szczegóły w logu nadajnika)",   # an older sender without a reason
    UPD_RUNNING: "nadajnik jeszcze pobiera aktualizację - jego wersję zobaczysz przy „Nadajnik online”",
}
_version: tuple[Any, ...] | None = None


def version() -> tuple[Any, ...]:
    """Return the receiver code version (commit, time, title) - computed once, the code changes only with a restart.

    Unknown without a git this process may run (_find_git): gitupdate would look for one in PATH itself.
    """
    global _version
    if _version is None:
        git = _find_git()[0]
        _version = gitupdate.git_version(ROOT, git) if git else gitupdate.GitVersion("", 0, "")
    return _version


def running(root: str = ROOT) -> str:
    """Return the commit of the running code (from version(), computed at startup) - only for the receiver's own repository."""
    return version()[0] if root == ROOT else ""


def describe(commit: str, ts: float) -> str:
    """Describe a version as 'a1b2c3d · 12.10.2026' or "unknown" (a folder without git)."""
    if not commit:
        return _("nieznana")
    return f"{commit} · {time.strftime('%d.%m.%Y', time.localtime(ts))}" if ts else commit


def sender_state(build: Sequence[Any] | None, old_commit: str = "") -> int | None:
    """Return the sender update state from the build packet.

    After downloading code the sender restarts (os.execv) and the new process reports UPD_NONE - when the receiver
    takes longer to update (e.g. pip install), that is the only state the window sees, so the commit decides: one
    different from the one before the update (old_commit) = updated, not "the sender did not answer".
    """
    return None if build is None else _state_of(build, old_commit)


def _state_of(build: Sequence[Any], old_commit: str) -> int:
    """Return the update state of a sender that did send its build packet."""
    if old_commit and build[0] and build[0] != old_commit and build[2] in (UPD_NONE, UPD_RUNNING):
        return UPD_DONE
    return int(build[2])


def sender_text(build: Sequence[Any] | None, msg: str = "", old_commit: str = "") -> str:
    """Describe the sender update result from the build packet (None = a sender older than this feature).

    msg is the failure reason (updmsg); old_commit the sender commit before the update (see sender_state).
    """
    if build is None:
        return _("nadajnik w starej wersji - zaktualizuj go raz ręcznie (git pull na urządzeniu nadajnika)")
    state = _state_of(build, old_commit)
    if state == UPD_FAILED and msg.startswith(gitupdate.ROLLBACK_PREFIX):
        return _("nadajnik: aktualizacja wycofana, powód: {reason}").format(reason=msg[len(gitupdate.ROLLBACK_PREFIX):])
    if state == UPD_FAILED and msg:
        text = _("nadajnik: git pull nie powiódł się: {msg}").format(msg=msg)
        if gitupdate.is_auth_error(msg):
            text += " · " + _("usługa nadajnika nie ma dostępu do prywatnego repozytorium - na urządzeniu nadajnika raz: "
                              "sender/setup-update-key.sh (klucz tylko do odczytu, instrukcja w skrypcie)")
        return text
    return _(SENDER_TEXT.get(state, "nadajnik nie odpowiedział"))


# ---------------- checking whether GitHub has a newer version (in the background, without downloading code) ----------------
CHECK_FIRST_S: Final = 20.0           # the first check after startup (pads and the window first)
CHECK_EVERY_S: Final = 30 * 60.0
# in the background git must not ask for anything: no Git Credential Manager login window and no terminal prompt
QUIET_ENV: Final = {"GCM_INTERACTIVE": "never", "GIT_TERMINAL_PROMPT": "0"}


@dataclass(frozen=True)
class Available:
    """What a background check found: how far GitHub is ahead of the running version."""

    behind: int               # this many commits GitHub has beyond the receiver version (0 = up to date)
    subject: str = ""         # the title of the newest of them
    commit: str = ""          # its short hash (7 characters) - the window uses it to tell that this is a new update to report


available: Available | None = None               # the Available from the last successful check, or None (not checked / error)
_checking = False                               # start_checker ran: a changed channel is checked at once
# a background git fetch and a git pull from the button at the same time would fight over the same refs ("cannot lock ref ...") - the pull
# could
# fail. An update waits for a running check; a check skips its turn while an update is running.
_git_lock = threading.Lock()


def _find_git() -> tuple[str | None, str]:
    """Git for this process, and the folder that blocks a registered install ("" = nothing blocks it).

    As administrator only a machine-wide install no ordinary user can change (rx_security.trusted_git): Program Files on
    C:, or the install the registry names; never PATH or a per-user one, folders any program of the user can write to.
    """
    if os.name == "nt":
        import rx_winapi
        if rx_winapi.is_admin():
            return rx_security.trusted_git()
    return gitupdate.find_git(), ""


def channel() -> str:
    """The update channel from the configuration (update_channel; stable when the configuration is not loaded)."""
    return str(getattr(C, "UPDATE_CHANNEL", gitupdate.CHANNEL_STABLE))


def check_available(root: str = ROOT, git: str | None = None) -> Available | None:
    """Run git fetch (no file changes) and compare with the branch on GitHub.

    Returns Available, or None (no git / network / tracking branch - the window then simply shows nothing).
    """
    git = git or _find_git()[0]
    if git is None or not os.path.isdir(os.path.join(root, ".git")):
        return None
    if rx_security.code_exposed():
        return None                            # git as administrator in a user-writable .git = their hooks / config run elevated
    if not _git_lock.acquire(blocking=False):
        return None                            # an update is running - we will check next time
    try:
        return _check(root, git)
    finally:
        _git_lock.release()


def _target(root: str, git: str) -> str | None:
    """What an update would move to: the newest signed release (stable) or the upstream branch (main); None = nothing valid.

    Fetches first (no file changes). A release whose signature does not check out is not offered.
    """
    if channel() == gitupdate.CHANNEL_MAIN:
        if gitupdate.git(root, "fetch", "--quiet", git_exe=git, timeout=FETCH_TIMEOUT_S, env=QUIET_ENV).returncode:
            return None
        return "@{u}"
    if not gitupdate.has_signers():
        return None
    if gitupdate.git(root, "fetch", "--quiet", "--tags", "origin", git_exe=git, timeout=FETCH_TIMEOUT_S, env=QUIET_ENV).returncode:
        return None
    tag = gitupdate.latest_release(root, git)
    if not tag or gitupdate.verify_release(root, tag, git):
        return None
    return f"refs/tags/{tag}^{{commit}}"


def _check(root: str, git: str) -> Available | None:
    """Fetch the upstream and count the commits between the running version and the target (see _target).

    Available(0) when up to date, None on any failure.
    """
    try:
        target = _target(root, git)
        if target is None:
            return None
        # from the RUNNING version, not from HEAD: code downloaded but not started is still an update to do
        p = gitupdate.git(root, "rev-list", "--count", f"{running(root) or 'HEAD'}..{target}", git_exe=git)
        if p.returncode:
            return None
        behind = int(p.stdout.strip() or 0)
        if not behind:
            return Available(0)
        head = gitupdate.git(root, "log", "-1", "--format=%h%x00%s", f"--abbrev={SHORT_HASH}", target, git_exe=git).stdout.strip()
        commit, _sep, subject = head.partition("\0")
        return Available(behind, subject, commit[:SHORT_HASH])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _checker(stop: threading.Event) -> None:
    """Thread body: wait CHECK_FIRST_S, then check every CHECK_EVERY_S.

    _check_once stores the result in `available` and logs a newly found update once.
    """
    if stop.wait(CHECK_FIRST_S):
        return
    while True:
        _check_once()
        if stop.wait(CHECK_EVERY_S):
            return


def _check_once() -> None:
    """One background check; a failed one (no network) keeps the last result, one of a channel left meanwhile is done again.

    The check channel_changed() starts gives up at once while this one holds the git lock, so nobody else would ask for the new channel.
    """
    global available
    asked = None
    while asked != channel():
        asked = channel()
        r = check_available()
    if r is None:
        return
    if r != available and r.behind:
        print(f"Update available: {r.behind} change(s), latest {r.commit} {r.subject}")
        ev.info(_("Dostępna aktualizacja - nowych zmian: {n}").format(n=r.behind) + (f" - {r.subject}" if r.subject else ""))
    available = r


def channel_changed() -> None:
    """Another update channel in the settings: what was found on the old one is not offered any more, the new one is checked now."""
    global available
    available = None
    if _checking:
        threading.Thread(target=_check_once, name="update check", daemon=True).start()


def start_checker(stop: threading.Event) -> None:
    """A background thread: checks GitHub every CHECK_EVERY_S, the result in rx_update.available (the window reads it every 400 ms)."""
    global _checking
    _checking = True
    threading.Thread(target=_checker, args=(stop,), name="update check", daemon=True).start()


def update(root: str = ROOT, git: str | None = None, pip: bool = True, progress: Callable[[int], None] | None = None) -> Result:
    """Update the code by the channel (see the module docstring), then a settings backup and (when requirements changed) pip.

    Also covers code that is already on disk but not yet running (see the module docstring, 2a). The git lock keeps the pull from
    colliding with the background check. progress(percent) is called at the stages (pull, backup, pip) from this thread -
    the window shows it next to the button label; the stages are fixed steps, not a measurement of the download.
    """
    report = progress or (lambda _pct: None)
    if not os.path.isdir(os.path.join(root, ".git")):
        return Result(False, False, _("Folder nie jest repozytorium git (pobrany jako ZIP?) - sklonuj: "
                                      "git clone https://github.com/matt400/controller-udp-bridge"))
    blocked = ""
    if git is None:
        git, blocked = _find_git()
    if blocked:
        return Result(False, False, rx_security.git_exposed_text(blocked))
    if git is None:
        return Result(False, False, _("Nie znaleziono git w Program Files - zainstaluj Git for Windows dla wszystkich "
                                      "użytkowników (git-scm.com)"))
    if rx_security.code_exposed():
        # fetch / pull run hooks (reference-transaction, post-merge) and config commands (core.sshCommand, ...) from .git:
        # with a user-writable .git that is the user's code running as administrator
        return Result(False, False, _("Aktualizacja wstrzymana: folder receivera może zmienić zwykły użytkownik, a git działa "
                                      "jako administrator. Użyj Ustawienia → Bezpieczeństwo → „Zabezpiecz folder”."))
    report(PCT_PULL)
    with _git_lock:                            # not during a background check of GitHub
        state, msg, old, new, files = gitupdate.git_update(root, channel(), git, env=QUIET_ENV, timeout=PULL_TIMEOUT_S)
    report(PCT_PULLED)
    if state == UPD_FAILED:
        return Result(False, False, _("Aktualizacja nie powiodła się: {msg}").format(msg=msg), old, old)
    cur = running(root)
    if state != UPD_DONE and not (cur and new and not new.startswith(cur)):
        return Result(True, False, _("Masz najnowszą wersję"), old, new)
    if cur and not old.startswith(cur):
        # code on disk that never ran (the previous restart failed, a pull from the console), alone or under what came now: the
        # changes (pip!) and the version to go back to count from the one that runs
        ahead = old
        old = gitupdate.git(root, "rev-parse", cur, git_exe=git).stdout.strip() or cur
        files = gitupdate.git(root, "diff", "--name-only", old, new, git_exe=git).stdout.splitlines()
        print(f"Update: code {ahead[:SHORT_HASH]} already downloaded, running {cur} - restart needed")
    try:
        count = gitupdate.git(root, "rev-list", "--count", f"{old}..{new}", git_exe=git).stdout.strip() or "?"
    except (OSError, subprocess.SubprocessError):       # only a number for the message: the backup, pip and the probation must follow
        count = "?"
    text = _("Zaktualizowano (zmian: {n}): {old} → {new}").format(n=count, old=old[:SHORT_HASH], new=new[:SHORT_HASH])
    text += " · " + _backup(old, new)
    report(PCT_BACKED_UP)
    if pip and REQUIREMENTS in files:
        print("Update: requirements.txt changed - pip install -r (can take a few minutes)")
        text += " · " + install_requirements(root)
    report(PCT_INSTALLED)
    try:
        gitupdate.begin_probation(root, old, new, git)      # the next start watches the new code (startup_check)
    except OSError as e:
        print(f"Update: cannot note the probation ({e}) - no automatic rollback for this update")
    return Result(True, True, text, old, new)


# ---------------- probation after an update: the new code must come up, or it is rolled back ----------------
rolled_back = ""                 # a rollback the start found (gitupdate.rollback_text), shown in the window; "" = none
_up: set[str] = set()            # the parts that came up in this process (mark_up): "net", "gui"


def mark_up(part: str) -> None:
    """A part of the receiver came up (receiver_controller: "net"; rx_qt: "gui")."""
    _up.add(part)


def _relaunch() -> None:
    """Start the receiver again (the rolled-back code) and end this process at once (nothing of it is trusted to clean up)."""
    import rx_winapi
    rx_winapi.release_single_instance()
    try:
        rx_winapi.relaunch({}, admin=rx_winapi.is_admin())
    except OSError as e:
        print(f"Update: restart after the rollback failed: {e!r} - start the receiver again")
    os._exit(0)


restart_after_rollback: Callable[[], None] = _relaunch       # tests replace it


def startup_check(needed: Collection[str], stop: threading.Event, root: str = ROOT) -> None:
    """At startup: report a rollback, or watch the new code on probation (see the module docstring).

    Args:
        needed: The parts that must come up (mark_up) for the new code to count as healthy.
        stop: Set when the receiver stops (a stop of a healthy start clears the note: a quick restart is no failure).
        root: The repository.
    """
    global rolled_back
    st = gitupdate.note_boot(root)
    kind = st.get("state")
    if kind == gitupdate.ROLLED_BACK:
        rolled_back = gitupdate.rollback_text(st)
        gitupdate.clear_update_state(root)
        print(f"Update rolled back: {rolled_back}")
    elif kind == gitupdate.PROBATION:
        # one that could not be undone runs on, watched like a first start: otherwise a later start would undo a healthy version
        if st.get("boots", 1) > 1 and _roll_back(root, "the new version stopped before it was healthy"):
            return
        print(f"Update: the new version is on probation - rolled back unless it is up within {gitupdate.PROBATION_S:g} s")
        threading.Thread(target=_watch, args=(root, frozenset(needed), stop), name="update probation", daemon=True).start()


def announce_rollback() -> None:
    """Put the rollback startup_check found into the event log (apart from it: the window's language is set only after it ran)."""
    if rolled_back:
        ev.warn(_("Aktualizacja wycofana, powód: {reason}").format(reason=rolled_back))


def _watch(root: str, needed: frozenset[str], stop: threading.Event) -> None:
    """The probation watchdog: healthy = every needed part up for HEALTHY_S; nothing by PROBATION_S = roll back.

    A rollback that fails is not tried again, but the watch goes on: when the parts come up late, the note has to go, or the next
    start would undo a version that works.
    """
    start = time.monotonic()
    tried = False
    while True:
        elapsed = time.monotonic() - start
        if needed <= _up and elapsed >= gitupdate.HEALTHY_S:
            gitupdate.clear_update_state(root)
            print("Update: the new version is healthy")
            return
        if elapsed >= gitupdate.PROBATION_S and not tried:
            tried = True
            if _roll_back(root, f"not up within {gitupdate.PROBATION_S:g} s (missing: {', '.join(sorted(needed - _up))})"):
                return
        if stop.wait(0.5):
            if needed <= _up:                   # stopped on purpose after it came up: not a failed update
                gitupdate.clear_update_state(root)
            return


def _roll_back(root: str, reason: str) -> bool:
    """Reset to the commit before the update and start that version (restart_after_rollback); False = it could not be undone."""
    git, _blocked = _find_git()            # never one gitupdate would find in PATH: this process may be an administrator's
    err = gitupdate.rollback(root, reason, git) if git else "no git this process may run"
    if err:
        print(f"Update: cannot roll back ({reason}): {err}")
        return False
    print(f"Update: rolled back ({reason}) - restarting with the previous version")
    restart_after_rollback()
    return True


def _backup(old: str, new: str) -> str:
    """Copy the settings after the new code is downloaded (before we start it); a failed copy does not undo the update."""
    try:
        b = rx_backup.create("update", old, new)
    except OSError as e:
        print(f"Settings backup failed: {e!r}")
        ev.error(_("kopia ustawień nieudana: {err}").format(err=repr(e)))
        return _("kopia ustawień nieudana: {err}").format(err=e)
    if b is None:
        return _("brak ustawień do skopiowania")
    print(f"Settings backup: {b.name} ({', '.join(b.files)})")
    return _("kopia ustawień zapisana")


def _run(cmd: list[str], root: str, timeout: float) -> subprocess.CompletedProcess[str]:
    """Run a command in `root` with captured output and a timeout, without a console window."""
    return subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=gitupdate.NO_WINDOW, check=False)


def _last_lines(text: str, n: int = 3) -> str:
    """Return the last n non-empty lines of a text joined with " / " (the useful end of a pip error)."""
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    return " / ".join(lines[-n:])


def pip_install_cmd(root: str) -> list[str]:
    """Return the pip command that installs the receiver's locked dependencies (hash-checked wheels only).

    With rx_config.PY_FLAGS: pip runs as administrator, and the user's site-packages (.pth files) must not run inside it.
    --isolated: no PIP_* variables and no pip.ini from the user's profile (an index, a target folder, a trusted host).
    """
    from rx_config import PY_FLAGS
    return [sys.executable, *PY_FLAGS, "-m", "pip", "install", "--isolated", "--require-hashes", "--only-binary", ":all:",
            "-r", os.path.join(root, *REQUIREMENTS.split("/"))]


def install_requirements(root: str = ROOT) -> str:
    """Run pip install -r requirements.txt with the receiver's Python; return a message (success, or what to run by hand).

    After an update that changed requirements.txt, and from the window when a dependency is missing (Settings -> Pads).

    pip runs as administrator, so it installs only what the lock file names: exact versions whose SHA-256 must match
    (--require-hashes, also if someone dropped the hashes from the file) and wheels only (--only-binary): an sdist would run its
    build script as administrator.
    """
    from rx_config import PIP_HINT
    try:
        p = _run(pip_install_cmd(root), root, PIP_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        return _("pip nie zadziałał ({msg}) - uruchom jako administrator: {cmd}").format(msg=e, cmd=PIP_HINT)
    if p.returncode:
        return _("pip: {msg}").format(msg=_last_lines(p.stderr or p.stdout, 2))
    return _("nowe biblioteki zainstalowane")


def load_options(folder: str = HERE) -> None:
    """Take the update channel and the language from receiver.toml and settings.json: update.bat runs without rx_config.init."""
    import rx_settings
    try:
        cfg = load_config(default_config(folder), DEFAULTS)
    except ConfigError as e:
        print(f"WARNING: {e} - using the defaults")
        cfg = {}
    wanted = cfg.get("update_channel")
    general = replace(rx_settings.GeneralConfig(), **({"update_channel": wanted} if wanted in gitupdate.CHANNELS else {}))
    saved = rx_settings.load(os.path.join(folder, "settings.json"), rx_settings.defaults(general=general))
    C.UPDATE_CHANNEL = saved.general.update_channel
    set_lang(saved.ui.lang)


def main() -> int:
    """update.bat: update by the channel of the settings, print the result; -> the exit code."""
    rx_security.protect_elevated()       # update.bat run as administrator: git and pip must not read the user's settings
    load_options()
    r = update()
    print(r.text)
    if r.changed:
        print(_("Uruchom ponownie receiver (przycisk Restart w oknie), żeby działał nowy kod."))
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main())
