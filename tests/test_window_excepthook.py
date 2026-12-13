"""An exception that escapes a window callback (PySide6 hands it to sys.excepthook) lands in the event log, not only on a
console that the autostart (pythonw) does not have - a failing slot used to do nothing without a trace."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_events as ev
import receiver_controller as RC
from chk import check

printed = []
sys.excepthook = lambda kind, exc, tb: printed.append(kind)       # stands in for the default hook (it would print)
RC._install_excepthook()


def raise_in_slot():
    raise KeyError("l3")


try:
    raise_in_slot()
except KeyError:
    sys.excepthook(*sys.exc_info())
errors = [e for e in ev.since(0) if e.level == "error"]
check(printed == [KeyError], "the previous hook still runs (the traceback on a console)")
check(len(errors) == 1 and "KeyError('l3')" in errors[0].text, "the error is in the event log")
check("test_window_excepthook.py:" in errors[0].text, "with the file and line it came from")
sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
check(len([e for e in ev.since(0) if e.level == "error"]) == 1, "Ctrl+C is not an error")
