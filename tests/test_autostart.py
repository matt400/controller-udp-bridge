"""Autostart (rx_autostart): a Task Scheduler task at logon instead of a Run entry (delayed by Windows),
migration of the old entry, a Run entry as the fallback when schtasks fails, disabling."""
import os, subprocess, sys, types
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_autostart as A
from chk import ok
NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}

# ---------- the task XML ----------
xml = A.task_xml(r"C:\Py\pythonw.exe", r'"C:\a & b\receiver_controller.py" --config x.toml', r"C:\a & b", r"PC\Ala")
root = ET.fromstring(xml.split("\n", 1)[1])                       # no UTF-16 declaration (this is text, not bytes)
get = lambda path: root.find(path, NS).text
assert get("t:Triggers/t:LogonTrigger/t:UserId") == r"PC\Ala"
assert root.find("t:Triggers/t:LogonTrigger/t:Delay", NS) is None, "no delay"
assert get("t:Settings/t:ExecutionTimeLimit") == "PT0S", "no 72 h limit"
assert get("t:Settings/t:DisallowStartIfOnBatteries") == "false" and get("t:Settings/t:StopIfGoingOnBatteries") == "false"
assert get("t:Settings/t:MultipleInstancesPolicy") == "IgnoreNew"
assert get("t:Settings/t:Priority") == "4", "normal priority (the default of a task is below normal)"
assert get("t:Actions/t:Exec/t:Command") == r"C:\Py\pythonw.exe"
assert get("t:Actions/t:Exec/t:Arguments") == r'"C:\a & b\receiver_controller.py" --config x.toml', "znaki XML uciekane"
assert get("t:Actions/t:Exec/t:WorkingDirectory") == r"C:\a & b"
ok("XML: at logon, no delay and no time limit, on battery too, paths escaped correctly")

assert A.split_command(r'"C:\Py 3\pythonw.exe" "C:\r\receiver_controller.py" --pads 2') == \
    (r"C:\Py 3\pythonw.exe", r'"C:\r\receiver_controller.py" --pads 2')
assert A.split_command(r"C:\Py\pythonw.exe C:\r\rc.py") == (r"C:\Py\pythonw.exe", r"C:\r\rc.py")
ok("command from the Run entry -> program + arguments (with and without quotes)")

# ---------- enable / migrate / disable (schtasks and the registry faked) ----------
reg, runs, rc, files, created = {}, [], [0], [], []
def fake_schtasks(*args):
    runs.append(args)
    if args[0] == "/create":
        files.append(args[args.index("/xml") + 1])
        created.append(open(files[-1], encoding="utf-16").read())
        assert open(args[args.index("/xml") + 1], encoding="utf-16").read().startswith("<?xml"), "plik XML w UTF-16"
    return types.SimpleNamespace(returncode=rc[0], stdout="", stderr="Access denied" if rc[0] else "")
A._schtasks = fake_schtasks
A._run_value = lambda: reg.get(A.NAME)
A._set_run = lambda cmd: reg.pop(A.NAME, None) if cmd is None else reg.__setitem__(A.NAME, cmd)

reg[A.NAME] = r'"C:\Py\pythonw.exe" "C:\r\receiver_controller.py"'
assert A.migrate() and A.NAME not in reg and runs[-1][:3] == ("/create", "/tn", A.NAME)
assert runs[-1][-1] == "/f", "an existing task is replaced without a question nobody would answer"
assert r'<Arguments>-E -s "C:\r\receiver_controller.py"</Arguments>' in created[-1], "the old entry had no interpreter flags"
assert files and not any(os.path.exists(p) for p in files), "the temporary XML file is removed"
runs.clear()
assert not A.migrate() and not runs, "without an old entry nothing happens"
ok("migration: old Run entry -> task, entry removed; nothing the second time")

rc[0] = 1
reg[A.NAME] = r'"C:\Py\pythonw.exe" "C:\r\receiver_controller.py"'
assert not A.migrate() and A.NAME in reg, "schtasks fails -> the Run entry stays (autostart still works)"
def hung(*args):
    raise subprocess.TimeoutExpired("schtasks", A.SCHTASKS_TIMEOUT_S)
