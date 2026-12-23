r"""Receiver: autostart with Windows through Task Scheduler - starts right after logon.

Not an entry in HKCU\...\Run: Windows launches those with a delay and one after another once the desktop settles down -
up to a minute after logon, so a pad switched on right after the PC booted would not switch the screen to console mode
for a long time. A "at logon" task starts without that delay, without a run time limit
(a default task is killed after 72 h) and also on battery.

  enable(exe, args)  the DualSenseBridge task (schtasks /xml) and removal of the old Run entry; on error the Run entry stays
  disable()          removes the task and the Run entry
  migrate()          at receiver startup: an old Run entry exists -> replaced by the task (once, in the background)
  ensure_admin_task(exe, args)  the DualSenseBridgeAdmin task without a trigger, with the highest privileges (created by a
                     receiver running as administrator) - a manual receiver start goes through it
  run_admin_task(args)  start the receiver as administrator without a UAC prompt (schtasks /run DualSenseBridgeAdmin) - only
                     when the task has the same arguments as this start
  harden()           an autostart task from an older receiver gets PY_FLAGS (no user site-packages / PYTHON*
                     variables in a Python that runs as administrator) and the receiver's folder as its working folder
  elevate()          a task with the highest privileges (HIDMaestro creates pads only as administrator) - only an administrator
                     process can change it, so a receiver running as administrator does it; the task command
                     stays its own
  demote()           the opposite while a regular user can change the code: the autostart task back to normal privileges
                     (Windows then asks through UAC) and no DualSenseBridgeAdmin task - otherwise any program of the user
                     could edit the code and get administrator rights at the next start, without a prompt
  sync_privileges()  elevate() + ensure_admin_task() when nothing the receiver loads is user-changeable, demote() otherwise
                     (an elevated receiver at startup and after "Secure folder")
"""
from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape, unescape
from typing import Final

import rx_winapi
from rx_config import HERE, PY_FLAGS

NAME: Final = "DualSenseBridge"
ADMIN_NAME: Final = "DualSenseBridgeAdmin"     # start on demand as administrator (no UAC) - no trigger
RUN_KEY: Final = r"Software\Microsoft\Windows\CurrentVersion\Run"

# what a failing schtasks / registry call raises: the program is missing or not allowed to run
_TASK_ERRORS: Final = (OSError, subprocess.SubprocessError)
SCHTASKS_TIMEOUT_S: Final = 20


def user_id() -> str:
    r"""Return the current user as "DOMAIN\user" (just the user name when there is no domain)."""
    dom, user = os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", "")
    return f"{dom}\\{user}" if dom else user


LEAST: Final = "<RunLevel>LeastPrivilege</RunLevel>"
HIGHEST: Final = "<RunLevel>HighestAvailable</RunLevel>"


def task_xml(exe: str, args: str, workdir: str, user: str, elevated: bool = False, logon: bool = True) -> str:
    """Build the task definition: at this user's logon, no delay and no time limit, normal priority.

    elevated: the highest privileges (administrator without a UAC prompt); logon=False: no trigger (start on demand).
    """
    e = escape
    trigger = f"<LogonTrigger><Enabled>true</Enabled><UserId>{e(user)}</UserId></LogonTrigger>" if logon else ""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>DualSense bridge receiver</Description></RegistrationInfo>
  <Triggers>{trigger}</Triggers>
  <Principals>
    <Principal id="Author"><UserId>{e(user)}</UserId><LogonType>InteractiveToken</LogonType>
      {HIGHEST if elevated else LEAST}</Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>4</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>{e(exe)}</Command><Arguments>{e(args)}</Arguments><WorkingDirectory>{e(workdir)}</WorkingDirectory></Exec>
  </Actions>
</Task>
"""


def _schtasks(*args: str) -> subprocess.CompletedProcess[str]:
    """Run schtasks.exe with the arguments, without a console window; returns the CompletedProcess."""
    return rx_winapi.run_console([rx_winapi.system_exe("schtasks.exe"), *args], SCHTASKS_TIMEOUT_S)


def _run_value() -> str | None:
    """Return the old autostart entry (the command) or None."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return str(winreg.QueryValueEx(k, NAME)[0])
    except OSError:
        return None


