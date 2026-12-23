"""Sender: a restart through os.execv keeps the CPU set, the scheduling policy and the nice value of the process. They are undone
before it, so the new process does not take them for its own starting point; the nice value is set, not added to.
    python3 tests/test_restart_scheduling_tx.py sender"""
import os, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import sender_config; sender_config.init(["127.0.0.1"])
import gitupdate, sender_rt as R, sender_update as U

cpus, policy, nice = [{0, 1, 2, 3}], [os.SCHED_OTHER], [0]
R.os.sched_getaffinity = lambda _p: set(cpus[0])
R.os.sched_setaffinity = lambda _p, s: cpus.__setitem__(0, set(s))
R.os.sched_setscheduler = lambda _p, pol, _param: policy.__setitem__(0, pol)
R.os.nice = lambda n: nice.__setitem__(0, max(-20, nice[0] + n))
R.os.getpriority = lambda _w, _p: nice[0]
R.os.setpriority = lambda _w, _p, n: nice.__setitem__(0, n)
R.fast_cpus = lambda _root="/sys": {2, 3}
R.hold_cpu_latency = lambda _us: None

R.setup(True, 50, 10)
check(cpus[0] == {2, 3} and policy[0] != os.SCHED_OTHER and nice[0] == -10, "low latency is on")
seen = []
U._exec = lambda *_a: seen.append((set(cpus[0]), policy[0]))
gitupdate.rollback = lambda *_a: ""
U.roll_back("test")
check(seen == [({0, 1, 2, 3}, os.SCHED_OTHER)], f"re-executed with every CPU and the normal scheduler: {seen}")
R._affinity, R._realtime_on = None, False           # the new process: the module starts afresh, the nice value stayed
R.setup(True, 50, 0)
check(nice[0] == -10 and policy[0] == os.SCHED_OTHER, f"the second start: nice {nice[0]}, rt_priority 0 = the normal scheduler")
R.unpin_cpus()
check(cpus[0] == {0, 1, 2, 3}, "low_latency switched off later gives every CPU back")
nice[0] = -15
R.setup(False, 50, 0)
check(nice[0] == -15, "a higher priority given by the service stays")
with open(os.path.join(sys.argv[1], "sender_controller.py"), encoding="utf-8") as f:
    tail = f.read().split("if state.restart:")[1]
check("sender_rt.before_exec()" in tail.split("os.execv")[0], "the restart after an update does the same")
sys.exit(1 if fails else 0)
