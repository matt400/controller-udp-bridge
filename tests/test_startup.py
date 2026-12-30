"""Runs the real receiver_controller.main() (no GUI) with Windows stubs and sends packets over UDP."""
import ctypes, json, struct, sys, types, threading, socket, tempfile, os, zlib
RX = sys.argv[1]; sys.path.insert(0, RX)
sys.path.insert(1, RX + "/../common")
class _F:
    def __getattr__(s, n): return _F()
    def __call__(s, *a, **k): return 1
ctypes.windll = types.SimpleNamespace(kernel32=_F(), user32=_F(), winmm=_F(), shcore=_F())
REPORTS = []
class Pad:                                     # a HIDMaestro DualSense as rx_vpad drives it (rx_hm.VirtualPad's interface)
    def __init__(self, build):
        from rx_state import NEUTRAL_OUT
        self.build, self.buf = build, build(NEUTRAL_OUT, 0, False)
    def submit(self): REPORTS.append(round(struct.unpack_from("<f", self.buf)[0] * 255))      # the left stick X
    def close(self): pass
class HM:                                      # rx_hm.Backend: HIDMaestro loaded
    def create(self, slot, on_fb, composite=False):
        from rx_hm_state import build_ds5
        return Pad(build_ds5)
import rx_hm
rx_hm.get = lambda cfg_path="": HM()
errors = []
threading.excepthook = lambda a: errors.append(f"{a.thread.name}: {a.exc_type.__name__}: {a.exc_value}")
tmp = tempfile.mkdtemp()
sys.argv = ["receiver_controller.py", "--no-gui", "--remap-file", os.path.join(tmp, "r.json")]
import rx_config
_init = rx_config.init
def init(argv=None):
    C = _init(argv); C.cfg.update(in_port=25005, dsu_port=26799); C.IN_PORT = 25005; C.DSU_PORT = 26799; C.GAME_PROFILES = True; C.CONSOLE_PATH = os.path.join(tmp, "console.json")
    C.SETTINGS_PATH = os.path.join(tmp, "settings.json")
    return C
rx_config.init = init
with open(os.path.join(tmp, "settings.json"), "w") as f:          # saved in the window earlier: 3 slots, a longer PS hold
    json.dump({"version": 3, "vpad": {"slot_count": 3}, "general": {"ps_hold_s": 2.5}}, f)
default_hook = sys.excepthook
import receiver_controller
import rx_diag, rx_gstick_io, rx_haptics, rx_keyfile, rx_mouse, rx_security, rx_speaker, rx_testmode, rx_update, rx_winapi
# the steps nothing below would miss: they matter on Windows, as administrator or with the window open (each still does its work)
steps = []


def recorded(owner, name):
    real = getattr(owner, name)
    setattr(owner, name, lambda *a, **k: (steps.append((owner, name)), real(*a, **k))[1])
    return owner, name


SAFETY = [recorded(rx_security, "protect_elevated"), recorded(rx_config, "init"), recorded(rx_keyfile, "secure"),
          recorded(rx_winapi, "ensure_single_instance"), recorded(rx_update, "startup_check")]
INITS = [recorded(m, "init") for m in (rx_diag, rx_mouse, rx_testmode, rx_haptics, rx_speaker, rx_gstick_io.runner)]
recorded(rx_update, "mark_up")
from chk import wait_for
t = threading.Thread(target=receiver_controller.main, name="main", daemon=True); t.start()
import rx_console, rx_events, rx_known, rx_state as S
rx_winapi.foreground_exe = lambda: "game.exe"
WORKERS = {"feedback", "gyro mouse", "gyro stick", "game watch", "dsu rx", "dsu tx", "slot0", "slot1", "slot2"}


def names():
    return {th.name for th in threading.enumerate()}


assert wait_for(lambda: names() >= WORKERS, 20), f"threads that did not start: {sorted(WORKERS - names())}"
assert [x for x in steps if x in SAFETY] == SAFETY, "the environment is cleaned before anything is loaded, then the key file, one instance, the update check"
assert [x for x in steps if x in INITS] == INITS, "every module with per-pad state is initialised, once"
assert wait_for(lambda: (rx_update, "mark_up") in steps), "a new version that reached the network loop is not rolled back"
assert "slot3" not in names(), "the slot count saved in settings.json is used (the default is 4)"
assert rx_config.C.PS_HOLD_S == 2.5, "the options saved in settings.json reach the code at the start"
assert S.profile_chosen is rx_known._chosen, "a profile chosen by hand is kept for the pad's next connection"
assert sys.excepthook is not default_hook, "errors in window callbacks go to the event log"
assert rx_console.ctl is not None, "the console mode is on"

from proto import Codec, T_STATE, T_IDENT
c = Codec(); s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sent = 0


def state_arrives(pred):
    """Send the pad's state until pred() holds: what is sent before the socket is bound, or between two polls, does not matter."""
    global sent
    sent += 1
    s.sendto(c.pack(T_STATE, 0, 200 - (sent % 2), 128, 0, 128, 128, 0, 0, 0, 1, 77, 0, 0, 0, 8192, 0, 0, 0), ("127.0.0.1", 25005))
    return pred()


assert wait_for(lambda: state_arrives(lambda: S.alive[0]), 10), "the pad's state did not arrive"
s.sendto(c.pack(T_IDENT, 0, b"aa:bb:cc:dd:ee:ff"), ("127.0.0.1", 25005))
assert wait_for(lambda: state_arrives(lambda: S.pad_id[0] == "aa:bb:cc:dd:ee:ff"), 10), S.pad_id
assert wait_for(lambda: state_arrives(lambda: S.game == "game.exe"), 10), "the foreground program was not read"
assert wait_for(lambda: state_arrives(lambda: set(REPORTS) >= {199, 200}), 10), "the left stick did not reach the virtual pad"

# the DSU server answers a client: the protocol version request
raw = struct.pack("<4sHHIII", b"DSUC", 1001, 4, 0, 1, 0x100000)
s.settimeout(5)
s.sendto(raw[:8] + struct.pack("<I", zlib.crc32(raw)) + raw[12:], ("127.0.0.1", 26799))
while not (answer := s.recv(4096)).startswith(b"DSUS"):      # the receiver's own packets to the sender come to this socket too
    pass
assert struct.unpack_from("<H", answer, 20)[0] == 1001, answer

S.stop.set(); t.join(10)
assert not t.is_alive(), "main() did not finish"
assert not errors, errors
failed = [e.text for e in rx_events.since(0) if "uległ awarii" in e.text]       # run_forever restarts a crashed worker: only the log tells
assert not failed, failed
print("STARTUP OK - main() starts, all threads run without exceptions")
