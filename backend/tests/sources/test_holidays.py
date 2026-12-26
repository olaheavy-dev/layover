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
    assert label.data_date == date(2026, 12, 15)  # the release date in holidays_release.json
    # the label links the release page a person can read, not the raw JSON that was read
    assert str(label.source_url) == "https://pypi.org/project/holidays/0.111/"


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
    """Portugal has no en_GB and its own language is not English: names are American English.

    Working: the library's Portugal languages are en_US, pt_PT and uk (no en_GB), and its
    default is pt_PT. 1 May is "Labor Day" in en_US, as the library gives it; it is not translated
    or respelt.
    Source: https://holidays.readthedocs.io/en/latest/ (Portugal entry, supported languages),
    and `holidays` 0.109 output, read on 13 Dec 2026.
    """
    result = national_holidays("PT", 2027, 5)

    assert next(h.name for h in result.holidays) == "Labor Day"


@pytest.mark.parametrize(
    ("country", "month", "language", "expected"),
    [
        # 23 May 2027 is a Sunday, so Labour Day is also observed on Monday 24 May.
        (
            "JM",
            5,
            "en_JM",
            [(23, "National Labour Day"), (24, "National Labour Day (observed)")],
        ),
        # Anzac Day, 25 April 2027, is a Sunday, so it is also observed on Monday 26 April.
        ("NZ", 4, "en_NZ", [(25, "Anzac Day"), (26, "Anzac Day (observed)")]),
        # The fourth Monday of October 2027 (the Mondays are 4, 11, 18, 25).
        ("NZ", 10, "en_NZ", [(25, "Labour Day")]),
        # The first Monday of September 2027 (1 September is a Wednesday).
        ("CA", 9, "en_CA", [(6, "Labour Day")]),
    ],
)
def test_holiday_names_are_the_countrys_own_english(
    country: str, month: int, language: str, expected: list[tuple[int, str]]
) -> None:
    """A country without en_GB but with its own English gives its names in that English.

    Working: the dates are worked out in the comment on each case (New Zealand: Holidays Act
    2003, Mondayised Anzac Day and the fourth Monday of October; Canada: Canada Labour Code, the
    first Monday of September; Jamaica: 23 May, moved to Monday when it is a Sunday).
    Source: owner, 24 Dec 2026, "Country's own English (Recommended)"; the spellings are those
    of the library's en_JM, en_NZ and en_CA names
    (https://holidays.readthedocs.io/en/latest/), the default language of each country.
    """
    assert name_language(country) == language

    result = national_holidays(country, 2027, month)

    assert [(h.day.day, h.name) for h in result.holidays] == expected


@pytest.mark.parametrize(
    ("country", "month", "language", "day", "name"),
    [
        # 1 May is Labour Day in both.
        ("CM", 5, "en_CM", 1, "Labour Day"),
        ("CY", 5, "en_CY", 1, "Labour Day"),
        # Ching Ming falls on 5 April in 2027.
        ("HK", 4, "en_HK", 5, "Ching Ming Festival"),
    ],
)
def test_holiday_names_use_the_countrys_english_beside_its_own_language(
    country: str, month: int, language: str, day: int, name: str
) -> None:
    """A country whose own language is not English still gets its own English where there is one.

    Working: Cameroon's default is fr, Cyprus's el and Hong Kong's zh_HK, and the library has
    en_CM, en_CY and en_HK for them.
    Source: owner, 24 Dec 2026, "Country's own English (Recommended)"; the spellings are the
    library's en_CM, en_CY and en_HK names (https://holidays.readthedocs.io/en/latest/).
    """
    assert name_language(country) == language

    result = national_holidays(country, 2027, month)

    assert (day, name) in [(h.day.day, h.name) for h in result.holidays]


def test_holiday_name_language_for_an_alias_and_a_lower_case_code() -> None:
    """The country's own English is found from the library's alias and from a lower-case code.

    Working: "HKG" is the library's alpha-3 alias for Hong Kong, so it takes en_HK; the adapter
    upper-cases "cy", so Cyprus's 1 May 2027 is "Labour Day" there too.
    Source: https://holidays.readthedocs.io/en/latest/ (country codes).
    """
    assert name_language("HKG") == "en_HK"

    result = national_holidays("cy", 2027, 5)

    assert (1, "Labour Day") in [(h.day.day, h.name) for h in result.holidays]


def test_holiday_names_in_india_are_indian_english() -> None:
    """India's own English is en_IN, which spells the feast "Id-ul-Fitr".

    Working: the library's India languages include en_IN (its default) and en_US but no en_GB.
    Source: owner, 24 Dec 2026, "Country's own English (Recommended)"; the spelling is the
    library's en_IN name (https://holidays.readthedocs.io/en/latest/).
    """
    assert name_language("IN") == "en_IN"

    names = [h.name for h in national_holidays("IN", 2027, 3).holidays]

    assert "Id-ul-Fitr" in names
    assert "Eid al-Fitr" not in names


@pytest.mark.parametrize("country", ["PT", "FR", "MA"])
def test_holiday_names_fall_back_to_american_english(country: str) -> None:
    """A country without en_GB and without its own English gets en_US.

    Working: the library's languages for Portugal (en_US, pt_PT, uk), France (en_US, fr, th, uk)
    and Morocco (ar, en_US, es, fr, hi, ur_PK, zgh) hold neither en_GB nor en_PT, en_FR or en_MA.
    Source: owner, 24 Dec 2026, "Country's own English (Recommended)": British first, then the
    country's own English, then American.
    """
    assert name_language(country) == "en_US"