A._schtasks = hung
assert not A.migrate() and A.NAME in reg, "schtasks hangs: the same"
reg.clear()
assert "Run key" in A.enable("py.exe", "rc.py") and reg[A.NAME] == "py.exe rc.py", "enable while schtasks hangs: the Run entry"
def no_registry():
    raise OSError("registry")
run_value, A._run_value = A._run_value, no_registry
assert A.migrate() is False, "an unreadable registry does not stop the receiver's housekeeping"
A._run_value = run_value
A._schtasks = fake_schtasks
reg.clear()
msg = A.enable(r"C:\Py 3\pythonw.exe", r'"C:\r\receiver_controller.py"')
assert "Run key" in msg and reg[A.NAME] == r'"C:\Py 3\pythonw.exe" "C:\r\receiver_controller.py"', "enable: the Run entry as the fallback"
rc[0] = 0
msg = A.enable(r"C:\Py\pythonw.exe", r'"C:\r\receiver_controller.py"')
assert "Task Scheduler" in msg and A.NAME not in reg
assert A.disable() == "Autostart disabled." and runs[-1] == ("/delete", "/tn", A.NAME, "/f")
rc[0], reg[A.NAME] = 1, "old.exe"
assert A.disable() == "Autostart disabled." and A.NAME not in reg, "no task, only the old Run entry: removed too"
assert A.disable() == "Autostart was not enabled.", "neither of them"
rc[0] = 0
def task_kept(*args):
    return types.SimpleNamespace(returncode=int(args[0] == "/delete"), stdout="", stderr="Access denied")
def no_answer(*args):
    raise subprocess.TimeoutExpired("schtasks", 20)
for broken, said in ((task_kept, "still on"), (no_answer, "may still be on")):
    A._schtasks = broken
    reg[A.NAME] = "x"
    msg = A.disable()
    assert said in msg, f"a task that could not be deleted is reported, not 'was not enabled': {msg}"
    assert A.NAME not in reg, "the Run entry is removed also when Task Scheduler fails"
A._schtasks = fake_schtasks
ok("schtasks error: Run entry as the fallback; enable removes the old entry; disable removes the task")

# ---------- HIDMaestro: task with the highest privileges ----------
assert A.LEAST in xml and A.HIGHEST not in xml, "normal privileges by default"
assert A.HIGHEST in A.task_xml("a.exe", "", "C:\\", "PC\\Ala", elevated=True)
written = []
def query_schtasks(*args):
    runs.append(args)
    if args[0] == "/query":
        return types.SimpleNamespace(returncode=qrc[0], stdout=qout[0], stderr="")
    if args[0] == "/create":
        written.append(open(args[args.index("/xml") + 1], encoding="utf-16").read())
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")
A._schtasks = query_schtasks
qrc, qout = [0], ["<Task>" + A.LEAST + "</Task>"]
assert A.elevate(r"C:\Py\pythonw.exe", r'"C:\r\receiver_controller.py"') and A.HIGHEST in written[-1] \
    and "receiver_controller.py" in written[-1], "task without privileges -> the same task with the highest ones"
script = os.path.join(os.path.dirname(A.__file__), "receiver_controller.py")
own = f'"{script}" --config own.toml'
qout[0] = A.task_xml(r"C:\Own\pythonw.exe", own, "C:\\", "PC\\Ala")
assert A.elevate(r"C:\Py\pythonw.exe", r'"C:\r\receiver_controller.py" --pads 1')
assert A.task_action(written[-1]) == (r"C:\Py\pythonw.exe", "-E -s " + own), \
    "the task keeps its own options, with the interpreter flags and this receiver's Python (the task's may be anyone's program)"
assert f"<WorkingDirectory>{os.path.dirname(script)}</WorkingDirectory>" in written[-1], "it runs in the script's folder"
n = len(written)
foreign = os.path.join(TMP, "evil.py")
open(foreign, "w").close()
# any program of the user can write such a task; Windows joins the text glued to a closing quote to the path (a name with .. = another file)
for args in (f'"{foreign}"', f'-E -s "{foreign}" "{script}"', "", f'"{script}"/../../x/evil.py'):
    qout[0] = A.task_xml(foreign, args, "C:\\", "PC\\Ala")
    assert not A.elevate(r"C:\Py\pythonw.exe", own) and len(written) == n, f"a task that starts another program is not raised: {args}"
