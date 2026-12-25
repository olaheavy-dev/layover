"""The recorded GOV.UK pages as a reader, for tests of what Layover does with them."""

from __future__ import annotations

from datetime import UTC, datetime

from app.sources import fcdo
from app.sources.errors import SourceFailed
from tests.recorded_check import RECORDED_DIR, load_recording


class Pages:
    """Reads a recorded page; any other slug is a page that can't be read."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def __call__(self, slug: str) -> fcdo.Page:
        self.asked.append(slug)
        if not (RECORDED_DIR / "govuk" / f"{slug}.json").exists():
            raise SourceFailed("no recording")
        payload = load_recording("govuk", slug).response
        return fcdo.parse_page(slug, payload, read_at=datetime(2026, 12, 25, tzinfo=UTC))
