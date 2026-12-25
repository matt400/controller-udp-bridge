"""Sender: installing the systemd service with install-service.sh and blocking a second instance."""
import os, subprocess, sys, tempfile
TX = os.path.abspath(sys.argv[1])
sys.path.insert(0, TX)
sys.path.insert(1, TX + "/../common")
from chk import ok
SCRIPT = os.path.join(TX, "install-service.sh")


def run(root, *args):
    """Install from the real checkout; it may sit in a user's folder (CI), so these runs accept that explicitly."""
    env = dict(os.environ, ROOT=root)
    flags = [] if args[:1] == ("--remove",) else ["--allow-insecure"]
    return subprocess.run(["sh", SCRIPT, *flags, *args], env=env, capture_output=True, text=True)


def systemd_argv(unit):
    """ExecStart by systemd rules: words in "..." with \\ and \\", %% -> %, $$ -> $."""
    line = next(l for l in unit.splitlines() if l.startswith("ExecStart="))[len("ExecStart="):]
    words, cur, i, quoted, has = [], "", 0, False, False
    while i < len(line):
        ch = line[i]
        if quoted:
            if ch == "\\":
                i += 1; cur += line[i]
            elif ch == '"':
                quoted = False
            else:
                cur += ch
        elif ch == '"':
            quoted = has = True
        elif ch == " ":
            if cur or has:
                words.append(cur)
            cur, has = "", False
        else:
            cur += ch; has = True
        i += 1
    if cur or has:
        words.append(cur)
    return [w.replace("%%", "%").replace("$$", "$") for w in words]


NASTY = ["192.168.1.4", "--key", "my \"sekret\" $HOME %h 'q' \\x & | ;`id`"]

# ---------- systemd ----------
root = tempfile.mkdtemp()
r = run(root, "192.168.1.4")
assert r.returncode == 0, r.stderr
unit = open(os.path.join(root, "etc/systemd/system/dualsense-sender.service")).read()
assert f'ExecStart=/usr/bin/python3 -E -s -u {TX}/sender_controller.py "192.168.1.4"' in unit and f"WorkingDirectory={TX}" in unit
assert "@DIR@" not in unit and "@ARGS@" not in unit and "Restart=always" in unit
assert systemd_argv(unit) == ["/usr/bin/python3", "-E", "-s", "-u", f"{TX}/sender_controller.py", "192.168.1.4"], systemd_argv(unit)
live = open(SCRIPT).read().split("systemctl daemon-reload")[-1]
assert 0 < live.find('systemctl reset-failed "$NAME"') < live.find("systemctl enable --now"), "a service stopped by its start limit can be started again"
ok("systemd: unit with the directory and arguments, restart on failure")
REPO = os.path.dirname(TX)
assert "EnvironmentFile=-/etc/dualsense-sender.env" in unit and f"ReadWritePaths={REPO}" in unit and "@REPO@" not in unit
assert "NoNewPrivileges=yes" in unit and "ProtectSystem=strict" in unit and not os.path.exists(os.path.join(root, "etc/dualsense-sender.env"))
caps = next(l for l in unit.splitlines() if l.startswith("CapabilityBoundingSet=")).split("=", 1)[1].split()
assert "CAP_SYS_ADMIN" not in caps and {"CAP_NET_RAW", "CAP_SYS_NICE", "CAP_SETUID"} <= set(caps), caps
assert "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK AF_BLUETOOTH" in unit and "RestrictNamespaces=yes" in unit
assert "\nRestrictRealtime" not in unit and "\nProtectKernelTunables" not in unit and "\nPrivateDevices" not in unit
ok("systemd: restrictions (NoNewPrivileges, ProtectSystem=strict, writes only in the repository, a capability set without "
   "CAP_SYS_ADMIN, address families), no key - no file")
assert "OnFailure=dualsense-sender-rollback.service" in unit and "StartLimitIntervalSec=60" in unit and "StartLimitBurst=5" in unit
rb_unit_path = os.path.join(root, "etc/systemd/system/dualsense-sender-rollback.service")
rb_unit = open(rb_unit_path).read()
rb_py = os.path.join(root, "usr/local/lib/dualsense-sender/rollback.py")
assert f"ExecStart=/usr/bin/python3 -E -s /usr/local/lib/dualsense-sender/rollback.py {REPO} --restart" in rb_unit, rb_unit
assert f"ReadWritePaths={REPO}" in rb_unit and "@REPO@" not in rb_unit and "Type=oneshot" in rb_unit and "NoNewPrivileges=yes" in rb_unit
assert open(rb_py).read() == open(os.path.join(TX, "service", "rollback.py")).read() and oct(os.stat(rb_py).st_mode & 0o777) == "0o644"
ok("systemd: a failure runs the rollback unit (OnFailure, a start limit); the rollback script is a copy outside the repository")


