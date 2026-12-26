"""Official travel advice from GOV.UK (#435), read from the GOV.UK Content API
(https://content-api.publishing.service.gov.uk/): one `GET` for one country's page, with the
project's User-Agent, no key and no retry, never more than one call in 0.1 seconds (the API's
limit is 10 a second).

The page's HTML is data: it is read as text (`html.parser`) and never rendered. A part is cut into
blocks at its second-level headings, and each block is quoted whole and word for word: paragraphs
stay apart, list items keep their own lines, and only the runs of spaces that HTML collapses are
collapsed. Nothing is cut short.

The date is `public_updated_at`, the "Updated:" date on the public page, as read on 25 Dec 2026 on
the Portugal, India, France, Hong Kong and Greece pages. `details.updated_at` and `updated_at`
also move for changes the public page does not date (India: 7 Oct shown, 27 Oct and 15 Dec in
those fields).

The text is Crown copyright under the Open Government Licence v3.0.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from typing import Any, Literal, get_args
from zoneinfo import ZoneInfo

import httpx
import structlog
from pydantic import HttpUrl

from app.contract.common import SourceLabel
from app.contract.place import PlaceRef, TripPlace
from app.contract.widgets.advice_card import AdviceCard
from app.contract.widgets.passages import Passage, Passages
from app.sources import mediawiki
from app.sources.errors import SourceFailed
from app.sources.fcdo_pages import AdvicePage, advice_page, listed_today, page_url
from app.sources.time_difference import is_uk

log = structlog.get_logger()

SOURCE = "FCDO, gov.uk"
LICENCE = "Open Government Licence v3.0"
LICENCE_URL = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
API = "https://www.gov.uk/api/content/foreign-travel-advice/"
TIMEOUT_SECONDS = 10  # for each step of the call
TOTAL_SECONDS = 15  # and for the whole read, however slowly the answer arrives
MAX_BYTES = 1_000_000  # the largest page was 137 kB on 25 Dec 2026
MIN_SECONDS_BETWEEN_CALLS = 0.1
_LONDON = ZoneInfo("Europe/London")

# "other": a part this code does not know by name ("Pilgrimage"), offered rather than lost.
Section = Literal["warnings", "entry", "safety", "health", "help", "regional", "other"]
# The parts every page must have: without one, the page was not read as expected.
_REQUIRED: tuple[Section, ...] = ("warnings", "entry", "safety", "health")
# The values of `details.alert_status` and Layover's line for each (owner, 25 Dec 2026), "all
# travel" before "all but essential travel".
_ALERTS = {
    "avoid_all_travel_to_whole_country": "FCDO advises against all travel to {country}.",
    "avoid_all_but_essential_travel_to_whole_country": (
        "FCDO advises against all but essential travel to {country}."
    ),
    "avoid_all_travel_to_parts": "FCDO advises against all travel to parts of {country}.",
    "avoid_all_but_essential_travel_to_parts": (
        "FCDO advises against all but essential travel to parts of {country}."
    ),
}


@dataclass(frozen=True)
class Block:
    """One heading of a page and the text under it."""

    section: Section
    group: str  # the part's title, as GOV.UK has it
    heading: str
    text: str
    url: str


@dataclass(frozen=True)
class Page:
    slug: str
    title: str
    updated_on: date
    blocks: tuple[Block, ...]
    label: SourceLabel
    alerts: tuple[str, ...] = ()  # keys of `_ALERTS`, in its order
    has_map: bool = False


# Reads one page by its slug. Raises `SourceFailed`, `httpx.HTTPError` or `ValueError`.
ReadPage = Callable[[str], Awaitable[Page]]

_BLOCK_TAGS = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "caption",
        "dd",
        "details",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "summary",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    ]
)


@dataclass
class _Cut:
    heading: str | None
    anchor: str | None
    paragraphs: list[tuple[bool, str]]  # (a list item, its text)

    def text(self) -> str:
        said = ""
        for n, (item, line) in enumerate(self.paragraphs):
            after_item = n > 0 and item and self.paragraphs[n - 1][0]
            said += line if n == 0 else ("\n" if after_item else "\n\n") + line
        return said


class _Reader(HTMLParser):
    """A part's HTML as headed blocks of plain text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cuts: list[_Cut] = [_Cut(None, None, [])]
        self._words: list[str] = []
        self._lists: list[list[int]] = []  # [an ordered list, the items so far]
        self._marker: str | None = None
        self._h2: str | None = None  # the anchor of the heading being read
        self._in_h2 = False
        self._skipped = 0

    def _flush(self) -> None:
        lines = (" ".join(line.split()) for line in "".join(self._words).split("\n"))
        text = "\n".join(line for line in lines if line)
        self._words = []
        if not text:
            return
        if self._in_h2:
            last = self.cuts[-1]
            if last.heading is not None and not last.paragraphs:
                last.paragraphs.append((False, text))  # a heading straight after a heading
            else:
                self.cuts.append(_Cut(text, self._h2, []))
            return
        if self._marker is not None:
            self.cuts[-1].paragraphs.append((True, self._marker + text))
            self._marker = None
        else:
            self.cuts[-1].paragraphs.append((bool(self._lists), text))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skipped += 1
        elif tag == "br":
            self._words.append("\n")
        elif tag in _BLOCK_TAGS:
            self._flush()
        if tag in ("ul", "ol"):
            self._lists.append([tag == "ol", 0])
        elif tag == "li" and self._lists:
            ordered, count = self._lists[-1]
            self._lists[-1][1] = count + 1
            indent = "  " * (len(self._lists) - 1)
            self._marker = indent + (f"{count + 1}. " if ordered else "• ")
        elif tag == "h2":
            self._in_h2, self._h2 = True, dict(attrs).get("id")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skipped = max(0, self._skipped - 1)
        if tag in _BLOCK_TAGS:
            self._flush()
        if tag in ("ul", "ol") and self._lists:
            self._lists.pop()
        elif tag == "li":
            self._marker = None
        elif tag == "h2":
            self._in_h2 = False

    def handle_data(self, data: str) -> None:
        if not self._skipped:
            # A line break in the source is a space, as a browser shows it; only <br> breaks.
            self._words.append(data.replace("\n", " "))

    def read(self, body: str) -> list[_Cut]:
        self.feed(body)
        self.close()
        if self._skipped:  # a script or style never closed: the text after it was not read
            raise SourceFailed("an element is left open")
        self._flush()
        last = self.cuts[-1]
        if last.heading is not None and not last.paragraphs:  # a heading the part ends on
            self.cuts[-2].paragraphs.append((False, last.heading))
        return [cut for cut in self.cuts if cut.paragraphs]


