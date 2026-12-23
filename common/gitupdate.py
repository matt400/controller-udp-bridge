"""The code version and the git update, shared by the receiver (rx_update) and the sender (sender_update).

Lives in common/ next to proto.py; the entry scripts put common/ on sys.path, so both sides `import gitupdate`.

The new code runs as root (sender) and as administrator (receiver), so where it comes from matters:

  channel "stable" (the default)  only a release tag ``v*`` signed with a key from ALLOWED_SIGNERS (SSH signatures, checked
                   by ``git verify-tag`` with gpg.minTrustLevel=fully: a valid signature by any other key fails). The signers
                   file is read from the code already installed, never from what was just fetched, so a release cannot vouch
                   for itself. Only a fast-forward to the newest tag is taken (no downgrade, nothing rewritten).
  channel "main"   ``git pull --ff-only`` of the default branch as before - unverified: an explicit choice in the configuration.

Probation and rollback: before the restart into new code the updater writes UPDATE_STATE (in .git, never committed) with
the previous commit. The new process must prove itself within PROBATION_S (each side decides what healthy means); if it
dies or hangs first, rollback() resets the repository to the previous commit and leaves a "rolled back" note that the
next start reports. The sender's systemd unit also runs sender/service/rollback.py (an installed copy, outside the
repository) when the service fails, which covers new code that cannot even start.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from typing import Any, Final, NamedTuple

from fileio import read_json_object, write_json
from proto import UPD_DONE, UPD_FAILED, UPD_NO_CHANGE, UPD_NO_GIT, UPD_NOT_GIT

GIT_PATHS: Final = (r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe")
GIT_TIMEOUT_S: Final = 15
GIT_PULL_TIMEOUT_S: Final = 120
SSH_CONNECT_TIMEOUT_S: Final = 15
DEFAULT_BRANCH: Final = "main"                          # when the clone has no origin/HEAD
COMMIT_ABBREV_LEN: Final = 7                            # the commit hash length shown and sent in the build packet
# the sender's deploy key (read-only) - in .git, so it never ends up in the repository; created by
# sender/setup-update-key.sh. The service (root -> the repository owner) has no SSH agent or password for the key.
DEPLOY_KEY: Final = os.path.join(".git", "dualsense-deploy-key")
# GitHub's published SSH host keys, the only ones an update trusts (both sides): a key learned on first use
# (accept-new) or one from a known_hosts file any program can rewrite would let a spoofed github.com on the LAN serve
# its own code to a process running as root / administrator. A remote on another SSH host fails the check (use https).
GITHUB_KNOWN_HOSTS: Final = os.path.join(os.path.dirname(os.path.abspath(__file__)), "github_known_hosts")
# the generic ending of every connection error - the real reason is in the lines before it
_GENERIC_ERROR_LINES: Final = ("fatal: could not read from remote repository", "please make sure you have the correct access rights",
                               "and the repository exists")
# the first character of a fetch-summary line ("   a1b2..c3d4  main -> origin/main"): git's flag column (space, +, -, *, !, =, t)
_FETCH_REF_FLAGS: Final = " *+-=!t"
_AUTH_ERROR_MARKERS: Final = ("permission denied (publickey", "host key verification failed", "could not read username",
                              "authentication failed", "repository not found", "terminal prompts disabled", "passphrase")
NO_WINDOW: Final = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # creationflags on Windows: no console window flashing up

CHANNEL_STABLE, CHANNEL_MAIN = "stable", "main"
CHANNELS: Final = (CHANNEL_STABLE, CHANNEL_MAIN)
# who may sign a release: an ssh-keygen "allowed signers" file (principal, namespaces="git", key) shipped in the repository
ALLOWED_SIGNERS: Final = os.path.join(os.path.dirname(os.path.abspath(__file__)), "allowed_signers")
RELEASE_GLOB: Final = "v*"
_RELEASE_RE: Final = re.compile(r"v[0-9][0-9A-Za-z._-]{0,40}")
SSH_KEYGEN_PATHS: Final = ("/usr/bin/ssh-keygen", "/bin/ssh-keygen", "/usr/local/bin/ssh-keygen")
NO_SIGNERS: Final = ("no release signing key in common/allowed_signers - updates from the stable channel are blocked "
                     "(docs/SECURITY.md: Updates); update_channel = \"main\" follows the main branch unverified")

# probation after an update (see the module docstring)
UPDATE_STATE: Final = os.path.join(".git", "dualsense-update.json")
PROBATION, ROLLED_BACK = "probation", "rolled_back"
PROBATION_S: Final = 30.0          # the new code must be healthy within this time of its start, or it is rolled back
HEALTHY_S: Final = 10.0            # ... and must have run this long (with its network loop going) to count as healthy
ROLLBACK_PREFIX: Final = "rolled back: "     # the sender's updmsg about a rollback starts with this (the window translates it)
_FULL_HASH_RE: Final = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")


class GitVersion(NamedTuple):
    """The code version of a repository."""

    commit: str         # a 7-character commit hash ("" when unknown)
    commit_time: int    # the commit's unix time
    subject: str        # the commit title


class PullResult(NamedTuple):
    """The outcome of :func:`git_pull`."""

    state: int          # an UPD_* constant
    error: str          # git's message on error, otherwise ""
    old_commit: str
    new_commit: str
    changed_files: list[str]


def find_git(trusted_only: bool = False) -> str | None:
    """Locate the git executable: on PATH first, then the usual Windows install locations; None if not found.

    trusted_only: only the machine-wide Windows installs (GIT_PATHS, Program Files: writable by administrators only) -
    for a process running as administrator, which must not run a git.exe that any program of the user could replace
    (a PATH entry, %LOCALAPPDATA%).
    """
    if trusted_only:
        return next((p for p in GIT_PATHS if os.path.isfile(p)), None)
    if found := shutil.which("git"):
        return found
    per_user = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\cmd\git.exe")
    return next((p for p in (*GIT_PATHS, per_user) if os.path.isfile(p)), None)


def ssh_command(root: str) -> str | None:
    """Build ``GIT_SSH_COMMAND`` for the sender.

    BatchMode means no password prompt (the service has no terminal, git would hang), the host key must be one of GitHub's
    pinned keys (GITHUB_KNOWN_HOSTS - never accepted or added on first use), and the deploy key is used if there is one.

    Args:
        root: The repository root, where the deploy key and known_hosts live (in ``.git``).

    Returns:
        The command line, or None to leave git's own setup unchanged (Windows: its own ssh / plink / Git Credential Manager).
    """
    if os.name != "posix" or "GIT_SSH_COMMAND" in os.environ or "GIT_SSH" in os.environ:
        return None
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={SSH_CONNECT_TIMEOUT_S}",
           "-o", f"UserKnownHostsFile={GITHUB_KNOWN_HOSTS}", "-o", "GlobalKnownHostsFile=none", "-o", "StrictHostKeyChecking=yes"]
    key = os.path.join(root, DEPLOY_KEY)
    if os.path.isfile(key):
        cmd += ["-i", key, "-o", "IdentitiesOnly=yes"]
    return " ".join(shlex.quote(part) for part in cmd)


def _git_process_kwargs(root: str) -> dict[str, Any]:
    """Return the ``subprocess`` keyword arguments for running git in ``root``.

    On POSIX it disables terminal prompts (https without credentials becomes an error instead of waiting for a terminal;
    on Windows the Git Credential Manager may show a login window) and installs the SSH command. Only when running as root
    on a repository owned by someone else does it add user / group switching (with an empty supplementary group list) and a
    HOME that matches that user: the files after a pull then do not belong to root, and git does not refuse to work in
    someone else's repository ("dubious ownership").
    """
    env = dict(os.environ)
    if os.name == "posix":
        env["GIT_TERMINAL_PROMPT"] = "0"
    if ssh := ssh_command(root):
        env["GIT_SSH_COMMAND"] = ssh
    if os.name != "posix" or sys.platform == "win32" or os.geteuid() != 0:     # (sys.platform: POSIX-only calls below are
        return {"env": env}                                                    # skipped by type checkers on Windows)
    stat = os.stat(root)
    if stat.st_uid == 0:
        return {"env": env}
    import pwd      # POSIX only: imported here so that the module still loads on Windows
    try:
        entry = pwd.getpwuid(stat.st_uid)
        home, name = entry.pw_dir, entry.pw_name
    except KeyError:
        home, name = root, str(stat.st_uid)
    env.update(HOME=home, USER=name, LOGNAME=name)
    # extra_groups=[]: without root's groups (e.g. 0) - the git process has only the owner's privileges
    return {"user": stat.st_uid, "group": stat.st_gid, "extra_groups": [], "env": env}


def is_auth_error(message: str | None) -> bool:
    """Tell whether a git error is an access error to a private repository (SSH key / login).

    The fix is ``sender/setup-update-key.sh``.
    """
    lowered = (message or "").lower()
    return any(marker in lowered for marker in _AUTH_ERROR_MARKERS)


def _is_noise(line: str) -> bool:
    """Tell whether a git output line carries no reason for an error.

    Noise is the generic ending of a connection error, git's hints (``hint:``) and the fetch progress (``From ...``,
    ``   a1b2..c3d4  main -> origin/main``, `` * [new branch] ...``).
    """
    lowered = line.lower()
    return lowered.startswith((*_GENERIC_ERROR_LINES, "hint:", "from ")) or (" -> " in line and line[:1] in _FETCH_REF_FLAGS)


def git_error(text: str | None) -> str:
    """Reduce git's output to the reason for an error, in one line.

    The reason starts at the first ``fatal:`` / ``error:`` line (with the files it concerns); hints, fetch progress and the
    generic "Could not read from remote repository..." are left out.
    """
    raw = [line.rstrip() for line in (text or "").splitlines() if line.strip()]
    useful = [line for line in raw if not _is_noise(line)] or raw
    start = next((k for k, line in enumerate(useful) if line.lstrip().lower().startswith(("fatal:", "error:"))), 0)
    return " / ".join(line.strip() for line in useful[start:start + 3])


def git(root: str, *args: str, git_exe: str | None = None, timeout: float = GIT_TIMEOUT_S,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run git in ``root`` (text output; without a console window on Windows).

    Args:
        root: The repository root (the working directory of the process).
        *args: The git arguments.
        git_exe: The git executable; None = :func:`find_git` or plain ``git``.
        timeout: Seconds before the process is killed.
        env: Extra environment variables for git.

    Returns:
        The completed process; the caller checks ``returncode``.
    """
    kwargs = _git_process_kwargs(root)
    if env:
        kwargs["env"] = {**kwargs["env"], **env}
    # git refuses a repository owned by another user (the elevated receiver in an Administrators-owned folder); trust this
    # one repository only - "*" would switch the ownership check off for any repository git meets in this call
    safe = os.path.realpath(root).replace(os.sep, "/")
    return subprocess.run([git_exe or find_git() or "git", "-c", f"safe.directory={safe}", *args], cwd=root,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=NO_WINDOW, **kwargs)


