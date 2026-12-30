"""Receiver: the IL helpers of rx_hm (rx_hm_il) on a real CoreCLR.

Always (with pythonnet + .NET): ReadOnlyMemory<byte> -> native buffer with one copy. With HM_DLL=path/to/HIDMaestro.Core.dll also
the real library: the profiles the receiver creates exist, the SubmitTouch / SubmitState delegates bind, and the SubmitState fill
method reads the block of rx_hm_state into the right HMGamepadState (axis keys from StandardAxes, every member of the block). No device is created, so it runs on Linux (.NET 10 from apt).
Without pythonnet / .NET the test skips itself (CI does not have it). No Windows stubs for .NET - a real clr is needed.
    python3 tests/test_hm_il.py receiver
    HM_DLL=receiver/hidmaestro/v2.4.5/HIDMaestro.Core.dll python3 tests/test_hm_il.py receiver"""
import ctypes, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "receiver"), os.path.join(HERE, "..", "common")]
if not hasattr(ctypes, "windll"):          # rx_hm imports rx_winapi, which binds Windows DLLs at import; only rx_hm's pure parts run here
    class _AnyDll:
        def __getattr__(self, name):
            return _AnyDll()
        def __call__(self, *a, **k):
            return 0
    ctypes.windll = _AnyDll()                # type: ignore[attr-defined]
    ctypes.WinDLL = lambda *a, **k: _AnyDll()  # type: ignore[attr-defined]
try:
    from pythonnet import load
    load("coreclr")
    import clr
    from System import Action, Array, Byte, Int32, Int64, IntPtr, Object, ReadOnlyMemory, Void
except Exception as e:  # noqa: BLE001
    print("SKIP  no pythonnet / CoreCLR:", type(e).__name__)
    sys.exit(0)
import rx_hm, rx_hm_il, rx_hm_output

copy = rx_hm_il.memcopy_delegate(clr)
CAP = 64
scratch = bytearray(CAP)
view = (ctypes.c_char * CAP).from_buffer(scratch)
ptr = IntPtr(ctypes.addressof(view))
data = bytes(range(1, 41))
mem = ReadOnlyMemory[Byte](Array[Byte](data), 4, 24)
n = copy(mem, ptr, CAP)
assert n == 24 and bytes(scratch[:24]) == data[4:28] and not any(scratch[24:]), (n, bytes(scratch[:30]))
print("OK  copy of a slice")
scratch[:] = bytes(CAP)
n = copy(ReadOnlyMemory[Byte](Array[Byte](bytes([7]) * 200)), ptr, CAP)
assert n == CAP and bytes(scratch) == bytes([7]) * CAP, n
print("OK  cut to the buffer capacity")
got = []
act = Action[Object, ReadOnlyMemory[Byte]](lambda s, m: got.append(copy(m, ptr, CAP)))
scratch[:] = bytes(CAP)
act.Invoke(None, mem)
assert got == [24] and bytes(scratch[:24]) == data[4:28], got
print("OK  called from .NET as an event delegate")

# an output packet: HMOutputPacket is a struct whose Data field is the ReadOnlyMemory<byte>; VirtualPad._read copies it in one call
import types
from System import ValueTuple
out = bytearray(rx_hm_output.OUT_CAP)
out_view = (ctypes.c_char * rx_hm_output.OUT_CAP).from_buffer(out)
pad = types.SimpleNamespace(_copy=copy, _out_ptr=IntPtr(ctypes.addressof(out_view)), _out_mv=memoryview(out))
report = bytes([0x03, 0x04, 40, 200]) + bytes(40) + bytes([1, 2, 3])
pkt_t = ValueTuple[ReadOnlyMemory[Byte], Byte]
parsed = []
on_out = Action[Object, pkt_t](lambda _c, pkt: parsed.append(rx_hm_output.parse_output(rx_hm_output.OUT_REPORT, rx_hm.VirtualPad._read(
    pad, types.SimpleNamespace(Data=pkt.Item1)))))