here, A.HERE = A.HERE, os.path.join(TMP, "Program Files")
spaced = os.path.join(A.HERE, "receiver_controller.py")
assert A._runs_this_script(f'-E -s "{spaced}" --pads 2') and not A._runs_this_script(f"-E -s {spaced}"), "without quotes the path ends at its space"
A.HERE = here
qout[0] = "<Task>" + A.HIGHEST + "</Task>"
assert not A.elevate("a.exe", "") and len(written) == n, "already elevated: no change"
qrc[0], qout[0] = 1, "<Task>" + A.LEAST + "</Task>"
assert not A.elevate("a.exe", "") and len(written) == n, "no task (autostart off): creates nothing, whatever schtasks prints"
ok("HIDMaestro: autostart task with the highest privileges only when autostart is on")

# ---------- start task as administrator (no UAC) ----------
written.clear(); runs.clear()
assert A.ensure_admin_task(r"C:\Py\pythonw.exe", r'"C:\r\receiver_controller.py"')
assert runs[-1][2] == A.ADMIN_NAME and A.HIGHEST in written[-1] and "<Triggers></Triggers>" in written[-1], "no trigger"
qrc[0], qout[0] = 0, "<Task>" + A.HIGHEST + "</Task>"
assert A.run_admin_task() and runs[-1] == ("/run", "/tn", A.ADMIN_NAME)
qout[0] = "<Task>" + A.LEAST + "</Task>"
assert not A.run_admin_task() and runs[-1][0] == "/query", "task without the highest privileges: does not start (it would loop)"
qrc[0], qout[0] = 1, "<Task>" + A.HIGHEST + "</Task>"
assert not A.run_admin_task() and runs[-1][0] == "/query", "no task"
ok("DualSenseBridgeAdmin task: created without a trigger, run only with the highest privileges")

# ---------- the admin task of a receiver that is not there any more ----------
real_exe = sys.executable
gone = os.path.join(TMP, "gone", "receiver_controller.py")
def admin_task(exe, args):
    qrc[0], qout[0] = 0, A.task_xml(exe, args, "C:\\", "PC\\Ala", elevated=True, logon=False)
start = f'-E -s "{script}"'
admin_task(real_exe, start)
assert A.run_admin_task(start) and runs[-1][0] == "/run", "the same receiver: through the task"
admin_task(real_exe, f'-E -s "{gone}"')
assert not A.run_admin_task(start) and runs[-1][0] == "/query", "the old folder is gone: schtasks would report success and nothing would start"
admin_task(os.path.join(TMP, "Python310", "pythonw.exe"), start)
assert not A.run_admin_task(start) and runs[-1][0] == "/query", "the Python of the task was uninstalled: the same"
own_start = '-E -s "C:\\Użytkownicy\\receiver_controller.py"'
admin_task(real_exe, '-E -s "C:\\U?ytkownicy\\receiver_controller.py"')
assert A.run_admin_task(own_start) and runs[-1][0] == "/run", "a path garbled by the console code page proves nothing: as before"
ok("the admin task with a missing script or Python is not run (a UAC prompt instead of a start that never happens)")

# ---------- --config "" (no file) stays empty ----------
import rx_config
for argv, want in ((["--config="], "--config="), (["--config", "", "--pads", "2"], '--config "" --pads 2')):
    assert rx_config.autostart_command(argv)[1].endswith(want), f"{argv}: {rx_config.autostart_command(argv)[1]}"
assert os.path.abspath("r.toml") in rx_config.autostart_command(["--config", "r.toml"])[1], "a real path is made absolute"
ok('autostart keeps --config "" - not the current folder, which is no file to read')

