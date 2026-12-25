"""Reading a traveller's words as code reads them."""

from __future__ import annotations

import unicodedata

# Letters of other alphabets that look like Latin ones.
_LOOK_ALIKES = str.maketrans(
    "\u0430\u0435\u043e\u0440\u0441\u0445\u0443\u0456\u0455\u0458\u0501\u03bf\u03b1\u03b5\u03b9\u03bd\u03c1\u0131",
    "aeopcxyisjdoaeivpi",
)


def plain(text: str) -> str:
    """The words without the tricks that hide them: odd forms of letters, accents, characters of
    no width and letters of other alphabets that look like ours."""
    spread = unicodedata.normalize("NFKD", text)
    kept = "".join(c for c in spread if unicodedata.category(c) not in ("Cf", "Mn"))
    return " ".join(kept.casefold().translate(_LOOK_ALIKES).split())
