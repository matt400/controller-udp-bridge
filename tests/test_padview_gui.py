"""The pad view: arrows from a profile, a drawing per pad kind, the hover bubble, and when animation runs."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import S
import rx_i18n

rx_i18n.set_lang("en")
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from chk import check, fails
from proto import PK_DS4, PK_OTHER, PK_XBOX

app = QApplication.instance() or QApplication([])
import rx_qt_arrows as arrows
import rx_qt_padart as A
from rx_qt_pad import GROW_S, PadView, drawing_kind

found = arrows.links({"cross": "circle", "circle": "cross", "dpad_up": "triangle", "l1": None})
check([(x.src, x.dst, x.swap) for x in found] == [("cross", "circle", True), ("dpad_up", "triangle", False), ("l1", None, False)],
      "a swap is one link, a disabled button keeps its own")
check(len({x.colour for x in found}) == 3, "each link has its colour")

for family, vendor, kind in ((None, 0, A.DUALSENSE), (PK_DS4, 0, A.DS4), (PK_XBOX, 0, A.XBOX), (PK_OTHER, 0x057E, A.SWITCH),
                             (PK_OTHER, 0x1234, A.XBOX)):
    S.pad_kind[0], S.pad_vendor[0] = None if family is None else (family, 0), vendor
    check(drawing_kind(0) == kind, f"family {family}, vendor {vendor:#x} -> {kind}")

view = PadView()
view.resize(900, 560)


def profile(**buttons: str | None) -> dict[str, object]:
    return {"buttons": buttons, "sticks": {}, "tuning": {}, "gyro": {}, "triggers": {}}


for kind in A.MODELS:
    view.set_pad(0, kind)
    view.t += 10
    view.grab()
    missed = [p.name for p in view.parts if view._hit(QPointF(view._tf.map(p.path.boundingRect().center()))) != p.name]
    check(not missed, f"{kind}: every part is hit in its middle {missed}")

view.set_pad(0, A.XBOX)
view.t += 10
view.set_profile(profile(cross="circle", l1=None))
check(not view.born, "the arrows of a newly shown pad are just there")
view.set_profile(profile(cross="circle", l1=None, square="r2"))
check(list(view.born) == [("square", "r2")], "a new remap grows")
view.t += GROW_S + 0.1
view.grab()
check(not view.born and view._arrow_cache is not None, "grown arrows are drawn from the cache")
cached = view._arrow_cache
view.t += 0.5
view.grab()
check(view._arrow_cache is cached, "animation frames do not rebuild the arrows")

view.set_pad(0, A.SWITCH)
view.set_pad(0, A.XBOX)
view.set_profile(profile(cross="circle", l1=None, square="r2", r1="l1"))
check(("r1", "l1") in view.born, "after only the pad kind changed, an edit still grows")
view.t += GROW_S + 0.1

view.hover = "cross"
check(view.bubble_text() == "A  →  B", f"the bubble uses the pad's own names: {view.bubble_text()}")
view.hover = "l1"
check(view.bubble_text() == "LB  →  disabled", "a disabled button says so")
view.hover = "left_stick"
check(view.bubble_text().startswith("Left stick"), "a stick that is not remapped describes itself")
view.set_test(True)
view.hover = "cross"
check(view.bubble_text() == "", "no bubble in the Test view")

view.set_test(False)
before = view.t
view.tick(before + 5)
check(view.t == before, "a hidden window does not animate")


# ---------- a stick has two independent arrows: movement and press ----------
check(arrows.stick_moves({}) == {}, "sticks acting as themselves: no movement arrows")
check(arrows.stick_moves({"right": {"src": "both"}, "left": {"src": "none"}}) == {"left_stick": "right_stick"},
      "left acts as right (right keeps its own): one movement arrow")
check(arrows.stick_moves({"right": {"src": "left"}, "left": {"src": "right"}}) == {"left_stick": "right_stick", "right_stick": "left_stick"},
      "a swap of the sticks")
check(arrows.stick_moves({"left": {"src": "none"}}) == {"left_stick": None}, "a stick driving nothing: a disabled mark")
both = arrows.links({"l3": "r3"}, {"left_stick": "right_stick"})
check([(x.src, x.dst, x.kind) for x in both] == [("l3", "r3", "button"), ("left_stick", "right_stick", "move")],
      "the press and the movement of one stick are two links")
check(both[0].colour != both[1].colour and both[1].colour in arrows.MOVE_PALETTE, "different colours")
check(arrows.involved(both[1]) >= {"left_stick", "l3", "r3"}, "a stick in focus lights its movement arrow too")
swap = arrows.links({}, {"left_stick": "right_stick", "right_stick": "left_stick"})
check(len(swap) == 1 and swap[0].swap, "swapped sticks: one double-headed arrow")
view.set_kind(A.DUALSENSE) if hasattr(view, "set_kind") else None
view.set_profile({"buttons": {"l3": "cross"}, "sticks": {"right": {"src": "both", "inv_x": False, "inv_y": False},
                                                          "left": {"src": "none", "inv_x": False, "inv_y": False}},
                  "tuning": {}, "gyro": {}, "triggers": {}})
check({x.kind for x in view.links} == {"button", "move"}, "the pad view shows both kinds")
view.hover = "left_stick"
check("→" in view.bubble_text() and "·" in view.bubble_text(), "the stick bubble names the movement and the press")
view.grab()                                                  # the new arrows paint without errors

# ---------- style C: chips, fading removed arrows, the live source ----------
view.set_profile({"buttons": {"cross": "circle"}, "sticks": {}, "tuning": {}, "gyro": {}, "triggers": {}})
check(view._label(view.links[0]).count("→") == 1, "a chip names source and target")
view.t += 100.0                                              # everything removed above has faded long ago
view.grab()
view.set_profile({"buttons": {}, "sticks": {}, "tuning": {}, "gyro": {}, "triggers": {}})
check(len(view.dying) == 1, "a removed arrow fades out instead of vanishing")
view.t += arrows.FADE_S + 0.1
view.grab()
check(not view.dying, "and is gone when the fade ends")
view.set_profile({"buttons": {"cross": "circle"}, "sticks": {}, "tuning": {}, "gyro": {}, "triggers": {}})
view.set_live({"cross"}, (128, 128), (128, 128), 0, 0)
check(view._link_live(view.links[0]), "a held source makes its arrow live")
view.set_live(set(), (128, 128), (128, 128), 0, 0)
check(not view._link_live(view.links[0]), "released: calm again")

# ---------- a photo whose positions cannot be read: the drawing stays, with its own positions ----------
import tempfile
from pathlib import Path
from PySide6.QtGui import QColor, QImage

drawn = QImage(A.static_layer(A.DS4, 100, 70))
real_skins = A.SKINS
with tempfile.TemporaryDirectory() as d:
    A.SKINS = Path(d)
    photo = QImage(100, 70, QImage.Format.Format_ARGB32)
    photo.fill(QColor("#ff0000"))
    photo.save(str(A.SKINS / "ds4.png"))
    (A.SKINS / "ds4.json").write_text("{broken", encoding="utf-8")
    A.load_skins.cache_clear()
    check(A.load_skins() == frozenset() and A.static_layer(A.DS4, 100, 70) == drawn, "broken positions: the drawing, not the photo")
    (A.SKINS / "ds4.json").write_text("{}", encoding="utf-8")
    A.load_skins.cache_clear()
    A.load_skins()
    check(A.static_layer(A.DS4, 100, 70) != drawn, "readable positions: the photo")
A.SKINS = real_skins
A.load_skins.cache_clear()
A.static_layer.cache_clear()

# the pad's kind can come after its profile (the padkind packet): the badges move to the new drawing
late = PadView()
late.set_pad(0, A.DUALSENSE)
tuned = {**profile(), "tuning": {"left": {"dz": 0.1}}}
late.set_profile(tuned)
late.set_pad(0, A.XBOX)
check(late.badges == late._badges(tuned), "another drawing of the same pad: the badges sit at its controls")

# crossed sticks: the inversion sits on the output but is edited on the stick that drives it
view.set_editing_aids(True)
view.set_profile({**profile(), "sticks": {"left": {"src": "right", "inv_x": False, "inv_y": False},
                                          "right": {"src": "left", "inv_x": False, "inv_y": True}},
                  "tuning": {"right": {"dz": 0.1}}})
view.set_selected("left_stick")
check([b[2] for b in view.shown_badges()] == ["⇅"], "editing the source stick keeps the inversion badge of its output")
view.set_selected("right_stick")
check([b[2] for b in view.shown_badges()] == ["⇅", "∿"], "the output stick shows it too, with its own tuning")
view.set_selected("cross")
check(view.shown_badges() == [], "another part hides them")

sys.exit(1 if fails else 0)
