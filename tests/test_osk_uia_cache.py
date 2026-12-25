"""On-screen keyboard: UiaReader reads the focused control in one cached UIA round trip (a fake IUIAutomation, no Windows).

Every property comes from GetFocusedElementBuildCache's cache (no Current* call, no pattern object fetched), the accessible
name is in the request only in debug mode, and the ValuePattern's read-only flag is None for a control without that pattern.
    python3 tests/test_osk_uia_cache.py receiver
"""
import os, sys, types
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_osk_focus as OF
from rx_osk_rules import EDIT

IDS = {name: 30000 + n for n, name in enumerate(
    ("RuntimeId", "BoundingRectangle", "ProcessId", "ControlType", "ClassName", "Name", "IsKeyboardFocusable", "IsEnabled",
     "IsPassword", "IsValuePatternAvailable", "ValueIsReadOnly", "IsTextPatternAvailable"))}
uia = types.SimpleNamespace(**{f"UIA_{k}PropertyId": v for k, v in IDS.items()})
calls, uncached = [], []


class Request:
    def __init__(self):
        self.props = []

    def AddProperty(self, prop):
        self.props.append(prop)


class Element:
    """A cached element: Cached* / GetCachedPropertyValue answer only for requested properties; any Current* read fails."""

    def __init__(self, request, values):
        self.request, self.values = request, values

    def GetCachedPropertyValue(self, prop):
        if prop not in self.request.props:
            uncached.append(prop)
        return self.values[prop]

    def GetRuntimeId(self):
        return (42, 7)

    def __getattr__(self, name):
        if name.startswith("Cached"):
            return self.GetCachedPropertyValue(IDS[name[len("Cached"):]])
        calls.append(name)
        raise AttributeError(name)


class Auto:
    def __init__(self):
        self.values, self.focused = {}, True

    def CreateCacheRequest(self):
        return Request()

    def GetFocusedElementBuildCache(self, request):
        calls.append("build")
        return Element(request, self.values) if self.focused else None


def reader():
    r = OF.UiaReader.__new__(OF.UiaReader)
    r._uia, r._auto = uia, Auto()
    r._cache, r._cache_names = r._cache_request(False), r._cache_request(True)
    return r


rect = types.SimpleNamespace(left=10, top=20, right=200, bottom=60)
r = reader()
r._auto.values = {IDS["ControlType"]: EDIT, IDS["ClassName"]: "Edit", IDS["Name"]: "Secret title", IDS["ProcessId"]: 1234,
                  IDS["IsEnabled"]: True, IDS["IsKeyboardFocusable"]: True, IDS["IsPassword"]: False,
                  IDS["BoundingRectangle"]: rect, IDS["IsValuePatternAvailable"]: True, IDS["ValueIsReadOnly"]: False,
                  IDS["IsTextPatternAvailable"]: True}

info = r.read(False)
check(calls == ["build"], f"one round trip per read, no Current* calls: {calls}")
check(IDS["Name"] not in r._cache.props, "the accessible name is not asked for outside debug mode")
check(info.name == "" and info.class_name == "Edit" and info.pid == 1234 and info.control_type == EDIT, f"read: {info}")
check(info.readonly is False and info.has_text and info.enabled and info.focusable and not info.password, f"flags: {info}")
check(info.rect == (10, 20, 200, 60) and info.runtime_id == (42, 7), f"rect / runtime id: {info}")

calls.clear()
info = r.read(True)
check(calls == ["build"] and info.name == "Secret title", f"debug read takes the name from the same round trip: {calls}, {info}")

r._auto.values[IDS["IsValuePatternAvailable"]] = False
r._auto.values[IDS["ValueIsReadOnly"]] = True          # UIA's "not supported" value would be truthy too: it must not be used
check(r.read(False).readonly is None, "no ValuePattern -> readonly is None")

r._auto.focused = False
check(r.read(False) is None, "nothing focused -> None")

check(not uncached, f"every property read was in the cache request: {uncached}")

closed = []
r._com = types.SimpleNamespace(CoUninitialize=lambda: closed.append(True))
r.close()
check(closed == [True] and r._auto is None and r._cache is None and r._cache_names is None,
      "close() drops the automation object and both cache requests before CoUninitialize")

# ---------- which class makes the automation object ----------
def make(cls, interface):
    if cls == broken:
        raise OSError("class not registered")
    return cls, interface


lib = types.SimpleNamespace(CUIAutomation8="8", CUIAutomation="old", IUIAutomation="iface")
broken = None
check(OF._create_uia(make, lib) == ("8", "iface"), "CUIAutomation8 first: the one with the timeouts")
broken = "8"
check(OF._create_uia(make, lib) == ("old", "iface"), "not registered: the plain CUIAutomation")

print("ALL OK" if not fails else f"FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
