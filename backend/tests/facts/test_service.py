"""The gathering service (`app.facts`): what is due, what arrives and what each card says.
Written before the code; before it exists every test fails at import.

The sources here are fakes, except where a test names the real registry."""

from __future__ import annotations

import asyncio
import importlib
import pkgutil
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, get_args

import httpx
import pytest
import tzdata  # type: ignore[import-untyped]  # it ships no types
from structlog.testing import capture_logs

from app.contract.common import SourceLabel
from app.contract.facts import DATED_KINDS, FactAbsent, FactKind, FactReady
from app.contract.widgets import Widget
from app.contract.widgets.climate_chart import ClimateChart
from app.contract.widgets.money import Money
from app.contract.widgets.place_intro import PlaceIntro
from app.contract.widgets.public_holidays import PublicHolidays
from app.contract.widgets.sea_conditions import SeaConditions
from app.facts import FactContext, FactSource, kinds, registry, scripted
from app.facts.service import due, expected, gather
from app.sources import time_difference
from app.trips.store import StoredFact
from tests.facts.places import LISBON, LONDON, NOWHERE, TROMSO, days, month

pytestmark = pytest.mark.anyio

MAY = month(2027, 5)
LABEL = SourceLabel(status="cached", source="A test", data_date=date(2026, 12, 1))


@pytest.fixture
def outside_calls() -> list[httpx.Request]:
    return []


class NoRoom:
    """A cache with nothing stored and no calls left, so no source that reads it goes outside."""

    async def through(self, *args: Any, **kwargs: Any) -> None:
        return None


@pytest.fixture
async def ctx(outside_calls: list[httpx.Request]) -> AsyncIterator[FactContext]:
    def refuse(request: httpx.Request) -> httpx.Response:
        outside_calls.append(request)
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as client:
        yield FactContext(
            place=LISBON,
            when=MAY,
            client=client,
            cache=NoRoom(),  # type: ignore[arg-type]  # weather and sea: nothing left
            today=date(2026, 12, 22),
        )


def _with(ctx: FactContext, **changes: Any) -> FactContext:
    values = {name: getattr(ctx, name) for name in ctx.__dataclass_fields__}
    return FactContext(**{**values, **changes})


def _card(kind: FactKind, state: str = "filled") -> Widget:
    """A small card of `kind`, with no `about`: the service sets it."""
    if kind == "sea_conditions":
        return SeaConditions(kind=kind, state=state, place="Lisbon", sources=[LABEL])
    if kind == "public_holidays":
        return PublicHolidays(kind=kind, state=state, place="Lisbon", sources=[LABEL])
    assert kind == "money"
    return Money(kind="money", state=state, sources=[LABEL])


def _source(
    kind: FactKind,
    *,
    delay: float = 0,
    fails: bool = False,
    applies: bool = True,
    max_age: timedelta | None = None,
    timeout_s: float = 5,
    calls: list[str] | None = None,
) -> FactSource:
    async def fetch(context: FactContext) -> Widget | None:
        if calls is not None:
            calls.append(kind)
        await asyncio.sleep(delay)
        if fails:
            raise RuntimeError("secret words from a provider")
        return _card(kind) if applies else None

    dated = kind in DATED_KINDS
    return FactSource(
        kind=kind,
        needs_month=dated,
        max_age=max_age,
        timeout_s=timeout_s,
        params=registry.month_params if dated else registry.no_params,
        fetch=fetch,
        unavailable=lambda context: _card(kind, "error"),
    )


async def _run(ctx: FactContext, sources: list[FactSource]) -> list[tuple[str, Widget | None]]:
    return [item async for item in gather(ctx, sources)]


def _stored(
    kind: FactKind, params: str, widget: Widget | None, age: timedelta = timedelta()
) -> StoredFact:
    return StoredFact(kind, params, widget, datetime.now(UTC) - age)


