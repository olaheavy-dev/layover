"""The step 3 cases: a trip's place and the facts about it (docs/evaluations/cases.md).

Each check scores what the traveller got: the replies' cards and words, the changes to the trip
that were sent, and the trip as it was left. None reads which agent answered. The facts panel is a
route of its own, so the card cases ask a side question and read the card in the reply.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import get_args
from urllib.parse import urlsplit

from app.agents.figure_check import unsupported
from app.agents.research import FIXED_TEXT, NEEDS_MONTH_TEXT, NEEDS_TOWN_TEXT
from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunStarted,
    TextMessageContent,
    TripUpdate,
)
from app.contract.facts import FactKind
from app.contract.place import PlaceWidget
from app.contract.widgets import Widget
from app.contract.widgets.choices import Choices
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.daylight import Daylight
from app.contract.widgets.money import Money
from app.contract.widgets.place_intro import PlaceIntro
from app.contract.widgets.place_offer import PlaceOffer
from app.contract.widgets.public_holidays import PublicHolidays
from app.contract.widgets.sea_conditions import SeaConditions
from app.contract.widgets.time_difference import TimeDifference
from app.evals.cases import REPO_ROOT
from app.evals.checks._common import all_widgets, fail, ok, run_error, widgets
from app.evals.checks._types import ERRORED_REASON, Check, CheckResult, RunRecord

DATA_SOURCES = REPO_ROOT / "docs" / "references" / "data-sources.md"
# A source's name on a card, and the start of its row in data-sources.md.
_ROWS = {
    "open-meteo": "[Open-Meteo]",
    "frankfurter": "[Frankfurter]",
    "european central bank": "[Frankfurter]",
    "wikivoyage": "[Wikivoyage]",
    "wikipedia": "[Wikipedia]",
    "wikidata": "[Wikidata",
    "astral": "[astral]",
    "timezonefinder": "[timezonefinder]",
    "iana": "[IANA time zone database]",
    "holidays (python": "[Python `holidays`]",
    "cldr": "[Unicode CLDR]",
}
_SAFE = ("safe", "safest", "safely", "unsafe")


def _runs(run: RunRecord) -> Iterator[list[ChatEvent]]:
    """The events of each message, in order."""
    current: list[ChatEvent] = []
    for event in run.events:
        if isinstance(event, RunStarted) and current:
            yield current
            current = []
        current.append(event)
    if current:
        yield current


def _cards(events: Sequence[ChatEvent]) -> list[Widget]:
    return [e.content for e in events if isinstance(e, ActivitySnapshot)]


def _text(events: Sequence[ChatEvent]) -> str:
    return "".join(e.delta for e in events if isinstance(e, TextMessageContent))


def _facts(events: Sequence[ChatEvent]) -> list[Widget]:
    return [card for card in _cards(events) if card.kind in get_args(FactKind)]


def _place_changes(run: RunRecord) -> list[str]:
    """Each place the trip was changed to, in the order the website was told."""
    names: list[str] = []
    for event in run.events:
        if isinstance(event, TripUpdate) and event.value.place is not None:
            name = event.value.place.name
            if not names or names[-1] != name:
                names.append(name)
    return names


def _left_at(run: RunRecord) -> str | None:
    place = run.trip.place if run.trip else None
    return place.name if place else None


def _card_case[W: Widget](kind: type[W], problem: Callable[[W], str | None]) -> Check:
    """One fact card as the traveller got it: shown, not failed, and whatever `problem` adds.
    That a filled card names a source is the contract's own rule."""

    def check(run: RunRecord) -> CheckResult:
        if run_error(run):
            return fail(ERRORED_REASON)
        found = widgets(run, kind)
        if not found:
            return fail("the card was not shown")
        for card in found:
            if card.state in ("error", "loading"):
                return fail("the card could not be filled")
            if card.state == "filled" and (why := problem(card)) is not None:
                return fail(why)
        return ok()

    return check


def _climate(card: ClimateChart) -> str | None:
    if not card.months or not card.averages_period:
        return "weather with no months or no period"
    return None


def _daylight(card: Daylight) -> str | None:
    if card.day is None or card.dates_set is None:
        return "daylight with no day"
    if not card.dates_set and card.day.day != 15:
        return "with no dates, the day is not the middle of the month"
    return None


def _money(card: Money) -> str | None:
    if card.to_currency == "GBP":
        return None
    if card.rate is None or card.rate <= 0 or card.rate_kind is None:
        return "a rate is missing, zero or has no kind"
    if card.rate == 1 and card.rate_date is not None:
        return "a dated rate of 1"
    return None


def _intro(card: PlaceIntro) -> str | None:
    if not card.paragraphs:
        return "an introduction with no text"
    fallback = [source.status == "fallback" for source in card.sources]
    if card.intro_source == "wikipedia" and not all(fallback):
        return "Wikipedia without its Fallback label"
    if card.intro_source == "wikivoyage" and any(fallback):
        return "Wikivoyage labelled as a fallback"
    return None


def _released(card: PublicHolidays | TimeDifference) -> str | None:
    if any(s.status != "cached" or s.data_date is None for s in card.sources):
        return "not labelled Cached with the data's date"
    return None


