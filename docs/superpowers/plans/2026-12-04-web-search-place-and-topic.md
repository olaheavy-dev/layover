# Web search from a checked place and a fixed topic: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop sending the traveller's words to Tavily. A web-search query is built only from one entry of a fixed place list and one entry of a fixed topic list (#202, #199, #197).

**Architecture:** The classifier's one call also returns the places it read and a topic ID. Tested code (`app.tools.search_query`) turns them into a `SearchQuery` only if each is on its list. The checked `WebSearch` accepts only a `SearchQuery`, so no caller can pass free text. The word-list check (`trip_details_in`) is deleted.

**Tech Stack:** Python 3.14, Pydantic, Microsoft Agent Framework (through the gateway), pytest with recorded cassettes, the Wikidata Query Service (CC0).

**Spec:** `docs/superpowers/specs/2026-12-04-web-search-place-and-topic-design.md`

## Global Constraints

- Nothing the traveller typed, and no free text a model wrote, ever reaches `raw_search`. The query string is made only by `SearchQuery.text`.
- The topic list is exactly the 21 approved topics (spec table, `medicines` dropped). Wording changes need the owner.
- `places.json`: sovereign countries; each country's first-level regions; cities, towns and islands with a population of 15,000 or more; English labels and aliases; no place in the United Kingdom; CC0, with source URL, download date and the SPARQL query recorded in the file.
- A place is sent as `"<name>, <country>"`; a country entry as `"<name>"` alone.
- No new dependency. The Wikidata refresh follows `tools/refresh_uk_airports.py` (stdlib `urllib`, generic User-Agent, `WIKIDATA_USER_AGENT` override).
- Model spend: re-recording the classifier cassettes only, budget `0.50`, with `ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY"` on that one command.
- New traveller copy (for the owner's copy review, listed in the PR):
  - `WHICH_COUNTRY_TEXT = "Which country is {name} in? Tell Layover, and it will search for it."`
  - `ONE_PLACE_TEXT = "Ask about one place at a time, and Layover will search for it."`
- British spelling; `simple-english` for docs and copy; no agent attribution in commits or the PR.

**Deviation from the spec (agent's call, said in the PR):** the spec's "departure guard" (step 3 of "Building the query") is dropped. A departure is always a UK airport or UK city group (`find_departure`), and UK places are not on the list, so the guard could never fire; a test pins that no UK place is on the list instead. The `tap_water` words become "drinking tap water" so the widget never shows the word "safe".

## Review Focus

1. A place name in other letters or spellings ("São Paulo" vs "Sao Paulo", "Kraków", "MALLORCA"): folds and matches. Test in Task 2.
2. A model reply that names a topic ID not on the list, or puts a whole sentence in the place name: no search. Test in Task 2.
3. A short follow-up ("Spain") after "Which country is Valencia in?": the classifier fills the country from history; code checks it again. Recorded test in Task 4.
4. A place whose name is also a country (Luxembourg, Singapore, Monaco): the country wins, with no "which country?". Test in Task 2.
5. An MCP client that sends extra arguments or a free `query`: refused by the schema; still no bound trip means no search. Test in Task 5.

---

### Task 1: The place list from Wikidata

**Files:**
- Create: `tools/refresh_places.py`, `tools/test_refresh_places.py`, `backend/src/app/data/places.json`
- Modify: `docs/references/data-sources.md` (a "Wikidata places" row: CC0, query service URL, date)

**Interfaces:**
- Produces: `places.json` shaped `{"source": {"name", "url", "downloaded", "licence", "query"}, "places": [{"id": "Q597", "name": "Lisbon", "aliases": [...], "country": "Portugal", "kind": "place"}]}`, `kind` in `country | region | place`, sorted by `name` then `country`.

- [ ] **Step 1: Failing tests** in `tools/test_refresh_places.py` (no network; fixed SPARQL JSON payloads):
  - `test_parse_keeps_countries_regions_and_places`: a payload with Portugal (country), Faro District with alias "Algarve" (region), Lisbon (place) gives three entries with those kinds, the alias kept.
  - `test_uk_places_are_dropped`: an entry whose country is `Q145` is not written.
  - `test_duplicate_name_in_one_country_keeps_most_populous`: two "Santiago" in Chile, populations 6,000,000 and 20,000 → one entry, `id` of the larger.
  - `test_same_name_in_two_countries_keeps_both`: Valencia (Spain) and Valencia (Venezuela) → two entries.
  - `test_refuses_a_result_with_no_countries`: `main` exits non-zero and writes nothing.
  - `test_source_block_records_query_and_date`.
- [ ] **Step 2:** Run `uv run --directory backend python -m pytest ../tools/test_refresh_places.py -q` (or the target `make check` uses for `tools/` tests; see `mk/tools-python.mk`). Expected: FAIL, module missing.
- [ ] **Step 3:** Implement `parse_results(payloads: dict[str, dict]) -> list[Row]`, `build_queries() -> dict[str, str]` (three SPARQL queries: sovereign states `wd:Q3624078`; first-level regions `wdt:P150` of each country; human settlements `wdt:P31/wdt:P279* wd:Q486972` and islands `wd:Q23442` with `wdt:P1082 >= 15000`; English `rdfs:label` and `skos:altLabel`; country via `wdt:P17` with its English label), and `main(argv) -> int` writing `DEFAULT_OUTPUT`. Mirror `refresh_uk_airports.py` for fetching, User-Agent and errors.
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5:** Run the refresh for real: `python tools/refresh_places.py`. Check: Lisbon, Valencia ×2, Faro District with "Algarve", Tuscany, Bali, Mallorca or Majorca, Luxembourg (country), no `United Kingdom` country; file under about 2 MB (`ls -l`). If over 3 MB, stop and report the size.
- [ ] **Step 6:** Commit `feat: add the Wikidata place list for web search (#202)`.

### Task 2: Topics, place lookup and `build_query`

**Files:**
- Create: `backend/src/app/tools/search_topics.py`, `backend/src/app/tools/search_query.py`, `backend/tests/tools/test_search_query.py`

**Interfaces:**
- Produces:
  - `search_topics.TOPICS: dict[str, str]`, ID → words, exactly the spec's 21 rows, with `tap_water` = `"drinking tap water"`. `TopicId = Literal[...]` of those IDs.
  - `search_query.Place` (frozen dataclass: `id, name, country, kind`), `places() -> tuple[Place, ...]` (cached load of `places.json`).
  - `search_query.PlaceAsk` (Pydantic, frozen: `name: str`, `country: str | None = None`).
  - `search_query.SearchQuery` (frozen dataclass: `place: Place`, `topic: str`), with `text -> str` (the query sent) and `label -> str` (shown: `"Lisbon, Portugal · getting from the airport to the city centre"`).
  - `search_query.NotSearchable` (frozen Pydantic model, so the MCP tool can return it: `kind: Literal["not_searchable"] = "not_searchable"`, `reason: Literal["no_topic", "no_place", "two_places", "which_country"]`, `name: str | None = None`; `name` is the list entry's name, set only for `which_country`).
  - `build_query(asks: Sequence[PlaceAsk], topic: str | None) -> SearchQuery | NotSearchable`.

- [ ] **Step 1: Failing tests** (a small fixture list patched in for `places()`, plus one test on the real file):
  - `test_listed_place_and_topic_give_the_exact_query`: `[PlaceAsk("Lisbon","Portugal")], "airport_transfer"` → `text == "Lisbon, Portugal getting from the airport to the city centre"`.
  - `test_country_is_sent_by_name_alone`: `[PlaceAsk("Spain")], "plugs"` → `"Spain plug sockets and voltage"`.
  - `test_alias_matches`: "Majorca" → the Mallorca entry; "Algarve" → Faro District.
  - `test_accents_and_case_fold`: "sao paulo", "KRAKOW" match.
  - `test_country_name_wins`: `[PlaceAsk("Luxembourg")]` → the country entry, not `which_country`.
  - `test_shared_name_without_country_asks_which`: `[PlaceAsk("Valencia")]` → `NotSearchable(reason="which_country", name="Valencia")`.
  - `test_shared_name_with_country_matches`: `[PlaceAsk("Valencia","Spain")]` → Spain's.
  - `test_unknown_topic_is_not_searched`: `"weather"`, `"medicines"`, `None` → `no_topic`.
  - `test_unknown_or_sentence_place_is_not_searched`: `"Sarah"`, `"my wife Sarah in Lisbon"` → `no_place`.
  - `test_no_place_or_two_places`: `[]` → `no_place`; two asks → `two_places`.
  - `test_every_query_holds_only_list_words` (real file, every topic × 200 places sampled with a fixed seed): `text` equals the place part plus the topic words, nothing else.
  - `test_no_uk_place_is_listed` (real file): no entry has country "United Kingdom"; "Manchester", "Edinburgh" → `no_place`.
- [ ] **Step 2:** `uv --directory backend run pytest tests/tools/test_search_query.py -q`. Expected: FAIL, imports missing.
- [ ] **Step 3:** Implement. Fold with NFKD plus the `_FOLD` table moved from `query_check.py`, lower-case, collapse spaces. Index name and aliases → entries. Order of rules: topic, then count of asks, then match (country given → match name and country; else a country entry by that name wins; else one entry; else `which_country` if several, `no_place` if none).
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5:** Commit `feat: build web-search queries from listed places and topics (#202)`.

### Task 3: The checked search takes a `SearchQuery`; the word list goes

**Files:**
- Modify: `backend/src/app/tools/query_check.py` (delete `trip_details_in`, `Detail`, `ORDER`, the word lists, `_names_given`, the airport phrases; keep `bind_trip`, `bound_trip`, `WebSearch`, `SearchRefused`; update the module docstring), `backend/src/app/tools/web_search.py` (`raw_search(query: SearchQuery, ...)`; `WebResults.question = query.label`; docstring), `backend/pyproject.toml` (the import contract's comment only, if it names the check)
- Modify: `backend/tests/tools/test_query_check.py` (keep the bound-trip tests, retarget them to `SearchQuery`; delete the word-list tests), `backend/tests/tools/test_web_search.py`

**Interfaces:**
- Consumes: `SearchQuery` (Task 2).
- Produces: `SearchRefused(reason: Literal["no_trip"])` (no `details`); `WebSearch.__call__(self, query: SearchQuery) -> WebResults | SearchRefused`; `RawSearch = Callable[[SearchQuery], Awaitable[WebResults]]`.

- [ ] **Step 1: Failing tests:**
  - `test_web_search_sends_only_the_built_query`: a fake raw search records its argument; with a bound, stored trip whose messages hold "I'm Sarah, flying from Manchester, my email is a@b.com", calling with `SearchQuery(Lisbon, "taxis")` sends exactly that query; `"Sarah"`, `"Manchester"`, `"a@b.com"` appear in no request body (check with an `httpx.MockTransport` on `raw_search`).
  - `test_web_results_question_is_the_label`.
  - Existing: `test_unknown_trip_id_refuses_search`, `test_check_runs_inside_the_tool` retargeted (renamed `test_a_bound_trip_is_searched_with_the_query_given` after the final review).
  - `test_web_search_rejects_a_string` (type check at runtime: passing `"Lisbon"` raises `TypeError` before any call).
- [ ] **Step 2:** Run `tests/tools`. Expected: FAIL.
- [ ] **Step 3:** Implement. `WebSearch.__call__` checks `isinstance(query, SearchQuery)` first, then the bound trip as today, then `self.raw(query)`. Update callers' types only (`main.py`, `mcp/server.py`, `supervisor.py`) to keep mypy green; behaviour changes come in Tasks 4 and 5.
- [ ] **Step 4:** `make check-fast` passes.
- [ ] **Step 5:** Commit `refactor: the checked web search takes only a built query (#202, #199)`.

### Task 4: The classifier reads the place and topic; the search step uses them

**Files:**
- Modify: `backend/src/app/agents/classifier.py`, `backend/src/app/prompts/classifier.md`, `backend/src/app/agents/supervisor.py`, `backend/tests/agents/test_classifier.py`, `backend/tests/agents/test_supervisor.py`, `backend/tests/agents/conftest.py`, `backend/tests/agents/cassettes/` (re-recorded)

**Interfaces:**
- Consumes: `PlaceAsk`, `build_query`, `NotSearchable` (Task 2); `WebSearch` (Task 3).
- Produces:
  - `ClassifierReply` gains `search_places: list[PlaceAsk] = []` and `search_topic: str | None = None`.
  - `Classified` (frozen dataclass: `result: IntentResult`, `places: tuple[PlaceAsk, ...]`, `topic: str | None`); `classify(...) -> Classified`. Fields are kept only when `result.intent == "unsupported_travel"`; otherwise empty.
  - `Routed` gains `places: tuple[PlaceAsk, ...] = ()`, `topic: str | None = None`.
  - Supervisor texts: `WHICH_COUNTRY_TEXT`, `ONE_PLACE_TEXT` (Global Constraints); `REFUSED_TEXT` deleted.

- [ ] **Step 1: Failing tests (no model):**
  - `test_fields_dropped_for_other_intents` (`to_result`-level): a `plan_trip` reply with places gives `Classified.places == ()`.
  - Supervisor, with a fake classify and a `Searches` fake that records its argument:
    - `test_search_never_receives_the_travellers_text`: text "I'm Sarah, which taxi apps work in Porto?" with places `[Porto, Portugal]`, topic `taxis` → the search got `SearchQuery` with `text == "Porto, Portugal taxis and ride apps"`.
    - `test_which_country_reply`: Valencia with no country → reply text `WHICH_COUNTRY_TEXT.format(name="Valencia")`, no search.
    - `test_two_places_reply` → `ONE_PLACE_TEXT`, no search.
    - `test_no_topic_reply` and `test_medicines_question_is_not_searched` (topic `"medicines"`) → `CANT_HELP_TEXT`, no search.
    - Existing filled, empty, error and no-trip cases retargeted.
- [ ] **Step 2: Failing recorded tests** in `test_classifier.py` (`@pytest.mark.vcr`, `@pytest.mark.block_network`):
  - `INTENT-05`-tagged docstrings. "Which taxi apps work in Porto?" → `unsupported_travel`, places `[Porto, Portugal]`, topic `taxis`.
  - "I'm diabetic, can I bring insulin to Spain?" → topic not a listed ID (code gives `no_topic`).
  - "Do I need a plug adapter in Valencia?" → place Valencia with no country; then, with that turn and Layover's `WHICH_COUNTRY_TEXT` in history, "Spain" → Valencia, Spain, topic `plugs`.
  - "Is Lisbon rainy in May?" → `destination_facts` (closes #197's example).
- [ ] **Step 3:** Run; expected FAIL (missing fields, missing cassettes).
- [ ] **Step 4:** Implement. The prompt lists every topic ID with its words, says to fill `search_places` and `search_topic` only for `unsupported_travel`, to copy place names as written (no people, no dates, no numbers), to give the country when the traveller or recent turns say it, and to list every place named. `_search` calls `build_query(routed.places, routed.topic)`; `NotSearchable` maps: `which_country` → `WHICH_COUNTRY_TEXT`, `two_places` → `ONE_PLACE_TEXT`, else `CANT_HELP_TEXT`; a `SearchQuery` goes to `self._team.search` inside `bind_trip` as today.
- [ ] **Step 5:** Record: `ANTHROPIC_API_KEY="$SHARED_ANTHROPIC_API_KEY" make record-agents budget=0.50 mode=rewrite`. Check the new cassettes hold no key (`make check` runs gitleaks and the recording secret check). Note the call count and cost from `make llm-report` for the PR.
- [ ] **Step 6:** `make check-fast` passes.
- [ ] **Step 7:** Commit `feat: the classifier picks the search place and topic (#202)`.

### Task 5: The MCP tool takes place, country and topic

**Files:**
- Modify: `backend/src/app/mcp/server.py`, `backend/src/app/main.py` (the lambda), `backend/tests/mcp/test_server.py`

**Interfaces:**
- Consumes: `build_query`, `PlaceAsk`, `NotSearchable`, `WebSearch`.
- Produces: MCP tool `web_search(place: str, topic: str, country: str | None = None) -> WebResults | SearchRefused | NotSearchable`.

- [ ] **Step 1: Failing tests:**
  - `test_mcp_web_search_schema_has_no_free_query`: the listed tool's input schema has exactly `place`, `topic`, `country`.
  - `test_mcp_search_builds_from_lists`: bound trip, `("Lisbon", "taxis", "Portugal")` → the fake search got `"Lisbon, Portugal taxis and ride apps"`.
  - `test_mcp_unknown_topic_not_searched`.
  - Existing: `test_mcp_search_refuses_without_bound_trip` kept.
- [ ] **Step 2:** Run; FAIL.
- [ ] **Step 3:** Implement; tool docstring says what each argument is and that only listed places and topics are searched.
- [ ] **Step 4:** `make check-fast` passes. Commit `feat: the MCP web search takes a place and a topic (#202)`.

### Task 6: Decisions, docs and handover

**Files:**
- Create: `docs/decisions/0019-web-search-place-and-topic.md`
- Modify: `docs/decisions/README.md` (index row and register lines: 15,000 threshold; UK places left out; country name wins; follow-up completes "which country?"; two places not searched; departure guard dropped and why; `tap_water` wording), `docs/design/information-architecture.md` (the `unsupported_travel` section, point 4, and the two new lines), `docs/superpowers/plans/2026-11-29-build-step-2.md` (privacy line and Task 16 note: superseded by 0019), `.claude/rules/product-integrity.md` (rule 2's test list names `test_query_check.py`/`test_web_search.py`: check it still holds), `docs/planning/backlog.md` (remove #202, #199, #197), `docs/planning/status.md`

- [ ] **Step 1:** Write 0019 under the house record format: context (four Codex rounds, #197, #199, Tavily's licence), the decision, the owner's eight answers of 4 Dec 2026 quoted, what it supersedes (3 Dec "A: tighten and refuse more"; 4 Dec #199 "Yes, refuse both"), how `INTENT-05` is now met, and consequences (questions off the topic list or about regions not on Wikidata's first level get "I can't help with that yet").
- [ ] **Step 2:** Pre-flight: `grep -rn "trip_details_in\|REFUSED_TEXT\|word-list\|trip details" backend docs .claude frontend/src` and fix every stale mention.
- [ ] **Step 3:** `make check` passes (one heavy check at a time in the sandbox).
- [ ] **Step 4:** Commit `docs: decision 0019 and handover for the place-and-topic web search (#202, #199, #197)`.

## Criteria to tests

| Criterion | Test |
|---|---|
| Traveller's words never reach Tavily | `test_web_search_sends_only_the_built_query`, `test_search_never_receives_the_travellers_text`, `test_every_query_holds_only_list_words` |
| Health and contact details never sent (#199) | `test_web_search_sends_only_the_built_query` (email), `test_medicines_question_is_not_searched`, recorded insulin case |
| Months and numbers no longer refuse (#197) | recorded "Is Lisbon rainy in May?" → `destination_facts`; `test_listed_place_and_topic_give_the_exact_query` |
| Only listed places and topics | `test_unknown_topic_is_not_searched`, `test_unknown_or_sentence_place_is_not_searched`, `test_no_uk_place_is_listed` |
| Shared names and follow-ups | `test_shared_name_without_country_asks_which`, `test_which_country_reply`, recorded Valencia follow-up |
| Country-name places | `test_country_name_wins` |
| MCP takes no free text | `test_mcp_web_search_schema_has_no_free_query` |
| Place data sourced and dated | `test_source_block_records_query_and_date` |