async def test_facts_arrive_as_they_finish(ctx: FactContext) -> None:
    sources = [_source("money", delay=0.05), _source("public_holidays")]

    assert [kind for kind, _ in await _run(ctx, sources)] == ["public_holidays", "money"]


async def test_a_failing_source_is_unavailable_and_the_rest_fill(ctx: FactContext) -> None:
    sources = [_source("money", fails=True), _source("public_holidays", delay=0.02)]

    with capture_logs() as logs:
        found = dict(await _run(ctx, sources))

    money, holidays = found["money"], found["public_holidays"]
    assert isinstance(money, Money)
    assert isinstance(holidays, PublicHolidays)
    assert (money.state, holidays.state) == ("error", "filled")
    assert money.about is not None
    assert (money.about.id, money.about.country) == ("Q597", "Portugal")
    assert holidays.about == money.about
    assert [line["event"] for line in logs] == ["fact_source_failed"]
    assert "secret words" not in str(logs)


async def test_a_slow_source_stops_at_its_limit(ctx: FactContext) -> None:
    sources = [_source("money", delay=30, timeout_s=0.02)]

    async with asyncio.timeout(5):
        [(_, card)] = await _run(ctx, sources)

    assert card is not None
    assert card.state == "error"


async def test_a_source_that_answers_with_another_kind_is_unavailable(ctx: FactContext) -> None:
    async def wrong(context: FactContext) -> Widget | None:
        return _card("money")

    source = _source("public_holidays")
    bad = FactSource(**{**source.__dict__, "fetch": wrong})

    [(_, card)] = await _run(ctx, [bad])

    assert card is not None
    assert (card.kind, card.state) == ("public_holidays", "error")


async def test_nothing_is_due_when_all_is_fresh(ctx: FactContext) -> None:
    sources = [_source("money", max_age=timedelta(days=1)), _source("public_holidays")]
    stored = [
        _stored("money", "", _card("money"), timedelta(hours=23)),
        _stored("public_holidays", "2027-05", _card("public_holidays"), timedelta(days=400)),
    ]

    assert due(sources, stored, ctx, None) == []


async def test_an_old_fact_is_due_again(ctx: FactContext) -> None:
    sources = [_source("money", max_age=timedelta(days=1))]
    stored = [_stored("money", "", _card("money"), timedelta(days=1, minutes=1))]

    assert due(sources, stored, ctx, None) == sources


async def test_a_failed_fact_is_due_again(ctx: FactContext) -> None:
    sources = [_source("money")]

    assert due(sources, [_stored("money", "", _card("money", "error"))], ctx, None) == sources


async def test_new_dates_make_dated_facts_due(ctx: FactContext) -> None:
    holidays, money = _source("public_holidays"), _source("money")
    stored = [
        _stored("public_holidays", "2027-04", _card("public_holidays")),
        _stored("money", "", _card("money")),
    ]

    assert due([holidays, money], stored, ctx, None) == [holidays]


async def test_retry_fetches_one_fact(ctx: FactContext) -> None:
    holidays, money = _source("public_holidays"), _source("money")
    stored = [_stored("money", "", _card("money", "error"))]

    assert due([holidays, money], stored, ctx, "money") == [money]
    assert due([holidays, money], stored, ctx, "map") == []


async def test_retry_does_not_fetch_a_fresh_card(ctx: FactContext) -> None:
    money = _source("money", max_age=timedelta(days=1))
    holidays = _source("public_holidays")
    stored = [
        _stored("money", "", _card("money"), timedelta(hours=23)),
        _stored("public_holidays", "2027-05", _card("public_holidays"), timedelta(days=400)),
    ]

    assert due([holidays, money], stored, ctx, "money") == []
    assert due([holidays, money], stored, ctx, "public_holidays") == []


