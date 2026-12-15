"""Sender: a weak hand-set HMAC key is reported at startup, a generated one is not.
    python3 tests/test_key_strength_tx.py sender"""
import contextlib, io, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
from chk import check, fails
import proto
import sender_config

for key, weak in (("1234", True), (proto.generate_key(), False)):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        sender_config.init(["127.0.0.1", "--key=" + key])      # "=": a generated key may start with "-"
    check(("WARNING: the HMAC key" in out.getvalue()) == weak and key.encode() == sender_config.C.KEY,
          f"key {key!r}: {'a warning' if weak else 'no warning'} at startup, the key still used")
sys.exit(1 if fails else 0)
