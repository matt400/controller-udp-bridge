"""Receiver window: what the page mixins of the settings window share."""
from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from rx_i18n import _
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QWidget

import rx_state as S
from rx_config import C
from rx_qt_sendercfg import SenderCfgPanel
from rx_settings import DEFAULT_PAD


class TabBase:
    """What the tab mixins of ConsoleSettings share: the per-pad scope memory and the host's members they call.

    The annotations declare the members of ConsoleSettings (the window class) that the tab code uses; the stubs exist for the
    type checker only (they must not shadow the real methods at run time: the mixins come first in the MRO).
    """

    _ui: QSettings | None                   # the main window's receiver_ui.ini (None without an owner window)
    save_btn: Any                           # the Save button, the signals below and the Sender tab: created / declared by the window
    restarting: bool                        # a backup was restored, the receiver restarts in a moment
    tabs: Any                               # the tab widget (the pairing bar opens the Security tab)
    saved: Any
    elevate: Any
    restart: Any
    sender_cfg: SenderCfgPanel
    sender_page: QWidget                    # the Sender page (the console mode page links to it)
    vpad_dll: Any                           # the Pads page's own DLL path: the Touchpad page checks that a DLL is there
    g_game_profiles: Any                    # controls of the general section (rx_qt_console_general) placed on other pages
    g_low_notify: Any
    g_stale: Any
    g_unplug: Any
    sec_key_btn: Any
    _cap_timer: QTimer

    if TYPE_CHECKING:
        def setProperty(self, name: str, value: object) -> bool:
            """QObject.setProperty of the window."""

        def _haptics_hm_state(self) -> None:
            """Grey the Haptics tab when HIDMaestro does not work."""

        def _haptics_enable(self) -> None:
            """Enable the haptics / speaker Test buttons for a connected pad."""

        def _touchpad_state(self) -> None:
            """Update the touchpad handling group of the Mouse tab."""

        def _status(self, text: str, level: str = "") -> None:
            """Show a message in the window's status line."""

        def _stop_capture(self) -> None:
            """Stop waiting for a pad button pick."""

    def _saved_scope(self, name: str, shown: str = DEFAULT_PAD) -> str:
        """The entry (DEFAULT_PAD or a pad key) the user picked last on a per-pad tab; `shown` without an owner window.

        Not the entry shown last: a picked pad that was away for one opening (the tab then shows the defaults) is selected again
        once it is back.
        """
        if self._ui is None:
            return shown
        return str(self._ui.value(name, DEFAULT_PAD)) or DEFAULT_PAD

    def _remember_scope(self, name: str, key: str) -> None:
        """Keep the entry the user picked in receiver_ui.ini, so the tab opens on it after a restart as well."""
        if self._ui is not None:
            self._ui.setValue(name, key)
            self._ui.sync()

    def _scope_items(self, remembered: Iterable[str]) -> list[tuple[str, str]]:
        """The pads for a PadScope list: connected ones first, then the saved ones that are not connected (no default entry)."""
        items: list[tuple[str, str]] = []
        known = {DEFAULT_PAD}
        for i in range(C.NUM_PADS):
            key = S.profile_key(i)
            if key not in known and S.pad_id[i] and (S.alive[i] or S.want[i].is_set()):
                known.add(key)
                items.append((key, _("Pad {n}").format(n=i + 1)))
        items += [(k, _("{key} (niepodłączony)").format(key=k[-5:])) for k in remembered if k not in known]
        return items
