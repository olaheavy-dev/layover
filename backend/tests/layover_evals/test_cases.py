"""The evaluation cases table (docs/evaluations/cases.md) and its parser."""

from pathlib import Path

import pytest

from app.evals.cases import parse_cases


def _table(status: str) -> str:
    return (
        "## Cases\n\n"
        "| ID | Area | What | Passes | Fails | Scored by | Status |\n"
        "|---|---|---|---|---|---|---|\n"
        f"| `INTENT-01` | Intent | x | y | z | code | {status} |\n"
    )


def test_built_is_a_status(tmp_path: Path) -> None:
    path = tmp_path / "cases.md"
    path.write_text(_table("built"), encoding="utf-8")
    assert [c.status for c in parse_cases(path)] == ["built"]


def test_a_status_outside_the_legend_fails_parsing(tmp_path: Path) -> None:
    path = tmp_path / "cases.md"
    path.write_text(_table("done"), encoding="utf-8")
    with pytest.raises(ValueError, match="INTENT-01"):
        parse_cases(path)


def test_intent_09_and_10_exist_with_their_topics() -> None:
    by_id = {c.case_id: c for c in parse_cases()}
    assert "with_children" in by_id["INTENT-09"].title
    assert "dress_code" in by_id["INTENT-10"].title
    assert by_id["INTENT-09"].scored_by == "code"
    assert by_id["INTENT-10"].scored_by == "code"