def _set_run(cmd: str | None) -> None:
    """Write cmd to the Run entry, or remove the entry for None (a missing entry is not an error)."""
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if cmd is not None:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, cmd)
            return
        with contextlib.suppress(FileNotFoundError):
            winreg.DeleteValue(k, NAME)


_ACTION: Final = re.compile(r"<Command>(.*?)</Command>\s*(?:<Arguments>(.*?)</Arguments>)?", re.S)
_WORKDIR: Final = re.compile(r"<WorkingDirectory>(.*?)</WorkingDirectory>", re.S)
_XML_QUOTES: Final = {"&quot;": '"', "&apos;": "'"}


def task_action(xml: str | None) -> tuple[str, str] | None:
    """Return (program, arguments) from a task definition (schtasks /query /xml), or None.

    Only when the script from the arguments exists: schtasks returns the XML in the console code page, so a path with
    non-ASCII characters may come back garbled - then None (the caller keeps its own command).
    """
    m = _ACTION.search(xml or "")
    if m is None:
        return None
    exe, args = unescape(m[1], _XML_QUOTES).strip(), unescape(m[2] or "", _XML_QUOTES).strip()
    bare = strip_py_flags(args)
    script = split_command(bare)[0] if bare else exe
    return (exe, args) if os.path.isfile(script) else None


def strip_py_flags(args: str) -> str:
    """The arguments without the leading interpreter flags (PY_FLAGS), however many of them are there."""
    while True:
        head, _sep, rest = args.partition(" ")
        if head not in PY_FLAGS:
            return args
        args = rest.lstrip()


def with_py_flags(args: str) -> str:
    """The arguments with exactly PY_FLAGS in front (a task made by an older receiver had none)."""
    return " ".join((*PY_FLAGS, strip_py_flags(args)))


def _script_folder(exe: str, args: str) -> str:
    """The folder of the script that ``exe args`` runs: a task's working folder.

    The script comes after the interpreter flags. Taking "-E" for it gave the task the current folder of whoever created it,
    and Task Scheduler does not start a task whose working folder is gone.
    """
    bare = strip_py_flags(args)
    return os.path.dirname(os.path.abspath(split_command(bare)[0] if bare else exe))


def _in_script_folder(xml: str, exe: str, args: str) -> bool:
    """Whether the task definition already has the script's folder as its working folder (Windows paths: any letter case)."""
    m = _WORKDIR.search(xml)
    return m is not None and os.path.normcase(os.path.normpath(unescape(m[1], _XML_QUOTES).strip())) \
        == os.path.normcase(_script_folder(exe, args))


def harden() -> bool:
    """Repair an existing autostart task made by an older receiver; True when it was rewritten.

    The task runs the receiver as administrator at every logon. Without PY_FLAGS that Python would load the user's
    site-packages and PYTHON* variables; with a wrong working folder it stops starting once that folder is removed. Its own
    command is kept otherwise, and its privilege level too.
    """
    try:
        r = _schtasks("/query", "/tn", NAME, "/xml")
        if r.returncode != 0 or (action := task_action(r.stdout)) is None:
            return False
        exe, args = action
        if args == with_py_flags(args) and _in_script_folder(r.stdout, exe, args):
            return False
        ok, err = create_task(exe, with_py_flags(args), elevated=HIGHEST in r.stdout)
        if not ok:
            print(f"Autostart: cannot repair the task ({err})")
        return ok
    except _TASK_ERRORS as e:
        print(f"Autostart: hardening failed: {e!r}")
        return False


def split_command(cmd: str) -> tuple[str, str]:
    """Split a command from a Run entry into (program, arguments): the program is quoted or ends at the first space."""
    cmd = cmd.strip()
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        if end > 0:
            return cmd[1:end], cmd[end + 1:].strip()
    exe, _sep, args = cmd.partition(" ")
    return exe, args.strip()


def create_task(exe: str, args: str, elevated: bool = False, name: str = NAME, logon: bool = True) -> tuple[bool, str]:
    """Create the task for `exe args` (the working folder is the script's folder); returns (ok, error description)."""
    return _create_xml(task_xml(exe, args, _script_folder(exe, args), user_id(), elevated, logon), name)


