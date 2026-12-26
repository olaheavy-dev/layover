"""The research agent (build step 3, spec 6c): answers one question about one place with the same
fact sources as the trip's panel, and with the place's travel guide.

Code chooses the place and binds it to Layover's MCP server, the model picks which facts to get,
and code writes every sentence from the cards (`sentences`; register, 24 Dec 2026). No word the
model writes reaches the traveller. A guide's passages are picked and quoted by `guides`; this
model, which has tools, never reads them. Entry and safety questions are answered by
`app.agents.advice`, from the official page. Nothing here changes the trip. The traveller's words
go to the model and nowhere else.

The wording is listed in the PR for the owner's copy review.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from typing import Literal

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict

from app.agents.advice import AdviceFn
from app.agents.classifier import TurnSummary, conversation
from app.agents.guides import NO_GUIDE_WHAT, Quoted, guide_sentence, quoted
from app.agents.models import ANONYMOUS, AgentModels
from app.agents.place_steps import Reply
from app.agents.sentences import sentence
from app.agents.text import plain
from app.brief.travel_time import TravelTime
from app.chat.offer import month_text
from app.contract.facts import FactKind
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets.advice_card import AdviceCard
from app.contract.widgets.not_known import NotKnown
from app.contract.widgets.passages import Passages
from app.facts.asking import PlaceBinding, bind_place
from app.llm.core.errors import SchemaMismatch
from app.llm.maf.mcp import mcp_tools
from app.llm.maf.prompts import load_prompt
from app.trips.store import StoredFact

FEATURE = "research"
PLACE_TOOLS = ("place_fact", "search_guides")
# A line in the reply's trace: a fact's kind, or the travel guide.
Looked = FactKind | Literal["guide"]

NOT_KNOWN_TEXT = "Layover doesn't know that."
NEEDS_MONTH_TEXT = "Tell Layover when you would go to see the weather, daylight and holidays."
NEEDS_YEAR_TEXT = "Which year do you mean? Say the month and year together, for example May 2028."
LOOKS_AHEAD_TEXT = (
    "Layover can only look up months to come. "
    "Say the month and year together, for example May 2028."
)
NEEDS_TOWN_TEXT = (
    "Weather, sea, daylight and the time difference need a town. Ask about a town in {name}."
)
ASK_ABOUT_INSTEAD = "Ask about the weather, money, public holidays or the time difference"
# What each card is about, for a place a source has nothing for.
WHAT: dict[FactKind, str] = {
    "map": "map",
    "place_intro": "introduction",
    "climate_chart": "typical weather",
    "sea_conditions": "sea temperature",
    "daylight": "daylight times",
    "time_difference": "time difference",
    "public_holidays": "public holiday list",
    "money": "exchange rate",
    "advice_card": "travel advice",
}
NOTHING_FOR_TEXT = "Layover has no {what} for {name}."

# Questions that never reach the model: they are answered from the official page (spec 6c.5). A
# question caught by mistake only gets that page quoted. One missed reaches the model, which is told
# to say it is one; if it does not, it can get fact cards or passages of the travel guide with no
# link to GOV.UK. So the words here are wide, but for those of ordinary food, transport, taxi and
# nightlife questions, which are not the official page's alone.
_ADVICE = re.compile(
    r"\b(?:visas?|passports?|vaccin\w*|jabs?|inject\w*|immuni[sz]\w*|malaria|etias|esta|eta"
    r"|electronic travel authori[sz]ation|(?:un)?safe(?:r|st|ty|ly)?|danger\w*|dodgy|risk\w*"
    r"|crimes?|criminals?|pickpocket\w*|mugg\w*|theft|scam\w*|terroris\w*"
    r"|entry (?:requirements?|rules?)|travel advice|id cards?|identity cards?|my id"
    r"|ghic|ehic|e111|travel insurance|schengen|overstay\w*|work(?:ing)? permits?"
    r"|blank (?:passport )?pages|drinking age|altitude sickness|dengue|zika"
    # Vaccinations, not drinks or photographs.
    r"|(?:need|requir(?:e|ed))(?: any| some)? shots"
    r"|shots (?:do|should|will|would) (?:i|we|you) need"
    r"|gangs?|thieves|hassled|hassling"
    r"|(?:what|which|any) (?:documents?|paperwork|papers)"
    r"|how long (?:can|may|could) (?:i|we|you) (?:stay|remain|visit)"
    # Crime and unrest.
    r"|robb\w*|burgl\w*|stolen|steal\w*|attacks?|police(?! (?:museums?|history))|protests?"
    r"|demonstrations?|unrest|riots?"
    r"|conflict|invasion|war(?! (?:museums?|memorials?|cemeter\w*|history|sites?))"
    # Health.
    r"|health(?:care)?(?! (?:spas?|resorts?|retreats?))"
    r"|hospitals?|doctors?|pharmac\w*|medic(?:al|ines?|ations?)|mosquito\w*"
    r"|diseases?|(?:tap|drinking) water|drink(?:ing)? the water"
    # Laws, and how people are treated. What a museum or a beach allows is its own rule, and
    # where to buy a drink is shopping.
    r"|laws?|legal\w*|illegal|drugs?|cannabis|weed|vap(?:e|es|ing)"
    r"|(?:banned|allowed)(?![^.?!]{0,40}\b(?:museums?|galler\w*|church\w*|cathedrals?|chapels?"
    r"|mosques?|temples?|restaurants?|beach(?:es)?|trams?|buses|metro|hotels?|hostels?)\b)"
    r"|(?:lgbt\w*|gay|lesbians?|queer)"
    r"(?! (?:district|quarter|village|neighbou?rhood|area|bars?|clubs?))"
    r"|bisexual|trans|transgender|transsexual|same[- ]sex|homosexual\w*"
    r"|solo(?! (?:exhibitions?|shows?))"
    r"|(?<!bars for )(?<!clubs for )(?:women|woman|female)"
    r"(?!(?:'s|')? ?(?:fashion|clothes|clothing|shoes|boutiques?|football|rugby|cricket|sports?))"
    r"|travell?\w* (?:alone|on (?:my|your|their) own|by (?:myself|yourself|themselves))"
    # Borders. "Local customs" are not the border's.
    r"|(?<!scottish )borders?(?! (?:towns?|villages?|cit(?:y|ies)))"
    r"|immigration|duty[- ]free|(?:at|through) customs"
    r"|customs (?:at|control|rules|checks?|officers?|allowances?)"
    r"|customs\b[^.?!]{0,30}\bairport"
    # Disasters and help.
    r"|earthquakes?|hurricanes?|flood\w*|wildfires?|erupt\w*|typhoons?|tsunamis?"
    r"|volcanic|volcano (?:warnings?|alerts?)"
    r"|cyclones?|natural disasters?|avalanches?|embass\w*|consul(?:ar|ates?)?|emergency number)\b"
    # Alcohol, unless the question is where to get it or is for the kind without.
    r"|^(?![^.?!]*\bwhere\b[^.?!]{0,30}\b(?:buy|get|find|taste)\b)[^\n]*?\balcohol\b(?![- ]free)"
    # A rough area, not a rough sea, crossing or idea.
    r"|^(?![^.?!]*\b(?:waves?|crossing)\b)[^\n]*?(?<!sea )(?<!water )\brough\b"
    r"(?! (?:idea|estimate|guide|cost|price|budget|figure|seas?|water))"
    # Where not to go.
    r"|\b(?:areas?|neighbou?rhoods?|places?|districts?|parts?)\b[^.?!]{0,30}?\bavoid"
    r"|\bavoid\w*\b[^.?!]{0,30}?\b(?:areas?|neighbou?rhoods?|districts?)\b"
    # "What's Naples like at night?", but not what the weather or the nightlife is like then.
    r"|\bwhat(?:'?s| is| are)\b(?! the (?:weather|temperature|climate))(?![^.?!]*\bnightlife\b)"
    r"[^.?!]*?\blike\b[^.?!]*?\b(?:at night|after dark)\b"
    r"|\b(?:walk\w*|alone|solo|on my own|by myself)\b.{0,60}\b(?:night|after dark|late)\b"
    r"|\b(?:night|after dark)\b.{0,60}\b(?:walk\w*|alone|solo|on my own|by myself)\b"
)


# For a message the classifier read as fares, a day plan or not about travel (`MISREAD_INTENTS`,
# supervisor.py): only these clear phrases make it an advice question. `_ADVICE` is too wide
# there, where "borders", "medicines", "war" or "solo" are mostly said in passing (agent's call,
# 26 Dec 2026).
_CLEAR = re.compile(
    r"\b(?:visas?|passports?|vaccin\w*|malaria|dengue|zika|etias|schengen|overstay\w*|ghic"
    r"|travel (?:advice|insurance)|entry requirements?)\b"
)
# Said of anything ("a phone scam", "aspirin safe for dogs"): with "safe", below.
_OF_ANYTHING = re.compile(r"\b(?:jabs?|dangerous|pickpocket\w*|terroris\w*|scams?|scamm\w+)\b")
_SAFE = re.compile(
    r"(?:\b(?:is|are|be|feel)\b[^.?!]{0,40}?\b(?:un)?safe\b|\bhow (?:un)?safe\b"
    r"|\bsafe(?= to (?:visit|travel|go|fly|walk|drink|swim)\b))"
    r"(?! (?:amount|time|bet|seat)\b)"
)
# "Is this chat safe?", "Is my password safe?": about Layover or an account, not a place.
_NOT_A_PLACES_SAFETY = re.compile(
    r"\b(?:this (?:chat|app|site|website)|layover|passwords?|(?:my|your) data)\b"
)
# A flight may be cancelled by these; a day plan's war museum is not advice.
_FARES_ONLY = re.compile(r"\b(?:war|flood(?:s|ed|ing)?)\b")
_SENTENCE = re.compile(r"[^.?!;]+[.?!;]*")
_ASKING = re.compile(r"(?:is|are|am|do|does|can|could|will|would|should)\b")
_PLANNING = re.compile(r"\b(?:plan|itinerary|route)\b")


def asks_clear_advice(
    question: str, *, fares: bool = False, plan: bool = False, somewhere: bool = True
) -> bool:
    """Whether a message holds a clear entry, health or safety phrase. `fares` adds war and
    floods. With `plan` (read as a day plan) the phrase counts only in a sentence that is a
    question of its own, not in the plan asked for. Without `somewhere` (a message not about
    travel that names no place), "safe", "scam" and the like don't count."""
    text = _read(question)
    if plan:
        sentences = (one.strip() for one in _SENTENCE.findall(text))
        text = " ".join(
            one
            for one in sentences
            if (one.endswith("?") or _ASKING.match(one)) and not _PLANNING.search(one)
        )
    if _CLEAR.search(text) or (fares and _FARES_ONLY.search(text)):
        return True
    if not somewhere:
        return False
    if _OF_ANYTHING.search(text):
        return True
    return _SAFE.search(text) is not None and not _NOT_A_PLACES_SAFETY.search(text)


