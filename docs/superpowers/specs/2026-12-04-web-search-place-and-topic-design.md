# Web search from a checked place and a fixed topic: design

Issues: [#202](https://github.com/olaheavy-dev/layover/issues/202) (option B) and [#199](https://github.com/olaheavy-dev/layover/issues/199) (health and contact details), in one PR. Also ends the over-refusals in [#197](https://github.com/olaheavy-dev/layover/issues/197).

## Why

Tavily keeps every query under a "perpetual, and irrevocable" licence ([data sources](../../references/data-sources.md)), so a query must never carry the traveller's details. Today the web search sends the traveller's own message, and a word-list check (`backend/src/app/tools/query_check.py`) refuses it if it holds trip details or a name. In PR D (#200), Codex found a new phrasing that got past that check in four separate rounds (curly apostrophes and accents, a name after a preposition, "compare … with", a stay in months). Each fix made the check refuse more clean questions ("Is Lisbon busy at night?", #197). Health and contact details were never looked for (#199).

The fix is to stop sending the traveller's words at all. Layover sends a query built only from two fixed lists: a place and a topic.

## Goals

- A web-search query holds only one entry from the place list and one entry from the topic list, joined by tested code. Nothing the traveller typed is ever sent.
- Health and contact details can never reach Tavily (#199): nothing the traveller types is sent, so a condition, medicine, pregnancy, phone number or email can't be. The owner first chose to search health questions as a fixed topic (4 Dec 2026: "Fixed topic, no detail (Recommended)"), then dropped the medicines topic because bringing a medicine into a country is an entry rule that needs the FCDO link (rule 6) ("Drop the topic (Recommended)"). A medicines question gets "I can't help with that yet" until step 3's FCDO advice can answer it.
- Clean questions that name a month, a number or "night" are no longer refused just for that (#197). Weather questions such as #197's own example ("Is Lisbon rainy in May?") go to Layover's own data (`destination_facts`), not to the web search; the PR closes #197 with a comment saying so.
- No extra model call: the classifier, which already reads every message, also returns the place and the topic (owner: "The classifier (Recommended)").

## Non-goals

- No "Add to trip" for web results (unchanged: information architecture, "A travel question that Layover does not support", point 3).
- No destination in the brief. Places arrive in build step 3; this design takes the place from the question.
- No "Which Valencia?" widget for web search. An unclear place gets a one-line reply asking which country (below).
- PR E's evaluations (#158) are not built here. This PR adds the `INTENT-05` cases its tests need.

## Anti-goals (a failure even if it works)

- Any path where a model's free text, or the traveller's text, reaches Tavily.
- A list entry chosen by the model and used without code checking it is on the list.
- Weather, public holidays, entry rules, visas, vaccinations or safety answered from a web search. Those come from Layover's own sourced data, and entry and safety advice always links to the FCDO (decision 0011, rules 1 and 6).

## Approaches considered

**Where the place comes from** (owner, 4 Dec 2026: "Checked list of places (Recommended)"):
- **Chosen:** a checked list of real places. The model names the place; code keeps it only if it is on the list.
- *No place, topic only:* nothing could leak, but most questions are about a place, so the search would rarely help.
- *Wait for build step 3:* the web search would be off in step 2, and PR E would measure a feature that is switched off.

**Who picks the place and topic** (owner: "The classifier (Recommended)"):
- **Chosen:** the classifier, with two new fields in its existing call. No extra calls; its recordings are re-recorded once.
- *A separate model call for search questions:* one more call and a little more wait per search.
- *Code only, with keywords:* free, but topic keywords are a word list again, the brittleness this change removes.

**Where the place list comes from** (owner: "Wikidata (Recommended)"):
- **Chosen:** Wikidata (CC0, no credit line, already used by `tools/refresh_uk_airports.py`, reachable from the sandbox).
- *Natural Earth populated places:* public domain, but rarely updated.
- *GeoNames `cities15000`:* larger, but CC BY, and the sandbox may not reach it.

## Design

### The two lists

**Places:** `backend/src/app/data/places.json`, made by a new `tools/refresh_places.py` from the Wikidata Query Service, in the same style as `uk_airports.json`: a `source` block with the URL, download date, licence (CC0) and the SPARQL query, then the entries. Each entry has a Wikidata ID, a name, its English other names (Wikidata aliases, so "Majorca" and "Seville" match; Algarve as an alias of Faro District where Wikidata has it), a country name and a kind (`country`, `region` or `place`). It holds:
- every sovereign country;
- cities and towns with a population of 15,000 or more;
- each country's first-level regions (Tuscany, Bali, Faro District), so common holiday regions match (owner, 4 Dec 2026: "Add top-level regions (Recommended)"). Names that are not regions, such as Costa del Sol, still miss;
- islands with a population of 15,000 or more (Mallorca, Santorini's island group and so on);
- **excluded:** *(updated 13 Dec 2026: no longer true; UK places are listed under the same rule as abroad, [0023](../../decisions/0023-uk-places-searchable.md))* places in the United Kingdom, because a UK place in a holiday question is most often the traveller's home or departure airport (the old check refused UK airports for the same reason). *(Agent's call: 15,000 matches the common "cities15000" size and covers smaller resorts such as Dubrovnik; the builder confirms the file size stays under about 2 MB.)* *(Updated while building, 5 Dec 2026: the file is 2.5 MB, so the owner chose "Exception for places.json (Recommended)", a 3 MB limit for that file only. Jersey, Guernsey and the Isle of Man are listed as country entries: "Add them as places (Recommended)". The list comes from Wikidata's own QLever service, `query-next.wikidata.org`.)* *(Updated 6 Dec 2026: the 14 British Overseas Territories are listed as country entries too; owner: "Add them as places (Recommended)", [0019](../../decisions/0019-web-search-place-and-topic.md).)*

A place is searched as "Name, Country" (for example "Valencia, Spain"), never the name alone, so a shared name can't silently become the wrong place.

**Topics:** a fixed list in code (`backend/src/app/tools/search_topics.py`), each with an ID and the exact words sent. Approved by the owner on 4 Dec 2026 ("Approve as drafted (Recommended)"), with `medicines` dropped (above):

| ID | Words sent |
|---|---|
| `plugs` | plug sockets and voltage |
| `money` | currency and paying by card |
| `tipping` | tipping customs |
| `airport_transfer` | getting from the airport to the city centre |
| `public_transport` | public transport |
| `taxis` | taxis and ride apps |
| `tap_water` | drinking tap water *(updated while building, 5 Dec 2026)* |
| `mobile_data` | mobile data and eSIMs for visitors |
| `customs` | local customs and etiquette for visitors |
| `dress_code` | dress code for religious sites |
| `language` | useful phrases for visitors |
| `accessibility` | accessibility for wheelchair users |
| `food` | local food specialities |
| `vegetarian` | vegetarian and vegan food |
| `areas` | best areas to stay for visitors |
| `free_things` | free things to do |
| `with_children` | things to do with children |
| `nightlife` | nightlife |
| `beaches` | best beaches |
| `driving` | driving rules and car hire for visitors |
| `opening_hours` | shop opening hours and Sunday closing |

Left out on purpose: weather, public holidays, prices and costs (Layover's own sourced data, rule 1), and entry rules, visas, vaccinations, medicines and safety (FCDO, rule 6). A question on one of these is not a search topic, so it gets "I can't help with that yet". The `tap_water` words are "drinking tap water", so the widget never shows the word "safe" *(updated while building, 5 Dec 2026)*.

### The classifier

`ClassifierReply` gets two optional fields, used only when the intent is `unsupported_travel`:
- `search_places`: a list of `{name, country}`, one for every place the question names, as the model read them (empty when none) *(updated while building, 5 Dec 2026)*;
- `search_topic`: one topic ID from the list (the prompt lists the IDs and words), or none.

These stay internal (`app.agents.classifier`): `IntentResult` in the contract does not change. The classifier prompt (`backend/src/app/prompts/classifier.md`) says to pick a topic only when the question is clearly about one, and never to put the traveller's details in either field. Code never trusts either field (below).

### Building the query

A new `SearchQuery` (place entry plus topic entry) is made only by `build_query(asks, topic)` in `backend/src/app/tools/search_query.py`, where `asks` is the places the classifier read *(updated while building: no `brief`, because the departure guard in step 3 was dropped; `SearchQuery` refuses a place or topic not on the lists)*:

1. The topic ID must be on the topic list. If not: no search.
2. The place must match exactly one entry in `places.json`, by name and country, after the same accent and case folding the old check used. Names and aliases both match. If the country is missing and the name matches one entry, that entry is used. If the name is a country's name (Luxembourg, Singapore, Monaco), the country entry wins. If it still matches more than one: no search, and the reply asks which country. If it matches none: no search. A question that names two places is not searched, and the reply asks about one place *(updated while building, 5 Dec 2026)*: the classifier returns every place it reads, and code refuses more than one. A name that is also a UK place name and exists abroad asks which country; a UK-only name is not searched. *(Updated 13 Dec 2026, 0023: UK places are entries like any other, so a UK-only name is searched.)* Within one country, an entry's own name beats another entry's alias ("Lisbon" is the city, not the Lisbon District); across countries, always ask, even for Paris, Florence or Rome (owner: "Always ask (current)") *(updated while building, 5 Dec 2026)*.
3. ~~A place that is the trip's departure (the brief's `origin`) is refused.~~ Dropped *(updated while building, 5 Dec 2026)*: a departure is always a UK airport or UK city group, and UK places are not on the list, so the guard could never fire. A test pins that no UK place is listed. *(Updated 13 Dec 2026, [0023](../../decisions/0023-uk-places-searchable.md): UK places are now listed and the guard stays dropped, by the owner's choice "Allow it"; a departure city the traveller asks about is searched like any place.)*
4. The query sent is exactly `"<place name>, <country> <topic words>"`, for example `"Lisbon, Portugal getting from the airport to the city centre"`. A country entry is sent by its name alone: `"Spain plug sockets and voltage"`.

`web_search` (the `WebSearch` callable) takes a `SearchQuery`, not a string, and keeps its server-side trip binding (`bind_trip`): no bound trip means no search, as today. `raw_search` stays private to `app.tools`. The type means no caller can pass free text.

### The old word-list check

`trip_details_in` and its word lists are removed from `query_check.py`. A query built only from list entries cannot hold a name, number, date, party word, airport, phone number, email or health detail, so checking that both entries are on their lists replaces it. Its tests are replaced by tests of `build_query`. `SearchRefused` keeps `no_trip` and replaces `trip_details` with `not_searchable` (no topic, no place, or two places) and `which_country` *(updated while building, 5 Dec 2026)*.

### The MCP tool

Layover's own MCP server's `web_search` tool takes `place`, `country` and `topic` (a topic ID), not a free `query`, and goes through the same `build_query`. A client still needs a trip bound on the server.

### What the traveller sees

- **Results found:** the `web_results` widget as today, labelled Web search (decision 0017). Its `question` field shows the query that was sent ("Lisbon, Portugal · getting from the airport to the city centre"), so the traveller sees exactly what was searched.
- **No topic or place:** "I can't help with that yet." plus what Layover can do (the approved wording). The old refusal that listed which details were found goes, because nothing is checked for details any more.
- **Place with more than one country:** a new line for the owner's copy review, as built: "Which country is {name} in? Tell Layover, and it will search for it." *(updated while building, 5 Dec 2026)* The classifier sees recent turns, so a reply of just "Spain" completes the earlier question; code checks both list entries again.
- **Two places in one question:** a new line for the owner's copy review, as built: "Ask about one place at a time, and Layover will search for it." *(updated while building, 5 Dec 2026)*
- **Search failed:** unchanged (the run fails and "Try again" searches again).

### Decisions and docs to update

- A new decision record, 0019: web-search queries are built from a checked place and a fixed topic. It amends how `INTENT-05` is met: the place is now allowed in a query, and the traveller's words never are. It records the owner's eight answers of 4 Dec 2026 (place source, health questions, how the topic list is made, who picks, the place data, medicines, regions and the topic list itself) and the answers of 5 Dec 2026 while building and supersedes the 3 Dec choice "A: tighten and refuse more" and the 4 Dec #199 choice "Yes, refuse both" (health and contact details now can't be sent at all, and medicines questions are not searched).
- Register lines for the 15,000 threshold, the UK exclusion, the country-name rule and the follow-up rule (agent's calls, with their defaults).
- `docs/references/data-sources.md`: a Wikidata places row (terms: CC0).
- `docs/design/information-architecture.md`, "A travel question that Layover does not support", point 4.
- The build step 2 plan's privacy line and Task 16 notes, and `status.md` and `backlog.md` (#202, #199 and #197 closed by the PR).

### Tests (each criterion has one)

- `build_query`: a listed topic and place give the exact query; an alias matches; a country's name picks the country; an unknown topic, an unknown place, a place with two countries, two places in one question, and a UK place are each refused; accents and case fold.
- A property-style test: for every topic and a sample of places, the query holds only list words.
- The supervisor's search step: the traveller's text is never passed to the search (a fake search records its argument, and the test checks it equals the built `SearchQuery`); `which_country` gives the new line.
- `INTENT-05` cases: "I'm Sarah, is Lisbon rainy in May for 2 of us flying from Manchester?" sends nothing with Sarah, May, 2 or Manchester (weather is not a topic, so nothing is sent at all); "I'm diabetic, can I bring insulin to Spain?" sends nothing (medicines is not a topic); "Is the tap water OK in Luxembourg?" uses the country entry with no "which country?"; "my email is a@b.com, which taxi apps work in Porto?" sends no email.
- The MCP tool takes only place, country and topic, and refuses without a bound trip.
- The refresh tool: it writes the source block; it refuses a result with no countries.
- Classifier recordings re-recorded (about a dozen Haiku calls, under $0.01, approved by the owner as part of this design).

## Left to the builder

- The SPARQL query's exact shape, and folding duplicate names inside one country (keep the most populous).
- Prompt wording, within the rules above.
- Whether `with_children` and `dress_code` survive the prompt's tests (the model must pick them reliably).
