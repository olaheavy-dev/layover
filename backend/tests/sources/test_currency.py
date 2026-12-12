"""Tests for the country currency lookup (app.sources.currency), written before the code.

Expected failure before app.sources.currency exists: every test fails at import
(ModuleNotFoundError). The data file's own tests fail until `country_currencies.json` exists.
The expected values are from Wikidata (data is CC0: https://www.wikidata.org/wiki/Wikidata:Licensing,
read 9 Dec 2026), the file's capture date being the date its refresh ran.
"""

import importlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.sources.currency import CountryCurrency, currency_for
from tests.recorded_check import RECORDED_DIR, Recording, find_secrets, load_recording

DATA = Path(__file__).resolve().parents[2] / "src" / "app" / "data" / "country_currencies.json"
_SOURCE = json.loads(DATA.read_text(encoding="utf-8"))["source"]
DOWNLOADED = date.fromisoformat(_SOURCE["downloaded"])


def test_portugal_uses_the_euro() -> None:
    """Portugal (Q45) uses the euro: EUR, "euro", a Cached label dated by the file.

    Working: Wikidata Q45 (Portugal) has one current "currency" statement (P38) with no end
    time: Q4916, the euro. Q4916 has ISO 4217 code (P498) "EUR" and English label "euro". Its other
    statement, the escudo (Q468474), ended on 28 Feb 2002, so it is not current.
    Source: https://www.wikidata.org/wiki/Q45 and https://www.wikidata.org/wiki/Q4916, read
    9 Dec 2026
    (the recorded answer is backend/tests/recorded/wikidata/country-currencies.json).
    """
    found = currency_for("Q45")
    assert isinstance(found, CountryCurrency)
    assert (found.code, found.name) == ("EUR", "euro")
    assert found.source.status == "cached"
    assert found.source.source == "Wikidata"
    assert found.source.data_date == DOWNLOADED
    assert found.source.date_kind == "downloaded"  # the date is the file's download day (#263)


def test_united_kingdom_uses_pounds() -> None:
    """The United Kingdom (Q145) uses GBP, "pound sterling".

    Working: Wikidata Q145 has one current currency statement: Q25224, with ISO 4217 code "GBP" and
    English label "pound sterling". places.json lists no UK place, so the refresh tool adds Q145.
    Source: https://www.wikidata.org/wiki/Q145, read 9 Dec 2026.
    """
    found = currency_for("Q145")
    assert found is not None
    assert (found.code, found.name) == ("GBP", "pound sterling")


def test_two_currencies_is_not_known() -> None:
    """Panama (Q804) has two current currencies, so no single one is shown.

    Working: Wikidata Q804 has two currency statements with no end time: Q210472 (PAB, "Panamanian
    balboa") and Q4917 (USD, "United States dollar"). Choosing one would be a guess, so the answer
    is None, shown as "Not known" (decision 0011 rules 1 and 4).
    Source: https://www.wikidata.org/wiki/Q804, read 9 Dec 2026 (recorded answer, 4 rows for Q804's
    current statements and none ended).
    """
    assert currency_for("Q804") is None


def test_unknown_country_is_not_known() -> None:
    """An ID that is not in the file gives None, never a default such as GBP.

    Working: "Q0" is not a Wikidata item, so the file has no entry for it.
    Source: decision 0011 rule 4 (missing data is never shown as a favourable value).
    """
    assert currency_for("Q0") is None
    assert currency_for("") is None
    assert currency_for("not an id") is None


def test_ended_currency_is_not_current() -> None:
    """Croatia (Q224) gives the euro; the kuna (HRK) ended on 31 Dec 2022.

    Working: Wikidata Q224 holds HRK (end 2022-12-31), HRD (end 1994-05-30) and EUR (no end time).
    Only the euro is current, so the lookup gives one currency, EUR.
    Source: https://www.wikidata.org/wiki/Q224, read 9 Dec 2026.
    """
    found = currency_for("Q224")
    assert found is not None
    assert found.code == "EUR"


def test_france_uses_the_euro_not_the_cfp_franc() -> None:
    """France (Q142) gives EUR: the CFP franc applies only to parts, and the franc ended in 1999.

    Working: Wikidata Q142 has FRF (ended 1 Jan 1999), XPF three times with "applies to part"
    (P518: Q35555, Q33788, Q30971) and EUR with none. Only EUR is left.
    Source: https://www.wikidata.org/wiki/Q142, read 9 Dec 2026 (recorded answer).
    """
    found = currency_for("Q142")
    assert found is not None
    assert found.code == "EUR"