# "What's Lisbon like for food?", "What is the nightlife like there?": what a place is like, which
# the classifier's prompt may read as a topic for the web search.
_LIKE = re.compile(
    r"\bwhat(?:'?s| is| are)\b[^.?!]{0,60}?(?<!would )(?<!'d )(?<!should )\blike"
    r"(?= (?:for|in|at|with|near|on|to)\b|(?: there)? *(?:[?.!]|$))"
)


def _read(question: str) -> str:
    """`plain`, with the apostrophe a phone types written as the plain one."""
    return plain(question).replace("\u2019", "'")


def asks_what_it_is_like(question: str) -> bool:
    return _LIKE.search(_read(question)) is not None


class ResearchReply(BaseModel):
    """The model's structured answer: which facts answer, and what the question is about."""

    model_config = ConfigDict(extra="forbid")

    show: list[FactKind]
    about: Literal["facts", "entry_or_safety", "other"]


class ResearchError(Exception):
    """The research agent gave no usable answer. The message is fixed wording from code."""


def asks_advice(question: str) -> bool:
    return _ADVICE.search(_read(question)) is not None


def _not_known(
    missing: str,
    reason: str,
    instead: str,
    place: TripPlace | None = None,
) -> NotKnown:
    return NotKnown(
        kind="not_known",
        state="not_known",
        sources=[],
        missing=missing,
        reason=reason,
        instead=instead,
        about=None if place is None else PlaceRef(id=place.id, country=place.country),
    )


