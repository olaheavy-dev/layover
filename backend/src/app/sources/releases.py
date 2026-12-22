"""Labels for values calculated on Layover's server: Cached, dated by the release of the library
or data they come from (step 3 design, 6b). `data/daylight_releases.json` records the releases,
and a test compares it with the installed packages."""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.contract.common import SourceLabel

_RELEASES = Path(__file__).resolve().parent.parent / "data" / "daylight_releases.json"


@lru_cache(maxsize=1)
def _load() -> dict[str, dict[str, str]]:
    data: dict[str, dict[str, str]] = json.loads(_RELEASES.read_text(encoding="utf-8"))
    return data


def release_label(package: str, source: str) -> SourceLabel:
    release = _load()[package]
    return SourceLabel(
        status="cached",
        source=source,
        source_url=release["page"],
        data_date=date.fromisoformat(release["released"]),
    )
