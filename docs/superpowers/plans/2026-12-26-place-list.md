# Place List Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The right place comes first when several share a name, four missing or wrong places are put right, and more places get their own travel guide (#467, #418, #490, #491, #487).

**Architecture:** Two independent pull requests. PR 1 changes `tools/refresh_places.py`, runs one full refresh and changes the order in `place_match.py`. PR 2 adds a reviewed table of guide items that the guide lookup reads when a place's own item has no guide.

**Tech Stack:** Python 3 tools (standard library only) and the FastAPI backend, with pytest. No new dependency.

**Spec:** the five issues, and the register lines of 21 Dec 2026 (#418) and 26 Dec 2026 (this job).

## What was measured (26 Dec 2026, Wikidata's query service and GOV.UK)

| Question | Finding |
|---|---|
| How many names are shared? | 741 names belong to two or more places on the list; 1,989 when aliases count. They cover 4,035 places |
| Does every one have a figure? | Population is missing for 75 of the 4,035. The number of linked Wikipedia and sister-site pages ("sitelinks") is missing for none |
| Do the two orders agree? | They put a different place first for 248 of the 741 names. Some differences are between a town and its own region |
| Which reads better? | Population puts Palermo (Colombia) before Palermo (Italy), Pisa (Greece) before Pisa (Italy), Toledo (United States) before Toledo (Spain) and Syracuse (United States) before Syracuse (Italy). Sitelinks put the Italian and Spanish ones first. Both put Barcelona (Spain) first |
| Where do sitelinks read worse? | Mérida: Venezuela, then Spain, then Mexico. Nothing is hidden by either order |
| Does it fit? | `places.json` is 2.86 MB and its limit is 3 MB, so the figures go in a small file of their own (about 50 KB for the 4,035 places) |
| #491: is there a GOV.UK page for each island? | No. One page covers all three: `cook-islands-tokelau-and-niue`. The issue is wrong on this |
| #491: what would their towns bring? | The Cook Islands have a "Nassau" and a "North Island", so "Nassau" (Bahamas) would start to need a question |
| #487: how many places are affected? | 57 places have no guide on their own item but one with the same title on the area Wikidata puts them in or makes them the capital of (Sicily, Palawan, Bohol, Kristiansand, Tromsø, Ålesund). Tulum is one more, found by hand |
| #490: what is wrong? | Wikidata's only country statement for Yakassé-Feyassé is "Paris" |

## Decisions the owner makes

1. **The order (#467):** sitelinks (recommended) or population, which the register names today.
2. **Cook Islands, Niue and Tokelau (#491):** listed for questions only (recommended), or with their towns as trip places too.
3. **Yakassé-Feyassé (#490):** moved to Côte d'Ivoire as a recorded data error, like the four of #287 (recommended).

The tasks below follow the recommendations and change if the owner chooses otherwise.

## Global Constraints

- Decision 0011: no invented fact. A figure that orders places comes from Wikidata with its date, and is never shown to a traveller.
- The tool never types a place, a name or a position. Hand-kept inputs are tables of IDs with a reason, a source and a date.
- One full refresh, with its report in `docs/planning/places-refresh-<date>.md`. The owner approves the report before the merge.
- No model call and no new wording for travellers.
- A saved trip opens as before, whatever changes on the list.

## Review Focus

1. A place with no figure is still offered, after those that have one, in today's order.
2. One place listed under two countries is still two choices.
3. A trip saved for Yakassé-Feyassé under France opens and shows its own country.
4. "San Marino" and "Luxembourg" typed alone still mean the country.
5. A namesake in another country never gets the guide of the more famous place.

---

### PR 1: the list and its order (#467, #418, #490, #491)

**Files:**
- Modify: `tools/refresh_places.py`, `tools/data/disputed-places.json`, `tools/test_refresh_places.py`
- Create: `backend/src/app/data/place_links.json`, `docs/planning/places-refresh-<date>.md`
- Modify: `backend/src/app/data/places.json` (made by the tool), `backend/src/app/data/fcdo_pages.json`, `backend/src/app/tools/place_match.py`
- Test: `backend/tests/tools/test_place_match.py`, `backend/tests/sources/test_fcdo.py`, `backend/tests/data/test_disputed_places.py`

**Data contract:** `place_links.json` is `{"about": str, "source": {"name", "url", "licence", "downloaded"}, "links": {"Q1492": 246}}`, holding only places that share a name or an alias with another place. `downloaded` equals the date in `places.json`; a test checks it.

**Interfaces:** `place_match._links() -> dict[str, int]`. `match` sorts `SeveralPlaces` by `(-links, country, name, id)`, with a place that has no figure after all that have one.

- [ ] **Step 1: failing tests for the order.** "Barcelona" gives Spain, Venezuela, Philippines. "Toledo" starts with Spain. With a figure removed, that place comes last and is still offered.
- [ ] **Step 2: failing tests for the tool.** A capital whose label equals its country's name takes Wikidata's alias "X City", or else "City of X"; with neither alias it stays out, as today. Q1842 becomes "Luxembourg City" and Q1848 "City of San Marino".
- [ ] **Step 3: failing tests for the data.** "San Marino" and "Luxembourg" still match the country. `/explore/san-marino` lists its capital. Yakassé-Feyassé is under Côte d'Ivoire, and a trip saved under France opens. Each of Cook Islands, Niue and Tokelau matches a country entry whose advice page is `cook-islands-tokelau-and-niue`.
- [ ] **Step 4: implement.** Q26988, Q34020 and Q36823 join `ADVICE_COUNTRIES`. A new list keeps their regions, towns and islands out. Yakassé-Feyassé gets an `error` row in the disputed table and loses its row in `fcdo_pages.json`. Every other table keyed by country (currency, country code, time zone, holidays) is checked for the three, and a missing value reads as unavailable, never as a guess.
- [ ] **Step 5: refresh** (about 17 minutes last time), then write the report: totals, every place added, dropped, renamed or moved, and every new shared name.
- [ ] **Step 6:** all tests, the fresh review, then the owner's approval of the report.

### PR 2: guides on another item (#487)

**Files:**
- Create: `backend/src/app/data/guide_items.json`, `tools/refresh_guide_items.py`, `tools/test_refresh_guide_items.py`
- Modify: `backend/src/app/guides/fetch.py`
- Test: `backend/tests/guides/test_fetch.py` (or the file that covers `fetch_guide`)

**Data contract:** `{"about": str, "source": {...}, "places": [{"place": "Q42328401", "guide": "Q26087", "title": "Tromsø", "link": "capital of", "read": "2026-12-26"}]}`.

- [ ] **Step 1: failing tests.** Tromsø, Ålesund, Tulum and Sicily read the guide of the item in the table. A place not in the table and with no guide still has none. A namesake elsewhere still has none. A place with a guide of its own never reads the table.
- [ ] **Step 2: the tool** finds candidates: the area is one Wikidata says the place is in (P131) or is the capital of (P36, P1376), and the guide's title equals the place's name. A title with a qualifier such as "(department)" is about the wider area and is left out.
- [ ] **Step 3: review each row** by reading the guide's first lines. Tulum's row is added by hand, with the reason.
- [ ] **Step 4:** `fetch_guide` uses the table's item only when the place's own item has no guide. The check that the page names the item it was found by stays.

## Not in this job

- The monthly automatic refresh (#207).
- Correcting Wikidata itself.
