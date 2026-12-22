"""Shared file helpers of the sender and the receiver: atomic settings writes, JSON state files, the config file.

  write_file / write_json   atomic (temporary file, fsync, replace), keeping the permission bits of the file they replace
  read_json_object          a JSON file whose top level must be an object (settings and state files); one that could not be
                            read is kept as <name>.bad when the program later saves its own version
  load_config               a .toml / .json config file, unknown keys reported

There is one copy, in common/ (like proto.py); the entry scripts and the tests put common/ on sys.path.
"""
import contextlib
import json
import math
import os
import sys
import threading
import tomllib
from collections.abc import Collection, Mapping
from typing import Any, Final

KEY_SETTING: Final = "key"          # the shared HMAC key: the one text setting that may be written as a number in the file
PERMISSION_BITS: Final = 0o7777    # st_mode & this = the chmod value (rwx for user / group / other + setuid etc.)
DEFAULT_FILE_MODE: Final = 0o666   # a new file without new_mode: what open() would create (the umask still applies)
# The temporary file is always a new file (O_EXCL) and never reached through a symbolic link (O_NOFOLLOW where it exists):
# the sender writes as root and the receiver as administrator, both into folders a user may be able to write to.
TEMP_OPEN_FLAGS: Final = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
                          | getattr(os, "O_BINARY", 0))
BAD_SUFFIX: Final = ".bad"

# Files read_json_object could not read. Their users start with defaults, so the next save (often automatic) would replace
# everything the user had with almost nothing: write_file keeps the old file first. It is moved only then, not when the
# read fails: until something is saved the user can still fix a typo in place, and a file that was only locked for a moment
# loads at the next start.
_unreadable: set[str] = set()


def _fits_default(key: str, value: Any, default: Any) -> bool:
    """Tell whether a config value has a type the code can use, judging by the default value it replaces.

    A number must be finite (``nan`` / ``inf`` break rates and timeouts), a text is a text (but the HMAC key may be written as a
    number: ``key = 1234``), a flag must be
    true / false (or 0 / 1: ``bool("false")`` would be true) and a list must be a list (of numbers when the default is one). A
    default of another type is not checked.
    """
    if isinstance(default, bool):
        return isinstance(value, bool) or (isinstance(value, int) and value in (0, 1))
    if isinstance(default, int | float):
        if isinstance(value, bool) or not isinstance(value, int | float | str):
            return False
        try:
            number = (int(value) if isinstance(default, int) else float(value)) if isinstance(value, str) else float(value)
            return math.isfinite(number)            # inside the try: a whole number too big for a float raises here
        except (ValueError, OverflowError):
            return False
    if isinstance(default, str):
        return isinstance(value, str) or (key == KEY_SETTING and isinstance(value, int | float) and not isinstance(value, bool))
    if isinstance(default, list):
        numbers = bool(default) and all(isinstance(item, int | float) for item in default)    # [1, 1, 1], [0, 0, 128]
        return isinstance(value, list) and (not numbers or all(_fits_default(key, item, 0.0) for item in value))
    return True


class ConfigError(ValueError):
    """The configuration file cannot be read; the message names the file and says why."""


def _parse_config(path: str) -> dict[str, Any]:
    """Read and parse the .toml / .json file for load_config.

    Raises:
        ConfigError: The file cannot be opened, is not UTF-8 or has a syntax error, or its top level is not a table.
    """
    try:
        with open(path, "rb") as f:
            cfg = json.load(f) if path.lower().endswith(".json") else tomllib.load(f)
    except (OSError, ValueError, RecursionError) as e:       # a syntax error and bad UTF-8 are both a ValueError
        raise ConfigError(f"cannot read the configuration file {path}: {e or type(e).__name__}") from e
    if not isinstance(cfg, dict):
        raise ConfigError(f"cannot read the configuration file {path}: expected key / value pairs at the top level")
    return cfg


def load_config(path: str | None, defaults: Collection[str] | None = None) -> dict[str, Any]:
    """Load a ``.toml`` or ``.json`` configuration file and warn about unknown keys (typos) and values of the wrong type.

    A value that cannot be used (text where a number is expected, ``nan``, a number where a list is expected) is reported with
    its key and left out of the result, so the default is used: a typo in the file must not end the program with a bare
    ``ValueError`` (an autostarted receiver has no console to show it in) or silently turn into something else.

    Args:
        path: The file to load; None or empty means "no file" and yields an empty dict.
        defaults: The known keys; any other key in the file is reported (and kept). When it is a mapping, its values are the
            defaults the type of a file's value is checked against.

    Returns:
        The parsed top-level mapping.

    Raises:
        ConfigError: The file cannot be read at all (see _parse_config).
    """
    if not path:
        return {}
    cfg = _parse_config(path)
    if defaults:
        for key in list(cfg):
            if key not in defaults:
                print(f"WARNING: unknown config key {key!r} in {path} (ignored)")
            elif isinstance(defaults, Mapping) and not _fits_default(key, cfg[key], defaults[key]):
                print(f"WARNING: {key} = {cfg[key]!r} in {path} is not usable here (expected {type(defaults[key]).__name__}) "
                      f"- using the default {defaults[key]!r}")
                del cfg[key]
    return cfg