# ---------- code a regular user can change: no task with the highest privileges ----------
tasks = {}
def task_schtasks(*args):
    runs.append(args)
    name = args[args.index("/tn") + 1]
    if args[0] == "/query":
        return types.SimpleNamespace(returncode=0 if name in tasks else 1, stdout=tasks.get(name, ""), stderr="")
    if args[0] == "/create":
        tasks[name] = open(args[args.index("/xml") + 1], encoding="utf-16").read()
    if args[0] == "/delete":
        assert args[-1] == "/f", "without /f schtasks waits for an answer"
        tasks.pop(name, None)
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")
A._schtasks = task_schtasks
A.create_task(r"C:\Py\pythonw.exe", f'"{script}" --config r.toml', elevated=True)
A.create_task(r"C:\Py\pythonw.exe", f'"{script}"', elevated=True, name=A.ADMIN_NAME, logon=False)
assert A.demote() and A.LEAST in tasks[A.NAME] and A.ADMIN_NAME not in tasks
assert f'<Arguments>-E -s "{script}" --config r.toml</Arguments>' in tasks[A.NAME] and "<LogonTrigger>" in tasks[A.NAME], "the autostart keeps its command and trigger"
assert not A.demote(), "nothing elevated left: no change"
A.create_task(r"C:\Py\pythonw.exe", f'"{script}"', elevated=True)
assert A.demote() and not A.demote(), "only the autostart task was elevated: that is a change too"
ok("demote: the autostart task back to normal privileges (own command kept), the admin task removed")

# ---------- an existing autostart task with a wrong working folder (made by an older receiver) repairs itself ----------
folder = os.path.dirname(script)
args = f'-E -s "{script}" --config r.toml'
for elevated, level in ((True, A.HIGHEST), (False, A.LEAST)):
    tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", args, r"C:\gone", r"PC\Ala", elevated=elevated)
    assert A.harden(), "a wrong working folder: rewritten"
    assert f"<WorkingDirectory>{folder}</WorkingDirectory>" in tasks[A.NAME] and level in tasks[A.NAME], "the same privileges"
    assert A.task_action(tasks[A.NAME]) == (rx_config.autostart_command()[0] if elevated else r"C:\Py\pythonw.exe", args) \
        and "<LogonTrigger>" in tasks[A.NAME], "the same arguments and trigger; with administrator rights always this receiver's Python"
    runs.clear()
    assert not A.harden() and [r[0] for r in runs] == ["/query"], "the next start finds nothing to do"
tasks[A.NAME] = tasks[A.NAME].replace(f"<WorkingDirectory>{folder}</WorkingDirectory>", "")
assert A.harden() and f"<WorkingDirectory>{folder}</WorkingDirectory>" in tasks[A.NAME], "no working folder at all: added"
tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", f'"{script}"', folder, r"PC\Ala")
assert A.harden() and A.task_action(tasks[A.NAME])[1] == f'-E -s "{script}"', "the right folder but no interpreter flags: repaired too"
tasks[A.NAME] = garbled = A.task_xml(r"C:\Py\pythonw.exe", '-E -s "C:\\?\\receiver_controller.py"', r"C:\gone", r"PC\Ala")
assert not A.harden() and tasks[A.NAME] == garbled, "a script path that cannot be read back: the task is left alone"

# ---------- the Python of the task is gone (upgraded, the old one uninstalled) ----------
old_python = os.path.join(TMP, "Python310", "pythonw.exe")
for level in (A.HIGHEST, A.LEAST):
    tasks[A.NAME] = A.task_xml(old_python, args, folder, r"PC\Ala", elevated=level == A.HIGHEST)
    assert A.harden() and A.task_action(tasks[A.NAME]) == (rx_config.autostart_command()[0], args) and level in tasks[A.NAME], \
        "it would start nothing at the next logon: this receiver's Python, the task's own arguments and privileges"
    assert not A.harden(), "once"
for python, command in ((old_python, f'-E -s "{foreign}"'), (os.path.join(TMP, "?ukasz", "pythonw.exe"), args), ("pythonw.exe", args)):
    tasks[A.NAME] = kept = A.task_xml(python, command, A._script_folder(python, command), r"PC\Ala")
    assert not A.harden() and tasks[A.NAME] == kept, f"another program, or a path that proves nothing: left alone ({python})"
ok("a task whose Python was uninstalled gets the running one")

