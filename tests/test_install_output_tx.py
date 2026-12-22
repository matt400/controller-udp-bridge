"""Sender: install-service.sh prints the command line it installed without the key (it would stay in the terminal's scrollback
and in logs), and max_pads above the receiver's slot count is limited with a warning.
    python3 tests/test_install_output_tx.py sender"""
import contextlib, io, os, re, sys, tempfile
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
import cfgspec
import sender_config
from sender_config import C

with open(os.path.join(sys.argv[1], "install-service.sh"), encoding="utf-8") as f:
    script = f.read()
printed = [line for line in script.splitlines() if re.match(r"\s*(echo|printf)\b", line) and re.search(r"\$[*@]|\$\{[*@]", line.split("  #")[0])]
check(not printed, f"no output line prints the raw arguments, which hold --key: {printed}")

limit = int(cfgspec.SPECS[cfgspec.BY_KEY["max_pads"]].hi)


def start(pads):
    """Start the configuration with this max_pads; returns the text it printed."""
    path = os.path.join(tempfile.mkdtemp(), "sender.toml")
    with open(path, "w") as f:
        f.write(f'host = "127.0.0.1"\nmax_pads = {pads}\n')
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        sender_config.init(["--config", path])
    return log.getvalue()


log = start(limit + 4)
check(limit == C.MAX_PADS and "WARNING: max_pads" in log, f"more pads than the receiver has slots: {C.MAX_PADS}, with a warning")
log = start(limit)
check(limit == C.MAX_PADS and "max_pads =" not in log, "the limit itself is allowed")
sys.exit(1 if fails else 0)
