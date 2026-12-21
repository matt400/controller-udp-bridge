"""Receiver: a settings file that cannot be read is never lost.

The loaders start with defaults, so the next save used to replace every remap profile with the one being saved.
    python3 tests/test_unreadable_settings.py receiver"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import fileio
import rx_buttons
import rx_padcal
import rx_settings

TMP = tempfile.mkdtemp()
MAC, OTHER = "aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02"
def put(name, text):
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path
def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

# ---- remap.json with a typo ----
TYPO = f'{{"version": 3, "profiles": {{"{MAC}": {{"buttons": {{"cross": "circle"}}}},}}}}'
path = put("remap.json", TYPO)
broken = rx_buttons.RemapStore(path)
check(read(path) == TYPO and not os.path.exists(path + ".bad"), "loading leaves the file in place: the user can still fix it")
broken.save(OTHER, {"buttons": {"l1": "r1"}})
check(list(json.loads(read(path))["profiles"]) == [OTHER], "saving writes the new file")
check(os.path.exists(path + ".bad") and read(path + ".bad") == TYPO, "and the profiles that could not be read are kept in remap.json.bad")
broken.save(MAC, {"buttons": {"l1": "r1"}})
check(read(path + ".bad") == TYPO, "a later save does not touch the kept file")

# ---- fixed by hand before anything is saved: an ordinary file again ----
path = put("fixed.json", TYPO)
rx_buttons.RemapStore(path)
put("fixed.json", TYPO.replace("},}", "}}"))
rx_buttons.RemapStore(path).save(OTHER, {"buttons": {"l1": "r1"}})
check(set(json.loads(read(path))["profiles"]) == {MAC, OTHER} and not os.path.exists(path + ".bad"), "a repaired file is saved in place")

# ---- a file locked for a moment (PermissionError) counts as unreadable too ----
path = put("locked.json", '{"a": 1}')
real_parse = fileio._parse_json_object
def locked(_path): raise PermissionError(13, "in use")
fileio._parse_json_object = locked
try: fileio.read_json_object(path)
except PermissionError: pass
fileio._parse_json_object = real_parse
fileio.write_json(path, {"b": 2})
check(json.loads(read(path)) == {"b": 2} and json.loads(read(path + ".bad")) == {"a": 1}, "a file that could not be opened is kept")

# ---- the other users of the shared reader ----
C.REMAP_PATH = os.path.join(TMP, "elsewhere.json")          # padcal.json sits next to remap.json
cal = put("padcal.json", "{broken")
rx_padcal._pads = None
rx_padcal.set_drift(MAC, {"left": 0.05, "right": 0.05})
check(MAC in read(cal) and read(cal + ".bad") == "{broken", "padcal.json: the unreadable file is kept")

# ---- an infinite number is a bad value, not a crash at startup ----
path = put("settings.json", '{"general": {"dsu_max_clients": 1e999}, "mouse": {"click_freeze_ms": 1e999, "sens": 1.5}}')
cur = rx_settings.load(path)
check(cur.general == rx_settings.defaults().general and cur.mouse.sens == 1.5, "1e999 falls back to the default, the rest of the file is used")
sys.exit(1 if fails else 0)