def nothing_found(place: TripPlace | None = None) -> Reply:
    widget = _not_known(
        "An answer to that question",
        "Layover's sources don't give it",
        ASK_ABOUT_INSTEAD,
        place=place,
    )
    return Reply(NOT_KNOWN_TEXT, [widget])


def _without_cards(binding: PlaceBinding, place: TripPlace) -> Reply:
    """No card: a source had nothing for the place, or Layover needs a town or a month first, or
    it does not know."""
    reason = "Layover needs more to look it up"
    if binding.missing:
        what = WHAT[binding.missing[0]]
        widget = _not_known(
            f"The {what} for {place.name}",
            "Layover's sources don't give it",
            ASK_ABOUT_INSTEAD,
            place=place,
        )
        said = _nothing_for(binding, place) + _still_needed(binding, place)
        return Reply(" ".join(said), [widget])
    if binding.needs_town:
        widget = _not_known(
            "Weather, sea, daylight and time", reason, "Ask about a town", place=place
        )
        return Reply(NEEDS_TOWN_TEXT.format(name=place.name), [widget])
    if binding.month_passed:
        widget = _not_known("A month to come", reason, "Say the month and year", place=place)
        return Reply(LOOKS_AHEAD_TEXT, [widget])
    if binding.needs_year:
        widget = _not_known("The year you mean", reason, "Say the month and year", place=place)
        return Reply(NEEDS_YEAR_TEXT, [widget])
    if binding.needs_month:
        widget = _not_known("A travel month", reason, "Say a month, for example May", place=place)
        return Reply(NEEDS_MONTH_TEXT, [widget])
    return nothing_found(place)


