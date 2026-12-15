"""Receiver: the window's right column panels - profile choice, selected pad part, game rumble, gyro and the list of changes.

On top only what changes most often (what a button does, where a stick comes from, trigger resistance); response tuning
(dead zones, curves) is in the collapsible "Advanced" section, opened by itself when something in it was changed.

The panels read and change the Editor (rx_editor) and tell the window with the `edited` signal that the profile changed
(the window refreshes the badges and the status, and sends the profile to the pad after a short delay).
"""
from collections.abc import Callable
from typing import Any, Final

from PySide6.QtCore import QRect, QSize, QStringListModel, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPaintEvent
from PySide6.QtWidgets import (QCheckBox, QCompleter, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QStackedWidget,
                               QStyle, QStyleOptionButton, QStylePainter, QToolButton, QVBoxLayout, QWidget)

import rx_buttons as B
import rx_fbcfg
import rx_status as ST
from proto import INTENSITY_MAX, RFX_GAIN_MAX, TRIG_AMP_MAX, TRIG_CLICK_MAX, TRIG_CLICK_MIN, TRIG_FORCE_MAX, TRIG_FREQ_MAX, TRIG_START_MAX
from rx_shape import FEEDBACK_LIMITS, RUMBLE_LIMITS
from rx_editor import GYRO_MODES, L3_OF, QUICK_GLYPHS, QUICK_VPAD, SHORT, STICK_NAME, STICK_OF, Editor, level_text
from rx_i18n import _
from rx_qt_style import px, set_prop
import rx_qt_tokens as T
from rx_qt_icons import icon
from rx_qt_gstick import TiltSection
from rx_gstick_io import runner
from rx_qt_widgets import (Collapsible, Columns, Combo, ConfirmButton, SliderRow, ToggleRow, button, input_items, label, left,
                           plain_tip, setting_row)

NONE = "__none"
# trigger effect mode -> (name, tooltip); "inherit" only in a game profile
FX_MODES = {
    "inherit": ("Jak w profilu pada", "W tej grze spust działa tak, jak ustawiono w profilu domyślnym pada."),
    "off": ("Wyłączony", "Spust bez efektu."),
    "res": ("Opór", "Stały opór od wybranego miejsca skoku, np. gaz i hamulec w wyścigach."),
    "click": ("Klik", "Opór narasta do wybranego punktu i puszcza z kliknięciem - jak spust broni."),
    "vib": ("Drgania", "Spust drga stale od wybranego miejsca skoku."),
}
FX_SLIDERS = {"res": ("start", "force"), "click": ("pos", "force"), "vib": ("start", "amp", "freq")}
RUMBLE_ON = {"inherit": "Jak w profilu pada", "on": "Włączona", "off": "Wyłączona"}
INHERIT_MAIN = "Jak w ustawieniach"         # the pad profile inherits from Settings -> Haptics and speaker (rx_fbcfg)
RUMBLE_KEY = {None: "inherit", True: "on", False: "off"}


def _of8(v: float) -> str:
    """Slider text for a value out of TRIG_FORCE_MAX, e.g. "5 / 8"."""
    return f"{round(v)} / {TRIG_FORCE_MAX}"


def targets() -> list[tuple[str, ...]]:
    """Choices of what a button can act as: every pad input (icon + name) and "disabled"."""
    return [*input_items(B.INPUTS, text=True), (NONE, _("— wyłączony —"))]   # icon + name: the choice is visible at once


def r3(v: float) -> float:
    """Round to 3 decimals (profile values are stored that way)."""
    return round(v, 3)


def _vbox(parent: QWidget | None = None, spacing: int = 6) -> QVBoxLayout:
    """A vertical layout without margins (on `parent` when given)."""
    lay = QVBoxLayout(parent)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    return lay


def scrolled(widget: QWidget) -> QScrollArea:
    """A panel in vertical scrolling (no frame) - the content may be taller than the window."""
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    if (lay := widget.layout()) is not None:
        lay.setContentsMargins(0, 2, 6, 0)       # room for the scroll bar; no gap on top: the section rail starts at the same height
    sa.setWidget(widget)
    return sa


QUICK_SHORT: Final = {"auto": "Auto", "ds5": "PS", "x360": "Xbox"}      # the cycle button's label (translated where shown)


GLYPHS: Final = QUICK_GLYPHS      # the face-button symbols that stand for PlayStation and Xbox (rx_editor)
GLYPH_GAP: Final = 5          # px between the symbols (and around the pad icon of "Auto")
AUTO_ICON: Final = 18         # px, the pad icon of "Auto"