async def test_retry_fetches_a_missing_or_out_of_date_card(ctx: FactContext) -> None:
    money = _source("money", max_age=timedelta(days=1))
    old = [_stored("money", "", _card("money"), timedelta(days=1, minutes=1))]

    assert due([money], [], ctx, "money") == [money]
    assert due([money], old, ctx, "money") == [money]


async def test_no_month_skips_dated_facts(ctx: FactContext) -> None:
    holidays, money = _source("public_holidays"), _source("money")
    undated = _with(ctx, when=None)

    assert due([holidays, money], [], undated, None) == [money]
    assert due([holidays, money], [], undated, "public_holidays") == []


async def test_the_first_event_lists_the_expected_cards_without_the_sea(
    ctx: FactContext,
) -> None:
    assert expected(ctx, registry.SOURCES) == [
        "map",
        "place_intro",
        "climate_chart",
        "daylight",
        "time_difference",
        "public_holidays",
        "money",
        "advice_card",
    ]
    assert "time_difference" not in expected(_with(ctx, place=LONDON), registry.SOURCES)


async def test_holidays_cover_both_months_of_a_split_stay(ctx: FactContext) -> None:
    """Working: a stay from 28 December 2027 to 3 January 2028 touches both months. Portugal's
    mandatory holidays in them (Labour Code, article 234(1)) are 1, 8 and 25 December and
    1 January.
    Source: Lei n.º 8/2016, article 2 (see tests/sources/test_holidays.py).
    """
    stay = _with(ctx, when=days(date(2027, 12, 28), date(2028, 1, 3)))
    source = next(s for s in registry.SOURCES if s.kind == "public_holidays")

    [(_, card)] = await _run(stay, [source])

    assert isinstance(card, PublicHolidays)
    assert (card.year, card.month, card.end_year, card.end_month) == (2027, 12, 2028, 1)
    assert [h.day for h in card.holidays] == [
        date(2027, 12, 1),
        date(2027, 12, 8),
        date(2027, 12, 25),
        date(2028, 1, 1),
    ]
    assert source.params(stay) == "2027-12-28/2028-01-03"


async def test_a_fact_that_does_not_apply_is_stored_and_not_asked_again(
    ctx: FactContext,
) -> None:
    calls: list[str] = []
    source = _source("sea_conditions", applies=False, max_age=timedelta(days=90), calls=calls)
    kept: list[tuple[str, Widget | None]] = []

    async def keep(from_source: FactSource, widget: Widget | None) -> None:
        kept.append((from_source.kind, widget))

    found = [item async for item in gather(ctx, [source], keep=keep)]

    assert found == [("sea_conditions", None)]
    assert kept == [("sea_conditions", None)]
    stored = [_stored("sea_conditions", "2027-05", None, timedelta(days=89))]
    assert due([source], stored, ctx, None) == []
    assert calls == ["sea_conditions"]


@pytest.mark.parametrize("source", registry.SOURCES, ids=lambda source: source.kind)
async def test_does_not_apply_expires_after_the_sources_max_age(
    ctx: FactContext, source: FactSource
) -> None:
    """A source with a max_age asks again once a "does not apply" is that old; one with none never
    does (only new params do)."""
    age = source.max_age or timedelta(days=4000)
    young = _stored(source.kind, source.params(ctx), None, age - timedelta(minutes=1))
    old = _stored(source.kind, source.params(ctx), None, age + timedelta(minutes=1))

    assert due([source], [young], ctx, None) == []
    assert due([source], [old], ctx, None) == ([source] if source.max_age else [])


async def source_unavailable(context: FactContext) -> Widget | None:
    return _card("sea_conditions", "error")


