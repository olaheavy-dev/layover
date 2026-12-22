"""Tests for the national holidays adapter (app.sources.holidays), written before the code.

Expected failure before app.sources.holidays exists: every test fails at import
(ModuleNotFoundError). The release record test fails until the record and the package exist.
"""

import json
from datetime import date
from importlib.metadata import version
from pathlib import Path
from typing import Any

import holidays as holidays_lib
import pytest
from structlog.testing import capture_logs

from app.sources.holidays import name_language, national_holidays

RELEASE = Path(__file__).resolve().parents[2] / "src" / "app" / "data" / "holidays_release.json"


def test_portugal_may_2027() -> None:
    """The national holidays for Portugal in May 2027 are 1 May and 27 May.

    Working: Portugal's Labour Code, article 234(1), lists the mandatory holidays: 1 January,
    Good Friday, Easter Sunday, 25 April, 1 May, Corpus Christi, 10 June, 15 August, 5 October,
    1 November, 1, 8 and 25 December. Of these, the fixed-date ones in May are only 1 May (Labour
    Day). Corpus Christi is Easter + 60 days (the Thursday after Trinity Sunday). Easter Sunday
    2027 is 28 March. 28 March + 3 days = 31 March; + 30 days = 30 April (33 days); + 27 days =
    27 May (60 days). Easter was cross-checked with the anonymous Gregorian (Meeus/Jones/Butcher)
    algorithm, by hand, for Y = 2027: a = 2027 mod 19 = 13; b = 20, c = 27 (2027 div, mod 100);
    d = 20 div 4 = 5, e = 0; f = (20 + 8) div 25 = 1; g = (20 - 1 + 1) div 3 = 6;
    h = (19 * 13 + 20 - 5 - 6 + 15) mod 30 = 271 mod 30 = 1; i = 27 div 4 = 6, k = 27 mod 4 = 3;
    l = (32 + 2 * 0 + 2 * 6 - 1 - 3) mod 7 = 40 mod 7 = 5; m = (13 + 11 * 1 + 22 * 5) div 451
    = 134 div 451 = 0; month = (1 + 5 - 0 + 114) div 31 = 120 div 31 = 3 (March); day =
    (120 mod 31) + 1 = 27 + 1 = 28. Easter is 28 March 2027.
    Good Friday (26 March) and Easter (28 March) fall in March, not May.
    So May 2027 holds exactly 2027-05-01 and 2027-05-27.

    Source: Lei n.º 8/2016, 1 April 2016, Diário da República, 1.ª série, n.º 64, p. 1112,
    article 2, which sets the wording of article 234(1) of the Código do Trabalho (Lei n.º 7/2009):
    https://www.garrigues.com/sites/default/files/noticias/files/l_8_2016.pdf (a copy of the
    official page; read on 22 Nov 2026). Easter 2027 = 28 March:
    https://www.timeanddate.com/holidays/us/easter-sunday (read on 22 Nov 2026).
    """
    result = national_holidays("PT", 2027, 5)

    assert result.state == "filled"
    assert [h.day for h in result.holidays] == [date(2027, 5, 1), date(2027, 5, 27)]
    assert result.national_only is True
    assert (result.year, result.month, result.country) == (2027, 5, "PT")
    label = result.sources[0]
    assert label.status == "cached"
    assert label.source == "holidays (Python library)"
    assert label.data_date == date(2026, 11, 17)  # the release date in holidays_release.json
    # the label links the release page a person can read, not the raw JSON that was read
    assert str(label.source_url) == "https://pypi.org/project/holidays/0.109/"


def test_country_without_data() -> None:
    """An unsupported country code is not known, never an empty list.

    Working: "ZZ" is not an ISO 3166-1 alpha-2 country the library supports, so Layover has no
    list and must not say "no holidays".
    Source: decision 0011 rule 4 (missing data is never shown as zero or a clean result).
    """
    result = national_holidays("ZZ", 2027, 5)

    assert result.state == "not_known"
    assert result.missing
    assert result.holidays == []
    assert result.sources[0].status == "unavailable"


