"""Receiver: update.bat starts Python by full path, isolated from the user's environment and profile.

update.bat run as administrator (the only way to update a secured folder without the window) used to start
`python receiver\\rx_update.py` without -E -s, so a module in the user's PYTHONPATH (HKCU\\Environment) shadowed the
standard library and .pth files from %APPDATA%\\Python ran - any user program's code as administrator. It then got the flags
but still started "python" found through PATH and the current folder, which a user's folder can precede. Now it runs the
interpreter the elevated receiver recorded (rx_config.INTERPRETER_FILE, the same rx_config.interpreter() every elevated
start uses), or py.exe from the Windows folder, never a bare "python". Below the flags are also checked on Linux with a
planted threading.py in PYTHONPATH: with them it never loads.
    python3 tests/test_update_bat_isolated.py receiver"""
import os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_config
import rx_winapi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

with open(os.path.join(ROOT, "update.bat"), "rb") as f:
    bat = f.read().decode("ascii")
lines = [ln.strip() for ln in bat.splitlines() if ln.strip() and not ln.strip().lower().startswith(("rem ", "@echo"))]
bare = [ln for ln in lines if re.match(r'"?(python|pythonw|py)(\.exe)?"?(\s|$)', ln, re.I)]
check(not bare, f"update.bat never starts python / py by bare name (PATH, the current folder): {bare}")
runs = [ln for ln in lines if "rx_update.py" in ln]
check(len(runs) == 1 and runs[0].startswith('"%PY%" '), f"update.bat runs rx_update.py once, through the resolved %PY% ({runs})")
args = runs[0].split()
check(args[1:3] == list(rx_config.PY_FLAGS), f"update.bat: the receiver's PY_FLAGS before the script ({runs[0]})")
check(args[-1].replace("\\", "/") == "receiver/rx_update.py", f"update.bat runs rx_update.py ({runs[0]})")
rel = os.path.relpath(rx_config.INTERPRETER_FILE, ROOT).replace(os.sep, "\\")
check(f'set /p PY=<"{rel}"' in bat, f"update.bat reads the interpreter the receiver recorded ({rel})")
check('if defined PY if not exist "%PY%" set "PY="' in bat, "a recorded interpreter that no longer exists is not used")
check('set "PY=%SystemRoot%\\py.exe"' in bat, "without a recorded one: py.exe from the Windows folder, by full path")
check("\n" not in bat.replace("\r\n", ""), "update.bat keeps CRLF line ends")

lower = bat.lower()
check('"%systemroot%\\system32\\chcp.com" 65001' in lower and lower.index("chcp.com") < lower.index("set /p py="),
      "the UTF-8 code page before interpreter.txt is read (a Polish letter in the path), chcp by full path")

# ---------- the script run by update.bat takes the channel and the language of the settings ----------
import rx_i18n
import rx_update
with tempfile.TemporaryDirectory() as tmp:
    def options(toml=None, settings=None):
        for name, text in (("receiver.toml", toml), ("settings.json", settings)):
            path = os.path.join(tmp, name)
            if text is None:
                if os.path.exists(path):
                    os.remove(path)
            else:
                with open(path, "w") as f:
                    f.write(text)
        rx_update.load_options(tmp)
        return rx_update.channel(), rx_i18n.lang
    check(options() == ("stable", "pl"), "no files: the defaults")
    check(options('update_channel = "main"') == ("main", "pl"), "the channel of receiver.toml")
    got = options('update_channel = "main"', '{"general": {"update_channel": "stable"}, "ui": {"lang": "en"}}')
    check(got == ("stable", "en"), f"settings.json wins and gives the language ({got})")
    check(options("update_channel = [") == ("stable", "pl"), "an unreadable receiver.toml does not stop the update")
rx_i18n.set_lang("pl")

# ---------- one place decides the interpreter of every elevated start ----------
check(rx_winapi.python_cmd("x.py")[0] == rx_config.interpreter() == os.path.abspath(sys.executable),
      "restart / elevation use rx_config.interpreter()")
exe, _args = rx_config.autostart_command([])
check(exe == rx_config.interpreter(windowed=True), "the autostart task uses rx_config.interpreter(windowed=True)")
with tempfile.TemporaryDirectory() as tmp:
    rec = os.path.join(tmp, "interpreter.txt")
    check(rx_config.record_interpreter(rec), "the elevated receiver records its console interpreter")
    with open(rec, encoding="utf-8") as f:
        check(f.read().strip() == rx_config.interpreter(windowed=False), "the recorded path is rx_config.interpreter(windowed=False)")
    check(not rx_config.record_interpreter(rec), "unchanged: not written again")
    check(not rx_config.record_interpreter(os.path.join(tmp, "missing", "interpreter.txt")),
          "a folder it cannot write to: no error, nothing recorded")

# ---------- the flags keep a planted module out ----------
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