def env_value(path):
    """PADKEY="..." by systemd EnvironmentFile rules: \\ and \" inside quotes."""
    line = open(path).read().rstrip("\n")
    assert line.startswith('PADKEY="') and line.endswith('"'), line
    body, out, i = line[len('PADKEY="'):-1], "", 0
    while i < len(body):
        if body[i] == "\\":
            i += 1
        out += body[i]; i += 1
    return out


root = tempfile.mkdtemp()
r = run(root, *NASTY)
assert r.returncode == 0, r.stderr
unit = open(os.path.join(root, "etc/systemd/system/dualsense-sender.service")).read()
envf = os.path.join(root, "etc/dualsense-sender.env")
assert systemd_argv(unit) == ["/usr/bin/python3", "-E", "-s", "-u", f"{TX}/sender_controller.py", "192.168.1.4"], systemd_argv(unit)
assert NASTY[2] not in unit and "--key" not in systemd_argv(unit), "the key not in ExecStart (ps / /proc/PID/cmdline is visible to everyone)"
assert env_value(envf) == NASTY[2] and oct(os.stat(envf).st_mode & 0o777) == "0o600", "key in an 0600 file"
assert f"WorkingDirectory={TX}" in unit
assert oct(os.stat(os.path.join(root, "etc/systemd/system/dualsense-sender.service")).st_mode & 0o777) == "0o600"
assert "Disable any previous sender autostart" in r.stdout and "journalctl -u dualsense-sender" in r.stdout
r = run(root, "192.168.1.4", "--key=abc", "--stats")
unit = open(os.path.join(root, "etc/systemd/system/dualsense-sender.service")).read()
assert r.returncode == 0 and env_value(envf) == "abc" and systemd_argv(unit)[5:] == ["192.168.1.4", "--stats"], r.stderr
r = run(root, "192.168.1.4")
assert r.returncode == 0 and not os.path.exists(envf), "install without a key removes the old key file"
run(root, "192.168.1.4", "--key", "x")
r = run(root, "--remove")
assert r.returncode == 0 and not os.listdir(os.path.join(root, "etc/systemd/system")) and not os.path.exists(envf), r.stderr
assert not os.path.exists(os.path.join(root, "usr/local/lib/dualsense-sender")), "removal takes the rollback script along"
assert run(tempfile.mkdtemp(), "192.168.1.4", "--key").returncode == 1, "--key without a value"
ok("systemd: a key with a space, quote, $, %, ', \\, &, |, ; and ` in an 0600 environment file (not in ExecStart), "
   "--key=X, removal")
r = run(tempfile.mkdtemp(), "192.168.1.4", "--key", "a\nb")
assert r.returncode == 1 and "with a newline" in r.stderr, r.stderr
ok("an argument with a newline: a clear error instead of a broken service file")

# ---------- --own-root needs a safe folder chain ----------
import shutil


