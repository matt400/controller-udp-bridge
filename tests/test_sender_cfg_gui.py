"""Window: the Sender tab - rows for every setting, descriptions, choosing values, back to the file, key / v3 messages.
    python3 tests/test_sender_cfg_gui.py receiver"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rxenv import *
from PySide6.QtWidgets import QApplication
import cfgspec
import rx_qt_sendercfg as P
import rx_sender_cfg as SC
import rx_settings
from proto import Codec, CFGR_NO_KEY
from rx_qt_number import NumberInput
from rx_qt_form import Choice, Fold
from rx_qt_widgets import Combo, ToggleRow
from chk import check, fails

app = QApplication.instance() or QApplication([])
wire = []
N.send_peer = lambda pkt: wire.append(pkt)
N.send_repeat = lambda pkt, n: wire.append(pkt)

line = lambda name: panel.rows[name].widget.desc.text()       # the description under the setting, with its note
infos, folds = P.infos(), P.folds()
names = [*P.COMMON, *(n for _title, _hint, group in folds for n in group), "update_channel"]       # the channel is on the Updates page
check(set(infos) == set(cfgspec.BY_KEY) and len(names) == len(set(names)) == len(cfgspec.SPECS),
      "every setting is described and sits in exactly one place")
check(all(i.title for i in infos.values()) and all(infos[n].text for n in P.COMMON), "every setting has a title, the open ones a description")
check(all(cfgspec.check(cfgspec.SPECS[cfgspec.BY_KEY[n]], i.default) is not None for n, i in infos.items()),
      "default values in the window are within the allowed limits")

panel = P.SenderCfgPanel()
page = panel.page()
check(len(page.findChildren(Fold)) == len(folds) and not any(f.is_open() for f in page.findChildren(Fold)), "page: what is changed often, the rest folded")
WIDGET = {cfgspec.KIND_BOOL: ToggleRow, cfgspec.KIND_CHOICE: (Combo, Choice), cfgspec.KIND_INT: NumberInput, cfgspec.KIND_FLOAT: NumberInput}
wrong = [name for name, row in panel.rows.items() if name != "speaker_opus_complexity" and not isinstance(row.control, WIDGET[row.spec.kind])]
check(not wrong, f"controls match the setting kind (wrong kind: {wrong})")

panel.load(rx_settings.SenderConfig(values={"max_pads": 4}))
check(panel.rows["max_pads"].control.value() == 4, "the stored choice shown in the field")
check(panel.rows["grab_pad"].control.isChecked() is True, "without a sender the field shows the default value")

# the sender reported values: a field without a choice shows what is in effect
S.sender_cfg.clear()
for spec in cfgspec.SPECS:
    base = spec.choices[0] if spec.kind == cfgspec.KIND_CHOICE else spec.lo if spec.kind != cfgspec.KIND_BOOL else True
    S.sender_cfg[spec.key] = SC.Row(base, base, False, 0, time.monotonic())
S.sender_cfg["tap_max_move"] = SC.Row(77, 40, True, 0, time.monotonic())
S.sender_cfg_gen += 1
panel.refresh()
check(panel.rows["tap_max_move"].control.value() == 77, "a change from another receiver visible in the field")

# editing
panel.rows["gestures"].control.setChecked(False)
check(panel.collect().values.get("gestures") is False, "a field change goes into the choice")
panel.rows["gestures"].control.setChecked(True)
check("gestures" not in panel.collect().values, "a value equal to the sender file removes the entry")
panel.rows["speaker_volume"].control.setValue(200)
check(panel.collect().values["speaker_volume"] == 200 and "następnego dźwięku" in line("speaker_volume"),
      "a stream setting: a note that it takes effect from the next one")
panel.rows["rumble"].control.set_data("off"); panel.rows["rumble"]._edited()
check(panel.collect().values["rumble"] == "off" and "ponownym połączeniu" in line("rumble"),
      "a choice from the list stored; a note about reconnecting the pad")
panel.rows["pad_min_dt"].control.setValue(2.5)
check(panel.collect().values["pad_min_dt"] == 0.0025, "shown in ms, stored in seconds")
check(all(cfgspec.check(cfgspec.SPECS[cfgspec.BY_KEY[k]], v) == v for k, v in panel.collect().values.items()),
      "everything the window collects passes the cfgspec check")

panel.reset("speaker_volume")
check("speaker_volume" not in panel.collect().values and panel.rows["speaker_volume"].control.value() == cfgspec.SPECS[cfgspec.BY_KEY["speaker_volume"]].lo,
      "back to the file: the entry is gone, the field shows the sender value")
panel.reset()
check(panel.collect().values == {}, "everything back clears the choice")

# saved while the sender is away: the row says it waits, not "save to send"
S.last_pkt = 0.0
panel.edited("tap_click", False)
check("czeka" not in line("tap_click"), "an edit waits for Save (the bar at the bottom), not for the sender")
rx_settings.cur = rx_settings.Settings(sender=panel.collect()); panel.send_dropped()
check("czeka na nadajnik" in line("tap_click") ,
      f"saved, waiting for the sender: {line('tap_click')}")
S.sender_cfg["tap_click"] = SC.Row(False, True, True, 0, time.monotonic())
panel.reset("tap_click")
rx_settings.cur = rx_settings.Settings(); panel.send_dropped()
check("czeka na nadajnik" in line("tap_click") and panel.rows["tap_click"].control.isChecked(),
      "back to the file saved offline: waiting too, the field shows the file's value")
panel.refresh()
S.sender_cfg["tap_click"] = SC.Row(True, True, False, 0, time.monotonic())      # it came back without the change: nothing to reset
SC.reconcile(); panel.refresh()
check("czeka na nadajnik" not in line("tap_click"), f"nothing waits any more: {line('tap_click')}")

# messages
S.last_pkt = time.monotonic()
N.codec = Codec()
panel.refresh()
check("HMAC" in panel.status.text() and panel.status.property("level") == "warn", "no key: the window says what is missing")
N.codec = Codec(b"k" * 32)
S.sender_cfg_result = CFGR_NO_KEY
panel.refresh()
check("nie ma klucza" in panel.status.text() or "HMAC" in panel.status.text(), "a sender refusal shown with the reason")
S.sender_cfg_result = 0
S.sender_cfg.clear(); S.sender_cfg_gen += 1
panel.refresh()
check("Brak odpowiedzi" in panel.status.text(), "no reply (old sender) described")
S.peer = ("127.0.0.1", 5005)
wire.clear()
panel._reread()
check(len(wire) == 1, "the read button asks the sender")
panel.stop()

sys.exit(1 if fails else 0)
