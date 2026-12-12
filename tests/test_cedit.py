"""Receiver: the line typed in the Console layout - the keyboard's actions applied to a string (no Qt).
    python3 tests/test_cedit.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_cedit as E

from chk import check, fails

e = E.LineEdit("ab")
check(e.apply([("text", "c")]) is None and e.text == "abc", "typing appends")
check(e.apply([("key", "backspace"), ("key", "backspace")]) is None and e.text == "a", "backspace deletes the last character")
e.apply([("key", "backspace")] * 3)
check(e.text == "", "backspace on an empty line does nothing")
e.apply([("text", "x"), ("key", "space"), ("text", "y")])
check(e.text == "x y", "space types a space")
check(e.changed, "the line knows it changed")
check(e.apply([("key", "enter")]) == E.DONE, "Enter confirms")
check(E.LineEdit("q").apply([("close", "")]) == E.CANCEL, "close cancels")
e = E.LineEdit("a")
check(e.apply([("text", "b"), ("key", "enter"), ("text", "c")]) == E.DONE and e.text == "ab", "nothing after Enter is typed")
e = E.LineEdit("", max_len=3)
e.apply([("text", "abcdef")])
check(e.text == "abc", "the length limit holds")
e.apply([("text", "\n\t\x07z")])
check(e.text == "abc", "control characters are not typed")
check(E.LineEdit("long" * 100).text == ("long" * 100)[: E.MAX_LEN], "a long starting text is cut to the limit")
e = E.LineEdit("same")
check(not e.changed, "an untouched line is not changed")

import sys as _s
_s.exit(1 if fails else 0)
