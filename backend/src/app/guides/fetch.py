"""Finding and reading a place's guide (issue #436).

The guide is the page the place's Wikidata item links to on Wikivoyage
(https://www.wikidata.org/wiki/Special:ApiHelp/wbgetentities), so a shared name never gives another
place's guide; the page must name that item itself and be no disambiguation page. A place whose
item links to none may take another item's guide from the reviewed table (#487). Its current
revision is read with its number and date (https://www.mediawiki.org/wiki/API:Revisions), so the
words, the date and the link describe one version. The calls carry the item's ID and the page title
only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx
import structlog

from app.sources import mediawiki
from app.sources.errors import SourceFailed
from app.sources.guide_items import guide_items
from app.sources.wikivoyage_see import API_URL, WIKIVOYAGE

log = structlog.get_logger()

WIKIDATA_URL = "https://www.wikidata.org/w/api.php"
TIMEOUT_SECONDS = 10
# A page holds 2 MB of wikitext at most (https://www.mediawiki.org/wiki/Manual:$wgMaxArticleSize);
# escaping it into JSON can double that.
MAX_BYTES = 5_000_000
_QID = re.compile(r"Q[0-9]+")


@dataclass(frozen=True)
class FetchedGuide:
    title: str
    revision: int
    revised_on: date
    wikitext: str


def sitelink_params(qid: str) -> dict[str, str]:
    return {
        "action": "wbgetentities",
        "format": "json",
        "ids": qid,
        "props": "sitelinks",
        "sitefilter": "enwikivoyage",
    }


def page_params(title: str) -> dict[str, str]:
    return {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": title,
        "prop": "revisions|pageprops",
        "rvprop": "ids|timestamp|content",
        "rvslots": "main",
        "ppprop": "wikibase_item|disambiguation",
    }


def _title(payload: Any) -> str | None:
    """The guide's title in a `wbgetentities` answer, or None when the item has none."""
    entities = payload.get("entities") if isinstance(payload, dict) else None
    if not isinstance(entities, dict) or len(entities) != 1:
        raise SourceFailed("unexpected shape")
    [entity] = entities.values()
    if not isinstance(entity, dict):
        raise SourceFailed("unexpected shape")
    link = (entity.get("sitelinks") or {}).get("enwikivoyage")
    if link is None:
        return None
    if not isinstance(link, dict) or not isinstance(link.get("title"), str):
        raise SourceFailed("unexpected shape")
    return str(link["title"])


async def _linked_title(qid: str, client: httpx.AsyncClient) -> str | None:
    return _title(
        await mediawiki.query(
            WIKIDATA_URL,
            sitelink_params(qid),
            client=client,
            limit_s=TIMEOUT_SECONDS,
            max_bytes=MAX_BYTES,
        )
    )


def _guide(payload: Any, qid: str) -> FetchedGuide | None:
    page = mediawiki.page_about(payload, qid)
    if page is None or "disambiguation" in page["pageprops"]:
        return None
    try:
        revision = page["revisions"][0]
        number, timestamp = revision["revid"], revision["timestamp"]
        wikitext = revision["slots"]["main"]["content"]
        revised_on = datetime.fromisoformat(timestamp).date()
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise SourceFailed("unexpected shape") from error
    if not isinstance(number, int) or not isinstance(wikitext, str):
        raise SourceFailed("unexpected shape")
    return FetchedGuide(page["title"], number, revised_on, wikitext)


async def fetch_guide(qid: str, *, client: httpx.AsyncClient) -> FetchedGuide | None:
    """The current revision of the guide for the Wikidata item `qid`, or None when it has none.
    A place whose own item has none takes the guide of the item `guide_items` names for it.
    Raises `SourceFailed` when Wikidata or Wikivoyage cannot be read."""
    if not _QID.fullmatch(qid):
        return None
    try:
        item, title = qid, await _linked_title(qid, client)
        other = guide_items().get(qid)
        if title is None and other is not None:
            item, title = other.item, await _linked_title(other.item, client)
        if title is None:
            return None
        payload = await mediawiki.query(
            API_URL,
            page_params(title),
            client=client,
            limit_s=TIMEOUT_SECONDS,
            max_bytes=MAX_BYTES,
        )
        return _guide(payload, item)
    except (httpx.HTTPError, ValueError, SourceFailed) as error:
        log.error("guide_failed", source=WIKIVOYAGE, error=type(error).__name__)
        raise SourceFailed(type(error).__name__) from error
