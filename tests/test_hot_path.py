"""Receiver: optimizations of the state packet path give the same results as before - apply_remap (only active inputs),
input_pressed instead of the pressed_inputs set, a DSU packet without needless copies, the sensor timestamp from the sample time,
one clock read per packet.
    python3 tests/test_hot_path.py receiver"""
import itertools, os, random, struct, sys, zlib
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
import rx_buttons as B
import rx_dsu
import rx_hm_state as HS
from rx_state import new_state

from chk import check, fails


# ---------- apply_remap: the result is identical to a full pass over the 17 inputs ----------
def reference_remap(m, mask, hx, hy, lt, rt):
    """The previous implementation (a loop over every input) as the reference."""
    if not m:
        return mask, hx, hy, lt, rt
    out_mask = dirs = olt = ort = 0
    for src in B.INPUTS:
        if src in B.BUTTON_CODES:
            v = B.BYTE_MAX if mask & B.BIT[B.BUTTON_CODES[src]] else 0
        elif src in B.DIRS:
            dx, dy = B.DIRS[src]
            v = B.BYTE_MAX if ((hx == dx) if dx else (hy == dy)) else 0
        else:
            v = lt if src == "l2" else rt
        if not v:
            continue
        dst = m.get(src, src)
        if dst is None:
            continue
        if dst == "l2":
            olt = max(olt, v)
        elif dst == "r2":
            ort = max(ort, v)
        elif v >= B.TRIG_ON:
            if dst in B.BUTTON_CODES:
                out_mask |= B.BIT[B.BUTTON_CODES[dst]]
            else:
                dirs |= B.DIR_BIT[dst]
    hat_x = bool(dirs & B.DIR_BIT["dpad_right"]) - bool(dirs & B.DIR_BIT["dpad_left"])
    hat_y = bool(dirs & B.DIR_BIT["dpad_down"]) - bool(dirs & B.DIR_BIT["dpad_up"])
    return out_mask, hat_x, hat_y, olt, ort

rnd = random.Random(7)
bad = 0
n = 0
for _ in range(20000):
    m = {}
    for src in rnd.sample(B.INPUTS, rnd.randint(0, 6)):
        m[src] = rnd.choice([*B.INPUTS, None])
    mask = rnd.getrandbits(len(B.BIT)) if rnd.random() < 0.8 else 0     # bits outside the buttons too (touchpad etc.)
    hx, hy = rnd.choice([-1, 0, 1, 2]), rnd.choice([-1, 0, 1, -3])      # values outside -1..1 too
    lt, rt = rnd.choice([0, 1, 39, 40, 255]), rnd.choice([0, 7, 40, 200])
    n += 1
    if B.apply_remap(m, mask, hx, hy, lt, rt) != reference_remap(m, mask, hx, hy, lt, rt):
        bad += 1
check(bad == 0, f"apply_remap = reference on {n} random maps and states (differences: {bad})")
check(B.apply_remap({}, 5, 1, -1, 9, 8) == (5, 1, -1, 9, 8), "empty map: input unchanged")


# ---------- input_pressed = "name in pressed_inputs(...)" ----------
bad = 0
for _ in range(5000):
    mask = rnd.getrandbits(len(B.BIT))
    hx, hy = rnd.choice([-2, -1, 0, 1, 2]), rnd.choice([-2, -1, 0, 1, 2])
    lt, rt = rnd.choice([0, 39, 40, 255]), rnd.choice([0, 39, 40, 255])
    active = B.pressed_inputs(mask, hx, hy, lt, rt)
    bad += sum((name in active) != B.input_pressed(name, mask, hx, hy, lt, rt) for name in B.INPUTS)
check(bad == 0, f"input_pressed agrees with pressed_inputs for every input (differences: {bad})")
check(B.input_pressed("always", 0xFFFF, 1, 1, 255, 255) is False and B.input_pressed("nie_ma", 1, 0, 0, 0, 0) is False,
      "unknown name: false, no exception")


# ---------- DSU packet: byte for byte as before, valid CRC ----------
def reference_pkt(event, payload):
    body = struct.pack("<I", event) + payload
    pkt = bytearray(struct.Struct("<4sHHII").pack(b"DSUS", rx_dsu.PROTOCOL_VERSION, len(body), 0, rx_dsu.SERVER_ID) + body)
    struct.pack_into("<I", pkt, 8, zlib.crc32(pkt) & 0xFFFFFFFF)
    return bytes(pkt)

same = all(rx_dsu.dsu_pkt(ev, pl) == reference_pkt(ev, pl)
           for ev, pl in ((e, os.urandom(k)) for e, k in itertools.product((0x100000, 0x100001, 0x100002), (0, 2, 11, 80))))
check(same, "dsu_pkt identical to the previous implementation (version, slot info, data)")
pk = rx_dsu.dsu_pkt(0x100002, os.urandom(80))
crc = struct.unpack_from("<I", pk, 8)[0]
check(zlib.crc32(pk[:8] + bytes(4) + pk[12:]) & 0xFFFFFFFF == crc and isinstance(pk, bytes), "CRC computed with the CRC field zeroed, the result is bytes")