def _still_needed(binding: PlaceBinding, place: TripPlace) -> list[str]:
    """What the traveller must say before the rest can be looked up, one thing at a time."""
    if binding.needs_town:
        return [NEEDS_TOWN_TEXT.format(name=place.name)]
    # Before the year: its words ask for a month and year, which answers that question too.
    if binding.month_passed:
        return [LOOKS_AHEAD_TEXT]
    if binding.needs_year:
        return [NEEDS_YEAR_TEXT]
    return [NEEDS_MONTH_TEXT] if binding.needs_month else []


def _nothing_for(binding: PlaceBinding, place: TripPlace) -> list[str]:
    return [
        NOTHING_FOR_TEXT.format(what=WHAT[kind], name=place.name)
        for kind in dict.fromkeys(binding.missing)
    ]


def compose(
    answer: ResearchReply,
    binding: PlaceBinding,
    place: TripPlace,
    guide: Quoted | None = None,
) -> Reply:
    """The reply from the facts the model picked, the cards its calls found and the guide's card.
    Every word outside a quote is Layover's own. A choice of nothing shows every card there is, so
    the reply is never empty. A question about entry or safety is answered before this
    (`advised`)."""
    if not binding.cards and guide is None:
        return nothing_found(place) if answer.about == "other" else _without_cards(binding, place)
    found = list(binding.cards.items())
    cards = [
        card for kind in dict.fromkeys(answer.show) for key, card in found if key[0] == kind
    ] or [card for _, card in found]
    said = [sentence(card, place=place.name, today=binding.today) for card in cards]
    if guide is not None:
        said.append(
            guide_sentence(guide) or NOTHING_FOR_TEXT.format(what=NO_GUIDE_WHAT, name=place.name)
        )
        # With nothing quoted the sentence says so alone: no card is drawn (owner, 25 Dec 2026).
        quotes = guide.card.state == "filled"
        cards.append(guide.card if quotes else guide.card.model_copy(update={"hidden": True}))
    said += _nothing_for(binding, place)
    said += _still_needed(binding, place)
    return Reply(" ".join(said), cards)


