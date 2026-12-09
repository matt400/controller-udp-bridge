"""On-screen keyboard rules (rx_osk_rules): the text-field verdict and the show / hide debounce (FocusTracker)."""
import os
import sys
from dataclasses import replace

sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "receiver"))
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
from rx_osk_rules import (BUTTON, COMBOBOX, DOCUMENT, EDIT, GROUP, LIST_ITEM, PANE, TEXT, FocusInfo, FocusTracker, accepts_text,
                          describe, valid_rect, verdict)

OWN = 999
edit = FocusInfo(EDIT, "RichEditBox", "Search", 1, True, True, False, False, True, (285, 65, 995, 97), (42, 1))

# ---------- the rule (the cases of the tools/focus_probe.py prototype, then the ones seen in its Windows log) ----------
check(accepts_text(edit, OWN), "an Edit takes text")
check(accepts_text(replace(edit, readonly=None, has_text=False), OWN), "an Edit without patterns still takes text")
check(accepts_text(replace(edit, password=True, has_text=False), OWN), "a password Edit takes text (shown, never logged)")
check(not accepts_text(replace(edit, readonly=True), OWN), "a read-only Edit does not")
check(not accepts_text(replace(edit, enabled=False), OWN), "a disabled Edit does not")
check(not accepts_text(replace(edit, focusable=False), OWN), "a non-focusable Edit does not")
check(not accepts_text(replace(edit, control_type=DOCUMENT, readonly=True), OWN), "a read-only Document (a web page) does not")
check(accepts_text(replace(edit, control_type=DOCUMENT, readonly=None), OWN), "a Document without ValuePattern (Notepad-like) does")
check(accepts_text(replace(edit, control_type=GROUP), OWN), "a writable Group with text (contenteditable) does")
check(not accepts_text(replace(edit, control_type=GROUP, readonly=None), OWN), "a Group without ValuePattern does not")
check(not accepts_text(replace(edit, control_type=BUTTON, has_text=False, readonly=None), OWN), "a Button does not")
check(accepts_text(replace(edit, control_type=COMBOBOX, class_name="urlbar-input textbox-input"), OWN),
      "the Firefox address bar (a writable ComboBox with text) does")
check(not accepts_text(replace(edit, control_type=TEXT, class_name="TermControl", readonly=None), OWN),
      "Windows Terminal (Text, no ValuePattern) stays hidden on purpose")
check(not accepts_text(replace(edit, control_type=LIST_ITEM, class_name="GridViewItem", has_text=False, readonly=None), OWN),
      "a Start menu result (GridViewItem) does not")
check(not accepts_text(replace(edit, pid=OWN, password=True), OWN), "a field of the receiver's own window does not")
check(not accepts_text(None, OWN), "nothing focused does not")
check(verdict(replace(edit, readonly=True), OWN) == (False, "read-only") and verdict(edit, OWN) == (True, "edit"),
      "the verdict carries a reason for the debug log")
check("Search" in describe(edit) and describe(None) == "nothing focused", "describe names the control (debug only)")
check(valid_rect((1, 2, 3, 4)) and not valid_rect((0, 0, 0, 0)) and not valid_rect(None) and not valid_rect((5, 5, 5, 9)),
      "a rectangle without area is not valid")
check(replace(edit, rect=(0, 0, 9, 9), name="x").key == edit.key, "a field's identity survives a new rectangle and name")
check(replace(edit, runtime_id=()).key != replace(edit, runtime_id=(), class_name="Other").key, "without a runtime id the class tells")

# ---------- the tracker ----------
other = replace(edit, runtime_id=(43, 7), rect=(10, 10, 200, 40))
item = replace(edit, control_type=LIST_ITEM, class_name="GridViewItem", has_text=False, readonly=None, runtime_id=(50,))
core = replace(edit, control_type=PANE, class_name="Windows.UI.Core.CoreComponentInputSource", has_text=False, readonly=None,
               runtime_id=(51,))


