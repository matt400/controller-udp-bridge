"""Window: making one stick act as the other really reaches the game, one way, like a button remap.

The PC stick row used to pick which physical stick feeds the OUTPUT ("the game sees this stick's data from"), the opposite of
the button rows ("this button acts as"), and the stick-press entries ("R3 (stick)") remapped only the press while the pad view
drew an arrow between the sticks: either way the game kept getting the sticks unchanged. Now "the left stick acts as the
right one" makes the physical left stick drive the right output too, its own output stays centred and the right stick is
not touched; both pointed at each other is a swap. The press follows its stick.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtTest import QTest

C.cfg["tray"] = False
import rx_buttons as B, rx_console, rx_editor, rx_qt
from proto import T_IDENT
from chk import check, qwait_for
pump = lambda ms=40: QTest.qWait(ms)
L3, R3 = B.BIT[B.BUTTON_CODES["l3"]], B.BIT[B.BUTTON_CODES["r3"]]
C_ = 128
LEFT_ONLY, RIGHT_ONLY = (220, 60, C_, C_), (C_, C_, 40, 200)      # only one physical stick deflected
win = None


def applied():
    """Wait until the edit has reached the pad (the window sends it after a short debounce; a slow runner paints longer)."""
    qwait_for(lambda: not win.apply_timer.isActive())


def out(sticks, mask=0):
    """Send a state with the physical sticks / buttons and return what the game gets: (lx, ly, rx, ry, mask)."""
    state(0, mask=mask, sticks=sticks)
    s = S.states[0]
    return s.lx, s.ly, s.rx, s.ry, s.mask


def peek(sticks, mask=0):
    """What the game would get for these inputs, without sending a state: in the Console layout a live stick also walks the
    pad's buttons, so a sent deflection would move the selection under the test."""
    s = S.states[0]
    with S.lock:
        keep = s.rawst, s.fwd
        s.rawst, s.fwd = sticks, (mask, 0, 0)
        S.recompute(s, S.remap_maps[0])
        got = s.lx, s.ly, s.rx, s.ry, s.mask
        s.rawst, s.fwd = keep
        S.recompute(s, S.remap_maps[0])
    return got


# ---------- the engine: an output fed by both physical sticks takes the one deflected further ----------
both = {"right": {"src": "both", "inv_x": False, "inv_y": False}, "left": {"src": "none", "inv_x": False, "inv_y": False}}
check(B.apply_sticks(both, *LEFT_ONLY) == (C_, C_, 220, 60), "both -> the left one when only it moves")
check(B.apply_sticks(both, *RIGHT_ONLY) == (C_, C_, 40, 200), "both -> the right one when only it moves")
check(B.apply_sticks(both, 150, 128, 20, 128) == (C_, C_, 20, 128), "both -> the one deflected further")
check(B.normalize_sticks(both) == both, "'both' survives normalising (remap.json)")

# ---------- the model: per physical stick, one way ----------
ed = rx_editor.Editor(0)
check(ed.stick_target("left") == "left", "no change at the start")
ed.set_stick_target("left", "right")
check(ed.stick_target("left") == "right" and ed.stick_target("right") == "right", "left acts as right, the right one untouched")
check(ed.stick(out="right")["src"] == "both" and ed.stick(out="left")["src"] == "none", "right output: both sticks, left: centred")
check(ed.prof["buttons"] == {"l3": "r3"}, "the left press follows its stick, R3 untouched")
check([t for t, _ in ed.changes()] == ["L3 (wciśnięcie gałki) → R3 (wciśnięcie gałki)", "Lewa gałka → Prawa gałka"],
      "the change list names it like a button remap")
