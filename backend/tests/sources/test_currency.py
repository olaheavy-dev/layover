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

from app.sources.currency import CountryCurrency, currencies_at, currency_for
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
    English label "pound sterling". places.json lists the UK as a country
    entry (Q145), so the refresh tool reads it like any other country.
    Source: https://www.wikidata.org/wiki/Q145, read 9 Dec 2026; places.json Q145, read 14 Dec 2026.
    """
    found = currency_for("Q145")
    assert found is not None
    assert (found.code, found.name) == ("GBP", "pound sterling")


def test_the_place_list_has_the_united_kingdom_once() -> None:
    """places.json lists the UK (Q145) exactly once, as a country entry.

    Working: the refresh reads countries from places.json and no longer adds the UK by hand. Q145 is
    one Wikidata item, so it appears as one entry, of kind "country": count 1.
    Source: https://www.wikidata.org/wiki/Q145; backend/src/app/data/places.json, read 14 Dec 2026.
    """
    places = json.loads((DATA.parent / "places.json").read_text(encoding="utf-8"))["places"]
    found = [entry for entries in places.values() for entry in entries if entry[0] == "Q145"]
    assert len(found) == 1
    assert found[0][2] == "country"


def test_two_currencies_is_not_known() -> None:
    """Panama (Q804) has two current currencies, so no single one is shown.

    Working: Wikidata Q804 has two currency statements with no end time: Q210472 (PAB, "Panamanian
    balboa") and Q4917 (USD, "United States dollar"). Choosing one would be a guess, so the answer
    is None, shown as "Not known" (decision 0011 rules 1 and 4).
    Source: https://www.wikidata.org/wiki/Q804, read 9 Dec 2026 (recorded answer, 2 rows for Q804's
    current statements, PAB and USD, none ended).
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


def test_the_netherlands_uses_the_euro_through_the_capital_link() -> None:
    """The Netherlands (Q29999) gives EUR through rule 8, the guarded capital link (#249).

    Working: Wikidata Q29999 has AWG, EUR, USD and XCG, each with P518, so no whole-country
    statement. Its capital (P36) is Amsterdam (Q727). The EUR statement's part, European Netherlands
    (Q2118709), is "said to be the same as" (P460) Q55 (the Netherlands), whose capital (P36)
    is also Q727. No other part has such a link, so EUR. Changed from "Not known" on 13 Dec 2026
    (owner: "Add a fragile extra rule").
    Source: https://www.wikidata.org/wiki/Q29999, https://www.wikidata.org/wiki/Q2118709 and
    https://www.wikidata.org/wiki/Q55, read 13 Dec 2026.
    """
    found = currency_for("Q29999")
    assert found is not None
    assert (found.code, found.name) == ("EUR", "euro")


def test_denmark_uses_the_danish_krone() -> None:
    """Denmark (Q756617) gives DKK, "Danish krone": one currency in every part (rule 7, #249).

    Working: Wikidata Q756617 has no whole-country statement. Its current statements with an
    ISO 4217 code are both the Danish krone (Q25417, P498 "DKK"), with P518 Denmark (Q35) and
    Greenland (Q223). The third, the Faroese krona (Q191068, for the Faroe Islands), has no P498
    code, so it is not read. Every coded part names DKK, so DKK.
    Source: https://www.wikidata.org/wiki/Q756617, https://www.wikidata.org/wiki/Q25417 and
    https://www.wikidata.org/wiki/Q191068, read 13 Dec 2026.
    """
    found = currency_for("Q756617")
    assert found is not None
    assert (found.code, found.name) == ("DKK", "Danish krone")


def test_poland_uses_the_zloty() -> None:
    """Poland (Q36) gives PLN, "złoty": the old code PLZ ended in 1997 (rule 6, #249).

    Working: Wikidata Q36 has one currency, the złoty (Q123213). Its ISO 4217 code statements are
    PLZ (end time 1 Jan 1997, so past) and PLN (no end time). PLN alone is current.
    Source: https://www.wikidata.org/wiki/Q123213, property P498, read 13 Dec 2026.
    """
    found = currency_for("Q36")
    assert found is not None
    assert found.code == "PLN"
    assert found.name == "złoty"


def test_taiwan_uses_the_new_taiwan_dollar() -> None:
    """Taiwan (Q865) gives TWD, "New Taiwan dollar": one statement, one part (rule 7, #249).

    Working: Wikidata Q865 has one current statement, Q208526 (P498 "TWD"), with P518 Taiwan Area
    (Q245107). One code in every part, so TWD.
    Source: https://www.wikidata.org/wiki/Q865 and https://www.wikidata.org/wiki/Q208526, read
    13 Dec 2026.
    """
    found = currency_for("Q865")
    assert found is not None
    assert (found.code, found.name) == ("TWD", "New Taiwan dollar")


def test_a_country_with_part_codes_and_no_capital_link_is_not_known() -> None:
    """Saint Helena, Ascension and Tristan da Cunha (Q192184) stays Not known.

    Working: Wikidata Q192184 keeps GBP and SHP across its parts, so rule 7 gives none, and no
    part is "said to be the same as" an item with its capital, so rule 8 gives none.
    Source: https://www.wikidata.org/wiki/Q192184, read 13 Dec 2026.
    """
    assert currency_for("Q192184") is None


def _file() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(DATA.read_text(encoding="utf-8"))
    return data


