"""Receiver: a receiver.toml that cannot be read ends the start with one message naming the file - in the log when there is no console;
a log file that cannot be opened is reported; acc_res = 0 does not divide by zero.
    python3 tests/test_config_unreadable.py receiver"""
import contextlib, io, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails, raises

SCRIPT = os.path.join(TMP, "receiver_controller.py")
LOG = os.path.join(TMP, rx_config.WINDOWLESS_LOG)


def start(body: bytes, name: str = "receiver.toml", console: bool = True) -> str:
    """Run rx_config.init with this file; return what it printed (or logged, without a console)."""
    path = os.path.join(TMP, name)
    with open(path, "wb") as f:
        f.write(body)
    out, saved = io.StringIO(), (sys.stdout, sys.stderr, sys.argv)
    sys.argv = [SCRIPT]
    try:
        sys.stdout = sys.stderr = out if console else None
        with contextlib.suppress(SystemExit):
            rx_config.init(["--config", path, "--remap-file", os.path.join(TMP, "remap.json")])
    finally:
        sys.stdout, sys.stderr, sys.argv = saved
        if C.log_handle is not None:
            C.log_handle.close()
            C.log_handle = None
    return out.getvalue() if console else open(LOG, encoding="utf-8").read()


for body, name, what in ((b'pads = 2\nkey = "abc\n', "receiver.toml", "a syntax error"), (b'key = "\xb1"\n', "receiver.toml", "not UTF-8"),
                         (b"[1, 2]", "receiver.json", "not an object")):
    text = start(body, name)
    check("ERROR: cannot read the configuration file" in text and name in text, f"{what}: a message with the file's name")
raises(SystemExit, lambda: rx_config.init(["--config", os.path.join(TMP, "missing.toml")]), "a missing file ends the start too")
check("cannot read the configuration file" in start(b"pads = = 2\n", console=False), "without a console the reason is in receiver.log")

text = start(b'log_file = "no-such-folder/x.log"\n')
check("cannot open the log file no-such-folder/x.log" in text, "a log file that cannot be opened is reported")
check("cannot open the log file" in start(b'log_file = "no-such-folder/x.log"\n', console=False),
      "without a console the log goes to receiver.log instead of nowhere")

check("acc_res = 0 is not usable" in start(b"acc_res = 0\n") and rx_config.DEFAULTS["acc_res"] == C.ACC_RES, "acc_res = 0: the default")
sys.exit(1 if fails else 0)
