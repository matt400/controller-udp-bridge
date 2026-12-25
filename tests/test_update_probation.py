"""Receiver: the probation after its own update and the rollback (rx_update.startup_check), and the window's text for a
sender update that was rolled back.
    python3 tests/test_update_probation.py receiver"""
import os, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
from rxenv import *
from chk import check, fails
import gitupdate as G
import rx_events as ev
import rx_i18n
import rx_update as U
from proto import UPD_FAILED

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def repo():
    path = tempfile.mkdtemp()
    git(path, "init", "-q", "-b", "main")
    for text in ("old", "new"):
        with open(os.path.join(path, "x.py"), "w") as f:
            f.write(text)
        git(path, "add", "x.py")
        git(path, "commit", "-qm", text)
    return path, git(path, "rev-parse", "HEAD~1"), git(path, "rev-parse", "HEAD")


def warnings():
    return [e.text for e in ev.since(0) if e.level == "warn"]


restarts = []
U.restart_after_rollback = lambda: restarts.append(1)
G.PROBATION_S, G.HEALTHY_S = 0.6, 0.1
stop = threading.Event()

# ---------- healthy: the needed parts up for HEALTHY_S ----------
work, old, new = repo()
G.begin_probation(work, old, new)
U._up.clear()
U.startup_check({"net", "gui"}, stop, work)
U.mark_up("net")
time.sleep(0.3)
check(G.update_state(work).get("state") == G.PROBATION, "the window not up yet: still on probation")
U.mark_up("gui")
time.sleep(0.7)
check(G.update_state(work) == {} and not restarts and git(work, "rev-parse", "HEAD") == new, "net and window up: healthy, the note gone")

# ---------- the window never comes up: rolled back and restarted ----------
G.begin_probation(work, old, new)
U._up.clear()
U.startup_check({"net", "gui"}, stop, work)
U.mark_up("net")
time.sleep(1.4)
st = G.update_state(work)
check(git(work, "rev-parse", "HEAD") == old and st.get("state") == G.ROLLED_BACK and "gui" in st.get("reason", "") and restarts,
      f"not up within PROBATION_S: reset to the previous commit, restarted ({st.get('reason')})")

# ---------- that restart reports it ----------
ev.clear()
U.startup_check({"net"}, stop, work)
check(not warnings(), "nothing in the event log yet: the window's language is not set that early")
rx_i18n.set_lang("en")
U.announce_rollback()
check(any("rolled back" in w for w in warnings()), f"the event log gets it in the window's language: {warnings()}")
rx_i18n.set_lang("pl")
U.announce_rollback()
check(U.rolled_back.startswith(f"{new[:7]} -> {old[:7]}") and G.update_state(work) == {}
      and any("wycofana" in w and new[:7] in w for w in warnings()), f"the next start shows the rollback in the window: {warnings()}")

# ---------- an earlier start died before it was healthy: roll back at once ----------
work, old, new = repo()
G.begin_probation(work, old, new)
G.note_boot(work)
restarts.clear()
U.startup_check({"net"}, stop, work)
check(git(work, "rev-parse", "HEAD") == old and restarts, "a second start of new code that never became healthy: rolled back at once")

# ---------- a rollback that fails: the version runs on, and once it is up the note goes ----------
work, old, new = repo()
G.begin_probation(work, old, new)
U._up.clear()
restarts.clear()
attempts = []
real_rollback, G.rollback = G.rollback, lambda *a, **k: attempts.append(a) or "git reset failed"
U.startup_check({"net"}, stop, work)
time.sleep(1.6)
check(len(attempts) == 1 and not restarts, f"one attempt, no restart ({len(attempts)})")
U.mark_up("net")
time.sleep(0.8)
check(G.update_state(work) == {}, f"up late: the note is gone, so the next start does not undo a working version ({G.update_state(work)})")
G.rollback = real_rollback

# ---------- a quick stop after it came up is no failure ----------
work, old, new = repo()
G.begin_probation(work, old, new)
U._up.clear()
s2 = threading.Event()
U.startup_check({"net"}, s2, work)
U.mark_up("net")
s2.set()
time.sleep(0.2)
check(G.update_state(work) == {} and git(work, "rev-parse", "HEAD") == new, "stopped on purpose once up: the note cleared, no rollback")

# ---------- no note: nothing happens ----------
work, old, new = repo()
restarts.clear()
U.startup_check({"net"}, stop, work)
check(not restarts and G.update_state(work) == {}, "a start without an update: nothing")

# ---------- an update leaves the probation note ----------
origin = tempfile.mkdtemp()
git(origin, "init", "-q", "-b", "main")
git(origin, "commit", "-q", "--allow-empty", "-m", "a")
clone = os.path.join(tempfile.mkdtemp(), "c")
git(origin, "clone", "-q", origin, clone)
git(origin, "commit", "-q", "--allow-empty", "-m", "b")
C.UPDATE_CHANNEL = "main"
r = U.update(clone, pip=False)
st = G.update_state(clone)
check(r.changed and st.get("state") == G.PROBATION and st.get("new") == git(clone, "rev-parse", "HEAD") and len(st.get("previous", "")) == 40,
      "after an update (before the restart) the new code is noted on probation with the previous commit")

# ---------- the sender's rollback in the window ----------
msg = G.ROLLBACK_PREFIX + "abc1234 -> 1234abc: no ping loop within 30 s of the start"
text = U.sender_text(("1234abc", 0, UPD_FAILED), msg)
check("wycofana" in text and "no ping loop" in text, f"the update window names a rolled-back sender update: {text}")
ev.clear()
S.sender_update_msg = ""
N.on_update_msg(msg); N.on_update_msg(msg)
check(len([w for w in warnings() if "wycofana" in w]) == 1 and S.sender_update_msg == msg,
      "the event log gets the sender's rollback once, not per packet copy")
N.on_update_msg("git said no")
check(len(warnings()) == 1 and S.sender_update_msg == "git said no", "an ordinary failure reason is only kept")
sys.exit(1 if fails else 0)