def test_only_the_expected_countries_gain_a_currency() -> None:
    """The countries with no single currency are exactly the six in the #249 drift table.

    Working: before #249, 10 of 214 countries were Not known: Lesotho (Q1013), Namibia (Q1030),
    Poland (Q36), the British Indian Ocean Territory (Q43448), Panama (Q804), Zimbabwe (Q954), the
    Netherlands (Q29999), Denmark (Q756617), Taiwan (Q865) and Saint Helena (Q192184). Rule 6 gives
    Poland PLN, rule 7 gives Denmark and Taiwan one code, and rule 8 gives the Netherlands EUR: four
    leave the list. Six remain: Lesotho (LSL, ZAR), Namibia (NAD, ZAR), the British Indian Ocean
    Territory (GBP, USD), Panama (PAB, USD), Zimbabwe (nine current currencies) and Saint Helena
    (none).
    A country added to or removed from this list by Wikidata's own edits fails here, and the PR's
    drift table explains it.
    Source: the #249 drift table, each row checked on Wikidata and read on 13 Dec 2026.
    """
    not_single = sorted(c["wikidata"] for c in _file()["countries"] if len(c["currencies"]) != 1)
    assert not_single == ["Q1013", "Q1030", "Q192184", "Q43448", "Q804", "Q954"]


def test_rule_8_changes_exactly_the_netherlands() -> None:
    """The countries the refresh filled through the capital link are the Netherlands alone.

    Working: rule 8 is the fragile rule (owner, 13 Dec 2026), so the data file lists the
    countries it filled (`source.capital_link`). Of the 214 countries, only the Netherlands (Q29999)
    has no answer after rule 7 and a part (Q2118709) "said to be the same as" Q55 with the same
    capital (Q727, Amsterdam). Another country in this list means a Wikidata edit, or a bug, has
    changed rule 8's answer: check it on Wikidata before changing this test.
    Source: https://www.wikidata.org/wiki/Q29999, read 13 Dec 2026.
    """
    assert _file()["source"]["capital_link"] == ["Q29999"]


def test_every_country_in_the_place_list_is_in_the_file() -> None:
    """Each country of places.json has an entry (maybe with no currency), so none goes missing."""
    places = json.loads((DATA.parent / "places.json").read_text(encoding="utf-8"))
    wanted = {e[0] for entries in places["places"].values() for e in entries if e[2] == "country"}
    have = {c["wikidata"] for c in json.loads(DATA.read_text(encoding="utf-8"))["countries"]}
    assert wanted <= have


# The countries the recording holds: those this file and tools/test_refresh_country_currencies.py
# check, each test's docstring saying which rule its country shows.
RECORDED_COUNTRIES = [
    "Q142",
    "Q145",
    "Q213",
    "Q224",
    "Q29999",
    "Q36",
    "Q37",
    "Q43",
    "Q45",
    "Q756617",
    "Q804",
    "Q865",
]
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


def test_currencies_at_a_countrys_code_gives_that_country() -> None:
    """PT is Portugal, which uses the euro.

    Working: country_codes.json gives Q45 the code PT; country_currencies.json gives Q45 one
    currency, EUR "euro", downloaded on the file's date.
    Source: backend/src/app/data/country_codes.json and country_currencies.json (Wikidata, CC0).
    """
    found = currencies_at("PT")
    assert found is not None
    assert (found.name, [c.code for c in found.currencies]) == ("Portugal", ["EUR"])
    assert found.source.data_date == DOWNLOADED


@pytest.mark.parametrize(
    ("code", "name", "currency"),
    [
        ("HK", "Hong Kong", "HKD"),
        ("BQ", "Caribbean Netherlands", "USD"),
        ("GL", "Greenland", "DKK"),
        ("CW", "Curaçao", "XCG"),
    ],
)
def test_currencies_at_a_territorys_code_gives_the_territory(
    code: str, name: str, currency: str
) -> None:
    """A place with its own code gets its territory's currency and name, not the country's.

    Working: each code is in country_codes.json `own` and in no country's `codes`; the territory
    file holds Wikidata's current currency of the item with that code.
    Source: backend/src/app/data/territory_currencies.json (Wikidata, CC0).
    """
    found = currencies_at(code)
    assert found is not None
    assert (found.name, [c.code for c in found.currencies]) == (name, [currency])
    assert found.source.source == "Wikidata"
    assert found.source.status == "cached"


def test_currencies_at_keeps_two_or_none_and_knows_no_other_code() -> None:
    """Working: Panama has PAB and USD; Saint Helena's entry has none; ZZ is no code.
    Source: backend/src/app/data/country_currencies.json."""
    panama, helena = currencies_at("PA"), currencies_at("SH")
    assert panama is not None
    assert [c.code for c in panama.currencies] == ["PAB", "USD"]
    assert helena is not None
    assert helena.currencies == ()
    assert currencies_at("ZZ") is None


def test_every_code_a_place_can_have_is_in_a_currency_file() -> None:
    """Working: every value of `codes` and `own` in country_codes.json has an entry.
    Source: backend/src/app/data/country_codes.json."""
    codes = json.loads((DATA.parent / "country_codes.json").read_text(encoding="utf-8"))
    for code in {*codes["codes"].values(), *codes["own"].values()}:
        assert currencies_at(code) is not None, code


def test_every_named_currency_has_a_minor_unit() -> None:
    """A conversion can be rounded for every currency either file names.

    Working: each code has an exponent in currencies.json.
    Source: backend/src/app/data/currencies.json (Unicode CLDR).
    """
    exponents = json.loads((DATA.parent / "currencies.json").read_text(encoding="utf-8"))[
        "minor_unit_exponents"
    ]
    territories = json.loads(
        (DATA.parent / "territory_currencies.json").read_text(encoding="utf-8")
    )["territories"]
    for entry in [*json.loads(DATA.read_text(encoding="utf-8"))["countries"], *territories]:
        for currency in entry["currencies"]:
            assert currency["code"] in exponents, entry["name"]