# ---------- the receiver of the task is gone (the folder was moved) ----------
import rx_events
real_command = rx_config.autostart_command
rx_config.autostart_command = lambda: (r"C:\Py\pythonw.exe", start)
notes = lambda: [e.level for e in rx_events.since(0)]
dead = f'-E -s "{gone}" --pads 2'
tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", dead, os.path.dirname(gone), r"PC\Ala", elevated=True)
n = len(notes())
assert A.demote() and A.HIGHEST not in tasks[A.NAME], "a dead task does not keep the administrator rights: anyone could put a file there"
assert A.task_action(tasks[A.NAME]) == (r"C:\Py\pythonw.exe", start) and notes()[n:] == ["warn"], "it starts this receiver, and the log says so"
tasks[A.NAME] = garbled.replace(A.LEAST, A.HIGHEST)
assert A.demote() and A.HIGHEST not in tasks[A.NAME], "a command that cannot be read back: the same"
tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", dead, os.path.dirname(gone), r"PC\Ala", elevated=True)
n = len(notes())
assert A.harden() and A.task_action(tasks[A.NAME]) == (r"C:\Py\pythonw.exe", start) and A.LEAST in tasks[A.NAME] and notes()[n:] == ["warn"]
assert not A.harden(), "once"
tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", start, folder, r"PC\Ala", elevated=True)
real_create, A.create_task = A.create_task, lambda *a, **k: (False, "Access denied")
n = len(notes())
assert not A.demote() and notes()[n:] == ["error"], "rights that could not be taken away are reported in the window"
A.create_task = real_create
ok("a task of a receiver that is gone: pointed at this one, at normal privileges, with a note in the log")

# ---------- rewriting a task leaves it to its account ----------
SID = "S-1-5-21-1-2-3-1001"
users = lambda: set(ET.fromstring(tasks[A.NAME].split("\n", 1)[1]).itertext()) & {"PC\\Kid", "PC\\Admin", SID}
real_user, A.user_id = A.user_id, lambda: "PC\\Admin"
for rewrite, elevated, command in ((lambda: A.elevate("a", "b"), False, start), (A.demote, True, start), (A.harden, True, f'"{script}"'),
                                   (A.harden, True, dead)):
    tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", command, folder, "PC\\Kid", elevated=elevated)
    assert rewrite() and users() == {"PC\\Kid"}, f"the administrator who rewrites it does not take it over: {users()}"
tasks[A.NAME] = A.task_xml(r"C:\Py\pythonw.exe", start, folder, "PC\\Kid").replace("<UserId>PC\\Kid</UserId><LogonType>", f"<UserId>{SID}</UserId><LogonType>")
assert A.elevate("a", "b") and users() == {SID}, "the SID is preferred: a name may come back garbled"
assert A.task_user("<UserId>PC\\?ukasz</UserId>") is None, "a garbled name is not used"
A.user_id = real_user
rx_config.autostart_command = real_command
ok("elevate / demote / harden keep the task's account")
tasks.clear()
assert not A.harden() and not tasks, "autostart off: no task appears"
foreign = os.path.join(tempfile.mkdtemp(), "other.py"); open(foreign, "w").close()
tasks[A.NAME] = planted = A.task_xml(r"C:\evil.exe", f'"{foreign}"', "/", A.user_id(), elevated=False).replace("</Task>", f"<Data>{A.HIGHEST}</Data></Task>")
assert not A.harden() and tasks[A.NAME] == planted, "a task that only claims to be elevated and starts another program is not rewritten with administrator rights"
del tasks[A.NAME]
ok("harden: an existing task gets the receiver's folder, once, with its arguments and privileges kept")

import rx_security, rx_config
calls = []
A.elevate = lambda *a: calls.append("elevate") or True
A.ensure_admin_task = lambda *a: calls.append("admin") or True
A.demote = lambda: calls.append("demote") or True
rx_config.autostart_command = lambda: ("py.exe", "rc.py")
rx_security.elevation_exposed = lambda: True
A.sync_privileges()
assert calls == ["demote"], calls
calls.clear()
rx_security.elevation_exposed = lambda: False
A.sync_privileges()
assert calls == ["elevate", "admin"], calls
assert [e.level for e in rx_events.since(0)][-2:] == ["warn", "info"], "both changes are in the window's event log"
ok("sync_privileges: exposed code -> demote only (no task without a UAC prompt); secured -> elevate + the admin task")
print("AUTOSTART OK")
