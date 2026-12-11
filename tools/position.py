"""One rule for a map position, shared by the refresh tools (standard library only).

A position is kept to 4 decimal places (about 11 m), the precision the contract says places and airports
carry (`GeoPoint`, backend/src/app/contract/widgets/_parts.py). Rounding is half up, away from zero (the
agent's call: the plan fixes 4 places and names no rule; a half at the 5th place is about 0.5 m).

A position that is missing, not a number, outside latitude -90 to 90 or longitude -180 to 180, or exactly
0, 0 is no position: `round_position` gives None, and the tool leaves the field out (decision 0011, rule 4:
missing data is never shown as zero).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PLACES = Decimal("0.0001")


def _one(value: object, limit: int) -> Decimal | None:
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    if not number.is_finite() or abs(number) > limit:
        return None
    return number.quantize(PLACES, rounding=ROUND_HALF_UP)


def round_position(lat: object, lon: object) -> tuple[float, float] | None:
    """(lat, lon) to 4 places, or None when there is no valid position."""
    la, lo = _one(lat, 90), _one(lon, 180)
    if la is None or lo is None or (la == 0 and lo == 0):
        return None
    # `+ 0.0` turns -0.0 (from -0.00004) into 0.0, so the file never holds "-0.0".
    return float(la) + 0.0, float(lo) + 0.0