def test_one_preferred_currency_is_chosen_by_wikidata() -> None:
    """Lithuania (Q37) gives EUR: preferred rank, while the talonas (no end time) is normal.

    Working: Wikidata Q37 has LTT (normal, no end), LTL (normal, ended 31 Dec 2014) and EUR
    (preferred). Exactly one preferred statement is left, so EUR.
    Source: https://www.wikidata.org/wiki/Q37, read 9 Dec 2026 (recorded answer).
    """
    found = currency_for("Q37")
    assert found is not None
    assert found.code == "EUR"


def test_a_country_with_only_part_statements_is_not_known() -> None:
    """The Netherlands (Q29999): every current currency statement names a part, so none shows.

    Working: Wikidata Q29999 has AWG, EUR, USD and XCG, each with P518; ANG and NLG are ended.
    Source: https://www.wikidata.org/wiki/Q29999, read 9 Dec 2026 (recorded answer).
    """
    assert currency_for("Q29999") is None


def test_every_country_in_the_place_list_is_in_the_file() -> None:
    """Each country of places.json has an entry (maybe with no currency), so none goes missing."""
    places = json.loads((DATA.parent / "places.json").read_text(encoding="utf-8"))
    wanted = {e[0] for entries in places["places"].values() for e in entries if e[2] == "country"}
    have = {c["wikidata"] for c in json.loads(DATA.read_text(encoding="utf-8"))["countries"]}
    assert wanted <= have


# The countries the recording holds: those this file and tools/test_refresh_country_currencies.py
# check, each test's docstring saying which rule its country shows.
RECORDED_COUNTRIES = ["Q142", "Q145", "Q213", "Q224", "Q29999", "Q36", "Q37", "Q45", "Q804"]
RECORDING_PATH = RECORDED_DIR / "wikidata" / "country-currencies.json"


def _refresh_tool() -> Any:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
    return importlib.import_module("refresh_country_currencies")


def test_the_recording_has_its_date_and_source() -> None:
    """The recorded Wikidata answer behind the refresh tool's tests has its date and source."""
    recording = load_recording("wikidata", "country-currencies")
    assert recording.captured_at <= date.today()
    assert str(recording.source).startswith("https://query-next.wikidata.org/")
    assert len(recording.response["results"]["bindings"]) > 0


def test_the_recording_is_what_the_live_test_asks_for() -> None:
    """The recorded query is the one the live test sends, so running the live test refreshes it.

    Without this, the live test could check one country while the parser tests read a recording
    of nine that nothing rewrites (Codex on #252; AGENTS.md: a recording is refreshed by running the
    live test that wrote it).
    """
    tool = _refresh_tool()
    recording = load_recording("wikidata", "country-currencies")
    assert recording.request["query"] == tool.build_query(RECORDED_COUNTRIES)
    assert recording.request["url"] == tool.SPARQL_URL


@pytest.mark.live
def test_live_wikidata_rewrites_the_recording() -> None:
    """Calls the real query service (never in make check) and rewrites the recording, dated today.

    Run by hand: `uv run pytest tests/sources/test_currency.py -m live`. The recording is written
    before the check below, so a changed answer is kept and the refresh tool's tests show what
    changed (their working then needs checking against Wikidata again).

    Working: Portugal (Q45) still has one current currency, the euro (Q4916, EUR), with no end time.
    Source: https://www.wikidata.org/wiki/Q45, read 9 Dec 2026.
    """
    import httpx

    tool = _refresh_tool()
    query = tool.build_query(RECORDED_COUNTRIES)
    answer = httpx.post(
        tool.SPARQL_URL,
        data={"query": query},
        headers={
            "User-Agent": tool.DEFAULT_USER_AGENT,
            "Accept": "application/sparql-results+json",
        },
        timeout=tool.TIMEOUT_SECONDS,
    )
    answer.raise_for_status()
    recording = {
        "provider": "wikidata",
        "captured_at": date.today().isoformat(),
        "source": tool.SPARQL_URL,
        "request": {"method": "POST", "url": tool.SPARQL_URL, "query": query},
        "response": answer.json(),
    }
    assert find_secrets(recording) == []
    # Refuse an answer that is not a valid recording, or has no rows, before it replaces the file.
    Recording.model_validate(recording)
    assert recording["response"]["results"]["bindings"]
    RECORDING_PATH.write_text(
        json.dumps(recording, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    rows = tool.parse_results(recording["response"])
    today = date.today()
    current = [r["code"] for r in rows if r["country"] == "Q45" and tool.is_current(r, today)]
    assert current == ["EUR"]
