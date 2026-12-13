"""Window: making one stick act as the other really reaches the game.

The PC stick row used to pick which physical stick feeds the OUTPUT ("the game sees this stick's data from"), the opposite of
the button rows ("this button acts as"): pointing the left stick at the right one made the physical right stick drive both
outputs, so the game saw no change and the left stick went dead. The Console layout's two-step remap only swapped the clicks
(L3 -> R3). Both are now a swap of the physical sticks, together with their clicks.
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


def applied():
    """Wait until the edit has reached the pad (the window sends it after a short debounce; a slow runner paints longer)."""
    qwait_for(lambda: not win.apply_timer.isActive())
L3, R3 = B.BIT[B.BUTTON_CODES["l3"]], B.BIT[B.BUTTON_CODES["r3"]]


def out(sticks=(220, 60, 40, 200), mask=0):
    """Send a state with the physical sticks / buttons and return what the game gets: (lx, ly, rx, ry, mask)."""
    state(0, mask=mask, sticks=sticks)
    s = S.states[0]
    return s.lx, s.ly, s.rx, s.ry, s.mask


def peek(sticks=(220, 60, 40, 200), mask=0):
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


# ---------- the model: per physical stick, a swap keeps every output fed exactly once ----------
ed = rx_editor.Editor(0)
check(ed.stick_target("left") == "left" and not ed.sticks_swapped(), "no change at the start")
ed.set_stick_target("left", "right")
check(ed.sticks_swapped() and ed.stick_target("right") == "left", "left acts as right -> the right one takes the left output")
check(ed.prof["buttons"] == {"l3": "r3", "r3": "l3"}, "the clicks follow the swap")
ed.set_stick_target("right", "right")
check(ed.prof["sticks"] == {} and ed.prof["buttons"] == {}, "the right one back to itself undoes the swap and the clicks")
ed.set_button("l3", "cross")
ed.set_stick_target("right", "left")
check(ed.sticks_swapped() and ed.prof["buttons"] == {"l3": "cross"}, "clicks remapped by hand are left alone")
ed.set_stick_target("right", "right")
check(ed.prof["buttons"] == {"l3": "cross"}, "and stay after undoing the swap")
ed.clear_button("l3")
ed.set_stick_target("left", "none")
check(ed.stick_target("left") == "none" and ed.stick_target("right") == "right", "a disabled stick drives nothing")
check(ed.stick(out="left")["src"] == "none", "its output is centred")
ed.set_stick_target("left", "left")
ed.set_stick_target("left", "right"); ed.set_stick(out="right", inv_y=True)
ed.clear_stick("left")
check(ed.prof["sticks"] == {"right": {"src": "right", "inv_x": False, "inv_y": True}} and ed.prof["buttons"] == {},
      "undoing one half of a swap in the change list undoes the swap, the other output keeps its inversion")
ed.reset_all()
ed.set_stick_click("left", "r3")
check(ed.sticks_swapped() and ed.prof["buttons"] == {"l3": "r3", "r3": "l3"}, "the left press pointed at R3 swaps the sticks")
ed.set_stick_click("left", "l3")
check(ed.prof["sticks"] == {} and ed.prof["buttons"] == {}, "pointed back at L3 it undoes the swap")
ed.set_stick_click("left", "cross")
check(ed.prof["buttons"] == {"l3": "cross"} and not ed.prof["sticks"], "any other target is only the press")
ed.reset_all()
ed.set_button("l3", "r3")                       # a profile from before: only the press was remapped
ed.set_stick_click("left", "r3")
check(ed.sticks_swapped() and ed.prof["buttons"] == {"l3": "r3", "r3": "l3"}, "an old one-way L3 -> R3 becomes the full swap")
ed.reset_all()

# ---------- PC editor: the stick row reaches the pad ----------
feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0b"); state(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720); win.show(); pump(150)
check(out()[:4] == (220, 60, 40, 200), "no remap: the game gets the physical sticks")
win.on_part("left_stick")
combo = win.part_page.ssrc
combo.activated.emit(combo.findData("right"))
applied()
check(out()[:4] == (40, 200, 220, 60), "left acts as right: the game gets the two sticks swapped")
check(out(mask=L3)[4] == R3, "and L3 reaches the game as R3")
check(combo.currentData() == "right", "the row shows what the stick acts as")
win.on_part("right_stick")
check(win.part_page.ssrc.currentData() == "left", "the right stick's row shows the other half of the swap")
win.part_page.invy.click()
applied()
check(out()[:4] == (40, B._inv(200), 220, 60), "inversion goes to the output this stick drives (now the left one)")
win.part_page.invy.click()
win.part_page.ssrc.activated.emit(win.part_page.ssrc.findData("right"))
applied()
check(out()[:4] == (220, 60, 40, 200) and out(mask=L3)[4] == L3, "back to itself: no swap, clicks back")

win.on_part("left_stick")
win.part_page.l3.activated.emit(win.part_page.l3.findData("r3"))
applied()
check(out()[:4] == (40, 200, 220, 60), "PC: the left stick's press row pointed at R3 swaps the sticks too")
check(win.part_page.ssrc.currentData() == "right", "and the stick row follows")
win.part_page.l3.activated.emit(win.part_page.l3.findData("l3"))
applied()
check(out()[:4] == (220, 60, 40, 200) and not win.ed.prof["buttons"], "PC: back to L3 undoes it")

# ---------- Console layout: pointing a stick at the other one swaps the sticks ----------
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
check(win.ed.sticks_swapped() and peek()[:4] == (40, 200, 220, 60), "Console: left stick -> right stick swaps the sticks")
check(peek(mask=L3)[4] == R3, "Console: with the clicks")
sh.pad_input("square")
applied()
check(not win.ed.sticks_swapped() and not win.ed.prof["buttons"], "Console: square on the stick undoes the swap")
sh.pad_input("cross"); sh._set_cand("r3"); sh.pad_input("cross")
sh.pad_input("triangle")
applied()
check(not win.ed.sticks_swapped(), "Console: triangle undid the swap")
state(0)                                    # still connected (the silence check would drop a quiet pad)
win.part = "left_stick"; win.pad.set_selected("left_stick")
sh.pad_input("cross"); sh.pad_input("l1")
sh.finish_listen("r3")
applied()
check(win.ed.sticks_swapped() and peek()[:4] == (40, 200, 220, 60), "Console: pressing R3 while listening on the left stick swaps")
sh.pad_input("triangle")
applied()
check(not win.ed.sticks_swapped() and peek()[:4] == (220, 60, 40, 200), "Console: triangle restores everything, the sticks too")