@pytest.mark.parametrize("how", ["raises", "unavailable"])
async def test_a_failure_leaves_a_saved_does_not_apply_as_it_is(ctx: FactContext, how: str) -> None:
    """An inland place whose sea is asked again during an outage gets no Unavailable sea card."""
    source = _source("sea_conditions", max_age=timedelta(days=90), fails=how == "raises")
    if how == "unavailable":
        source = FactSource(**{**source.__dict__, "fetch": source_unavailable})
    stored = [_stored("sea_conditions", "2027-05", None, timedelta(days=91))]
    kept: list[tuple[str, Widget | None]] = []

    async def keep(from_source: FactSource, widget: Widget | None) -> None:
        kept.append((from_source.kind, widget))

    found = [item async for item in gather(ctx, [source], stored=stored, keep=keep)]

    assert found == [("sea_conditions", None)]
    assert kept == []


@pytest.mark.parametrize("kind", ["climate_chart", "sea_conditions"])
async def test_a_card_with_too_little_data_is_due_again_after_30_days(
    ctx: FactContext, kind: str
) -> None:
    """Working: 30 days, so not at 29 days and 23 hours, and at 30.
    Source: `app.sources.climate.GAP_KEPT`.
    """
    source = next(s for s in registry.SOURCES if s.kind == kind)
    card = (ClimateChart if kind == "climate_chart" else SeaConditions)(
        kind=kind,
        state="not_known",
        place="Lisbon",
        missing="Not enough years",
        sources=[LABEL],
    )

    def aged(age: timedelta) -> list[FactSource]:
        return due([source], [_stored(source.kind, "2027-05", card, age)], ctx, None)

    assert aged(timedelta(days=29, hours=23)) == []
    assert aged(timedelta(days=30)) == [source]


async def test_a_uk_place_is_never_asked_for_a_time_difference_or_advice(
    ctx: FactContext,
) -> None:
    calls: list[str] = []

    async def fetch(context: FactContext) -> Widget | None:
        calls.append("asked")
        return _card("money")

    sources = [
        FactSource(**{**_source("money").__dict__, "kind": kind, "fetch": fetch})
        for kind in ("time_difference", "advice_card")
    ]

    found = await _run(_with(ctx, place=LONDON), sources)

    assert sorted(found) == [("advice_card", None), ("time_difference", None)]
    assert calls == []


async def test_a_finished_fact_is_kept_when_nobody_reads_on(ctx: FactContext) -> None:
    kept: list[str] = []

    async def keep(source: FactSource, widget: Widget | None) -> None:
        await asyncio.sleep(0.02)
        kept.append(source.kind)

    sources = [_source("money"), _source("public_holidays"), _source("sea_conditions", delay=30)]
    results = gather(ctx, sources, keep=keep)
    async with asyncio.timeout(5):
        await anext(results)
        await results.aclose()

    assert sorted(kept) == ["money", "public_holidays"]


async def test_a_fact_that_cannot_be_saved_is_still_sent(ctx: FactContext) -> None:
    async def keep(source: FactSource, widget: Widget | None) -> None:
        raise RuntimeError("secret")

    with capture_logs() as logs:
        found = [item async for item in gather(ctx, [_source("money")], keep=keep)]

    assert [kind for kind, _ in found] == ["money"]
    assert [line["event"] for line in logs] == ["fact_not_saved"]
    assert "secret" not in str(logs)


async def _refresh(
    ctx: FactContext, source: FactSource, stored: list[StoredFact], retry: FactKind | None
) -> tuple[list[tuple[FactKind, Widget | None]], list[tuple[str, Widget | None]]]:
    """What is sent and what is saved when the due sources are asked over `stored`."""
    saved: list[tuple[str, Widget | None]] = []

    async def keep(from_source: FactSource, widget: Widget | None) -> None:
        saved.append((from_source.kind, widget))

    asked = due([source], stored, ctx, retry)
    assert asked == [source]
    sent = [item async for item in gather(ctx, asked, stored=stored, keep=keep)]
    return sent, saved


def _raising(kind: FactKind) -> FactSource:
    return _source(kind, fails=True, max_age=timedelta(days=1))