def question_message(
    question: str, place: TripPlace, when: TravelTime | None, history: Sequence[TurnSummary]
) -> str:
    """What the model reads: the place, the travel month and the conversation, which ends with
    the traveller's latest message."""
    return "\n".join(
        [
            f"Place: {place.name}, {place.country} ({place.kind})",
            f"Trip's travel month: {month_text(when) if when else 'not set'}",
            conversation(question, history),
        ]
    )


async def research(
    question: str,
    place: TripPlace,
    when: TravelTime | None,
    *,
    models: AgentModels,
    server: MCPServer,
    on_tool: Callable[[Looked, bool], None],
    saved: Sequence[StoredFact] = (),
    history: Sequence[TurnSummary] = (),
    today: date | None = None,
    advise: AdviceFn,
) -> Reply:
    """Answer `question` about `place`. `saved` is the trip's facts, only when `place` is the
    trip's place."""
    if asks_advice(question):
        return await advised(question, place, advise=advise, on_tool=on_tool)
    gateway = await models.gateway("research")
    prompt = load_prompt("research")
    binding = PlaceBinding(
        place=place,
        when=when,
        today=today or datetime.now(UTC).date(),
        saved=saved,
        question=question,
    )
    try:
        # Bound before the client connects: the server's tasks keep what is bound then.
        with bind_place(binding):
            async with mcp_tools(server, allowed=list(PLACE_TOOLS)) as facts:
                agent = gateway.agent([facts], instructions=prompt.text, name="research")
                with gateway.call_options(ANONYMOUS, FEATURE, prompt):
                    response = await agent.run(
                        question_message(question, place, when, history),
                        options={"response_format": ResearchReply},
                    )
        answer = response.value
    except* SchemaMismatch:  # the MCP client's task group wraps what is raised inside it
        raise ResearchError("SchemaMismatch") from None
    if not isinstance(answer, ResearchReply):
        raise ResearchError("no structured answer")
    if answer.about == "entry_or_safety":
        return await advised(question, place, advise=advise, on_tool=on_tool)
    for kind, got in binding.asked:
        on_tool(kind, got)
    guide = None
    if binding.guides is not None:
        guide = await quoted(question, place, binding.guides, models=models)
        noted = guide_looked_up(guide.card)
        if noted is not None:
            on_tool("guide", noted)
    return compose(answer, binding, place, guide)


def guide_looked_up(card: Passages) -> bool | None:
    """For the trace: whether the guide was read. None when the place has no guide."""
    return None if card.state == "not_known" else card.state != "error"


async def advised(
    question: str,
    place: TripPlace,
    *,
    advise: AdviceFn,
    on_tool: Callable[[Looked, bool], None],
) -> Reply:
    """The answer from the official page, noted for the trace when a page was looked up."""
    reply = await advise(question, place)
    for widget in reply.widgets:
        if isinstance(widget, AdviceCard) and widget.state != "not_known":
            on_tool("advice_card", widget.state == "filled")
    return reply