on_out.Invoke(None, pkt_t(ReadOnlyMemory[Byte](Array[Byte](report)), 2))
assert parsed == [((200, 40), (1, 2, 3), None)], parsed
print("OK  an output packet's Data (a struct field) copied and parsed")



def recorder(name, *params):
    """A .NET class with one method `name` that stores its arguments in fields a0, a1 ...: what a controller really receives.

    params: (the parameter's type, "span" | "ref" | "value"); a span is stored as an array, a by-reference struct as its value.
    Returns an instance (its Python type is the ctrl_type of the delegates).
    """
    from System import Activator, Guid, Type
    from System.Reflection import AssemblyName, FieldAttributes, MethodAttributes, TypeAttributes
    from System.Reflection.Emit import AssemblyBuilder, AssemblyBuilderAccess, OpCodes
    mod = AssemblyBuilder.DefineDynamicAssembly(AssemblyName("rec" + str(Guid.NewGuid())), AssemblyBuilderAccess.Run).DefineDynamicModule("m")
    tb = mod.DefineType("Rec" + name, TypeAttributes.Public)
    fields = [tb.DefineField(f"a{n}", t.GetMethod("ToArray").ReturnType if how == "span" else t, FieldAttributes.Public)
              for n, (t, how) in enumerate(params)]
    args = Array[Type]([t.MakeByRefType() if how == "ref" else t for t, how in params])
    il = tb.DefineMethod(name, MethodAttributes.Public, clr.GetClrType(Void), args).GetILGenerator()
    for n, ((t, how), field) in enumerate(zip(params, fields, strict=True), 1):
        il.Emit(OpCodes.Ldarg_0)
        if how == "span":
            il.Emit(OpCodes.Ldarga_S, Byte(n))
            il.Emit(OpCodes.Call, t.GetMethod("ToArray"))
        else:
            il.Emit(OpCodes.Ldarg_S, Byte(n))
            if how == "ref":
                il.Emit(OpCodes.Ldobj, t)
        il.Emit(OpCodes.Stfld, field)
    il.Emit(OpCodes.Ret)
    return Activator.CreateInstance(tb.CreateType())


def span_of(net_type):
    return clr.GetClrType(Byte).Assembly.GetType("System.ReadOnlySpan`1").MakeGenericType(clr.GetClrType(net_type))


rec = recorder("SubmitTouch", (span_of(Int32), "span"), (clr.GetClrType(Int64), "value"))
rx_hm_il.touch_delegate(clr, type(rec), Int32, Int64)(rec, Array[Int32]([5, 6, 7]), 2, Int64(9))
assert (list(rec.a0), int(rec.a1)) == ([5, 6], 9), (list(rec.a0), rec.a1)
print("OK  SubmitTouch receives the first `count` contacts and the buttons")

dll = os.environ.get("HM_DLL")
if not dll:
    print("HM IL OK (set HM_DLL to also check a HIDMaestro.Core.dll)")
    sys.exit(0)
dll = os.path.abspath(dll)
sys.path.append(os.path.dirname(dll))
clr.AddReference(dll)
from HIDMaestro import HMAudioOutput, HMAxis, HMButton, HMContext, HMController, HMHat, HMMouseButtons, HMTouchContact
from System import Single
from System.Collections.Generic import Dictionary
import rx_config, rx_hm_state as HS
rx_config.init([])                          # the gyro scale of the pad state

rx_hm.require_version(rx_hm.assembly_version(clr.GetClrType(HMContext)))
assert clr.GetClrType(HMAudioOutput).GetEvent("FramesSubmitted") is not None      # rx_hm.Pad.attach_audio
print("OK  version", rx_hm.assembly_version(clr.GetClrType(HMContext)), "and HMAudioOutput.FramesSubmitted")
ctx = HMContext()
ctx.LoadDefaultProfiles()
keys_of = {}
for name in (rx_hm.PROFILE, rx_hm.PROFILE_COMPOSITE, rx_hm.PROFILE_DS4, rx_hm.PROFILE_X360):
    p = ctx.GetProfile(name)
    assert p is not None, (name, rx_hm.profile_issues(ctx))
    keys_of[name] = [str(k) for k in rx_hm_il.axis_keys(p)]
