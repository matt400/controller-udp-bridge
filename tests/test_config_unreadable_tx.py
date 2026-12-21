"""Sender: a sender.toml that cannot be read ends the start with one message naming the file, not a traceback (nor in the migration)."""
import os, sys, tempfile
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config
from chk import check, fails, raises

path = os.path.join(tempfile.mkdtemp(), "sender.toml")
for body, what in ((b'key = "abc\n', "a syntax error"), (b'host = "\xb1"\n', "not UTF-8")):
    with open(path, "wb") as f:
        f.write(body)
    e = raises(SystemExit, lambda: sender_config.init(["127.0.0.1", "--config", path]), f"{what}: the start ends")
    check(e is not None and path in str(e), "the message names the file")
sys.exit(1 if fails else 0)
