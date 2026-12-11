"""Receiver: what a number field accepts and shows (no Qt).

A value may be typed or pasted with its unit ("1000ms", "1s", "15 min", "50%"); a time unit other than the field's is converted.
Bounds are not applied here - the field corrects them only when the typing is finished.
"""
import math
import re

from rx_i18n import _

_TIME = {"µs": 1e-6, "us": 1e-6, "ms": 1e-3, "s": 1.0, "sek": 1.0, "min": 60.0, "h": 3600.0, "godz": 3600.0}
_VALUE = re.compile(r"([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+))(\D*)")


def parse(text: str, unit: str) -> float | None:
    """The number in `text`, expressed in the field's `unit`.

    Args:
        text: What the user typed; spaces are ignored, the decimal sign is a dot or a comma.
        unit: The field's unit ("ms", "s", "min", "µs", "%", a word, or "").

    Returns:
        The value, or None when the text is not a number or carries a unit that does not fit the field.
    """
    found = _VALUE.fullmatch("".join(text.split()))
    if found is None:
        return None
    number, suffix = float(found[1].replace(",", ".")), found[2].rstrip(".").lower()
    own = "".join(unit.split()).rstrip(".").lower()
    if suffix and suffix != own:
        if suffix not in _TIME or own not in _TIME:
            return None
        number = number * _TIME[suffix] / _TIME[own]
    return number if math.isfinite(number) else None


def shown(value: float, decimals: int, point: str = ".") -> str:
    """`value` with at most `decimals` fractional digits, without trailing zeros."""
    text = f"{value:.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", point)


def equivalent(value: float, unit: str) -> str:
    """The same time in a unit that is easier to judge ("= 1.5 s"), or "" when the number is readable as it is."""
    if unit not in _TIME or value <= 0:
        return ""
    seconds = value * _TIME[unit]
    if unit in ("s", "min") and seconds >= _TIME["h"]:
        other, name = "h", _("godz.")
    elif unit == "ms" and seconds >= _TIME["s"]:
        other = name = "s"
    elif unit == "s" and seconds >= _TIME["min"]:
        other = name = "min"
    elif (unit == "s" and seconds < _TIME["s"]) or (unit == "µs" and seconds >= _TIME["ms"]):
        other = name = "ms"
    else:
        return ""
    return f"= {shown(seconds / _TIME[other], 2)} {name}"