print("OK  profiles and their axis keys:", keys_of)
assert all(k == ["X", "Y", "Z", "Rz", "Rx", "Ry"] for name, k in keys_of.items() if name != rx_hm.PROFILE_X360), keys_of
assert keys_of[rx_hm.PROFILE_X360] == ["X", "Y", "Rx", "Ry", "Vx", "Vy"], keys_of
ds4 = ctx.GetProfile(rx_hm.PROFILE_DS4)
assert (int(ds4.VendorId), int(ds4.ProductId)) == (0x054C, 0x09CC), (ds4.VendorId, ds4.ProductId)
x360 = ctx.GetProfile(rx_hm.PROFILE_X360)
assert (int(x360.VendorId), int(x360.ProductId)) == (0x045E, 0x028E), (x360.VendorId, x360.ProductId)
print("OK  axis keys and USB ids")

rx_hm_il.touch_delegate(clr, HMController, HMTouchContact, HMMouseButtons)
keys = rx_hm_il.axis_keys(x360)
fill, submit = rx_hm_il.state_delegates(clr, HMController, keys)
print("OK  SubmitTouch / SubmitState delegates bind")

from rx_buttons import BIT
from rx_padstate import PadState
s = PadState(lx=0, ly=255, rx=128, ry=64, lt=255, rt=0, hx=1, hy=-1, mask=BIT[304] | BIT[307] | BIT[316])   # cross, triangle, PS
block = HS.build_x360(s, 0, False)
bview = (ctypes.c_char * len(block)).from_buffer(block)
axes = Dictionary[HMAxis, Single]()
st = fill(IntPtr(ctypes.addressof(bview)), axes)
vals = [float(st.Axes[k]) for k in keys]
assert vals == [0.0, 1.0, 0.5, 64 / 256, 1.0, 0.0], vals
assert int(st.Buttons) == int(HMButton.A) | int(HMButton.Y) | int(HMButton.Guide), int(st.Buttons)
assert int(st.Hat) == int(HMHat.NorthEast), int(st.Hat)
assert st.Axes is not None and int(axes.Count) == 6
print("OK  SubmitState fill: axes, buttons, hat")
full = PadState(mask=BIT[304], mute=True, tp=True, gyro=(1600, -3200, 32), acc=(1, -2, 8192), touch=((1, 7, 1919, 1079), (0, 8, 5, 6)),
                ts=1000, batt_vpad=(4, 1, 0))
fbytes = HS.build_ds5(full, 300, False)
fview = (ctypes.c_char * len(fbytes)).from_buffer(fbytes)
got = fill(IntPtr(ctypes.addressof(fview)), axes)
packed = HS.STATE.unpack_from(fbytes)[6:]
read = {name: int(getattr(got, name)) for name, _at, _kind in HS.STATE_FIELDS}
assert list(read.values()) == list(packed), (read, packed)
assert read["Buttons"] == int(HMButton.A) | int(HMButton.Misc1) | int(HMButton.Touchpad), read
assert (read["SensorTimestamp"], read["TouchpadFinger0Y"], read["TouchpadPacketCounter"], read["BatteryCharging"]) == (3000, 1079, 300 & 0xFF, 1), read
print("OK  SubmitState fill: motion, touch, battery, timestamp of a DualSense")
from HIDMaestro import HMGamepadState
rec = recorder("SubmitState", (clr.GetClrType(HMGamepadState), "ref"))
axes.Clear()
rx_hm_il.state_delegates(clr, type(rec), keys)[1](rec, IntPtr(ctypes.addressof(bview)), axes)
assert [float(rec.a0.Axes[k]) for k in keys] == vals and (int(rec.a0.Buttons), int(rec.a0.Hat)) == (int(st.Buttons), int(st.Hat)), rec.a0
print("OK  SubmitState receives that state")