ed.set_stick_target("right", "left")
check(ed.stick(out="left")["src"] == "right" and ed.stick(out="right")["src"] == "left", "both pointed at each other = a swap")
check(ed.prof["buttons"] == {"l3": "r3", "r3": "l3"}, "with the presses")
ed.set_stick_target("right", "right")
check(ed.stick(out="right")["src"] == "both" and ed.prof["buttons"] == {"l3": "r3"}, "the right one back: one way again")
ed.clear_stick("left")
check(ed.prof["sticks"] == {} and ed.prof["buttons"] == {}, "undoing it in the change list restores the stick and its press")
ed.set_button("l3", "cross")
ed.set_stick_target("left", "right")
check(ed.prof["buttons"] == {"l3": "cross"}, "a press remapped by hand is left alone")
ed.set_stick_target("left", "left")
check(ed.prof["buttons"] == {"l3": "cross"} and ed.prof["sticks"] == {}, "and stays after the stick goes back")
ed.reset_all()
ed.set_stick_target("left", "none")
check(ed.stick(out="left")["src"] == "none" and ed.stick_target("right") == "right", "a disabled stick drives nothing")
ed.reset_all()
ed.set_stick_click("left", "r3")
check(ed.stick_target("left") == "right" and ed.prof["buttons"] == {"l3": "r3"}, "the left press pointed at R3 moves the stick too")
ed.set_stick_click("left", "l3")
check(ed.prof["sticks"] == {} and ed.prof["buttons"] == {}, "pointed back at L3 the stick goes back")
ed.set_stick_click("left", "cross")
check(ed.prof["buttons"] == {"l3": "cross"} and not ed.prof["sticks"], "any other target is only the press")
ed.reset_all()
ed.set_button("l3", "r3")                       # a profile from before: only the press was remapped
ed.set_stick_click("left", "r3")
check(ed.stick_target("left") == "right" and ed.prof["buttons"] == {"l3": "r3"}, "an old press-only L3 -> R3 takes the stick along")
ed.reset_all()
ed.set_stick_target("left", "right"); ed.set_stick(out="right", inv_y=True)
check("Prawa gałka: odwróć Y" in [t for t, _ in ed.changes()], "an inversion has its own entry")
ed.reset_all()

# ---------- PC editor: the stick row reaches the pad ----------
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0b"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
check(out(LEFT_ONLY)[:4] == LEFT_ONLY, "no remap: the game gets the physical sticks")
win.on_part("left_stick")
combo = win.part_page.ssrc
combo.activated.emit(combo.findData("right"))
applied()
check(out(LEFT_ONLY)[:4] == (C_, C_, 220, 60), "left acts as right: the left stick now moves the right one in the game")
check(out(RIGHT_ONLY)[:4] == RIGHT_ONLY, "and the right stick still works as itself")
check(out(LEFT_ONLY, mask=L3)[4] == R3, "L3 reaches the game as R3")
check(out(LEFT_ONLY, mask=R3)[4] == R3, "R3 untouched")
check(combo.currentData() == "right", "the row shows what the stick acts as")
win.on_part("right_stick")
check(win.part_page.ssrc.currentData() == "right", "the right stick's row: unchanged")
win.on_part("left_stick")
win.part_page.ssrc.activated.emit(win.part_page.ssrc.findData("left"))
applied()
check(out(LEFT_ONLY)[:4] == LEFT_ONLY and out(LEFT_ONLY, mask=L3)[4] == L3, "back to itself, the press too")
win.part_page.l3.activated.emit(win.part_page.l3.findData("r3"))
applied()
check(out(LEFT_ONLY)[:4] == (C_, C_, 220, 60), "PC: the left stick's press row pointed at R3 moves the stick too")
check(win.part_page.ssrc.currentData() == "right", "and the stick row follows")
win.part_page.l3.activated.emit(win.part_page.l3.findData("l3"))
applied()
check(out(LEFT_ONLY)[:4] == LEFT_ONLY and not win.ed.prof["buttons"], "PC: back to L3 undoes it")

# ---------- Console layout: pointing a stick at the other one moves the stick ----------
rx_console.ctl = rx_console.Console(rx_console.ConsoleConfig())
state(0)                                    # centred: a deflected stick would walk the Console selection
win.set_ui_mode("console"); pump(200)
sh = win.cshell
state(0)
win.part = "left_stick"; win.pad.set_selected("left_stick")
sh.pad_input("cross")
sh._set_cand("r3")
sh.pad_input("cross")
applied()
check(peek(LEFT_ONLY)[:4] == (C_, C_, 220, 60) and peek(RIGHT_ONLY)[:4] == RIGHT_ONLY,
      "Console: left stick -> right stick, the right one untouched")
check(peek(LEFT_ONLY, mask=L3)[4] == R3, "Console: with the press")
sh.pad_input("square")
applied()
check(win.ed.stick_target("left") == "left" and not win.ed.prof["buttons"], "Console: square on the stick takes it back")
sh.pad_input("cross"); sh._set_cand("r3"); sh.pad_input("cross")
sh.pad_input("triangle")
applied()
check(win.ed.stick_target("left") == "left" and peek(LEFT_ONLY)[:4] == LEFT_ONLY, "Console: triangle restores everything")
state(0)                                    # still connected (the silence check would drop a quiet pad)
win.part = "left_stick"; win.pad.set_selected("left_stick")
sh.pad_input("cross"); sh.pad_input("l1")
sh.finish_listen("r3")
applied()
check(peek(LEFT_ONLY)[:4] == (C_, C_, 220, 60), "Console: pressing R3 while listening on the left stick moves it")
sh.pad_input("triangle")
applied()
check(peek(LEFT_ONLY)[:4] == LEFT_ONLY, "Console: triangle restores everything, the sticks too")
