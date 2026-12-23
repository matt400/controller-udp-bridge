"""Receiver: undo an update whose new code cannot start (a module that does not import, an exception out of main()).

The probation watchdog (rx_update.startup_check) only runs once the receiver's own modules are loaded, so it cannot help when
one of them is what the update broke. receiver_controller therefore calls failed_start() for any exception that ends the
start. For the same reason this module uses the standard library only, never a module of the repository; that leaves
just itself and receiver_controller.py as files an update must not break.

It acts only on the probation note of an update (.git/dualsense-update.json, written by common/gitupdate.py; the format is
shared - tests/test_start_rescue.py checks both agree) and only while HEAD is still the new commit.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from typing import Any, Final

ROOT: Final = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE: Final = os.path.join(".git", "dualsense-update.json")       # gitupdate.UPDATE_STATE
PROBATION, ROLLED_BACK = "probation", "rolled_back"                # gitupdate.PROBATION / ROLLED_BACK
FULL_HASH: Final = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
GIT_PATHS: Final = (r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe")     # gitupdate.GIT_PATHS
PY_FLAGS: Final = ("-E", "-s")                                     # rx_config.PY_FLAGS
TIMEOUT_S: Final = 60
NO_WINDOW: Final = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# the new process outlives this one and its Task Scheduler job (rx_winapi._spawn)
DETACHED: Final = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
BREAKAWAY: Final = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)


def _find_git(noted: object) -> str | None:
    """The git the updater used (it checked it before writing the note), else a machine-wide one.

    Never PATH on Windows: this may run as administrator, and a user's program could put its own git.exe there.
    """
    if isinstance(noted, str) and os.path.isabs(noted) and os.path.isfile(noted):
        return noted
    if os.name != "nt":
        return shutil.which("git")
    return next((p for p in GIT_PATHS if os.path.isfile(p)), None)


def _git(git: str, root: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Run git without the user's git variables and global config (rx_security.clean_environment may not have run yet)."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"                         # git for Windows understands it too
    safe = os.path.realpath(root).replace(os.sep, "/")
    return subprocess.run([git, "-c", f"safe.directory={safe}", *args], cwd=root, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=TIMEOUT_S, creationflags=NO_WINDOW, check=False)


def _read(path: str) -> dict[str, Any]:
    """The note as a dict ({} when missing or not a JSON object)."""
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _write(path: str, obj: dict[str, Any]) -> None:
    """Replace the note atomically."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def roll_back(root: str, reason: str) -> bool:
    """Reset ``root`` to the commit before the update on probation; False when there is none or it cannot be undone (printed)."""
    path = os.path.join(root, STATE)
    st = _read(path)
    prev, new = st.get("previous"), st.get("new")
    if st.get("state") != PROBATION:
        return False
    if not (isinstance(prev, str) and isinstance(new, str) and FULL_HASH.fullmatch(prev) and FULL_HASH.fullmatch(new)):
        print("Update: cannot roll back: the probation note has no valid commit")
        return False
    git = _find_git(st.get("git"))
    if git is None:
        print("Update: cannot roll back: git not found")
        return False
    try:
        r = _git(git, root, "rev-parse", "HEAD")
        head = r.stdout.strip()
        if r.returncode or not head:
            print(f"Update: cannot roll back: {(r.stderr or r.stdout).strip() or 'git rev-parse failed'}")
            return False
        if head != new:                 # someone moved the repository on by hand: not overruled
            print(f"Update: not rolled back: HEAD is {head[:7]}, not the update {new[:7]}")
            return False
        # --keep leaves the user's own changes in files the update did not touch; --hard only when one of its files was changed
        r = _git(git, root, "reset", "--keep", "--quiet", prev)
        if r.returncode:
            r = _git(git, root, "reset", "--hard", "--quiet", prev)
        if r.returncode:
            print(f"Update: cannot roll back: {(r.stderr or r.stdout).strip()}")
            return False
        _write(path, {"state": ROLLED_BACK, "previous": prev, "failed": new, "reason": reason, "time": int(time.time())})
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Update: cannot roll back: {e}")
        return False
    print(f"Update: rolled back {new[:7]} -> {prev[:7]} ({reason})")
    return True


def _relaunch() -> None:
    """Start the receiver again with the same arguments and rights, then end this process at once."""
    if (winapi := sys.modules.get("rx_winapi")) is not None:       # the instance lock, when this start got as far as taking it
        with contextlib.suppress(Exception):
            winapi.release_single_instance()
    cmd = [os.path.abspath(sys.executable), *PY_FLAGS, os.path.abspath(sys.argv[0]), *sys.argv[1:]]
    kw: dict[str, Any] = {"cwd": os.getcwd(), "close_fds": True}
    flags = 0
    if os.path.basename(sys.executable).lower().startswith("pythonw"):
        flags = DETACHED
        kw.update(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        try:
            subprocess.Popen(cmd, creationflags=flags | BREAKAWAY, **kw)
        except OSError:                                             # the job does not allow breakaway
            subprocess.Popen(cmd, creationflags=flags, **kw)
    except OSError as e:
        print(f"Update: restart after the rollback failed: {e!r} - start the receiver again")
    with contextlib.suppress(AttributeError, OSError, ValueError):  # os._exit does not flush; pythonw has no stdout
        sys.stdout.flush()
    os._exit(0)


restart: Callable[[], None] = _relaunch                             # tests replace it


def failed_start(exc: BaseException, root: str = ROOT) -> None:
    """The start ended with ``exc``: when an update is on probation, undo it and start the previous version.

    Returns when there is nothing to undo (the caller re-raises); after a rollback it does not return.
    """
    if roll_back(root, f"the new version failed to start: {type(exc).__name__}: {exc}"):
        traceback.print_exception(exc)
        restart()
