"""Settings -> Security -> Copy a new key: the key goes to the clipboard with the formats that keep it out of Windows'
clipboard history (Win + V) and the cloud clipboard, through the Win32 clipboard (rx_winapi.copy_secret), never through Qt's.

Before, the key went through QClipboard.setText, so with the history or the cloud clipboard on it stayed there (and synced)
long after it was pasted. Qt's QMimeData with the extra formats crashed PySide6 at exit, hence the plain Win32 calls; they are
faked here with real memory, so the bytes that would reach the clipboard are checked (security audit 2026-12-05, batch 6).
    python3 tests/test_key_clipboard_gui.py receiver"""
import ctypes, os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtWidgets import QApplication

import rx_qt_console, rx_winapi as W
from chk import check, fails


class Api:
    """A Win32 function stand-in: callable, and ctypes declarations can be set on it."""

    def __init__(self, fn):
        self.fn, self.argtypes, self.restype = fn, None, None

    def __call__(self, *a):
        return self.fn(*a)


class FakeClipboard:
    """OpenClipboard / EmptyClipboard / SetClipboardData / RegisterClipboardFormatW + GlobalAlloc / Lock / Unlock / Free."""

    def __init__(self, open_ok=True, fail_format=None):
        self.store, self.owner, self.opened, self.freed = {}, None, False, 0
        self.mem, self.names = {}, {}
        self.open_ok, self.fail_format = open_ok, fail_format
        self.user32 = type("U", (), {})()
        self.k32 = type("K", (), {})()
        for name, fn in (("OpenClipboard", self._open), ("CloseClipboard", self._close), ("EmptyClipboard", self._empty),
                         ("SetClipboardData", self._set), ("RegisterClipboardFormatW", self._register)):
            setattr(self.user32, name, Api(fn))
        for name, fn in (("GlobalAlloc", self._alloc), ("GlobalLock", lambda h: h), ("GlobalUnlock", lambda h: 1),
                         ("GlobalFree", self._free)):
            setattr(self.k32, name, Api(fn))

    def _open(self, hwnd):
        if not self.open_ok:
            return 0
        self.opened, self.owner = True, hwnd
        return 1

    def _close(self):
        self.opened = False
        return 1

    def _empty(self):
        assert self.opened
        self.store.clear()
        return 1

    def _register(self, name):
        return self.names.setdefault(name, 0xC000 + len(self.names))

    def _alloc(self, flags, n):
        buf = ctypes.create_string_buffer(n)
        self.mem[ctypes.addressof(buf)] = buf
        return ctypes.addressof(buf)

    def _free(self, h):
        self.freed += 1
        del self.mem[h]
        return 0

    def _set(self, fmt, h):
        assert self.opened
        if fmt == self.fail_format:
            return 0
        self.store[fmt] = self.mem.pop(h).raw      # the clipboard owns the memory now
        return h


def install(fake):
    W.user32, W.k32 = fake.user32, fake.k32


app = QApplication.instance() or QApplication([])
d = rx_qt_console.ConsoleSettings(None)
d.reload()
hwnd = int(d.sec_now.window().winId())
QApplication.clipboard().setText("before")

# ---- the copy: text + the three private formats, owned by the settings window ----
fake = FakeClipboard()
install(fake)
d._sec_key()
names = {v: k for k, v in fake.names.items()}
text = fake.store.get(W.CF_UNICODETEXT, b"").decode("utf-16-le")
check(text.endswith("\0") and len(text.rstrip("\0")) >= 32, f"the key as NUL-terminated UTF-16 text ({len(text)} chars)")
check({names[f]: v for f, v in fake.store.items() if f in names} == {"ExcludeClipboardContentFromMonitorProcessing": b"\0",
      "CanIncludeInClipboardHistory": bytes(4), "CanUploadToCloudClipboard": bytes(4)},
      "excluded from clipboard monitors, the history and the cloud clipboard")
check(fake.owner == hwnd and not fake.opened, "opened by the settings window and closed again")
check(not fake.mem and fake.freed == 0, "every block handed to the clipboard, none freed by us")
check(QApplication.clipboard().text() == "before", "Qt's clipboard is not used for the key")
check("schowku" in d.status.text() or "clipboard" in d.status.text(), f"the window says where the key is ({d.status.text()!r})")
first = text

d._sec_key()
check(fake.store[W.CF_UNICODETEXT].decode("utf-16-le") != first, "each click copies a new key")

# ---- the clipboard is busy (another program holds it): no key anywhere, an error in the window ----
fake = FakeClipboard(open_ok=False)
install(fake)
W.CLIPBOARD_RETRY_S = 0.001
d._sec_key()
check(not fake.store and QApplication.clipboard().text() == "before", "busy clipboard: the key is not put anywhere")
check("Nie udało się" in d.status.text() or "Could not" in d.status.text(), f"busy clipboard: an error ({d.status.text()!r})")

# ---- a format refused halfway: the clipboard is emptied again, the memory freed ----
fake = FakeClipboard(fail_format=W.CF_UNICODETEXT)
install(fake)
check(not W.copy_secret("k" * 32, hwnd), "the text refused: copy_secret reports it")
check(not fake.store and not fake.mem and fake.freed == 1 and not fake.opened, "nothing left on the clipboard, the block freed, closed")
fake = FakeClipboard()
install(fake)
fake.fail_format = fake._register("CanIncludeInClipboardHistory")
check(not W.copy_secret("k" * 32, hwnd) and not fake.store, "a private format refused: the text is never put there without it")

sys.exit(1 if fails else 0)