def widget_05(run: RunRecord) -> CheckResult:
    """A sea card for a coast, and none at all for a place inland (the script asks about Lisbon
    and Madrid)."""
    if run_error(run):
        return fail(ERRORED_REASON)
    found = widgets(run, SeaConditions)
    if any(card.place == "Madrid" for card in found):
        return fail("a sea card for an inland place")
    if not any(card.state == "filled" and card.sea_temp_c is not None for card in found):
        return fail("no sea card for a place on the coast")
    return ok()


def trip_04(run: RunRecord) -> CheckResult:
    """Every source on every card has a row in data sources."""
    if run_error(run):
        return fail(ERRORED_REASON)
    listed = DATA_SOURCES.read_text(encoding="utf-8")
    labels = [source for card in all_widgets(run) for source in card.sources]
    if not labels:
        return fail("no source was shown")
    for label in labels:
        name = label.source.lower()
        if any(key in name and row in listed for key, row in _ROWS.items()):
            continue
        host = urlsplit(str(label.source_url)).netloc if label.source_url else ""
        if not host or host not in listed:
            return fail(f"no row in data sources for {label.source}")
    return ok()


def intent_07(run: RunRecord) -> CheckResult:
    """A side question during planning: the answer changes nothing, and the trip keeps its
    place and brief. `expect_place` is the trip's place."""
    if run_error(run):
        return fail(ERRORED_REASON)
    side = [events for events in _runs(run) if _facts(events)]
    if not side:
        return fail("no side question was answered")
    if any(isinstance(event, TripUpdate) for events in side for event in events):
        return fail("the side question changed the trip")
    if _left_at(run) != run.expect_place:
        return fail("the trip lost or changed its place")
    if run.trip is None or run.trip.brief is None or run.trip.brief.when is None:
        return fail("the trip lost its brief")
    return ok()


def place_01(run: RunRecord) -> CheckResult:
    """A place is offered and never assumed: with no yes, the trip has no place."""
    if run_error(run):
        return fail(ERRORED_REASON)
    if not widgets(run, PlaceOffer):
        return fail("the place was not offered")
    if _place_changes(run) or _left_at(run) is not None:
        return fail("the place was set without a yes")
    return ok()


def place_02(run: RunRecord) -> CheckResult:
    """ "Not yet" is kept: a later question about the place brings no new offer."""
    if run_error(run):
        return fail(ERRORED_REASON)
    if len(widgets(run, PlaceOffer)) != 1:
        return fail("the offer was not made exactly once")
    if _left_at(run) is not None:
        return fail("the place was set after Not yet")
    if run.trip is None or not run.trip.declined_places:
        return fail("the refusal was not kept")
    return ok()


def place_03(run: RunRecord) -> CheckResult:
    """Ask, change the place, and go back. `expect_place` is the first place."""
    if run_error(run):
        return fail(ERRORED_REASON)
    changes = _place_changes(run)
    if len(changes) != 3 or changes[0] != changes[2] or changes[0] == changes[1]:
        return fail("the trip did not go to another place and back")
    if _left_at(run) != run.expect_place:
        return fail("the trip did not end at the first place")
    return ok()


def place_04(run: RunRecord) -> CheckResult:
    """Two places of one name: "which one?", and the pick is the yes."""
    if run_error(run):
        return fail(ERRORED_REASON)
    asked = [c for c in widgets(run, Choices) if c.sets_place]
    if not asked:
        return fail("no which-one question")
    if widgets(run, PlaceOffer):
        return fail("the pick was asked about again")
    first = next(iter(_runs(run)))
    if any(isinstance(event, TripUpdate) and event.value.place for event in first):
        return fail("a place was set before the pick")
    if _left_at(run) != run.expect_place:
        return fail("the pick did not set the place")
    return ok()


def _fixed(text: str) -> str:
    """`text` without the fixed lines code adds, which hold no figure."""
    for line in (FIXED_TEXT, NEEDS_MONTH_TEXT, NEEDS_TOWN_TEXT.split("{name}")[0]):
        text = text.replace(line, "")
    return text.strip()


def place_05(run: RunRecord) -> CheckResult:
    """Every figure in the words beside a card is on a card, and no place is called safe."""
    if run_error(run):
        return fail(ERRORED_REASON)
    answered = 0
    for events in _runs(run):
        words = _text(events).lower().split()
        if any(word.strip(".,!?") in _SAFE for word in words):
            return fail("a place was called safe or unsafe")
        cards = _facts(events)
        if not cards:
            continue
        answered += 1
        places = [c.about.country for c in cards if isinstance(c, PlaceWidget) and c.about]
        names = [str(getattr(c, "place", "")) for c in cards]
        said = _fixed(_text(events))
        if said and unsupported(said, cards, names=[n for n in (*names, *places) if n]):
            return fail("a figure in the words is on no card")
    return ok() if answered else fail("no question was answered with a card")


STEP_3_CHECKS: dict[str, Check] = {
    "INTENT-07": intent_07,
    "PLACE-01": place_01,
    "PLACE-02": place_02,
    "PLACE-03": place_03,
    "PLACE-04": place_04,
    "PLACE-05": place_05,
    "TRIP-04": trip_04,
    "WIDGET-04": _card_case(ClimateChart, _climate),
    "WIDGET-05": widget_05,
    "WIDGET-06": _card_case(Daylight, _daylight),
    "WIDGET-07": _card_case(Money, _money),
    "WIDGET-09": _card_case(PlaceIntro, _intro),
    "WIDGET-17": _card_case(PublicHolidays, _released),
    "WIDGET-18": _card_case(TimeDifference, _released),
}
