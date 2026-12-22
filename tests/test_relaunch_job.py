"""Receiver: a restarted receiver must leave the Task Scheduler job (otherwise it is killed with the old process)."""
import os, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import rxenv  # noqa: F401 - Windows stubs
import rx_winapi as W

from chk import ok
started: list[int] = []


def popen(cmd, **kw):
    started.append(kw.get("creationflags", 0))
    if refuse and kw.get("creationflags", 0) & W.CREATE_BREAKAWAY_FROM_JOB:
        raise PermissionError(5, "Access is denied")


W.subprocess.Popen = popen
refuse = False
W._spawn(["python", "x.py"], {"creationflags": W.DETACHED_PROCESS | W.CREATE_NEW_PROCESS_GROUP})
assert started == [W.DETACHED_PROCESS | W.CREATE_NEW_PROCESS_GROUP | W.CREATE_BREAKAWAY_FROM_JOB], started
ok("restart: the new process starts with CREATE_BREAKAWAY_FROM_JOB (other flags kept)")

started.clear(); W._spawn(["python", "x.py"], {})
assert started == [W.CREATE_BREAKAWAY_FROM_JOB], started
ok("restart from the console (no flags): with breakaway too")

started.clear(); refuse = True
W._spawn(["python", "x.py"], {"creationflags": W.DETACHED_PROCESS})
assert started == [W.DETACHED_PROCESS | W.CREATE_BREAKAWAY_FROM_JOB, W.DETACHED_PROCESS], started
ok("the job does not allow breakaway: retry without the flag (the receiver does not vanish)")

# ---------- relaunch(): the options of the new process, with and without administrator rights ----------
spawned: list[tuple] = []
asked: list[list[str]] = []
answer = [False]                          # the UAC prompt: accepted or not
W._spawn = lambda cmd, kw: spawned.append((cmd, kw))
W.relaunch_admin = lambda cmd: asked.append(cmd) or answer[0]
W.sys = type("Sys", (), {"executable": r"C:/Py/pythonw.exe", "argv": ["rc.py", "--pads", "2"]})
os.environ["DSB_TEST_KEPT"] = "yes"
W.relaunch({"DSB_CONSOLE_ON": "1"})
cmd, kw = spawned[-1]
assert cmd[-2:] == ["--pads", "2"] and not asked, (cmd, asked)
assert kw["env"]["DSB_CONSOLE_ON"] == "1" and kw["env"]["DSB_TEST_KEPT"] == "yes", "the extra variables on top of the old ones"
assert kw["creationflags"] == W.DETACHED_PROCESS | W.CREATE_NEW_PROCESS_GROUP and kw["stdout"] == W.subprocess.DEVNULL, kw
W.sys.executable = r"C:/Py/python.exe"
W.relaunch()
assert "creationflags" not in spawned[-1][1] and "stdout" not in spawned[-1][1], "a console start keeps its console"
ok("relaunch: the same arguments, the console mode state in the environment, pythonw detached from the old process")

spawned.clear()
W.relaunch(admin=True)
assert len(asked) == 1 and len(spawned) == 1, "UAC declined: an ordinary restart, the receiver does not vanish"
spawned.clear(); answer[0] = True
W.relaunch(admin=True)
assert len(asked) == 2 and not spawned, "UAC accepted: one new process, not two"
assert not any(a.startswith("--restart-console") for a in asked[-1]), "no console state given: no argument"
W.relaunch({"DSB_CONSOLE_ON": "0"}, admin=True)
assert asked[-1][-3:] == ["--pads", "2", "--restart-console=0"], asked[-1]
answer[0] = False
W.relaunch({"DSB_CONSOLE_ON": "1"}, admin=True)
assert spawned[-1][0][-2:] == ["--pads", "2"] and spawned[-1][1]["env"]["DSB_CONSOLE_ON"] == "1", spawned[-1]
ok("relaunch as administrator: the console mode state is an argument (UAC drops the environment), declined: a variable as before")

import rx_config
real_argv = sys.argv
os.environ.pop("DSB_CONSOLE_ON", None)
sys.argv = ["rc.py", "--pads", "2", "--restart-console=1"]
rx_config.take_restart_args()
assert sys.argv == ["rc.py", "--pads", "2"] and os.environ.pop("DSB_CONSOLE_ON") == "1", sys.argv
assert "restart-console" not in rx_config.autostart_command()[1]
sys.argv = ["rc.py", "--restart-console=evil"]
rx_config.take_restart_args()
assert sys.argv == ["rc.py"] and "DSB_CONSOLE_ON" not in os.environ, "an unknown value is dropped"
sys.argv = real_argv
ok("the new process: the state back in the environment, the argument gone (not in the next restart or the autostart task)")
ok("relaunch as administrator: one process, whatever the answer in UAC")
print("RELAUNCH JOB OK")
