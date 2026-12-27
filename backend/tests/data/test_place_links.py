"""The order of places that share a name (#467; owner, 26 Dec 2026: "Best known first").

The figure is Wikidata's sitelink count, the number of Wikipedia and sister-site pages linked to an
item (CC0), in `app/data/place_links.json` with the day it was read. These read the real committed
files. Expected orders are the ones the owner's plan names; no figure is typed here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.agents.place_steps import Reply, _advice_meant
from app.contract.widgets.choices import Choices
from app.explore import places as explore
from app.tools import place_match
from app.tools.folding import fold
from app.tools.place_match import PlaceAsk, SeveralPlaces, match, places

_DATA = Path(place_match.__file__).parent.parent / "data"


def _json(name: str) -> Any:
    return json.loads((_DATA / name).read_text(encoding="utf-8"))


def _matched(name: str) -> list[str]:
    found = match([PlaceAsk(name=name)])
    assert isinstance(found, SeveralPlaces), found
    return [place.country for place in found.places]


def _asked_about(name: str) -> list[str]:
    """The countries a safety question offers, in order."""
    reply = _advice_meant(PlaceAsk(name=name), None)
    assert isinstance(reply, Reply)
    [choices] = [w for w in reply.widgets if isinstance(w, Choices)]
    assert choices.options is not None
    return [option.place.country for option in choices.options if option.place is not None]


def _explored(slug: str) -> list[str]:
    return [entry.place.country for entry in explore.choices(slug)]


def test_the_figures_are_dated_as_the_place_list_is() -> None:
    made = _json("place_links.json")
    assert made["source"]["downloaded"] == _json("places.json")["source"]["downloaded"]
    assert (made["source"]["name"], made["source"]["licence"]) == ("Wikidata", "CC0")
    assert made["source"]["url"]
    assert made["about"]


def test_no_figure_is_zero_and_every_one_is_of_a_listed_place() -> None:
    listed = {place.id for place in places()}
    links = _json("place_links.json")["links"]
    assert all(isinstance(count, int) and count > 0 for count in links.values())
    assert set(links) <= listed


def test_every_place_in_every_question_the_list_can_produce_has_a_figure() -> None:
    """A question offers places that share a name or an alias, so each of those has one."""
    named: dict[str, set[tuple[str, str]]] = {}
    for place in places():
        for name in (place.name, *place.aliases):
            named.setdefault(fold(name), set()).add((place.id, place.country))
    shared = {qid for listings in named.values() if len(listings) > 1 for qid, _ in listings}
    assert shared - set(place_match._links()) == set()


@pytest.mark.parametrize("offered", [_matched, _asked_about])
def test_barcelona_offers_spain_first(offered: Any) -> None:
    assert offered("Barcelona") == ["Spain", "Venezuela", "Philippines"]


def test_barcelona_offers_spain_first_on_explore() -> None:
    assert _explored("barcelona") == ["Spain", "Venezuela", "Philippines"]


def test_toledo_starts_with_spain_everywhere() -> None:
    assert _matched("Toledo")[0] == "Spain"
    assert _asked_about("Toledo")[0] == "Spain"
    assert _explored("toledo")[0] == "Spain"


def test_a_place_with_no_figure_comes_last_and_is_still_offered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _matched("Barcelona")
    [spain] = [p.id for p in places() if p.name == "Barcelona" and p.country == "Spain"]
    links = {qid: n for qid, n in place_match._links().items() if qid != spain}
    monkeypatch.setattr(place_match, "_links", lambda: links)
    after = [*before[1:], "Spain"]
    assert _matched("Barcelona") == after
    assert _asked_about("Barcelona") == after
    assert _explored("barcelona") == after


def test_search_puts_the_best_known_of_one_name_first() -> None:
    found = [p.country for p in explore.search("Barcelona") if p.name == "Barcelona"]
    assert found[:3] == ["Spain", "Venezuela", "Philippines"]
