"""Pad identity and device text: the ident packet's id is a MAC, a short phys path or "h" + a hash - never "@" or other
characters - on both sides, and device names / keys reach the sender's log without control characters.

uniq comes from the device (a USB pad can report any serial number) and the receiver builds game profile keys as
"<pad>@<game.exe>": an id with "@" made a pad profile look like another pad's game profile (security audit of 2026-12-04,
open low of batch 2 / 3).
    python3 tests/test_pad_ident_safe.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
from proto import IDENT_LEN, T_IDENT, pad_ident, printable

# ---------- proto.pad_ident: what both sides use ----------
check(pad_ident("AA:BB:CC:DD:EE:01") == "aa:bb:cc:dd:ee:01", "a MAC stays itself (lower case)")
check(pad_ident("usb-1/input0") == "usb-1/input0", "a short phys path stays itself")
long_phys = "usb-0000:00:14.0-1/input0"
check(pad_ident(long_phys) == pad_ident(long_phys) and pad_ident(long_phys).startswith("h") and len(pad_ident(long_phys)) == 9,
      "a long key: a stable short hash")
for bad in ("aa@game.exe", "pad\nfake line", "a b", "\x1b[31mred", "żółw", "@", "-x", "." * 3):
    got = pad_ident(bad)
    check(got.startswith("h") and len(got) == 9 and "@" not in got, f"{bad!r} -> {got} (a hash, nothing of it passes)")
check(all(len(pad_ident(k)) <= IDENT_LEN for k in ("x" * 17, "x" * 18, "aa:bb:cc:dd:ee:ff:00")), "always at most IDENT_LEN")

# ---------- printable: device text in log lines ----------
check(printable("Wireless Controller") == "Wireless Controller", "ordinary names unchanged")
check(printable("pad\n== Controller 1 (fake)\x1b[2J") == "pad?== Controller 1 (fake)?[2J", "newlines and escapes become ?")
check(printable("x" * 200) == "x" * 80 + "…", "cut to LOG_TEXT_MAX")

# ---------- the receiver: the ident packet ----------
feed(T_IDENT, 0, b"aa:bb:cc:dd:ee:01")
check(S.pad_id[0] == "aa:bb:cc:dd:ee:01", "a MAC from the sender is taken as it is")
feed(T_IDENT, 0, b"aa:bb@x.exe")
check("@" not in S.pad_id[0] and S.pad_id[0].startswith("h"), f"an id with '@' becomes a hash: {S.pad_id[0]}")
check(S.profile_label(S.profile_key(0)) == "default", "its pad profile is a pad profile, not some game's")
feed(T_IDENT, 1, "abÿ\n".encode("latin-1"))
check(S.pad_id[1].startswith("h") and S.pad_id[1].isprintable(), f"bytes outside ASCII / control characters: a hash ({S.pad_id[1]})")

# ---------- the sender: the ident it sends and its log lines ----------
sys.path.insert(1, os.path.join(os.path.dirname(__file__), "..", "sender"))
import io, contextlib
import sender_config; sender_config.init(["127.0.0.1"])
import sender_net as net, sender_supervisor as sup
from sender_ctrl import Ctrl
sent = []
net.emit = lambda t, i, *v: sent.append((t, v))
c = Ctrl(0, "bad@key\nwith a line", None, None, None)
c.send_ident()
ident = next(v[0] for t, v in sent if t == T_IDENT).rstrip(b"\0").decode()
check(ident == pad_ident("bad@key\nwith a line") and "@" not in ident, f"the sender sends the safe id: {ident}")
out = io.StringIO()


class _Dev:
    name, path = "Pad\x1b[2J\nfake", "/dev/input/event9"


c.pad_dev = _Dev()
with contextlib.redirect_stdout(out):
    sup._announce(c)
check("\x1b" not in out.getvalue() and "\nfake" not in out.getvalue() and "key?with" in out.getvalue(),
      f"the connect log: no escapes or extra lines from device text ({out.getvalue()!r})")

if fails:
    sys.exit(1)
print("PAD IDENT OK")