# ---------- virtual pads: the sensor timestamp from the sample time, not from the build time ----------
s = new_state()
s.ts = 1_234_567_891
b5 = HS.build_ds5(s, 1, False)
check(block(b5).ts == (1_234_567_891 * 3) & 0xFFFFFFFF, "timestamp = ts[us] * 3 (unit 1/3 us)")
check(HS.build_ds5(s, 1, False) == b5, "the same state = the same block (the build time has no effect - less jitter when reports are merged)")
s.ts += 1000
check(block(HS.build_ds5(s, 2, False)).ts - block(b5).ts == 3000, "1 ms between samples = 3000 units")


# ---------- virtual pads: hat, clamped motion and touch of random states; a reused buffer keeps nothing of the state before ----------
rnd = random.Random(7)
ok_all = True
used = {build: bytearray(HS.STATE_LEN) for build in (HS.build_ds5, HS.build_ds4)}
for n in range(400):
    s = new_state()
    s.hx, s.hy = rnd.choice((-1, 0, 1)), rnd.choice((-1, 0, 1))
    s.gyro = tuple(rnd.randint(-3_000_000, 3_000_000) for _ in range(3))
    s.acc = tuple(rnd.randint(-70_000, 70_000) for _ in range(3))
    s.touch = tuple((rnd.randint(0, 1), rnd.randint(0, 127), rnd.randint(0, 1919), rnd.randint(0, 1079)) for _ in range(2))
    mm = n % 5 == 0
    k = C.GYRO_TO_DS4
    motion = [max(-32768, min(32767, int(g * k))) for g in s.gyro] + [max(-32768, min(32767, a)) for a in s.acc]
    for build, y_max in ((HS.build_ds5, 1079), (HS.build_ds4, 942)):
        v = block(build(s, n, mm, used[build]))
        fingers = [(0, 0, 0, 0)] * 2 if mm else [(on, tid, x, y * y_max // 1079) for on, tid, x, y in s.touch]
        ok_all &= ([(v.on0, v.id0, v.x0, v.y0), (v.on1, v.id1, v.x1, v.y1)] == fingers and v.hat == HS.HM_HAT[(s.hx, s.hy)]
                   and [v.gx, v.gy, v.gz, v.ax, v.ay, v.az] == motion and used[build] == build(s, n, mm))
check(ok_all, "hat, clamped motion and touch (the DS4's scaled) match the reference, also in the mouse mode")

# ---------- one clock read per packet: now from the network loop goes into last_seen and the sample timestamp ----------
orig_handle = PI.handle
PI.handle = lambda t, i, d, arr=0, now=None: orig_handle(t, i, d, arr, 123.5)       # feed() from rxenv called handle without now
state(0, mask=B.BIT[304], sticks=(10, 20, 30, 40))
PI.handle = orig_handle
check(S.last_seen[0] == 123.5 and S.states[0].ts == 123_500_000,
      f"last_seen and ts from one now: {S.last_seen[0]}, {S.states[0].ts}")
state(0, mask=0, sticks=(11, 20, 30, 40))                                              # no now: handle reads the clock by itself
check(S.states[0].ts > 0 and S.last_seen[0] != 123.5, "a call without now (tests, other modules) still works")

# ---------- the battery codes of a state packet come from one memoised call ----------
same = all(PI.batt_codes(pct, fl) == (PI.dsu_batt(pct, fl), PI.vpad_batt(pct, fl)) for pct in range(256) for fl in (0, 1, 2, 3))
check(same, "batt_codes = dsu_batt + vpad_batt for every percentage and flag")
dsu = {0: 1, 9: 1, 10: 2, 29: 2, 30: 3, 59: 3, 60: 4, 89: 4, 90: 5, 100: 5}       # both sides of every DSU step
check({p: PI.dsu_batt(p, 0) for p in dsu} == dsu, "DSU battery level: dying, low, medium, high, full")
check([PI.dsu_batt(p, 1) for p in (0, 55, 99, 100)] == [0xEE, 0xEE, 0xEE, 0xEF] and PI.dsu_batt(255, 0) == 5, "... on the cable: charging, full; unknown")
state(0, batt=37)
check((S.states[0].batt_dsu, S.states[0].batt_vpad) == PI.batt_codes(37, 0),
      "a state packet stores the memoised battery codes")

# ---------- the DSU packet counter is a 32-bit field: it wraps instead of overflowing struct.pack ----------
tx = rx_dsu._TxState(1)
tx.counters[0] = 0xFFFFFFFF
S.alive[0] = True
pk = tx.collect(1e9)
check(len(pk) == 1 and tx.counters[0] == 0, f"DSU counter wraps at 2**32: {tx.counters[0]}")

print("HOT PATH OK" if not fails else f"HOT PATH FAILURES: {len(fails)}")
sys.exit(1 if fails else 0)