def _section(part_slug: str) -> Section:
    slug = part_slug.lower()
    if slug.endswith("safety-and-security"):  # three spellings on 25 Dec 2026
        return "safety"
    known: dict[str, Section] = {
        "warnings-and-insurance": "warnings",
        "entry-requirements": "entry",
        "health": "health",
        "getting-help": "help",
        "regional-risks": "regional",
    }
    return known.get(slug, "other")


def _alerts(slug: str, status: Any) -> tuple[str, ...]:
    """What GOV.UK says it advises against. Anything but a list of the known values is a changed
    format, never read as no warning."""
    if not isinstance(status, list) or any(value not in _ALERTS for value in status):
        log.error("advice_alert_status_unknown", page=slug)
        raise SourceFailed("unknown alert status")
    return tuple(value for value in _ALERTS if value in status)


def parse_page(slug: str, payload: Any, *, read_at: datetime) -> Page:
    """A Content API answer as a page. Raises `SourceFailed` on anything that is not this
    country's current travel advice with its date and its main parts."""
    try:
        if (
            payload["document_type"] != "travel_advice"
            or payload["base_path"] != f"/foreign-travel-advice/{slug}"
            or payload.get("withdrawn_notice")
        ):
            raise SourceFailed("not this travel advice")
        updated = datetime.fromisoformat(payload["public_updated_at"])
        title = str(payload["title"]).strip()
        details = payload["details"]
        parts = [
            (str(part["slug"]), " ".join(str(part["title"]).split()), str(part["body"]))
            for part in details["parts"]
        ]
        alerts = _alerts(slug, details.get("alert_status"))
        has_map = bool(details.get("image"))
    except (KeyError, TypeError) as error:
        raise SourceFailed("unexpected shape") from error
    if updated.tzinfo is None or not title:
        raise SourceFailed("unexpected shape")
    blocks: list[Block] = []
    for part_slug, group, body in parts:
        section = _section(part_slug)
        if section == "other":
            log.warning("advice_new_part", page=slug, part=part_slug)
        # The first part is the page itself; the others have their own address.
        url = page_url(slug) + ("" if section == "warnings" else f"/{part_slug}")
        for cut in _Reader().read(body):
            blocks.append(
                Block(
                    section=section,
                    group=group,
                    heading=cut.heading or group,
                    text=cut.text(),
                    url=url if cut.anchor is None else f"{url}#{cut.anchor}",
                )
            )
    if not set(_REQUIRED) <= {block.section for block in blocks}:
        raise SourceFailed("a part is missing")
    label = SourceLabel(
        status="live",
        source=f"{SOURCE}, {LICENCE}",
        source_url=HttpUrl(page_url(slug)),
        captured_at=read_at,
    )
    day = updated.astimezone(_LONDON).date()
    return Page(slug, title, day, tuple(blocks), label, alerts, has_map)


