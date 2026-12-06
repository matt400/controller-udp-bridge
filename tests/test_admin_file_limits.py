"""Files the receiver reads or writes as administrator, against files a user prepared (security audit of 2026-12-04, open
lows of batch 4): a backup copies only plain settings files (a link from a user folder would copy an administrator-only
file into the readable backups/), JSON nested too deeply is a ValueError like any broken file (not a RecursionError at
startup), the HIDMaestro state file goes through read_json_object, and an oversized entry of a release zip is refused
before anything is downloaded or written.
    python3 tests/test_admin_file_limits.py receiver"""
import json, os, sys, zipfile
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import fileio
import rx_backup as BK
import rx_hm_update as U
from chk import check, fails, raises

# ---------- read_json_object: deep nesting ----------
deep = os.path.join(TMP, "deep.json")
with open(deep, "w") as f:
    f.write("[" * 200_000 + "]" * 200_000)
raises(ValueError, lambda: fileio.read_json_object(deep), "JSON nested too deeply: ValueError, like any broken file")
with open(deep, "w") as f:
    f.write('{"a": ' + "[" * 200_000 + "]" * 200_000 + "}")
raises(ValueError, lambda: fileio.read_json_object(deep), "deep inside an object as well")

# ---------- bad_versions: the state file through read_json_object ----------
U._state_path = lambda: deep
check(U.bad_versions() == {}, "a deep state file: no bad versions, no exception")
state = os.path.join(TMP, "hm_state.json")
U._state_path = lambda: state
for content in ('["v1"]', '"x"', '{"bad": ["v1"]}', "{"):
    with open(state, "w") as f:
        f.write(content)
    check(U.bad_versions() == {}, f"a state file {content!r}: no bad versions")
with open(state, "w") as f:
    json.dump({"bad": {"v2.4.1": "load failed"}}, f)
check(U.bad_versions() == {"v2.4.1": "load failed"}, "a good state file is read as before")

# ---------- the release zip: entry sizes from the directory ----------
def zinfo(name, size):
    i = zipfile.ZipInfo(name)
    i.file_size = i.compress_size = size
    return i


normal = [zinfo("HIDMaestro.Core.dll", 2_000_000), zinfo("HIDMaestroTest/WinRT.Runtime.dll", 500_000)]
check([i.filename for i in U.pick(normal)] == ["HIDMaestro.Core.dll", "HIDMaestroTest/WinRT.Runtime.dll"], "ordinary sizes: picked as before")
for big in (zinfo("HIDMaestro.Core.dll", U.MAX_ENTRY_BYTES + 1), zinfo("HIDMaestro.Core.dll", 4 << 30)):
    raises(OSError, lambda big=big: U.pick([big]), f"a DLL of {big.file_size >> 20} MB in the directory: refused before extracting")
dep = zinfo("Microsoft.Windows.SDK.NET.dll", U.MAX_ENTRY_BYTES + 1)
raises(OSError, lambda: U.pick([zinfo("HIDMaestro.Core.dll", 1000), dep]), "an oversized dependency: refused")

# ---------- backups: only plain files of their own ----------
def write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


user = os.path.join(TMP, "user_folder")                 # remap_file pointing to a folder the user may write to
os.makedirs(user, exist_ok=True)
C.REMAP_PATH = os.path.join(user, "remap.json")
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
secret = os.path.join(TMP, "admin_only.txt")
with open(secret, "w") as f:
    f.write("SECRET")
write(C.SETTINGS_PATH, {"v": 1})
os.symlink(secret, C.REMAP_PATH)
os.link(secret, os.path.join(user, "padcal.json"))
b = BK.create("manual")
copied = os.path.join(BK.backup_dir(), b.name)
check(b.files == ("settings.json",) and not os.path.exists(os.path.join(copied, "remap.json"))
      and not os.path.exists(os.path.join(copied, "padcal.json")),
      f"a symbolic and a hard link in the remap folder are not copied: {b.files}")
check(all("SECRET" not in open(os.path.join(copied, n)).read() for n in os.listdir(copied)), "nothing of the linked file in the backup")
os.unlink(C.REMAP_PATH); os.unlink(os.path.join(user, "padcal.json"))
write(C.REMAP_PATH, {"profiles": {}})
b = BK.create("manual")
check(b.files == ("settings.json", "remap.json"), "plain files are copied as before")
with open(os.path.join(BK.backup_dir(), b.name, "remap.json")) as f:
    check(json.load(f) == {"profiles": {}}, "with the same content")

if fails:
    sys.exit(1)
print("ADMIN FILE LIMITS OK")