def _create_xml(xml: str, name: str = NAME) -> tuple[bool, str]:
    """Create a task from an XML definition; returns (ok, error description).

    The XML is UTF-16 (that is how schtasks reads it); the temporary file is always removed. An administrator writes it into
    the receiver's folder, not into %TEMP%: any program of the user can change files there, and one that put its own command
    into the XML before schtasks reads it would get a task that runs with the highest privileges. (Such a task is created only
    while the receiver's folder is closed to ordinary programs, see rx_security.elevation_exposed.)
    """
    try:
        fd, path = tempfile.mkstemp(suffix=".xml", dir=HERE if rx_winapi.is_admin() else None)
    except OSError as e:
        return False, repr(e)
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(xml)
        r = _schtasks("/create", "/tn", name, "/xml", path, "/f")
        return r.returncode == 0, (r.stderr or r.stdout).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return False, repr(e)
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)


def enable(exe: str, args: str, elevated: bool = False) -> str:
    """Enable autostart.

    Create the logon task and drop the old Run entry; when the task cannot be created, fall back to the Run entry.
    Returns a log message.
    """
    ok, err = create_task(exe, args, elevated)
    cmd = subprocess.list2cmdline([exe]) + " " + args
    if ok:
        _set_run(None)
        return f"Autostart enabled (Task Scheduler, at logon, no delay):\n{cmd}"
    _set_run(cmd)
    return f"Task Scheduler failed ({err}) - autostart via the Run key (Windows starts it with a delay):\n{cmd}"


def disable() -> str:
    """Disable autostart: delete the task and the Run entry. Returns a log message.

    The Run entry goes away also when Task Scheduler fails, and a task that is still there afterwards is reported: "was not
    enabled" for a task only an administrator may delete would leave the receiver starting with Windows.
    """
    had_run = _run_value() is not None
    _set_run(None)
    try:
        r = _schtasks("/delete", "/tn", NAME, "/f")
        removed = r.returncode == 0
        if not removed and _schtasks("/query", "/tn", NAME).returncode == 0:
            why = (r.stderr or r.stdout or "").strip()
            return f"Autostart is still on: Task Scheduler cannot delete the task ({why}) - run as administrator."
    except _TASK_ERRORS as e:
        return f"Autostart may still be on: Task Scheduler does not answer ({e!r})."
    return "Autostart disabled." if removed or had_run else "Autostart was not enabled."


def migrate() -> bool:
    """Replace the old Run entry with a task at logon; True when replaced. On error the Run entry stays (autostart keeps working)."""
    try:
        cmd = _run_value()
        if not cmd:
            return False
        exe, args = split_command(cmd)
        ok, err = create_task(exe, with_py_flags(args))
        if not ok:
            print(f"Autostart: cannot move to Task Scheduler ({err}) - Run key kept")
            return False
        _set_run(None)
        print("Autostart: moved from the Run key to Task Scheduler (starts right after logon)")
        return True
    except _TASK_ERRORS as e:          # migration must not stop the receiver
        print(f"Autostart: migration failed: {e!r}")
        return False


def elevate(exe: str, args: str) -> bool:
    """Raise an existing autostart task without elevated privileges to the highest ones; True when changed.

    No task / already elevated / an error -> False (the receiver carries on). The definition is rebuilt (the XML from
    schtasks /query comes in the console code page), but with the task's own command (task_action) - the exe, args of
    this process only when it cannot be read: a manual start without --config (or with other options) must not replace
    the autostart's command, or the next logon would start the receiver with different settings.
    """
    try:
        r = _schtasks("/query", "/tn", NAME, "/xml")
        if r.returncode != 0 or LEAST not in r.stdout:
            return False
        exe, args = task_action(r.stdout) or (exe, args)
        ok, err = create_task(exe, with_py_flags(args), elevated=True)
        if not ok:
            print(f"Autostart: cannot raise to highest privileges ({err})")
        return ok
    except _TASK_ERRORS as e:
        print(f"Autostart: elevation failed: {e!r}")
        return False