@pytest.mark.parametrize("code", ["", " ", "PRT", "P", "P1", "1234"])
def test_a_code_that_is_not_two_letters_is_not_known(code: str) -> None:
    """A code that is not two letters gives "not known" with a plain reason, never the raw code.

    Working: ISO 3166-1 alpha-2 codes are exactly two letters, so "", "P", "PRT", "P1" and
    "1234" cannot be one. The reason is the brief's wording for this state, "No country for this
    place".
    Source: docs/design/brief.md (public_holidays "not known": "No country for this place").
    """
    result = national_holidays(code, 2027, 5)

    assert result.state == "not_known"
    assert result.missing == "No country for this place"
    assert result.holidays == []
    assert result.sources[0].status == "unavailable"


def test_unsupported_country_reason_does_not_show_the_raw_code() -> None:
    """A two-letter code the library lacks says so without echoing the code.

    Working: "ZZ" is two letters but not a supported country, so the reason must be the fixed
    sentence below and must not contain "ZZ".
    Source: docs/design/brief.md (plain, fixed wording; no raw input shown to travellers).
    """
    result = national_holidays("zz", 2027, 5)

    assert result.state == "not_known"
    assert result.missing == "No holiday list for this country"
    assert "ZZ" not in (result.missing or "")
    # Issue #83 item 4: with no place given, the place line is not the raw code either.
    assert result.place == "this place"


def test_supported_month_without_holidays_is_empty() -> None:
    """A supported country with no national holiday in the month is a known "empty".

    Working: Portugal's article 234 list (see test_portugal_may_2027) has no date in July, so
    July 2027 has none.
    Source: Lei n.º 8/2016, article 2 (same page as above).
    """
    result = national_holidays("PT", 2027, 7)

    assert result.state == "empty"
    assert result.holidays == []
    assert result.sources[0].status == "cached"
    # The library lists Portugal's districts as subdivisions (Quick Start, "Portugal PT
    # Districts: 01 (Aveiro) ...", https://holidays.readthedocs.io/en/latest/, read on
    # 13 Dec 2026), so the empty month adds that regional holidays may still apply (#80).
    assert result.has_regions is True


def test_release_record_matches_installed() -> None:
    record = json.loads(RELEASE.read_text(encoding="utf-8"))

    assert record["version"] == version("holidays")
    assert record["page"] == f"https://pypi.org/project/holidays/{record['version']}/"
    assert record["source"] == f"https://pypi.org/pypi/holidays/{record['version']}/json"
    assert date.fromisoformat(record["released"]) <= date.fromisoformat(record["checked"])


def test_gb_national_may_2027() -> None:
    """GB in May 2027 has 3 May and 31 May, the days all four nations share.

    Working: GOV.UK lists, for each of `england-and-wales`, `scotland` and `northern-ireland`, an
    early May bank holiday on 2027-05-03 and a spring bank holiday on 2027-05-31, and nothing else
    in May. So the national list for May 2027 is those two dates.
    Source: https://www.gov.uk/bank-holidays.json, read on 13 Dec 2026.
    """
    result = national_holidays("GB", 2027, 5)

    assert result.state == "filled"
    assert [h.day for h in result.holidays] == [date(2027, 5, 3), date(2027, 5, 31)]


def test_gb_august_regional_may_apply() -> None:
    """GB in August 2027 has no national holiday, and the card says regional ones may apply.

    Working: GOV.UK has the summer bank holiday on 2027-08-02 for `scotland` and on 2027-08-30
    for `england-and-wales`: the dates differ, so no August date is common to all four nations
    and the national list is empty. GB has regions, so the empty state is not a clean "none".
    Source: https://www.gov.uk/bank-holidays.json, read on 13 Dec 2026.
    """
    result = national_holidays("GB", 2027, 8)

    assert result.state == "empty"
    assert result.holidays == []
    assert result.has_regions is True


def test_filled_gb_also_marks_its_regions() -> None:
    """A GB list also carries the flag, so the website can tell the list is national only.

    Working: GB has four nations with their own holidays (GOV.UK, see above), so the flag is
    set whatever the month holds.
    Source: https://www.gov.uk/bank-holidays.json, read on 13 Dec 2026.
    """
    assert national_holidays("GB", 2027, 5).has_regions is True


