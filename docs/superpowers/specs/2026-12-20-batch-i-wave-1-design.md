# Batch I, wave 1: finish what is shown (design)

Agreed with the owner on 20 Dec 2026, in prompt windows. Wave 2 (#369, a working trip's panel filling from the chat) gets its own design and data contract after this wave merges.

## Intent

The owner's goal for this batch: "Finish what's shown (Recommended)". The pages built in batches G and H (the header, "How it works", Explore, Near me, the loading states, the trip panel) have known gaps from their reviews. Close those gaps before step 3 adds new capability, so what a traveller already sees is complete and correct.

## Goals

- Fix the seven `noticed` gaps in scope (#386, #387, #388, #389, #393, #395, #378).
- Build the owner's answers to #383 (Near me range) and #376 (saved Live values).
- Keep every rule in `AGENTS.md` and `.claude/rules/product-integrity.md` (decision 0011).

## Non-goals

- #369 (the panel fills from the chat): wave 2, its own design.
- #381 (production refuses to start with redaction off): build step 7, before going public.
- P6c (Ticketmaster events): waits for Ticketmaster to approve the access request (pending since 20 Dec 2026).
- Step 3's own build (the research agent): its design session follows this batch.
- New wording beyond what a fix needs. New wording joins the owner's copy review.

## Anti-goals

- A loading or "Cached" state that shows a figure, a zero or a clean result where data is missing (rule 4).
- A label that hides how old a value is with no way for a touch or keyboard user to reach it.
- A fix that silences a check instead of fixing the cause.

## The owner's answers (20 Dec 2026)

| Question | Answer, in the owner's words | What it means |
|---|---|---|
| Batch goal | "Finish what's shown (Recommended)" | This scope |
| How to run | "Two waves (Recommended)" | Wave 1 now; #369 in wave 2 with its own design |
| #376, a saved Live value read back later | "Your answer: tooltip only" (the owner's own answer of 15 Dec 2026: "Just live and cached maybe a tooltip over it to then say the days") | The label says "Cached"; the age is in a tooltip that opens on hover, tap and keyboard focus. Needs decision record 0025 amending 0011 rule 2, and an exception to the brief's rule that a label is never only in a tooltip |
| #383, Near me range | "Widen to 50 km (Recommended)" | `NEAR_ME_MAX_KM` 25 → 50 |
| #369, advice card | "Yes, match on country (Recommended)" | For wave 2: "Add to trip" offers a travel advice card when the trip's chosen place is in that country |
| #369, how facts reach the panel | "Automatic for the trip (Recommended)" | For wave 2: once a place is confirmed, the agent's cards about it fill the panel's sections; side answers stay in the chat unless pinned |
| #376, which Cached labels use the tooltip | "Every Cached label (Recommended)" | One style everywhere: the chat, the trip panel, Explore, the shared trip page and the `/how-it-works` sample |
| #395, Valletta (under the 15,000 floor) | "Keep capitals (Recommended)" | A national capital stays on the place list whatever its population; decision record amending 0020 and 0023 |
| #389, the switcher on phones | "Hide everywhere on phones" | Below 640 px the Plan \| Explore switcher is hidden on every page that uses `SiteHeader` |

## Approaches considered

1. **Two waves (chosen).** Wave 1 builds the six fix PRs and #376, unattended, up to three at once ([0024](../../decisions/0024-three-builds-on-the-mac.md)). #369 gets its own design and data contract in wave 2. It keeps each wave to about seven Codex reviews, under the usage limit that stopped reviews on 17 Dec 2026, and gives #369 a proper design.
2. **One batch.** Plan #369 now as well and build nine PRs. Fewer sessions, but #369 would be designed in a hurry, and nine PRs plus re-reviews risk Codex's limit again.
3. **One at a time, attended.** Most control, slowest, and needs the owner for every merge.

## The pull requests

Each PR follows "How work flows" in `AGENTS.md`: an issue, test first, `make check-fast`, a pre-push review, `@codex review`, and a merge under "When merging". UI PRs get before-and-after screenshots and the `visual-reviewer`.

### PR 1: header focus and phone switcher (#388, #389)

- The "+ Plan a trip" pill's focus outline uses the focus-ring token with a 2 px offset, as other links do, in both themes (#388).
- Below 640 px (`sm`), the Plan | Explore switcher is hidden on every page that uses `SiteHeader` (Welcome, Explore, How it works, Privacy, not-found and error), as the owner chose (#389). This departs from the Welcome and Explore designs, which show it at 390 px; the builder notes that in the PR and updates the design notes it contradicts.
- My call: on a phone, Explore stays reachable from each page without the switcher (for example a link in the page or the footer). The builder lists the route for each page in the PR; a page with no route to Explore on a phone is a gap to fix in this PR, with any new wording going to the copy review.
- Tests: an end-to-end check that the focused pill's outline meets 3:1 against the page in light and dark; screenshots at 390 px with no switcher on each page; at 640 px and wider the switcher still shows.
- My call: one PR, because both change the shared header.

### PR 2: "How it works" sources and the failed-map list name (#386, #387)

- `SOURCES` in `frontend/src/app/how-it-works/content.ts` gains each source in `docs/references/data-sources.md` whose data travellers see today. The builder lists each candidate (ISO 4217 by SIX, Overpass.ch, the FSA food hygiene ratings, Wikidata) with "shown to travellers: yes or no" and adds only the yes ones; the count line follows `SOURCES.length` as now (#386).
- `TripMap` takes the failed-map list's accessible name from its caller: the visitor's trip keeps "Places from your trip"; the sample on `/how-it-works` and a shared trip get their own name (#387). New wording goes to the copy review.
- Tests: `content.ts` against the data sources list for the chosen rows; `TripMap.test.tsx` for each caller's name.

### PR 3: national capitals in the place list (#395)

- First confirm the cause: Valletta's population on Wikidata against `MIN_POPULATION = 15000` in `tools/refresh_places.py` (decisions 0020 and 0023). If the cause is something else, stop and report.
- The owner's rule: a national capital (Wikidata "capital of" a sovereign state) stays on the list whatever its population. A decision record (0026) amends 0020 and 0023 with the owner's words. The refreshed `backend/src/app/data/places.json` keeps its source and date, and the PR lists every capital the rule adds.
- The same list drives web search queries (decision [0019](../../decisions/0019-web-search-place-and-topic.md)), so the added capitals become searchable too; "Near me" reads every place inside its British Isles box (`tools/build_near_me_towns.py`), so its town list is rebuilt, but a non-UK row only means "abroad" and nothing changes in effect (corrected 21 Dec 2026, decision 0026).
- The Explore landing's fourth chip goes back to Valletta, as the design review shows, if `/explore/valletta` now opens.
- Tests: `tools/test_refresh_places.py` with a capital under 15,000 kept and a non-capital under 15,000 still dropped; the Explore page test for the chip.
- Media and data: no new source; the refreshed list keeps its source and date.

### PR 4: Near me to 50 km (#383)

- `NEAR_ME_MAX_KM` 25 → 50 in `frontend/src/lib/nearMe/`.
- Tests: the limit test cites the owner's answer of 20 Dec 2026; hand-worked distances (haversine, working shown) for a point about 40 km from a listed town (found) and about 91 km (not found). The `/privacy` page and any copy that names 25 km change with it (pre-flight check).

### PR 5: loading heights for the other widgets (#393)

- Each of the nine widgets in #393's table (`cost_estimate`, `fare_list`, `climate_chart`, `hotel_list`, `transport_route`, `itinerary_day`, `web_results`, `choices`, `booking_approval`), and the issue's other points (a fact row with two or more source labels, a climate row with no months), gets a loading placeholder that keeps the height of its filled state, as P5b did for fact rows and compared-place cards.
- Placeholders show no figures (rule 4) and the shimmer stops under reduced motion.
- Tests: the widget gallery's end-to-end check that loading and filled heights match within a stated tolerance at 390 and 1440 px.

### PR 6: loading cards read once in the chat (#378)

- Inside the chat log (`role="log"`), a loading placeholder is not its own live region, so a screen reader reads a streamed card once. In the trip panel, outside the log, it keeps `role="status"`, so the panel still announces it.
- Tests: role checks for each placeholder inside and outside the log (`WidgetFrame`, `Choices`, `FactRow`, `ComparisonTable`).
- Waits for PR 5: the same components.

### PR 7: saved Live values show as Cached (#376)

- The owner chose one style for every Cached label. `SourceLabel` shows "Cached" as the word only, everywhere it appears: the chat, the trip panel, Explore (whose server already turns stored Live values into Cached, `backend/src/app/explore/cache.py`), the shared trip page and the `/how-it-works` sample.
- A widget saved with a `live` source label is shown as "Cached" when it is read back: `frontend/src/lib/trips.ts` (`toChatMessages`), the trip panel's pinned cards, the shared trip page (which today adds "Live, as of {date}") and the sample trip (`schemas/samples/trip/sample-lisbon.json`, 18 Live labels captured on 18 Nov 2026). Its age, in today's wording ("3 days old", "less than a day old", "data released {date}", "downloaded {date}", "age not known"), is in a tooltip that opens on hover, on tap and on keyboard focus, and is the label's accessible description, so screen readers read it.
- A value captured today still shows its age in the tooltip. A value with no capture time never shows a made-up age: the tooltip says the age is not known (rule 4).
- Every existing inline age ("3 days old", "data released {date}", "age not known") moves into the tooltip with the same wording.
- Decision record 0025 amends 0011 rule 2 ("Cached (with its age)": the age sits in an accessible tooltip on the label, for every Cached label), with the owner's words and the brief's tooltip rule named as the exception. `.claude/rules/product-integrity.md` row 2 changes with it.
- Tests: `SourceLabel.test.tsx` and the read-back path for live → cached, the age text worked out by hand from a fixed clock, and the no-capture-time case; an end-to-end test that opens the tooltip by tap at 390 px and by keyboard.

## Running the wave

- Unattended on the owner's Mac, up to three builds at once, merges one at a time ([0021](../../decisions/0021-batches-two-in-parallel.md), [0024](../../decisions/0024-three-builds-on-the-mac.md)).
- My call on order: PRs 1, 3 and 4 first (no shared files); then 2, 5 and 7; then 6 after 5 merges.
- Each PR moves its board card and updates `backlog.md` and `status.md`.

## Left to the builder

- The exact focus-ring and phone header details, from the batch G design.
- The tolerance for "same height" in PR 5, stated in the test.
- The tooltip component in PR 7: reuse one if the website has one; any new dependency stops for the owner (rule 3).