def git_version(root: str, git_exe: str | None = None) -> GitVersion:
    """Return the code version in the repository, or ``GitVersion("", 0, "")`` if it cannot be read."""
    try:
        out = git(root, "log", "-1", "--format=%h%x00%ct%x00%s", f"--abbrev={COMMIT_ABBREV_LEN}", git_exe=git_exe)
        commit, commit_time, subject = out.stdout.strip().split("\0", 2)
        return GitVersion(commit[:COMMIT_ABBREV_LEN], int(commit_time), subject)
    except (OSError, ValueError, subprocess.SubprocessError):
        return GitVersion("", 0, "")


def branch_problem(root: str, git_exe: str | None = None) -> str:
    """Tell why a pull would not bring the remote's default branch: a side branch or a detached HEAD.

    ``git pull`` only moves the checked-out branch, so on ``feat/x`` it reports "up to date" while ``main`` moves on.

    Args:
        root: The repository root.
        git_exe: The git executable; None = :func:`find_git`.

    Returns:
        The reason with the command that fixes it, or "" when the default branch is checked out.
    """
    remote_head = git(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", git_exe=git_exe).stdout.strip()
    main = remote_head.removeprefix("origin/") or DEFAULT_BRANCH
    head = git(root, "symbolic-ref", "-q", "--short", "HEAD", git_exe=git_exe).stdout.strip()
    if not head:
        return f"detached HEAD, not on {main} - run: git checkout {main}"
    return "" if head == main else f"on branch {head}, not {main} - run: git checkout {main}"


def ssh_keygen(git_exe: str | None) -> str | None:
    r"""Return the ssh-keygen that checks SSH signatures, by full path (never from PATH: the updater runs elevated).

    Windows: the one Git for Windows ships next to the git that runs (``...\Git\cmd\git.exe`` ->
    ``...\Git\usr\bin\ssh-keygen.exe``). Elsewhere: the system's.
    """
    if os.name == "nt":
        if not git_exe:
            return None
        found = os.path.join(os.path.dirname(os.path.dirname(git_exe)), "usr", "bin", "ssh-keygen.exe")
        return found if os.path.isfile(found) else None
    return next((p for p in SSH_KEYGEN_PATHS if os.path.isfile(p)), None)


def has_signers(path: str = ALLOWED_SIGNERS) -> bool:
    """Tell whether an allowed-signers file names at least one key (lines other than blanks and # comments)."""
    try:
        with open(path, encoding="utf-8") as f:
            return any(line.strip() and not line.lstrip().startswith("#") for line in f)
    except OSError:
        return False


def verify_args(signers: str, keygen: str) -> tuple[str, ...]:
    """The ``git -c`` options that make verify-tag / verify-commit accept only a key from ``signers``.

    gpg.minTrustLevel=fully matters: without it git accepts a valid signature by a key that is NOT in the file (it only
    reports "no principal matched" at the default trust level).
    """
    return ("-c", "gpg.format=ssh", "-c", f"gpg.ssh.allowedSignersFile={signers}", "-c", "gpg.minTrustLevel=fully",
            "-c", f"gpg.ssh.program={keygen}")


def latest_release(root: str, git_exe: str | None = None) -> str:
    """Return the newest release tag (``v*`` by version order) in the repository, or "" when there is none.

    versionsort.suffix puts a pre-release before its release: by default git sorts v1.0-rc1 after v1.0, so everyone would
    stay on the last release candidate.
    """
    out = git(root, "-c", "versionsort.suffix=-", "tag", "--list", RELEASE_GLOB, "--sort=-v:refname", git_exe=git_exe).stdout.split()
    return next((t for t in out if _RELEASE_RE.fullmatch(t)), "")


def verify_release(root: str, tag: str, git_exe: str | None = None, signers: str = ALLOWED_SIGNERS) -> str:
    """Check the release tag's signature against ``signers``; return "" when it is valid, else the reason."""
    if not has_signers(signers):
        return NO_SIGNERS
    keygen = ssh_keygen(git_exe or find_git())
    if keygen is None:
        return "ssh-keygen not found (install OpenSSH) - it checks the release signature"
    if not _RELEASE_RE.fullmatch(tag):
        return f"not a release tag: {tag!r}"
    r = git(root, *verify_args(signers, keygen), "verify-tag", f"refs/tags/{tag}", git_exe=git_exe)
    if r.returncode:
        return f"release {tag} has no valid signature from common/allowed_signers ({git_error(r.stderr or r.stdout) or 'unsigned'})"
    # git checks the signed content, not the name of the ref: any other signed tag pushed again as v99 would pass as a release
    signed = git(root, "for-each-ref", "--format=%(tag)", f"refs/tags/{tag}", git_exe=git_exe).stdout.strip()
    return "" if signed == tag else f"release {tag} is the signed tag {signed!r} under another name"


def git_update(root: str, channel: str = CHANNEL_STABLE, git_exe: str | None = None, env: dict[str, str] | None = None,
               timeout: float = GIT_PULL_TIMEOUT_S, default_branch_only: bool = False,
               signers: str = ALLOWED_SIGNERS) -> PullResult:
    """Update by the channel: CHANNEL_STABLE = the newest signed release tag, CHANNEL_MAIN = :func:`git_pull` (unverified).

    Args:
        root: The repository root.
        channel: CHANNEL_STABLE or CHANNEL_MAIN (anything else is taken as stable).
        git_exe: The git executable; None = :func:`find_git`.
        env: Extra variables for git (see :func:`git_pull`).
        timeout: Seconds before the network step is given up.
        default_branch_only: Refuse a side branch or a detached HEAD (see :func:`branch_problem`).
        signers: The allowed-signers file (tests).

    Returns:
        The UPD_* state, the reason on error, the old and the new commit and the changed files.
    """
    if channel == CHANNEL_MAIN:
        return git_pull(root, git_exe, env, timeout, default_branch_only)
    if not os.path.isdir(os.path.join(root, ".git")):
        return PullResult(UPD_NOT_GIT, "", "", "", [])
    git_exe = git_exe or find_git()
    if git_exe is None:
        return PullResult(UPD_NO_GIT, "", "", "", [])
    if not has_signers(signers):
        return PullResult(UPD_FAILED, NO_SIGNERS, "", "", [])
    try:
        return _release_update(root, git_exe, env, timeout, default_branch_only, signers)
    except (OSError, subprocess.SubprocessError) as e:
        return PullResult(UPD_FAILED, str(e), "", "", [])


def _release_update(root: str, git_exe: str, env: dict[str, str] | None, timeout: float, default_branch_only: bool,
                    signers: str) -> PullResult:
    """The stable channel: fetch the tags, verify the newest release, fast-forward to it (see :func:`git_update`)."""
    if default_branch_only and (problem := branch_problem(root, git_exe)):
        return PullResult(UPD_FAILED, problem, "", "", [])
    old = git(root, "rev-parse", "HEAD", git_exe=git_exe).stdout.strip()
    fetch = git(root, "fetch", "--quiet", "--tags", "origin", git_exe=git_exe, timeout=timeout, env=env)
    if fetch.returncode:          # a moved tag is refused too ("would clobber existing tag"): never silently re-pointed
        return PullResult(UPD_FAILED, git_error(fetch.stderr or fetch.stdout), old, old, [])
    tag = latest_release(root, git_exe)
    if not tag:
        return PullResult(UPD_FAILED, "no release tag (v*) in the repository yet - nothing signed to update to", old, old, [])
    if problem := verify_release(root, tag, git_exe, signers):
        return PullResult(UPD_FAILED, problem, old, old, [])
    new = git(root, "rev-parse", f"refs/tags/{tag}^{{commit}}", git_exe=git_exe).stdout.strip()
    if new == old or not git(root, "merge-base", "--is-ancestor", new, old, git_exe=git_exe).returncode:
        return PullResult(UPD_NO_CHANGE, "", old, old, [])          # the release, or something newer, is already here
    if git(root, "merge-base", "--is-ancestor", old, new, git_exe=git_exe).returncode:
        return PullResult(UPD_FAILED, f"release {tag} is not a fast-forward of the installed version {old[:COMMIT_ABBREV_LEN]}",
                          old, old, [])
    merge = git(root, "merge", "--ff-only", "--quiet", new, git_exe=git_exe, timeout=timeout, env=env)
    if merge.returncode:
        return PullResult(UPD_FAILED, git_error(merge.stderr or merge.stdout), old, old, [])
    changed = git(root, "diff", "--name-only", old, new, git_exe=git_exe).stdout.splitlines()
    return PullResult(UPD_DONE, "", old, new, changed)


def update_state(root: str) -> dict[str, Any]:
    """Return the probation / rollback note of ``root`` (UPDATE_STATE), or {} when there is none or it is unreadable."""
    try:
        return read_json_object(os.path.join(root, UPDATE_STATE))
    except (OSError, ValueError, RecursionError):
        return {}


def _write_state(root: str, state: dict[str, Any]) -> None:
    """Write the probation / rollback note atomically."""
    write_json(os.path.join(root, UPDATE_STATE), state, indent=2)


def clear_update_state(root: str) -> None:
    """Remove the note (the new code is healthy, or a rollback note was reported).

    A note that cannot be removed (a read-only .git, on Windows a file another program holds open) is emptied instead: a
    probation note left behind would undo a healthy version at the next start. Never raises.
    """
    try:
        os.remove(os.path.join(root, UPDATE_STATE))
    except FileNotFoundError:
        pass
    except OSError as e:
        try:
            _write_state(root, {})
        except OSError:
            print(f"Update: cannot remove {UPDATE_STATE}: {e}")


def begin_probation(root: str, old: str, new: str, git_exe: str = "") -> None:
    """Note, before restarting into ``new``, that it is on probation and ``old`` is where to go back.

    git_exe: the git the updater used, for a rollback that cannot look for a trusted one itself (receiver/rx_rescue.py).

    Raises:
        OSError: The note could not be written (the caller logs it: the update still goes on, without a rollback).
    """
    _write_state(root, {"state": PROBATION, "previous": old, "new": new, "time": int(time.time()), "boots": 0,
                        "git": git_exe})


def note_boot(root: str) -> dict[str, Any]:
    """A process started: count it against a probation note and return the note ({} when there is none).

    ``boots`` > 1 means an earlier start of the new code ended before it was healthy.
    """
    st = update_state(root)
    if st.get("state") == PROBATION:
        st["boots"] = int(st.get("boots", 0)) + 1 if isinstance(st.get("boots", 0), int) else 1
        try:
            _write_state(root, st)
        except OSError as e:
            print(f"Update: cannot write {UPDATE_STATE}: {e}")
    return st


def _reset_to(root: str, commit: str, git_exe: str | None) -> subprocess.CompletedProcess[str]:
    """Move the repository back to ``commit``, keeping the user's own changes in files the update did not touch.

    Such changes do not stop an update (a fast-forward leaves them alone), so undoing it must not erase them either. Only when
    a file of the update itself was changed since is everything reset: a working program matters more then.
    """
    kept = git(root, "reset", "--keep", "--quiet", commit, git_exe=git_exe)
    return kept if not kept.returncode else git(root, "reset", "--hard", "--quiet", commit, git_exe=git_exe)


def rollback(root: str, reason: str, git_exe: str | None = None) -> str:
    """Reset the repository to the commit before the update on probation; return "" on success, else why not.

    Only when the note is a probation note with full commit hashes and HEAD is still the new commit (someone who moved the
    repository on by hand is not overruled). On success the note becomes a ROLLED_BACK note with ``reason``.
    """
    st = update_state(root)
    prev, new = st.get("previous"), st.get("new")
    if st.get("state") != PROBATION or not isinstance(prev, str) or not isinstance(new, str):
        return "no update on probation"
    if not (_FULL_HASH_RE.fullmatch(prev) and _FULL_HASH_RE.fullmatch(new)):
        return "the probation note has no valid commit"
    try:
        r = git(root, "rev-parse", "HEAD", git_exe=git_exe)
        head = r.stdout.strip()
        if r.returncode or not head:          # git itself failed: this says nothing about HEAD, so the note stays
            return git_error(r.stderr or r.stdout) or "git rev-parse failed"
        if head != new:
            clear_update_state(root)
            return f"HEAD is {head[:COMMIT_ABBREV_LEN]}, not the update {new[:COMMIT_ABBREV_LEN]} - left as it is"
        r = _reset_to(root, prev, git_exe)
        if r.returncode:
            return git_error(r.stderr or r.stdout) or "git reset failed"
        _write_state(root, {"state": ROLLED_BACK, "previous": prev, "failed": new, "reason": reason, "time": int(time.time())})
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    return ""


def rollback_text(st: dict[str, Any]) -> str:
    """Describe a ROLLED_BACK note in one line: which update was undone and why ("" for any other note)."""
    if st.get("state") != ROLLED_BACK:
        return ""
    failed, prev = str(st.get("failed", ""))[:COMMIT_ABBREV_LEN], str(st.get("previous", ""))[:COMMIT_ABBREV_LEN]
    return f"{failed} -> {prev}: {str(st.get('reason', '') or 'the new version failed')[:120]}"


def git_pull(root: str, git_exe: str | None = None, env: dict[str, str] | None = None,
             timeout: float = GIT_PULL_TIMEOUT_S, default_branch_only: bool = False) -> PullResult:
    """Run ``git pull --ff-only``: a fast-forward to the version from GitHub; local changes give an error, nothing is overwritten.

    Args:
        root: The repository root.
        git_exe: The git executable; None = :func:`find_git`.
        env: Extra variables for git. The receiver passes some that suppress login windows - otherwise a pull from a
            background process waited for an invisible Git Credential Manager window until the timeout.
        timeout: Seconds before the pull is given up.
        default_branch_only: Refuse (UPD_FAILED, see :func:`branch_problem`) instead of pulling a side branch.

    Returns:
        The UPD_* state, git's message on error, the old and the new commit and the changed files.
    """
    if not os.path.isdir(os.path.join(root, ".git")):
        return PullResult(UPD_NOT_GIT, "", "", "", [])
    git_exe = git_exe or find_git()
    if git_exe is None:
        return PullResult(UPD_NO_GIT, "", "", "", [])
    try:
        if default_branch_only and (problem := branch_problem(root, git_exe)):
            return PullResult(UPD_FAILED, problem, "", "", [])
        old = git(root, "rev-parse", "HEAD", git_exe=git_exe).stdout.strip()
        pull = git(root, "pull", "--ff-only", git_exe=git_exe, timeout=timeout, env=env)
        if pull.returncode:
            return PullResult(UPD_FAILED, git_error(pull.stderr or pull.stdout), old, old, [])
        new = git(root, "rev-parse", "HEAD", git_exe=git_exe).stdout.strip()
        if new == old:
            return PullResult(UPD_NO_CHANGE, "", old, new, [])
        changed = git(root, "diff", "--name-only", old, new, git_exe=git_exe).stdout.splitlines()   # names with spaces
    except (OSError, subprocess.SubprocessError) as e:
        return PullResult(UPD_FAILED, str(e), "", "", [])
    return PullResult(UPD_DONE, "", old, new, changed)
