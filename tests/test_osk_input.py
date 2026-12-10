"""On-screen keyboard layout and pad controls (rx_osk_layout, rx_osk_input): grid, sticks, typing, long press, modifiers."""
import os
import sys

sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "receiver"))
sys.path.insert(1, os.path.join(os.path.dirname(__file__), "..", "common"))
sys.path.insert(0, os.path.dirname(__file__))
from chk import check, fails
from proto import PAD_KEYS
from rx_osk_input import LONG_S, REPEAT_DELAY_S, REPEAT_EVERY_S, OskInput
from rx_osk_layout import (HOME, LAYERS, LETTERS, SPLIT, SYMBOLS, key_at, place, rows, split_x, step, step_half, to_logical)

BIT = {c: 1 << k for k, c in enumerate(PAD_KEYS)}
CROSS, CIRCLE, SQUARE, TRIANGLE, L1, R1, OPTIONS, PS = (BIT[c] for c in (304, 305, 308, 307, 310, 311, 315, 316))
MID = (128, 128, 128, 128)

# ---------- layout ----------
for layer in LAYERS:
    for page in layer:
        check([len(r) for r in page] == [10, 9, 9, 5] and all(k.col == c for r in page for c, k in enumerate(r)),
              f"every layer has the same geometry ({page[0][0].label}...)")
left = [k.text for k in rows(LETTERS, False)[1] if k.centre <= SPLIT]
check(left == list("asdfg"), f"the left half of the middle row is a-g: {left}")
check(key_at(LETTERS, True, (0, 0)).text == "Q" and key_at(SYMBOLS, False, (0, 0)).text == "1", "upper case / symbols at the same place")
check(key_at(LETTERS, False, (1, 0)).variant == "ą" and key_at(LETTERS, True, (1, 0)).variant == "Ą"
      and key_at(LETTERS, False, (0, 0)).variant == "", "Polish variants (upper case too), none for q")
check(step(HOME, 0, 1) == (2, 4) and step((2, 8), 0, 1) == (3, 4) and step((0, 0), -1, 0) == (0, 0) and step((0, 0), 0, -1) == (0, 0),
      "the grid: down keeps the nearest column, the edges stop it")
check(step_half((1, 4), 1, 0, 0) == (1, 4) and step_half((1, 5), -1, 0, 1) == (1, 5), "a stick cursor does not leave its half")
check(step_half((2, 1), 0, 1, 0) == (2, 1) and [split_x(r) for r in range(3)] == [5.0, 5.5, 5.5], "letter rows only; the split")
check(place((100, 100, 300, 130), 400, 200, (0, 0, 1920, 1080), 10) == (0, 140), "under the field, clamped to the left edge")
check(place((800, 1000, 1000, 1030), 400, 200, (0, 0, 1920, 1080), 10) == (700, 790), "no room below: above the field")
check(place((0, 50, 1920, 1000), 400, 200, (0, 0, 1920, 1040), 10) == (760, 0), "a tall field: the edge that covers less")
check(place(None, 400, 200, (0, 0, 1920, 1040), 10) == (760, 830), "no rect: the bottom centre")
check(to_logical((200, 200, 400, 260), [((0, 0, 1280, 720), 1.5)]) == ((133, 133, 267, 173), 0), "physical -> logical at 150 %")
check(to_logical((2000, 100, 2100, 140), [((0, 0, 1280, 720), 1.5), ((1920, 0, 1920, 1080), 1.0)]) == ((2000, 100, 2100, 140), 1),
      "a field on the second screen")
check(to_logical((5000, 5000, 5010, 5010), [((0, 0, 1280, 720), 1.0)]) is None, "a field on no screen")

# ---------- input ----------
t = [0.0]


def feed(o, mask=0, hat=(0, 0), lt=0, rt=0, sticks=MID, dt=0.02, i=0):
    t[0] += dt
    return o.feed(i, t[0], (mask, hat[0], hat[1], lt, rt), sticks)


o = OskInput()
check(feed(o, CROSS) == [], "the first state only records what is held (a button held when the keyboard appeared)")
check(feed(o) == [], "its release does nothing")
o = OskInput(); feed(o)
check(feed(o, CROSS) == [("text", "g")], "a key without a variant is typed on the press")
feed(o)
feed(o, hat=(-1, 0)); feed(o)
check(o.grid == (1, 3), "d-pad left moves the grid cursor")
for _ in range(3):
    feed(o, hat=(-1, 0)); feed(o)
check(o.grid == (1, 0), "to a")
check(feed(o, CROSS) == [], "cross on a (has ą): waits")
check(feed(o) == [("text", "a")], "a short press types a on release")
feed(o, CROSS)
check(feed(o, CROSS, dt=LONG_S + 0.01) == [("text", "ą")], "a long press types ą at LONG_S, without waiting for the release")
check(feed(o) == [], "the release after the variant types nothing")
check(o.pressed() == set(), "nothing held")

