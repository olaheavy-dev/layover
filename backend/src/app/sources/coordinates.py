"""A coordinate as the text an outside service expects: plain decimals, never "1e-05"."""


def coordinate(value: float) -> str:
    """At most 5 decimal places (about 1 m), without a trailing zero and never in exponent form.

    Python prints a small float such as 0.00001 as "1e-05", which Overpass and the FSA API may
    not read; this matters near the Greenwich meridian (longitude 0).
    """
    text = f"{value:.5f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text
