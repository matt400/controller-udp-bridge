"""Receiver: the pad view - the drawing of the physical pad with remap arrows, live state and clickable controls.

The drawing is layered: the static shell (rx_qt_padart) is one cached image, the live parts (rx_qt_padlive) are painted
every frame, the still part of the remap arrows (rx_qt_arrows) is a second cached image, and only comets, ripples, the
focus ring and the hover bubble move on top. Animation frames are driven by tick() and stop while the window is not
active (a game has the focus) or hidden.
Keyboard / pad in TV mode (rx_qt_tv): ← / → move over the parts, Enter / Space picks a part.
Test mode (set_test): no arrows, badges or clicking; trigger values above them, fingers and the touchpad click.
"""
import math
from collections.abc import Iterable, Sequence
from typing import Any, TypeAlias

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtGui import (QColor, QFocusEvent, QFont, QFontMetricsF, QImage, QKeyEvent, QMouseEvent, QPainter, QPainterPath,
                           QPaintEvent, QPen, QRadialGradient, QTransform)
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QSizePolicy, QWidget

from proto import TOUCH_MAX_X, TOUCH_MAX_Y
import rx_buttons as B
from rx_editor import L3_OF, STICK_NAME, STICK_OF
from rx_i18n import _
import rx_pairing
import rx_qt_arrows as arrows
import rx_qt_padart as A
import rx_qt_padlive as live_parts
import rx_qt_tokens as T
from rx_shape import Profile

ACCENT, BAD, DARK, WHITE = QColor(T.CYAN), QColor(T.BAD), QColor(T.BG), QColor(T.WHITE)
TRIG_FX = QColor("#a78bfa")                           # the trigger resistance badge (like the Bluetooth segment - violet)
# the order of parts when moving with the arrows (TV mode): left to right, roughly following the drawing
NAV_ORDER = ("l2", "l1", "dpad_up", "dpad_left", "dpad_right", "dpad_down", "share", "left_stick", "ps", "right_stick",
             "options", "triangle", "square", "circle", "cross", "r1", "r2")
VIEW_W, VIEW_H, VIEW_CX, VIEW_CY = 920, 610, 500, 325  # the part of the 1000 x 700 pad space that must fit the stage
TOUCH_CLICK_TWO = 2     # touchpad click state: 0 = none, 1 = pressed, 2 = pressed with two fingers
FINGER = (QColor("#ffb547"), QColor("#5bc0ff"))       # first / second finger
GROW_S, APPEAR_S, APPEAR_RISE = 0.7, 0.45, 26         # a new arrow grows; a switched pad fades in and rises (px)
LIVE_STICK, LIVE_TRIGGER = 40, 20                     # a stick / trigger value that counts as held (the arrow's dots speed up)
DIMMED = 0.22                                         # the other arrows while one control is in focus
Badge: TypeAlias = tuple[float, float, str, bool | str]    # (x, y, text, kind): kind True = disabled, "fx" = trigger effect


def drawing_kind(slot: int) -> str:
    """Which drawing a slot's physical pad gets; an unknown make is drawn as an Xbox pad (the virtual pad it gets)."""
    layout = rx_pairing.layout(slot)
    return {rx_pairing.NINTENDO: A.SWITCH, rx_pairing.GENERIC: A.XBOX}.get(layout, layout)


def _smooth(x: float) -> float:
    """Smoothstep of x clamped to 0..1."""
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _circle(c: tuple[float, float], r: float) -> QPainterPath:
    """A circle path with centre c and radius r."""
    p = QPainterPath()
    p.addEllipse(QPointF(*c), r, r)
    return p


class Part:
    """A clickable part of the pad: its name, outline in pad space and description."""
    __slots__ = ("name", "path", "tip")

    def __init__(self, name: str, path: QPainterPath, tip: str) -> None:
        """Store the part's name, outline path and description."""
        self.name, self.path, self.tip = name, path, tip


