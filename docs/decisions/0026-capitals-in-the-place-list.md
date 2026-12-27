# 0026. National capitals stay on the place list

Status: Accepted (20 Dec 2026). Amends [0020](0020-place-list-rules.md) (which settlements and islands the place list keeps) and [0023](0023-uk-places-searchable.md) (the UK follows the same rule as abroad). The rest of both stands.

## Context

[0020](0020-place-list-rules.md) and [0023](0023-uk-places-searchable.md) keep a city, town or island only with 15,000 or more people (Wikidata P1082) and an English Wikipedia article. Valletta, the capital of Malta, has 5,197 people on Wikidata (31 Dec 2021, read 20 Dec 2026), so the list dropped it. `/explore/valletta` answered "not found", although Valletta is in the sample comparison trip, and the Explore landing's fourth chip had to be York (#395).

The owner chose in a prompt window on 20 Dec 2026: "Keep capitals (Recommended)". No reason was given.

## Decision

1. **A national capital stays on the list whatever its population.** In `tools/refresh_places.py`, a settlement or island also passes the population floor when Wikidata says it is the "capital of" (P1376) a sovereign state (Q3624078) that has not been dissolved (no P576). The article rule of 0020 and the other filters are unchanged.
   - **Agent's call (21 Dec 2026), narrowing the owner's rule:** the state's own capital statement (P36) for that place must also have no end date (P582) and must not be deprecated. The first refresh with P1376 alone also let in 26 Burundi communes, Memphis and Edo (a wrong or historic "capital of"). With the check, the rule adds exactly the current capitals below the floor.
2. **The Crown Dependencies and Overseas Territories are unchanged.** They already have no population floor ([0020](0020-place-list-rules.md)).
3. **Web search gains the same places.** The list that [0019](0019-web-search-place-and-topic.md) builds its queries from is the same file, so a capital under 15,000 is now a place a traveller can search about. "Near me" lists every place inside its British Isles box (`tools/build_near_me_towns.py`); a capital outside the box changes nothing, and a non-UK row only means "abroad".
4. **The Explore landing's fourth chip is Valletta again**, as the design review draws it.

## Consequences

- `backend/src/app/data/places.json` is refreshed by the tool, with its source and capture date. The pull request lists every place the rule adds.
- Tests: `tools/test_refresh_places.py` (`test_a_capital_under_the_floor_is_kept`, `test_the_population_query_keeps_capitals`, `test_a_non_capital_under_the_floor_is_still_dropped`) and `ExploreLanding.test.tsx`.
- **A capital named as its country is is listed too (#418, 26 Dec 2026).** City of San Marino and Luxembourg City are current capitals whose English labels equal their country's name, so the old rule "a country entry beats a place of the same name" hid them. The owner chose "Use Wikidata's name (Recommended)" on 21 Dec 2026: the capital takes Wikidata's alias "X City", or else "City of X", keeps its old label as an alias, and never takes a made-up name. With neither alias it stays out. The same rule brings in Djibouti City (agent's call, in the register).
- A country is listed once: a region, settlement or island row with a country entry's own Wikidata ID is dropped (Ireland, Q27, which Wikidata labels "Republic of Ireland" and also reaches as an island). The tool's short-name rule also takes "Republic of " off a country label when Wikidata lists the short form as an alias.
- 0020 and 0023 carry an "Amended by 0026" line; their text is not rewritten.

## Alternatives considered

- **Add Valletta by hand:** the tool must never type a place (0019), and the next capital would break the same way.
- **Lower the floor for everyone:** adds thousands of small places to the list and to web search.
- **Leave Valletta out:** a compared place in the sample trip has no Explore page.

## Sources

- Owner's answer in a prompt window, 20 Dec 2026 (#395).
- [Wikidata P1376, capital of](https://www.wikidata.org/wiki/Property:P1376) and [Valletta (Q23800)](https://www.wikidata.org/wiki/Q23800), CC0, read 20 Dec 2026.
