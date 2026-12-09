# Batch C: the map: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan ticket by ticket. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): build one issue per fresh subagent, follow "How work flows" in `AGENTS.md`, and use the "Build order and pairing" section at the end of this plan.

**Goal:** the trip screen opens on a real map (MapLibre with OpenFreeMap's Liberty style) with the trip panel over it, as the approved boards draw it, and the map draws the flight arc, the Compare pins and the day routes from contract fields that C0a adds.

**Architecture:** two contract and data tickets first (C0a: five optional position and route fields on four widgets; C0b: positions in `uk_airports.json` and `places.json`), then four website tickets in one serial lane: the base map (#93), the map-first layout (#166), the marks (#241) and the fact rows (#242). The map component is client-only (`"use client"`, a dynamic import of `maplibre-gl` in `useEffect`).

**Spec:** GitHub issues #239 `[129]` (C0a), #240 `[130]` (C0b), #93 `[58]` (C1), #166 `[92]` (C2), #241 `[131]` (C3), #242 `[132]` (C4); the boards `docs/design/boards/map-first.html` and `boards/maps/`; the map-first spec `docs/superpowers/specs/2026-11-29-map-first-trip-design.md`; register lines of 22 Nov, 29 Nov and 30 Nov 2026; decisions 0011, 0019, 0020, 0021.

## Global Constraints

- Every ticket follows `AGENTS.md`: one issue per branch (`type/short-description`), test first, `make check` before every push (a subagent runs `make check-fast`; the main session runs `make check`), a fresh-context pre-push review, then a PR with `@codex review`. Squash-merge only under "When merging", one merge at a time, never `gh pr merge --auto`.
- Numbers are test-first (`test-first` skill): each expected figure is worked by hand and cites its source.
- No new dependency, no model call and no spending beyond what a ticket names. No secrets. British English. No attribution lines in commits or PRs.
- Check the official documentation for the pinned version before using any package API, and cite it in `docs/references/third-party.md`.
- Each PR updates `docs/planning/status.md` and `docs/planning/backlog.md` when it changes what is done, open or next, and uses `.github/pull_request_template.md` (feature PRs add "How it works" and "Concepts to learn"; every PR lists "Noticed, not changed", each item also opened as a `noticed` issue).
- Generated files (`schemas/**`, `frontend/src/lib/api/schema.d.ts`, gallery screenshots) are regenerated after merging `main` (`make api-types`, `python -m app.contract.export`, the screenshot refresh), never merged by hand.
- Decision 0021: at most two tickets build at once, only when they share no files (the handover files `status.md`, `backlog.md` and the register in `docs/decisions/README.md` don't count); heavy checks run one at a time; merges are one at a time.
- Stop and ask the owner for: an undecided product choice, a dependency not approved, work well beyond the issue, three failed attempts at one problem, a plan that proves wrong, a finding you dispute, a PR on the owner-only list, or a site the network proxy refuses.
- `maplibre-gl` is the one new package (approved, register, 22 Nov 2026): pin an exact version, the newest 6.x that is past the 7-day cooldown on the build day, with its `third-party.md` row, licence and the Turbopack worker set-up.
- Live services stay out of the merge check: Playwright routes `tiles.openfreemap.org/**` to a fixture style; the one test against the real style is tagged `@live`.
- A position is never shown as a figure; a missing position is `null`, never `0, 0`.
- OpenFreeMap is named in the privacy notice (#48): add the line to #48's scope in the C1 PR.
- The map follows a scroll or a selection, never new content, and uses `flyTo` without `essential` (reduced motion becomes a jump).

## Review Focus

1. **No invented data on the map.** Positions come from the contract only; the arc is a symbol, not the flight path.
2. **The error state keeps the credit and the list.** The places list is always the accessible alternative; pins are `aria-hidden`.
3. **The CSP** allows only `https://tiles.openfreemap.org` (`connect-src`, `img-src`) plus `worker-src 'self'`, pinned by the headers test.
4. **Each board state is built or recorded as a known gap.** The strip and the photos are known gaps (steps 4 and 3).
5. **C4 rearranges, it does not reword.**

## Summary of the tickets

| Ticket | Issue | Title | Size | Depends on |
|---|---|---|---|---|
| C0a | #239 `[129]` | Map contract fields | M | #89 |
| C0b | #240 `[130]` | Airport and place position data | M | #34 |
| C1 | #93 `[58]` | Draw the map with MapLibre GL JS and OpenFreeMap tiles | L | C0a |
| C2 | #166 `[92]` | Build the map-first trip layout (without the fact rows) | L | C1 |
| C3 | #241 `[131]` | Map marks: arcs, Compare pins, day routes | M to L | C2, C0a |
| C4 | #242 `[132]` | Fact rows | M | C3, batch B's widget tickets |

Not in this batch: the photo pins (step 3, #114), the cheapest-day strip (step 4, #115), the hotel detail on the map and the day's start line (step 5, #116).

---

## C0a: #239 `[129]` Map contract fields

**Goal:** the contract can carry the positions and routes the map draws: flight routes on the fare card and on each Compare card, a position on each Compare card, and a position on each day stop and each hotel. Each is `null` when unknown, never zero (decision 0011 rule 4).

**Decided (owner, 9 Dec 2026):** "Add the contract fields now" (not the recommended "Base map now, rest later (Recommended)"), and "Approve all five (Recommended)". The cheapest-day strip: "Leave it to step 4 (Recommended)", with #115.

### Shared building blocks (`$defs`, one definition used by every widget)

| Name | Shape | Units and precision | Rules |
|---|---|---|---|
| `GeoPoint` | `{lat: number, lon: number}` | WGS84 decimal degrees. `lat` is −90 to 90 (positive is north). `lon` is −180 to 180 (positive is east). Rounded to **4 decimal places** (about 11 m) for places and airports, and **5** (about 1 m) for stops and hotels. Rounding is done once, in the refresh tools or the adapters, by tested code (`test-first`, with hand-worked examples). | Both numbers are required together. A position we don't have is `null` for the whole `GeoPoint`, never `0, 0` (decision 0011 rule 4). The point `0, 0` is in the sea off West Africa, and a test refuses it as a "missing" value |
| `Airport` | `{iata: string, name: string, position: GeoPoint}` | `iata` matches `^[A-Z]{3}$` | All three are required. An airport we can't place is not sent: its route is `null` |
| `FlightRoute` | `{origin: Airport, destination: Airport}` | n/a | Both are required. If either end is unknown, the whole route is `null`, and the map draws no arc (the board's "no airport" state) |

### New fields on widgets

| # | Widget kind and JSON path | Type | Required? | When it is unknown (rule 4: never zero) | Source |
|---|---|---|---|---|---|
| 1 | `fare_card` → `route` | `FlightRoute` or `null`, default `null` | Optional | `null`: no arc, and the existing `origin` and `destination` text still shows. With "Any London airport", `origin` is the airport of the cheapest cached fare shown (agent's call from #165). The panel lists the others | Airport codes come from the fare (Travelpayouts, step 4). Positions come from OurAirports (`uk_airports.json`) |
| 2 | `comparison_table` → `cards[].route` | `FlightRoute` or `null`, default `null` | Optional | `null`: no arc for that place, so the other arcs are drawn alone. A card is never given a guessed airport | As #1 (step 4 builds Compare) |
| 3 | `comparison_table` → `cards[].position` | `GeoPoint` or `null`, default `null` | Optional | `null`: no pin for that place. The card stays, and the panel says "Not on the map" | Wikidata P625, through `places.json` (below) |
| 4 | `itinerary_day` → `stops[].position` | `GeoPoint` or `null`, default `null` | Optional | `null` (always for `kind: "walk"`): the stop is listed, not pinned, with "Not on the map: this stop has no single position" (board state 6). Pins are numbered by list order. A day with fewer than 2 positioned stops has no line | OpenStreetMap through Overpass (step 5, ODbL, already in data sources). Until then, the sample trip only |
| 5 | `hotel_list` → `hotels[].position` | `GeoPoint` or `null`, default `null` | Optional | `null`: no hotel pin. The days start from the centre (`map.centre`), as the board's "hotel skipped" state draws | OpenStreetMap (step 5). Until then, the sample trip only |

**Unchanged and already there:** `map.centre`, `map.hotel` and `map.stops` (each has `name`, `lat`, `lon` and `url`). The chosen place's pin uses `map.centre`, filled from `places.json` (P625) in step 3. I don't propose moving `map` onto `GeoPoint` now, because that would break a shipped shape for no gain. (Agent's call.)

### Labels (decision 0011 rule 2): agent's call


A position is never shown as a figure. Even so, each widget that carries positions lists where they came from in its `sources`:
- "OurAirports" (cached, with its download date);
- "Wikidata" (cached, with its download date);
- "OpenStreetMap" (live or cached).

This follows the existing source-label rules. **Sample widgets keep their existing "Sample" label** (the sample trip and the gallery); the new source names ("OurAirports", "Wikidata", "OpenStreetMap") apply to working trips, when steps 3 to 5 fill the fields. Tests in `backend/tests/contract/test_common.py` (names to confirm): `test_sample_widgets_with_positions_keep_the_sample_label`, `test_fare_card_route_lists_ourairports`, `test_comparison_table_positions_list_ourairports_and_wikidata`, `test_itinerary_day_positions_list_openstreetmap`, `test_hotel_list_positions_list_openstreetmap`.

### Left out on purpose

- **Photos** (`cards[].photo`, and the chosen place's photo pin): wait for step 3's photo source (#114, owner 9 Dec 2026: "In step 3 (Recommended)"). Until then, compared places get plain round pins, not photo pins.
- **The cheapest-day strip** (`fare_card.days[]`): stays in step 4 (#115), when its fare source is read (owner 9 Dec 2026: "Leave it to step 4 (Recommended)"). Until then, the board's strip state is a known gap, recorded in the register.
- **The hotel detail on the map** ("Alfama, 4 stars") and the line "pins appear when you choose a base" (#116 point 8): wording and display from fields `hotel_list` already has, not positions. They stay in #116.

### Who fills each field, and when

| Field | Real source today? | Becomes fillable |
|---|---|---|
| `fare_card.route`, `cards[].route` | Airport positions: yes (OurAirports, after C0b). Which airport a fare uses: no fare adapter exists yet | Step 4 (Travelpayouts fares, #115's step) |
| `cards[].position`, `map.centre` | Yes: `places.json` with P625, after C0b | Step 3 (the chosen place) and step 4 (Compare) |
| `itinerary_day.stops[].position`, `hotel_list.hotels[].position` | No adapter yet. OpenStreetMap (Overpass) has positions for both, but nothing reads them | Step 5 |
| Photos | No chosen source | Step 3 decides (owner, 9 Dec 2026: "In step 3 (Recommended)"). The photo field is left out |

Until each step, the website draws these from the **sample trip only**, labelled "Sample". Working trips leave them `null`, and the map shows that honestly (no arc, no pins).

**Approach:**
1. Test first (`test-first` skill for the range and rounding rules): add `GeoPoint`, `Airport` and `FlightRoute` to `backend/src/app/contract/widgets/_parts.py` as shared `$defs`, then the five optional fields in `fare_card.py`, `comparison_table.py`, `itinerary_day.py` and `hotel_list.py`, each defaulting to `null`.
2. Export the schemas and regenerate `schema.d.ts` (`python -m app.contract.export`, `make api-types`).
3. Add sample positions and routes to the existing sample widgets (`schemas/samples/widgets/{fare_card,comparison_table,itinerary_day,hotel_list}/*.json`, and the same widgets inside `schemas/samples/trip/sample-lisbon.json`). Use real airport coordinates read from OurAirports and a real place position from Wikidata, each cited in the PR with its date; mark the sample widgets' sources as the existing "Sample" label.
4. Do not add the `map` widget to the sample trip here: C1 (#93) does, because it changes the trip screenshots. C0a changes no component, so no screenshot changes.
5. Comment on #115 (strip, photos and the rest stay) and on #116 (it shrinks to points 8 to 10); both comments are made in the PR.

**Acceptance criteria and tests** (names to confirm when building; all in `backend/tests/contract/`):
- `null` is accepted for each new field, and the default is `null`: `test_widgets.py::test_map_fields_default_to_null`.
- `GeoPoint` refuses a latitude outside -90 to 90, a longitude outside -180 to 180, and the point 0, 0 as a "missing" value: `test_widgets.py::test_geo_point_ranges`, `::test_geo_point_refuses_zero_zero` (working: 0, 0 lies in the sea off West Africa, so no real airport or place has it).
- An `Airport` needs `iata` matching `^[A-Z]{3}$`, a name and a position: `::test_airport_needs_iata_name_and_position`.
- A `FlightRoute` needs both ends: `::test_route_needs_both_ends`.
- A `walk` stop has no position: `::test_walk_stops_have_no_position`.
- Every sample validates, every kind still has every state, and the trip sample matches its widget samples: `test_samples.py::test_every_sample_validates`, `::test_every_kind_has_every_state`, `::test_trip_matches_widget_samples` (existing).
- Each widget that carries positions lists its position source in `sources`, and one `test_common.py` case per widget covers it (the five names in "Labels" above).
- `check-api-types` passes in `make check`.

**Files touched:**
- `backend/src/app/contract/widgets/_parts.py` (the three `$defs`), `fare_card.py`, `comparison_table.py`, `itinerary_day.py`, `hotel_list.py`
- generated: `schemas/widgets/*.schema.json`, `schemas/trip.schema.json`, `schemas/chat/chat-event.schema.json`, `frontend/src/lib/api/schema.d.ts`
- `schemas/samples/widgets/{fare_card,comparison_table,itinerary_day,hotel_list}/*.json`, `schemas/samples/trip/sample-lisbon.json`
- `backend/tests/contract/test_widgets.py`, `test_samples.py`, `test_common.py`

**Size:** M. **Depends on:** #89 (it edits the `comparison_table` samples). **Owner-only?** No (the owner approved the fields on 9 Dec 2026). **Model calls or money?** None. Runs beside C0b only after C0a's files are checked against it (they share none).

## C0b: #240 `[130]` Airport and place position data

**Goal:** Layover holds a position for each airport and each place, from a cited source, so the map's arc and Compare pins have real data when later steps fill the fields.

**Decided (owner, 9 Dec 2026):** the airport source: "Approve OurAirports (Recommended)". Where place positions go: "In places.json (Recommended)".

**Data-sources rows are added by this ticket, not by the plan.** The OurAirports row change (below) and a Wikidata coordinate-location (P625) addition to the places row in `docs/references/data-sources.md` are made in the C0b PR, when the data lands. The plan PR for batches A to D does not touch that file.

### OurAirports (airport positions)

- **Read on 9 Dec 2026:**
  - [Data page](https://ourairports.com/data/), "Terms of use": "All data is released to the Public Domain, and comes with no guarantee of accuracy or fitness for use." Credit is welcome but "you're not required to".
  - [About page](https://ourairports.com/about.html): the data "is all in the Public Domain (no permission required)".
  - The download mirror [davidmegginson/ourairports-data](https://github.com/davidmegginson/ourairports-data) is under the Unlicense and "updated daily".
  - [Data dictionary](https://ourairports.com/help/data-dictionary.html): `latitude_deg` is "The airport latitude in decimal degrees (positive for north)", and `longitude_deg` is "… (positive for east)".
- **Use:**
  - `tools/refresh_uk_airports.py` already reads `airports.csv`. It adds `lat` and `lon` (4 decimal places) to both lists in `uk_airports.json`: 54 UK airports and 4,079 elsewhere.
  - The file grows by about 85 KB, from 282 KB to about 370 KB, which is under the 1 MB commit limit.
  - The file already holds 4,133 airports (54 UK and 4,079 elsewhere). The planner's own count of a different filter is dropped; C0b reports the count its refresh writes, with the filter used and the download date.
- **The data-sources row it needs:** a change to the existing row (`docs/references/data-sources.md`, line 17):

  > [OurAirports](https://ourairports.com/data/) | Airports, countries, regions. Layover's UK airports and the airports elsewhere with scheduled service and an IATA code, **each with its position (`latitude_deg`, `longitude_deg`, rounded to 4 decimal places)**, are in `backend/src/app/data/uk_airports.json`, made by `tools/refresh_uk_airports.py` from the GitHub mirror of `airports.csv` (downloaded <date>) | Public domain ("All data is released to the Public Domain, and comes with no guarantee of accuracy or fitness for use", [data page](https://ourairports.com/data/), read 9 Dec 2026); mirror under the Unlicense | Real | Reference tables; **airport ends of the map's flight arc** | [0008](../decisions/0008-retrieval-no-knowledge-graph.md)

- **Accuracy caveat:** "no guarantee of accuracy". The arc is already a symbol, "not the flight path" (spec rule 1), so a position that is a little out does no harm. A test refuses a position outside the valid ranges and `0, 0`.

### Place positions (Wikidata P625)

- **Today:** `places.json` holds no coordinates. Each entry is `[id, name, kind, aliases?]`, with 37,115 entries (213 countries, 3,334 regions and 33,568 places). The file is 2,054,129 bytes.
- **The refresh must add:**
  - `tools/refresh_places.py` reads [P625 "coordinate location"](https://www.wikidata.org/wiki/Property:P625) (CC0, like the rest of the list; the [Wikidata licensing page](https://www.wikidata.org/wiki/Wikidata:Licensing) was read on 9 Dec 2026 and gives all Wikidata data CC0) in the same queries.
  - It writes a fifth field, `[lat, lon]` rounded to 4 decimal places, or leaves the field out when Wikidata has none.
  - When an item has several P625 values, it keeps the preferred-rank value, and otherwise gives no position. It never averages them (agent's call).
  - `fields` in the file changes to `["id", "name", "kind", "aliases", "position"]`.
- **File size:** about 19 bytes per entry (for example `,[38.7167,-9.1333]`), so about +0.7 MB, to about 2.76 MB. That is under the 3 MB limit for this file (`.pre-commit-config.yaml`, `--maxkb=3072`), with about 12% (about 380 KB) left. This is an estimate; the real figure comes from the refresh.
- **Risk:** the refresh already takes 9 to 10 minutes (0020). Adding P625 may slow it or time out a query. If so, run P625 as a separate query joined by ID.
- **Do decisions 0019 or 0020 change?** Neither rule changes:
  - 0019 decides which places and topics a web search may use. 0020 decides which places are kept.
  - Adding positions keeps the same entries and gives the list a second use (the map).
  - It needs a register line, and a sentence in 0019's size note is not rewritten (`.claude/rules/decisions.md`). The 0020 drop guard is unchanged.
  - The owner chose `places.json` over a separate file, so no new record is needed.

**Approach:**
1. Test first (`test-first`: hand-worked rounding examples, each citing its source row in the recorded CSV or SPARQL answer): `tools/refresh_uk_airports.py` adds `lat` and `lon` (4 decimal places) to both lists in `uk_airports.json`. `tools/refresh_places.py` reads P625 in the same queries (or a joined second query if one times out) and writes a fifth field `[lat, lon]`, or leaves it out; `fields` becomes `["id", "name", "kind", "aliases", "position"]`.
2. Keep the place matcher working: `backend/src/app/tools/search_query.py` reads `places.json` by field name; it must ignore or use the new field with no change in behaviour.
3. Run both refreshes (the places refresh takes 9 to 10 minutes and needs Wikidata's QLever service), check the file size against the 3 MB limit (`.pre-commit-config.yaml`, `--maxkb=3072`), and keep the 0020 drop guard unchanged.
4. Update `docs/references/data-sources.md` (the OurAirports row above, and the Wikidata places row: P625, CC0, date read). Add a register line for the second use of `places.json` (the map); the sentence in 0019's size note is not rewritten.

**Acceptance criteria and tests** (names to confirm when building):
- A latitude or longitude rounds to 4 decimal places, by hand-worked example: `tools/test_refresh_uk_airports.py::test_position_rounds_to_four_places` and `tools/test_refresh_places.py::test_position_rounds_to_four_places`.
- An item with several P625 values keeps the preferred-rank value; with no preferred value it gets no position (never an average): `test_refresh_places.py::test_preferred_rank_position_wins`, `::test_several_positions_without_a_preferred_one_gives_none`.
- A position of 0, 0 or outside the valid ranges is dropped, never written: `::test_invalid_positions_are_dropped` (both tools).
- An item with no P625 has no `position` field, and the matcher still finds it: `backend/tests/tools/test_search_query.py` (existing, unchanged) and `test_refresh_places.py::test_an_item_without_a_position_keeps_its_entry`.
- The committed `uk_airports.json` and `places.json` are under their size limits: pre-commit `check-added-large-files` in `make check`.
- The live refresh tests stay marked `live` and out of `make check`.

**Files touched:** `tools/refresh_uk_airports.py`, `tools/test_refresh_uk_airports.py`, `backend/src/app/data/uk_airports.json`, `tools/refresh_places.py`, `tools/test_refresh_places.py`, `backend/src/app/data/places.json`, whatever reads `places.json`'s fields in `backend/src/app/` (`tools/search_query.py`), `docs/references/data-sources.md`, the register in `docs/decisions/README.md`.

**Size:** M. **Depends on:** #34 (both edit `docs/references/data-sources.md`, so #34 merges first). **Owner-only?** No. **Model calls or money?** None. **Risk:** the places refresh may time out when P625 is added; if so, run P625 as a separate query joined by ID.

## Overlap with #114, #115 and #116

- **#114 (place widgets, step 3):** no point covered. The `place_intro` photo stays there (owner today). #114 is unchanged.
- **#115 (comparison, cost and fare, step 4):**
  - Covers nothing in points 1 to 9a, which are photo, country, travellers, meals, the swap name, cost-line ages and states, and `origin_name`.
  - The two `route` fields are new, but they come from #165, not #79.
  - The strip comment from #165 stays in #115 (the owner chose "Leave it to step 4").
  - #115 stays open, unchanged.
- **#116 (map, hotel and itinerary, step 5):**
  - Covers the #165 comment ("ordered stops with coordinates for each day … the hotel needs coordinates too").
  - Does not cover:
    - point 8: the hotel detail on the map, and the "pins appear" line;
    - point 9: `hotel_list` prices and wording;
    - point 10: the day's start line, and the per-source error.
  - #116 shrinks to points 8 to 10 and stays open. The PR comments on #116 to say so.

---

## Design review (house-reviewers `design-reviewer` step, done here as part of the plan)

### What I checked

- **Approved designs:** the boards (`docs/design/boards/map-first.html`, with its 7 states, `index.html` and the 20 map pictures in `boards/maps/`), the brief (rows 76–85, 104–109, 134, 150, 183, 221–234, 263–271), the information architecture ("Site map", "The map for each section", "The phone sheet", "Component reuse map") and the journey design spec. Also the map-first spec (`docs/superpowers/specs/2026-11-29-map-first-trip-design.md`) and its plan.
- **Register:** the 22 Nov 2026 line "MapLibre + OpenFreeMap (Recommended)". The 29 Nov 2026 lines for #165 (Liberty as is; `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` hidden; Liberty in both themes; fly once; the sheet; 1280 px; screenshots). The 30 Nov 2026 lines "boards as the minimum" and "Chat only, layout later".
- **The current website:** `Workspace.tsx` (the two columns at `lg`, which is 1024 px), `PhoneTabs`, `Canvas`, `MapWidget` (a list only), `sections.tsx` (`PLACE_ORDER` still holds `map`), `csp.ts`, the trip page and `SharedTrip.tsx`.
- **The contract:** `schemas/widgets/*.json`, the sample trip and `backend/src/app/data/uk_airports.json`.

### The main finding: most of the board's map has no data yet

The `map` widget contract has `centre`, `hotel` and `stops`. Each is `{name, lat, lon, url}`, with `sources`, `state` and `missing`. Nothing else in the contract has a position:

- `fare_card.origin` and `fare_card.destination` are plain strings.
- `comparison_table` cards and `place_intro` carry the place as a name only.
- `itinerary_day` stops and `hotel_list` hotels have no `lat`/`lon`.
- `uk_airports.json` has no coordinates.

**The sample trip has no `map` widget at all.** The backend produces no `map` widget yet (no adapter emits one). A working trip has only the brief and the chat.

So today the contract can carry only the centre pin, the hotel pin and plain stop pins. The arc, the plane, the photo pins, the numbered day routes and the cheapest-day strip all need fields from #114, #115 and #116. These are owner-approved contract changes in steps 3, 4 and 5. Decision 0011 rule 1 says the map must not invent them. The 30 Nov register line says a screen that falls short of its board is a review finding. The owner decided what this batch builds (see "Decided"): the contract fields are added now, as C0a (#239) and C0b (#240), so the map can draw the arc, the Compare pins and the day routes.

### Gaps and missed edge cases (each with the call I'd make)

1. **No data.**
   - A working trip with only a brief, and the welcome page: the IA gives "the whole map of the first view" for Brief (board `maps/europe-*.jpg`). Agent's call: frame Europe with fixed bounds, with no pins.
   - The welcome page keeps its illustration and gets no map (IA "Welcome": "an illustration and one line").
   - A `map` widget in `not_known` or `empty` state, or one with no centre: the default view, with the `NotKnown` line in the panel.
2. **A failed load.**
   - The map goes to its error state (the list with links, "The map could not load.", with the credit kept, as on board state 2) in these cases: the style fails to load, WebGL is not available, the WebGL context is lost, or the style has not loaded within 10 seconds (agent's call).
   - A single failed tile is not an error. MapLibre leaves a gap and retries.
   - The error state shows its own static credit line ("© OpenMapTiles, Data from OpenStreetMap"), because MapLibre's attribution control is gone when the map fails.
   - `ErrorNote`'s dead "Try again" stays as it is: #203 owns it.
3. **Phone width.**
   - The attribution control is `compact: false`, so the credit text always shows. At 640 px and below, MapLibre otherwise folds it into an (i) button.
   - The sheet's tallest position stops above the credit.
   - The camera `padding` follows the sheet's height. `map.resize()` runs when the sheet or panel changes size.
   - The Trip tab is fixed at full height, so dragging the map never fights page scrolling.
4. **Keyboard and screen readers.**
   - Pins are `aria-hidden`, not tab stops (spec rule 7).
   - The map canvas keeps MapLibre's keyboard panning. It gets the label "Map of your trip. The places are listed in the trip panel." and a visible focus ring.
   - The panel always keeps the list of places with links (brief row 150: "the fallback and the accessible alternative"), not only in the error state.
   - × and "Open your trip" hand focus to each other.
   - The sheet's three heights can be changed with buttons as well as by dragging.
   - Map moves are not announced. The list carries the content.
5. **The CSP for the tile and style hosts.**
   - The Liberty style I fetched on 9 Dec 2026 uses one host only: `tiles.openfreemap.org`. That covers the style, the TileJSON (`/planet` → `/planet/20261122_124456_pt/{z}/{x}/{y}.pbf`), the `ne2_shaded` raster PNGs, the sprites (`/sprites/ofm_f384/ofm`) and the glyphs (`/fonts/{fontstack}/{range}.pbf`).
   - Add `https://tiles.openfreemap.org` to `connect-src` and `img-src`.
   - Add `worker-src 'self'`, as MapLibre's CSP section asks. `img-src` already has `data:` and `blob:`.
   - Hard-code the host in `csp.ts`, not in the `CSP_CONNECT_SRC` environment variable, so the headers test pins it.
6. **Live services in the merge check.**
   - Every page with the map would call OpenFreeMap in CI. Playwright routes `tiles.openfreemap.org/**` to a small style fixture written by us. It has a background layer, no tiles and the same attribution text, so the run is deterministic with no network.
   - One `live`-tagged Playwright test loads the real Liberty style and checks the four hidden layers and the credit. `make check` and CI leave it out.
   - Map canvases are masked in `toHaveScreenshot`.
7. **WebGL in headless Chromium.**
   - CI has no GPU. Recent Chromium versions need `--enable-unsafe-swiftshader` (or `--use-angle=swiftshader`) for software WebGL. Without it, every e2e run might test only the error state.
   - Add the launch argument to `playwright.config.ts`, and add a test that the canvas draws.
   - This is a risk to check while building, not a fact checked today.
8. **Next.js specifics.**
   - Load the map in the browser only (`"use client"`, with a dynamic import inside `useEffect`), so the roughly 1 MB library stays out of the first load.
   - Set the worker as MapLibre's Turbopack guide says (see "External facts").
9. **Liberty's layers.**
   - Hide `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` after the style loads, with `setLayoutProperty(id, "visibility", "none")`. A missing ID is skipped, not an error, because OpenFreeMap may change its style.
   - Liberty also has `poi_transit`, which the owner's list does not name. Agent's call: keep it shown, as the register says only the four.
10. **Contrast.** Pins use Harbour tokens over Liberty's land and water colours. They need 3:1 for markers and 4.5:1 for labels (spec rule 8). Agent's call: record Liberty's land and water colours (from the style, with the date) and test the pin tokens against them.
11. **Privacy (decided: accepted, named in the notice).**
   - Every visitor who opens a trip or a shared trip sends their IP address, and the tile area (which shows the destination), to OpenFreeMap and possibly Cloudflare.
   - Spec §5c treats an IP address as personal data. The register already moved the fonts to self-hosting for this reason with Google.
   - OpenFreeMap's privacy page (checked 29 Nov 2026) says its access logs hold no IP addresses, its error logs keep them for 7 days, and it sets no cookies.
   - The privacy notice (#48) must list it whatever the owner chooses.
12. **The map moving.**
   - It moves only when the traveller scrolls or selects something, never when new content arrives. Panning by hand pauses the following (spec rule 5). This is in #166.
   - `flyTo` without `essential`, so MapLibre turns it into a jump under reduced motion.
13. **The working trip's empty panel.** The trip page's comment says #166 "puts the brief and the rest of the trip on it". `WorkingTrip` already carries `brief`. Agent's call: #166 shows the Brief section when the working trip has one. Nothing else exists for a working trip yet.
14. **The panel order.** `PLACE_ORDER` still lists `map`. The IA says there is no `map` widget in the panel: its places list moves to the place section, and the map draws behind the panel. `public_holidays` and `time_difference` keep their current places until the step 3 plan sets them (IA item 3).

### External facts, re-checked 9 Dec 2026

- **OpenFreeMap [terms](https://openfreemap.org/tos/)** (last updated 24 Nov 2026):
  - "provided 'as-is,' with no warranties"; the service "may discontinue it at any time without notice".
  - You must be 18 or older to integrate it. End users may be any age.
  - Forbidden: "Collect data from the service in automated ways, except for offline downloads".
  - Cloudflare may be used as the CDN. Hungarian law applies.
  - The terms are still silent on commercial use. The [home page](https://openfreemap.org/) FAQ says: "Is commercial usage allowed? Yes." It also says "no limits on the number of map views or requests", "no registration, no user database, no API keys, and no cookies".
- **OpenFreeMap [quick start](https://openfreemap.org/quick_start/):**
  - The Liberty style URL is `https://tiles.openfreemap.org/styles/liberty`.
  - The credit shown is "© OpenMapTiles" and "Data from OpenStreetMap".
  - "When you use a customized style, you need to host the style JSON yourself". Hiding layers at runtime avoids that.
- **The Liberty style itself** (`https://tiles.openfreemap.org/styles/liberty`, fetched 9 Dec 2026): every resource is on `tiles.openfreemap.org`, and the layers `building-3d`, `poi_r20`, `poi_r7`, `poi_r1` and `poi_transit` exist.
- **MapLibre GL JS** ([docs](https://maplibre.org/maplibre-gl-js/docs/), npm registry, 9 Dec 2026):
  - `latest` is 6.21.0 (4 Dec 2026). `latest-5` is 5.24.1 (11 Nov 2026), which is the board tool's version.
  - Version 6 is ES modules only. The licence is BSD-3-Clause.
  - Its 19 direct dependencies are BSD-3-Clause, BSD-2-Clause, ISC, MIT or "(MIT OR Apache-2.0)", all on the dependency review's allow-list.
  - **CSP:** "MapLibre GL JS requires the following CSP directives: `worker-src 'self'; img-src data: blob: 'self'`".
  - **Next.js (Turbopack):** `setWorkerUrl(new URL('maplibre-gl/dist/maplibre-gl-worker.mjs', import.meta.url).toString())`. This "needs Next.js 15 or later" (we are on 16.4.6).
  - **[Map API](https://maplibre.org/maplibre-gl-js/docs/API/classes/Map/) `flyTo`:** "The animation will be skipped, and this will behave equivalently to jumpTo if the user has the reduced motion accessibility feature enabled … unless 'options' includes essential: true."
  - **The cooldown:** 6.21.0 is under 7 days old until 11 Dec 2026. 6.20.0 (27 Nov 2026) is clear.
- **Is MapLibre approved?** Yes. The register line of 22 Nov 2026 is the owner's choice in a prompt window. `third-party.md` lists 5.24.1 only for the board tool, "not installed as a package". So adding it needs a new `third-party.md` row, and no owner decision.
  - Agent's call: the newest 6.x that is past the 7-day cooldown on the build day, pinned exactly. It is a fresh install, so the v5-to-v6 migration guide applies only to the board tool. That tool stays on 5.24.1, noted as a `noticed` item.
  - Cost: free. It is a large client-side bundle, loaded only on map pages.

### Contract fields the map needs (#115, #116 and #114)

Before this batch, only the first row existed. C0a adds the fields in rows 2, 3, 5 and 6 (as positions and routes); the photo and strip rows stay in steps 3 and 4.

| Map feature (board) | Field needed | Issue | There today? |
|---|---|---|---|
| Centre pin, hotel pin, plain stop pins | `map.centre`, `map.hotel`, `map.stops` (`name`, `lat`, `lon`, `url`) | none | Yes |
| Flight arc with codes, plane, "line is not the flight path" | `fare_card` origin and destination as airports `{iata, name, lat, lon}`; for "Any London airport", the airport of the cheapest cached fare shown. Coordinates for the UK airports (OurAirports' `latitude_deg`/`longitude_deg`, public domain) and for destination airports | #115 (+ data) | No |
| Compare: three photo pins and three arcs; after the pick, one solid and two faint | Each `comparison_table` card: the place's `lat`/`lon`, a photo (Unsplash URL plus photographer credit), and its destination airport | #115 | No |
| The chosen place's photo pin | The place's photo and position (`place_intro`, or `map.centre` with a photo) | #114 | No |
| Hotel pin with "Alfama, 4 stars"; "pins appear when you choose a base" | `hotel_list` hotels with `lat`/`lon`; hotel detail on `map` (#79 point 8) | #116 | Partly (`map.hotel` has a position only) |
| Day routes: numbered pins, a line per day, "not on the map" stops | `itinerary_day` stops with nullable `lat`/`lon` (null means "no single position"), in list order | #116 | No |
| Cheapest-day strip | `fare_card` per-date fares `[{date, fare or null, captured_at, source}]` and the traveller's date. "Lowest" is chosen by tested code | #115 | No |

**Does this batch depend on #115 and #116?** No. The owner chose to add the map's contract fields now (not the recommended "Base map now, rest later"), so C0a and C0b pull the map parts of #115 and #116 forward, with the owner's approval of all five fields. #115 keeps the cheapest-day strip and the photo fields; #116 shrinks to its points 8 to 10. See C0a.

---

---

## #93: Draw the map with MapLibre GL JS and OpenFreeMap tiles

**Goal:** A real Liberty map from OpenFreeMap, drawn with MapLibre, with the places list kept as the fallback and the accessible alternative.

**Approach:**
- Add `maplibre-gl` with an exact pin.
- Build a client-only `TripMap` component in `frontend/src/components/map/`. Its rules are pure functions, tested in Vitest with `maplibre-gl` mocked:
  - which pins to draw from a `map` widget;
  - the bounds, or the default Europe view;
  - which Liberty layers to hide;
  - when to switch to the error state;
  - glide versus jump.
- `TripMap` loads the Liberty style, hides the four layers, adds HTML marker pins (centre, hotel, plain stops), keeps the full credit, and falls back to `MapWidget`'s list on any failure in gap 2.
- `MapWidget` shows the map above its list (in the gallery, and on the place section until #166 moves the map behind the panel).
- Widen the CSP to the one host. Route tiles to a fixture in e2e.
- Add a `map` widget (the existing `filled` sample: Lisbon centre and the sample hotel) to the sample trip, so the sample shows pins. (This stays in C1, not C0a: adding the widget changes the trip screenshots, which C0a must not touch.)

**Acceptance criteria and the tests that prove them:**
- `maplibre-gl` is pinned exactly, with its `third-party.md` row (the version, BSD-3-Clause read on the build day, the docs link and the Turbopack worker set-up). Proof: review, and the dependency review check in CI.
- The style is `https://tiles.openfreemap.org/styles/liberty`, with `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` hidden, and a missing layer ID skipped. Proof: `frontend/src/components/map/style.test.ts`, "hides the four Liberty layers the owner chose" and "skips a layer the style no longer has"; and the live test `frontend/e2e/map.live.spec.ts`, "real Liberty style loads with the four layers hidden" (tagged `@live`, not in `make check`).
- The credit "© OpenMapTiles" and "Data from OpenStreetMap" shows in full at 390 px and in the error state. Proof: `frontend/e2e/pages.spec.ts`, "the map shows its credit at 390 and 1440 px"; `MapWidget.test.tsx`, "the error state keeps the map credit".
- The CSP allows `https://tiles.openfreemap.org` in `connect-src` and `img-src`, and only there, plus `worker-src 'self'`. Proof: `frontend/src/lib/csp.test.ts`, "allows only the OpenFreeMap host for the map"; `frontend/e2e/headers.spec.ts` (an updated expected header); and `pages.spec.ts`'s existing "runs within its CSP", with no violation on map pages.
- Pins: the centre and the hotel always; stops as plain pins (numbers, routes, arcs and Compare pins are drawn by C3, #241). No pin is a tab stop. Proof: `frontend/src/components/map/pins.test.ts`, "pins from a map widget", "a widget with no places gives no pins and the Europe view", "pins are hidden from screen readers".
- Error state: if the style fails, WebGL is missing, the context is lost, or nothing loads within 10 s, the map shows "The map could not load." with the credit, and the list of places with links stays. A single tile error does not count. Proof: `frontend/src/components/map/status.test.ts`, "style error, no WebGL, context lost and timeout each give the error state" and "a tile error does not"; and `pages.spec.ts`, "the map falls back to the list when the style is refused" (the route aborts the style).
- Empty and not-known states: no centre means the Europe view, with the `NotKnown` line. Proof: `MapWidget.test.tsx`, "not_known shows the missing line and the Europe view".
- Reduced motion: camera moves use `flyTo` without `essential`. Proof: `frontend/src/components/map/camera.test.ts`, "never passes essential: true".
- The map draws in headless Chromium (software WebGL). Proof: `pages.spec.ts`, "the sample trip's map draws a canvas".
- The list is the accessible alternative in every state, and axe finds nothing. Proof: `pages.spec.ts`'s existing accessibility check on `/dev/widgets` and `/trip/sample-lisbon`.
- The pin colours pass 3:1 against Liberty's land and water colours (recorded with the date). Proof: `frontend/src/components/map/contrast.test.ts`.
- The sample trip includes the `map` widget. Proof: `backend/tests/contract/test_samples.py::test_trip_matches_widget_samples` (the kind list is updated).
- A visual check at 390 and 1440 px against the boards. Proof: updated `dev-widgets-map-*.png`, `trip-sample-lisbon-*.png` and `s-sample-lisbon-*.png` (map canvas masked), plus `visual-reviewer` evidence in the PR.

**Files touched:**
- `frontend/package.json`, `frontend/pnpm-lock.yaml`
- new: `frontend/src/components/map/TripMap.tsx`, `style.ts`, `pins.ts`, `status.ts`, `camera.ts`, plus their `*.test.ts(x)` and the recorded Liberty colours file
- `frontend/src/components/widgets/MapWidget.tsx`, `MapWidget.test.tsx`
- `frontend/src/lib/csp.ts`, `csp.test.ts`
- `frontend/e2e/pages.spec.ts`, `headers.spec.ts`, new `frontend/e2e/map.live.spec.ts`, new `frontend/e2e/fixtures/map-style.json`, `frontend/playwright.config.ts` (the software WebGL flag; `@live` left out)
- `frontend/e2e/screenshots/pages.spec.ts/dev-widgets-map-*.png`, `trip-sample-lisbon-*.png`, `s-sample-lisbon-*.png`
- `schemas/samples/trip/sample-lisbon.json`, `backend/tests/contract/test_samples.py`
- `docs/references/third-party.md`, `docs/references/data-sources.md` (the dates re-checked; Liberty's host list), `docs/decisions/README.md` (the agent's calls below), `docs/design/brief.md` or the IA only if a line is needed, `docs/planning/backlog.md`, `docs/planning/status.md`

**Size:** L. **Depends on:** C0a (#239), so the contract is in place (C1 itself draws only the existing `map` fields). **Owner-only?** No. MapLibre is approved (register, 22 Nov 2026), and no CI permission or settings file changes. If the build finds `playwright.config.ts` is template-owned, the change is still allowed, but log it as a `template-candidate`. **Model calls or money?** None. OpenFreeMap is free. The live test makes a few requests, by hand only.

**Agent's calls (defaults; the owner can change them):**
- MapLibre: the newest 6.x past the 7-day cooldown.
- The error timeout is 10 s.
- The attribution is not compact.
- The default view is Europe.
- `poi_transit` stays shown.
- e2e uses a fixture style, plus one `@live` test.
- Map canvases are masked in screenshots.
- `ErrorNote`'s "Try again" is left to #203.
- The board tool stays on 5.24.1 (`noticed`).

---

---

## #166: Build the map-first trip layout

**Goal:** The trip screen opens on the map, as the boards draw it:
- from 1280 px: the chat column, then the map, with the 26rem trip panel over its left;
- below 1280 px: the Chat and Trip tabs, with the trip in a sheet over the map (peek, half, full).

The panel is open at first, × closes it and "Open your trip" opens it again. One-figure facts show as rows.

**Approach:**
- `Workspace` moves its breakpoint from `lg` (1024 px) to 1280 px (`xl`, or a `--breakpoint-trip` token).
- The right side becomes `TripMap` filling the area, with `TripPanel` (the current `Canvas` scroll, its section index and reading-band logic kept) floating over it.
- Below 1280 px, the Trip tab is the map with `TripSheet`. The sheet's three heights move by dragging the handle or by buttons, its top stops above the credit, and the camera `padding` follows the panel or sheet.
- The map follows the section the reading band marks, or the section, pin or stop that was selected. It never moves when new content arrives. Panning by hand pauses the following until the next selection.
- Remove `map` from `PLACE_ORDER`: its list of places moves to the place section.
- The fact rows are not in this issue: the owner chose "Split into own issue", now #242 (C4).
- The shared trip gets the map as a banner at the top, with the hotel shown.
- The working trip shows its Brief section.

**Acceptance criteria and the tests that prove them:**
- At 1280 px and wider, the chat, the map and the 26rem panel sit side by side. At 1279 px, the tabs and the sheet show. Proof: `frontend/e2e/journeys.spec.ts`, "the trip layout switches at 1280 px"; `Workspace.test.tsx` (new), "renders the panel over the map".
- The panel is open at first. × closes it, and "Open your trip" opens it again, with focus handed between them. Proof: `TripPanel.test.tsx`, "× closes and focuses Open your trip" and "Open your trip reopens and focuses ×"; `journeys.spec.ts`, "close and reopen the trip panel with the keyboard".
- The sheet starts at half height. Peek, half and full work by button and by dragging. The sheet never covers the credit. Proof: `TripSheet.test.tsx`, "starts at half", "the buttons step through peek, half and full" and "the full height stops above the credit"; `journeys.spec.ts`, "the phone sheet at 390 px keeps the map credit visible".
- The map follows a scroll or a selection, never new content. A pan by hand pauses it. Proof: `frontend/src/components/map/follow.test.ts`, "follows the marked section", "ignores new content", "a pan by hand pauses until the next selection".
- The camera padding keeps the view clear of the panel or sheet. Proof: `follow.test.ts`, "padding equals the panel width on wide screens and the sheet height on phones".
- There is no `map` card in the panel, and the places list sits in the place section. Proof: `frontend/src/components/trip/sections.test.ts` (new), "PLACE_ORDER has no map"; `TripSections` test, "the place section lists the map's places".
- The shared trip shows the map banner with the home airport and the hotel, like the traveller's own view. Proof: `SharedTrip.test.tsx`, "shows the map banner and the hotel". The arc waits for #115.
- A working trip shows its Brief in the panel, and the map shows the Europe view. Proof: `frontend/src/app/trip/[tripId]/page.test.tsx`, "a working trip with a brief shows the Brief section over the map".
- The section index sits at the top of the panel and scrolls sideways on the sheet. Proof: the existing `SectionIndex.test.tsx` and `Canvas.test.tsx`, moved to `TripPanel`.
- Accessibility, CSP and screen fit on every trip page. Proof: `pages.spec.ts`'s existing checks, with updated screenshots for `trip-*`, `s-sample-lisbon-*` and `trip-working-*`, plus `visual-reviewer` evidence at 390, 768, 1024, 1280 and 1440 px against `boards/map-first.html`, `trip-lisbon.html` and `stay-days.html`.

**Files touched:**
- `frontend/src/components/trip/Workspace.tsx`, new `Workspace.test.tsx`, `sections.tsx`, new `sections.test.ts`, `TripSections.tsx`, `SharedTrip.tsx`, `SharedTrip.test.tsx`
- `frontend/src/components/layout/PhoneTabs.tsx` and its test, `Canvas.tsx` and its test (becomes `TripPanel.tsx`; the old file is removed), new `TripSheet.tsx` and its test, `SectionIndex.tsx`, `TripStrip.tsx` if its "View trip" target changes
- `frontend/src/components/map/follow.ts` and its test (new), `TripMap.tsx` (padding and follow hooks)
- `frontend/src/app/trip/[tripId]/page.tsx` and its test, `frontend/src/app/s/[shareId]/page.tsx` and its test, `frontend/src/app/globals.css`
- `frontend/e2e/journeys.spec.ts`, `pages.spec.ts`, and the screenshots `trip-*`, `s-sample-lisbon-*`, `trip-working-*` (and `home-*` if the shared top bar shifts)
- `docs/decisions/README.md`, `docs/planning/backlog.md`, `docs/planning/status.md`

**Size:** L (about a day, without the rows). **Depends on:** #93 (C1). **Owner-only?** No. **Model calls or money?** None.

**Agent's calls (defaults):**
- The sheet is built by hand, with no drawer package.
- The Brief shows for working trips.
- The welcome page keeps its illustration, with no map.
- `public_holidays` and `time_difference` stay where they are until the step 3 plan.
- The shared banner is a non-interactive map with the list below.

---

---

## C3: #241 `[131]` Map marks

**Goal:** the map draws the marks the contract now carries: the flight arc, a pin for each compared place, and each day's numbered stops joined by a line.

**Approach:**
- New `frontend/src/components/map/marks/*` (pure functions tested in Vitest with `maplibre-gl` mocked): the dashed arc with the plane, flying once and not at all under reduced motion; faint and solid arcs on Compare (one solid after the traveller picks, the others faint); round Compare pins (photo pins wait for step 3); numbered day pins in list order with a route line per day (a day with fewer than 2 positioned stops has no line); captions.
- Stops with no position are listed as "Not on the map: this stop has no single position" (board state 6); a route that is `null` draws no arc and the existing `origin` and `destination` text still shows.
- The arc and the routes also appear as text in the panel (`TripSections.tsx`), because the map is never the only way to read them.
- The arc is labelled as a symbol, "the line is not the flight path" (spec rule 1). Data comes from the contract fields of C0a; until steps 4 and 5 fill them, only the sample trip draws marks, labelled "Sample".
- The solid arc after a choice follows the panel's section (C2's `follow.ts`).

**Acceptance criteria and tests** (names to confirm when building):
- A `null` route draws no arc and keeps the text: `marks/arcs.test.ts::a null route draws no arc`.
- Compare draws one arc per card with a route; after a pick, one is solid and the others faint: `marks/arcs.test.ts::one solid arc after the pick, the others faint`.
- The plane flies once; under reduced motion it does not fly: `marks/plane.test.ts::the plane flies once`, `::reduced motion shows no flight`.
- Day pins are numbered in list order and joined by a line; a day with under 2 positioned stops has no line; a stop with no position is listed as not on the map: `marks/routes.test.ts::numbered pins in list order`, `::fewer than two positioned stops draws no line`, `::a stop without a position is listed, not pinned`.
- The panel carries the arc and the routes as text: `TripSections.test.tsx::the arc and routes are in the panel as text`.
- Pins stay `aria-hidden`, no mark is a tab stop, and axe finds nothing: `frontend/e2e/pages.spec.ts` (existing checks, plus `the sample trip draws its arc and day routes`).
- Updated trip screenshots (map canvas masked), checked by `visual-reviewer` at 390 and 1440 px against `boards/map-first.html`.

**Files touched:** new `frontend/src/components/map/marks/*` and their tests; `frontend/src/components/map/TripMap.tsx`; `frontend/src/components/trip/TripSections.tsx` (the text alternative); `frontend/e2e/pages.spec.ts`; the trip screenshots (`trip-*`, `s-sample-lisbon-*`).

**Size:** M to L. **Depends on:** C2 (#166), because the solid arc follows the panel's section; C0a (#239). **Owner-only?** No. **Model calls or money?** None.

## C4: #242 `[132]` Fact rows

**Goal:** one-figure facts show as rows in the trip panel, as the boards draw them, made by rearranging and not rewording (register, 29 Nov 2026).

**Decided (owner, 9 Dec 2026):** "Split into own issue (Recommended)": the rows are not part of #166.

**Approach:** a new `FactRow.tsx` (label on the left, the figure with its source label on the right), and a row variant for `cost_estimate`, `advice_card`, `money`, `daylight` and the weather headline of `climate_chart`. The row variant shows only in the trip panel; the chat's compact cards and the shared page keep their cards. No wording changes, and a missing figure still shows "Not known", never zero.

**Acceptance criteria and tests:**
- Each widget's row variant keeps the figure and its source label: `CostEstimate.test.tsx`, `AdviceCard.test.tsx`, `Money.test.tsx`, `Daylight.test.tsx`, `ClimateChart.test.tsx`, each "row variant keeps the figure and its source label".
- The shared page keeps cards: `SharedTrip.test.tsx::the shared page keeps cards`.
- The chat's compact cards keep their cards: the existing widget tests in the chat, unchanged.
- A missing figure shows Not known in a row, never zero: `FactRow.test.tsx::a missing figure shows Not known`.
- Accessibility, CSP and screen fit on every trip page: `pages.spec.ts` existing checks, updated screenshots, `visual-reviewer` evidence at 390, 768, 1024, 1280 and 1440 px.

**Files touched:** `widgets/CostEstimate.tsx`, `AdviceCard.tsx`, `Money.tsx`, `Daylight.tsx`, `ClimateChart.tsx`, new `widgets/FactRow.tsx`, their tests, `trip/TripSections.tsx`, the trip screenshots.

**Size:** M. **Depends on:** C3 (#241) (shares `TripSections.tsx` and the trip screenshots), and batch B's widget tickets #89, #108, #114 and #64 (they edit the same widget files). **Owner-only?** No. **Model calls or money?** None.

---

## Close any issue?

No. Neither issue is done: `MapWidget.tsx` says "No map library is installed yet", and `Workspace.tsx` still splits the columns at `lg` (1024 px).

---

## Decided (owner, 9 Dec 2026)

- **Scope.** Decided (owner, 9 Dec 2026): "A: step 2 leftovers (Recommended), B: widgets and contract (Recommended), C: map, D: template upstreams" (all four batches).
- **What the map draws now (#93, #166).** Decided (owner, 9 Dec 2026): "Add the contract fields now". This was not the recommendation: the agent recommended "Base map now, rest later (Recommended)". The consequence is C0a and C0b before the map, and C3 for the marks.
- **Map privacy (#93).** Decided (owner, 9 Dec 2026): "Accept, name it in notice (Recommended)". #48 now names OpenFreeMap (a line added to its scope).
- **Fact rows (#166).** Decided (owner, 9 Dec 2026): "Split into own issue (Recommended)", now #242 (C4).
- **The map fields.** Decided (owner, 9 Dec 2026): "Approve all five (Recommended)", now #239 (C0a).
- **The cheapest-day strip.** Decided (owner, 9 Dec 2026): "Leave it to step 4 (Recommended)", with #115.
- **The airport source.** Decided (owner, 9 Dec 2026): "Approve OurAirports (Recommended)", now #240 (C0b).
- **Where place positions go.** Decided (owner, 9 Dec 2026): "In places.json (Recommended)", now #240 (C0b).
- **Agent's call (changes the draft):** C0a does not add the `map` widget to the sample trip; C1 does. The contract draft had it in C0a, but adding the widget changes the trip screenshots, and C0a must stay clear of them so it can build beside a website ticket.

## Build order and pairing

Inside this batch:

- **C0a and C0b may build together** (no shared file besides the handover files). In the cross-batch order they do not, because each has a different partner: C0a pairs with #182 and needs #89 merged; C0b needs #34 merged and pairs with #64.
- **C1, C2, C3 and C4 run one at a time, in that order.** They share `TripMap.tsx`, the trip page, `TripSections.tsx`, the e2e specs and the trip screenshots (C2 touches nearly every trip page screenshot). While one of them builds, no other batch edits `TripMap.tsx`, `TripSections.tsx`, the trip pages or the `trip-*` and `s-sample-lisbon-*` screenshots.
- **C1 waits for C0a.** C2 waits for C1. C3 waits for C2. C4 waits for C3 and for batch B's widget tickets.
- Tickets that may pair with C1 to C4 from other batches share none of those files: the D template PRs (other repositories) and #80. #80 does have frontend files: `PublicHolidays.tsx`, its test, `schema.d.ts` and its gallery screenshot (`dev-widgets-public-holidays-*`). None of them is a file that C3 (#241) changes (C3 edits `map/marks/*`, `TripMap.tsx`, `TripSections.tsx`, `pages.spec.ts` and the trip screenshots), which is why #80 pairs with C3 in round 10. The sample trip has no `public_holidays` widget, so the trip screenshots do not show it.

### Cross-batch build order (all four batches)

Two tickets at most build at once (decision 0021), and only when their files are different. Rounds are an order, not a timetable: a round starts when the tickets it depends on have merged. Heavy checks run one at a time and merges are one at a time.

| Round | Slot 1 | Slot 2 |
|---|---|---|
| 1 | B #89 (website widgets, L) | A #235 (runner estimate, `backend/src/app/evals`, `chat/run.py`) |
| 2 | B #108 (widget polish) | B #34 (currency source: tools, data, `sources/currency.py`) |
| 3 | B #182 (samples: text before widgets) | C C0a #239 (map contract fields) |
| 4 | B #114 (place widgets' contract fields) | A #236 (classifier prompt, cassettes, evaluation rerun) |
| 5 | B #64 (pounds-only money card) | C C0b #240 (airport and place positions data) |
| 6 | B #203 ("Try again"), alone | (none: it and #64 both change the money gallery screenshots) |
| 7 | B #184 (quick answers, `quick_answers`) | D1 base template PR |
| 8 | C C1 #93 (MapLibre base map) | D2 FastAPI template PR |
| 9 | C C2 #166 (map-first layout) | D3 Next.js template PR |
| 10 | C C3 #241 (map marks) | B #80 (holidays adapter) |
| 11 | C C4 #242 (fact rows) | A #179 (`record-llm` scope) |
| 12 | D4 Layover docs and chore group (#110, #109, #161, #76) | D5 #160 Layover part |
| 13 | D6 #72 (`third-party.md` check) | D7 #91 drift record |
| 14 | D8 copier update into Layover, alone, merged by the owner | (none) |

Why this order, and the file overlaps it avoids:

- **One serial lane for the website and the contract.** B's website tickets (#89, #108, #203, #114, #64, #184) and C's tickets C1 to C4 all edit widget components, `Widget.tsx`, `schema.d.ts` or the gallery and trip screenshots (`frontend/e2e/screenshots/`). They never run together. C1 to C4 come after #184 so that `MapWidget.tsx`, `Money.tsx`, `Daylight.tsx`, `ClimateChart.tsx`, `CostEstimate.tsx` and `AdviceCard.tsx` are not edited by two tickets in turn without a merge between.
- **Contract tickets never pair with each other.** #114, #64, #184, #80 and C0a all regenerate `schemas/**` and `schema.d.ts`, and edit `backend/tests/contract/test_widgets.py` or `test_samples.py`. C0a also edits the `comparison_table` samples that #89 edits, so it waits for #89. C0a pairs only with #182 (no contract files). #80 pairs only with a website-only ticket (C3). #203 runs alone, after #64: both change the money gallery screenshots (the money error state shows "Try again").
- **#34 before C0b.** Both edit `docs/references/data-sources.md`. #34 also has to merge before #114 (it needs the currency lookup).
- **#235 before #236, and both before #184 merges.** #236's rerun writes `docs/evaluations/reports/build-2-cases.md` and needs the runner fix. It runs before #184 so that the quick-answers change cannot move a score in the rerun.
- **#235 against B.** #235 edits `backend/src/app/chat/run.py`. #182 reads `reply_events` in that file but changes only tests, a docstring in `contract/chat.py` and samples, so they don't overlap. If #182's builder finds that `chat/run.py` must change, it waits for #235 to merge.
- **#72 against #93.** Both touch `docs/references/third-party.md` (C1 adds a MapLibre row), so #72 comes after C1.
- **D's Layover tickets** touch `AGENTS.md`, `.github/dependabot.yml`, `backend/pyproject.toml` (comments), `.claude/rules/fastapi.md`, `backend/tests/evals/conftest.py` (the same folder as #235's `test_runner.py`, a different file), `backend/src/app/limits.py`, `problems.py` and `tools/`. No other batch edits these files. #72's check may add a target in `mk/*.mk`: it must not edit `mk/agents.mk` if #235 changed it (they are in different rounds).
- **Template PRs (D1 to D3)** are in other repositories, so they share no Layover file. They sit in rounds 7 to 9 so that the owner can merge them (and their release PRs) while the other tickets build. The agent never merges there.
- **The copier update (D8)** touches template-owned files all over the repository, so it runs alone and last, after every other PR has merged and the owner has merged and released the template PRs. The owner merges it (it brings `.claude/hooks/` changes).
