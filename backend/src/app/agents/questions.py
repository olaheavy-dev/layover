"""Which of Layover's replies ask the traveller something, and the one step that follows: a brief
summary waiting for a "yes" no longer does (the next "yes" answers the newer question)."""

from __future__ import annotations

import re
from dataclasses import replace

from app.agents.clarify import is_own_question
from app.agents.place_steps import WHICH_PLACE_TEXT, Reply
from app.agents.research import (
    LOOKS_AHEAD_TEXT,
    NEEDS_MONTH_TEXT,
    NEEDS_TOWN_TEXT,
    NEEDS_YEAR_TEXT,
)
from app.agents.side_lines import ONE_PLACE_TEXT, WHICH_COUNTRY_TEXT
from app.brief.state import BriefState
from app.chat.offer import ASK_ONE_TEXT, MANY_NAMED_TEXT
from app.contract.widgets.choices import Choices

# Layover's questions and requests for an answer; `{name}` stands for a place's name. A question
# about the place that comes with an offer or a "which one?" card is caught by the card or by
# `with_answer`; the clarifying question has its own reader (`is_own_question`).
QUESTIONS = (
    WHICH_PLACE_TEXT,
    NEEDS_YEAR_TEXT,
    LOOKS_AHEAD_TEXT,
    NEEDS_MONTH_TEXT,
    NEEDS_TOWN_TEXT,
    MANY_NAMED_TEXT,
    ASK_ONE_TEXT,
    ONE_PLACE_TEXT,
    WHICH_COUNTRY_TEXT,
)
_QUESTION = re.compile("|".join(re.escape(t).replace(r"\{name\}", ".+?") for t in QUESTIONS))


def asks_a_question(reply: Reply) -> bool:
    # Searched, not matched: a question may follow other sentences of the same reply.
    if _QUESTION.search(reply.text) is not None or is_own_question(reply.text):
        return True
    return any(isinstance(widget, Choices) for widget in reply.widgets)


def behind_its_question(reply: Reply, brief: BriefState) -> Reply:
    """`reply`, with a waiting `brief` set to "editing" when the reply asks something else. A
    reply that carries its own brief (the summary, a brief question) is left as it is."""
    if brief.brief_state != "waiting" or reply.brief is not None or not asks_a_question(reply):
        return reply
    return replace(reply, brief=replace(brief, brief_state="editing"))