def test_country_without_regions_says_so() -> None:
    """A country the library gives no subdivisions for does not claim regional holidays.

    Working: the library lists no subdivisions for Monaco ("MC"), so the flag stays False and
    the empty state must not mention regions.
    Source: `holidays` 0.109 `country_holidays("MC").subdivisions == ()`, read on 13 Dec 2026
    (https://holidays.readthedocs.io/en/latest/).
    """
    result = national_holidays("MC", 2027, 7)

    assert result.state in {"empty", "filled"}
    assert result.has_regions is False


def test_library_failure_is_the_error_state(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any exception from the library gives the error state, logged by type only.

    Working: the library raises RuntimeError("secret detail"); the widget must be `error` with
    an Unavailable label and no holidays, and the log line holds "RuntimeError" but not the text.
    Source: docs/design/brief.md (public_holidays error: "The holidays library could not run");
    decision 0011 rule 4 (missing data is never a clean result).
    """

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr("app.sources.holidays.holidays_lib.country_holidays", boom)

    with capture_logs() as logs:
        result = national_holidays("PT", 2027, 5, place="Lisbon")

    assert result.state == "error"
    assert result.holidays == []
    assert result.sources[0].status == "unavailable"
    assert result.country == "PT"
    assert [entry.get("error") for entry in logs] == ["RuntimeError"]
    # The country code helps debugging and is not personal data.
    assert [entry.get("country") for entry in logs] == ["PT"]
    assert "secret detail" not in str(logs)


def test_holiday_name_language_pt() -> None:
    """Portugal has no en_GB, so names are the library's American English.

    Working: the library's Portugal languages are en_US, pt_PT and uk (no en_GB). 1 May is
    "Labor Day" in en_US, as the library gives it; it is not translated or respelt.
    Source: https://holidays.readthedocs.io/en/latest/ (Portugal entry, supported languages),
    and `holidays` 0.109 output, read on 13 Dec 2026.
    """
    result = national_holidays("PT", 2027, 5)

    assert next(h.name for h in result.holidays) == "Labor Day"


def test_holiday_name_language_gb(monkeypatch: pytest.MonkeyPatch) -> None:
    """GB has en_GB, so the adapter asks for it; its names are quoted as the library gives them.

    Working: the library's United Kingdom languages are en_GB (default), en_US, th and ur_PK, so
    the chosen language is en_GB. For 2027 the en_GB and en_US names are the same words in 0.109
    ("May Day", "Spring Bank Holiday"), so the names alone cannot show the choice: the test
    checks the chosen language and the names it gives.
    Source: https://holidays.readthedocs.io/en/latest/ (United Kingdom, supported languages) and
    `holidays` 0.109 `country_holidays("GB").supported_languages`, read on 13 Dec 2026.
    """
    assert name_language("GB") == "en_GB"
    assert name_language("PT") == "en_US"
    assert name_language("FR") == "en_US"

    # The names cannot show the choice, so check the language the adapter asks the library for.
    real = holidays_lib.country_holidays
    asked: list[Any] = []

    def spy(*args: Any, **kwargs: Any) -> Any:
        if "years" in kwargs:
            asked.append(kwargs.get("language"))
        return real(*args, **kwargs)

    monkeypatch.setattr("app.sources.holidays.holidays_lib.country_holidays", spy)
    result = national_holidays("GB", 2027, 5)
    assert asked == ["en_GB"]
    assert [h.name for h in result.holidays] == ["May Day", "Spring Bank Holiday"]
    national_holidays("PT", 2027, 5)
    assert asked == ["en_GB", "en_US"]


def test_a_range_within_one_month_has_no_end_month() -> None:
    """An end month equal to the start month is one month.

    Working: May 2027 to May 2027 is May alone, so there is no later month to name. Portugal's
    fixed holidays then are 1 May and 27 May (as in the first test).
    Source: the contract (`PublicHolidays`: end_year and end_month only for a later month).
    """
    result = national_holidays("PT", 2027, 5, end_year=2027, end_month=5)

    assert (result.end_year, result.end_month) == (None, None)
    assert [h.day for h in result.holidays] == [date(2027, 5, 1), date(2027, 5, 27)]
