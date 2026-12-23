"""Sender: values of the wrong kind in its files. A "mode" that is a list or an object in bt.json falls back to the default
instead of stopping the Bluetooth loop; a host of spaces is a missing host, not 0.0.0.0.
    python3 tests/test_odd_file_values_tx.py sender"""
import json, tempfile
import os, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails, raises
import sender_config
import sender_btadapter as A

path = os.path.join(tempfile.mkdtemp(), "bt.json")
default = (A.BTA_PICK, "x")
for mode in ([], {}, ["auto"], None, 3, True, "nope"):
    with open(path, "w") as f:
        json.dump({"mode": mode}, f)
    try:
        got = A.load_mode(path, default)
    except TypeError as e:
        got = e
    check(got == default, f"mode {mode!r}: the default ({got!r})")
name = next(n for n in A.MODES if A.MODES[n] != A.BTA_PICK)
with open(path, "w") as f:
    json.dump({"mode": name}, f)
check(A.load_mode(path, default)[0] == A.MODES[name], "a valid mode is read")
raises(SystemExit, lambda: sender_config.init(["  "]), "a host of spaces: refused")
sys.exit(1 if fails else 0)
