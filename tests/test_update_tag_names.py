"""Release tags and rollbacks (common/gitupdate, rx_rescue, sender/service/rollback.py) on real git repositories: the final
release beats its own release candidates, a signed tag pushed again under a newer name is refused, and undoing an update keeps
the user's own changes in files the update did not touch.
    python3 tests/test_update_tag_names.py receiver"""
import importlib.util, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import gitupdate as G
import rx_rescue

if shutil.which("git") is None:
    print("SKIP  no git")
    sys.exit(0)
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
KEYGEN = G.ssh_keygen(None)
tmp = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("service_rollback", os.path.join(sys.argv[1], "..", "sender", "service", "rollback.py"))
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout.strip()


def write(path, text):
    with open(path, "w") as f:
        f.write(text)


def read(path):
    with open(path) as f:
        return f.read()


def repo(name):
    """Two commits; the second (the update) changes only code.py. Returns (path, old commit, new commit)."""
    path = os.path.join(tmp, name)
    os.makedirs(path)
    git(path, "init", "-q", "-b", "main")
    write(os.path.join(path, "mine.py"), "original\n")
    for text in ("old\n", "new\n"):
        write(os.path.join(path, "code.py"), text)
        git(path, "add", ".")
        git(path, "commit", "-qm", text.strip())
    return path, git(path, "rev-parse", "HEAD~1"), git(path, "rev-parse", "HEAD")


# ---------- the order of tags ----------
path, _old, _new = repo("order")
for name in ("v1.0.0-rc1", "v1.0.0-rc2"):
    git(path, "tag", name)
check(G.latest_release(path) == "v1.0.0-rc2", "only candidates: the newest one")
git(path, "tag", "v1.0.0")
check(G.latest_release(path) == "v1.0.0", f"the final release beats its candidates ({G.latest_release(path)})")
git(path, "tag", "v1.0.10")
git(path, "tag", "v1.0.9")
check(G.latest_release(path) == "v1.0.10", "numbers compare as numbers")
git(path, "tag", "v1.1.0-rc1")
check(G.latest_release(path) == "v1.1.0-rc1", "a candidate of the next version is newer than the last release")

# ---------- a signed tag under another name ----------
if KEYGEN:
    key = os.path.join(tmp, "key")
    subprocess.run([KEYGEN, "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
    signers = os.path.join(tmp, "signers")
    write(signers, f'r@t namespaces="git" {read(key + ".pub").strip()}\n')
    git(path, "-c", "gpg.format=ssh", "-c", f"gpg.ssh.program={KEYGEN}", "-c", f"user.signingkey={key}",
        "tag", "-s", "v2.0", "-m", "v2.0")
    check(G.verify_release(path, "v2.0", signers=signers) == "", "the release under its own name passes")
    git(path, "update-ref", "refs/tags/v99.0", git(path, "rev-parse", "refs/tags/v2.0"))
    check("another name" in G.verify_release(path, "v99.0", signers=signers), "the same signed tag offered as v99.0 is refused")
else:
    print("SKIP  no ssh-keygen")


# ---------- undoing an update ----------
def by_gitupdate(path, old, new):
    G.begin_probation(path, old, new)
    return G.rollback(path, "test")


def by_rescue(path, old, new):
    G.begin_probation(path, old, new)
    return rx_rescue.roll_back(path, "test")


def by_service(path, old, new):
    G.begin_probation(path, old, new)
    return service.main(["rollback.py", path])


for name, undo in (("gitupdate", by_gitupdate), ("rx_rescue", by_rescue), ("service", by_service)):
    path, old, new = repo("keep-" + name)
    write(os.path.join(path, "mine.py"), "my change\n")
    undo(path, old, new)
    check(git(path, "rev-parse", "HEAD") == old and read(os.path.join(path, "code.py")) == "old\n", f"{name}: back on the previous version")
    check(read(os.path.join(path, "mine.py")) == "my change\n", f"{name}: the user's change in an untouched file survives")
    path, old, new = repo("hard-" + name)
    write(os.path.join(path, "code.py"), "edited after the update\n")
    undo(path, old, new)
    check(git(path, "rev-parse", "HEAD") == old and read(os.path.join(path, "code.py")) == "old\n",
          f"{name}: a changed file of the update itself does not stop the rollback")
sys.exit(1 if fails else 0)
