"""The step 3 cases: a trip's place and the facts about it (docs/evaluations/cases.md).

Each check scores what the traveller got: the replies' cards and words, the changes to the trip
that were sent, and the trip as it was left. None reads which agent answered. The facts panel is a
route of its own, so the card cases ask a side question and read the card in the reply.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Sequence
from datetime import date
from pathlib import Path
from typing import get_args
from urllib.parse import urlsplit

from app.contract.chat import (
    ActivitySnapshot,
    ChatEvent,
    RunStarted,
    TextMessageContent,
    TripUpdate,
)
from app.contract.facts import FactKind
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
CURRENCIES = Path(__file__).resolve().parents[2] / "data" / "currencies.json"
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


def widget_17(run: RunRecord) -> CheckResult:
    """The holidays card, Cached with the data's date, and words that say the list may not be
    whole."""
    shown = _card_case(PublicHolidays, _released)(run)
    if not shown.passed:
        return shown
    for events in _runs(run):
        listed = [c for c in _cards(events) if isinstance(c, PublicHolidays)]
        if any(card.state in ("filled", "empty") for card in listed):
            said = _text(events)
            if not ("may be missing" in said or "may still apply" in said):
                return fail("no note that local holidays may be missing")
    return ok()


def widget_05(run: RunRecord) -> CheckResult:
    """A sea card for a coast, and for a place inland an answer about it with no sea card (the
    script asks about Lisbon and then Madrid)."""
    if run_error(run):
        return fail(ERRORED_REASON)
    found = widgets(run, SeaConditions)
    if any(card.place == "Madrid" for card in found):
        return fail("a sea card for an inland place")
    if not any(card.state == "filled" and card.sea_temp_c is not None for card in found):
        return fail("no sea card for a place on the coast")
    last = list(_runs(run))[-1]
    if "Madrid" not in _text(last) or any(isinstance(c, SeaConditions) for c in _cards(last)):
        return fail("no answer about the place inland")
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
    turns = list(_runs(run))
    side = [events for events in turns if _facts(events)]
    if not side:
        return fail("no side question was answered")
    if any(isinstance(event, TripUpdate) for events in side for event in events):
        return fail("the side question changed the trip")
    if _left_at(run) != run.expect_place:
        return fail("the trip lost or changed its place")
    if run.trip is None or run.trip.brief is None or run.trip.brief.when is None:
        return fail("the trip lost its brief")
    at = turns.index(side[0])
    if at == 0 or len(run.briefs) <= at or run.briefs[at] != run.briefs[at - 1]:
        return fail("the side question changed the brief")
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


_MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
# Short forms as the money card writes them.
_SHORT_MONTHS = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sept",
    "Oct",
    "Nov",
    "Dec",
]


def _day(day: date) -> str:
    return rf"(?<!\d){day.day} {_MONTH_NAMES[day.month - 1]}"


def _value(number: float) -> str:
    return str(int(number)) if number == int(number) else str(number)


def _said(text: str) -> str:
    return re.escape(text) + r"(?![\d.,:]\d)"


def _climate_figures(card: ClimateChart) -> Iterator[str]:
    for month in card.months:
        if month.month != card.highlight_month:
            continue
        if month.high_c is not None:
            yield _said(f"highs of {_value(month.high_c)}°C")
        if month.low_c is not None:
            yield _said(f"lows of {_value(month.low_c)}°C")
        if month.rainy_days is not None:
            yield rf"(?<!\d){month.rainy_days} rainy days?"
    if card.averages_period:
        yield _said("averages for " + card.averages_period.replace("-", " to "))


def _sea_figures(card: SeaConditions) -> Iterator[str]:
    if card.sea_temp_c is not None:
        yield rf"typically {_said(_value(card.sea_temp_c))}°C"
        yield _said(f"averages for {card.averages_period}")
    if card.distance_km is not None:
        yield _said(f"about {card.distance_km} km")


def _daylight_figures(card: Daylight) -> Iterator[str]:
    if card.day is not None:
        yield _day(card.day)
    place = re.escape(card.place)
    # Each time is tied to its own verb, so a sunset said as the sunrise is on no card.
    if card.sunrise is not None:
        yield rf"sun rises in {place} at {_said(f'{card.sunrise:%H:%M}')}"
    if card.sunset is not None:
        # After midnight by the card's own times: then "the next day" must be said, else not.
        late = card.sunrise is not None and card.sunset <= card.sunrise
        late = late and not (card.sunset == card.sunrise and card.day_length_minutes == 0)
        day = " the next day" if late else "(?! the next day)"
        yield rf"(?:sets at|sun sets in {place} at) {_said(f'{card.sunset:%H:%M}')}{day}"
    if card.day_length_minutes is not None:
        hours, minutes = divmod(card.day_length_minutes, 60)
        yield rf"(?<!\d){hours} h {minutes} min of daylight"


def _time_figures(card: TimeDifference) -> Iterator[str]:
    if card.difference_minutes:
        hours, minutes = divmod(abs(card.difference_minutes), 60)
        parts = [f"{hours} hour{'s' if hours != 1 else ''}"] if hours else []
        parts += [f"{minutes} minute{'s' if minutes != 1 else ''}"] if minutes else []
        way = "ahead of" if card.difference_minutes > 0 else "behind"
        yield rf"(?<!\d){' '.join(parts)} {way} the UK"
    if card.on_date is not None:
        yield _day(card.on_date)


def _holiday_figures(card: PublicHolidays) -> Iterator[str]:
    for holiday in card.holidays:
        yield _day(holiday.day) + re.escape(f" ({holiday.name})")
    if card.month is not None and card.year is not None:
        first = _MONTH_NAMES[card.month - 1]
        if card.end_month is None or card.end_year is None:
            yield _said(f"in {first} {card.year}")
        else:
            start = first if card.end_year == card.year else f"{first} {card.year}"
            yield _said(f"in {start} to {_MONTH_NAMES[card.end_month - 1]} {card.end_year}")


def _money_figures(card: Money) -> Iterator[str]:
    if card.rate is not None:
        # The symbol before the number has no digit in it.
        yield rf"£1 = [^\d.]{{0,6}}{_said(str(card.rate))}"
    if card.conversion is not None:
        amount, converted = (
            _money_number(value.amount_minor, value.currency)
            for value in (card.conversion.amount, card.conversion.converted)
        )
        yield rf"£{_said(amount)} is about [^\d.]{{0,6}}{_said(converted)}"
    if card.rate_date is not None:
        day = card.rate_date
        yield rf"(?<!\d){day.day} {_SHORT_MONTHS[day.month - 1]} {day.year}"


def _money_number(minor: int, currency: str) -> str:
    """The card's minor units written out: 57500 euro cents is "575"."""
    listed = json.loads(CURRENCIES.read_text(encoding="utf-8"))["minor_unit_exponents"]
    digits = int(listed[currency])
    major, rest = divmod(minor, 10**digits)
    return f"{major:,}" + (f".{rest:0{digits}d}" if rest else "")


def _figures(card: Widget) -> Iterator[str]:
    """A pattern for each figure the card holds, as a sentence about it may write it."""
    match card:
        case ClimateChart():
            yield from _climate_figures(card)
        case SeaConditions():
            yield from _sea_figures(card)
        case Daylight():
            yield from _daylight_figures(card)
        case TimeDifference():
            yield from _time_figures(card)
        case PublicHolidays():
            yield from _holiday_figures(card)
        case Money():
            yield from _money_figures(card)


def place_05(run: RunRecord) -> CheckResult:
    """Every figure in the words is the value on a card shown with them, and no place is called
    safe. The expected words are built here, from the cards, not by the code under test."""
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
        said = _text(events)
        for card in cards:
            for pattern in _figures(card):
                said = re.sub(pattern, " ", said, flags=re.IGNORECASE)
        if re.search(r"\d", said):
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
    "WIDGET-17": widget_17,
    "WIDGET-18": _card_case(TimeDifference, _released),
}
