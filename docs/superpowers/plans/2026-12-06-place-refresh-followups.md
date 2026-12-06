# Place refresh follow-ups: implementation plan

> **For agentic workers:** a small batch. Build it test-first, one commit per issue, then `make check`, a fresh review, and one PR that closes all five.

**Goal:** Clear the follow-ups from #216 (decision 0019) that touch the place list and its tests. This is the owner's rule of 6 Dec 2026: "Clear right after each merge (Recommended)".

**Issues:** #208, #209, #210, #211 and #214. Left out: #212 (the Tavily recording, which must be a PR of its own) and #213 (goes with PR E).

**Files:** `tools/refresh_places.py`, `tools/test_refresh_places.py`, `backend/src/app/data/places.json` (refreshed once, at the end), `backend/tests/tools/test_search_query.py`, `docs/decisions/README.md` (register), `docs/decisions/0019-web-search-place-and-topic.md` (counts), `docs/references/data-sources.md`, `docs/planning/backlog.md` and `docs/planning/status.md`.

## Owner answers (6 Dec 2026, prompt window)

- #210: "Need an English Wikipedia article (Recommended)". A town or island (kind `place`) is kept only if it has an English Wikipedia article. Countries and regions always stay.
- #214: "No population floor there (Recommended)". For the Crown Dependencies and British Overseas Territories only, keep any settlement or island with an English Wikipedia article, whatever its population.

## Tasks

1. **#209, retries.** `_fetch_one` retries `http.client.RemoteDisconnected` and `http.client.IncompleteRead` like a dropped connection, building a fresh `Request` each time (infra#180).
   - Test: a fake opener raises each one once, then answers. The fetch succeeds.
2. **#208, a safe write.** Write to a temporary file in the same folder, then `os.replace`. Before writing, compare the new counts with the current file: total places, and places per country.
   - Refuse, with exit status 1 and nothing written, when:
     - the total drops by more than 10%;
     - a country present before with 20 or more places drops by more than 50%;
     - a country disappears.
   - `--accept-drop` overrides, and prints what it accepted. This is the same pattern as `refresh_uk_airports.py`'s `--accept-group-change`.
   - Tests: each refusal writes nothing; an interrupted write leaves the old file whole; `--accept-drop` writes.
   - *Agent's call:* the 10% and 50% thresholds. They are register lines with their defaults.
3. **#210 and #214, the place filter.**
   - The settlement and island queries also return whether the item has an English Wikipedia article (`schema:about` with `schema:isPartOf <https://en.wikipedia.org/>`).
   - `place` rows without one are dropped.
   - For the Crown Dependency and Overseas Territory set, the population filter is lifted. Those queries run without `?pop >= 15000`, but still need an English Wikipedia article.
   - `uk_names` is not filtered: more UK names only means more "which country?", never a wrong search.
   - Tests (fake payloads): a place without an article is dropped; a country and a region without one stay; a territory settlement under 15,000 with an article stays; one without an article is dropped.
4. **#211, test isolation.** The fixture tests in `test_search_query.py` patch `_uk_names` too, so a refresh can't change their answers. Tests that read the real file stay as they are, and are named as such.
5. **Refresh and measure.** Run the refresh once, with a generic User-Agent.
   - Report the counts before and after: countries, regions, places, and `uk_names`.
   - Report 10 random dropped rows, and whether any of these is gone: Lisbon, Porto, Valencia (Spain), Dubrovnik, Santorini, Mallorca, Tuscany or Bali.
   - Check that Providenciales and Saint Peter Port are now present.
   - **Stop and report, without committing the data,** if a famous place dropped or if places fell by more than 30%. The owner asked to hear before anything a traveller would ask about is removed.
   - Otherwise commit the data, update the counts in 0019, `data-sources.md` and `status.md`, and add the register lines.
6. **Docs.** Remove the five issues from the backlog table and add them to its "Done" line. Update `status.md`'s next steps: #212 next, then PR E (#158) with #213.

## Criteria to tests

| Criterion | Test |
|---|---|
| Dropped connections are retried | `tools/test_refresh_places.py`: a retry test for each exception |
| No broken or shrunken file is written | `tools/test_refresh_places.py`: the drop-guard tests and the atomic-write test |
| Odd rows are filtered, and territories keep small towns | `tools/test_refresh_places.py`: the filter tests; the measured counts in the PR |
| Fixture tests don't read the real `uk_names` | `backend/tests/tools/test_search_query.py`: the fixture patches `_uk_names`, so a fake `uk_names` changes only the real-file tests |
