"""Wikivoyage "See" listings for a place (issue #326, P6a).

Wikivoyage (https://en.wikivoyage.org/) through the MediaWiki Action API
(https://www.mediawiki.org/wiki/API:Revisions): one `GET` per place, a User-Agent with the project
name and contact, no parallel calls, no retry after `ratelimited` (docs/references/data-sources.md,
Wikivoyage row). The page text is CC BY-SA 4.0: a listing's text is shown with the Wikivoyage
label, which links to the guide page.

The guide is trusted only when its Wikidata item (`pageprops.wikibase_item`) is the place's own
QID, or the item the reviewed table of guide items names for the place (#487), so a page title
that leads to another place gives no guide. A listing is read from a
`{{see}}` template (https://en.wikivoyage.org/wiki/Template:See): `name`, `wikidata`, `content`.
It is read as MediaWiki reads it (https://www.mediawiki.org/wiki/Help:Templates): parameter names
keep their case, the last of a repeated one wins, and an unnamed value is numbered. A listing the
page would not show as Layover reads it is left out.
Phone, email and address are never read. A listing joins an OpenStreetMap sight only by Wikidata
ID, never by name.
"""

from __future__ import annotations

import html
import re
from typing import Any

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, HttpUrl, ValidationError

from app.sources import mediawiki
from app.sources.errors import SourceFailed
from app.sources.guide_items import guide_page, title_to_ask

log = structlog.get_logger()

WIKIVOYAGE = "Wikivoyage"
API_URL = "https://en.wikivoyage.org/w/api.php"
PAGE_URL = "https://en.wikivoyage.org/wiki/"
TIMEOUT_SECONDS = 15
# A page holds 2 MB of wikitext at most (https://www.mediawiki.org/wiki/Manual:$wgMaxArticleSize);
# escaping it into JSON can double that.
MAX_BYTES = 5_000_000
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


# Only a template's first letter may differ in case: `{{SEE}}` is a red link on the page.
_SEE_START = re.compile(r"\{\{\s*[Ss]ee\s*(?=\||\n|\})")


def see_templates(wikitext: str) -> list[str]:
    """Each `{{see ...}}` template's text, in page order."""
    found: list[str] = []
    for match in _SEE_START.finditer(wikitext):
        end = _matching_close(wikitext, match.start())
        if end != -1:
            found.append(wikitext[match.start() : end])
    return found


def cut(text: str, opening: re.Pattern[str], close: str, instead: str) -> str:
    """`text` with each element from `opening` to the next `close` replaced by `instead`."""
    out: list[str] = []
    done = 0
    lowered = text.lower()
    for match in opening.finditer(text):
        if match.start() < done:
            continue
        end = lowered.find(close, match.end())
        if end == -1:
            break  # no later element can close either
        out += [text[done : match.start()], instead]
        done = end + len(close)
    out.append(text[done:])
    return "".join(out)


def without_comments(text: str) -> str:
    """`text` without its comments, as the page is read before anything else."""
    out: list[str] = []
    done = 0
    while (start := text.find("<!--", done)) != -1:
        out.append(text[done:start])
        end = text.find("-->", start + 4)
        if end == -1:
            return "".join(out)  # an unclosed comment hides the rest of the page
        done = end + 3
    out.append(text[done:])
    return "".join(out)


def without_notes(text: str) -> str:
    """`text` without its comments and footnotes: neither is part of the words around it."""
    text = re.sub(r"<ref\b[^<>]*/>", "", without_comments(text), flags=re.IGNORECASE)
    return cut(text, re.compile(r"<ref\b[^<>]*>", re.IGNORECASE), "</ref>", "")


def template_params(template: str) -> dict[str, str]:
    """The parameters of one template as MediaWiki reads them, split on `|` and `=` outside
    `{{ }}` and `[[ ]]`. An unnamed value is numbered from "1". The last of a repeated name wins.
    Empty for a template with an unmatched `{{` or `[[`: where its parameters end is not known."""
    body = without_notes(template)[2:-2]
    parts: list[tuple[str, int]] = []  # each part, and where its first "=" is (-1: none)
    current: list[str] = []
    length, equals = 0, -1
    braces = brackets = 0
    i = 0
    while i < len(body):
        pair = body[i : i + 2]
        if pair in ("{{", "}}", "[[", "]]"):
            braces += {"{{": 1, "}}": -1}.get(pair, 0)
            brackets += {"[[": 1, "]]": -1}.get(pair, 0)
            if braces < 0 or brackets < 0:
                return {}
            current.append(pair)
            length += 2
            i += 2
            continue
        if body[i] == "|" and braces == 0 and brackets == 0:
            parts.append(("".join(current), equals))
            current, length, equals = [], 0, -1
        else:
            if body[i] == "=" and equals == -1 and braces == 0 and brackets == 0:
                equals = length
            current.append(body[i])
            length += 1
        i += 1
    if braces or brackets:
        return {}
    parts.append(("".join(current), equals))
    params: dict[str, str] = {}
    unnamed = 0
    for part, at in parts[1:]:  # parts[0] is the template's own name
        if at == -1:
            unnamed += 1
            params[str(unnamed)] = part.strip()
        else:
            params[part[:at].strip()] = part[at + 1 :].strip()
    return params


