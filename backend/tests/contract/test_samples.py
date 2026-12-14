"""Tests for the shared sample files (schemas/samples) and their loaders.

Expected failure before the files and loaders exist: `app.contract.samples` cannot be imported.
"""

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.contract.dining import DiningResult
from app.contract.explore import EventsResult, ExploreResult, SightsResult
from app.contract.samples import (
    SamplesUnavailable,
    load_sample_trip,
    load_sample_widgets,
)
from app.contract.widgets import WIDGET_KINDS, WIDGET_STATES, CostEstimate, Widget
from app.settings import DEFAULT_SAMPLES_DIR
from app.sources.currency import currency_for

REPO_ROOT = Path(__file__).resolve().parents[3]
ROOT = DEFAULT_SAMPLES_DIR
PLACEHOLDER_STRINGS = {"", "N/A", "TBC", "-", "—"}


def _widget_files() -> list[Path]:
    return sorted((ROOT / "widgets").glob("*/*.json"))


def _walk(value: Any) -> list[Any]:
    """Every value inside a parsed JSON document, nested ones included."""
    found = [value]
    if isinstance(value, dict):
        for item in value.values():
            found.extend(_walk(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_walk(item))
    return found


def _strings(path: Path) -> list[str]:
    return [v for v in _walk(json.loads(path.read_text("utf-8"))) if isinstance(v, str)]


def test_every_kind_has_every_state() -> None:
    root = ROOT / "widgets"
    assert WIDGET_STATES["unloadable"] == ("error",)
    assert {p.name for p in root.iterdir() if p.is_dir()} == set(WIDGET_KINDS)
    for kind in WIDGET_KINDS:
        found = {p.stem for p in (root / kind).glob("*.json")}
        assert found == set(WIDGET_STATES[kind]), kind


def test_every_sample_validates() -> None:
    adapter: TypeAdapter[Widget] = TypeAdapter(Widget)
    files = _widget_files()
    assert files
    for path in files:
        widget = adapter.validate_json(path.read_bytes())
        assert widget.kind == path.parent.name, path


def test_sample_trip_is_marked() -> None:
    trip = load_sample_trip(ROOT)
    assert trip.is_sample is True
    assert trip.trip_id == "sample-lisbon"
    assert len(load_sample_widgets(ROOT)) == len(_widget_files())


def _missing_objects(document: Any) -> list[Any]:
    """Every object that says something is missing: a `missing` reason or the not_known state."""
    return [
        v
        for v in _walk(document)
        if isinstance(v, dict) and (v.get("missing") is not None or v.get("state") == "not_known")
    ]


def test_no_zero_for_missing() -> None:
    checked = 0
    paths = [*_widget_files(), *(ROOT / "trip").glob("*.json")]
    for path in paths:
        for obj in _missing_objects(json.loads(path.read_text("utf-8"))):
            checked += 1
            for value in _walk(obj):
                # bool is a kind of int in Python, so a flag set to false is not a zero.
                if isinstance(value, bool):
                    continue
                assert not (isinstance(value, int | float) and value == 0), path
                assert not (isinstance(value, str) and value.strip() in PLACEHOLDER_STRINGS), path
    assert checked > 0


def test_trip_matches_widget_samples() -> None:
    by_name = {(s.kind, s.state): s.widget for s in load_sample_widgets(ROOT)}
    trip = load_sample_trip(ROOT)
    assert trip.comparison == by_name[("comparison_table", "chosen")]
    assert trip.stay == by_name[("hotel_list", "chosen")]
    assert trip.booking == by_name[("booking_approval", "waiting")]
    assert [w.kind for w in trip.place_widgets] == [
        "fare_card",
        "cost_estimate",
        "advice_card",
        "climate_chart",
        "sea_conditions",
        "daylight",
        "money",
        "place_intro",
        "map",
    ]
    for widget in trip.place_widgets:
        assert widget == by_name[(widget.kind, "filled")], widget.kind
    assert list(trip.days) == [
        by_name[("itinerary_day", "filled")],
        by_name[("itinerary_day", "not_known")],
        by_name[("itinerary_day", "empty")],
    ]
    # The brief is the confirmed sample, with the trip's own name.
    confirmed = by_name[("brief_summary", "confirmed")]
    assert trip.brief == confirmed.model_copy(update={"trip_name": trip.name})


def test_exact_flights_are_not_estimates() -> None:
    by_name = {(s.kind, s.state): s.widget for s in load_sample_widgets(ROOT)}
    cost = by_name[("cost_estimate", "filled")]
    assert isinstance(cost, CostEstimate)
    assert cost.flights is not None
    assert cost.flights.amount is not None
    assert cost.flights.amount.is_estimate is False
    assert cost.stay is not None
    assert cost.stay.amount is not None
    assert cost.stay.amount.is_estimate is True


def test_no_invented_day_for_a_wikivoyage_month() -> None:
    for path in _widget_files():
        for value in _walk(json.loads(path.read_text("utf-8"))):
            if isinstance(value, dict) and "page_edited" in value:
                assert len(value["page_edited"]) == 7, path  # "2026-03": the boards give no day


def test_no_safe_wording(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "dont_write_bytecode", True)  # leave no tools/__pycache__ behind
    spec = importlib.util.spec_from_file_location(
        "check_boards", REPO_ROOT / "tools" / "check_boards.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    safe = module.SAFE
    files = [*_widget_files(), *(ROOT / "trip").glob("*.json")]
    assert files
    for path in files:
        for text in _strings(path):
            assert not safe.search(text), (path, text)


def test_samples_dir_is_overridable(tmp_path: Path) -> None:
    from app.settings import Settings

    assert Settings(samples_dir=tmp_path).samples_dir == tmp_path


def test_loaders_fail_clearly_when_the_folder_is_missing(tmp_path: Path) -> None:
    """Expected failure before the fix: the widgets loader returned [] and the trip loader raised
    FileNotFoundError, not SamplesUnavailable."""
    with pytest.raises(SamplesUnavailable):
        load_sample_trip(tmp_path)
    with pytest.raises(SamplesUnavailable):
        load_sample_widgets(tmp_path)


def test_every_widget_sample_is_marked_as_a_sample() -> None:
    assert all(item.is_sample is True for item in load_sample_widgets(ROOT))


def test_money_sample_currency_is_the_recorded_one() -> None:
    """The samples' "Portugal uses the euro" is the lookup's own answer (#34), not typed twice.

    Source: backend/src/app/data/country_currencies.json (Wikidata, CC0): entry Q45.
    """
    data = json.loads(
        (Path(__file__).resolve().parents[2] / "src/app/data/country_currencies.json").read_text(
            "utf-8"
        )
    )
    entry = next(c for c in data["countries"] if c["wikidata"] == "Q45")
    recorded = currency_for("Q45")
    assert recorded is not None
    assert recorded.code == entry["currencies"][0]["code"]
    by_name = {(s.kind, s.state): s.widget for s in load_sample_widgets(ROOT)}
    trip_money = next(w for w in load_sample_trip(ROOT).place_widgets if w.kind == "money")
    candidates = {
        "filled": by_name[("money", "filled")],
        "conversion": by_name[("money", "conversion")],
        "trip": trip_money,
    }
    for name, money in candidates.items():
        assert money.country == entry["name"], name  # type: ignore[union-attr]
        assert money.currency_name == recorded.name, name  # type: ignore[union-attr]
        assert money.currency_source == recorded.source, name  # type: ignore[union-attr]
        assert money.to_currency == recorded.code, name  # type: ignore[union-attr]


def test_money_pounds_only_sample_is_the_recorded_united_kingdom() -> None:
    """The pounds-only sample's country and currency are the recorded Q145 entry, not typed (#64).

    Source: backend/src/app/data/country_currencies.json (Wikidata, CC0): entry Q145.
    """
    data = json.loads(
        (Path(__file__).resolve().parents[2] / "src/app/data/country_currencies.json").read_text(
            "utf-8"
        )
    )
    entry = next(c for c in data["countries"] if c["wikidata"] == "Q145")
    recorded = currency_for("Q145")
    assert recorded is not None
    assert recorded.code == entry["currencies"][0]["code"] == "GBP"
    money = {(s.kind, s.state): s.widget for s in load_sample_widgets(ROOT)}[
        ("money", "pounds_only")
    ]
    assert money.country == entry["name"]  # type: ignore[union-attr]
    assert money.currency_name == recorded.name  # type: ignore[union-attr]
    assert money.currency_source == recorded.source  # type: ignore[union-attr]
    assert money.to_currency == recorded.code  # type: ignore[union-attr]
    assert money.rate is None  # type: ignore[union-attr]
    assert money.conversion is None  # type: ignore[union-attr]


def _all_labels() -> list[dict[str, Any]]:
    """Every source label (a dict with `status` and `source`) in every sample file."""
    found: list[dict[str, Any]] = []
    for path in sorted(ROOT.rglob("*.json")):
        for value in _walk(json.loads(path.read_text("utf-8"))):
            if isinstance(value, dict) and "status" in value and "source" in value:
                found.append(value)
    return found


def test_data_file_labels_say_downloaded() -> None:
    """OurAirports and Wikidata files are downloaded by Layover, so their dates are download days.

    Working: Layover downloads the OurAirports and Wikidata files (backend/src/app/data/*.json,
    each "source.downloaded"), so a sample label for them with a `data_date` is "downloaded".
    A rate from Frankfurter carries the publisher's own date, so it stays "released" (the default).
    Source: decision 0011 rule 2 and issue #263.
    """
    labels = [lb for lb in _all_labels() if lb["source"] in {"OurAirports", "Wikidata"}]
    dated = [lb for lb in labels if "data_date" in lb]
    assert dated
    assert all(lb.get("date_kind") == "downloaded" for lb in dated)
    rates = [lb for lb in _all_labels() if lb["source"] == "Frankfurter" and "data_date" in lb]
    assert rates
    assert all(lb.get("date_kind", "released") == "released" for lb in rates)


def test_dining_samples_validate() -> None:
    """Every file in `schemas/samples/sources/dining/` is a valid `DiningResult` (#304)."""
    files = sorted((ROOT / "sources" / "dining").glob("*.json"))
    assert {p.stem for p in files} == {"filled", "filled_abroad", "empty", "error"}
    for path in files:
        result = DiningResult.model_validate_json(path.read_bytes())
        assert result.state == ("filled" if path.stem.startswith("filled") else path.stem), path


def test_explore_samples_validate() -> None:
    """The sights, events and explore samples are valid (#326). Events are sample data: no
    Ticketmaster call is made before P6c."""
    for folder, model in (("sights", SightsResult), ("events", EventsResult)):
        files = sorted((ROOT / "sources" / folder).glob("*.json"))
        assert {p.stem for p in files} == {"filled", "empty", "error"}, folder
        for path in files:
            result = model.model_validate_json(path.read_bytes())
            assert result.state == path.stem, path
    explore = sorted((ROOT / "explore").glob("*.json"))
    assert {p.stem for p in explore} == {"lisbon", "york"}
    for path in explore:
        assert ExploreResult.model_validate_json(path.read_bytes()).events is None, path
