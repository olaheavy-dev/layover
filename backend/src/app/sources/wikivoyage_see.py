"""Wikivoyage "See" listings for a place (issue #326, P6a).

Wikivoyage (https://en.wikivoyage.org/) through the MediaWiki Action API
(https://www.mediawiki.org/wiki/API:Revisions): one `GET` per place, a User-Agent with the project
name and contact, no parallel calls, no retry after `ratelimited` (docs/references/data-sources.md,
Wikivoyage row). The page text is CC BY-SA 4.0: a listing's text is shown with the Wikivoyage
label, which links to the guide page.

The guide is trusted only when its Wikidata item (`pageprops.wikibase_item`) is the place's own
QID, so a page title that leads to another place gives no guide. A listing is read from a
`{{see}}` template (https://en.wikivoyage.org/wiki/Template:See): `name`, `wikidata`, `content`.
Phone, email and address are never read. A listing joins an OpenStreetMap sight only by Wikidata
ID, never by name.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, HttpUrl, ValidationError

from app.sources.errors import SourceFailed
from app.sources.osm_dining import USER_AGENT

log = structlog.get_logger()

WIKIVOYAGE = "Wikivoyage"
API_URL = "https://en.wikivoyage.org/w/api.php"
PAGE_URL = "https://en.wikivoyage.org/wiki/"
TIMEOUT_SECONDS = 15
_QID = re.compile(r"^Q[0-9]+$")


class SeeListing(BaseModel):
    """One "See" listing. `content` is None when the listing has no text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    wikidata: str
    content: str | None


class Guide(BaseModel):
    """A place's guide: its page and its "See" listings by Wikidata ID (the first one wins)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    url: HttpUrl
    listings: dict[str, SeeListing]


def request_params(title: str) -> dict[str, str]:
    return {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "titles": title,
        "prop": "revisions|pageprops",
        "rvprop": "content",
        "rvslots": "main",
        "ppprop": "wikibase_item",
    }


def _matching_close(text: str, start: int) -> int:
    """The index just after the `}}` that closes the `{{` at `start`, or -1."""
    depth, i = 0, start
    while i < len(text) - 1:
        pair = text[i : i + 2]
        if pair == "{{":
            depth += 1
            i += 2
        elif pair == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    return -1


_SEE_START = re.compile(r"\{\{\s*see\s*(?=\||\n|\})", re.IGNORECASE)


def see_templates(wikitext: str) -> list[str]:
    """Each `{{see ...}}` template's text, in page order."""
    found: list[str] = []
    for match in _SEE_START.finditer(wikitext):
        end = _matching_close(wikitext, match.start())
        if end != -1:
            found.append(wikitext[match.start() : end])
    return found


def template_params(template: str) -> dict[str, str]:
    """The named parameters of one template, split on `|` outside `{{ }}` and `[[ ]]`."""
    body = template[2:-2]
    parts: list[str] = []
    current: list[str] = []
    braces = brackets = 0
    i = 0
    while i < len(body):
        pair = body[i : i + 2]
        if pair == "{{":
            braces += 1
            current.append(pair)
            i += 2
        elif pair == "}}":
            braces -= 1
            current.append(pair)
            i += 2
        elif pair == "[[":
            brackets += 1
            current.append(pair)
            i += 2
        elif pair == "]]":
            brackets -= 1
            current.append(pair)
            i += 2
        elif body[i] == "|" and braces == 0 and brackets == 0:
            parts.append("".join(current))
            current = []
            i += 1
        else:
            current.append(body[i])
            i += 1
    parts.append("".join(current))
    params: dict[str, str] = {}
    for part in parts[1:]:  # parts[0] is the template's own name
        key, separator, value = part.partition("=")
        if separator and key.strip():
            params.setdefault(key.strip().lower(), value.strip())
    return params


_MARKER = re.compile(r"\{\{\s*marker\s*\|[^{}]*\}\}", re.IGNORECASE)


def _markers_as_names(text: str) -> str:
    """`{{marker|type=see|name=X|lat=..|long=..}}` is the place X written in the sentence."""

    def name_of(match: re.Match[str]) -> str:
        name = template_params(match.group(0)).get("name", "")
        return name if name and "{{" not in name else match.group(0)

    return _MARKER.sub(name_of, text)


def _plain(text: str) -> str | None:
    """Wiki markup as plain text. None when nothing is left, or when a template that Layover does
    not understand sits in the text."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"<ref[^>]*?/>", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.DOTALL)
    text = _markers_as_names(text)
    if "{{" in text:
        # An inline template Layover does not understand would leave a hole in the sentence
        # ("don't miss the , who was..."): no text at all is better than broken text.
        return None
    text = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[(?:https?:)?//\S+\s+([^\]]*)\]", r"\1", text)
    text = re.sub(r"\[(?:https?:)?//\S+\]", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("'''", "").replace("''", "")
    text = " ".join(text.split())
    return text or None


def _listings(wikitext: str) -> dict[str, SeeListing]:
    found: dict[str, SeeListing] = {}
    for template in see_templates(wikitext):
        params = template_params(template)
        wikidata = params.get("wikidata", "")
        name = _plain(params.get("name", ""))
        if not _QID.match(wikidata) or name is None or wikidata in found:
            continue
        found[wikidata] = SeeListing(
            name=name, wikidata=wikidata, content=_plain(params.get("content", ""))
        )
    return found


def _read(payload: Any, title: str, qid: str) -> Guide | None:
    if not isinstance(payload, dict) or isinstance(payload.get("error"), dict):
        raise SourceFailed("api error")
    query = payload.get("query")
    pages = query.get("pages") if isinstance(query, dict) else None
    if not isinstance(pages, list):
        raise SourceFailed("unexpected shape")
    if len(pages) != 1 or not isinstance(pages[0], dict):
        return None
    entry = pages[0]
    if entry.get("missing"):
        return None
    props = entry.get("pageprops")
    if not isinstance(props, dict) or props.get("wikibase_item") != qid:
        return None  # a page about another thing: never a guess
    try:
        wikitext = entry["revisions"][0]["slots"]["main"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise SourceFailed("unexpected shape") from error
    if not isinstance(wikitext, str) or not isinstance(entry.get("title"), str):
        raise SourceFailed("unexpected shape")
    page_title = entry["title"]
    return Guide(
        title=page_title,
        url=f"{PAGE_URL}{quote(page_title.replace(' ', '_'), safe='_(),')}",
        listings=_listings(wikitext),
    )


async def guide_for(title: str, qid: str, *, client: httpx.AsyncClient) -> Guide | None:
    """The guide for `title` when its Wikidata item is `qid`, else None (no page, or another
    place's page). Raises `SourceFailed` on a timeout, any answer other than 200, an API error
    (`ratelimited` included, with no retry) or an answer it cannot read."""
    try:
        answer = await client.get(
            API_URL,
            params=request_params(title),
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        if answer.status_code != 200:
            raise SourceFailed(f"http {answer.status_code}")
        return _read(answer.json(), title, qid)
    except SourceFailed as error:
        log.error("wikivoyage_failed", source=WIKIVOYAGE, error=type(error).__name__)
        raise
    except (httpx.HTTPError, ValueError, ValidationError) as error:
        log.error("wikivoyage_failed", source=WIKIVOYAGE, error=type(error).__name__)
        raise SourceFailed(type(error).__name__) from error
