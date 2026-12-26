"""End to end over UDP: pairing from the window, confirmed on a pad - both sides switch to the new key and keep working on
protocol v3; a wrong press and a sender with a configured key change nothing; pairing again replaces the key.
    python3 tests/test_e2e_pairing.py receiver sender"""
import asyncio, os, stat, sys, threading
sys.path.insert(0, os.path.dirname(__file__))
TX = sys.argv[2]
from rxenv import *
sys.path.insert(1, TX)
sys.path.insert(1, TX + "/../common")
import pairing as P
import rx_pairing as RP
from proto import CMD_POWER_OFF, VER3

# --- receiver without a key on a random port ---
N.send_peer = ORIG_SEND_PEER
N.send_repeat = ORIG_SEND_REPEAT
C.IN_PORT, C.KEY, C.KEY_FIXED = 0, b"", False
N.init()
port = N.in_sock.getsockname()[1]
threading.Thread(target=N.net_loop, daemon=True).start()
# --- sender without a key ---
import sender_config; sender_config.init(["127.0.0.1"])
from sender_config import C as TC
TC.PORT = port
TC.PAIR_FILE = os.path.join(TMP, "sender_paired.json")
TC.KEY, TC.KEY_FIXED = b"", False
import sender_net as net, sender_pairing as SP, sender_state as state, sender_streams as streams
from sender_ctrl import Ctrl
net.init()
net.handlers.pairing = SP.on_packet
SP.ARM_HOLD_S = 0.05
RP.PEER_SETTLE_S = 0.0                    # the test pairs right after the sender's first packets
got = []
net.handlers.command = lambda i, cmd, arg: got.append((i, cmd))
sniffed = []
real_send = net.send_raw


def sniff(data):
    sniffed.append(data)
    real_send(data)


net.link.send_raw = sniff


async def wait(cond, what, timeout=3.0):
    for _ in range(int(timeout / 0.02)):
        if cond():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(what)


async def press(c, bits):
    """Press and release buttons on pad c, as the pad stream reports them."""
    c.mask |= bits; SP.on_mask(c)
    await asyncio.sleep(0.02)
    c.mask &= ~bits; SP.on_mask(c)
    await asyncio.sleep(0.02)


async def arm(c):
    """Pairing started in the window: wait for its request to the gesture, hold Create + Options until the sequence shows."""
    await wait(lambda: RP.status().phase == RP.ARM, "the window asks for Create + Options")
    c.mask |= P.ARM_BITS; SP.on_mask(c)
    await wait(lambda: RP.status().phase == RP.ARMED, "the sequence shown after holding Create + Options")
    c.mask &= ~P.ARM_BITS; SP.on_mask(c)


async def tap(c, bit):
    """Press and release a button on pad c as the receiver sees it: state packets (signed with the sender's current key)."""
    c.mask |= bit; c.send_state(True)
    await asyncio.sleep(0.02)
    c.mask &= ~bit; c.send_state(True)
    await asyncio.sleep(0.02)


async def pair(c):
    """Pair from the window: type the sender's sequence, then the receiver's challenge on pad c; return the first one."""
    assert RP.start(), RP.refusal()
    await arm(c)
    seq = RP.status().sequence
    for bit in seq:
        await press(c, bit)
    await wait(lambda: RP.status().phase == RP.CONFIRM, "the sender took the key: the receiver's challenge shown")
    assert C.KEY_PENDING and C.KEY != TC.KEY and N.codec.key == TC.KEY, "the key is pending until the receiver's own challenge"
    await asyncio.sleep(RP.CONFIRM_GRACE_S + 0.05)           # a person reads the window first
    for bit in RP.status().sequence:
        await tap(c, bit)
    return seq


