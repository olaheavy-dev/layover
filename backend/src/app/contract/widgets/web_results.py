"""`web_results`: web search results, not checked by Layover. No figures field.

Labelled Web search (decision 0017, which amends 0011 rule 2): shown as "From a web search, not
checked by Layover" with the retrieval date, never as Live, Cached or Fallback (`WIDGET-15`). A
failed search is labelled Unavailable.
"""

from typing import Any, Literal, Self

from pydantic import AwareDatetime, Field, HttpUrl, model_validator

from app.contract.common import WidgetBase
from app.contract.widgets._parts import Part


class WebResult(Part):
    title: str
    url: HttpUrl
    quote: str


class WebResults(WidgetBase):
    kind: Literal["web_results"]
    question: str | None = None
    results: list[WebResult] = Field(default_factory=list)
    retrieved_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _filled_has_retrieval_date(self) -> Self:
        if self.state == "filled" and self.retrieved_at is None:
            raise ValueError("filled web results need retrieved_at")
        if any(s.status not in ("web_search", "unavailable") for s in self.sources):
            raise ValueError("web results are labelled Web search or Unavailable (decision 0017)")
        if self.state == "error" and any(s.status == "web_search" for s in self.sources):
            raise ValueError("a failed search is labelled Unavailable, not Web search (0017)")
        return self


def upgrade_stored_widget(raw: dict[str, Any]) -> dict[str, Any]:
    """A stored widget in today's shape. Web results saved before decision 0017 carry `live` (the
    sample runs saved them, when the contract had no Web search label): they are read as
    `web_search`, so a trip saved then still loads. Anything else comes back as it is. The stored
    row is never changed in place."""
    if raw.get("kind") != "web_results":
        return raw
    sources = raw.get("sources")
    if not isinstance(sources, list) or not any(
        isinstance(s, dict) and s.get("status") == "live" for s in sources
    ):
        return raw
    upgraded = [
        {**s, "status": "web_search"} if isinstance(s, dict) and s.get("status") == "live" else s
        for s in sources
    ]
    return {**raw, "sources": upgraded}
