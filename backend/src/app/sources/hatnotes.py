"""Hatnotes: the notes at the top of a guide that point to another page (#487).

Wikivoyage writes them by hand, as an italic line, so a plain-text extract keeps only their words.
The rule is narrow, so that no opening sentence is taken for one: it knows these forms only.
"""

from __future__ import annotations

import re

_HATNOTE = re.compile(
    r"""["“][^"”]{1,40}["”] redirects here\b"""
    r"|Not to be confused with "
    r"|For (?:"
    r"other (?:places|uses|users|cities|towns)\b[^.]{0,80}?"
    r"|the (?:\w+ )?(?:city|town|village|municipality|county|island|state|province|suburb"
    r"|district|region|country|airport|lighthouse|microstate)\b[^.]{0,80}?"
    r"|[A-ZÀ-Þ][\w'-]*(?: [A-ZÀ-Þ][\w'-]*)* (?:of|in) (?:the )?[A-ZÀ-Þ][^.,]{0,60}"
    # What it points to: a page's title, or "the ... article".
    r"), (?:please )?see (?:[A-ZÀ-Þ]|the [^.]{1,60}? article\b)"
)
_MOST = 300


def is_hatnote(text: str) -> bool:
    return len(text) <= _MOST and _HATNOTE.match(text) is not None
