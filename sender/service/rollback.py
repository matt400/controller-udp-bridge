"""Sender service: roll back an update whose new code keeps failing (dualsense-sender-rollback.service).

The sender's unit names this one in OnFailure=, so systemd runs it whenever the sender service fails - also when the new
code cannot even be imported, which the sender's own probation watchdog (sender_update) cannot cover. install-service.sh
installs a copy outside the repository (/usr/local/lib/dualsense-sender/rollback.py, root's): an update cannot change it.
For the same reason it uses the standard library only, never a module of the repository.

    python3 -E -s rollback.py REPOSITORY [--restart]

It acts only on the probation note an update leaves in the repository (.git/dualsense-update.json, written by
common/gitupdate.py before the restart into new code; the format is shared with gitupdate - tests/test_update_rollback_tx.py
checks both agree): with HEAD still the new commit, it resets the repository to the previous one as the repository's owner,
turns the note into a "rolled back" note (the sender reports it to the receiver window at its next start) and, with
--restart, starts the sender again. Without a probation note (the old code failing, or nothing updated) it does nothing.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
import time
from typing import Any

STATE = os.path.join(".git", "dualsense-update.json")       # gitupdate.UPDATE_STATE
PROBATION, ROLLED_BACK = "probation", "rolled_back"         # gitupdate.PROBATION / ROLLED_BACK
FULL_HASH = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
SERVICE = "dualsense-sender"
REASON = "the sender service failed after the update"
GIT = ("/usr/bin/git", "/bin/git")
SYSTEMCTL = ("/usr/bin/systemctl", "/bin/systemctl")
TIMEOUT_S = 60


def _first(paths: tuple[str, ...]) -> str:
    """The first of `paths` that exists (system programs by full path: this runs as root), or the bare name of the last."""
    return next((p for p in paths if os.path.isfile(p)), os.path.basename(paths[-1]))


def _git(repo: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Run git in `repo` as the repository's owner (root keeps root), trusting only this repository despite its owner."""
    st = os.stat(repo)
    kwargs: dict[str, Any] = {}
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    if os.geteuid() == 0 and st.st_uid != 0:
        kwargs = {"user": st.st_uid, "group": st.st_gid, "extra_groups": []}
    return subprocess.run([_first(GIT), "-c", f"safe.directory={os.path.realpath(repo)}", *args], cwd=repo, env=env,
                          capture_output=True, text=True, timeout=TIMEOUT_S, check=False, **kwargs)


def _read(path: str) -> dict[str, Any]:
    """The note as a dict ({} when missing or not a JSON object)."""
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
    except (OSError, ValueError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _write(path: str, obj: dict[str, Any]) -> None:
    """Replace the note atomically (a temporary file next to it, fsync, rename).

    This runs as root in a folder the service user may own (install-service.sh --user): the temporary file is created
    anew ("x"), so a symbolic link planted under that name is never written through.
    """
    tmp = f"{path}.tmp"
    with contextlib.suppress(FileNotFoundError):
        os.remove(tmp)
    with open(tmp, "x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def roll_back(repo: str) -> str:
    """Undo the update on probation in `repo`; return what happened (one line for the journal)."""
    path = os.path.join(repo, STATE)
    st = _read(path)
    prev, new = st.get("previous"), st.get("new")
    if st.get("state") != PROBATION:
        return "nothing to roll back (no update on probation)"
    if not (isinstance(prev, str) and isinstance(new, str) and FULL_HASH.fullmatch(prev) and FULL_HASH.fullmatch(new)):
        return "the probation note has no valid commit - left as it is"
    r = _git(repo, "rev-parse", "HEAD")
    head = r.stdout.strip()
    if r.returncode or not head:            # git itself failed: this says nothing about HEAD, so the note stays
        raise RuntimeError(f"git rev-parse failed: {(r.stderr or r.stdout).strip()}")
    if head != new:
        os.remove(path)
        return f"HEAD is {head[:7]}, not the update {new[:7]} - left as it is"
    # --keep leaves the user's own changes in files the update did not touch; --hard only when one of its files was changed
    r = _git(repo, "reset", "--keep", "--quiet", prev)
    if r.returncode:
        r = _git(repo, "reset", "--hard", "--quiet", prev)
    if r.returncode:
        raise RuntimeError(f"git reset failed: {(r.stderr or r.stdout).strip()}")
    _write(path, {"state": ROLLED_BACK, "previous": prev, "failed": new, "reason": REASON, "time": int(time.time())})
    return f"rolled back {new[:7]} -> {prev[:7]}"


def main(argv: list[str]) -> int:
    """Roll back, then (``--restart``) clear the service's failed state and start it with the previous code."""
    args = [a for a in argv[1:] if a != "--restart"]
    if len(args) != 1 or not os.path.isdir(os.path.join(args[0], ".git")):
        print("usage: rollback.py REPOSITORY [--restart]", file=sys.stderr)
        return 2
    try:
        what = roll_back(args[0])
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"Rollback failed: {e}", file=sys.stderr)
        return 1
    print(f"{SERVICE}: {what}")
    if what.startswith("rolled back") and "--restart" in argv:
        systemctl = _first(SYSTEMCTL)
        subprocess.run([systemctl, "reset-failed", SERVICE], check=False, timeout=TIMEOUT_S)
        subprocess.run([systemctl, "restart", "--no-block", SERVICE], check=False, timeout=TIMEOUT_S)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