class VpadCycle(QPushButton):
    """The quick virtual pad switch as one button: it shows the kind in use and a click moves to the next one.

    Three segments would not fit the narrow stage next to the editor panel, so the bar keeps one small button; the cycle
    order is ``QUICK_VPAD`` (auto -> PlayStation -> Xbox -> ...). PlayStation and Xbox are shown only by their four face
    buttons in colour (no manufacturer logos), "auto" by a pad icon and its name. The button paints that itself: the text
    stays the plain name (tests and the accessibility name read it) and the size is the widest kind's, so a click never
    moves the buttons beside it.
    """

    changed = Signal(str)

    def __init__(self) -> None:
        """Start on "like the pad"."""
        super().__init__()
        self.setProperty("small", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.kind = QUICK_VPAD[0]
        self.set(self.kind)
        self.clicked.connect(self._next)

    def set(self, kind: str) -> None:
        """Show ``kind`` without emitting."""
        self.kind = kind if kind in QUICK_VPAD else QUICK_VPAD[0]
        self.setText(_(QUICK_SHORT[self.kind]))
        self.update()

    def _next(self) -> None:
        """Move to the next kind and tell the owner."""
        self.set(QUICK_VPAD[(QUICK_VPAD.index(self.kind) + 1) % len(QUICK_VPAD)])
        self.changed.emit(self.kind)

    def _glyph_font(self) -> QFont:
        """The symbols' font: the button's own, bold and a little larger, as they carry the whole label."""
        font = QFont(self.font())
        font.setBold(True)
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() * 1.15)
        elif font.pixelSize() > 0:                 # a style sheet that sizes the font in pixels
            font.setPixelSize(round(font.pixelSize() * 1.15))
        return font

    def _glyph_width(self, kind: str) -> int:
        """Width of the symbols of ``kind`` with the gaps between them (0 for a kind without any)."""
        fm = QFontMetrics(self._glyph_font())
        glyphs = GLYPHS.get(kind, ())
        return int(sum(fm.horizontalAdvance(g) for g, _col in glyphs) + px(GLYPH_GAP) * max(0, len(glyphs) - 1))

    def _auto_width(self) -> int:
        """Width of the "Auto" label: the pad icon, a gap and the name."""
        return int(px(AUTO_ICON) + px(GLYPH_GAP) + self.fontMetrics().horizontalAdvance(_(QUICK_SHORT["auto"])))

    def sizeHint(self) -> QSize:
        """Wide enough for the widest kind (symbols or the "Auto" label), whichever one is shown."""
        base = super().sizeHint()
        content = max([self._auto_width(), *(self._glyph_width(k) for k in GLYPHS)])
        return QSize(content + px(24), base.height())

    def minimumSizeHint(self) -> QSize:
        """The same as the size hint: a clipped symbol would look like a bug."""
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:
        """The button's frame from the style, then the content centred: the pad icon and "Auto", or the coloured symbols only."""
        p = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.text = ""
        p.drawControl(QStyle.ControlElement.CE_PushButton, opt)
        if self.kind in GLYPHS:
            self._paint_glyphs(p)
        else:
            self._paint_auto(p)

    def _paint_glyphs(self, p: QStylePainter) -> None:
        """The four face-button symbols in their colours, centred, no name."""
        font = self._glyph_font()
        fm = QFontMetrics(font)
        p.setFont(font)
        x = (self.width() - self._glyph_width(self.kind)) // 2
        y = (self.height() + fm.ascent() - fm.descent()) // 2
        for g, colour in GLYPHS[self.kind]:
            p.setPen(QColor(colour))
            p.drawText(x, y, g)
            x += fm.horizontalAdvance(g) + px(GLYPH_GAP)

    def _paint_auto(self, p: QStylePainter) -> None:
        """The pad icon and "Auto" in the button's text colour."""
        fm = self.fontMetrics()
        name = _(QUICK_SHORT["auto"])
        size = px(AUTO_ICON)
        x = (self.width() - self._auto_width()) // 2
        icon("gamepad").paint(p, QRect(x, (self.height() - size) // 2, size, size))
        p.setFont(self.font())
        p.setPen(self.palette().buttonText().color())
        p.drawText(x + size + px(GLYPH_GAP), (self.height() + fm.ascent() - fm.descent()) // 2, name)


class ProfileBar(QWidget):
    """The pad's profile list (default + games), a new game profile and deleting."""

    selected = Signal(str)            # the key of the chosen profile
    create = Signal(str, bool)        # (program name, start from the current settings)
    delete = Signal()
    edit = Signal()                   # open the profile editor
    vpad_picked = Signal(str)         # the quick virtual pad switch: "auto" / "ds5" / "x360"

    def __init__(self) -> None:
        """Build one row: the profile combo, the quick Xbox / PlayStation switch, "+ Profile for a game" and delete.

        The new-profile form pops up over the window.
        """
        super().__init__()
        self._sig: tuple[tuple[str, str, bool], ...] | None = None
        self.recent: list[str] = []
        self.existing: set[str] = set()
        self.form_host: QWidget | None = None       # the widget the form floats over (the window), set by the window
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(px(T.PC.gap))
        self.combo = Combo()
        self.combo.setMinimumWidth(px(140))         # as wide as the longest profile name, never a sliver
        self.combo.setMaximumWidth(px(320))
        self.combo.changed.connect(lambda key: self.selected.emit(key))
        self.edit_btn = button(_("Edytuj"))
        self.edit_btn.setIcon(icon("edit"))
        self.edit_btn.setIconSize(QSize(px(16), px(16)))
        self.edit_btn.setToolTip(_("Otwiera edytor profilu: przyciski, spusty, gyro, wibracje, dostępność i lista zmian"))
        self.edit_btn.clicked.connect(self.edit)
        self.add = button(_("+ Profil dla gry"))
        self.add.setToolTip(_("Nowy profil dla gry"))
        self.add.clicked.connect(self._open_new)
        self.remove = ConfirmButton(_("Usuń"), _("Usunąć?"), small=True, iconic="trash",
                                    tip=_("Usuń") + " - " + _("Kasuje ten profil gry (drugie kliknięcie potwierdza)"))
        self.remove.confirmed.connect(self.delete)
        self.vpad = VpadCycle()
        self.vpad.setToolTip(_("Za jaki pad gra uważa ten profil: taki jak trzymany, PlayStation (DualSense) albo Xbox 360. "
                               "Klik przełącza po kolei. Zapisuje się od razu. Skrót na padzie: PS + ↑ (Xbox) / ↓ (jak pad), "
                               "gdy touchpad nie jest myszką."))
        self.vpad.changed.connect(self.vpad_picked)
        row.addWidget(self.combo)
        row.addWidget(self.edit_btn)
        row.addWidget(self.vpad)
        row.addWidget(self.add)
        row.addWidget(self.remove)
        self.info = ""                              # the profile's state line, shown as the combo's tooltip

        self._build_form()

    def _build_form(self) -> None:
        """The new-profile form: a program name with completion, "start from the current settings", Create / Cancel."""
        self.form = QFrame()
        self.form.setObjectName("row")
        fl = QVBoxLayout(self.form)
        fl.setContentsMargins(10, 8, 10, 10)
        fl.setSpacing(6)
        self.exe = QLineEdit()
        self.exe.setPlaceholderText("eldenring.exe")
        self.exe.setToolTip(_("Nazwa programu jak w Menedżerze zadań → Szczegóły"))
        self.completer_model = QStringListModel()
        completer = QCompleter(self.completer_model, self.exe)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.exe.setCompleter(completer)
        self.exe.returnPressed.connect(self._create)
        self.copy = QCheckBox(_("Zacznij od bieżących ustawień"))
        self.copy.setChecked(True)
        ok, cancel = button(_("Utwórz"), primary=True, small=True), button(_("Anuluj"), small=True)
        ok.clicked.connect(self._create)
        cancel.clicked.connect(self.close_new)
        btns = QHBoxLayout()
        btns.addWidget(ok)
        btns.addWidget(cancel)
        btns.addStretch(1)
        fl.addWidget(label(_("Program gry (jak w Menedżerze zadań → Szczegóły)"), "dim"))
        fl.addWidget(self.exe)
        fl.addWidget(self.copy)
        fl.addLayout(btns)
        self.form.hide()

    def reload(self, profiles: list[tuple[str, str, bool]], key: str, info: str, recent: list[str], vpad: str = "auto") -> None:
        """Profiles = [(key, name, in use)]; the list is rebuilt only when it changed (an open one is not closed).

        vpad: the quick switch's state for the profile shown (Editor.quick_vpad).
        """
        self.vpad.set(vpad)
        sig = tuple(profiles)
        if sig != self._sig:
            self._sig = sig
            self.combo.set_items([(k, n + ("  ●" if use else ""), "window" if B.is_game_key(k) else "gamepad") for k, n, use in profiles])
            for i in range(self.combo.count()):
                self.combo.setItemData(i, "", Qt.ItemDataRole.ToolTipRole)      # the icons' own tips would mislead here
        self.combo.set_data(key)
        self.remove.setVisible(B.is_game_key(key))
        self.info = info
        self.combo.setToolTip(_("● = profil teraz w użyciu") + ("\n" + info if info else ""))
        self.existing = {n for k, n, _ in profiles if B.is_game_key(k)}
        if recent != self.recent:
            self.recent = recent
            self.completer_model.setStringList(recent)

    def _open_new(self) -> None:
        """Show the new profile form, pre-filled with the most recent program that has no profile yet."""
        self.exe.setText(next((x for x in self.recent if x not in self.existing), ""))
        host = self.form_host
        if host is not None:                        # a floating form over the stage, above the "+ Profile" button
            self.form.setParent(host)
            self.form.setFixedWidth(px(340))
            self.form.adjustSize()
            at = self.add.mapTo(host, self.add.rect().topLeft())
            self.form.move(max(px(8), at.x() - px(190)), at.y() - self.form.height() - px(8))
            self.form.raise_()
        self.form.show()
        self.exe.setFocus()
        self.exe.selectAll()

    def _create(self) -> None:
        """Emit `create` with the typed program name and the copy-current-settings flag."""
        self.create.emit(self.exe.text(), self.copy.isChecked())

    def close_new(self) -> None:
        """Hide the new profile form."""
        self.form.hide()


class PartPage(QWidget):
    """The editor of the selected pad part: a button / D-pad direction, a trigger (with a curve) or a stick (target, inversion, curve)."""

    edited = Signal()

    def __init__(self, ed: Editor) -> None:
        """Stack three pages: a hint (nothing selected), a button / trigger page and a stick page."""
        super().__init__()
        self.ed = ed
        self.name: str | None = None
        self.stack = QStackedWidget()
        _vbox(self).addWidget(self.stack)
        self.stack.addWidget(self._hint_page())
        self.stack.addWidget(self._button_page())
        self.stack.addWidget(self._stick_page())

    @property
    def _part(self) -> str:
        """The selected part's name. The widgets that call this are only reachable while a part is selected."""
        assert self.name is not None
        return self.name

    # ---------- building ----------
    @staticmethod
    def _hint_page() -> QScrollArea:
        """The page shown while no part is selected."""
        w = QWidget()
        lay = _vbox(w)
        lay.addWidget(label(_("Kliknij przycisk, spust albo gałkę na rysunku pada, aby ją zremapować lub dostroić."), "dim", wrap=True))
        lay.addStretch(1)
        return scrolled(w)

    def _button_page(self) -> QScrollArea:
        """The page for a button or trigger.

        The target combo and reset; for L2 / R2 also the trigger effect and the response tuning.
        """
        w = QWidget()
        lay = _vbox(w)
        self.title = label("", "h2")
        lay.addWidget(self.title)
        self.dst = Combo(targets())
        self.dst.changed.connect(lambda v: self._set_button(self._part, v))
        lay.addWidget(setting_row(_("Działa jak"), self.dst))
        self.dflt = button(_("Domyślnie"))
        self.dflt.clicked.connect(lambda: self._reset_button(self._part))
        lay.addWidget(self.dflt)

        lay.addWidget(self._trigger_block())
        lay.addStretch(1)
        return scrolled(w)

    def _trigger_block(self) -> QWidget:
        """L2 / R2 only: the trigger effect and the (collapsed) response tuning (game rumble has its own tab: RumblePage)."""
        self.trig = QWidget()
        tl = _vbox(self.trig)
        tl.addSpacing(8)               # + the row spacing = the gap between sections
        head = label(_("EFEKT SPUSTU"), "h2")
        head.setToolTip(_("Gra przez DS4 nie ustawi efektów DualSense, więc robi to nadajnik. W profilu gry "
                          "„Jak w profilu pada” bierze ustawienie z profilu domyślnego."))
        tl.addWidget(head)
        self.fx_mode = Combo()
        self.fx_mode.changed.connect(lambda v: self._trigger_fx(mode=v))
        self.fx_row = setting_row(_("Efekt"), self.fx_mode)      # its tooltip describes the chosen effect (_show_fx)
        tl.addWidget(self.fx_row)
        self.fx = {
            "start": SliderRow(_("Od (skok spustu)"), 0, TRIG_START_MAX * 10, 10, "%", inline=True),
            "pos": SliderRow(_("Punkt kliku (skok spustu)"), TRIG_CLICK_MIN * 10, TRIG_CLICK_MAX * 10, 10, "%", inline=True),
            "force": SliderRow(_("Siła"), 1, TRIG_FORCE_MAX, 1, fmt=_of8, inline=True),
            "amp": SliderRow(_("Siła drgań"), 1, TRIG_AMP_MAX, 1, fmt=_of8, inline=True),
            "freq": SliderRow(_("Częstotliwość drgań"), 1, TRIG_FREQ_MAX, 1, fmt=lambda v: f"{round(v)} Hz", inline=True),
        }
        for k, row in self.fx.items():
            scale = 10 if k in ("start", "pos") else 1
            row.changed.connect(lambda v, k=k, sc=scale: self._trigger_fx(**{k: round(v / sc)}))
            tl.addWidget(row)
        self.fx_warn = label("", wrap=True)
        set_prop(self.fx_warn, "box", "true")
        tl.addWidget(self.fx_warn)
        self.tdz = SliderRow(_("Strefa martwa (ignoruj lekkie dotknięcia do)"), 0, 200, 1, inline=True)
        self.tmax = SliderRow(_("Pełne wciśnięcie od"), 55, 255, 1, inline=True)
        self.tdef = button(_("Domyślna reakcja"))
        self.tdz.changed.connect(lambda v: self._tune(self._part, dz=round(v)))
        self.tmax.changed.connect(lambda v: self._tune(self._part, max=round(v)))
        self.tdef.clicked.connect(lambda: self._reset_tuning(self._part))
        self.trig_adv = Collapsible(_("ZAAWANSOWANE: REAKCJA SPUSTU"), self.tdz, self.tmax, self.tdef)
        tl.addWidget(self.trig_adv)
        return self.trig

    def _stick_page(self) -> QScrollArea:
        """The page for a stick: the source stick, axis inversion, the stick-click target and the response tuning."""
        w = QWidget()
        lay = _vbox(w)
        self.stick_title = label("", "h2")
        lay.addWidget(self.stick_title)
        self.ssrc = Combo([(k, _(STICK_NAME[k])) for k in ("left", "right", "none")])
        self.ssrc.changed.connect(self._stick_target)
        lay.addWidget(setting_row(_("Ta gałka działa jak"), self.ssrc))
        self.invx, self.invy = ToggleRow(_("Odwróć X")), ToggleRow(_("Odwróć Y"))
        self.invx.toggled.connect(lambda on: self._stick(inv_x=on))
        self.invy.toggled.connect(lambda on: self._stick(inv_y=on))
        lay.addWidget(self.invx)
        lay.addWidget(self.invy)
        self.l3 = Combo(targets())
        self.l3.changed.connect(self._stick_click)
        self.l3_row = setting_row("", self.l3)                   # the caption names the stick's click (refresh)
        self.l3_caption = self.l3_row.findChild(QLabel)
        lay.addWidget(self.l3_row)
        self.dz = SliderRow(_("Strefa martwa"), 0, 50, 1, "%", inline=True)
        self.outer = SliderRow(_("Pełne wychylenie od"), 50, 100, 1, "%", inline=True)
        self.curve = SliderRow(_("Krzywa (powyżej 1 = dokładniejsze małe ruchy)"), 0.3, 3, 0.05, "x", inline=True)
        self.anti = SliderRow(_("Anty-strefa martwa (pokonuje strefę martwą gry)"), 0, 50, 1, "%", inline=True)
        self.dz.changed.connect(lambda v: self._tune(STICK_OF[self._part], dz=r3(v / 100)))
        self.outer.changed.connect(lambda v: self._tune(STICK_OF[self._part], outer=r3(v / 100)))
        self.curve.changed.connect(lambda v: self._tune(STICK_OF[self._part], curve=r3(v)))
        self.anti.changed.connect(lambda v: self._tune(STICK_OF[self._part], anti=r3(v / 100)))
        self.sdef = button(_("Domyślna reakcja"))
        self.sdef.clicked.connect(lambda: self._reset_tuning(STICK_OF[self._part]))
        self.stick_adv = Collapsible(_("ZAAWANSOWANE: REAKCJA GAŁKI"), self.dz, self.outer, self.curve, self.anti,
                                     self.sdef)
        lay.addSpacing(8)
        lay.addWidget(self.stick_adv)
        lay.addStretch(1)
        return scrolled(w)

    # ---------- changes ----------
    def _set_button(self, src: str, value: str) -> None:
        """Remap `src` to `value` (NONE = disabled) and report the edit."""
        self.ed.set_button(src, None if value == NONE else value)
        self.edited.emit()

    def _reset_button(self, src: str) -> None:
        """Restore the default mapping of `src`."""
        self.ed.clear_button(src)
        self.refresh()
        self.edited.emit()

    def _tune(self, name: str, **patch: Any) -> None:
        """Patch the response tuning of a part (dead zone, curve...)."""
        self.ed.set_tuning(name, **patch)
        self.edited.emit()

    def _reset_tuning(self, name: str) -> None:
        """Restore the default response of a part."""
        self.ed.clear_tuning(name)
        self.refresh()
        self.edited.emit()

    def _trigger_fx(self, **patch: Any) -> None:
        """Patch the trigger effect of the selected trigger; a mode change also re-shows the matching sliders."""
        if self.name in B.TRIGGERS:
            self.ed.set_trigger_fx(self.name, **patch)
            if "mode" in patch:
                self._show_fx(self.ed.trigger_fx(self.name))
            self.edited.emit()

    def _show_fx(self, fx: dict[str, Any]) -> None:
        """The sliders of the effect mode (the rest hidden) and the hint."""
        self.fx_row.setToolTip(plain_tip(_(FX_MODES[fx["mode"]][1])))
        shown = FX_SLIDERS.get(fx["mode"], ())
        for k, row in self.fx.items():
            row.setVisible(k in shown)
            row.set(fx[k] * (10 if k in ("start", "pos") else 1))
        self.update_caps()

    def _stick_target(self, target: str) -> None:
        """Make the selected physical stick act as `target` (one way: the other stick keeps working)."""
        if self.name is not None and self.name in STICK_OF:
            self.ed.set_stick_target(STICK_OF[self.name], target)
            self.refresh()                  # the inversion shown and the press row follow the stick
            self.edited.emit()

    def _stick_click(self, value: str) -> None:
        """The stick's press row; pointed at the other stick's press the stick goes with it (Editor.set_stick_click)."""
        self.ed.set_stick_click(STICK_OF[self._part], None if value == NONE else value)
        self.refresh()
        self.edited.emit()

    def _stick(self, **patch: Any) -> None:
        """Patch the inversion of the output that the selected physical stick drives (nothing when it drives none)."""
        if self.name is not None and self.name in STICK_OF:
            out = self.ed.stick_target(STICK_OF[self.name])
            if out != "none":
                self.ed.set_stick(out, **patch)
                self.edited.emit()

    # ---------- reading ----------
    def show_part(self, name: str | None) -> None:
        """Select a part (a button, trigger or stick name) and load it."""
        self.name = name
        self.refresh()

    def _target(self, src: str) -> str:
        """What `src` currently acts as, NONE when disabled."""
        t = self.ed.target_of(src)
        return NONE if t is None else t

    def refresh(self) -> None:
        """Load the selected part's values from the profile into the widgets (without triggering changes)."""
        name, ed = self.name, self.ed
        if name is None:
            self.stack.setCurrentIndex(0)
            return
        if name in STICK_OF:
            out = STICK_OF[name]
            target = ed.stick_target(out)
            e, t = ed.stick(out if target == "none" else target), ed.tuning(out)
            self.stick_title.setText(_(STICK_NAME[out]).upper())
            self.ssrc.set_data(target)
            for cb, on in ((self.invx, e["inv_x"]), (self.invy, e["inv_y"])):
                cb.blockSignals(True)
                cb.setChecked(on and target != "none")
                cb.setEnabled(target != "none")
                cb.blockSignals(False)
            assert self.l3_caption is not None
            self.l3_caption.setText(_("Wciśnięcie gałki ({b}) działa jak").format(b=SHORT[L3_OF[name]]))
            self.l3.set_data(self._target(L3_OF[name]))
            self.dz.set(t["dz"] * 100)
            self.outer.set(t["outer"] * 100)
            self.curve.set(t["curve"])
            self.anti.set(t["anti"] * 100)
            self.stick_adv.set_open(out in ed.prof["tuning"] or self.stick_adv.is_open())
            self.stack.setCurrentIndex(2)
            return
        trig = name in B.TRIGGERS
        self.title.setText(_(B.LABELS[name]).upper())
        self.dst.set_data(self._target(name))
        self.trig.setVisible(trig)
        if trig:
            t, fx = ed.tuning(name), ed.trigger_fx(name)
            self.tdz.set(t["dz"])
            self.tmax.set(t["max"])
            self.trig_adv.set_open(name in ed.prof["tuning"] or self.trig_adv.is_open())
            game = ed.is_game()
            self.fx_mode.set_items([(k, _(v[0])) for k, v in FX_MODES.items() if game or k != "inherit"])
            self.fx_mode.set_data(fx["mode"])
            self._show_fx(fx)
        self.stack.setCurrentIndex(1)

    def update_caps(self) -> None:
        """A warning under the trigger effects when this pad's sender will not apply them (every 400 ms from the window - a cheap read)."""
        text, level = ST.triggers_status(self.ed.slot) if self.name in B.TRIGGERS else ("", "")
        if text != self.fx_warn.text():
            self.fx_warn.setText(("⚠  " + text) if text else "")
        self.fx_warn.setVisible(bool(text))
        set_prop(self.fx_warn, "level", level)


def _pct(v: float) -> str:
    """A strength slider's value text."""
    return f"{round(v)}%"


FEEDBACK_ROWS: tuple[tuple[str, str, int, int, Callable[[float], str]], ...] = (
    ("vib", "Intensywność wibracji (rumble i haptyka)", 0, INTENSITY_MAX, lambda v: level_text(round(v))),
    ("trig", "Intensywność efektów spustów", 0, INTENSITY_MAX, lambda v: level_text(round(v))),
    ("haptics", "Siła haptyki gry (HD haptics)", *FEEDBACK_LIMITS["haptics"], _pct),
    ("speaker", "Głośność głośnika pada", *FEEDBACK_LIMITS["speaker"], _pct),
)


class OverrideRow(QWidget):
    """A profile's own value of one setting: a check box ("own value") and a slider; unchecked = inherited (shown greyed)."""

    changed = Signal(object)        # int = the profile's own value, None = inherited

    def __init__(self, caption: str, lo: int, hi: int, fmt: Callable[[float], str]) -> None:
        """Build the check box over the slider (steps of 1 for intensity levels, 5 for percentages)."""
        super().__init__()
        self.own = ToggleRow(caption)
        self.row = SliderRow(_("własna wartość"), lo, hi, 1 if hi <= INTENSITY_MAX else 5, fmt=fmt, inline=True)
        lay = _vbox(self)
        lay.setSpacing(4)
        lay.addWidget(self.own)
        lay.addWidget(self.row)
        self.own.toggled.connect(self._toggled)
        self.row.changed.connect(lambda v: self.changed.emit(round(v)))

    def show_value(self, own: int | None, inherited: int) -> None:
        """Show the profile's own value, or the inherited one with the slider disabled (no signals: loading is not an edit)."""
        self.own.blockSignals(True)
        self.own.setChecked(own is not None)
        self.own.blockSignals(False)
        self.row.set(inherited if own is None else own)
        self.row.setEnabled(own is not None)

    def _toggled(self, on: bool) -> None:
        """Own value on: it starts at what was inherited; off: the entry is removed."""
        self.row.setEnabled(on)
        self.changed.emit(round(self.row.value()) if on else None)


class RumblePage(QWidget):
    """The "Vibration" tab: game rumble on the triggers, the profile's feedback overrides and the kind of virtual pad."""

    edited = Signal()

    def __init__(self, ed: Editor) -> None:
        """Build the on / off combo (in a game profile also "as in the pad profile"), the two sliders and the hint."""
        super().__init__()
        self.ed = ed
        w = QWidget()
        lay = _vbox(w)
        _vbox(self).addWidget(scrolled(w))
        lay.addWidget(label(_("WIBRACJA Z GRY NA SPUSTACH"), "h2"))
        self.mode = Combo()
        self.mode.changed.connect(lambda v: self._set(on={"inherit": None, "on": True, "off": False}[v]))
        lay.addWidget(setting_row(_("Wibracja z gry"), self.mode, _(
            "Namiastka wibracji spustów: L2 drga jak duży silnik pada, R2 jak mały. Na czas wibracji "
            "zastępuje efekt spustu, po chwili ciszy efekt wraca. Wspólne dla L2 i R2.")))
        gain_lo, _hi, _d = RUMBLE_LIMITS["gain"]
        self.gain = SliderRow(_("Siła (względem wibracji pada)"), gain_lo, RFX_GAIN_MAX, 10, "%", inline=True)
        self.freq = SliderRow(_("Częstotliwość drgań"), 1, TRIG_FREQ_MAX, 1, fmt=lambda v: f"{round(v)} Hz", inline=True)
        self.gain.changed.connect(lambda v: self._set(gain=round(v)))
        self.freq.changed.connect(lambda v: self._set(freq=round(v)))
        lay.addWidget(self.gain)
        lay.addWidget(self.freq)
        self.warn = label("", wrap=True)
        set_prop(self.warn, "box", "true")
        lay.addWidget(self.warn)
        lay.addWidget(label(_("SIŁA W TYM PROFILU"), "h2"))
        self.fb_hint = label("", "dim", wrap=True)
        lay.addWidget(self.fb_hint)
        self.fb_rows = {name: OverrideRow(_(caption), lo, hi, fmt) for name, caption, lo, hi, fmt in FEEDBACK_ROWS}
        for name, row in self.fb_rows.items():
            row.changed.connect(lambda v, n=name: self._set_feedback(n, v))
            lay.addWidget(row)
        lay.addWidget(label(_("WIRTUALNY PAD"), "h2"))
        self.vpad = Combo()                     # the choices depend on the profile (a game profile can also inherit): see refresh
        self.vpad.changed.connect(self._set_vpad)
        lay.addWidget(setting_row(_("Gra widzi pada jako"), self.vpad, _(
            "Xbox 360 dla gier, które nie obsługują pada PlayStation (np. A Way Out): gra czyta wtedy pada wprost, z remapem, "
            "bez Steam Input. Nie ma wtedy efektów spustów, haptyki ani głośnika pada. Odbiornik przełącza pada, gdy gra "
            "jest na wierzchu, i trzyma go do jej zamknięcia. DualSense lub DualShock 4 ustawiają ten rodzaj niezależnie "
            "od trzymanego pada.")))
        lay.addStretch(1)

    def _set_vpad(self, value: str) -> None:
        """The virtual pad kind of this profile."""
        self.ed.set_vpad_kind(None if value == "inherit" else value)
        self.edited.emit()

    def _set_feedback(self, name: str, value: int | None) -> None:
        """A feedback override was switched on / off or moved; switching it off shows the inherited value again."""
        self.ed.set_feedback(name, value)
        if value is None:
            self._show_feedback()
        self.edited.emit()

    def _show_feedback(self) -> None:
        """Load the profile's feedback overrides; a value it does not set shows what it inherits (greyed)."""
        game = self.ed.is_game()
        for name, row in self.fb_rows.items():
            row.show_value(self.ed.feedback(name), rx_fbcfg.inherited(self.ed.slot, name, game))

    def _set(self, **patch: Any) -> None:
        """Patch the game rumble settings; switching it on / off shows / hides the sliders."""
        self.ed.set_rumble_fx(**patch)
        if "on" in patch:
            self._show(self.ed.rumble_fx())
        self.edited.emit()

    def _show(self, rv: dict[str, Any]) -> None:
        """Load the values into the sliders (without triggering changes); they are visible only while the rumble is on."""
        self.gain.set(rv["gain"])
        self.freq.set(rv["freq"])
        self.gain.setVisible(bool(rv["on"]))
        self.freq.setVisible(bool(rv["on"]))
        self.update_caps()

    def refresh(self) -> None:
        """Load the game rumble of the edited profile into the widgets."""
        rv = self.ed.rumble_fx()
        game = self.ed.is_game()
        self.mode.set_items([(k, _(v if game or k != "inherit" else INHERIT_MAIN)) for k, v in RUMBLE_ON.items()])
        self.mode.set_data(RUMBLE_KEY[rv["on"]])
        self._show(rv)
        self.fb_hint.setText(_("Bez „własnej” wartości profil gry bierze ją z profilu pada, a profil pada z Ustawień "
                               "(Haptyka i głośnik).") if game else
                             _("Bez „własnej” wartości działa ustawienie z Ustawień (Haptyka i głośnik). Profile gier mogą "
                               "je zmienić na czas gry."))
        self._show_feedback()
        self.vpad.set_items([*([("inherit", _("Jak w profilu pada"))] if game else []), ("auto", _("Jak fizyczny pad")),
                             *((k, n) for k, n in B.VPAD_NAMES.items())])
        self.vpad.set_data(self.ed.vpad_kind() or ("inherit" if game else "auto"))

    def update_caps(self) -> None:
        """A warning when this pad's sender will not apply the rumble (every 400 ms from the window - a cheap read)."""
        text, level = ST.triggers_status(self.ed.slot) if self.ed.rumble_fx()["on"] else ("", "")
        if text != self.warn.text():
            self.warn.setText(("⚠  " + text) if text else "")
        self.warn.setVisible(bool(text))
        set_prop(self.warn, "level", level)


class GyroPage(QWidget):
    """Aiming with the gyro: as the right stick (any game) or the mouse; when it is active and with what sensitivity."""

    edited = Signal()

    def __init__(self, ed: Editor) -> None:
        """Build the mode combo and the settings (activation, sensitivity, inversion, anti dead zone)."""
        super().__init__()
        self.ed = ed
        w = QWidget()
        lay = _vbox(w)
        _vbox(self).addWidget(scrolled(w))
        aim = QWidget()                     # the first category: aiming with the gyro (a collapsed section, like the tilt ones)
        al = _vbox(aim)
        al.setContentsMargins(0, 0, 0, 0)
        self.mode = Combo([(k, _(v)) for k, v in GYRO_MODES.items()])
        self.mode.changed.connect(lambda v: self._set(mode=v, relayout=True))
        self.mode_row = setting_row(_("Tryb"), self.mode, _("Obracaj padem, aby celować: jako prawa gałka (każda gra) albo jako mysz."))
        al.addWidget(self.mode_row)
        self.body = QWidget()
        bl = _vbox(self.body)
        self.hold = Combo([("always", _("Zawsze")), *input_items(B.INPUTS, text=True)])
        self.hold.changed.connect(lambda v: self._set(hold=v))
        bl.addWidget(setting_row(_("Aktywne (zawsze albo przy trzymanym przycisku)"), self.hold))
        self.sens = SliderRow(_("Czułość"), 0.1, 5, 0.05, "x", inline=True)
        self.sens.changed.connect(lambda v: self._set(sens=round(v, 2)))
        bl.addWidget(self.sens)
        self.invx, self.invy = ToggleRow(_("Odwróć w poziomie")), ToggleRow(_("Odwróć w pionie"))
        self.invx.toggled.connect(lambda on: self._set(inv_x=on))
        self.invy.toggled.connect(lambda on: self._set(inv_y=on))
        bl.addWidget(self.invx)
        bl.addWidget(self.invy)
        self.anti = SliderRow(_("Anty-strefa martwa (małe obroty też ruszają widokiem)"), 0, 50, 1, "%", inline=True)
        self.anti.changed.connect(lambda v: self._set(anti=r3(v / 100)))
        bl.addWidget(self.anti)
        self.live = label("", "dim")
        bl.addWidget(self.live)
        al.addWidget(self.body)
        self.aim_cat = Collapsible(_("CELOWANIE ŻYROSKOPEM"), aim)
        self.tilt = TiltSection()           # per pad, not per profile: the tilt of the pad as a stick (rx_gstick_io)
        self.tilt.changed.connect(lambda cfg: runner.set_config(self.ed.slot, cfg, save=False))   # live, no disk
        self.tilt.committed.connect(lambda slot, cfg: runner.set_config(slot, cfg))                # debounced write
        lay.addWidget(self.tilt)
        # two columns (the panel is wide on this tab): aiming and the basics on the left, the rest of the tilt on the right
        cols = Columns()                    # stacked into one column when the panel is narrow
        left_col, right_col = cols.left, cols.right
        for widget in (self.aim_cat, *self.tilt.cats[:2]):
            left_col.addWidget(widget)
        for widget in self.tilt.cats[2:]:
            right_col.addWidget(widget)
        left_col.addStretch(1)
        right_col.addStretch(1)
        lay.addWidget(cols)
        lay.addStretch(1)

    def _set(self, relayout: bool = False, **patch: Any) -> None:
        """Patch the gyro settings; relayout reloads the widgets (a mode change shows / hides parts)."""
        self.ed.set_gyro(**patch)
        if relayout:
            self.refresh()
        self.edited.emit()

    def refresh(self) -> None:
        """Load the gyro settings from the profile into the widgets (without triggering changes)."""
        g = self.ed.gyro()
        self.mode.set_data(g["mode"])
        on = g["mode"] != "off"
        self.body.setVisible(on)
        self.hold.set_data(g["hold"])
        self.sens.set(g["sens"])
        for cb, v in ((self.invx, g["inv_x"]), (self.invy, g["inv_y"])):
            cb.blockSignals(True)
            cb.setChecked(v)
            cb.blockSignals(False)
        self.anti.set(g["anti"] * 100)
        self.anti.setVisible(g["mode"] == "stick")
        self.tilt.set_slot(self.ed.slot)

    def set_live(self, in_use: bool, active: bool) -> None:
        """The row under the settings: whether the gyro reacts now (only for the profile in use)."""
        g = self.ed.gyro()
        if g["mode"] == "off":
            return
        if not in_use:
            text = _("Ten profil nie jest teraz używany.")
        elif active:
            text = _("● Gyro aktywne")
        else:
            text = _("Gyro nieaktywne") if g["hold"] == "always" else _("Gyro nieaktywne — przytrzymaj {b}").format(
                b=_(B.LABELS[g["hold"]]))
        self.live.setText(text)
        set_prop(self.live, "level", "ok" if in_use and active else "")


class ChangesPage(QWidget):
    """The list of changes against the defaults; × undoes one item, "Delete all" (2 clicks) - the whole profile."""

    undone = Signal()      # an item was undone - the window must refresh all panels

    def __init__(self, ed: Editor) -> None:
        """Build the scrollable list and the Delete all button."""
        super().__init__()
        self.ed = ed
        self._sig: tuple[str, ...] | None = None
        self.box = QWidget()
        self.lay = _vbox(self.box, 4)
        outer = _vbox(self, 8)
        outer.addWidget(scrolled(self.box), 1)
        self.reset = ConfirmButton(_("Usuń wszystkie"), _("Usunąć wszystkie?"), small=True)
        self.reset.setToolTip(_("Usuń wszystkie zmiany w tym profilu"))
        outer.addLayout(left(self.reset))

    def refresh(self) -> int:
        """-> the number of changes. Rows are rebuilt only when the list changed (a slider makes many changes a second)."""
        changes = self.ed.changes()
        sig = tuple(text for text, _ in changes)
        if sig != self._sig:
            self._sig = sig
            while self.lay.count():
                w = self.lay.takeAt(0).widget()
                if w:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()
            for text, undo in changes:
                self.lay.addWidget(self._row(text, undo))
            if not changes:
                self.lay.addWidget(label(_("Brak zmian - wszystko działa domyślnie."), "dim", wrap=True))
            self.lay.addStretch(1)
            self.reset.setVisible(bool(changes))
        return len(changes)

    def _row(self, text: str, undo: Callable[[], None]) -> QFrame:
        """One change row: its text and a × button that undoes it."""
        row = QFrame()
        row.setObjectName("row")
        hl = QHBoxLayout(row)
        hl.setContentsMargins(10, 5, 6, 5)
        hl.addWidget(label(text, wrap=True), 1)
        x = QToolButton()
        x.setText("×")
        x.setToolTip(_("Usuń tę zmianę"))
        x.setCursor(Qt.CursorShape.PointingHandCursor)
        x.clicked.connect(lambda: self._undo(undo))
        hl.addWidget(x)
        return row

    def _undo(self, undo: Callable[[], None]) -> None:
        """Run the undo of one item and tell the window to refresh everything."""
        undo()
        self.undone.emit()
