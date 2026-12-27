"""A place's introduction: its guide's opening text on Wikivoyage, else Wikipedia's, word for word.

Both through the MediaWiki Action API with TextExtracts
(https://www.mediawiki.org/wiki/Extension:TextExtracts#API), which gives the opening section as
plain text, with templates rendered and references left out. At most three paragraphs are quoted,
unchanged but for footnote marks. The quote ends before the first paragraph that says "safe",
"safer", "safest", "safely" or "unsafe": Layover never says that of a place (register, 22 Dec
2026), and it edits nobody's words. The text is CC BY-SA 4.0: the label names the licence and links
to the page. The call carries the place's name as the page title, and nothing else about the trip.

The page is used only when its Wikidata item is the place's ID, and never a disambiguation page.
For a place in the reviewed table of guide items (#487), Wikivoyage is asked for the table's
title first, not the place's name, and its page may name the table's item instead: it is the guide
the chat reads. Wikipedia is never matched by the table.
Hatnotes before the opening text ("Not to be confused with...") are skipped.
A page with nothing to quote, an answer over MAX_BYTES, or a paragraph to be quoted that is over
MAX_PARAGRAPH characters, is unusable: an opening section is a few thousand characters (Lisbon's
answers are under 4 kB), so more than that is not the text this card is for. Wikipedia is asked
only when Wikivoyage's page is not used, and is labelled Fallback; a failed call is Unavailable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

import httpx
import structlog

from app.contract.common import SourceLabel
from app.contract.place import TripPlace
from app.contract.widgets.place_intro import PlaceIntro
from app.sources import mediawiki
from app.sources.errors import SourceFailed
from app.sources.guide_items import guide_page, title_to_ask
from app.sources.hatnotes import is_hatnote

log = structlog.get_logger()

LICENCE = "CC BY-SA 4.0"
TIMEOUT_SECONDS = 10
PARAGRAPHS = 3
MAX_PARAGRAPH = 3000
MAX_BYTES = 100_000
# The same text as tools/check_boards.py's, which the app cannot import; a test keeps them equal.
SAFE = re.compile(r"\b(safe|safer|safest|safely|unsafe)\b", re.I)
_FOOTNOTE = re.compile(r"\[(?:\d+|note \d+|citation needed)\]")
# Wiki or HTML markup that plain text should not hold.
_MARKUP = re.compile(r"\{\{|\}\}|\[\[|\]\]|</?[a-zA-Z]|^==")


@dataclass(frozen=True)
class _Site:
    key: Literal["wikivoyage", "wikipedia"]
    name: str

    @property
    def api_url(self) -> str:
        return f"https://en.{self.key}.org/w/api.php"

    @property
    def page_base(self) -> str:
        return f"https://en.{self.key}.org/wiki/"


WIKIVOYAGE = _Site("wikivoyage", "Wikivoyage")
WIKIPEDIA = _Site("wikipedia", "Wikipedia")


def request_params(title: str) -> dict[str, str]:
    return {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": title,
        "prop": "extracts|pageprops",
        "exintro": "1",
        "explaintext": "1",
        "ppprop": "wikibase_item|disambiguation",
    }


def _paragraphs(extract: str) -> list[str]:
    """The opening paragraphs to quote: up to the first that holds markup or says "safe" (or one
    of the other words); none at all when one of them is too long."""
    found: list[str] = []
    for line in extract.split("\n"):
        text = _FOOTNOTE.sub("", line).strip()
        if not text:
            continue
        if not found and is_hatnote(text):
            continue
        if len(found) == PARAGRAPHS or _MARKUP.search(text) or SAFE.search(text):
            break
        if len(text) > MAX_PARAGRAPH:
            return []
        found.append(text)
    return found


@dataclass(frozen=True)
class _Opening:
    url: str
    paragraphs: list[str]


# Why a site's page is not used: it has none that matches the place, or its text cannot be quoted.
_Unused = Literal["unmatched", "unusable"]


async def _opening(
    site: _Site, place: TripPlace, *, client: httpx.AsyncClient
) -> _Opening | _Unused:
    """The page's address and opening paragraphs, or why there is nothing to use."""
    guide = site is WIKIVOYAGE
    try:
        payload = await mediawiki.query(
            site.api_url,
            request_params(title_to_ask(place.id, place.name) if guide else place.name),
            client=client,
            limit_s=TIMEOUT_SECONDS,
            max_bytes=MAX_BYTES,
        )
    except mediawiki.PageTooLarge:
        return "unusable"
    page = (guide_page if guide else mediawiki.page_about)(payload, place.id)
    if page is None or "disambiguation" in page["pageprops"]:
        return "unmatched"
    extract = page.get("extract")
    if not isinstance(extract, str):
        raise SourceFailed("unexpected shape")
    paragraphs = _paragraphs(extract)
    if not paragraphs:
        return "unusable"
    return _Opening(mediawiki.page_url(site.page_base, page["title"]), paragraphs)


def _no_text(
    place: TripPlace, state: Literal["error", "not_known"], sites: tuple[_Site, ...]
) -> PlaceIntro:
    return PlaceIntro(
        kind="place_intro",
        state=state,
        place=place.name,
        missing=f"an introduction to {place.name}" if state == "not_known" else None,
        sources=[SourceLabel(status="unavailable", source=site.name) for site in sites],
    )


async def intro_for(place: TripPlace, *, client: httpx.AsyncClient) -> PlaceIntro:
    """The introduction card for `place`: quoted text, Not known or Unavailable."""
    guide_unmatched = False
    for site in (WIKIVOYAGE, WIKIPEDIA):
        try:
            opening = await _opening(site, place, client=client)
        except (httpx.HTTPError, ValueError, SourceFailed) as error:
            log.error("place_intro_failed", source=site.name, error=type(error).__name__)
            return _no_text(place, "error", (site,))
        if not isinstance(opening, _Opening):
            guide_unmatched = guide_unmatched or (site is WIKIVOYAGE and opening == "unmatched")
            continue
        label = SourceLabel(
            status="live" if site is WIKIVOYAGE else "fallback",
            source=f"{site.name}, {LICENCE}",
            source_url=opening.url,
            captured_at=datetime.now(UTC),
        )
        return PlaceIntro(
            kind="place_intro",
            state="filled",
            place=place.name,
            paragraphs=opening.paragraphs,
            intro_source=site.key,
            guide_unmatched=guide_unmatched,
            sources=[label],
        )
    return _no_text(place, "not_known", (WIKIVOYAGE, WIKIPEDIA))
