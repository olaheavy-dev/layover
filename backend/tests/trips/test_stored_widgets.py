"""`read_stored_widget`: one stored card as today's contract reads it (#289, built on #267)."""

from __future__ import annotations

from typing import Any

import pytest
from structlog.testing import capture_logs

from app.contract.widgets.unloadable import Unloadable
from app.contract.widgets.web_results import WebResults
from app.trips.stored_widgets import read_stored_widget

# A `daylight` card saved before #268: dates not set, but day 20, which the contract now refuses.
STALE_DAYLIGHT: dict[str, Any] = {
    "kind": "daylight",
    "state": "filled",
    "place": "Lisbon Secretplace",
    "day": "2027-05-20",
    "dates_set": False,
    "sources": [{"status": "live", "source": "sunrise-sunset.org"}],
}


def test_a_stale_card_reads_as_unloadable() -> None:
    with capture_logs() as logs:
        widget = read_stored_widget(STALE_DAYLIGHT)
    assert isinstance(widget, Unloadable)
    assert widget.original_kind == "daylight"
    [entry] = [e for e in logs if e["event"] == "stored_widget_unloadable"]
    assert entry["original_kind"] == "daylight"
    assert entry["error"] == "ValidationError"
    assert "Secretplace" not in repr(logs)
    assert "2027-05-20" not in repr(logs)


@pytest.mark.parametrize("stored", ["oops", 3, None, [], {"kind": 7}, {"kind": "Not Snake!"}])
def test_an_item_that_is_not_a_dict_reads_as_unloadable(stored: object) -> None:
    """Not a dict (or a dict with no usable kind): never an exception, kind "unknown"."""
    with capture_logs() as logs:
        widget = read_stored_widget(stored)
    assert isinstance(widget, Unloadable)
    assert widget.original_kind == "unknown"
    assert [e["original_kind"] for e in logs] == ["unknown"]


def test_an_old_web_results_card_is_upgraded() -> None:
    """A card saved before decision 0017 labelled its results `live`; it reads as `web_search`."""
    old: dict[str, Any] = {
        "kind": "web_results",
        "state": "filled",
        "question": "Can I take a pushchair on Lisbon trams?",
        "retrieved_at": "2026-11-18T09:00:00Z",
        "results": [{"title": "T", "url": "https://example.org/a", "quote": "Q"}],
        "sources": [
            {"status": "live", "source": "Tavily web search", "captured_at": "2026-11-18T09:00:00Z"}
        ],
    }
    widget = read_stored_widget(old)
    assert isinstance(widget, WebResults)
    assert widget.sources[0].status == "web_search"
