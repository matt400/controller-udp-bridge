"""Receiver: an update whose new code cannot start is undone at that same start (rx_rescue). Runs the real
receiver_controller.py of a throwaway repository as a program, with one module broken by the "update".
    python3 tests/test_start_rescue.py receiver"""
import os, shutil, subprocess, sys, tempfile, types
RX = os.path.abspath(sys.argv[1]); CM = os.path.join(RX, "..", "common")
sys.path[:0] = [RX, CM]
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
from chk import check, fails
import gitupdate as G
import rx_rescue as R

ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
# runs receiver_controller.py as __main__ with a stubbed WinAPI; the restart only leaves a mark
DRIVER = """
import ctypes, runpy, sys, types
class F:
    def __getattr__(s, n): return F()
    def __call__(s, *a, **k): return 1
ctypes.windll = types.SimpleNamespace(kernel32=F(), user32=F(), winmm=F(), shcore=F())
rx = sys.argv[1]
sys.argv = [rx + "/receiver_controller.py", "--no-gui"]
sys.path[0] = rx
import rx_rescue
def restart():
    print("RESTARTED", flush=True)
    raise SystemExit(0)
rx_rescue.restart = restart
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def repo(broken):
    """A repository whose last commit breaks the module `broken`; return (path, old commit, new commit)."""
    path = tempfile.mkdtemp()
    for src in (RX, CM):
        shutil.copytree(src, os.path.join(path, os.path.basename(os.path.abspath(src))),
                        ignore=shutil.ignore_patterns("__pycache__", ".mypy_cache", "*.json", "*.log", "*.toml"))
    git(path, "init", "-q", "-b", "main")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "old")
    with open(os.path.join(path, broken), "a", encoding="utf-8") as f:
        f.write("\nimport no_such_module_from_the_update\n")
    git(path, "commit", "-qam", "new")
    return path, git(path, "rev-parse", "HEAD~1"), git(path, "rev-parse", "HEAD")


def start(path):
    return subprocess.run([sys.executable, "-c", DRIVER, os.path.join(path, "receiver")], cwd=path, env=ENV,
                          capture_output=True, text=True, timeout=60)


# before startup_check (never undone before) and after it (undone only by a second start before)
for module in ("common/proto.py", "receiver/rx_config.py", "receiver/rx_update.py", "receiver/rx_net.py"):
    path, old, new = repo(module)
    G.begin_probation(path, old, new, shutil.which("git") or "")
    r = start(path)
    st = G.update_state(path)
    check(git(path, "rev-parse", "HEAD") == old and "RESTARTED" in r.stdout,
          f"{module} does not import: rolled back and restarted at the first start {r.stdout[-300:] if fails else ''}")
    check(st.get("state") == G.ROLLED_BACK and "no_such_module" in G.rollback_text(st), f"the window can say why: {G.rollback_text(st)}")

path, old, new = repo("receiver/rx_config.py")
r = start(path)
check(r.returncode == 1 and "no_such_module" in r.stderr and git(path, "rev-parse", "HEAD") == new, "no update on probation: the error as it is")

# ---------- roll_back: what it refuses ----------
G.begin_probation(path, old, old)
check(not R.roll_back(path, "x") and git(path, "rev-parse", "HEAD") == new, "HEAD moved on by hand: left as it is")
G.begin_probation(path, "--upload-pack=evil", new)
check(not R.roll_back(path, "x") and git(path, "rev-parse", "HEAD") == new, "a note without full hashes: nothing runs")
G.begin_probation(path, old, new, shutil.which("git") or "")
with open(os.path.join(path, ".git", "index.lock"), "w"):
    pass
check(not R.roll_back(path, "x") and G.update_state(path).get("state") == G.PROBATION, "git reset refused: the note stays for the next start")

# ---------- the same contract as gitupdate, and no module of the repository ----------
check((R.STATE, R.PROBATION, R.ROLLED_BACK, R.GIT_PATHS) == (G.UPDATE_STATE, G.PROBATION, G.ROLLED_BACK, G.GIT_PATHS), "the note's format matches gitupdate")
check(R._find_git("git.exe") != "git.exe" and R._find_git(sys.executable) == sys.executable, "the noted git only by an absolute path that exists")
LOADED = """
import os, sys
before = set(sys.modules)
import rx_rescue
root = os.path.join(rx_rescue.ROOT, "")
print([m for m in set(sys.modules) - before if (getattr(sys.modules[m], "__file__", "") or "").startswith(root)])
"""
r = subprocess.run([sys.executable, "-c", LOADED], cwd=RX, capture_output=True, text=True)
check(r.stdout.strip() == "['rx_rescue']", f"rx_rescue loads no other module of the repository: {r.stdout}{r.stderr}")

# ---------- the restart: lock released first, outside the job, retried inside it, then this process ends ----------
log = []
refuse = True


def popen(cmd, creationflags=0, **kw):
    log.append(("popen", cmd, creationflags, kw))
    if refuse and creationflags & R.BREAKAWAY:
        raise PermissionError(5, "Access is denied")


R.BREAKAWAY, R.DETACHED = 0x01000000, 0x208
R.subprocess = types.SimpleNamespace(Popen=popen, DEVNULL=subprocess.DEVNULL)
real_exit, os._exit = os._exit, lambda code: log.append(("exit", code))
sys.modules["rx_winapi"] = types.SimpleNamespace(release_single_instance=lambda: log.append(("release",)))
real_sys, R.sys = R.sys, types.SimpleNamespace(executable="/py/pythonw.exe", argv=["rc.py", "--pads", "2"], modules=sys.modules, stdout=None)
R._relaunch()
R.sys, os._exit = real_sys, real_exit
del sys.modules["rx_winapi"]
check([e[0] for e in log] == ["release", "popen", "popen", "exit"], f"lock, breakaway refused, retried without it, exit: {[e[0] for e in log]}")
check([e[2] for e in log[1:3]] == [0x01000208, 0x208] and log[2][3]["stdout"] == subprocess.DEVNULL, "pythonw: detached both times")
check(log[2][1] == [os.path.abspath("/py/pythonw.exe"), "-E", "-s", os.path.abspath("rc.py"), "--pads", "2"], f"the same arguments: {log[2][1]}")
sys.exit(1 if fails else 0)