def _build_parts(kind: str) -> list[Part]:
    """The parts of one pad, the last one on top (a click checks it first)."""
    m = A.MODELS[kind]
    c = m.controls
    labels = {k: _(v) for k, v in B.LABELS.items()}
    out = [Part(n, A.round_path(c[n][0] - 58, c[n][1] - 34, 116, 80, 34), labels[n]) for n in ("l2", "r2")]
    out += [Part(n, A.round_path(c[n][0] - 68, c[n][1] - 18, 136, 42, 18), labels[n]) for n in ("l1", "r1")]
    radii = {"share": 22, "options": 22, "ps": 24, "dpad_up": 24, "dpad_down": 24, "dpad_left": 24, "dpad_right": 24,
             "triangle": m.face_r, "circle": m.face_r, "cross": m.face_r, "square": m.face_r}
    out += [Part(n, _circle(c[n], r), labels[n]) for n, r in radii.items()]
    out += [Part("left_stick", _circle(c["l3"], 61), _("Lewa gałka (klik = L3)")),
            Part("right_stick", _circle(c["r3"], 61), _("Prawa gałka (klik = R3)"))]
    return out


def trigger_percent(raw: int) -> str:
    """A raw trigger value (0-255) as the travel in percent."""
    return f"{round(raw * 100 / 255)}%"


