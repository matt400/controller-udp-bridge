"""Receiver as administrator: the definition of a scheduled task is not left in the user's %TEMP%, where an ordinary program
could swap it before schtasks reads it; a bad-version mark that cannot be written does not stop the pads; the takeover by the
driver's mouse is one step for a button pressed at the same moment.
    python3 tests/test_elevated_task_file.py receiver"""
import os, subprocess, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_autostart as A, rx_hidmouse as HM, rx_hm_update as U
from chk import check, fails

# ---------- where the XML goes ----------
A.HERE = os.path.join(TMP, "receiver")
os.makedirs(A.HERE)
seen = []


def schtasks(*args):
    path = args[args.index("/xml") + 1]
    seen.append((os.path.dirname(path), os.path.exists(path)))
    return subprocess.CompletedProcess(args, 0, "", "")


A._schtasks = schtasks
real_admin = W.is_admin
for admin, folder in ((True, A.HERE), (False, tempfile.gettempdir())):
    W.is_admin = lambda admin=admin: admin
    ok, _err = A._create_xml("<Task/>")
    check(ok and seen[-1] == (folder, True), f"admin={admin}: the XML is in {seen[-1][0]}")
check(os.listdir(A.HERE) == [], "the file is removed afterwards")
W.is_admin = lambda: True
A.HERE = os.path.join(TMP, "no-such-folder")
check(A._create_xml("<Task/>")[0] is False, "a folder that cannot be written: an error text, no exception")
W.is_admin = real_admin

# ---------- the bad-version mark ----------
root = os.path.join(TMP, "hm")
U.root = lambda: root
dlls = []
for tag in ("v90.0.0", "v91.0.0"):
    os.makedirs(os.path.join(root, tag))
    dlls.append(os.path.join(root, tag, U.DLL))
    with open(dlls[-1], "wb") as f:
        f.write(b"MZ")


def full_disk(*_a, **_k):
    raise OSError(28, "No space left on device")


real_write, U.write_json = U.write_json, full_disk
check(U.mark_bad(dlls[1], "boom") is None, "the mark cannot be written: reported as not marked, no exception")
U.write_json = real_write
check(U.mark_bad(dlls[1], "boom") == "v91.0.0", "with a working disk it is marked")

# ---------- the mouse takeover ----------
HM._buttons = HM.LEFT
held_during, order = [], []


class Queue:
    """The queue is emptied inside the takeover: another thread must not get the lock there."""

    def clear(self):
        t = threading.Thread(target=lambda: held_during.append(HM._lock.acquire(timeout=0.1) and (HM._lock.release() or True)))
        t.start()
        t.join()
        order.append(HM.device)


W.send_mouse = lambda flag, *_a, **_k: order.append(flag)
real_queue, HM.queue, HM.device = HM.queue, Queue(), None
device = object()
HM._take_over(device)
check(held_during == [False], "buttons are locked out until the device is in place")
check(HM.device is device and HM._buttons == 0 and HM.LUP in order, "the device is in use, the button SendInput held is released")
HM.queue, HM.device = real_queue, None
sys.exit(1 if fails else 0)