def _answering_unavailable(kind: FactKind) -> FactSource:
    async def fetch(context: FactContext) -> Widget | None:
        return _card(kind, "error")

    return FactSource(**{**_source(kind, max_age=timedelta(days=1)).__dict__, "fetch": fetch})


OLD = timedelta(days=2)
RETRY = pytest.mark.parametrize("retry", [None, "money"], ids=["run", "retry"])
FAILURE = pytest.mark.parametrize("failing", [_raising, _answering_unavailable])


@RETRY
@FAILURE
async def test_a_failure_does_not_replace_a_good_card(
    ctx: FactContext, failing: Any, retry: FactKind | None
) -> None:
    good = _card("money")

    sent, saved = await _refresh(ctx, failing("money"), [_stored("money", "", good, OLD)], retry)

    assert sent == [("money", good)]
    assert saved == []


@RETRY
@FAILURE
async def test_a_failure_over_an_unavailable_card_or_nothing_is_saved(
    ctx: FactContext, failing: Any, retry: FactKind | None
) -> None:
    for stored in ([_stored("money", "", _card("money", "error"), OLD)], []):
        sent, saved = await _refresh(ctx, failing("money"), stored, retry)

        assert [(kind, card.state) for kind, card in sent if card] == [("money", "error")]
        assert saved == sent


@pytest.mark.parametrize("retry", [None, "public_holidays"], ids=["run", "retry"])
async def test_a_failure_over_another_months_card_is_saved(
    ctx: FactContext, retry: FactKind | None
) -> None:
    stored = [_stored("public_holidays", "2027-04", _card("public_holidays"))]

    sent, saved = await _refresh(ctx, _raising("public_holidays"), stored, retry)

    assert [(kind, card.state) for kind, card in sent if card] == [("public_holidays", "error")]
    assert saved == sent


async def test_a_kept_live_card_is_sent_as_cached(ctx: FactContext) -> None:
    """Decision 0025: a value saved as Live and read back later shows as Cached."""
    fetched = datetime(2026, 12, 1, 9, tzinfo=UTC)
    live = Money(
        kind="money",
        state="filled",
        sources=[SourceLabel(status="live", source="A test", captured_at=fetched)],
    )
    stored = [StoredFact("money", "", live, fetched)]

    [(_, card)], _ = await _refresh(ctx, _raising("money"), stored, None)

    assert card is not None
    assert [(s.status, s.captured_at) for s in card.sources] == [("cached", fetched)]


async def test_a_kept_cards_inner_live_labels_are_sent_as_cached_too(ctx: FactContext) -> None:
    """Decision 0025, at every depth, as the website's `readBack.ts` does."""
    fetched = datetime(2026, 12, 1, 9, tzinfo=UTC)
    live = SourceLabel(status="live", source="A test", captured_at=fetched)
    card = Money(
        kind="money",
        state="filled",
        country="Portugal",
        currency_name="euro",
        currency_source=live,
        sources=[live],
    )
    stored = [StoredFact("money", "", card, fetched)]

    [(_, sent)], _ = await _refresh(ctx, _raising("money"), stored, None)

    assert isinstance(sent, Money)
    assert sent.currency_source is not None
    assert (sent.currency_source.status, sent.sources[0].status) == ("cached", "cached")
    assert sent.currency_source.captured_at == fetched
    assert card.currency_source is not None
    assert card.currency_source.status == "live"  # the saved card is not changed


@pytest.mark.parametrize("which", ["registry", "scripted"])
async def test_every_holidays_card_of_a_split_stay_names_both_months(
    ctx: FactContext, which: str
) -> None:
    stay = _with(ctx, when=days(date(2027, 12, 28), date(2028, 1, 3)))
    sources = registry.SOURCES if which == "registry" else scripted.SOURCES
    source = next(s for s in sources if s.kind == "public_holidays")
    nowhere = _with(stay, place=LISBON.model_copy(update={"country_code": None}))

    [(_, filled)] = await _run(stay, [source])
    [(_, not_known)] = await _run(
        nowhere, [next(s for s in registry.SOURCES if s.kind == "public_holidays")]
    )
    cards = [filled, not_known, source.unavailable(stay)]

    for card in cards:
        assert isinstance(card, PublicHolidays)
        assert (card.year, card.month, card.end_year, card.end_month) == (2027, 12, 2028, 1)


