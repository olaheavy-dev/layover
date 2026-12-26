"""National public holidays from the `holidays` Python library (cached data, no network).

The library holds its rules in code, so a value is "cached" and dated by the library release
(`data/holidays_release.json`). It covers national holidays only; local or regional ones may be
missing, and the widget says so (`national_only`). A country whose holidays differ between
its regions (`has_regions`) gets a regional line on an empty month. An unsupported country is
"not known", never an empty list (decision 0011 rule 4).
"""

import json
import re
from datetime import date
from functools import cache
from pathlib import Path

import holidays as holidays_lib
import structlog

from app.contract.common import SourceLabel
from app.contract.widgets.public_holidays import Holiday, PublicHolidays

log = structlog.get_logger()

# Categories read as well as `public`, by country.
# Morocco: the library (0.111) keeps only the private sector's statutory days in `public`, and
# moved 1 January and the second days of Eid al-Fitr, Eid al-Adha and the Prophet's Birthday, which
# the public administration also takes, to `government`: https://github.com/vacanza/holidays/pull/4370
# Owner, 24 Dec 2026: "Keep showing them (Recommended)". No other country without the owner.
EXTRA_CATEGORIES: dict[str, tuple[str, ...]] = {"MA": ("government",)}

SOURCE = "holidays (Python library)"
_ALPHA2 = re.compile(r"^[A-Z]{2}$")
_RELEASE = Path(__file__).resolve().parent.parent / "data" / "holidays_release.json"
# Codes whose list the library has but Layover must not show, each with its reason and source.
# Kept small and reviewed: a code here reads "Not known", never the library's list or "none".
_NOT_SHOWN = {
    # Western Sahara (owner, 24 Dec 2026: "Not known", #287). The library's only calendar is the
    # Sahrawi Republic's official one, while "Most of Western Sahara is under administration of
    # Morocco" (GOV.UK, read 24 Dec 2026:
    # https://www.gov.uk/foreign-travel-advice/western-sahara/safety-and-security).
    "EH",
}


def _release() -> dict[str, str]:
    data: dict[str, str] = json.loads(_RELEASE.read_text(encoding="utf-8"))
    return data


def name_language(country: str) -> str:
    """The language for holiday names: `en_GB` where the library has it, else the country's own
    English (`en_` and its code, for example `en_CY`), else `en_US`.

    Owner's choice, 24 Dec 2026: "Country's own English (Recommended)", which amends "British
    where available" (9 Dec 2026). Names are quoted as the library gives them, never translated.
    An unsupported country raises `NotImplementedError`.
    """
    calendar = holidays_lib.country_holidays(country)
    supported = calendar.supported_languages
    if "en_GB" in supported:
        return "en_GB"
    # The calendar's own code, so an alias ("HKG") finds en_HK.
    own = f"en_{calendar.country}"
    return own if own in supported else "en_US"


# Belgium's Community days: the library holds 27 September (French) and 15 November
# (German-speaking) only under `school`, which is left out below (holidays 0.111,
# `holidays/countries/belgium.py`: `_populate_subdiv_french_school_holidays` and
# `_populate_subdiv_german_school_holidays`). For 27 September also the decree of 3 July 1991 (read
# 26 Dec 2026):
# https://www.federation-wallonie-bruxelles.be/qui-sommes-nous/la-fw-b-au-sein-de-la-belgique-federale/le-27-septembre
# A reviewed exception: no other country without its source.
_REGIONS_DIFFER_BY_REVIEW = frozenset({"BE"})
# Categories that are no day off anywhere, so they say nothing about regional holidays.
_NOT_HOLIDAYS = frozenset({"school", "unofficial", "workday"})


@cache
def _regions_differ(code: str, years: range) -> bool:
    """Whether any region's holidays differ from the national ones in `years`, in any category
    the library has bar `_NOT_HOLIDAYS`: Austria's state days are not in `public` (#473). Listing
    regions is not enough: Slovakia's are there for school holidays only."""
    if code in _REGIONS_DIFFER_BY_REVIEW:
        return True
    calendar = holidays_lib.country_holidays(code)

    def days(region: str | None, category: str) -> set[date]:
        return set(
            holidays_lib.country_holidays(
                code, subdiv=region, years=years, categories=(category,)
            ).keys()
        )

    for category in calendar.supported_categories:
        if category in _NOT_HOLIDAYS:
            continue
        national = days(None, category)
        if any(days(region, category) != national for region in calendar.subdivisions):
            return True
    return False


def national_holidays(
    country: str,
    year: int,
    month: int,
    *,
    end_year: int | None = None,
    end_month: int | None = None,
    place: str | None = None,
) -> PublicHolidays:
    """National public holidays for an ISO 3166-1 alpha-2 `country` in one month, or in every
    month from `year` and `month` to `end_year` and `end_month` (given together)."""
    first, last = (year, month), (end_year or year, end_month or month)
    later = last > first
    end = {"end_year": last[0], "end_month": last[1]} if later else {}
    code = country.strip().upper()
    release = _release()
    if not _ALPHA2.fullmatch(code):
        return PublicHolidays(
            kind="public_holidays",
            state="not_known",
            place=place or "this place",
            year=year,
            month=month,
            **end,
            missing="No country for this place",
            sources=[SourceLabel(status="unavailable", source=SOURCE)],
        )
    where = place or code
    try:
        if code in _NOT_SHOWN:
            raise NotImplementedError(code)
        calendar = holidays_lib.country_holidays(
            code,
            years=range(first[0], last[0] + 1),
            categories=("public", *EXTRA_CATEGORIES.get(code, ())),
            language=name_language(code),
        )
        has_regions = _regions_differ(code, range(first[0], last[0] + 1))
    except NotImplementedError:
        # The raw code is never shown as the place: "this place", as for a code that is not two
        # letters (#83).
        return PublicHolidays(
            kind="public_holidays",
            state="not_known",
            place=place or "this place",
            country=code,
            year=year,
            month=month,
            **end,
            missing="No holiday list for this country",
            sources=[SourceLabel(status="unavailable", source=SOURCE)],
        )
    except Exception as error:
        # Logged by type only: the message could hold anything. "Unavailable", never "no holidays".
        log.error("holidays_library_failed", country=code, error=type(error).__name__)
        return PublicHolidays(
            kind="public_holidays",
            state="error",
            place=where,
            country=code,
            year=year,
            month=month,
            **end,
            sources=[SourceLabel(status="unavailable", source=SOURCE)],
        )
    found = [
        Holiday(day=day, name=name)
        for day, name in sorted(calendar.items())
        if first <= (day.year, day.month) <= last
    ]
    label = SourceLabel(
        status="cached",
        source=SOURCE,
        source_url=release["page"],
        data_date=date.fromisoformat(release["released"]),
    )
    return PublicHolidays(
        kind="public_holidays",
        state="filled" if found else "empty",
        place=where,
        country=code,
        year=year,
        month=month,
        **end,
        holidays=found,
        has_regions=has_regions,
        sources=[label],
    )
