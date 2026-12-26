"""Window: the quick Xbox / PlayStation switch is in the profile bar (PC) and among the pad's rows (Console), and saves at once."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
import rx_audio, rx_console, rx_qt, rx_qt_cpages as pages
from proto import T_IDENT
from rx_console import Console, ConsoleConfig
from chk import check

pump = lambda ms=40: QTest.qWait(ms)
rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0f"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini")); win.resize(1180, 760); win.show(); pump(120)
win.slow_tick(); pump()
base = S.profile_key(0)
bar = win.profile_bar

check(bar.vpad.value() == "auto", "the profile bar has the quick switch, on 'like the pad'")
bar.vpad.buttons["ds5"].click(); bar.vpad.buttons["x360"].click(); pump()
check(S.vpad_kind[0] == "x360", "two clicks reach Xbox: the virtual pad asks for it")
check(store.get_saved(base).get("vpad") == "x360", "and it is saved, not only applied")
win.slow_tick(); pump()
check(bar.vpad.value() == "x360" and "Xbox" in bar.vpad.buttons["x360"].text(), "the switch shows it")
S.quick_vpad(0, "auto")                         # the pad shortcut changes it behind the window's back
win.slow_tick(); pump()
check(bar.vpad.value() == "auto", "the switch follows the shortcut")

# ---------- Console ----------
rows = pages._pad_rows(win, 0)
row = next(r for r in rows if r.text == "Gra widzi pada jako")
check(row.kind == "value" and row.value == "Auto" and row.adj is not None, "the pad's rows have the switch first")
check(row.glyphs == (), "auto has no symbols")
row.adj(1)
check(S.vpad_kind[0] == "ds5", "› : PlayStation")
row = next(r for r in pages._pad_rows(win, 0) if r.text == "Gra widzi pada jako")
check([g for g, _c in row.glyphs] == ["✕", "○", "△", "□"], "PlayStation: its four symbols in the chip")
row.adj(1)
check(S.vpad_kind[0] == "x360", "› : Xbox")
row = next(r for r in pages._pad_rows(win, 0) if r.text == "Gra widzi pada jako")
check([g for g, _c in row.glyphs] == ["A", "B", "X", "Y"], "Xbox: its four letters in the chip")
row.adj(1)
check(S.vpad_kind[0] is None, "› : wraps back to like the pad")
row.adj(-1)
check(S.vpad_kind[0] == "x360", "‹ goes back")
row.adj(1)

# a failed save keeps its message (the "game sees the pad as" note must not cover it)
win.set_ui_mode("console", animate=False)
write, type(store)._write = type(store)._write, lambda *_a, **_k: (False, "disk full")
win.cshell.pad_input("r1")
type(store)._write = write
check(win.note_text == ("disk full", "bad"), f"R1 with a failed save says so: {win.note_text}")
off = next(r for r in pages._pad_rows(win, 1) if r.text == "Pad master")
check(off.act is None, "a pad that is not connected cannot be made the master: the row is off")
print("done")