def test_the_registry_lists_every_module_in_kinds() -> None:
    modules = [
        importlib.import_module(f"{kinds.__name__}.{m.name}")
        for m in pkgutil.iter_modules(kinds.__path__)
    ]

    assert sorted(m.SOURCE.kind for m in modules) == sorted(s.kind for s in registry.SOURCES)
    assert [s.kind for s in registry.SOURCES] == list(get_args(FactKind))
    for source in registry.SOURCES:
        assert source.needs_month is (source.kind in DATED_KINDS)


@pytest.mark.parametrize("place", [LISBON, NOWHERE, LONDON], ids=["listed", "no-position", "uk"])
@pytest.mark.parametrize("which", ["registry", "scripted"])
async def test_every_card_is_about_the_place_and_can_be_sent(
    ctx: FactContext, outside_calls: list[httpx.Request], which: str, place: Any
) -> None:
    sources = registry.SOURCES if which == "registry" else scripted.SOURCES
    here = _with(ctx, place=place)

    found = await _run(here, list(sources))

    assert sorted(kind for kind, _ in found) == sorted(s.kind for s in sources)
    for kind, card in found:
        if card is None:
            FactAbsent(type="absent", place_id=place.id, kind=kind)
        else:
            assert card.kind == kind
            FactReady(type="fact", place_id=place.id, widget=card)
    for source in sources:
        card = source.unavailable(here)
        # A UK place has no GOV.UK page, so its advice card can only be Not known.
        uk_advice = source.kind == "advice_card" and place == LONDON
        assert (card.kind, card.state) == (source.kind, "not_known" if uk_advice else "error")
    # Only the exchange rate, the introduction and the advice go outside, and a UK place needs
    # neither a rate nor advice.
    wiki = ["en.wikivoyage.org"]
    asked = wiki if place == LONDON else ["api.frankfurter.dev", *wiki, "www.gov.uk"]
    hosts = sorted(request.url.host for request in outside_calls)
    assert hosts == (asked if which == "registry" else [])


async def test_scripted_facts_say_they_are_not_real(ctx: FactContext) -> None:
    for kind, card in await _run(ctx, list(scripted.SOURCES)):
        assert card is not None, kind
        assert card.state == "filled", kind
        assert [s.source for s in card.sources] == ["Layover scripted sample, not real data"]


@pytest.mark.parametrize("sources", [registry.SOURCES, scripted.SOURCES])
async def test_holidays_name_the_country_from_the_place(
    ctx: FactContext, sources: tuple[FactSource, ...]
) -> None:
    """The card says "Portugal", the name in the place's record, never its code "PT"."""
    [source] = [s for s in sources if s.kind == "public_holidays"]
    for card in (await source.fetch(ctx), source.unavailable(ctx)):
        assert isinstance(card, PublicHolidays)
        assert card.country == LISBON.country


ZONED = ("daylight", "time_difference")


def _source_for(kind: str) -> FactSource:
    [source] = [source for source in registry.SOURCES if source.kind == kind]
    return source


def _releases(monkeypatch: pytest.MonkeyPatch, tz: str, zone_map: str) -> None:
    monkeypatch.setattr(tzdata, "__version__", tz)
    monkeypatch.setattr(time_difference, "version", lambda package: zone_map)


