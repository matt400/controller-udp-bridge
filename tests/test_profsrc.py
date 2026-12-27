"""Receiver: where a pad's profile comes from (rx_profsrc): manual / game / pad, the pad's state and the tooltip."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_profsrc as P
from chk import ok

pad = "aa:bb"
a = P.resolve(pad, None, True, True, "explorer.exe")
assert (a.kind, a.exe, a.state, a.game) == (P.PAD, "", P.APPLIED, "explorer.exe") and P.name(a) == "domyślny" and P.how(a) == ""
g = P.resolve(f"{pad}@eldenring.exe", None, True, True, "eldenring.exe")
assert (g.kind, g.exe) == (P.GAME, "eldenring.exe") and P.name(g) == "eldenring.exe" and P.how(g) == "auto"
m = P.resolve(f"{pad}@eldenring.exe", f"{pad}@eldenring.exe", True, True, "eldenring.exe")
assert m.kind == P.PINNED and P.how(m) == "ręcznie", "a manual choice wins over the automatic label"
m2 = P.resolve(pad, pad, True, True, "eldenring.exe")
assert m2.kind == P.PINNED and m2.exe == "", "a pad profile chosen by hand inside a game"
gone = P.resolve(pad, f"{pad}@deleted.exe", True, True, "explorer.exe")
assert gone.kind == P.PAD, "a manual choice that is not in use (its profile was deleted) is not shown as one"
ok("source: pad / game / manual choice")

assert P.resolve(pad, None, False, False, None).state == P.OFFLINE
assert P.resolve(pad, None, True, False, None).state == P.WAITING, "connected, sender silent"
assert P.resolve(pad, None, True, True, None).state == P.APPLIED
ok("state: offline / waiting for the sender / applied")

t = P.explain(g)
assert "eldenring.exe" in t and "inne okno: profil domyślny" in t and "zamknięciu" not in t and "nadajnik" not in t
assert "Do zmiany okna" in P.explain(m) and "ręcznie" in P.explain(m)
assert "brak profilu" in P.explain(a) and "brak" in P.explain(P.resolve(pad, None, True, True, None)).splitlines()[0]
assert "cofnięty" in P.explain(P.resolve(pad, None, True, True, "eldenring.exe", undone=True)), "an undone switch is explained"
assert "nadajnik" in P.explain(P.resolve(pad, None, True, False, "x.exe")) and "niepodłączony" in P.explain(P.resolve(pad, None, False, False, "x.exe"))
assert "wyłączony" in P.explain(P.resolve(pad, None, True, True, "eldenring.exe", auto=False)), "game profiles off: not \"no profile\""
ok("tooltip: foreground program, rule, what happens next, pad state")

# the line above the profile list: which game runs and which profile it gets
def now(active, override=None, alive=True, has=True, **kw):
    return P.now_line(P.resolve(active, override, alive, True, "python.exe", played=kw.pop("played", "doom.exe"), **kw), has)


game = f"{pad}@doom.exe"
n = now(game)
assert n.text.startswith("doom.exe · profil tej gry działa (auto)") and (n.level, n.offer) == ("ok", ""), n
assert now(game, game).level == "ok" and "ręcznie" in now(game, game).text
n = now(f"{pad}@other.exe", f"{pad}@other.exe")
assert "other.exe" in n.text and n.level == "warn", "another game's profile chosen by hand"
n = now(pad, has=False)
assert "nie ma profilu" in n.text and (n.level, n.offer) == ("warn", "doom.exe"), "a game without a profile: the offer"
assert "cofnięty" in now(pad, undone=True).text and "wyłączone" in now(pad, auto=False).text and not now(pad, auto=False).offer
n = now(pad, played="")
assert n.text.startswith("Brak gry") and "domyślny" in n.text and (n.level, n.offer) == ("dim", ""), n
assert now(game, alive=False).level == "dim" and "niepodłączony" in now(game, alive=False).text, "no pad: nothing is in use on it"
assert "Gra w tle: doom.exe" in P.explain(P.resolve(game, None, True, True, "python.exe", played="doom.exe"))
assert "Gra w tle" not in P.explain(P.resolve(game, None, True, True, "doom.exe", played="doom.exe"))
ok("now line: the game, its profile, the offer")

# the live reader follows rx_state.active_key
S.set_game("eldenring.exe")
S.alive[0], S.sender_info[0], S.override[0] = True, (1, 0, ""), None
key = S.game_key(S.profile_key(0), "eldenring.exe")
S.active[0] = key
s = P.source(0)
assert s.kind == P.GAME and s.exe == "eldenring.exe" and s.state == P.APPLIED and s.game == "eldenring.exe"
S.override[0] = key
assert P.source(0).kind == P.PINNED
S.sender_info[0] = None
assert P.source(0).state == P.WAITING, "the sender has not described the pad yet"
S.alive[0] = False
assert P.source(0).state == P.OFFLINE
ok("source(): reads the live state")
