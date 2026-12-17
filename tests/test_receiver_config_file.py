"""Receiver: the config file and the log file at startup (rx_config.init).
  - log rotation with the file held by another process (Windows: the old receiver after a restart) keeps file logging on
  - receiver.toml next to the receiver loads without --config; --config "" means no file
    python3 tests/test_receiver_config_file.py receiver"""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_config
from chk import check, fails

log = os.path.join(TMP, "rx.log")
with open(log, "w") as f:
    f.write("x" * 1_100_000)
log_cfg = os.path.join(TMP, "log.json")
with open(log_cfg, "w") as f:
    json.dump({"log_file": log}, f)
def busy(*a):
    raise PermissionError(32, "file in use by another process")
real_replace, real_stdout, real_stderr = os.replace, sys.stdout, sys.stderr
os.replace = busy
try:
    handle = rx_config.init(["--config", log_cfg]).log_handle
    redirected = sys.stdout is handle and sys.stderr is handle
finally:
    os.replace = real_replace
    sys.stdout, sys.stderr = real_stdout, real_stderr
check(handle is not None and handle.name == log, "a failed log rotation does not turn file logging off")
check(redirected, "everything the receiver prints, tracebacks included, goes to the log")
if handle is not None:
    os.replace = busy
    try:
        handle.write("still logging\n")
    finally:
        os.replace = real_replace
    handle.close()
check(open(log).read().endswith("still logging\n") and not os.path.exists(log + ".1"),
      "the rotation failed (file in use): the line goes to the same file")

# a log already over the limit (1 MB) moves to .1 on the first line after the start
handle = rx_config.RotatingLog(log)
handle.write("after the start\n")
handle.close()
check(open(log).read() == "after the start\n" and os.path.getsize(log + ".1") > 1_000_000, "a log over 1 MB from earlier runs is rotated")

# a log file that cannot be opened: the receiver starts without one
nodir = os.path.join(TMP, "nodir.json")
with open(nodir, "w") as f:
    json.dump({"log_file": os.path.join(TMP, "no-such-folder", "rx.log")}, f)
check(rx_config.init(["--config", nodir]).log_handle is None and sys.stdout is real_stdout, "an unusable log_file: no log, the start goes on")

# rotation while running: past the limit the file moves to .1 and a fresh one starts
small = os.path.join(TMP, "small.log")
r = rx_config.RotatingLog(small, limit=100)
for k in range(30):
    r.write(f"line {k}\n")
r.close()
kept = (open(small + ".1").read() + open(small).read()).splitlines()
check(os.path.getsize(small) <= 100 + 8 and 100 <= os.path.getsize(small + ".1") <= 100 + 8,
      "the log rotates by size while the receiver runs (not only at startup)")
check(len(kept) > 100 // 8 and kept == [f"line {k}" for k in range(30 - len(kept), 30)], f"the last lines are all there, none lost between the files: {kept}")

# no console (pythonw: the autostart) and no log_file: receiver.log anyway, so a crash loop leaves a trace
nolog = os.path.join(TMP, "nolog.json")
with open(nolog, "w") as f:
    json.dump({}, f)
real_argv0 = sys.argv[0]
sys.stdout, sys.argv[0] = None, os.path.join(TMP, "receiver_controller.py")      # the log goes next to the entry script
try:
    handle = rx_config.init(["--config", nolog]).log_handle
finally:
    sys.stdout, sys.stderr, sys.argv[0] = real_stdout, real_stderr, real_argv0
check(handle is not None and handle.name == os.path.join(TMP, rx_config.WINDOWLESS_LOG), "pythonw without log_file: receiver.log")
if handle is not None:
    handle.close()

cfg_dir = os.path.join(TMP, "rxdir")
os.makedirs(cfg_dir, exist_ok=True)
with open(os.path.join(cfg_dir, "receiver.toml"), "w") as f:
    f.write("pads = 3\n")
real_here = rx_config.HERE
rx_config.HERE = cfg_dir
try:
    check(rx_config.init([]).NUM_PADS == 3, "receiver.toml next to the receiver loaded without --config")
    check(rx_config.init(["--config", ""]).NUM_PADS == 4, '--config "" skips receiver.toml')
    rx_config.HERE = TMP
    check(rx_config.default_config() is None and rx_config.init([]).NUM_PADS == 4, "no receiver.toml - default values")
finally:
    rx_config.HERE = real_here
    rx_config.init(["--pads", "2", "--remap-file", C.REMAP_PATH])     # the test configuration back

sys.exit(1 if fails else 0)