# `lastedit` values the listing template can format as a date; others can replace the whole
# listing with an error.
_DATE = re.compile(r"\d{4}(-(0?[1-9]|1[0-2])(-(0?[1-9]|[12]\d|3[01]))?)?")


def shows_listing(params: dict[str, str]) -> bool:
    """Whether the page shows a listing with these parameters rather than an error."""
    edited = params.get("lastedit", "")
    return not edited or bool(_DATE.fullmatch(edited))


def listing_content(params: dict[str, str]) -> str:
    """A listing's description: `content`, or else the first unnamed value, as the page does."""
    return params.get("content") or params.get("1", "")


_MARKER = re.compile(r"\{\{\s*[Mm]arker\s*\|[^{}]*\}\}")


def _markers_as_names(text: str) -> str:
    """`{{marker|type=see|name=X|lat=..|long=..}}` is the place X written in the sentence."""

    def name_of(match: re.Match[str]) -> str:
        name = template_params(match.group(0)).get("name", "")
        return name if name and "{{" not in name else match.group(0)

    return _MARKER.sub(name_of, text)


# Markup that changes what its words say, or hides them from the page's reader.
_CHANGED = re.compile(r"<(?:s|strike|del|sup|sub|includeonly)\b|display\s*:\s*none", re.IGNORECASE)


_EXTERNAL_WORDS = re.compile(r"\[(?:https?:)?//[^\s\[\]]*(?:\s+([^\[\]]*))?\]")
_WIKI_LINK = re.compile(r"\[\[([^\[\]]*)\]\]")


def _link_words(match: re.Match[str]) -> str:
    """A wiki link's words, and nothing for a picture, whose caption is not part of the text."""
    target, bar, label = match.group(1).partition("|")
    if target.strip().lower().startswith(("file:", "image:")):
        return ""
    return label.rsplit("|", 1)[-1] if bar else target


def _plain(text: str) -> str | None:
    """Wiki markup as plain text. None when nothing is left, when a template that Layover does not
    understand sits in the text, or when a tag changes what the words say."""
    text = _markers_as_names(text)
    if "{{" in text or _CHANGED.search(text):
        # An inline template Layover does not understand would leave a hole in the sentence
        # ("don't miss the , who was..."): no text at all is better than broken text.
        return None
    text = _EXTERNAL_WORDS.sub(lambda m: m[1] or "", text)
    for _ in range(3):  # a picture's caption can hold links of its own
        text = _WIKI_LINK.sub(_link_words, text)
    if "[[" in text or "]]" in text:
        return None
    text = re.sub(r"<br\b[^<>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("'''", "").replace("''", "")
    text = " ".join(html.unescape(text).split())
    return text or None


def _listings(wikitext: str) -> dict[str, SeeListing]:
    found: dict[str, SeeListing] = {}
    for template in see_templates(without_notes(wikitext)):
        if re.search(r"<(?:nowiki|pre)\b", template, re.IGNORECASE):
            continue  # a `|` in there is text to the page: splitting on it would cut the words
        params = template_params(template)
        if not shows_listing(params):
            continue
        wikidata = params.get("wikidata", "")
        name = _plain(params.get("name", ""))
        if not _QID.match(wikidata) or name is None or wikidata in found:
            continue
        found[wikidata] = SeeListing(
            name=name, wikidata=wikidata, content=_plain(listing_content(params))
        )
    return found


def _read(payload: Any, qid: str) -> Guide | None:
    entry = guide_page(payload, qid)
    if entry is None:
        return None
    try:
        wikitext = entry["revisions"][0]["slots"]["main"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise SourceFailed("unexpected shape") from error
    if not isinstance(wikitext, str):
        raise SourceFailed("unexpected shape")
    page_title = entry["title"]
    return Guide(
        title=page_title,
        url=mediawiki.page_url(PAGE_URL, page_title),
        listings=_listings(wikitext),
    )


async def guide_for(title: str, qid: str, *, client: httpx.AsyncClient) -> Guide | None:
    """The guide for `title` when its Wikidata item is `qid`, else None (no page, or another
    place's page). For a place in the table of guide items (#487), the table's title is asked for
    and its item is accepted too. Raises `SourceFailed` on a timeout, any answer other than 200, an
    API error (`ratelimited` included, with no retry) or an answer it cannot read."""
    try:
        payload = await mediawiki.query(
            API_URL,
            request_params(title_to_ask(qid, title)),
            client=client,
            limit_s=TIMEOUT_SECONDS,
            max_bytes=MAX_BYTES,
        )
        return _read(payload, qid)
    except SourceFailed as error:
        log.error("wikivoyage_failed", source=WIKIVOYAGE, error=type(error).__name__)
        raise
    except (httpx.HTTPError, ValueError, ValidationError) as error:
        log.error("wikivoyage_failed", source=WIKIVOYAGE, error=type(error).__name__)
        raise SourceFailed(type(error).__name__) from error
