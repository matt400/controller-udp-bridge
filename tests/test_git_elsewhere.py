"""Receiver as administrator with Git for Windows outside C:\\Program Files (e.g. E:\\Program Files): the install the registry
names is used only when neither git.exe nor any folder above it can be changed by an ordinary user; otherwise the update
names the folder that blocks it instead of "git not found"."""
import os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_security
import rx_update
import rx_winapi
from chk import check, fails

TMP = tempfile.mkdtemp()
install = os.path.join(TMP, "Program Files", "Git")
git_exe = os.path.join(install, "cmd", "git.exe")
os.makedirs(os.path.dirname(git_exe))
open(git_exe, "w").close()
ROOT = os.path.abspath(os.sep)

exposed: dict[str, bool | None] = {}            # path -> code_exposed answer (default: only administrators can change it)
root_rights = {"mask": 0x4, "owned": True}      # every drive root lets users create folders (FILE_ADD_SUBDIRECTORY)
fake_w = types.SimpleNamespace(
    is_admin=lambda: True, started_safely=lambda: True, admin_owned=lambda p: root_rights["owned"] if p == ROOT else True,
    code_exposed=lambda p: exposed.get(p, False), low_priv_rights=lambda p: root_rights["mask"],
    ROOT_SWAP_RIGHTS=rx_winapi.ROOT_SWAP_RIGHTS)
real = (rx_security._winapi, rx_security._registry_install_path, rx_security.gitupdate.find_git)
rx_security._winapi = lambda: fake_w
rx_security.gitupdate.find_git = lambda trusted_only=False: None      # nothing in C:\Program Files
rx_security._registry_install_path = lambda: install

# ---------- the chain from git.exe up to the drive root ----------
check(rx_security.exposed_link(git_exe) is None, "git.exe and every folder above it admin-only, root only lets users add folders: safe")
pf = os.path.dirname(install)
exposed[pf] = True
check(rx_security.exposed_link(git_exe) == pf, "a user-writable folder above the install (could be renamed and replaced): reported")
exposed[pf] = None
check(rx_security.exposed_link(git_exe) == pf, "an unknown answer counts as exposed (this decides what runs as administrator)")
exposed.clear()
exposed[git_exe] = True
check(rx_security.exposed_link(git_exe) == git_exe, "git.exe itself writable: reported")
exposed.clear()
for mask, why in ((0x40, "delete a child"), (0x40000, "rewrite permissions"), (0x80000, "take ownership"),
                  (0x10000000, "generic all")):
    root_rights["mask"] = 0x4 | mask
    check(rx_security.exposed_link(git_exe) == ROOT, f"drive root that lets users {why}: reported")
root_rights["mask"] = None
check(rx_security.exposed_link(git_exe) == ROOT, "drive root with unreadable permissions: reported")
root_rights.update(mask=0x4, owned=False)
check(rx_security.exposed_link(git_exe) == ROOT, "drive root owned by a user: reported")
root_rights["owned"] = True

# ---------- which git an elevated receiver runs ----------
check(rx_security.trusted_git() == (git_exe, ""), "no git in C:\\Program Files: the registered install, when safe")
exposed[install] = True
check(rx_security.trusted_git() == (None, install), "registered install writable by users: refused, the folder is named")
check("git" in {i.code for i in rx_security.issues()}, "the blocked install shows up in Settings -> Security")
exposed.clear()
check("git" not in {i.code for i in rx_security.issues()}, "a safe install: no Security problem")
rx_security.gitupdate.find_git = lambda trusted_only=False: r"C:\Program Files\Git\cmd\git.exe" if trusted_only else None
exposed[install] = True
check(rx_security.trusted_git() == (r"C:\Program Files\Git\cmd\git.exe", ""), "C:\\Program Files first: the registry is not even read")
rx_security.gitupdate.find_git = lambda trusted_only=False: None
rx_security._registry_install_path = lambda: None
check(rx_security.trusted_git() == (None, ""), "no registered install: plain 'not found'")
rx_security._registry_install_path = lambda: os.path.join(TMP, "gone")
check(rx_security.trusted_git() == (None, ""), "the registry names a folder without git.exe: plain 'not found'")
rx_security._registry_install_path = lambda: install

# ---------- the update button ----------
repo = os.path.join(TMP, "repo")
os.makedirs(os.path.join(repo, ".git"))
calls = []
real_git, real_find = rx_update.gitupdate.git, rx_update._find_git
rx_update.gitupdate.git = lambda *a, **k: calls.append(a)
rx_update._find_git = lambda: (None, install)
r = rx_update.update(root=repo, pip=False)
check(not r.ok and install in r.text and "Program Files" in r.text and not calls,
      f"blocked install: the update names the folder and runs no git ({r.text!r})")
check(rx_update.check_available(root=repo) is None and not calls, "blocked install: no background fetch")
rx_update._find_git = lambda: (None, "")
r = rx_update.update(root=repo, pip=False)
check(not r.ok and "Git for Windows" in r.text and install not in r.text, "nothing installed: the old 'not found' text")
# the version shown in the window and the rollback at the start: the same git, never one gitupdate would take from PATH
rx_update.gitupdate.begin_probation(repo, "a" * 40, "b" * 40)
rx_update.gitupdate.git = lambda *a, **k: calls.append(k.get("git_exe")) or types.SimpleNamespace(returncode=1, stdout="", stderr="no")
def ran():
    calls.clear()
    rx_update._version = None
    rx_update.version()
    rx_update._roll_back(repo, "test")
    return list(calls)
check(ran() == [], f"no git this process may run: neither the version nor the rollback runs one ({calls})")
rx_update._find_git = lambda: (git_exe, "")
check(ran() == [git_exe, git_exe], f"the trusted git by its full path ({calls})")
rx_update._version = None
rx_update.gitupdate.git, rx_update._find_git = real_git, real_find

rx_security._winapi, rx_security._registry_install_path, rx_security.gitupdate.find_git = real
check(rx_security.exposed_link(git_exe) is None and rx_security.registered_git() is None, "outside Windows: nothing to check, no registry")
check(rx_winapi.low_priv_rights(TMP) is None and rx_winapi.user_writable(TMP) is None, "DACL helpers outside Windows: unknown")
sys.exit(1 if fails else 0)