def test_country_with_no_listed_languages() -> None:
    """A country the library lists no languages for keeps the library's own names.

    Working: Antarctica ("AQ") has no supported languages and no default one, so the choice is
    en_US, which the library answers with its only names. 1 December is Antarctica Day, the day
    the Antarctic Treaty was signed in 1959; 25 December is Christmas Day.
    Source: https://www.ats.aq/e/antarctictreaty.html (signed 1 December 1959).
    """
    assert holidays_lib.country_holidays("AQ").supported_languages == ()
    assert name_language("AQ") == "en_US"

    result = national_holidays("AQ", 2027, 12)

    assert [(h.day.day, h.name) for h in result.holidays] == [
        (1, "Antarctica Day"),
        (25, "Christmas Day"),
    ]


def test_morocco_keeps_new_years_day() -> None:
    """Morocco's January holidays include 1 January, which the library files as "government".

    Working: 1 January (New Year's Day) is one of the days Décret n° 2-77-169 adds for the
    public administration; 11 January (Proclamation of Independence) and 14 January (Amazigh
    New Year) are statutory holidays under Décret n° 2-04-426 and Décret n° 2-23-688.
    Source: owner, 24 Dec 2026, "Keep showing them (Recommended)";
    https://github.com/vacanza/holidays/pull/4370 (the decrees and the split, read 24 Dec 2026).
    """
    result = national_holidays("MA", 2027, 1)

    assert [h.day for h in result.holidays] == [
        date(2027, 1, 1),
        date(2027, 1, 11),
        date(2027, 1, 14),
    ]
    assert result.holidays[0].name == "New Year's Day"


def test_morocco_keeps_the_second_day_of_eid() -> None:
    """Both days of Eid al-Adha show.

    Working: May 2027 holds Labour Day (1 May) and Eid al-Adha. The library's estimate of its
    first day in Morocco is 17 May; Décret n° 2-77-169 adds the second day, 17 + 1 = 18 May.
    Source: owner, 24 Dec 2026, "Keep showing them (Recommended)";
    https://github.com/vacanza/holidays/pull/4370 (read 24 Dec 2026).
    """
    result = national_holidays("MA", 2027, 5)

    assert [h.day for h in result.holidays] == [
        date(2027, 5, 1),
        date(2027, 5, 17),
        date(2027, 5, 18),
    ]
    assert result.holidays[2].name == "Eid al-Adha (estimated)"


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
        # The calendar whose names are shown; the ones that compare regions name no language.
        if "years" in kwargs and "language" in kwargs:
            asked.append(kwargs["language"])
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


@pytest.mark.parametrize(
    ("code", "month"),
    [("SK", 6), ("AM", 2), ("MO", 3), ("NL", 2), ("NO", 2), ("PL", 2)],
)
def test_national_holidays_regions_that_keep_the_same_days_say_nothing_regional(
    code: str, month: int
) -> None:
    """#473: the library lists regions for these countries, but no region's public holidays
    differ from the national ones.

    Working: for each code, `set(country_holidays(code, years=2027, subdiv=s))` equals
    `set(country_holidays(code, years=2027))` for every `s` in `.subdivisions` (Slovakia's 8 are
    listed for school holidays only). None of these months has a national holiday in 2027, so the
    month is empty and must not say regional holidays may apply.
    Source: `holidays` 0.111, the pinned version, read on 26 Dec 2026.
    """
    result = national_holidays(code, 2027, month)
    assert result.has_regions is False


@pytest.mark.parametrize(("code", "month"), [("DE", 3), ("ES", 3), ("PT", 2), ("GB", 8)])
def test_national_holidays_regions_that_differ_say_regional_ones_may_apply(
    code: str, month: int
) -> None:
    """Working (2027, days a region keeps and the country does not): DE, Berlin (BE) 8 Mar; ES,
    Andalusia (AN) 1 Mar; PT, district 01 12 May; GB, England (ENG) 30 Aug. So each country's
    public holidays differ between its regions, in every month of the year.
    Source: `holidays` 0.111 `country_holidays(code, years=2027, subdiv=...)`, 26 Dec 2026.
    """
    assert national_holidays(code, 2027, month).has_regions is True


@pytest.mark.parametrize("country", ["AT", "BE"])
def test_national_holidays_september_keeps_the_regional_line_for_austria_and_belgium(
    country: str,
) -> None:
    """Regional days the library keeps outside `public` (Austria) or only under `school`
    (Belgium). Neither country has a national holiday in September 2027.

    Working: Austria, Salzburg marks 24 September (Rupert), which `holidays` 0.111 gives under
    another category than `public`. Belgium, the French Community marks 27 September.
    Source: Land Salzburg, "Am 24. September, dem Landesfeiertag" (21 Sept 2026, read 26 Dec
    2026), https://service.salzburg.gv.at/lkorrj/detail?nachrid=72515 ; `holidays` 0.111,
    `holidays/countries/belgium.py`, `_populate_subdiv_french_school_holidays` ("French Community
    Day", 27 September, category `school`), read 26 Dec 2026.
    """
    result = national_holidays(country, 2027, 9)
    assert (result.state, result.has_regions) == ("empty", True)
