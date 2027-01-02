"""Translations: every text from _("...") in the receiver code has an English version, and the {..} templates match."""
import ast, glob, os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import RX
import rx_i18n
from rx_buttons import LABELS
from rx_editor import GYRO_MODES, NEW_GAME_HINT, STICK_NAME
from rx_settings import ABSENT, LIGHT_MODES, LOG_LEVELS, MASTER_ACTIONS, MASTER_FEATURES
from rx_events import SENDER_TEXT
from rx_qt_icons import EXTRA_TIPS
from rx_bt import DONE_TEXT, OP_TEXT, RESULT_TEXT, STATE_TEXT
from rx_qt_bt import ACTION as BT_ACTION, ADAPTER_MODES, ADAPTER_TIPS, CTRL_KIND
import rx_gstick
from rx_qt_gstick import CAL_TEXT, STATE_TEXT as GS_STATE
from rx_qt_access import CHOICES as ACCESS_CHOICES
from rx_shortcuts import HOLD_ACTION, SHARE_ACTION
from rx_qt_selftest import REFUSAL_TEXT, STEP_TEXT
from rx_qt_console import ACTION_TEXT, FEATURE_TEXT
from rx_qt_console_general import CHANNEL_TEXT, HOLD_TEXT, SHARE_TEXT
from rx_qt_console_light import COLOURS
from rx_qt_console_mode import MINIMIZE_LABELS, PAD_LOST_LABELS
from rx_qt_cpages import SETTINGS_PAGES
from rx_qt_glyphs import KEY_NAMES, KEY_RE

keys = set()
for f in glob.glob(os.path.join(RX, "*.py")):
    for n in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "_" and n.args \
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            keys.add(n.args[0].value)
# texts kept in dicts and translated when shown: _(LABELS[n]) etc.
keys |= set(LABELS.values()) | set(STICK_NAME.values()) | set(GYRO_MODES.values()) | {NEW_GAME_HINT}
keys |= {t for t, _ in MASTER_FEATURES.values()} | {t for t, _ in MASTER_ACTIONS.values()} | set(ABSENT.values())
keys |= {*rx_gstick.TARGETS.values(), *rx_gstick.CURVES.values(), *rx_gstick.FEEDBACKS.values(), *GS_STATE.values(), *CAL_TEXT.values()}
keys |= set(HOLD_ACTION.values()) | set(SHARE_ACTION.values())
keys |= set(STEP_TEXT.values()) | set(REFUSAL_TEXT.values()) | set(MINIMIZE_LABELS.values())
keys |= {t for _k, t in ACCESS_CHOICES}
keys |= set(LIGHT_MODES.values()) | set(LOG_LEVELS.values()) | set(SENDER_TEXT.values()) | set(EXTRA_TIPS.values())
keys |= {*STATE_TEXT.values(), *OP_TEXT.values(), *DONE_TEXT.values(), *RESULT_TEXT.values(), "Operacja", "gotowe",
         "nie udało się", "błąd odczytu stanu", *BT_ACTION.values(), *(t for _m, t in ADAPTER_MODES),
         *ADAPTER_TIPS.values(), *CTRL_KIND.values()}
keys |= {"Po zmianach", "Wejście", *PAD_LOST_LABELS.values(), *(t for pair in (*ACTION_TEXT.values(), *FEATURE_TEXT.values()) for t in pair),
         *HOLD_TEXT.values(), *SHARE_TEXT.values(), *CHANNEL_TEXT.values(), *COLOURS.values(), *(t for _i, t in SETTINGS_PAGES), *KEY_NAMES.values(),
         "Zapisano - {file}", "Usunięto - {file}", "Pad master", "Touchpad jako mysz", "Touchpad jako dotyk w grze",
         "Tryb konsoli", "Wyłącz", "Uruchom ponownie", "Ekran", "Pełny ekran", "Wibracja"}
missing = sorted(k for k in keys if k not in rx_i18n.EN)
assert not missing, "missing EN translation:\n" + "\n".join(missing)
fields = re.compile(r"\{(\w*)")
bad = [k for k in keys if sorted(fields.findall(k)) != sorted(fields.findall(rx_i18n.EN[k]))]
assert not bad, f"different {{..}} fields in the translation: {bad}"
bad = [k for k in keys if sorted(KEY_RE.findall(k)) != sorted(KEY_RE.findall(rx_i18n.EN[k]))]
assert not bad, f"different [pad buttons] in the translation: {bad}"
print(f"OK   {len(keys)} texts have an English version with the same fields")
rx_i18n.set_lang("en")
assert rx_i18n._("Zapisz") == "Save" and rx_i18n._("Pad {n}").format(n=2) == "Pad 2" and rx_i18n._("nieznany") == "nieznany"
rx_i18n.set_lang("xx")
assert rx_i18n.lang == "pl" and rx_i18n._("Zapisz") == "Zapisz"
print("OK   language switching, unknown language = Polish")
print("I18N OK")
