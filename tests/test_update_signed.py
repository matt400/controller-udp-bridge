"""Updates from the stable channel (gitupdate.git_update, rx_update): only a release tag signed with a key from the
allowed-signers file is installed - an unsigned tag, a tag signed by another key, no signers at all, a moved tag or a
release behind the installed version are refused; the main channel still pulls the branch as before.
Real git repositories and SSH signatures (ssh-keygen); without ssh-keygen the test skips itself.
    python3 tests/test_update_signed.py receiver"""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
from chk import check, fails
import gitupdate as G
from proto import UPD_DONE, UPD_FAILED, UPD_NO_CHANGE

if G.ssh_keygen(None) is None or shutil.which("git") is None:      # CI (ubuntu) has both
    print("SKIP  no ssh-keygen / git")
    sys.exit(0)
# the developer's / CI's own git configuration (signing programs, commit.gpgsign) must not take part
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
KEYGEN = G.ssh_keygen(None)
tmp = tempfile.mkdtemp()


def git(cwd, *args, check_rc=True):
    r = subprocess.run(["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True)
    if check_rc and r.returncode:
        raise AssertionError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


def keypair(name):
    path = os.path.join(tmp, name)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", path], check=True)
    return path, open(path + ".pub").read().strip()


def commit(repo, text, msg):
    with open(os.path.join(repo, "x.py"), "w") as f:
        f.write(text)
    git(repo, "add", "x.py")
    git(repo, "commit", "-qm", msg)
    return git(repo, "rev-parse", "HEAD")


def tag(repo, name, key=None, force=False):
    """A release tag: annotated + SSH-signed with `key`, or unsigned."""
    extra = ["-f"] if force else []
    if key is None:
        git(repo, "tag", *extra, "-a", name, "-m", name)
    else:
        git(repo, "-c", "gpg.format=ssh", "-c", f"gpg.ssh.program={KEYGEN}", "-c", f"user.signingkey={key}",
            "tag", *extra, "-s", name, "-m", name)


good_key, good_pub = keypair("release")
bad_key, _bad_pub = keypair("someone")
signers = os.path.join(tmp, "allowed_signers")
with open(signers, "w") as f:
    f.write("# comment\n" + f'release@test namespaces="git" {good_pub}\n')
empty = os.path.join(tmp, "empty_signers")
with open(empty, "w") as f:
    f.write("# no keys yet\n\n")
check(G.has_signers(signers) and not G.has_signers(empty) and not G.has_signers(os.path.join(tmp, "none")),
      "has_signers: a key line counts, comments / blanks / a missing file do not")

origin, work = os.path.join(tmp, "origin"), os.path.join(tmp, "work")
os.makedirs(origin)
git(origin, "init", "-q", "-b", "main")
c0 = commit(origin, "a = 0\n", "start")
tag(origin, "v1.0", good_key)
git(tmp, "clone", "-q", origin, work)


def update(**kw):
    return G.git_update(work, G.CHANNEL_STABLE, signers=kw.pop("signers", signers), **kw)


r = update(signers=empty)
check(r.state == UPD_FAILED and r.error == G.NO_SIGNERS, "no key in allowed_signers: the stable channel refuses, says why")
r = update()
check(r.state == UPD_NO_CHANGE and git(work, "rev-parse", "HEAD") == c0, "the installed version is the newest release: no change")

c1 = commit(origin, "a = 1\n", "unreleased work")
r = update()
check(r.state == UPD_NO_CHANGE and git(work, "rev-parse", "HEAD") == c0, "new commits on main without a release: not installed")

tag(origin, "v1.1")                                       # unsigned
r = update()
check(r.state == UPD_FAILED and "v1.1" in r.error and git(work, "rev-parse", "HEAD") == c0, f"an unsigned release refused: {r.error}")
git(origin, "tag", "-d", "v1.1"); git(work, "tag", "-d", "v1.1")

tag(origin, "v1.2", bad_key)                              # validly signed, but by a key that is not allowed
r = update()
check(r.state == UPD_FAILED and "v1.2" in r.error and git(work, "rev-parse", "HEAD") == c0,
      f"a release signed by a key not in allowed_signers refused (gpg.minTrustLevel=fully): {r.error}")
git(origin, "tag", "-d", "v1.2"); git(work, "tag", "-d", "v1.2")

tag(origin, "v1.10", good_key)
r = update()
check(r.state == UPD_DONE and r.new_commit == c1 == git(work, "rev-parse", "HEAD") and r.old_commit == c0 and "x.py" in r.changed_files,
      "a release signed with an allowed key: fast-forward to it")
check(git(work, "symbolic-ref", "--short", "HEAD") == "main", "still on the main branch (no detached HEAD)")
check(G.latest_release(work) == "v1.10", "release order by version: v1.10 after v1.0 (not by text)")

c2 = commit(origin, "a = 2\n", "next")
tag(origin, "v1.10", good_key, force=True)                # the same release name moved to another commit
r = update()
check(r.state == UPD_FAILED and git(work, "rev-parse", "HEAD") == c1, f"a moved release tag is refused at fetch: {r.error}")

# a local commit ahead of a release (a development checkout): never moved back
work2 = os.path.join(tmp, "work2")
git(tmp, "clone", "-q", origin, work2)
git(work2, "tag", "-d", "v1.10")
git(work2, "fetch", "-q", "--tags", "origin")
commit(work2, "a = local\n", "local work")
before = git(work2, "rev-parse", "HEAD")
r = G.git_update(work2, G.CHANNEL_STABLE, signers=signers)
check(r.state in (UPD_NO_CHANGE, UPD_FAILED) and git(work2, "rev-parse", "HEAD") == before,
      f"a checkout with its own commits: no downgrade, nothing rewritten ({r.state}, {r.error})")

# the main channel: git pull as before (no signature needed)
r = G.git_update(work, G.CHANNEL_MAIN, signers=empty)
check(r.state == UPD_DONE and git(work, "rev-parse", "HEAD") == c2, "the main channel pulls the branch, unverified (explicit choice)")

# the receiver's background check offers only a verified release
sys.argv = [sys.argv[0], sys.argv[1]]
import rx_config
rx_config.C.UPDATE_CHANNEL = "stable"
import rx_update as U
U.running = lambda root=None: ""
work3 = os.path.join(tmp, "work3")
git(tmp, "clone", "-q", origin, work3)
git(work3, "reset", "-q", "--hard", c0)
G_has, G.has_signers = G.has_signers, lambda path=signers: G_has(signers)
real_verify = G.verify_release
G.verify_release = lambda root, t, git_exe=None, signers_path=signers: real_verify(root, t, git_exe, signers)
a = U._check(work3, shutil.which("git"))
check(a is not None and a.behind == 2 and a.commit == c2[:7], f"a signed release ahead: offered ({a})")
tag(origin, "v3.0")
a = U._check(work3, shutil.which("git"))
check(a is None, "the newest release unsigned: nothing offered")
rx_config.C.UPDATE_CHANNEL = "main"
a = U._check(work3, shutil.which("git"))
check(a is not None and a.behind == 2, "the main channel: the branch is offered")
G.has_signers, G.verify_release = G_has, real_verify
sys.exit(1 if fails else 0)
