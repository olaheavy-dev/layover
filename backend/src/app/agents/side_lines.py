"""Layover's fixed replies that are words alone and answer no planning message: it can't help,
which country, one place at a time, the decline and the clarifying question. Each leaves a waiting
"which airport?" open (`app.agents.place_steps.open_airport_question`)."""

from __future__ import annotations

import re

from app.agents.clarify import is_own_question
from app.chat.offer import ASK_ONE_TEXT

# Fixed wording (listed in the PR for the owner's copy review). The decline is the approved sample
# wording (schemas/samples/chat/declined.json).
DECLINE_TEXT = 'I can\'t help with that. I plan trips: try "Three days in Porto".'
# "I can't help with that yet" is the approved wording (information architecture, "Web search").
CANT_HELP_TEXT = "I can't help with that yet."
WHICH_COUNTRY_TEXT = "Which country is {name} in? Tell Layover, and it will search for it."
ONE_PLACE_TEXT = "Ask about one place at a time, and Layover will search for it."

# Every fixed line; `{name}` stands for a place's name. The clarifying question has its own
# reader (`is_own_question`).
SIDE_LINES = (DECLINE_TEXT, CANT_HELP_TEXT, ONE_PLACE_TEXT, ASK_ONE_TEXT, WHICH_COUNTRY_TEXT)
_SIDE_LINE = re.compile("|".join(re.escape(t).replace(r"\{name\}", ".+?") for t in SIDE_LINES))


def is_side_line(text: str) -> bool:
    """Whether a reply's words are one of Layover's fixed side lines, and nothing else."""
    return _SIDE_LINE.fullmatch(text) is not None or is_own_question(text)
