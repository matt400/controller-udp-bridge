"""Receiver window: the Updates and backups page, and the Network and security page (with pairing) of the settings window."""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

from rx_i18n import _
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

import pairing
import rx_backup
import rx_pairing
import rx_security
import rx_update
import rx_winapi
from rx_config import keyless
from rx_backup import Backup
from rx_qt_console_util import TabBase
from rx_qt_form import Card, Fold, Row, page_body, section, stack
from rx_qt_glyphs import KeyLabel
from rx_qt_icons import pixmap
from rx_qt_style import px, set_prop
from rx_qt_widgets import ConfirmButton, button, label


RESTORE_RESTART_MS = 1500     # after restoring a backup: the message is visible this long, then the receiver restarts
PAIR_POLL_MS = 150            # the pairing block follows rx_pairing this often while a session runs
SAFETY_REFRESH_MS = 1000        # how often the open settings re-check the findings and whether pairing can start
PAIR_ICON_PX = 34
# the sequence buttons (pairing.SAS_BITS, in that order) -> the icons of rx_qt_icons
PAIR_KIND_NAMES = {rx_pairing.XBOX: "Xbox", rx_pairing.NINTENDO: "Switch"}   # an unknown pad's label is a direction: no name
PAIR_ICONS = dict(zip(pairing.SAS_BITS, ("cross", "circle", "triangle", "square", "l1", "r1"), strict=True))


def _arm_names() -> str:
    """The arming buttons of the connected pads: "Create + Options", or for several kinds "... (DualSense) / View + Menu (Xbox)"."""
    layouts = rx_pairing.pad_layouts()
    if len(layouts) == 1:
        return rx_pairing.ARM_LABELS[layouts[0]]
    names = {rx_pairing.DUALSENSE: "DualSense", rx_pairing.DS4: "DS4", rx_pairing.XBOX: "Xbox", rx_pairing.NINTENDO: "Switch",
             rx_pairing.GENERIC: _("inny pad")}
    return " / ".join(f"{rx_pairing.ARM_LABELS[k]} ({names[k]})" for k in layouts)


def _pair_refusal_text(why: str) -> str:
    """Why the Pair button is disabled (rx_pairing.refusal)."""
    return {"fixed": _("Klucz jest ustawiony w konfiguracji receivera (key / --key / PADKEY) - parowanie go nie zastępuje."),
            "disabled": _("Parowanie jest wyłączone (pair_file = \"\" w receiver.toml)."),
            "offline": _("Nadajnik jest offline - parowanie zadziała, gdy się połączy."),
            "recent": _("Nadajnik dopiero się połączył - parowanie będzie możliwe za kilka sekund."),
            "no_pad": _("Najpierw połącz pad z nadajnikiem - sekwencję wciska się na padzie.")}.get(why, "")


def _pair_failure_text(code: int) -> str:
    """The text of a failed pairing (a PAIR_* status from the sender, or rx_pairing.NO_REPLY)."""
    return {rx_pairing.NO_REPLY: _("Nadajnik nie odpowiada na parowanie - zaktualizuj go (przycisk Aktualizuj) i spróbuj ponownie."),
            rx_pairing.CHALLENGE_WRONG: _("Zły przycisk sekwencji receivera - klucz odrzucony. Sparuj jeszcze raz (jeśli nic nie "
                                          "wciskałeś, ktoś w sieci podszywał się pod nadajnik)."),
            pairing.PAIR_WRONG: _("Zły przycisk - parowanie przerwane. Spróbuj jeszcze raz."),
            pairing.PAIR_TIMEOUT: _("Czas minął - spróbuj jeszcze raz."),
            pairing.PAIR_FIXED_KEY: _("Nadajnik ma klucz w konfiguracji (sender.toml / --key / PADKEY) - parowanie go nie "
                                      "zastępuje. Usuń go tam albo wpisz ten sam klucz w receiverze."),
            pairing.PAIR_SAVE_FAILED: _("Nadajnik nie mógł zapisać klucza (pair_file) - sprawdź jego log."),
            pairing.PAIR_CANCELLED: _("Parowanie przerwane w nadajniku (pad się rozłączył, zaczęto ponownie albo z innego okna)."),
            pairing.PAIR_DISABLED: _("Parowanie jest wyłączone w nadajniku (pair_file = \"\" w sender.toml)."),
            pairing.PAIR_BUSY: _("Za dużo prób parowania w krótkim czasie - spróbuj ponownie za 2 minuty."),
            pairing.PAIR_IN_USE: _("Nadajnik paruje się już z innym oknem - spróbuj ponownie za chwilę.")}.get(
        code, _("Parowanie nie powiodło się."))