def feed(t, info, now):
    t.feed(info, accepts_text(info, OWN), now)
    return t.tick(now)


t = FocusTracker()
check(not feed(t, edit, 0.0) and not t.visible, "a text field does not show the keyboard at once")
check(t.next_deadline() == t.show_s, "the show delay is the next deadline")
check(feed(t, edit, 0.06) and t.visible and t.rect == edit.rect, "the same field after the show delay shows it, with its rect")
gen = t.generation
# Start menu: typing moves the focus to a result / CoreInput for a moment and back
check(not feed(t, item, 0.10) and t.visible, "a short GridViewItem flicker keeps it shown")
check(not feed(t, core, 0.20) and t.visible, "... and CoreInput too")
check(not feed(t, replace(edit, rect=(0, 0, 0, 0)), 0.30) and t.visible and t.rect == edit.rect and t.generation == gen,
      "back on the field with a (0,0,0,0) rect: still shown, the last real rect kept, the same generation")
moved = replace(edit, rect=(300, 80, 1010, 112))
feed(t, moved, 0.40)
check(t.rect == moved.rect and t.generation == gen, "a moved window: the rect follows, the generation stays")
check(not feed(t, item, 0.50) and t.visible, "leaving text fields: still shown inside the hide delay")
check(feed(t, item, 0.76) and not t.visible and t.rect is None and t.generation == gen + 1,
      "after the hide delay: hidden, rect forgotten, a new generation")

t = FocusTracker()
feed(t, edit, 0.0); feed(t, edit, 0.1)
gen = t.generation
feed(t, other, 0.2)
check(t.visible and t.target.key == edit.key, "another text field: the keyboard stays on the first one for the show delay")
check(feed(t, other, 0.26) and t.target.key == other.key and t.generation == gen + 1 and t.rect == other.rect,
      "then it moves to the new field (a new generation)")

t = FocusTracker()
feed(t, replace(edit, rect=(0, 0, 0, 0)), 0.0)
check(feed(t, replace(edit, rect=(0, 0, 0, 0)), 0.1) and t.visible and t.rect is None,
      "a field first seen without a rect is shown with no rect (placement waits for a real one)")
feed(t, edit, 0.2)
check(t.rect == edit.rect, "its first real rect is taken")

# dismissing (circle): stays closed on this field, through flicker; another field or a real leave re-arms it
t = FocusTracker()
feed(t, edit, 0.0); feed(t, edit, 0.1)
gen = t.generation
check(t.dismiss() and not t.visible and t.generation == gen + 1, "dismiss hides at once (a new generation)")
check(not t.dismiss(), "a second dismiss does nothing")
check(not feed(t, edit, 0.5) and not feed(t, edit, 1.0) and not t.visible, "the dismissed field does not bring it back")
feed(t, core, 1.1)
check(not feed(t, edit, 1.2) and not feed(t, edit, 1.5) and not t.visible, "a short flicker away and back: still closed")
feed(t, item, 2.0)
feed(t, item, 2.3)
feed(t, edit, 2.4)
check(feed(t, edit, 2.5) and t.visible, "after really leaving (longer than the hide delay) the same field shows it again")
t.dismiss()
feed(t, other, 3.0)
check(feed(t, other, 3.1) and t.visible and t.target.key == other.key, "another text field after a dismiss shows it")

# a text field focused while the hide is pending cancels the hide
t = FocusTracker()
feed(t, edit, 0.0); feed(t, edit, 0.1)
feed(t, item, 0.2)
feed(t, edit, 0.3)
check(not feed(t, edit, 0.6) and t.visible, "back on the field before the hide delay: the hide is cancelled")

# reset (feature off / console mode off)
check(t.reset() and not t.visible and not t.reset(), "reset hides; a second reset reports nothing")
feed(t, edit, 1.0)
check(t.next_deadline() is not None and t.reset() is False and t.next_deadline() is None, "reset also drops a pending show")

sys.exit(1 if fails else 0)