def demote() -> bool:
    """Take the highest privileges away from the receiver's tasks; True when something changed.

    For a receiver whose code (or Python, or an own HIDMaestro DLL) a regular user can change: a task with the highest
    privileges would run that user's edits as administrator without a UAC prompt. The autostart task stays (with its own
    command) at normal privileges - the receiver then asks through UAC; the start-on-demand admin task is removed.
    """
    changed = False
    try:
        r = _schtasks("/query", "/tn", NAME, "/xml")
        if r.returncode == 0 and HIGHEST in r.stdout and (action := task_action(r.stdout)) is not None:
            ok, err = create_task(action[0], with_py_flags(action[1]), elevated=False)
            if not ok:
                print(f"Autostart: cannot lower the privileges ({err})")
            changed |= ok
        if _schtasks("/query", "/tn", ADMIN_NAME).returncode == 0:
            ok = _schtasks("/delete", "/tn", ADMIN_NAME, "/f").returncode == 0
            if not ok:
                print("Admin start task: cannot remove it")
            changed |= ok
    except _TASK_ERRORS as e:
        print(f"Autostart: lowering the privileges failed: {e!r}")
    return changed


def ensure_admin_task(exe: str, args: str) -> bool:
    """Create the start-on-demand task with the highest privileges; True when it exists.

    Refreshed on every start as administrator (the same command as the autostart; the receiver folder may have moved).
    """
    try:
        ok, err = create_task(exe, args, elevated=True, name=ADMIN_NAME, logon=False)
        if not ok:
            print(f"Admin start task: cannot create ({err})")
        return ok
    except _TASK_ERRORS as e:
        print(f"Admin start task: {e!r}")
        return False


def _starts_this_receiver(xml: str, args: str) -> bool:
    """Whether the task would start the receiver like this start (its arguments: ``args``); the reason is printed if not.

    A task whose script or Python is gone (the folder moved, Python upgraded) still "runs" for schtasks, but nothing
    starts. A path of this start with non-ASCII characters may come back garbled from schtasks, so then a missing file
    proves nothing.
    """
    own = task_action(xml)
    if own is None:
        gone = args.isascii()
    elif own[1] != args:
        print("Admin start task has other arguments than this start - asking through UAC instead")
        return False
    else:
        gone = sys.executable.isascii() and not os.path.isfile(own[0])
    if gone:
        print("Admin start task points to files that are gone - asking through UAC instead")
    return not gone


def run_admin_task(args: str | None = None) -> bool:
    """Start the receiver as administrator without UAC: an existing ADMIN_NAME task with the highest privileges -> schtasks /run.

    True when it started. No task / ordinary privileges in the task -> False (then the UAC prompt). args: the
    arguments of this start (rx_config.autostart_command) - a task with different ones -> False: the task would run the
    receiver with its own, and the --config / --pads of this start would be lost silently. The same for a task whose files
    are gone (_starts_this_receiver).
    """
    try:
        r = _schtasks("/query", "/tn", ADMIN_NAME, "/xml")
        if r.returncode != 0 or HIGHEST not in r.stdout:
            return False
        if args is not None and not _starts_this_receiver(r.stdout, args):
            return False
        return _schtasks("/run", "/tn", ADMIN_NAME).returncode == 0
    except _TASK_ERRORS as e:
        print(f"Admin start task: cannot run ({e!r})")
        return False


def sync_privileges() -> None:
    """Give the receiver's tasks the highest privileges only when nothing it loads can be changed by a regular user.

    Safe: the autostart task gets the highest privileges (from the next logon the receiver starts as administrator on its
    own, HIDMaestro needs it) and the admin task is refreshed (a manual start without a UAC prompt). Exposed
    (rx_security.elevation_exposed): both lose them - a task would hand any program of the user administrator rights
    without a prompt; the receiver asks through UAC until the folder is secured. Called by an elevated receiver only.
    """
    import rx_events as ev
    import rx_security
    import rx_config
    from rx_i18n import _
    if rx_security.elevation_exposed():
        if demote():
            ev.warn(_("Autostart bez uprawnień administratora: folder receivera (albo Python lub własny DLL) może zmienić "
                      "zwykły użytkownik, więc start pyta przez UAC. Użyj Ustawienia → Bezpieczeństwo → „Zabezpiecz folder”."))
        return
    cmd = rx_config.autostart_command()
    if elevate(*cmd):
        ev.info(_("Autostart ustawiony na uprawnienia administratora (HIDMaestro)"))
    ensure_admin_task(*cmd)       # the next manual start as administrator without a UAC prompt