# the constants rx_hm_state / rx_hm hardcode (so the hot path needs no .NET lookups) are the DLL's own enum values
from HIDMaestro import HMOutputSource
names = {"HM_A": "A", "HM_B": "B", "HM_X": "X", "HM_Y": "Y", "HM_LB": "LeftBumper", "HM_RB": "RightBumper", "HM_BACK": "Back",
         "HM_START": "Start", "HM_LS": "LeftStick", "HM_RS": "RightStick", "HM_GUIDE": "Guide",
         "HM_TOUCHPAD": "Touchpad", "HM_MUTE": "Misc1"}
bad = {k: (getattr(HS, k), int(getattr(HMButton, v))) for k, v in names.items() if getattr(HS, k) != int(getattr(HMButton, v))}
assert not bad, bad
octants = {(0, 0): "None", (0, -1): "North", (1, -1): "NorthEast", (1, 0): "East", (1, 1): "SouthEast", (0, 1): "South",
           (-1, 1): "SouthWest", (-1, 0): "West", (-1, -1): "NorthWest"}
bad = {d: HS.HM_HAT[d] for d, v in octants.items() if HS.HM_HAT[d] != int(getattr(HMHat, v))}
assert not bad, bad
assert (int(HMOutputSource.HidOutput), int(HMOutputSource.XInput)) == (rx_hm.HID_OUTPUT, rx_hm.XINPUT_OUTPUT)
print("OK  HMButton / HMHat / HMOutputSource values match rx_hm_state and rx_hm")
try:
    submit(None, IntPtr(ctypes.addressof(bview)), axes)
except Exception as e:  # noqa: BLE001 - a null controller: the IL ran up to the SubmitState call
    assert "NullReference" in type(e).__name__ + str(e), repr(e)
else:
    raise AssertionError("SubmitState on a null controller did not throw")
print("OK  SubmitState delegate runs up to the call")

# the HID mouse (rx_hidmouse): its profile builds, its buttons are the DLL's bits, a report fills HMMouseState
import rx_hidmouse
from HIDMaestro import HMMouseState
mp = rx_hm.mouse_profile(rx_hidmouse.VID, rx_hidmouse.PID)
assert (int(mp.VendorId), int(mp.ProductId)) == (rx_hidmouse.VID, rx_hidmouse.PID), (mp.VendorId, mp.ProductId)
assert (int(HMMouseButtons.Left), int(HMMouseButtons.Right)) == (rx_hidmouse.LEFT, rx_hidmouse.RIGHT)
ms = HMMouseState()
ms.X, ms.Y, ms.Wheel, ms.Pan, ms.Buttons = -300, 7, 1, -2, HMMouseButtons(rx_hidmouse.LEFT)
assert (int(ms.X), int(ms.Y), int(ms.Wheel), int(ms.Pan), int(ms.Buttons)) == (-300, 7, 1, -2, 1)
submit_mouse = rx_hm_il.mouse_delegate(clr, HMController, HMMouseState)
try:
    submit_mouse(None, ms)
except Exception as e:  # noqa: BLE001 - a null controller: the IL ran up to the SubmitMouse call
    assert "NullReference" in type(e).__name__ + str(e), repr(e)
else:
    raise AssertionError("SubmitMouse on a null controller did not throw")
rec = recorder("SubmitMouse", (clr.GetClrType(HMMouseState), "ref"))
rx_hm_il.mouse_delegate(clr, type(rec), HMMouseState)(rec, ms)
assert (int(rec.a0.X), int(rec.a0.Y), int(rec.a0.Wheel), int(rec.a0.Pan), int(rec.a0.Buttons)) == (-300, 7, 1, -2, 1), rec.a0
print("OK  HID mouse: profile", int(mp.InputReportSize), "B, buttons, HMMouseState")
print("HM IL OK (with", os.path.basename(os.path.dirname(dll)), ")")