async def main():
    loop = asyncio.get_running_loop()
    assert net.open_sock(loop)
    c = Ctrl(0, "aa:bb:cc:dd:ee:02", None, None, None)
    pulses = []
    c.local_pulse = pulses.append
    state.active[c.key] = c
    pinger = asyncio.create_task(net.pinger())
    hb = asyncio.create_task(streams.heartbeat())
    c.send_ident(); c.send_state(True)
    await wait(lambda: S.alive[0] and S.sender_online(), "unpaired: the pad works on v2")

    # 1. a wrong press: nothing changes
    assert RP.start()
    await arm(c)
    wrong = next(b for b in P.SAS_BITS if b != RP.status().sequence[0])
    await press(c, wrong)
    await wait(lambda: RP.status().phase == RP.FAILED, "the sender ended the attempt")
    assert RP.status().code == P.PAIR_WRONG and TC.KEY == b"" and C.KEY == b"" and "fail" in pulses, (RP.status(), pulses)
    assert not os.path.exists(TC.PAIR_FILE)
    print("OK   a wrong press: the attempt ends on both sides, no key anywhere")

    # 2. the right sequence: both sides switch, the link keeps working on v3
    await pair(c)
    await wait(lambda: RP.status().phase == RP.DONE, "the receiver took the confirmed key")
    key = TC.KEY
    assert key and key == C.KEY and N.codec.key == key and net.link.codec.key == key, (key, C.KEY)
    assert P.load_key(TC.PAIR_FILE).encode() == key and P.load_key(C.PAIR_FILE).encode() == key
    assert stat.S_IMODE(os.stat(TC.PAIR_FILE).st_mode) == 0o600
    assert "pair_armed" in pulses and "pair_ok" in pulses, pulses
    print(f"OK   paired: the same key ({P.fingerprint(key.decode())}) in both files and both codecs, sender file 0600")
    await asyncio.sleep(0.6)                       # pings: the clocks for v3 tokens
    c.pad[0] = 77; c.send_state(True)
    await wait(lambda: S.states[0].lx == 77, "state on v3 after pairing")
    assert sniffed[-1][0] >> 4 == VER3
    N.send_cmd(0, CMD_POWER_OFF)
    await wait(lambda: got == [(0, CMD_POWER_OFF)], f"command on v3: {got}")
    assert not any(S.states[i].blocked for i in range(C.NUM_PADS))
    print("OK   after pairing: pad state and PC commands on protocol v3, the pads unblocked")

    # 3. pairing again (both sides already have a key): a new key replaces the old one
    await pair(c)
    await wait(lambda: RP.status().phase == RP.DONE, "re-paired")
    assert TC.KEY == C.KEY and key != TC.KEY
    c.pad[0] = 99; c.send_state(True)
    await wait(lambda: S.states[0].lx == 99, "state with the new key")
    print("OK   pairing again with keys already set: both switch to the new key")

    # 4. a key from the sender's configuration is never replaced
    TC.KEY_FIXED = True
    before = C.KEY
    assert RP.start()
    await wait(lambda: RP.status().phase == RP.FAILED, "refused")
    assert RP.status().code == P.PAIR_FIXED_KEY and before == C.KEY
    TC.KEY_FIXED = False
    print("OK   a sender with a configured key refuses, nothing changes")

    # 5. the receiver's own sequence pressed wrong: the sender has already saved the new key, so the keys differ - pair again
    SP._reveals.clear()                            # the attempts above must not use up the budget of this step
    assert RP.start()
    await arm(c)
    for bit in RP.status().sequence:
        await press(c, bit)
    await wait(lambda: RP.status().phase == RP.CONFIRM, "the receiver's challenge shown")
    await asyncio.sleep(RP.CONFIRM_GRACE_S + 0.05)
    await tap(c, next(b for b in P.SAS_BITS if b != RP.status().sequence[0]))
    assert RP.status().code == RP.CHALLENGE_WRONG and before == C.KEY and before != TC.KEY
    await wait(lambda: not S.sender_online(), "the sender's packets do not count any more", S.SENDER_TIMEOUT + 2)
    assert RP.notice() == RP.MISMATCH and RP.refusal() is None, (RP.notice(), RP.refusal())
    await pair(c)
    await wait(lambda: RP.status().phase == RP.DONE, "paired after the keys differed")
    assert TC.KEY == C.KEY != before
    await wait(S.sender_online, "the sender is online again")
    print("OK   different keys on both sides: pairing from the window works and fixes them")
    pinger.cancel(); hb.cancel()

asyncio.run(main())
S.stop.set()
# a flood of forged hellos: no exchange at all (no modular exponentiation on the sender's loop) before the gesture
SP.reset()
for _ in range(50):
    SP.on_packet(P.pack(P.OP_HELLO, 0, P.new_session(), bytes(P.COMMIT_LEN)))
assert SP.current is None, SP.current
SP.reset()
print("OK   a flood of forged hellos starts no exchange (the ticket from the gesture is needed)")
print("E2E PAIRING OK")
