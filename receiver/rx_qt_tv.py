"""Receiver: controlling the window with a pad in TV mode (full screen) - from the couch, no mouse.

Works only when the receiver window (or its Settings window) is active and in full screen; any connected
pad, physical buttons (before remapping). While PS is held these are PS shortcuts and navigation does nothing.

  D-pad up / down    previous / next element (focus); in an expanded list - the item
  D-pad left / right slider: the value, list: the previous / next item, tabs: the tab, pad drawing: the part;
                     elsewhere the same as up / down
  cross              click (button, check box), expand a list, choose a pad part; on a text box: the on-screen keyboard
                     (console mode, rx_qt_osk_own) - the D-pad only moves the focus over a text box, ←/→ still change a number
  circle             back: collapse a list, close a drawer (Bluetooth, shortcuts), close Settings, leave full screen
  L1 / R1            previous / next pad (the tiles on top)
In the Console layout (rx_qt_cshell) the same pad buttons drive its own screens instead: L1 / R1 tabs, L2 / R2 pads,
D-pad the rows, cross activates, circle goes back; PS + Options held 1.5 s returns to the PC layout. While a button is being
bound (Console remap) or picked as the console mode button (Settings) no pad controls the window.
An open Bluetooth drawer (the side menu icon: D-pad to it, cross) keeps the focus inside itself - the D-pad walks only over
its buttons (scan, device rows: Pair / Connect / Disconnect, Forget), circle closes it. In the shortcuts drawer
D-pad up / down scrolls the list.
In the Test view the tested pad does not control the window (its buttons are being tested); holding circle on it leaves the
test (in the Console layout: L1 + R1).
While pairing with the sender (Settings -> Security) no pad controls the window: the sequence is pressed on a pad.
A pad the on-screen keyboard holds (rx_osk) types instead: it does not control the window until the keyboard gives it back.
Without an HMAC key (fail-closed: anyone on the network could send pad packets) the pad reaches only the pairing controls -
the main window's pairing bar and the pairing block in Settings -> Security: D-pad moves between their buttons, cross
presses one, circle closes Settings; everything else in the window ignores the pad until the sender is paired.
A held direction repeats the step (after REPEAT_DELAY_S every REPEAT_EVERY_S).
"""
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider, QApplication, QComboBox, QScrollArea,
                               QTabBar, QWidget)

import rx_buttons as B
import rx_cnav
import rx_console
import rx_known as known
import rx_pairing
import rx_qt_osk_own
import rx_state as S
from rx_qt_number import NumberField
from rx_config import C, keyless
from rx_padstate import CENTER

if TYPE_CHECKING:
    from rx_qt import MainWindow

REPEAT_DELAY_S, REPEAT_EVERY_S = 0.40, 0.12
PAIR_SETTLE_S = 0.3                 # after a pairing: the press that ended it (its state may arrive after the outcome) is no navigation
DIRS = ("dpad_up", "dpad_down", "dpad_left", "dpad_right")
STICK_DIRS = ("stick_up", "stick_down", "stick_left", "stick_right")     # the left stick as directions (Console: pad button assignment)
STICK_NAV = 64                      # how far from the centre (of 0..255) the stick counts as a direction
ARROW = {"dpad_up": Qt.Key.Key_Up, "dpad_down": Qt.Key.Key_Down, "dpad_left": Qt.Key.Key_Left, "dpad_right": Qt.Key.Key_Right}


def _key(widget: QWidget, key: Qt.Key) -> None:
    """Send a key press and release of `key` to the widget."""
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        QApplication.sendEvent(widget, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier))


def _next_option(b: QAbstractButton, key: Qt.Key) -> bool:
    """Pick the neighbour of a button whose group allows one choice, as the arrow keys do; False when there is none that way."""
    group = b.group()
    if group is None or not group.exclusive() or not b.isChecked():
        return False
    _key(b, key)
    return QApplication.focusWidget() is not b


def _focusable(w: QWidget, root: QWidget, scope: QWidget | None = None) -> bool:
    """Whether widget w can take focus by Tab in window `root` (and, optionally, lies inside `scope`)."""
    return (w.window() is root and w.isVisible() and w.isEnabled()
            and bool(w.focusPolicy() & Qt.FocusPolicy.TabFocus) and (scope is None or scope.isAncestorOf(w)))