def copy_sender(base):
    """A copy of the installer and the unit template in base/repo/sender (the folder chain is what the check looks at)."""
    sender = os.path.join(base, "repo", "sender")
    os.makedirs(sender)
    shutil.copy(SCRIPT, sender)
    shutil.copytree(os.path.join(TX, "service"), os.path.join(sender, "service"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    return os.path.join(sender, "install-service.sh")


def run_copy(script, root, *args, **env):
    return subprocess.run(["sh", script, *args], env=dict(os.environ, ROOT=root, **env), capture_output=True, text=True)


base = tempfile.mkdtemp()
os.chmod(base, 0o777)                     # a folder above the repository that anybody can write to (like /home/USER for its user)
script = copy_sender(base)
root = tempfile.mkdtemp()
r = run_copy(script, root, "--own-root", "192.168.1.4", SAFE_UID=str(os.getuid()))
assert r.returncode == 1 and base in r.stderr and "/opt" in r.stderr, r.stderr
assert not os.path.exists(os.path.join(root, "etc/systemd/system/dualsense-sender.service")), "nothing installed"
r = run_copy(script, root, "192.168.1.4", SAFE_UID=str(os.getuid()))
assert r.returncode == 1 and "Refusing" in r.stderr and base in r.stderr and "/opt" in r.stderr, r.stderr
assert not os.path.exists(os.path.join(root, "etc/systemd/system/dualsense-sender.service")), "nothing installed"
r = run_copy(script, root, "--allow-insecure", "192.168.1.4", SAFE_UID=str(os.getuid()))
assert r.returncode == 0 and "WARNING" in r.stderr and base in r.stderr, r.stderr
ok("a repository under a folder others can write to: --own-root and a plain install refuse it (it could be swapped); "
   "--allow-insecure installs with a warning")



def chain_safe(path, uid):
    """The same rule as the script: every folder above path is root's or uid's and not writable by the group / others."""
    d = os.path.dirname(path)
    while True:
        st = os.stat(d)
        if st.st_uid not in (0, uid) or st.st_mode & 0o022:
            return False
        if d == "/":
            return True
        d = os.path.dirname(d)


base = tempfile.mkdtemp()                 # 0700, but /tmp above it is world-writable (sticky): still refused
script = copy_sender(base)
r = run_copy(script, tempfile.mkdtemp(), "--own-root", "192.168.1.4", SAFE_UID=str(os.getuid()))
assert (r.returncode == 0) == chain_safe(os.path.join(os.path.realpath(base), "repo"), os.getuid()), r.stderr
r = run_copy(SCRIPT, tempfile.mkdtemp(), "--own-root", "192.168.1.4", SAFE_UID=str(os.getuid()))
assert (r.returncode == 0) == chain_safe(os.path.realpath(REPO), os.getuid()), r.stderr
ok("--own-root follows the folder chain up to / (the script and the same rule in Python agree)")

base = tempfile.mkdtemp()
script = copy_sender(base)
victim = os.path.join(base, "victim")
open(victim, "w").close()
os.chmod(victim, 0o644)
os.symlink(victim, os.path.join(base, "repo", "sender", "sender.toml"))
run_copy(script, tempfile.mkdtemp(), "--allow-insecure", "192.168.1.4")
assert os.stat(victim).st_mode & 0o777 == 0o644, "chmod went through the symbolic link"
ok("sender.toml as a symbolic link: its target keeps its mode")

# ---------- --user ----------
USER_FILES = ("etc/systemd/system/dualsense-sender.service.d/10-user.conf", "etc/udev/rules.d/99-dualsense-sender.rules",
              "etc/dbus-1/system.d/dualsense-sender.conf")
root = tempfile.mkdtemp()
r = run(root, "--user", "192.168.1.4")
assert r.returncode == 0 and "runs as the user dualsense" in r.stdout, r.stderr
dropin, rules, dbus = (open(os.path.join(root, f)).read() for f in USER_FILES)
assert "User=dualsense" in dropin and "\nCapabilityBoundingSet=\n" in dropin, "the root set is cleared first"
for line in ("CapabilityBoundingSet=CAP_", "AmbientCapabilities=CAP_"):
    caps = next(l for l in dropin.splitlines() if l.startswith(line)).split("=", 1)[1].split()
    assert caps == ["CAP_NET_RAW", "CAP_NET_ADMIN", "CAP_SYS_NICE"], caps
assert 'GROUP="input"' not in rules and "cpu_dma_latency" in rules and 'KERNELS=="*:045E:*"' not in rules
import xml.dom.minidom
policy = xml.dom.minidom.parseString(dbus).getElementsByTagName("policy")[0]
assert policy.getAttribute("user") == "dualsense"
ok("--user: a drop-in with the service user and three capabilities, udev rules, a D-Bus policy for BlueZ")
override = os.path.join(root, "etc/systemd/system/dualsense-sender.service.d/override.conf")
open(override, "w").close()
r = run(root, "192.168.1.4")
assert r.returncode == 0 and not any(os.path.exists(os.path.join(root, f)) for f in USER_FILES) and os.path.exists(override), r.stderr
os.remove(override)
run(root, "--user", "192.168.1.4")
r = run(root, "--remove")
assert r.returncode == 0 and not any(os.path.exists(os.path.join(root, f)) for f in USER_FILES), r.stderr
ok("back to root, or --remove: the user-mode files go, your own overrides stay")
r = run(tempfile.mkdtemp(), "--user", "--own-root", "192.168.1.4")
assert r.returncode == 1 and "exclude each other" in r.stderr, r.stderr
r = run_copy(copy_sender(tempfile.mkdtemp()), tempfile.mkdtemp(), "--user", "192.168.1.4")
assert r.returncode == 1 and "Refusing to install" in r.stderr, "a folder others can change is refused with --user too"
ok("--user: not together with --own-root, and only in a folder chain only root can change")

# ---------- no sender.toml and no arguments ----------
if not os.path.exists(os.path.join(TX, "sender.toml")):
    r = run(tempfile.mkdtemp())
    assert r.returncode == 1 and "sender.toml" in r.stderr, r.stderr
    ok("no sender.toml and no arguments: a clear error")

# ---------- a single instance ----------
import sender_controller as M
name = b"\0dualsense-bridge-test-" + str(os.getpid()).encode()
assert M.single_instance(name) is True
first = M._lock
assert M.single_instance(name) is False, "a second instance does not start"
first.close()
assert M.single_instance(name) is True, "after the first one ends - a start is possible"
ok("blocking a second sender instance (service + old autostart)")
print("SERVICE OK")
