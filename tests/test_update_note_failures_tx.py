"""The probation note when something around it fails. git that cannot run says nothing about HEAD: the note stays, so the rollback
is tried again. A note that cannot be removed neither stops the program nor undoes a healthy version later.
    python3 tests/test_update_note_failures_tx.py sender"""
import subprocess, tempfile
import os, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(2, sys.argv[1] + "/service")
from chk import check, fails, raises
import gitupdate as G
import rollback as RB

OLD, NEW = "a" * 40, "b" * 40
broken = subprocess.CompletedProcess([], 128, "", "fatal: detected dubious ownership")
root = tempfile.mkdtemp()
os.mkdir(os.path.join(root, ".git"))

G.begin_probation(root, OLD, NEW)
G.git = lambda *_a, **_k: broken
err = G.rollback(root, "test")
check("dubious" in err and G.update_state(root).get("state") == G.PROBATION, f"gitupdate: the note stays ({err})")
RB._git = lambda *_a: broken
raises(RuntimeError, lambda: RB.roll_back(root), "rollback.py: a failed git is an error")
check(G.update_state(root).get("state") == G.PROBATION, "rollback.py: the note stays")

# a second start whose rollback fails: the version runs on, and the note goes once it is healthy
import sender_config; sender_config.init(["127.0.0.1"])
import sender_update as U
U.ROOT, G.HEALTHY_S = root, 0.0
G.note_boot(root)
U.check_probation()
check(G.update_state(root).get("boots", 0) > 1, "the rollback of a second start failed: the note is still there")
U.note_alive()
check(G.update_state(root) == {}, "healthy after all: the note is gone, no later start undoes it")
G.begin_probation(root, OLD, NEW)

real = os.remove


def denied(_p):
    raise PermissionError(13, "in use")


G.os.remove = denied
try:
    G.clear_update_state(root)
    check(G.note_boot(root).get("state") is None, "a note that cannot be removed is emptied: no rollback at the next start")
    write, G._write_state = G._write_state, lambda *_a: denied("")
    G.clear_update_state(root)
    check(True, "nothing can be written: reported, not raised")
except OSError as e:
    check(False, f"clear_update_state raised {e!r}")
G.os.remove = real
sys.exit(1 if fails else 0)
