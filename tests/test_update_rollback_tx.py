"""Sender: the probation after an update and the rollback - healthy new code clears the note, new code that never gets its
ping loop going (or died at an earlier start) is reset to the previous commit and re-executed, the next start reports the
rollback; sender/service/rollback.py (the systemd OnFailure unit) does the same from outside and agrees with gitupdate on
the note's format.
    python3 tests/test_update_rollback_tx.py sender"""
import os, subprocess, sys, tempfile
TX = os.path.abspath(sys.argv[1])
sys.path.insert(0, TX)
sys.path.insert(1, TX + "/../common")
sys.path.insert(2, TX + "/service")
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
import sender_config; sender_config.init(["127.0.0.1"])
import gitupdate as G
import rollback as RB
import sender_update as U
from chk import check, fails, wait_for
from proto import UPD_FAILED

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def repo():
    """A repository with two commits; returns (path, old, new) with HEAD at new."""
    path = tempfile.mkdtemp()
    git(path, "init", "-q", "-b", "main")
    for text in ("old", "new"):
        with open(os.path.join(path, "x.py"), "w") as f:
            f.write(text)
        git(path, "add", "x.py")
        git(path, "commit", "-qm", text)
    new = git(path, "rev-parse", "HEAD")
    return path, git(path, "rev-parse", "HEAD~1"), new


check((RB.STATE, RB.PROBATION, RB.ROLLED_BACK) == (G.UPDATE_STATE, G.PROBATION, G.ROLLED_BACK),
      "rollback.py and gitupdate share the note's path and states")
execs = []
U._exec = lambda exe, argv: execs.append(argv)
G.PROBATION_S = G.HEALTHY_S = 60.0         # no timer fires on its own; a section that needs one shortens it

# ---------- healthy: the ping loop runs for HEALTHY_S ----------
work, old, new = repo()
U.ROOT = work
G.begin_probation(work, old, new)
U.check_probation()
check(U._probation_t is not None and G.update_state(work)["boots"] == 1, "the first start of the new code: on probation, counted")
U.note_alive()
check(G.update_state(work).get("state") == G.PROBATION, "not healthy before HEALTHY_S")
G.HEALTHY_S = 0.0
U.note_alive()
check(U._probation_t is None and G.update_state(work) == {} and git(work, "rev-parse", "HEAD") == new,
      "healthy after HEALTHY_S of the ping loop: the note is gone, the new code stays")
check(U._watchdog.finished.is_set(), "a healthy start cancels the watchdog")
U._probation_expired()                                     # it fired just before it was cancelled
check(not execs, "the watchdog of a healthy start does nothing")

# ---------- a hang: no ping loop within PROBATION_S ----------
G.PROBATION_S = 0.05
G.begin_probation(work, old, new)
U.check_probation()
wait_for(lambda: execs, 30)                                # the re-execution is the last step, after several git calls
G.PROBATION_S = 60.0
st = G.update_state(work)
check(git(work, "rev-parse", "HEAD") == old and st.get("state") == G.ROLLED_BACK and st.get("failed") == new and execs,
      "the watchdog: reset to the previous commit, a rollback note, the previous version re-executed")
check(open(os.path.join(work, "x.py")).read() == "old", "the files are the previous version's")

# ---------- the next start reports it ----------
U.status, U.fail_msg = 0, ""
U.check_probation()
check(U.status == UPD_FAILED and U.fail_msg.startswith(G.ROLLBACK_PREFIX) and new[:7] in U.fail_msg and "ping loop" in U.fail_msg
      and G.update_state(work) == {}, f"the rollback is reported to the window, once: {U.fail_msg!r}")

# ---------- an earlier start of the new code died: roll back at once ----------
work, old, new = repo()
U.ROOT = work
G.begin_probation(work, old, new)
G.note_boot(work)                                          # the first start counted, then it crashed
execs.clear()
U.check_probation()
check(git(work, "rev-parse", "HEAD") == old and execs and "stopped before it was healthy" in G.update_state(work)["reason"],
      "a second start without the first one becoming healthy: rolled back at once")

# ---------- a stop on purpose after the ping loop ran is not a failure ----------
work, old, new = repo()
U.ROOT = work
G.begin_probation(work, old, new)
U.check_probation()
U._pinged = True
U.on_exit()
check(G.update_state(work) == {} and U._probation_t is None, "a service stop during the probation, the loop already ran: note cleared")
if U._watchdog is not None:
    U._watchdog.cancel()

# ---------- gitupdate.rollback refuses what it must not touch ----------
work, old, new = repo()
G.begin_probation(work, old, new)
git(work, "commit", "-q", "--allow-empty", "-m", "by hand")
check("left as it is" in G.rollback(work, "x") and git(work, "log", "-1", "--format=%s") == "by hand" and G.update_state(work) == {},
      "HEAD moved on by hand since the update: not overruled, the note dropped")
G.begin_probation(work, "--upload-pack=evil", new)
check("no valid commit" in G.rollback(work, "x"), "a note without full commit hashes is never passed to git")
G.clear_update_state(work)
check(G.rollback(work, "x") == "no update on probation", "no note: nothing to roll back")

# ---------- rollback.py: the installed copy, run by the OnFailure unit ----------
SCRIPT = os.path.join(TX, "service", "rollback.py")


def run_rb(*args):
    return subprocess.run([sys.executable, "-E", "-s", SCRIPT, *args], capture_output=True, text=True, env=ENV)


work, old, new = repo()
r = run_rb(work)
check(r.returncode == 0 and "nothing to roll back" in r.stdout and git(work, "rev-parse", "HEAD") == new,
      "rollback.py without a probation note: nothing happens (an old version that fails is left to systemd)")
G.begin_probation(work, old, new)
r = run_rb(work)
st = G.update_state(work)
check(r.returncode == 0 and git(work, "rev-parse", "HEAD") == old and st.get("state") == G.ROLLED_BACK and st.get("failed") == new,
      f"rollback.py: reset to the previous commit, a note gitupdate reads ({r.stdout.strip()})")
check(G.rollback_text(st).startswith(f"{new[:7]} -> {old[:7]}: ") and "service failed" in G.rollback_text(st),
      "the note describes the rollback for the window")
check(run_rb().returncode == 2 and run_rb(tempfile.mkdtemp()).returncode == 2, "rollback.py: a usage error without a repository")
with open(os.path.join(work, G.UPDATE_STATE), "w") as f:
    f.write('{"state": "probation", "previous": "HEAD~5", "new": "x"}')
r = run_rb(work)
check(r.returncode == 0 and "no valid commit" in r.stdout and git(work, "rev-parse", "HEAD") == old, "rollback.py: a bad note is left alone")
sys.exit(1 if fails else 0)