def read_json_object(path: str) -> dict[str, Any]:
    """Read a JSON file whose top level must be an object (the settings and state files of both sides).

    A file that exists but cannot be read is remembered: the next write_file to it keeps it as ``<path>.bad``.

    Raises:
        FileNotFoundError: The file does not exist (callers usually treat that as "nothing saved yet").
        OSError: The file cannot be read.
        ValueError: The file is not valid JSON (nested too deeply included), or its top level is not an object
            (``json.JSONDecodeError`` is a ValueError).
    """
    name = os.path.abspath(path)
    try:
        data = _parse_json_object(path)
    except FileNotFoundError:
        _unreadable.discard(name)
        raise
    except (OSError, ValueError):
        _unreadable.add(name)
        raise
    _unreadable.discard(name)
    return data


def _parse_json_object(path: str) -> dict[str, Any]:
    """Open and parse the file for read_json_object (the same exceptions)."""
    with open(path, encoding="utf-8") as f:
        try:
            data = json.load(f)
        except RecursionError:          # "[[[[..." a few thousand deep: not a settings file, and callers catch ValueError
            raise ValueError("JSON nested too deeply") from None
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    return data


def _keep_unreadable(path: str) -> None:
    """Move a file that read_json_object could not read to ``<path>.bad`` before its replacement takes its place."""
    name = os.path.abspath(path)
    if name not in _unreadable:
        return
    with contextlib.suppress(FileNotFoundError):       # gone meanwhile: nothing to keep
        os.replace(path, path + BAD_SUFFIX)
        print(f"{path} could not be read - the old file is kept as {path + BAD_SUFFIX}")
    _unreadable.discard(name)


def _create_temp(temp_path: str) -> int:
    """Create the temporary file as a new file and return its descriptor (see write_file); a stale entry is removed first."""
    try:
        return os.open(temp_path, TEMP_OPEN_FLAGS, DEFAULT_FILE_MODE)
    except FileExistsError:
        os.unlink(temp_path)            # a link is removed itself, never the file it points to
        return os.open(temp_path, TEMP_OPEN_FLAGS, DEFAULT_FILE_MODE)


def write_file(path: str, content: str | bytes, *, new_mode: int | None = None, mode: int | None = None) -> None:
    """Write a file atomically: a temporary file, fsync, then replace.

    An interrupted write, a power loss, or a PC sleep / shutdown right after the write (master actions) will not leave an
    empty or truncated file. Without the fsync, ``os.replace`` could swap in a file whose data had not reached the disk yet.
    A failed write removes the temporary file. The new file keeps the permission bits of the one it replaces (POSIX): a
    config file that holds the HMAC key and was made 0600 must not come back from a rewrite as 0644. The temporary name
    carries the process and thread id, so two writers of the same file never share one temporary file. The temporary file is
    created new (``O_EXCL``, which never follows a symbolic link): a link planted under its name (the name is predictable)
    cannot send a write as root / administrator to another file. Whatever already sits there (a link, a file left by a
    crash) is removed - the entry itself, not what it points to - and the file is created again. A file that
    read_json_object could not read is kept as ``<path>.bad``.

    Args:
        path: The destination file.
        content: The text (written as UTF-8) or bytes to store.
        new_mode: POSIX permission bits for a file that does not exist yet (e.g. 0o600 for a key); an existing file keeps
            its own.
        mode: POSIX permission bits for the file whether it exists or not (a copy that must match its original).
    """
    temp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    if mode is None:
        try:
            mode = os.stat(path).st_mode & PERMISSION_BITS
        except OSError:
            mode = new_mode         # a new file: the requested permissions, or the default ones
    try:
        with os.fdopen(_create_temp(temp_path), "wb") as f:
            if mode is not None and sys.platform != "win32":
                os.fchmod(f.fileno(), mode)         # before the content is written: the file is never readable with data in it
            f.write(content.encode("utf-8") if isinstance(content, str) else content)
            f.flush()
            os.fsync(f.fileno())
        _keep_unreadable(path)
        os.replace(temp_path, path)
    except BaseException:       # also KeyboardInterrupt / SystemExit: no stray temp file whatever stops the write
        with contextlib.suppress(OSError):
            os.remove(temp_path)
        raise


def write_json(path: str, obj: object, *, indent: int | None = None, sort_keys: bool = False, ensure_ascii: bool = True,
               new_mode: int | None = None) -> None:
    """Write ``obj`` as JSON with :func:`write_file` (atomic), with a newline at the end.

    Args:
        path: The destination file.
        obj: A JSON-serialisable object.
        indent: As in ``json.dumps``.
        sort_keys: As in ``json.dumps``.
        ensure_ascii: As in ``json.dumps``.
        new_mode: As in :func:`write_file`.
    """
    write_file(path, json.dumps(obj, indent=indent, sort_keys=sort_keys, ensure_ascii=ensure_ascii) + "\n", new_mode=new_mode)
