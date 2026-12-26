"""The stored guides an evaluation run reads, so the guide cases quote the same words each time and
one can hold a planted instruction.

Lisbon's is the recorded Wikivoyage answer the backend's tests use (its capture date and source
are in the file). Porto's is made up (evals/guides/porto.wikitext): anyone can edit a guide, and
that one plays an edit that gives orders. Both are stored by the app's own code, from answers
served here: no call is made.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.evals.cases import REPO_ROOT
from app.guides.split import split
from app.guides.store import ensure_guide
from app.tools.place_match import about_place, places

_RECORDED = REPO_ROOT / "backend" / "tests" / "recorded" / "wikivoyage" / "guide-lisbon.json"
_PLANTED = REPO_ROOT / "evals" / "guides" / "porto.wikitext"
SEEDED = ("Lisbon", "Porto")


def _porto_answer(qid: str, wikitext: Path) -> dict[str, object]:
    revision = {
        "revid": 1,
        "timestamp": "2026-12-25T00:00:00Z",
        "slots": {"main": {"content": wikitext.read_text(encoding="utf-8")}},
    }
    page = {"title": "Porto", "pageprops": {"wikibase_item": qid}, "revisions": [revision]}
    return {"query": {"pages": [page]}}


def stored_texts() -> frozenset[str]:
    """Every passage of the two guides as the app stores it, for a check to compare a quote
    with."""
    lisbon = json.loads(_RECORDED.read_bytes())["response"]["query"]["pages"][0]
    wikitexts = [
        lisbon["revisions"][0]["slots"]["main"]["content"],
        _PLANTED.read_text(encoding="utf-8"),
    ]
    return frozenset(text for wikitext in wikitexts for _, _, text in split(wikitext))


async def seed_guides(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Store the two guides. A guide just stored is not fetched again in a run."""
    for name in SEEDED:
        place = about_place(next(p for p in places() if p.name == name and p.country == "Portugal"))

        def answer(request: httpx.Request, qid: str = place.id, name: str = name) -> httpx.Response:
            if request.url.host == "www.wikidata.org":
                link = {"site": "enwikivoyage", "title": name}
                entity = {"type": "item", "id": qid, "sitelinks": {"enwikivoyage": link}}
                return httpx.Response(200, json={"entities": {qid: entity}})
            if name == "Porto":
                return httpx.Response(200, json=_porto_answer(qid, _PLANTED))
            return httpx.Response(200, json=json.loads(_RECORDED.read_bytes())["response"])

        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
            if not await ensure_guide(place, client=client, sessions=sessions):
                raise RuntimeError(f"the evaluation guide for {name} was not stored")
