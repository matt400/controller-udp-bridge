"""Receiver: game profiles switched on / off in the settings act on the running game at once; programs with an apostrophe, "&" or letters
outside ASCII in their name can have a profile.
    python3 tests/test_game_profile_toggle.py receiver"""
import os, sys
from dataclasses import replace
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_general, rx_profiles, rx_settings
from proto import T_IDENT
from chk import check, fails

feed(T_IDENT, 0, b"aa:aa:aa:aa:aa:0a")
base = S.profile_key(0)
S.store.set_live(S.game_key(base, "x.exe"), {"buttons": {"cross": "circle"}})
S.set_game("x.exe")
rx_general.apply(rx_settings.cur.general)
check(S.active[0] == f"{base}@x.exe", "the game's profile is active")


def switch(on: bool) -> None:
    rx_settings.update(None, general=replace(rx_settings.cur.general, game_profiles=on))


rx_settings.on_change(rx_general.on_change)
switch(False)
check(S.active[0] == base, "switched off: back to the pad's default profile, without leaving the game")
switch(True)
check(S.active[0] == f"{base}@x.exe", "switched on: the game's profile again")

for name in ("Baldur's Gate", "Ori & X", "Wiedźmin3", "a[1]", "EldenRing.exe"):
    exe = name.lower() if name.endswith(".exe") else name.lower() + ".exe"
    check(rx_profiles.game_key(0, name) == f"{base}@{exe}", f"{name}: a valid program name")
for name in ("", " ", "a/b", "a\\b", "c:x", "a@b", "a?b", 'a"b', "a\nb", "a<b", "x" * 90):
    check(rx_profiles.game_key(0, name) is None, f"{name[:12]!r}: refused")
sys.exit(1 if fails else 0)