_next_call = 0.0


async def _wait_for_turn() -> None:
    """Keep the calls of this process at least 0.1 seconds apart."""
    global _next_call
    now = time.monotonic()
    at = max(now, _next_call)
    _next_call = at + MIN_SECONDS_BETWEEN_CALLS  # taken before any wait, so calls queue
    if at > now:
        await asyncio.sleep(at - now)


async def read_page(slug: str, *, client: httpx.AsyncClient) -> Page:
    await _wait_for_turn()
    # `mediawiki.query` is one JSON `GET` with a size limit and the project's User-Agent.
    payload = await mediawiki.query(
        API + slug, {}, client=client, limit_s=TIMEOUT_SECONDS, max_bytes=MAX_BYTES
    )
    return parse_page(slug, payload, read_at=datetime.now(UTC))


def reader(client: Callable[[], httpx.AsyncClient]) -> ReadPage:
    """Reads pages with the app's HTTP client, looked up at each read."""

    async def read(slug: str) -> Page:
        return await read_page(slug, client=client())

    return read


async def fetch_page(page: AdvicePage, read: ReadPage) -> Page | None:
    """The page, or None when it can't be read just now."""
    try:
        async with asyncio.timeout(TOTAL_SECONDS):
            return await read(page.slug)
    except (httpx.HTTPError, ValueError, SourceFailed, TimeoutError) as error:
        log.error("advice_page_failed", error=type(error).__name__)
        return None


def _about(place: TripPlace) -> PlaceRef:
    return PlaceRef(id=place.id, country=place.country)


def unread_card(place: TripPlace, page: AdvicePage | None) -> AdviceCard:
    """The card with a link and no date: the page could not be read, or GOV.UK has none."""
    unavailable = [SourceLabel(status="unavailable", source=SOURCE)]
    if page is None:
        return AdviceCard(
            kind="advice_card",
            state="not_known",
            place=place.name,
            fcdo_url=HttpUrl(page_url(None)),
            missing=f"Layover has no FCDO travel advice page for {place.name}",
            sources=unavailable,
            about=_about(place),
        )
    return AdviceCard(
        kind="advice_card",
        state="error",
        place=page.name,
        fcdo_url=HttpUrl(page_url(page.slug)),
        sources=unavailable,
        about=_about(place),
    )


def filled_card(place: TripPlace, page: AdvicePage, read: Page) -> AdviceCard:
    return AdviceCard(
        kind="advice_card",
        state="filled",
        place=page.name,
        title=read.title,
        fcdo_url=HttpUrl(page_url(page.slug)),
        updated_on=read.updated_on,
        warnings=[_ALERTS[alert].format(country=page.name) for alert in read.alerts],
        has_map=read.has_map,
        sources=[read.label],
        about=_about(place),
    )


async def advice_for(place: TripPlace, *, read: ReadPage) -> AdviceCard | None:
    """The travel advice card for `place`; None for a place in the UK, which has none."""
    if is_uk(listed_today(place)):
        return None
    page = advice_page(place)
    if page is None:
        return unread_card(place, None)
    got = await fetch_page(page, read)
    return unread_card(place, page) if got is None else filled_card(place, page, got)


def advises_against(block: Block) -> bool:
    """A warning against travel: it is quoted first, whatever was asked (owner, 25 Dec 2026)."""
    words = " ".join(f"{block.heading} {block.text}".split()).casefold()
    return block.section == "warnings" and "advises against" in words


def passages_of(
    place: TripPlace,
    page: AdvicePage,
    read: Page,
    sections: Sequence[Section],
    is_open: Callable[[Sequence[Block]], frozenset[int]],
) -> Passages:
    """The warnings against travel first, then every other block of `sections` and of any new
    part, all quoted whole. `is_open` says which of them show their text at once; the rest open
    on request."""
    chosen = [b for b in read.blocks if advises_against(b)] + [
        b
        for section in get_args(Section)
        if section in sections or section == "other"
        for b in read.blocks
        if b.section == section and not advises_against(b)
    ]
    shown = is_open(chosen)
    return Passages(
        kind="passages",
        state="filled" if chosen else "empty",
        place=page.name,
        title=f"Travel advice: {page.name}",
        passages=[
            Passage(
                id=f"{page.slug}#{n}-{block.section}",
                group=block.group,
                open=n in shown,
                licence=LICENCE,
                licence_url=HttpUrl(LICENCE_URL),
                heading=block.heading,
                text=block.text,
                url=HttpUrl(block.url),
                source_name=f"{read.title}, GOV.UK",
                updated_on=read.updated_on,
            )
            for n, block in enumerate(chosen)
        ],
        sources=[read.label],
        about=_about(place),
    )
