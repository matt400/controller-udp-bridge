"""Window: the home screen - the pad strip (full / compact tiles, scrolling), the remap chips, the side panel and the bar under the stage."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import C, F, H, M, S, TMP, rx_master, rx_testmode, store, state
from PySide6.QtTest import QTest

C.cfg["tray"] = False
C.CONSOLE_PATH = os.path.join(TMP, "console.json")
C.NUM_PADS = 8                                  # rxenv builds two slots: rebuild the per-slot lists for eight
S.init(store)
M.init(8)
H.init(8)
rx_master.init(8)
rx_testmode.init(8)

import rx_audio
import rx_console
import rx_diag
import rx_qt
import rx_qt_tokens as T
from chk import check, fails
from rx_console import Console, ConsoleConfig
from rx_qt_style import px

rx_audio.list_outputs = lambda: [("1", "Speakers")]
rx_console.ctl = Console(ConsoleConfig())
F.pulse = lambda i, kind: None
rx_diag.init(8)
pump = lambda ms=60: QTest.qWait(ms)

store.save(S.profile_key(0), {"buttons": {"cross": "circle", "circle": "cross", "dpad_up": "triangle", "l1": "r3"}})
S.reload_profile(0)
win = rx_qt.create_window(os.path.join(TMP, "ui.ini"))
win.resize(1280, 720)
win.show()
pump(150)


def connect(n: int) -> None:
    """Exactly the first ``n`` pads are connected."""
    for i in range(8):
        S.alive[i] = i < n
        (S.want[i].set if i < n else S.want[i].clear)()
        if i < n:
            state(i, batt=80 - i)
    win.slow_tick()
    pump()


# ---------- no pads: a message, no tiles ----------
connect(0)
check(win.strip.empty.isVisible() and not any(t.isVisible() for t in win.strip.tiles), "no pad: the strip shows a message and no tile")

# ---------- four pads: full tiles, the strip is as high as the token says ----------
connect(4)
tiles = [t for t in win.strip.tiles if t.isVisible()]
check(len(tiles) == 4 and not win.strip.empty.isVisible(), "four pads: four tiles")
check(win.strip.height() == px(T.PC.pad_strip), "the strip height is the token")
check(not any(t.compact for t in tiles), "four pads get full tiles")
check(win.side.width() == px(T.PC.side), "the rail is as wide as the token")
check(all(t.data.online for t in tiles), "a connected pad's tile is online")

# ---------- eight pads: compact tiles that fit the width ----------
connect(8)
tiles = [t for t in win.strip.tiles if t.isVisible()]
check(len(tiles) == 8 and all(t.compact for t in tiles), "eight pads get compact tiles")
check(tiles[-1].geometry().right() <= win.strip.width() + 1, "eight compact tiles fit a 1280 px window without scrolling")
win.resize(760, 720)
pump(120)
check(tiles[-1].geometry().right() > win.strip.width(), "a narrow window: the tiles keep their minimum width and the strip scrolls")
win.strip.ensure_visible(7)
check(tiles[7].geometry().right() <= win.strip.width() + 1 and win.strip.offset > 0, "selecting a far pad scrolls its tile into view")
win.resize(1280, 720)
pump(120)

# ---------- a click selects, a second click opens the pad's details (the Diagnostics) ----------
connect(4)
win.select_pad(0)
tiles[1].clicked.emit(1)
pump()
check(win.ed.slot == 1 and tiles[1].selected and not tiles[0].selected, "a click on a tile selects that pad")
check(win.panel_page is None and not win.right_col.isVisible() and not win.diag_btn.isChecked(), "selecting another pad opens nothing")
tiles[1].clicked.emit(1)
pump(400)
check(win.diag_btn.isChecked() and win.main_stack.currentIndex() == 1, "a click on the chosen tile opens the Diagnostics")
check(win.details_stack.currentIndex() == 1 and win.cards[1].isVisibleTo(win.diag_page), "the details show the card of the chosen pad")
tiles[2].clicked.emit(2)
pump()
check(win.diag_btn.isChecked() and win.ed.slot == 2 and win.details_stack.currentIndex() == 2, "another tile changes the pad shown there")
tiles[2].clicked.emit(2)
pump()
check(not win.diag_btn.isChecked() and win.main_stack.currentIndex() == 0, "a click on the shown pad closes the Diagnostics")
win.select_pad(0)

# ---------- remap chips: one per link, with the arrow's colour ----------
win.select_pad(0)
win.refresh_all()
pump()
chips = win.chips.chips
check(len(chips) == len(win.pad.links) == 3, "one chip per remap (the swap counts once)")
check([c.colour for c in chips] == [link.colour for link in win.pad.links], "a chip has the colour of its arrow")
check(any("⇄" in c.text for c in chips) and any("→" in c.text for c in chips), "a swap shows ⇄, a one-way remap shows →")
win.chips.resize(30, win.chips.height())
check(not win.chips._boxes and win.chips._more == len(chips), "a bar too narrow for any chip shows only +N, nothing spills over the switch")
win.chips.resize(900, win.chips.height())
check(len(win.chips._boxes) == len(chips) and not win.chips._more, "a wide bar shows every chip")
win.chips.picked.emit("l1")
pump(400)
check(win.panel_page == "edit" and win.part == "l1" and win.right_col.width() == px(T.PC.editor), "a click on a chip opens the editor on that input")

# ---------- the side panel: close button, Test view ----------
win.right_col.close_btn.click()
pump()
check(win.panel_page is None and win.part is None and not win.right_col.isVisible(), "the close button closes the panel and drops the selection")
win.seg.buttons["test"].click()
pump(400)
check(win.panel_page == "test" and win.right_col.isVisible() and not win.right_col.close_btn.isVisible(), "Test opens its panel, which has no close button")
check(win.test_hint.text() and not win.pad_hint.text(), "the Test hint moves from the stage into the panel")
win.close_panel()
check(win.panel_page == "test", "the Test panel cannot be closed while the Test view is on")
win.seg.buttons["out"].click()
pump(200)
check(win.panel_page is None and not win.right_col.isVisible(), "leaving Test without a selected part closes the panel")
check(win.pad_hint.text() and not win.test_hint.text(), "the stage hint is back")

# ---------- the bar under the stage: profile, "+ Profile for a game", chips, the switch ----------
bar = win.home_bar
check(bar.height() == px(T.PC.footer), "the bar under the stage has the token height")
check(all(w.isVisible() for w in (win.profile_bar.combo, win.profile_bar.add, win.chips, win.seg)), "profile, new profile, chips and the view switch are in the bar")
win.profile_bar.add.click()
pump()
check(win.profile_bar.form.isVisible() and win.profile_bar.form.parent() is win.root, "the new-profile form floats over the window")
form = win.profile_bar.form.geometry()
check(form.top() > win.profile_bar.add.mapTo(win.root, win.profile_bar.add.rect().bottomLeft()).y() and win.root.rect().contains(form),
      "... under its button, inside the window")
win.profile_bar.close_new()

# ---------- the sender state and the version moved to the stage ----------
check(win.pad.isAncestorOf(win.sender), "the sender pill sits on the stage (the receiver version is in its tooltip)")

sys.exit(1 if fails else 0)
