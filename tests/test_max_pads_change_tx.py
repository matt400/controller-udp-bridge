"""Sender: max_pads changed from the receiver window while the sender runs: no pad keeps a slot over the new limit, and the remembered
slots over it survive in slots.json until the limit is raised again."""
import json, os, sys, tempfile
sys.path.insert(0, sys.argv[1])
sys.path.insert(1, sys.argv[1] + "/../common")
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import C
import sender_state as state
import sender_supervisor as sup
from chk import check, fails

C.SLOTS_FILE = os.path.join(tempfile.mkdtemp(), "slots.json")
A, B, D, E, NEW = (f"aa:00:00:00:00:0{n}" for n in range(1, 6))

C.MAX_PADS = 4
check([sup.pick_slot(k) for k in (A, B, D, E)] == [0, 1, 2, 3], "four pads, four slots")
C.MAX_PADS = 2
check(sup.pick_slot(E) in (0, 1), "limit lowered to 2: the fourth pad comes back into a slot that exists")

state.slots.clear(); state.saved_slots = None
with open(C.SLOTS_FILE, "w") as f:
    json.dump({A: 0, B: 1, D: 2, E: 3, "broken": 99}, f)
check(sup.pick_slot(A) == 0, "started with 2 slots")
C.MAX_PADS = 5
check(sup.pick_slot(NEW) == 4, "limit raised: a new pad leaves the slots of the remembered pads alone")
check(sup.pick_slot(E) == 3 and sup.pick_slot(D) == 2, "and they come back to their own")
saved = json.load(open(C.SLOTS_FILE))
check(saved == {A: 0, B: 1, D: 2, E: 3, NEW: 4}, f"slots.json keeps them: {saved}")
sys.exit(1 if fails else 0)
