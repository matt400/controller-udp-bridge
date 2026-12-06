"""Receiver: update.bat starts Python isolated from the user's environment and profile.

update.bat run as administrator (the only way to update a secured folder without the window) used to start
`python receiver\\rx_update.py` without -E -s, so a module in the user's PYTHONPATH (HKCU\\Environment) shadowed the
standard library and .pth files from %APPDATA%\\Python ran - any user program's code as administrator. Below the same
command line is run on Linux with a planted threading.py in PYTHONPATH: with the flags from update.bat it never loads.
    python3 tests/test_update_bat_isolated.py receiver"""
import os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

with open(os.path.join(ROOT, "update.bat"), "rb") as f:
    bat = f.read().decode("ascii")
runs = [ln.strip() for ln in bat.splitlines() if re.match(r"\s*python(\.exe)?\s", ln, re.I)]
check(len(runs) == 1, f"update.bat starts Python once ({runs})")
args = runs[0].split()
check(args[1:3] == ["-E", "-s"], f"update.bat: python -E -s before the script ({runs[0]})")
check(args[-1].replace("\\", "/") == "receiver/rx_update.py", f"update.bat runs rx_update.py ({runs[0]})")
check("\n" not in bat.replace("\r\n", ""), "update.bat keeps CRLF line ends")

with tempfile.TemporaryDirectory() as tmp:
    marker = os.path.join(tmp, "pwned")
    with open(os.path.join(tmp, "threading.py"), "w") as f:
        f.write(f"open({marker!r}, 'w').write('x')\nraise SystemExit(0)\n")
    env = {**os.environ, "PYTHONPATH": tmp}
    probe = ["-c", "import threading"]
    subprocess.run([sys.executable, *probe], env=env, check=False)
    check(os.path.exists(marker), "without the flags a planted threading.py in PYTHONPATH runs (the attack)")
    os.remove(marker)
    subprocess.run([sys.executable, *args[1:3], *probe], env=env, check=False)
    check(not os.path.exists(marker), "with update.bat's flags it does not")

sys.exit(1 if fails else 0)