class PadView(QWidget):
    """The pad drawing. Signal part_clicked(name) - an input name (cross, l2, dpad_up...) or left_stick / right_stick."""
    part_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Start with a DualSense, nothing pressed and the sticks centred."""
        super().__init__(parent)
        A.load_skins()
        self.kind = A.DUALSENSE
        self.slot: int | None = None
        self.parts = _build_parts(self.kind)
        self.by_name = {p.name: p for p in self.parts}
        self.selected: str | None = None
        self.hover: str | None = None
        self.live: dict[str, Any] = {"on": frozenset(), "ls": (128, 128), "rs": (128, 128), "l2": 0, "r2": 0}
        self.badges: list[Badge] = []
        self.links: tuple[arrows.Link, ...] = ()
        self._prof: Profile | None = None                 # the profile shown (another drawing places its badges anew)
        self.born: dict[tuple[str, str | None], float] = {}     # when each arrow appeared (it grows from there)
        self.dying: dict[arrows.Link, float] = {}               # removed arrows: when each went (it fades out)
        self._flow: dict[tuple[str, str | None], float] = {}    # the running phase of each arrow's dots
        self._flow_t = 0.0
        self.assign: tuple[str, str] | None = None        # Console remap, step 2: (source input, candidate input; "" = disabled)
        self.editing_aids = False                         # PC layout: quiet arrow labels, only the edited part's changes on the pad
        self.show_all = QPushButton(_("Pokaż wszystkie zmiany"), self)
        self.show_all.setCheckable(True)
        self.show_all.setProperty("small", True)
        self.show_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_all.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.show_all.setToolTip(_("Podczas edycji pad pokazuje tylko zmiany wybranego elementu. Włącz, aby zobaczyć cały profil."))
        self.show_all.toggled.connect(lambda _on: self.update())
        self.show_all.hide()
        self.badge_owners: list[frozenset[str]] = []      # per badge: the parts whose editing keeps it on the pad
        self.test = False                                 # the Test view: no badges and no clicking, touch on the drawing
        self.touch_live: tuple[tuple[tuple[int, int], ...], int] = ((), 0)   # (fingers (x, y) in the DS4 scale, touchpad click 0/1/2)
        self.t = 0.0                                      # the animation clock of the last tick
        self._appeared = -APPEAR_S
        self._fresh = True                                # the next set_profile shows another pad: its arrows do not grow
        self._tf = self._inv = QTransform()
        self._arrow_cache: tuple[tuple[Any, ...], QImage, list[tuple[arrows.Arrow, float]]] | None = None
        self._stage_grad: tuple[tuple[float, float], QRadialGradient] | None = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMinimumSize(320, 240)      # a 1280 px window (TV 2560×1440 at 200 %) fits in TV mode too
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # ---------- data ----------
    def set_pad(self, slot: int, kind: str) -> None:
        """Which pad is shown (its slot and drawing kind); a change fades the drawing in."""
        if slot == self.slot and kind == self.kind:
            return
        if slot != self.slot:                             # not just the padkind packet: the next set_profile is another pad's
            self._fresh = True
        self._appeared = -APPEAR_S if self.slot is None else self.t
        self.slot = slot
        self.born.clear()
        if kind != self.kind:
            self.kind = kind
            self.parts = _build_parts(kind)
            self.by_name = {p.name: p for p in self.parts}
            if self._prof is not None:
                self.badges = self._badges(self._prof)
        self.update()

    def replay_entry(self) -> None:
        """Fade the drawing in again and let it rise (a layout switch brings the pad in the way a pad change does)."""
        self._appeared = self.t
        self.update()

    def tick(self, now: float) -> None:
        """One animation frame; nothing moves while the window is hidden or another program (a game) has the focus.

        Only the fade-in is finished anyway: a pad that connects while another window has the focus would stay invisible.
        """
        if self.isVisible() and (self.window().isActiveWindow() or self.t - self._appeared < APPEAR_S):
            self.t = now
            self.update()

    def set_selected(self, name: str | None) -> None:
        """Mark the part being edited (drawn with the accent outline)."""
        if name != self.selected:
            self.selected = name
            self._place_show_all()
            self.update()

    def set_editing_aids(self, on: bool) -> None:
        """PC layout: arrow labels only for the control in focus, and while a part is edited only that part's changes."""
        if on != self.editing_aids:
            self.editing_aids = on
            self._place_show_all()
            self.update()

    def _only(self) -> str | None:
        """The input whose changes are the only ones drawn now, None = all of them."""
        if not self.editing_aids or self.test or self.selected is None or self.show_all.isChecked():
            return None
        return L3_OF.get(self.selected, self.selected)

    def shown_links(self) -> tuple[arrows.Link, ...]:
        """The links drawn on the pad (the edited part's, or all)."""
        only = self._only()
        if only is None:
            return self.links
        return tuple(x for x in self.links if only in arrows.involved(x))

    def shown_badges(self) -> list[Badge]:
        """The badges drawn on the pad (the edited part's, or all)."""
        if self._only() is None:
            return self.badges
        return [b for b, owners in zip(self.badges, self.badge_owners, strict=True) if self.selected in owners]

    def _place_show_all(self) -> None:
        """The "show all changes" switch: bottom right of the stage, only while a part is edited and there is something to show."""
        b = self.show_all
        b.setVisible(self.editing_aids and not self.test and self.selected is not None and bool(self.links or self.badges))
        b.adjustSize()
        b.move(self.width() - b.width() - 12, self.height() - b.height() - 10)

    def resizeEvent(self, e: QResizeEvent) -> None:
        """Keep the switch in its corner."""
        super().resizeEvent(e)
        self._place_show_all()

    def set_assign(self, assign: tuple[str, str] | None) -> None:
        """Show the second step of the Console remap (None = off): the source, the candidate and a preview arrow between them."""
        if assign != self.assign:
            self.assign = assign
            self.update()

    def set_test(self, on: bool) -> None:
        """Switch the Test view on / off: it clears the selection and hover and shows the live touch instead of the badges."""
        if on != self.test:
            self.test = on
            self.selected = self.hover = None
            self.setToolTip("")
            self._place_show_all()
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()

    def set_touch(self, touch: Sequence[Sequence[int]], click: int) -> None:
        """Live touch (the Test view): fingers ((active, id, x, y), ...) and the touchpad click."""
        live = (tuple((f[2], f[3]) for f in touch if f[0]), int(click))
        if live != self.touch_live:
            self.touch_live = live
            self.update()

    def set_profile(self, prof: Profile) -> None:
        """Arrows for the remapped buttons and badges for the stick, trigger and gyro changes."""
        self._prof = prof
        links = arrows.links(prof["buttons"], arrows.stick_moves(prof["sticks"]))
        badges = self._badges(prof)
        if links == self.links and badges == self.badges:
            self._fresh = False
            return
        shown = {(x.src, x.dst) for x in self.links}
        if not self._fresh:
            self.born.update({(x.src, x.dst): self.t for x in links if (x.src, x.dst) not in shown})
            self.dying.update({x: self.t for x in self.links if x not in links and x.dst is not None})
        for x in links:
            self.dying.pop(x, None)
        self.links, self.badges, self._fresh = links, badges, False
        self._place_show_all()
        self.update()

    def set_live(self, pressed: Iterable[str], ls: Sequence[int], rs: Sequence[int], l2: int, r2: int) -> None:
        """Live state (what the drawing should show); repaints only when it changed."""
        on = frozenset(pressed) | {s for s, b in L3_OF.items() if b in pressed}
        live = {"on": on, "ls": tuple(ls), "rs": tuple(rs), "l2": l2, "r2": r2}
        if live != self.live:
            self.live = live
            self.update()

    def _badges(self, prof: Profile) -> list[Badge]:
        """The badges for a profile as (x, y, text, kind): stick source / inversion, tuning, trigger effects, gyro mode.

        Button remaps are not badges: the arrows show them.
        """
        sticks, gyro = self._stick_badges(prof), self._gyro_badges(prof)
        trig = self._trigger_badges(prof)
        self.badge_owners = [*(owners for _b, owners in sticks), *(frozenset({"l2" if b[0] < VIEW_CX else "r2"}) for b in trig),
                             *(frozenset({"right_stick"}) for _b in gyro)]
        return [*(b for b, _owners in sticks), *trig, *gyro]

    def _stick_badges(self, prof: Profile) -> list[tuple[Badge, frozenset[str]]]:
        """Stick source / inversion above each stick, and a "∿" beside a stick that has tuning, each with its owners.

        The inversion belongs to the output but is edited on the physical stick that drives it, so it has both as owners.
        """
        out: list[tuple[Badge, frozenset[str]]] = []
        for out_name, e in prof["sticks"].items():
            r = self.by_name[out_name + "_stick"].path.boundingRect()
            src = e["src"]
            tag = "∅" if src == "none" else ""             # a moved stick is an arrow, not a badge
            if e["inv_x"] or e["inv_y"]:
                tag += " " + ("⇄" if e["inv_x"] else "") + ("⇅" if e["inv_y"] else "")
            if tag.strip():
                owners = {out_name, *(("left", "right") if src == "both" else () if src == "none" else (src,))}
                out.append(((r.center().x(), r.top() - 12, tag.strip(), src == "none"), frozenset(n + "_stick" for n in owners)))
        for out_name in ("left", "right"):
            if out_name in prof["tuning"]:
                r = self.by_name[out_name + "_stick"].path.boundingRect()
                x = r.left() - 20 if out_name == "left" else r.right() + 20
                out.append(((x, r.center().y(), "∿", False), frozenset({out_name + "_stick"})))
        return out

    def _trigger_badges(self, prof: Profile) -> list[Badge]:
        """A DualSense trigger effect (and the game rumble on the triggers) next to the trigger, on the outside."""
        out: list[Badge] = []
        trig = prof.get("triggers", {})
        game_rv = (trig.get("rumble") or {}).get("on")
        for name in B.TRIGGERS:
            e = trig.get(name)
            tag = {"res": _("opór {n}"), "click": _("klik {n}"), "vib": _("drgania {n}"), "off": _("bez efektu")}.get(
                (e or {}).get("mode", ""), "").format(n=(e or {}).get("force", (e or {}).get("amp")))
            if game_rv:
                tag = (tag + " + " if tag else "") + _("wibr. gry")
            if tag:
                r = self.by_name[name].path.boundingRect()
                out.append((r.left() - 36 if name == "l2" else r.right() + 36, r.center().y() + 8, tag, "fx"))
        return out

    def _gyro_badges(self, prof: Profile) -> list[Badge]:
        """The gyro mode below the right stick (none while it is off)."""
        mode = prof["gyro"].get("mode", "off")
        if mode == "off":
            return []
        r = self.by_name["right_stick"].path.boundingRect()
        return [(r.center().x(), r.bottom() + 34, "gyro · mouse" if mode == "mouse" else "gyro → R", False)]

    # ---------- mouse ----------
    def _hit(self, pos: QPointF) -> str | None:
        """The name of the topmost part under a widget position (mapped back to drawing coordinates), or None."""
        pt = self._inv.map(QPointF(pos))
        return next((p.name for p in reversed(self.parts) if p.path.contains(pt)), None)

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        """Track the hovered part: update the cursor, tooltip and highlight."""
        name = self._hit(e.position())
        if self.test:
            self.setToolTip(f"{name.upper()}: {self.live[name]} / 255" if name in B.TRIGGERS else "")
        if name != self.hover:
            self.hover = name
            pointer = name and not self.test
            self.setCursor(Qt.CursorShape.PointingHandCursor if pointer else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, _e: QEvent) -> None:
        """The cursor left the widget: drop the hover highlight."""
        if self.hover is not None:
            self.hover = None
            self.update()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        """A left click on a part emits part_clicked (not in the Test view)."""
        if e.button() == Qt.MouseButton.LeftButton and not self.test:
            name = self._hit(e.position())
            if name:
                self.part_clicked.emit(name)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        """← / → : the previous / next part (highlighted as under the cursor), Enter / Space: pick."""
        k = e.key()
        if k in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            cur = self.hover if self.hover in NAV_ORDER else self.selected if self.selected in NAV_ORDER else None
            step = 1 if k == Qt.Key.Key_Right else -1
            i = NAV_ORDER.index(cur) + step if cur else (0 if step > 0 else -1)
            self.hover = NAV_ORDER[i % len(NAV_ORDER)]
            self.update()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.hover and not self.test:
            self.part_clicked.emit(self.hover)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e: QFocusEvent) -> None:
        """Repaint to show the focus frame."""
        super().focusInEvent(e)
        self.update()

    def focusOutEvent(self, e: QFocusEvent) -> None:
        """Drop the keyboard hover and repaint without the focus frame."""
        super().focusOutEvent(e)
        self.hover = None
        self.update()

    # ---------- drawing ----------
    def _transform(self) -> QTransform:
        """Pad space -> widget: centred and as large as fits, lifted into place while the pad fades in."""
        k = min((self.width() - 20) / VIEW_W, (self.height() - 6) / VIEW_H)
        rise = (1 - _smooth((self.t - self._appeared) / APPEAR_S)) * APPEAR_RISE
        tf = QTransform()
        tf.translate(self.width() / 2, self.height() / 2 + rise)
        tf.scale(k, k)
        tf.translate(-VIEW_CX, -VIEW_CY)
        return tf

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Paint the stage, the shell, the live parts, then the arrows and badges (or the Test overlay) and the bubble."""
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        self._stage(p)
        self._tf = self._transform()
        self._inv = self._tf.inverted()[0]
        p.setOpacity(_smooth((self.t - self._appeared) / APPEAR_S))
        p.setTransform(self._tf)
        # cached at 25 px steps, so that resizing does not re-render the shell on every frame
        width = max(100, round(1000 * self._tf.m11() * self.devicePixelRatioF() / 25) * 25)
        p.drawImage(QRectF(0, 0, A.SPACE_W, A.SPACE_H), A.static_layer(self.kind, width, width * 7 // 10))
        self._live(p)
        if self.test:
            self._test_overlay(p)
            return
        self._arrows(p)
        self._focus_ring(p)
        self._assign_overlay(p)
        for cx, cy, text, bad in self.shown_badges():
            self._badge(p, cx, cy, text, bad)
        self._bubble(p)

    def _live(self, p: QPainter) -> None:
        """The live state in the pad space (stick clicks are "l3" / "r3" there)."""
        pressed = {L3_OF.get(n, n) for n in self.live["on"]}
        (lx, ly), (rx, ry) = self.live["ls"], self.live["rs"]
        sticks = ((lx - 128) / 127, (ly - 128) / 127, (rx - 128) / 127, (ry - 128) / 127)
        live_parts.draw(p, self.kind, pressed, sticks, (self.live["l2"] / 255, self.live["r2"] / 255), self.t)

    def _control(self, name: str) -> QPointF:
        """Where an input or part sits in the pad space (a stick part is its stick click)."""
        return QPointF(*A.MODELS[self.kind].controls[L3_OF.get(name, name)])

    def _focus(self) -> str | None:
        """The input in focus: under the cursor / keyboard, else the one being edited (a stick part = its click)."""
        name = self.hover or self.selected
        return L3_OF.get(name, name) if name in self.by_name else None

    def _strength(self, link: arrows.Link, focus: str | None) -> float:
        """How strongly a link is drawn: dimmed when some other, remapped control is in focus."""
        if self.assign is not None:                       # the preview is the subject: the arrows already made step back
            return DIMMED * 0.8
        involved = set().union(*(arrows.involved(x) for x in self.links))
        return 1.0 if focus not in involved or focus in arrows.involved(link) else DIMMED

    def _label(self, link: arrows.Link) -> str:
        """The chip on an arrow: "L3 → R3", "✕ ⇄ ○"; a stick's movement is just "L → R"."""
        if link.dst is None:
            return ""
        if self.editing_aids and not self.show_all.isChecked() and self._focus() not in arrows.involved(link):
            return ""                                     # the chips under the stage name it; on the pad it would cover the drawing
        short = link.kind == "move"
        src, dst = (n[0].upper() if short else self.name_of(n) for n in (link.src, link.dst))
        return f"{src} {'⇄' if link.swap else '→'} {dst}"

    def _arrow_for(self, link: arrows.Link, grow: float, strength: float) -> tuple[arrows.Arrow, float]:
        """The arrow of a link (its destination is known) with the strength it is drawn at."""
        assert link.dst is not None
        arrow = arrows.Arrow(self._control(link.src), self._control(link.dst), link.colour, link.swap, grow, link.kind,
                             self._label(link))
        arrow.key = (link.src, link.dst)
        return arrow, strength

    def _build_arrows(self, focus: str | None) -> list[tuple[arrows.Arrow, float]]:
        """The arrows of the current links, each with its growth and drawing strength; removed ones fade out behind them."""
        out = []
        for link in self.shown_links():
            if link.dst is not None:
                born = self.born.get((link.src, link.dst))
                grow = 1.0 if born is None else _smooth((self.t - born) / GROW_S)
                out.append(self._arrow_for(link, grow, self._strength(link, focus)))
        for link, gone in self.dying.items() if self._only() is None else ():
            out.append(self._arrow_for(link, 1.0, self._strength(link, focus) * max(0.0, 1 - (self.t - gone) / arrows.FADE_S)))
        return out

    def _link_live(self, link: arrows.Link) -> bool:
        """Whether the source of a link is held / deflected right now (its dots run faster and the target lights up)."""
        on = self.live["on"]
        if link.kind == "move":
            return any(abs(v - 128) > LIVE_STICK for v in self.live["ls" if link.src == "left_stick" else "rs"])
        if link.src in ("l2", "r2"):
            return bool(self.live[link.src] > LIVE_TRIGGER)
        return link.src in on or (link.swap and link.dst in on)

    def _still_layer(self, focus: str | None) -> tuple[QImage, list[tuple[arrows.Arrow, float]]]:
        """The cached image of the arrows' still part, rebuilt when the links, the focus or the geometry change."""
        dpr = self.devicePixelRatioF()
        key = (self.kind, self.shown_links(), focus, self.show_all.isChecked(), self.editing_aids, self.assign is not None,
               self._tf, self.width(), self.height(), dpr)
        if self._arrow_cache is None or self._arrow_cache[0] != key:
            built = self._build_arrows(focus)
            img = QImage(round(self.width() * dpr), round(self.height() * dpr), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(0)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setTransform(self._tf)
            for arrow, strength in built:
                arrow.draw_still(q, strength)
            q.end()
            self._arrow_cache = (key, img, built)
        return self._arrow_cache[1], self._arrow_cache[2]

    def _arrows(self, p: QPainter) -> None:
        """Disabled bars, then the arrows: the still part from the cache, the moving part on top."""
        p.setPen(QPen(BAD, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for link in self.shown_links():
            if link.dst is None:
                c = self._control(link.src)
                p.drawLine(c + QPointF(-18, -18), c + QPointF(18, 18))
        focus = self._focus()
        self.born = {k: v for k, v in self.born.items() if self.t - v < GROW_S}
        self.dying = {k: v for k, v in self.dying.items() if self.t - v < arrows.FADE_S}
        if self.born or self.dying:                       # growing / fading: drawn directly, the shapes change every frame
            built = self._build_arrows(focus)
            for arrow, strength in built:
                arrow.draw_still(p, strength)
        else:
            img, built = self._still_layer(focus)
            p.save()
            p.resetTransform()
            p.drawImage(0, 0, img)
            p.restore()
        dt = min(0.1, max(0.0, self.t - self._flow_t))
        self._flow_t = self.t
        by_key = {(x.src, x.dst): x for x in self.links}
        for arrow, strength in built:
            key = arrow.key or ("", None)
            src_link = by_key.get(key)
            live = src_link is not None and self._link_live(src_link)
            flow = self._flow[key] = self._flow.get(key, 0.0) + dt * (1 + 3 * live)    # faster while held, never jumps
            arrow.draw_moving(p, flow, self.t, strength, live)

    def _focus_ring(self, p: QPainter) -> None:
        """A pulsing ring around the control in focus, dark under white so it shows on any shell."""
        focus = self._focus()
        if focus is None:
            return
        r = 39 + 3 * math.sin(self.t * 5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for colour, width in ((DARK, 9.0), (WHITE, 6.0 if self.hasFocus() else 3.5)):
            p.setPen(QPen(colour, width))
            p.drawEllipse(self._control(focus), r, r)

    def _tag(self, p: QPainter, at: QPointF, text: str, colour: QColor, below: bool) -> None:
        """A rounded label ("FROM ✕") above or below a control, in pad space."""
        p.setFont(T.ui_font(25, QFont.Weight.Bold))
        w = QFontMetricsF(p.font()).horizontalAdvance(text) + 30
        r = QRectF(at.x() - w / 2, at.y() + (49 if below else -91), w, 42)
        p.setPen(QPen(colour, 3))
        p.setBrush(QColor(T.BG))
        p.drawRoundedRect(r, 21, 21)
        p.setPen(QColor(T.FG))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def _assign_overlay(self, p: QPainter) -> None:
        """Step 2 of the Console remap: a dot on every control that can be the target, the FROM / TO labels and a preview arrow."""
        if self.assign is None:
            return
        src, cand = self.assign
        controls = A.MODELS[self.kind].controls
        p.setBrush(QColor(255, 255, 255, 25))
        p.setPen(QPen(QColor(255, 255, 255, 110), 3))
        for name, (x, y) in controls.items():
            if name not in (src, cand):
                p.drawEllipse(QPointF(x, y), 24, 24)
        a = QPointF(*controls[src])
        self._tag(p, a, _("OD") + "  " + self.name_of(src), WHITE, True)
        if not cand:                                      # disabled: the red bar, as on the finished remap
            p.setPen(QPen(BAD, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(a + QPointF(-18, -18), a + QPointF(18, 18))
            return
        if cand == src:
            return
        b = QPointF(*controls[cand])
        preview = arrows.Arrow(a, b, T.CYAN, False)
        preview.draw_still(p, 1.0)
        preview.draw_moving(p, self.t, self.t, 1.0)
        for colour, width in ((DARK, 13.0), (ACCENT, 6.0)):
            p.setPen(QPen(colour, width))
            p.setBrush(QColor(53, 214, 255, 40) if colour is ACCENT else Qt.BrushStyle.NoBrush)
            p.drawEllipse(b, 41, 41)
        self._tag(p, b, _("DO") + "  " + self.name_of(cand), ACCENT, False)

    def name_of(self, name: str) -> str:
        """An input as it is called on this pad; the D-pad has translated names, a stick part is the stick's movement."""
        if name in STICK_OF:
            return _(STICK_NAME[STICK_OF[name]])
        return _(B.LABELS[name]) if name in B.DIRS else A.MODELS[self.kind].names[name]

    def bubble_text(self) -> str:
        """The hover bubble: "X → Y" for a button; a stick says where its movement and its press go (separately)."""
        if self.hover is None or self.test:
            return ""
        remap = {x.src: x.dst for x in self.links}
        remap.update({x.dst: x.src for x in self.links if x.swap and x.dst is not None})
        if self.hover in L3_OF:
            press = L3_OF[self.hover]
            parts = [f"{self.name_of(n)}  →  {self.name_of(t) if (t := remap[n]) is not None else _('wyłączony')}"
                     for n in (self.hover, press) if n in remap]
            return "   ·   ".join(parts) if parts else self.by_name[self.hover].tip
        dst = remap.get(self.hover, self.hover)
        return f"{self.name_of(self.hover)}  →  {_('wyłączony') if dst is None else self.name_of(dst)}"

    def _bubble(self, p: QPainter) -> None:
        """The bubble above the hovered control, kept inside the widget."""
        text = self.bubble_text()
        if not text or self.hover is None:
            return
        c = self._tf.map(self._control(self.hover))
        p.resetTransform()
        p.setFont(T.ui_font(14, QFont.Weight.Bold))
        w = QFontMetricsF(p.font()).horizontalAdvance(text) + 28
        x = min(max(6.0, c.x() - w / 2), self.width() - w - 6)
        r = QRectF(x, max(6.0, c.y() - 70), w, 32)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#f4f6fb"))
        p.drawRoundedRect(r, 9, 9)
        p.setPen(QColor("#10131a"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def _test_overlay(self, p: QPainter) -> None:
        """The Test view: trigger travel in percent above them, fingers and the click on the touchpad (if the pad has one)."""
        for name in B.TRIGGERS:
            r = self.by_name[name].path.boundingRect()
            self._badge(p, r.center().x(), r.top() - 12, trigger_percent(self.live[name]), False)
        area = A.TOUCH_AREA.get(self.kind)
        if area is None:
            return
        fingers, click = self.touch_live
        if click:
            p.setPen(QPen(ACCENT, 4))
            p.setBrush(QColor(53, 214, 255, 50))
            p.drawRoundedRect(area, 20, 20)
            if click == TOUCH_CLICK_TWO:
                A.label(p, area.center(), "×2", 24, WHITE)
        for n, (x, y) in enumerate(fingers[:2]):
            pt = QPointF(area.left() + x / TOUCH_MAX_X * area.width(), area.top() + y / TOUCH_MAX_Y * area.height())
            p.setPen(QPen(WHITE, 2))
            p.setBrush(FINGER[n])
            p.drawEllipse(pt, 9, 9)

    def _stage(self, p: QPainter) -> None:
        """The rounded background with a glow; the border turns accent-coloured when the widget has focus."""
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        size = (r.width(), r.height())
        if self._stage_grad is None or self._stage_grad[0] != size:     # rebuilt only after a resize
            g = QRadialGradient(r.center(), r.width() * 0.55)
            g.setColorAt(0, QColor("#1d2640"))
            g.setColorAt(1, QColor("#10131c"))
            self._stage_grad = (size, g)
        p.setPen(QPen(ACCENT if self.hasFocus() else QColor(T.LINE), 1.5 if self.hasFocus() else 1))
        p.setBrush(self._stage_grad[1])
        p.drawRoundedRect(r, T.PC.r_panel, T.PC.r_panel)

    @staticmethod
    def _badge(p: QPainter, cx: float, cy: float, text: str, kind: bool | str) -> None:
        """A change badge: kind True = disabled (red), "fx" = trigger resistance (violet), otherwise the accent."""
        if not text:
            return
        p.setFont(T.ui_font(15, QFont.Weight.Bold))
        w = QFontMetricsF(p.font()).horizontalAdvance(text)
        r = QRectF(cx - w / 2 - 9, cy - 12, w + 18, 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(TRIG_FX if kind == "fx" else BAD if kind else ACCENT)
        p.drawRoundedRect(r, 12, 12)
        p.setPen(DARK)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