def move_focus(root: QWidget, forward: bool, scope: QWidget | None = None) -> QWidget | None:
    """Next / previous element in the focus chain of window `root` (like Tab), scrolling the panel so that it is visible.

    scope: only elements inside this widget (an open Bluetooth drawer).
    """
    start, focus = root, QApplication.focusWidget()
    if focus is not None and focus.window() is root:
        start = focus
    w = start
    for _ in range(20000):
        nxt = w.nextInFocusChain() if forward else w.previousInFocusChain()
        if nxt is None or nxt is start:      # around the whole chain (or a widget outside any chain)
            return None
        w = nxt
        if _focusable(w, root, scope):
            w.setFocus(Qt.FocusReason.TabFocusReason)
            sa, p = None, w.parentWidget()
            while p is not None and sa is None:
                sa = p if isinstance(p, QScrollArea) else None
                p = p.parentWidget()
            if sa is not None:
                sa.ensureWidgetVisible(w, 20, 40)
            found: QWidget = w
            return found
    return None


def stick_dirs(lx: int, ly: int) -> set[str]:
    """The directions the left stick is pushed in (raw 0..255 values, centre 128), as the names the Console layout acts on."""
    out: set[str] = set()
    if lx - CENTER >= STICK_NAV:
        out.add("stick_right")
    elif CENTER - lx >= STICK_NAV:
        out.add("stick_left")
    if ly - CENTER >= STICK_NAV:
        out.add("stick_down")
    elif CENTER - ly >= STICK_NAV:
        out.add("stick_up")
    return out


