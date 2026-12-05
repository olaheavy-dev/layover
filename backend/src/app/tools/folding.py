"""Accent, case and punctuation folding shared by the word-list check and place matching."""

from __future__ import annotations

import re
import unicodedata

# Letters that NFKD does not split into a base letter and an accent.
_FOLD = str.maketrans(
    {
        "ł": "l",
        "Ł": "L",
        "ø": "o",
        "Ø": "O",
        "đ": "d",
        "Đ": "D",
        "ß": "ss",
        "æ": "ae",
        "Æ": "AE",
        "œ": "oe",
        "Œ": "OE",
        "\u0131": "i",  # dotless i
        "\u00d0": "D",  # eth, which looks like Đ
        "\u00f0": "d",
        "\u00de": "Th",
        "\u00fe": "th",
    }
)
# Typographic apostrophes (U+2019 and the like), written as "'" before names are read.
_APOSTROPHES = str.maketrans(
    dict.fromkeys("\u2019\u2018\u201b\u02bc\u02bb\u2032\u00b4\u0060\uff07", "'")
)


def _invisible_removed(text: str) -> str:
    """Without format characters (zero-width spaces, soft hyphens and the like), which can hide
    inside a name."""
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def fold(text: str) -> str:
    """Lower case, no accents, one space between words ("Málaga's" is "malaga s", "Łukasz" is
    "lukasz"). Letters in other scripts are kept ("Мария" is "мария"); any other character
    separates words. Text in a script written without spaces (Chinese, say) only matches as a
    whole word."""
    text = _invisible_removed(text).translate(_APOSTROPHES).translate(_FOLD)
    decomposed = unicodedata.normalize("NFKD", text)
    letters = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(re.sub(r"[\W_]+", " ", letters.casefold()).split())