def _backup_reason(b: Backup) -> str:
    """Where a backup came from: an update (old -> new version), before restoring another, manual."""
    if b.reason == "update":
        ver = f"{b.commit} → {b.new}" if b.commit and b.new else b.commit or b.new
        return _("przed aktualizacją") + (f" ({ver})" if ver else "")
    return _("przed przywróceniem kopii") if b.reason == "restore" else _("zrobiona ręcznie")


class SafetyTabs(TabBase):
    """The Updates and backups page and the Network and security page."""

    net_page: QWidget
    console_page: QWidget
    g_channel: Any
    backup_list: QWidget

    if TYPE_CHECKING:
        def _network_fold(self) -> Fold:
            """The ports and addresses (rx_qt_console_general)."""

    def _updates_page(self) -> QWidget:
        """Where updates come from on both sides, and the copies of the settings."""
        self.backup_rows = QVBoxLayout()
        self.backup_rows.setContentsMargins(0, 0, 0, 0)
        self.backup_rows.setSpacing(px(8))
        now = button(_("Zrób kopię"))
        now.clicked.connect(self._backup_now)
        self.backup_pick = button(_("Wybierz kopię"))
        self.backup_pick.setProperty("cskip", True)        # the Console layout lists the copies right away
        self.backup_pick.clicked.connect(lambda: self._show_backups(self.backup_list.isHidden()))
        host = QWidget()
        host.setLayout(self.backup_rows)
        self.backup_list = Card(host)
        self.backup_list.hide()
        copies = section(_("Kopie ustawień"),
                         Row(_("Nowa kopia"), _("Przed każdą aktualizacją robi się sama."), now),
                         Row(_("Przywróć z kopii"), _("Zastąpi obecne ustawienia i uruchomi program ponownie."), self.backup_pick))
        return page_body(_("Aktualizacje i kopie"), _("Wersje obu części programu i powrót do wcześniejszych ustawień."),
                         section(_("Aktualizacje"),
                                 Row(_("Ten komputer"), _("Sprawdzone: tylko podpisane wydania. Najnowsze: bez sprawdzania podpisu."),
                                     self.g_channel),
                                 self.sender_cfg.rows["update_channel"].widget),
                         stack(10, copies, self.backup_list))

    def _show_backups(self, on: bool) -> None:
        """Open or close the list of copies."""
        self.backup_list.setVisible(on)
        self.backup_pick.setText(_("Gotowe") if on else _("Wybierz kopię"))

    def _load_backups(self) -> None:
        """The list of backups from the newest: the date, where it came from, the files; "Restore" needs a second click."""
        while self.backup_rows.count():
            w = self.backup_rows.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        backups = rx_backup.list_backups()
        if not backups:
            self.backup_rows.addWidget(label(_("Nie ma jeszcze żadnej kopii."), "dim"))
        for b in backups:
            self.backup_rows.addWidget(self._backup_row(b))

    def _backup_row(self, b: Backup) -> QWidget:
        """One copy: its time and origin, and a Restore button that needs a confirming click."""
        restore = ConfirmButton(_("Przywróć"), _("Przywrócić?"))
        restore.setProperty("ckey", b.name)            # the Console layout: which of the rows called "Restore" it is
        restore.confirmed.connect(lambda name=b.name: self._restore(name))
        return Row(rx_backup.describe_time(b.time), _backup_reason(b), restore)

    def _backup_now(self) -> None:
        """Make a manual backup and refresh the list."""
        try:
            b = rx_backup.create("manual", rx_update.version()[0] or "")
        except OSError as e:
            self._status(_("Nie udało się zrobić kopii: {err}").format(err=e), "bad")
            return
        self._load_backups()
        self._status(_("✓ Kopia zapisana.") if b else _("Nie ma jeszcze plików ustawień do skopiowania."),
                     "ok" if b else "warn")

    def _restore(self, name: str) -> None:
        """Restore a backup; on success disable Save and restart the receiver shortly (a second click before that does nothing)."""
        if self.restarting:
            return
        ok, msg = rx_backup.restore(name, rx_update.version()[0] or "")
        self._status(("✓ " if ok else "") + msg, "ok" if ok else "bad")
        self._load_backups()
        if ok:
            self._stop_capture()
            self.restarting = True
            self.save_btn.setEnabled(False)       # Save before the restart would overwrite the files just restored
            QTimer.singleShot(RESTORE_RESTART_MS, self.saved.emit)   # the settings are read at startup

    def _network_page(self) -> QWidget:
        """The link with the sender, the program's folder, and the addresses (folded); what is wrong is said on top."""
        self.sec_now = KeyLabel("", "lead")
        set_prop(self.sec_now, "level", "warn")
        self.sec_harden = button(_("Zabezpiecz"))
        self.sec_harden.clicked.connect(self._sec_harden)
        self.sec_row = Row(_("Folder programu"), "", self.sec_harden)
        fold = self._network_fold()
        self.sec_key_btn.clicked.connect(self._sec_key)
        self.net_fold = fold
        self.pair_btn = button(_("Sparuj"))
        self.pair_btn.clicked.connect(self._pair_start)
        self.pair_row = Row(_("Połączenie z nadajnikiem"), "", self.pair_btn)
        self.pair_steps = self._pair_steps()
        self.pair_group = stack(0, self.pair_row, self.pair_steps)     # all a pad reaches without a key (rx_qt_tv.PadNav)
        page = page_body(_("Sieć i bezpieczeństwo"), _("Kto może sterować tym komputerem i przez jaką sieć."), self.sec_now,
                         section(_("Nadajnik"), self.pair_group, self.sec_row), fold)
        self._sec_state()                       # only now: a label shown before it has a parent would open as a window
        self._pair_state()
        return page

    def _pair_steps(self) -> QWidget:
        """What shows while a pairing runs: what to do on the pad, the sequence as button icons, the progress, Cancel."""
        self.pair_cancel = button(_("Przerwij"))
        self.pair_cancel.clicked.connect(self._pair_stop)
        self.pair_text = KeyLabel("", "name")
        self.pair_arm = QWidget()
        arm = QHBoxLayout(self.pair_arm)
        arm.setContentsMargins(0, 0, 0, 0)
        arm.setSpacing(px(6))
        self.pair_arm_icons = [self._pair_icon(name) for name in ("share", "options")]   # PlayStation pads only
        for w in self.pair_arm_icons:
            arm.addWidget(w)
        arm.addWidget(label(_("przytrzymaj razem, aż pad mrugnie na niebiesko"), "dim"))
        arm.addStretch(1)
        self.pair_seq = QWidget()
        self.pair_seq_row = QHBoxLayout(self.pair_seq)
        self.pair_seq_row.setContentsMargins(0, 0, 0, 0)
        self.pair_seq_row.setSpacing(10)
        self._pair_shown: tuple[tuple[int, ...], int, tuple[str, ...]] | None = None
        self._pair_timer = QTimer(self, interval=PAIR_POLL_MS)
        self._pair_timer.timeout.connect(self._pair_state)
        self._safety_timer = QTimer(self, interval=SAFETY_REFRESH_MS)     # runs while the settings are open (reload / showEvent)
        self._safety_timer.timeout.connect(self._safety_state)
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, px(12), 0, px(12))
        lay.setSpacing(px(10))
        for w in (self.pair_text, self.pair_arm, self.pair_seq):
            lay.addWidget(w)
        lay.addWidget(self.pair_cancel, 0, Qt.AlignmentFlag.AlignLeft)
        return box

    @staticmethod
    def _pair_icon(name: str, done: bool = False) -> QLabel:
        """One button icon of the pairing block (a pressed one is dimmed)."""
        lb = QLabel()
        pm = pixmap(name, PAIR_ICON_PX * 2, dim=done)
        pm.setDevicePixelRatio(2)
        lb.setPixmap(pm)
        return lb

    def _pair_sequence(self, sequence: tuple[int, ...], presses: int, layouts: tuple[str, ...]) -> None:
        """Show the sequence, the first `presses` dimmed (rebuilt only when something changes).

        A PlayStation pad among the connected ones -> the button icons; every other kind adds its own label under them
        (Xbox A / B / Y / X, Switch B / A / X / Y, an unknown pad the position). Without a PlayStation pad the labels alone.
        """
        if self._pair_shown == (sequence, presses, layouts):
            return
        self._pair_shown = (sequence, presses, layouts)
        while self.pair_seq_row.count():
            item = self.pair_seq_row.takeAt(0)
            if (w := item.widget()) is not None:
                w.deleteLater()
        for k, bit in enumerate(sequence):
            self.pair_seq_row.addWidget(self._pair_step(bit, k < presses, layouts))
        self.pair_seq_row.addStretch(1)

    def _pair_step(self, bit: int, done: bool, layouts: tuple[str, ...]) -> QWidget:
        """One button of the sequence: the PlayStation icon (if such a pad is connected) and the labels of the other pads."""
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        ps = any(k in (rx_pairing.DUALSENSE, rx_pairing.DS4) for k in layouts)
        others = [k for k in layouts if rx_pairing.seq_label(k, bit)]
        if ps:
            col.addWidget(self._pair_icon(PAIR_ICONS[bit], done=done), 0, Qt.AlignmentFlag.AlignHCenter)
        named = ps or len(others) > 1                    # several kinds: say which label belongs to which pad
        for k in others:
            text = rx_pairing.seq_label(k, bit)
            if named and k in PAIR_KIND_NAMES:
                text = f"{PAIR_KIND_NAMES[k]} {text}"
            col.addWidget(label(text, "dim" if done or named else "big"), 0, Qt.AlignmentFlag.AlignHCenter)
        box.setEnabled(not done)
        return box

    def show_pairing(self) -> None:
        """Open on the Network page and start pairing (the main window's pairing bar)."""
        self.tabs.setCurrentIndex(self.tabs.indexOf(self.net_page))
        if not rx_pairing.active():
            self._pair_start()

    def _pair_start(self) -> None:
        """Start pairing and follow it."""
        if rx_pairing.start():
            self._pair_timer.start()
        self._pair_state()

    def _pair_stop(self) -> None:
        """Cancel the pairing (also when the settings window hides)."""
        rx_pairing.cancel()
        self._pair_timer.stop()
        self._pair_state()

    def _safety_state(self) -> None:
        """Bring what can change while the settings are open up to date (the sender came, a pad connected or left).

        The findings, the pairing block (a running pairing has its own timer) and the haptics / speaker Test buttons.
        """
        self._haptics_enable()
        if not rx_pairing.active():
            self._sec_state()
            self._pair_state()

    def _pair_state(self) -> None:
        """Show the pairing state: the instruction, the sequence and progress, or the outcome."""
        st = rx_pairing.status()
        running = st.phase in rx_pairing.RUNNING
        if not running:
            self._pair_timer.stop()
            if st.phase == rx_pairing.DONE:
                self._sec_state()          # the "no key" finding is gone
        why = rx_pairing.refusal()
        self.pair_btn.setEnabled(why is None and not running)
        self.pair_steps.setVisible(running)
        self.pair_arm.setVisible(st.phase == rx_pairing.ARM)
        showing = st.phase in (rx_pairing.ARMED, rx_pairing.CONFIRM)
        self.pair_seq.setVisible(showing)
        layouts = rx_pairing.pad_layouts()
        for w in self.pair_arm_icons:
            w.setVisible(any(k in (rx_pairing.DUALSENSE, rx_pairing.DS4) for k in layouts))
        if showing:
            self._pair_sequence(st.sequence, st.presses, layouts)
        text, level = self._pair_message(st, why)
        key = not keyless()
        self.pair_btn.setText(_("Sparuj ponownie") if key else _("Sparuj"))
        state = _("Sparowany. Potwierdzasz sekwencją przycisków na padzie.") if key else \
            _("Niesparowany. Potwierdzasz sekwencją przycisków na padzie.")
        self.pair_row.describe(state if running or not text else text, "" if running else level if level != "ok" else "")
        self.pair_text.setText(text)
        set_prop(self.pair_text, "level", level)

    @staticmethod
    def _pair_message(st: rx_pairing.Status, why: str | None) -> tuple[str, str]:
        """The pairing block's message and its level for a state; while it runs, the sender's address goes along."""
        text, level = SafetyTabs._pair_step_message(st, why)
        if st.phase in rx_pairing.RUNNING and st.peer:
            text += "\n" + _("Nadajnik: {ip}").format(ip=st.peer)
            if st.pinned:
                text += "\n" + _("Uwaga: wcześniej sparowany nadajnik miał adres {old}. Jeśli to nie Twój telefon, anuluj.").format(
                    old=st.pinned)
                level = "warn"
        return text, level

    @staticmethod
    def _pair_step_message(st: rx_pairing.Status, why: str | None) -> tuple[str, str]:
        """The message of one pairing step (or the outcome) and its level."""
        if st.phase == rx_pairing.HELLO:
            return _("Łączenie z nadajnikiem…"), ""
        if st.phase == rx_pairing.ARM:
            return _("Na dowolnym padzie przytrzymaj {arm} - potem pojawi się tu sekwencja przycisków.").format(
                arm=_arm_names()), ""
        if st.phase == rx_pairing.ARMED:
            return _("Na tym padzie wciśnij po kolei ({n} z {total}):").format(n=st.presses, total=len(st.sequence)), ""
        if st.phase == rx_pairing.CONFIRM:
            return _("Ostatni krok: nadajnik przyjął klucz. Teraz wciśnij na padzie tę sekwencję receivera ({n} z {total}) - "
                     "potwierdza, że to Twój nadajnik:").format(n=st.presses, total=len(st.sequence)), ""
        if st.phase == rx_pairing.DONE:
            if st.error:
                return _("Sparowano, ale receiver nie zapisał klucza ({err}) - po restarcie sparuj ponownie.").format(
                    err=st.error), "warn"
            return _("✓ Sparowano z nadajnikiem {ip} - pakiety są podpisane kluczem {fp}.").format(
                ip=st.peer, fp=st.fingerprint), "ok"
        if st.phase == rx_pairing.FAILED:
            return _pair_failure_text(st.code), "bad"
        return (_pair_refusal_text(why), "warn") if why else ("", "")

    def _sec_state(self) -> None:
        """Show the security findings on top of the page, and how the program's folder is protected."""
        found = rx_security.issues()
        other = [i.text for i in found if i.code != "folder"]
        self.sec_now.setText("\n".join(other))
        self.sec_now.setVisible(bool(other))
        folder = next((i.text for i in found if i.code == "folder"), "")
        self.sec_row.describe(folder or _("Zabezpieczony: zwykłe programy nie mogą go zmienić."), "warn" if folder else "")
        self.sec_harden.setText(_("Zabezpiecz") if folder else _("Sprawdź"))

    def _sec_key(self) -> None:
        """Copy a freshly generated HMAC key to the clipboard, kept out of the clipboard history and the cloud clipboard.

        No fallback to Qt's clipboard: that one would put the key into the history, where it outlives the paste.
        """
        from proto import generate_key
        if not rx_winapi.copy_secret(generate_key(), int(self.sec_now.window().winId())):
            self._status(_("Nie udało się skopiować klucza do schowka - spróbuj ponownie."), "bad")
            return
        self._status(_("✓ Nowy klucz w schowku - wpisz go jako key w receiver.toml i w sender.toml, potem uruchom "
                       "oba programy ponownie."), "ok")

    def _sec_harden(self) -> None:
        """Harden the receiver folder and show the result; a folder that is safe already is only checked again."""
        if not any(i.code == "folder" for i in rx_security.issues()):
            self._sec_state()
            self._status(_("✓ Folder programu jest zabezpieczony."), "ok")
            return
        ok, msg = rx_security.harden()
        self._status(("✓ " if ok else "") + msg, "ok" if ok else "bad")
        if ok:
            import rx_autostart     # the folder is safe now: the tasks may start the receiver as administrator again
            threading.Thread(target=rx_autostart.sync_privileges, name="autostart", daemon=True).start()
        self._sec_state()