class PadNav:
    """Called from MainWindow.live_tick (30 Hz): press edges -> actions in the window."""

    def __init__(self, win: "MainWindow") -> None:
        """Navigate `win` (the main window); the Settings window is reached through win.settings_dlg."""
        self.win = win
        self.prev: frozenset[str] = frozenset()
        self.seen: list[frozenset[str]] = [frozenset()] * C.NUM_PADS    # what each pad held at the last step, navigating or not
        self.held: dict[str, float] = {}                 # direction -> time of the next repeat
        self.picking = False                             # the console mode button was being picked at the last step
        self.pairing = False                             # the pads answer a pairing, or ended one less than PAIR_SETTLE_S ago
        self.pair_until = 0.0
        self.back = rx_cnav.Hold(rx_cnav.PC_BACK, rx_cnav.PC_BACK_S)    # PS + Options held: the Console layout returns to PC

    def _pressed(self) -> frozenset[str]:
        """The set of pad inputs pressed now on all connected pads (raw, before remapping); the tested pad is skipped in the Test view."""
        out: set[str] = set()
        if self.pairing or self.win.listening or self.picking:
            return frozenset()         # the pairing sequence / a button to bind is being pressed on a pad: not navigation
        testing = self.win.view == "test"
        shell = getattr(self.win, "cshell", None)
        # the stick walks the pad's parts on the assignment screen only
        stick = shell is not None and self.win.ui_mode == "console" and shell.pane == "home" and shell.home_mode == "remap"
        for i in range(C.NUM_PADS):
            if testing and i == self.win.ed.slot:
                continue               # Test view: the tested pad does not control the window (exit: hold circle, Console: L1 + R1)
            if S.alive[i] and not S.states[i].osk:      # a pad the on-screen keyboard holds types, it does not navigate
                raw = S.states[i].raw
                out |= B.pressed_inputs(*raw)
                if stick:
                    out |= stick_dirs(*S.states[i].rawst[:2])
        return frozenset(out)

    def arm(self) -> list[frozenset[str]]:
        """Remember what every pad holds now; return what they held before.

        Read from all pads at every step, also from those that do not control the window at the moment (binding a button, pairing, the
        Test view, another window in front): a button pressed for that and still held afterwards must not act on the window.
        """
        before = self.seen
        self.seen = [frozenset(B.pressed_inputs(*S.states[i].raw) | stick_dirs(*S.states[i].rawst[:2])) if S.alive[i] else frozenset()
                     for i in range(C.NUM_PADS)]
        return before

    def _follow_pairing(self, now: float) -> None:
        """Whether the pads answer a pairing, or ended one a moment ago."""
        if rx_pairing.active():
            self.pair_until = now + PAIR_SETTLE_S
        self.pairing = now < self.pair_until

    def _stale(self, name: str, before: list[frozenset[str]]) -> bool:
        """Whether `name` is only held on, not pressed: every pad that holds it now already held it at the previous step."""
        holding = [i for i, inputs in enumerate(self.seen) if name in inputs]
        return bool(holding) and all(name in before[i] for i in holding)

    def target(self) -> QWidget | None:
        """The active window being controlled (the main one or Settings), or None."""
        win = self.win
        if not (win.isVisible() and (win.fullscreen() or win.ui_mode == "console")):
            return None
        active = QApplication.activeWindow()
        return active if active is not None and active in (win, win.settings_dlg) else None

    def tick(self, now: float) -> None:
        """One navigation step.

        Compute the new press edges against the previous state, drop released directions from the repeat table, act on every
        new press and repeat the held directions when their time comes.
        """
        root = self.target()
        before = self.arm()
        self._follow_pairing(now)
        if root is None:               # nothing to control; `seen` still follows the pads, so a held button is no press later
            self.prev = frozenset()
            self.held.clear()
            return
        # the network thread ends the pick before this step sees the press: that press is still the answer, not navigation
        was_picking, picking = self.picking, rx_console.ctl is not None and rx_console.ctl.capturing()
        self.picking = was_picking or picking
        pressed = self._pressed()
        self.picking = picking
        prev, self.prev = self.prev, pressed
        if self.win.ui_mode != "console":
            self.back.reset()
        elif not rx_pairing.active() and keyless():     # no key = nothing to do here but pair: the PC layout has the pairing bar
            # (a running pairing stays here: its new key counts as none until the last sequence, which this layout's card shows)
            self.win.set_ui_mode("pc")
        elif self.back.update(pressed, now):
            self.win.set_ui_mode("pc")                    # the shortcut that works on every Console screen
            return
        if "ps" in pressed:            # PS + button is a shortcut (profile, sensitivity...) - not navigation
            self.held.clear()
            return
        # prev also contains buttons held together with PS: releasing PS before the D-pad / cross is not a new press
        # (otherwise PS + right would change the profile and at once move the focus in the window)
        new = [name for name in pressed - prev if not self._stale(name, before)]
        for d in list(self.held):
            if d not in pressed:
                del self.held[d]
        for name in new:
            if name in DIRS or name in STICK_DIRS:
                self.held[name] = now + REPEAT_DELAY_S
            self.act(root, name)
        for d, t in list(self.held.items()):
            if now >= t:
                self.held[d] = now + REPEAT_EVERY_S
                self.act(root, d)

    def act(self, root: QWidget, name: str) -> None:
        """Perform one pad input as a UI action.

        With an open popup it is translated to keys; otherwise D-pad moves the focus (or changes a slider / combo / tab),
        cross activates, circle goes back and L1 / R1 switch the pad.
        """
        if keyless():
            self._act_keyless(root, name)
            return
        if root is self.win and self.win.ui_mode == "console":
            self.win.cshell.pad_input(name)                   # the Console layout has its own rows, not a focus chain
            return
        popup = QApplication.activePopupWidget()
        if popup is not None:                                   # an expanded list: arrows, cross selects, circle collapses
            w = popup.focusWidget() or popup
            key = ARROW.get(name) or {"cross": Qt.Key.Key_Return, "circle": Qt.Key.Key_Escape}.get(name)
            if key is not None:
                _key(w, key)
            return
        fw = QApplication.focusWidget()
        fw = fw if fw is not None and fw.window() is root else None
        scope = self.scope(root)
        if scope is not None and fw is not None and not scope.isAncestorOf(fw):
            fw = None                                           # focus is outside the drawer - cross does not click underneath it
        if name in DIRS:
            self._direction(root, fw, name, scope)
        elif name == "cross":
            self._activate(fw)
        elif name == "circle":
            self._back(root, scope)
        elif name in ("l1", "r1") and root is self.win and scope is None:
            self.step_pad(-1 if name == "l1" else 1)

    def pairing_scope(self, root: QWidget) -> QWidget | None:
        """The pairing controls of the active window (the bar of the main window, the block in Settings), or None when hidden."""
        w: QWidget | None = self.win.pair_bar if root is self.win else getattr(root, "pair_group", None)
        return w if w is not None and w.isVisible() else None

    def _act_keyless(self, root: QWidget, name: str) -> None:
        """One pad input without an HMAC key: only the pairing controls answer (see the module docstring)."""
        if name == "circle":
            if root is not self.win:
                root.close()                                    # Settings: closing it only cancels a pairing
            return
        scope = self.pairing_scope(root)
        if scope is None or QApplication.activePopupWidget() is not None:
            return
        fw = QApplication.focusWidget()
        inside = fw is not None and fw.window() is root and scope.isAncestorOf(fw)
        if name in DIRS or (name == "cross" and not inside):
            move_focus(root, name in ("dpad_down", "dpad_right", "cross"), scope)   # cross first focuses the pairing button
        elif name == "cross" and isinstance(fw, QAbstractButton):
            fw.click()

    def scope(self, root: QWidget) -> QWidget | None:
        """The open drawer over the window (Bluetooth, shortcuts) that keeps the focus, or None."""
        if root is not self.win:
            return None
        return next((s for d in self.win.drawers if (s := d.focus_scope()) is not None), None)

    def _direction(self, root: QWidget, fw: QWidget | None, name: str, scope: QWidget | None = None) -> None:
        """A D-pad direction.

        Left / right adjust sliders, tabs, the pad drawing, number fields, combo boxes and a row of options (only the chosen one of
        those can be reached by Tab); up / down go through the settings categories, item views and shortcut lists;
        everything else (and the edges) moves the focus in the focus chain.
        """
        side = name in ("dpad_left", "dpad_right")
        from rx_qt_pad import PadView
        if side and isinstance(fw, (QAbstractSlider, QTabBar, PadView)):
            _key(fw, ARROW[name])
            return
        if side and isinstance(fw, NumberField):
            fw.step_by(1 if name == "dpad_right" else -1)
            return
        if side and isinstance(fw, QComboBox) and fw.count():
            i = max(0, min(fw.count() - 1, fw.currentIndex() + (1 if name == "dpad_right" else -1)))
            if i != fw.currentIndex():
                fw.setCurrentIndex(i)
                fw.activated.emit(i)
            return
        if isinstance(fw, QAbstractButton) and (side or fw.property("nav")) and _next_option(fw, ARROW[name]):
            return
        if isinstance(fw, QAbstractItemView) and not side:
            _key(fw, ARROW[name])
            return
        if isinstance(fw, QScrollArea) and not side:        # shortcut list: scrolling, at the edge the focus moves on
            bar = fw.verticalScrollBar()
            if bar.value() != (bar.minimum() if name == "dpad_up" else bar.maximum()):
                bar.setValue(bar.value() + (bar.singleStep() * 4 if name == "dpad_down" else -bar.singleStep() * 4))
                return
        move_focus(root, name in ("dpad_down", "dpad_right"), scope)

    @staticmethod
    def _activate(fw: QWidget | None) -> None:
        """Cross: click a button, open a combo box, activate the pad drawing or open the on-screen keyboard for a text box."""
        from rx_qt_pad import PadView
        if rx_qt_osk_own.text_field(fw) is not None:
            rx_qt_osk_own.arm(fw)
        elif isinstance(fw, QAbstractButton):
            fw.click()
        elif isinstance(fw, QComboBox):
            fw.showPopup()
        elif isinstance(fw, PadView):
            _key(fw, Qt.Key.Key_Return)

    def _back(self, root: QWidget, scope: QWidget | None = None) -> None:
        """Circle: close the open drawer, else close Settings, else leave full screen."""
        if scope is not None:
            scope.close_drawer()                                # Bluetooth / shortcuts drawer
        elif root is not self.win:
            root.close()                                        # Settings
        else:
            self.win.set_fullscreen(False)

    def pads(self) -> list[int]:
        """The slots with a pad, also an offline one (its profile can be edited); an empty slot of a fixed strip is left out."""
        return [i for i in range(len(self.win.cards)) if known.shown(i)]

    def step_pad(self, step: int) -> None:
        """Select the previous / next slot with a pad (wraps to the first / last when there is none further)."""
        win = self.win
        live = self.pads() or list(range(len(win.cards)))
        cur = win.ed.slot
        later = [i for i in live if (i - cur) * step > 0]
        nxt = (min(later, key=lambda i: abs(i - cur)) if later else (live[0] if step > 0 else live[-1]))
        win.select_pad(nxt)
