# Batch E: the owner's 11 Dec decisions, then #80 and #179

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** build the four tickets the owner decided at the batch D checkpoint on 11 Dec 2026, then the two planned leftovers #80 and #179.

**Owner's answers (11 Dec 2026, in prompt windows; the register has them):**
- The next run: "Tonight's decisions first".
- #270: "Accept 'mul' as a fallback (Recommended)", and "Own PR after the fix (Recommended)" for the refresh.
- #267: "Show that widget's error (Recommended)", with the line "…could not show this part of your trip. The rest is unchanged." (Recommended).
- #263: "'Cached, downloaded 9 Dec 2026' (Recommended)".
- #276: "Add 'Unavailable' + source (Recommended)".

**Run rules:** the same as rounds 3 to 6 (register, 11 Dec 2026):
- merge each PR when every rule in AGENTS.md "When merging" holds;
- park a blocked ticket and carry on;
- two tickets at once at most, with heavy checks one at a time (the shared lock);
- no model spend is expected; stop and ask before any.

## Order

| Round | Website and contract lane | Backend and tools lane |
|---|---|---|
| 1 | #263 "downloaded" wording | #270a the `mul` fallback (code only) |
| 2 | #276 the failed web search's label | #270b the full place-list refresh (data only) |
| 3 | #267 one bad saved widget | #179 `record-llm` scope |
| 4 | #80 holidays adapter (contract wording, alone) | — |

#263 and #276 both touch source labels, so they run in turn. #80 changes holiday wording in the contract, so it runs after the website lane.

## #263 [140]: "downloaded" for data files Layover downloads

**Approach:**
- `SourceLabel` reads a cached label's `data_date` as "downloaded {date}" for sources Layover downloads as files: OurAirports, Wikidata, and the currency file.
- It keeps "data released {date}" where the date is the publisher's own, such as an exchange rate's date.
- The choice comes from the contract, not the source's name: `SourceLabel` gains an optional `date_kind` (`"downloaded"` or `"released"`, default `"released"` so saved trips read as before). The data-file adapters and samples set `"downloaded"`.

**Acceptance criteria and tests:**
- A downloaded label reads "Cached, downloaded 9 Dec 2026": `SourceLabel.test.tsx` "a downloaded file says downloaded".
- A released date still reads "data released": "a publisher's date still says released".
- A saved label without `date_kind` reads as before: `backend/tests/contract/test_common.py::test_date_kind_defaults_to_released`.
- The currency, OurAirports and Wikidata samples carry `"downloaded"`: `test_samples.py::test_data_file_labels_say_downloaded`.

**Files:** `backend/src/app/contract/common.py`, the generated schemas and `schema.d.ts`, `app/sources/currency.py`, the samples, `SourceLabel.tsx`, the tests, and the gallery screenshots that show these labels. New wording goes to the owner's copy review: "Cached, downloaded {date}".

## #270 [144]: Wikidata `mul` labels

**#270a, code only:** `tools/refresh_places.py` uses an item's English label when it has one, and otherwise its `mul` label. The 0020 drop guard and the position guard (#273) are unchanged. No data change in this PR.

Tests, in `tools/test_refresh_places.py`:
- `test_an_item_with_only_a_mul_label_is_kept_by_that_name`: a recorded row shaped like Angola's on 11 Dec 2026.
- `test_an_english_label_wins_over_mul`.
- `test_an_item_with_neither_label_is_still_dropped`.

**#270b, data only, its own PR:**
- Run the full refresh. The PR lists every place added, dropped and renamed against the committed file, by country, with counts.
- Any real drop needs the 0020 guard's reviewed `--accept-drop`. Angola's 140 entries must come back.
- Report the positions-only guard's figures too.

Test: the existing data tests, plus `test_angola_is_back` in `backend/tests/data/`.

## #276 [147]: the failed web search's label (part 2), and the hotel list indent (part 1)

**Approach:**
- The `web_results` error state carries an Unavailable label for "Tavily web search", like other widget errors. Decision 0017 keeps Web search labels for results only; an error has no results, so "Unavailable" is right.
- Part 1: remove the extra indent on hotel_list's "Skip, start from the centre" link.

**Tests:**
- `backend/tests/contract/test_widgets.py::test_web_results_error_names_its_source`;
- `WebResults.test.tsx` "the error card says Unavailable and names Tavily";
- `HotelList.test.tsx` (an alignment class check, if one is feasible; otherwise the screenshot).

**Screenshots:** the web results and hotel list error images.

## #267 [142]: one stored widget that no longer validates

**The contract first (Codex on #278).** One representation covers every stored card that no longer loads, whatever its kind, because the widget list only takes known kinds, and `not_known` refuses an error state.
- **A new widget kind, `unloadable`**, with one state, `error`.
- **Its fields:**
  - `original_kind: str`: the stored kind, as text, so it may be a kind that no longer exists;
  - `sources: [{"status": "unavailable", "source": "Layover"}]`: Layover itself failed to show the card. No outside value is shown.
- **The contract:** it joins the `Widget` union and `WIDGET_STATES` (`unloadable: ["error"]`), with a sample `schemas/samples/widgets/unloadable/error.json`. The schemas and `schema.d.ts` are generated.
- **The backend:** when `GET /v1/trips/{id}` (`backend/src/app/api/trips.py`) loads a trip, it validates each stored widget on its own. One that fails, whether a known kind that no longer passes or an unknown kind, is returned as `unloadable`, with `original_kind` set. The rest of the trip loads.
  - The problem is logged with `original_kind` and the error's type only: no trip ID and no content.
  - Nothing is written back to the database. The stored card stays as it was, so a later fix can still read it.
- **The website:** a new `UnloadableWidget`.
  - Its title comes from `original_kind` through the existing kind-to-title names, and falls back to "Part of your trip" for an unknown kind.
  - Its body is the "Unavailable" marker and the owner's line, "Layover could not show this part of your trip. The rest is unchanged.". There's no Try again (#203).
  - The widget switch routes `unloadable` to it, and the gallery shows its sample.

**Part 1:** a `time_difference` validator, so that `dates_set` false means day 15, as #268 did for `daylight`.

**Tests** (each fails before its change):
- `backend/tests/api/test_trips.py`:
  - `test_a_stale_widget_becomes_unloadable_and_the_trip_loads`: a stored `daylight` with `dates_set` false on day 20;
  - `test_an_unknown_kind_becomes_unloadable`;
  - `test_an_unloadable_widget_is_logged_without_trip_content`;
  - `test_the_stored_widget_is_not_rewritten`.
- `backend/tests/contract/test_widgets.py`:
  - `test_unloadable_has_only_an_error_state`;
  - `test_time_difference_without_dates_uses_the_middle_of_the_month`.
- `test_samples.py::test_every_kind_has_every_state`, now with `unloadable`.
- `UnloadableWidget.test.tsx`:
  - "says the card could not be shown, and the rest is unchanged";
  - "an unknown kind is titled Part of your trip";
  - "no Try again".
- From the API to the screen: a website test feeds the trip page a trip whose response carries an `unloadable` widget, and checks the owner's line (`TripPage.test.tsx` or the component that draws a saved trip's widgets).

**Wording** for the owner's copy review: "Layover could not show this part of your trip. The rest is unchanged."

## #179 [97] and #80 [46]

As planned in `2026-12-09-batch-a-step2-leftovers.md` (#179) and `2026-12-09-batch-b-widgets-contract.md` (#80). Before building, check them against the current code.