# held d-pad repeats
o = OskInput(); feed(o)
feed(o, hat=(1, 0))
feed(o, hat=(1, 0), dt=REPEAT_DELAY_S)
feed(o, hat=(1, 0), dt=REPEAT_EVERY_S)
check(o.grid == (1, 7), f"a held direction repeats after the delay: {o.grid}")
feed(o)

# buttons
o = OskInput(); feed(o)
check(feed(o, SQUARE) == [("key", "backspace")], "square = backspace")
check(feed(o, SQUARE, dt=REPEAT_DELAY_S) == [("key", "backspace")], "held: repeats")
feed(o)
check(feed(o, TRIANGLE) == [("key", "space")] and feed(o) == [], "triangle = space")
check(feed(o, OPTIONS) == [("key", "enter")] and feed(o) == [], "options = enter")
check(feed(o, CIRCLE) == [("close", "")] and feed(o) == [], "circle = close")
check(feed(o, PS) == [("close", "")] and feed(o) == [], "PS = close")

# shift: a tap shifts the next character only; held, while held
o = OskInput(); feed(o)
feed(o, L1); feed(o)
check(o.shift and feed(o, CROSS) == [("text", "G")] and not o.shift, "L1 tap: the next letter upper case, then off")
feed(o)
feed(o, L1)
feed(o, L1 | CROSS)
feed(o, L1)
check(feed(o, L1 | CROSS)[-1] == ("text", "G"), "L1 held: every letter upper case while held")
feed(o)
check(not o.shift, "released: off")
feed(o, L1); feed(o); feed(o, L1); feed(o)
check(not o.shift, "a second tap cancels it")

# symbols
o = OskInput(); feed(o)
feed(o, R1); feed(o)
check(o.layer == SYMBOLS and feed(o, CROSS) == [("text", "&")], "R1: symbols (g's place is &)")
feed(o)
feed(o, L1); feed(o)
check(feed(o, CROSS) == [("text", "£")], "shift on symbols: the second page")
feed(o); feed(o, R1); feed(o)
check(o.layer == LETTERS, "R1 again: letters")

# special keys through the grid
o = OskInput(); feed(o)
o.grid = (3, 2)
check(feed(o, CROSS) == [("key", "space")], "the grid's space key")
feed(o); o.grid = (2, 8)
check(feed(o, CROSS) == [("key", "backspace")], "the grid's backspace key")
feed(o); o.grid = (3, 4)
check(feed(o, CROSS) == [("key", "enter")], "the grid's enter key")
feed(o); o.grid = (2, 0)
feed(o, CROSS)
check(o.shift_once, "the grid's shift key")
feed(o); o.grid = (3, 0); feed(o, CROSS)
check(o.layer == SYMBOLS, "the grid's ?123 key")

# sticks and triggers
o = OskInput(); feed(o)
check((o.left, o.right) == ((1, 2), (1, 6)) and o.grid_shown, "the stick cursors start on d and j")
LEFT, RIGHT_STICK = (0, 128, 128, 128), (128, 128, 255, 128)
o = OskInput(); feed(o)
feed(o, sticks=LEFT)
check(o.left == (1, 1) and not o.grid_shown, "one push: one key (s), the d-pad cursor hides")
feed(o, sticks=(60, 128, 128, 128))
feed(o, sticks=MID)
check(o.left == (1, 1), "springing back moves nothing")
feed(o, sticks=(128, 0, 128, 128)); feed(o)
check(o.left == (0, 1), "up: w")
check(feed(o, lt=255) == [("text", "w")], "L2 types the key under the left cursor")
feed(o)
feed(o, sticks=RIGHT_STICK)
feed(o, sticks=RIGHT_STICK, dt=0.2)
check(o.right == (1, 7), "held: nothing more before the repeat delay")
feed(o, sticks=RIGHT_STICK, dt=0.25)
check(o.right == (1, 8), "held on: repeats (l)")
feed(o)
check(feed(o, rt=255) == [] and feed(o, rt=255, dt=LONG_S + 0.01) == [("text", "ł")], "R2 held on l: ł")
feed(o)
check(feed(o, CROSS) == [] and o.grid_shown, "cross with the d-pad cursor hidden only brings it back")
feed(o)
check(feed(o, CROSS) == [("text", "g")], "then types its key")

# two pads: shared cursors, separate edges
o = OskInput(); feed(o, i=0); feed(o, i=1)
feed(o, hat=(1, 0), i=1); feed(o, i=1)
check(o.grid == (1, 5), "pad 2 moves the same grid cursor")
check(feed(o, CROSS, i=0) == [("text", "h")], "pad 1 types it")
o.forget(1)
check(feed(o, CROSS, i=1) == [], "a forgotten pad starts over (its held cross does not act)")
o.reset()
check(o.grid == HOME and o.layer == LETTERS and not o.shift and feed(o, CROSS, i=0) == [], "reset: back home, pads forgotten")

sys.exit(1 if fails else 0)