@pytest.mark.parametrize("kind", ZONED)
@pytest.mark.parametrize(
    ("tz", "zone_map", "due_again"),
    [("2026.6", "4.2026.6", False), ("2027.1", "4.2026.6", True), ("2026.6", "4.2027.1", True)],
    ids=["same", "new-clock-rules", "new-zone-map"],
)
async def test_a_saved_clock_fact_is_due_again_after_a_new_release(
    ctx: FactContext,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    tz: str,
    zone_map: str,
    due_again: bool,
) -> None:
    """Saved under tzdata 2026.6 and zone map 4.2026.6, then read under the releases given.

    Source: issue #444.
    """
    source = _source_for(kind)
    _releases(monkeypatch, "2026.6", "4.2026.6")
    stored = [_stored(source.kind, source.params(ctx), None)]
    _releases(monkeypatch, tz, zone_map)

    assert due([source], stored, ctx, None) == ([source] if due_again else [])


@pytest.mark.parametrize("kind", ZONED)
async def test_a_clock_fact_saved_with_no_release_is_due_once(ctx: FactContext, kind: str) -> None:
    """Cards saved before #444 have the month only. Working: asked again, saved with the releases,
    then not due.

    Source: issue #444.
    """
    source = _source_for(kind)
    old = [_stored(source.kind, "2027-05", None)]
    assert due([source], old, ctx, None) == [source]

    kept: list[StoredFact] = []

    async def keep(from_source: FactSource, widget: Widget | None) -> None:
        kept.append(_stored(from_source.kind, from_source.params(ctx), widget))

    async for _ in gather(ctx, [source], stored=old, keep=keep):
        pass

    assert due([source], kept, ctx, None) == []


async def test_a_failed_recalculation_after_a_new_release_keeps_the_saved_card(
    ctx: FactContext,
) -> None:
    """The dates are the same, so the saved answer stays and the fact stays due.

    Working: saved for "2027-05" under tzdata 2025.2 and zone map 4.2025.1, both older than the
    installed ones; the new calculation fails.
    Source: `app.facts.service`'s rule for a failed refresh.
    """
    source = _source_for("daylight")
    [(_, saved)] = await _run(ctx, [source])
    assert saved is not None

    async def broken(context: FactContext) -> Widget | None:
        raise RuntimeError

    failing = replace(source, fetch=broken)
    kept: list[tuple[str, Widget | None]] = []

    async def keep(from_source: FactSource, widget: Widget | None) -> None:
        kept.append((from_source.kind, widget))

    old = [_stored("daylight", "2027-05 tzdata=2025.2 map=4.2025.1", saved)]
    found = [item async for item in gather(ctx, [failing], stored=old, keep=keep)]

    assert found == [("daylight", saved)]
    assert kept == []
    assert due([failing], old, ctx, None) == [failing]


INTRO = next(s for s in registry.SOURCES if s.kind == "place_intro")


async def test_a_saved_introduction_is_due_again_for_a_place_in_the_guide_table(
    ctx: FactContext,
) -> None:
    """Working: Tromsø is in app/data/guide_items.json (guide item Q26087) and Lisbon is not, so
    an introduction saved with no params is asked for again for Tromsø only, and only once."""
    saved = [_stored("place_intro", "", None)]
    tromso = _with(ctx, place=TROMSO)

    assert due([INTRO], saved, tromso, None) == [INTRO]
    assert due([INTRO], saved, ctx, None) == []
    assert due([INTRO], [_stored("place_intro", INTRO.params(tromso), None)], tromso, None) == []


async def test_a_failed_refetch_for_the_guide_table_keeps_the_saved_introduction(
    ctx: FactContext,
) -> None:
    saved = PlaceIntro(
        kind="place_intro",
        state="filled",
        place="Tromsø",
        paragraphs=["Saved."],
        intro_source="wikipedia",
        sources=[LABEL],
    )
    stored = [_stored("place_intro", "", saved)]

    [(_, card)] = [item async for item in gather(_with(ctx, place=TROMSO), [INTRO], stored=stored)]

    assert isinstance(card, PlaceIntro)
    assert card.paragraphs == ["Saved."]
