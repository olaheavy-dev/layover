# 0023. UK places are on the web search's place list

Status: Accepted (13 Dec 2026). Amends point 2 of [0019](0019-web-search-place-and-topic.md) (no UK place is searchable), the line in [0020](0020-place-list-rules.md) about alias names, and three register lines of 5 Dec 2026 and one of 6 Dec 2026. It supersedes no record. Amended by [0026](0026-capitals-in-the-place-list.md) (20 Dec 2026): a national capital stays on the list whatever its population, the UK included.

## Context

[0022](0022-trips-within-the-uk.md) (13 Dec 2026) made trips within the UK part of Layover. Its consequences, item 2, said that the web search can't search a UK place, and that changing this "needs its own design, and probably a record that amends 0019 and 0020". "Near me" (#296) also needs UK towns on the list.

Today the rule is the opposite. [0019](0019-web-search-place-and-topic.md) point 2 lists no UK place, because a UK place in a holiday question was usually the traveller's home or departure. The tool keeps UK names in a separate `uk_names` list, only to spot a name that exists in the UK and abroad. Four register lines (5 Dec 2026: UK places never searched; a UK-only name is not searched; the departure guard is dropped; 6 Dec 2026: a non-UK alias equal to a UK name is dropped) rest on that.

The owner answered three questions in prompt windows on 13 Dec 2026, each with no reason given:
- Which UK places: "Same rule as abroad (Recommended)". UK cities, towns and islands with 15,000 or more people and an English Wikipedia article are listed, plus regions, as for every other country.
- Question 1, the departure guard: "Allow it", over the recommended "Refuse it, narrowly".
- Question 2, names in the UK and abroad: "Ask which country (Recommended)".

## Decision

1. **UK places follow the same rule as abroad.** `places.json` gets a country entry "United Kingdom" (Wikidata Q145) with its four first-level regions (England, Scotland, Wales and Northern Ireland, from Wikidata's P150) and its cities, towns and islands of 15,000 or more people with an English Wikipedia article. The file's shape does not change. The top-level `uk_names` key is removed.
2. **A name that exists in the UK and abroad asks which country**, as every shared name does (Plymouth, Stanley, Hamilton, Manchester). A UK-only name is searched (Edinburgh, Wolverhampton).
3. **A UK nation given as the country means the United Kingdom.** "Cardiff, Wales", "Edinburgh, Scotland", "Belfast, Northern Ireland" and "England" or "UK" as a country find the UK entry. Before, they were refused.
4. **The alias rule of 0020 stays**, now checked against the names and aliases of the UK regions and places on the list. It only removes a non-UK place's alias, never a place's own name. Without it, "Edinburgh" would ask "Which country is Edinburgh in?" because of an alias of Edinburgh of the Seven Seas. It treats the UK differently on purpose: Layover's travellers live in the UK.
5. **The departure guard stays dropped (owner: "Allow it").** A departure city the traveller asks about is searched like any other place. The query still holds only one listed place and one topic ([0019](0019-web-search-place-and-topic.md)), and nothing else about the traveller. `INTENT-05` now counts a departure city the question asks about as a pass.
6. **An item Wikidata reaches under both the UK and another country is listed only under that other country** (agent's call while building, wider than the plan's Crown Dependency and Overseas Territory rule, and the same rule `uk_names` had). Saint Helier is listed under Jersey, and Suakin (Sudan) and the islands Ireland and Cyprus, which Wikidata also reaches under the UK, are not listed under the UK. Abroad, an item in two countries is listed under each; this rule differs from that on purpose, because a Crown Dependency's or Overseas Territory's places reach the UK through Wikidata's country statements. 12 items were affected on 13 Dec 2026 ([drift report](../planning/places-refresh-2026-12-13.md)).

## Consequences

- "Edinburgh" and "Cardiff" are now searched. "Manchester" asks which country, because Manchester, New Hampshire, is listed.
- A traveller flying from London can web-search London, so a departure city may reach the search provider's index, with nothing else about the traveller. The `/privacy` page (PR 3, #297) says so.
- The size and counts of the refreshed file are in [the drift report](../planning/places-refresh-2026-12-13.md): the refresh of 13 Dec 2026 has 214 country entries, 3,338 regions and 34,893 places (38,445 entries; 37,420 before), of which 1,022 are UK entries (the country, its 4 regions and 1,017 places). The file is 2,819,699 bytes, so 326,029 bytes (10.4%) are left under the 3 MiB limit. 134 UK places share their own name (compared as the matching compares names: without accents, case or punctuation) with an entry abroad, and now ask which country.
- "UK", "U.K.", "United Kingdom", "Britain" and "Great Britain" given as the place, with no country or with the UK or a UK nation as the country, mean the UK country entry (an explicit India still finds Uttarakhand). "UK" is an alias of India's Uttarakhand in the file, and not of the UK entry, so without this rule "What's on in the UK?" would search Uttarakhand.
- The tests that pinned "no UK place is listed" are replaced by tests that pin the new rule (`tools/test_refresh_places.py`, `backend/tests/tools/test_search_query.py`, `backend/tests/data/test_places.py`).
- The register lines named above get "(amended by 0023)"; they are not rewritten.
- `tools/refresh_country_currencies.py` still adds the UK by hand. That is not changed here (fixed by #307, 14 Dec 2026).

## Alternatives considered

- **No UK places** (today): "Near me" and trips within the UK can't use the list. Rejected by the owner.
- **UK cities only, no towns:** a smaller file, but UK towns are what "Near me" resolves to, and the rule would differ from every other country.
- **Drop the alias rule:** "Edinburgh" would ask which country for every UK traveller.
- **A narrow departure guard** (recommended by the agent; not chosen): refuse a search whose one place is in the UK and has the departure's city name. It would keep a departure city out of the web search. The owner chose "Allow it".
- **A UK-only name asks the country too:** needless friction for a place with one meaning.

## Sources

- The owner's answers, 13 Dec 2026, quoted above.
- [0019](0019-web-search-place-and-topic.md), [0020](0020-place-list-rules.md), [0022](0022-trips-within-the-uk.md).
- Wikidata, [Q145 United Kingdom](https://www.wikidata.org/wiki/Q145), [P150](https://www.wikidata.org/wiki/Property:P150) (CC0, [licensing](https://www.wikidata.org/wiki/Wikidata:Licensing)).
- [Data sources](../references/data-sources.md), the Wikidata places row.
