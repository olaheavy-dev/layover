"""Hatnotes: the notes at the top of a guide that point to another page (#487).

Wikivoyage writes them by hand, as an italic line, so a plain-text extract keeps only their words.
The rule is narrow, so that no opening sentence is taken for one: it knows these forms only.
"""

from __future__ import annotations

import re

# A page's title, as a note names it: capitalised, and with no full stop but an abbreviation's.
_TITLE = r"(?=[A-ZÀ-Þ])(?:(?:St|Mt|Ft)\. |[^.!?;]){1,80}?"
_SEE = rf", (?:please )?see (?:{_TITLE}|the [^.]{{1,60}}? article)"
_FOR = (
    r"For (?:"
    r"other (?:places|uses|users|cities|towns)\b[^.]{0,80}?"
    r"|the (?:\w+ )?(?:city|town|village|municipality|county|island|state|province|suburb"
    r"|district|region|country|airport|lighthouse|microstate)(?: (?:in|of|on) [^.,]{1,60})?"
    r"|[A-ZÀ-Þ][\w'-]*(?: [A-ZÀ-Þ][\w'-]*)* (?:of|in) (?:the )?[A-ZÀ-Þ][^.,]{0,60}"
    rf"){_SEE}"
)
_SENTENCE = (
    "(?:"
    rf"""["“][^"”]{{1,40}}["”] redirects here(?:; for [^.]{{1,150}}?{_SEE})?"""
    r"|Not to be confused with (?:(?:St|Mt|Ft)\. |[^.!?;])+"
    rf"|{_FOR}"
    ")"
)
# Every sentence of the line must be a note: words after one are the guide's own.
_HATNOTE = re.compile(rf"(?:{_SENTENCE}(?:\.(?: |$)|$))+")
_MOST = 300


def is_hatnote(text: str) -> bool:
    return len(text) <= _MOST and _HATNOTE.fullmatch(text) is not None
