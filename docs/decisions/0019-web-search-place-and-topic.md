# 0019. Web search queries are built from a checked place and a fixed topic

Status: Accepted (4, 5 and 6 Dec 2026). Supersedes the web-search privacy check of build step 2's PR D (register, 3 Dec 2026: "A: tighten and refuse more"; 4 Dec 2026: "Yes, refuse both") and the privacy line and Task 16 of the [build step 2 plan](../superpowers/plans/2026-11-29-build-step-2.md). Changes how `INTENT-05` is met; [0011](0011-product-integrity-rules.md) and [0017](0017-web-search-label.md) stand.

## Context

Tavily keeps every query under a "perpetual, and irrevocable" licence ([data sources](../references/data-sources.md)), so a query must never carry the traveller's details. Until now the web search sent the traveller's own message, and a word-list check (`trip_details_in`) refused it if it held trip details or a name.

That check failed in two ways:

- **Leaks.** In PR D (#157, merged in #200), Codex found a new phrasing that got past it in four separate rounds: curly apostrophes and accents, a name after a preposition, "compare … with", and a stay given in months. Health and contact details were never looked for at all (#199).
- **Over-refusals.** Each fix refused more clean questions. "Is Lisbon busy at night?" was refused because of "night" (#197).

A list of words to look for can always miss a phrasing. This decision stops sending the traveller's words at all.

## Decision

1. A web-search query is built only from two fixed lists: one place from the place list and one topic from the topic list. The text sent is `"<place name>, <country> <topic words>"` (for example "Lisbon, Portugal getting from the airport to the city centre"), or `"<country> <topic words>"` for a country. Nothing the traveller typed and no free text a model wrote is ever sent. The only code that makes the text is `SearchQuery.text`, and the checked `web_search` and Layover's MCP tool accept only a `SearchQuery`. A `SearchQuery` refuses to be made with a topic that is not on the topic list or a place that is not an entry of the place list, so no code can make one from its own words.
2. The places are in `backend/src/app/data/places.json`, made by `tools/refresh_places.py` from Wikidata's own QLever service (CC0): sovereign countries, each country's first-level regions, and cities, towns and islands with 15,000 or more people that have an English Wikipedia article. The file records its source URL, download date, licence and queries. No place in the United Kingdom is searchable. The 3 Crown Dependencies (Jersey, Guernsey and the Isle of Man) and the 14 British Overseas Territories (for example Gibraltar, Bermuda and the Falkland Islands) are listed as country entries, with their own regions, towns and islands, although Wikidata gives them "country: United Kingdom". For those 17 only, a town or island is kept whatever its population, provided it has an English Wikipedia article.
3. The topics are a fixed list of 21 in `backend/src/app/tools/search_topics.py`, each with the exact words sent. Weather, public holidays, prices, entry rules, visas, vaccinations, medicines and safety are not topics: Layover answers them from its own sourced data or the FCDO (rules 1 and 6 of 0011). A question about them gets "I can't help with that yet".
4. The classifier reads the question and returns the places it names and a topic ID. Code never trusts either: a topic must be on the list and a place must match exactly one list entry, or nothing is searched.
5. A place name that exists in more than one country gets "Which country is {name} in?". A reply of just the country completes it. Two places in one question get "Ask about one place at a time, and Layover will search for it." Both lines go to the owner's copy review.
6. The web search keeps its server-side trip binding (`bind_trip`): no bound trip means no search. The results' `question` field shows the query that was sent, so the traveller sees exactly what was searched.

The owner's answers in prompt windows on 4 Dec 2026:

- First task: "#202 + #199 (Recommended)".
- Where the place comes from: "Checked list of places (Recommended)" (over "No place, topic only" and "Wait for step 3").
- Health questions: "Fixed topic, no detail (Recommended)" (over "Still refuse them").
- How the topic list is made: "I draft ~20, you approve (Recommended)".
- Who picks the place and topic: "The classifier (Recommended)" (over a separate model call, and code-only keywords).
- Where the place list comes from: "Wikidata (Recommended)" (over Natural Earth and GeoNames).
- Medicines topic: "Drop the topic (Recommended)" (over "Keep it + FCDO link"). Bringing a medicine into a country is entry advice, so rule 6 applies.
- Regions: "Add top-level regions (Recommended)".
- The topic list: "Approve as drafted (Recommended)" (21 topics after medicines was dropped).
- Design approval: "Approve, write the plan (Recommended)"; build method: "Subagent-driven (Recommended)".

The owner's answers on 5 Dec 2026, while building:

- The Wikidata download was blocked by the anonymous rate limit. The owner approved a contact User-Agent with their own address for that download only, never stored. This was later superseded: the QLever service needs none.
- After a failed run: "One fix, one more try (Recommended)".
- The sandbox's network proxy seemed to refuse Wikidata: "Report the proxy, wait". The infrastructure maintainer then found the refusals were Layover's own bug, not the proxy (a reused `urllib` request sent its `CONNECT` to port 80; olaheavy-dev/infra#180). It was fixed in the refresh tool.
- Large countries timed out: "Split by population band (Recommended)".
- Endpoint: "QLever, same Wikidata data (Recommended)". The agent's call within that choice: Wikidata's own QLever service, `https://query-next.wikidata.org/sparql`, not `qlever.dev`. `qlever.dev` publishes no terms; Wikidata's service is its own, and its data is CC0. The old endpoint stays until June 2027 ([Wikidata's SPARQL service page](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), read 5 Dec 2026).
- `places.json` is over the 1 MB commit limit: "Exception for places.json (Recommended)". It has a 3 MB limit of its own, for that file only, in `.pre-commit-config.yaml`.
- Famous shared names (Paris, Florence, Rome): "Always ask (current)", **against the agent's recommendation**, "Pick the dominant place (Recommended)". A shared name always asks which country.
- Jersey, Guernsey and the Isle of Man: "Add them as places (Recommended)".
- Keeping the data fresh: "Monthly automatic PR", **against the agent's recommendation**, "Gate check + age warning (Recommended)". It is tracked in #207. No reason was given for either choice against the recommendation.

The owner's answer on 6 Dec 2026, after the whole-branch review found the British Overseas Territories missing (Wikidata gives them "country: United Kingdom", so the UK rule had dropped them):

- British Overseas Territories: "Add them as places (Recommended)". They get the same treatment as the Crown Dependencies. The tool lists every territory Wikidata lists as a "British Overseas Territory" (Q46395), read with a live query on 6 Dec 2026: Anguilla, Akrotiri and Dhekelia, Bermuda, British Antarctic Territory, British Indian Ocean Territory, British Virgin Islands, Cayman Islands, Falkland Islands, Gibraltar, Montserrat, Pitcairn Islands, Saint Helena, Ascension and Tristan da Cunha, South Georgia and the South Sandwich Islands, and Turks and Caicos Islands. None of their airports is a Layover departure.

The agent's calls (each is a line in the [register](README.md#register), with its default) are the 15,000 population floor, the UK rules, the country-name and alias rules, the duplicate rule, the "which country?" follow-up, the two-places reply, the departure guard dropped, the `tap_water` wording, country short names as aliases, and dropping country aliases of 2 letters or fewer unless Wikidata writes them in capitals. The owner's answers of 6 Dec 2026 add the English Wikipedia article rule (#210) and the territories' lifted population floor (#214). The refresh's drop limits (10% of all entries, 50% of a country that had 20 or more, and a country that disappears) are the agent's call.

**What this supersedes.** On 3 Dec 2026 the owner chose "A: tighten and refuse more (Recommended)" for the name check, and on 4 Dec 2026 "Yes, refuse both (Recommended)" for health and contact details. Both were answers to a check that looks for details in the traveller's words. There is no such check now, because the words are never sent. Health and contact details cannot reach Tavily, and a medicines question is not searched.

**How `INTENT-05` is met.** The case said "the query holds the travel question only". It now says the query holds only a place and a topic from Layover's lists. The place is allowed in a query, because it is a list entry and not the traveller's detail. Nothing else is. The case text in `docs/evaluations/cases.md` is updated, and its ID stays.

## Consequences

- A question that is not on the topic list, or about a place that is not on the place list, gets "I can't help with that yet". That includes a question about a region that is not a first-level region on Wikidata (Costa del Sol), a place with fewer than 15,000 people, and any medicines, weather or entry question. Weather questions such as "Is Lisbon rainy in May?" go to Layover's own data (`destination_facts`), not the web search.
- `trip_details_in`, its word lists and `REFUSED_TEXT` are gone. `SearchRefused` keeps `no_trip`; the supervisor answers `which_country` and `two_places` with the two new lines.
- The classifier call returns two more fields (`search_places`, `search_topic`), so its recordings were re-recorded once, with 19 kept Haiku calls (the run's output, reported in Task 4: `make record-agents`, 5 Dec 2026) (39,716 input and 2,635 output tokens), about $0.0053 at the rates in `backend/src/app/llm/prices.py` (checked 29 Nov 2026); a first run that failed on a schema error before the fix is not counted.
- Two more `INTENT-05` cases were recorded on 6 Dec 2026 ("I'm Sarah, is Lisbon rainy in May for 2 of us flying from Manchester?" and "my email is a@b.com, which taxi apps work in Porto?"): 2 Haiku calls (`make record-agents`, the run's two new recordings), 4,213 input and 471 output tokens, about $0.00066 at the same rates.
- The 100-character limit on a place name the classifier returns (`PlaceAsk`) is a validator, not a `max_length`, so the classifier's request schema and its recordings stay the same.
- The MCP `web_search` tool takes `place`, `country` and `topic`, not a free `query`. The topic is an enum of the 21 IDs in the tool's input schema.
- **Remaining risk: a person's name that is also a listed place.** If the classifier misreads "I'm Jordan, …" or "I'm Florence, …" and returns the name as the only place, a query such as "Jordan taxis and ride apps" is sent. It is still list text with no link to the traveller, so the guarantee (list words only) holds, but the traveller's name happened to be one of the words. The classifier prompt forbids people in `search_places`; the evaluations in PR E measure it.
- A territory or Crown Dependency has only the places Wikidata links to it: the Cayman Islands have George Town and Grand Cayman, the Isle of Man only Douglas, and most territories have only their country entry.
- `places.json` is 2.1 MB (2,055,514 bytes after the 6 Dec 2026 refresh that added the English Wikipedia article rule: 213 country entries, 3,334 regions and 33,579 places; before it, 2,511,847 bytes, 3,308 regions and 42,443 places). It is refreshed by hand with `tools/refresh_places.py` until #207's monthly pull request exists.
- The departure guard in the design is dropped: a departure is always a UK airport or UK city group, UK places are not on the list, so the guard could never fire. A test pins that no UK place is listed.
- Anything outside the list that the owner wants searched needs a new topic or a new place source, with the owner's approval.

## Alternatives considered

- **Keep the word-list check and add health and contact words:** every earlier round found another phrasing, and each fix added refusals.
- **A model rewrites the query:** a model's free text could still carry a detail, and the check would have to look for details again.
- **No place, topic only:** nothing could leak, but most questions are about a place, so the search would rarely help.
- **Natural Earth or GeoNames for the places:** Natural Earth is rarely updated; GeoNames is CC BY, and the sandbox may not reach it.

## Sources

- Owner's answers in prompt windows, 4, 5 and 6 Dec 2026 (#202, #199, #197), quoted above.
- [Design](../superpowers/specs/2026-12-04-web-search-place-and-topic-design.md) and [plan](../superpowers/plans/2026-12-04-web-search-place-and-topic.md).
- [Data sources](../references/data-sources.md): the Tavily row and the Wikidata places row.
- [Wikidata's SPARQL query service](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), read 5 Dec 2026.
- Codex rounds 1, 2, 3 and 5 on #200.
