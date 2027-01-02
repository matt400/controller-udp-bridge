"""Receiver: the "these settings are for" bar at the top of the per-pad settings pages (light, vibration and sound).

One button for all pads and one for each known pad. The bar only chooses the entry ("*" = the defaults, or a pad key); the page
keeps the data and decides when an entry comes into being (a copy of the defaults, made on the first change).
"""
from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from rx_i18n import _
from rx_qt_form import Choice
from rx_qt_glyphs import KeyLabel
from rx_qt_style import px
from rx_qt_widgets import button, set_desc
from rx_settings import DEFAULT_PAD


class PadScope(QWidget):
    """Which settings entry the page edits: the one for all pads, or one pad's own."""

    changed = Signal(str)      # DEFAULT_PAD or a pad key: the entry the fields should show now (user action only)
    reset = Signal()           # the user wants the chosen pad to use the common settings again (its own entry is dropped)

    def __init__(self) -> None:
        """Only "all pads" until the pads are known."""
        super().__init__()
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(px(16))
        self.hint = KeyLabel("", "lead")
        self.hint.setProperty("note", True)
        self.drop = button(_("Usuń własne"))
        self.drop.setToolTip(_("Ten pad wróci do ustawień dla wszystkich padów"))
        self.drop.setProperty("cedits", True)
        self.drop.clicked.connect(self.reset)
        self._lay.addWidget(KeyLabel(_("Te ustawienia dotyczą:"), "name"))
        self._lay.addWidget(self.hint, 1)
        self._lay.addWidget(self.drop)
        self.pads = self._choice([])
        set_desc(self, _("Pad może mieć własne ustawienia."))
        self.show_state(False)

    def _choice(self, items: Sequence[tuple[str, str]]) -> Choice:
        """The buttons for the given pads, put in place of the old ones."""
        pads = Choice([(DEFAULT_PAD, _("Wszystkie pady")), *items], pad=16)
        pads.setProperty("on", "page")
        pads.setProperty("cview", True)                 # only chooses what the page shows: no unsaved change
        pads.setProperty("ccaption", _("Te ustawienia dotyczą"))
        pads.changed.connect(lambda key: self.changed.emit(str(key)))
        self._lay.insertWidget(1, pads)
        return pads

    def key(self) -> str:
        """The entry being edited: DEFAULT_PAD or a pad key."""
        return str(self.pads.value())

    def set_pads(self, items: Sequence[tuple[str, str]], key: str) -> None:
        """Replace the pads ((key, text) pairs) and choose ``key`` (an unknown one: all pads); emits no signals."""
        if [(k, b.raw) for k, b in self.pads.buttons.items()][1:] != list(items):
            self.pads.hide()
            self.pads.deleteLater()
            self.pads = self._choice(items)
        self.pads.set_data(key)

    def show_state(self, own: bool) -> None:
        """Say whose settings these are; ``own`` = the chosen pad has its own entry."""
        if self.key() == DEFAULT_PAD:
            text = _("Używają ich pady bez własnych ustawień.")
        else:
            text = _("Ten pad ma własne ustawienia.") if own else _("Używa wspólnych. Zmiana niżej da mu własne.")
        self.hint.setText(text)
        self.drop.setVisible(self.key() != DEFAULT_PAD and own)
