"""Receiver: a weak hand-set HMAC key (key / --key / PADKEY) is reported - in the log at startup and in Settings -> Security.
    python3 tests/test_key_strength.py receiver"""
import contextlib, io, os, shlex, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import proto
import rx_config
import rx_security

for weak in (b"1234", b"password", b"correct horse", b"0123456789abcdef0123456789abcd", b"a" * 64, b"abababababababababababab"):
    check(proto.key_is_weak(weak), f"weak: {weak!r} (~{proto.key_bits(weak):.0f} bits)")
for strong in (proto.generate_key().encode(), b"0123456789abcdef" * 2 + b"0f", bytes.fromhex("00") + os.urandom(31),
               b"Tr0ub4dor&3-Tr0ub4dor&3-Tr0ub"):
    check(not proto.key_is_weak(strong), f"strong enough: {strong!r} (~{proto.key_bits(strong):.0f} bits)")
check(round(proto.key_bits(b"0" * 32 + b"f")) == 132 and round(proto.key_bits(b"G" * 22)) == 132,
      "hex counts 4 bits a character, URL-safe base64 6")

# a key that starts with "-" could not be passed as "--key KEY": both ways to make one give hex only
hinted = subprocess.run([sys.executable, *shlex.split(proto.KEY_HINT)[1:]], capture_output=True, text=True, check=True).stdout.strip()
for name, key in (("generate_key", proto.generate_key()), ("the command in the hint", hinted)):
    check(len(key) == 48 and set(key) <= set("0123456789abcdef"), f"{name}: 192 random bits as hex, never a leading dash")

out = io.StringIO()
with contextlib.redirect_stdout(out):
    rx_config.init(["--key", "1234"])
check("WARNING: the HMAC key" in out.getvalue() and proto.KEY_HINT in out.getvalue(), "a weak key: a warning with the hint at startup")
check(any(i.code == "weak_key" for i in rx_security.issues()), "and in Settings -> Security")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rx_config.init(["--key=" + proto.generate_key()])      # "=": one key in 64 starts with "-", which argparse would take for an option
check("WARNING: the HMAC key" not in out.getvalue() and not any(i.code == "weak_key" for i in rx_security.issues()),
      "a generated key: no warning")
C.KEY, C.KEY_FIXED = b"1234", False
check(not any(i.code == "weak_key" for i in rx_security.issues()), "only a hand-set key is judged (a paired one is 256 random bits)")
sys.exit(1 if fails else 0)
