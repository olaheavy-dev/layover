# Batch G: the approved redesign pages: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan PR by PR. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): each PR gets a fresh subagent, its own worktree and branch, and follows "How work flows" in `AGENTS.md`. Nothing here is built until the owner has agreed this plan and answered the "Questions for the owner".

**Goal:** Build the four approved Studio & Map designs (Page 1 Welcome v2, Page 2 Working trip, 3b inline chat widgets, Page 3 Shared trip) in nine pull requests (eight planned, plus 3c from the owner's answer to N4), without dropping any feature the website has today, and fold the old map tickets (#93, #166, #241, #242) into Page 2.

**Architecture:** Page 1 PR 1 lands every shared piece first, alone: the Studio & Map tokens (including the tokens Pages 2, 3 and 3b need, so later PRs never edit `tokens.css`), `maplibre-gl`, the CSP, a reusable map core (`BaseMap`), a header with slots (`SiteHeader`) and the composer (`Composer`). Page 2 then builds on them in four PRs (frame and map, panel and sheet, fact rows, map marks), 3b restyles the chat widgets' shared frame and the seven designed widgets, Page 3 rebuilds the shared trip from the Page 2 parts, and Page 1 PR 3 adds "Near me" and `/privacy` last.

**Tech Stack:** Next.js 16 (App Router), React, Tailwind v4 over `frontend/src/styles/tokens.css`, `lucide-react` 1.77.0, `maplibre-gl` 6.x (approved 13 Dec 2026), Vitest and Testing Library, Playwright with axe; FastAPI contract samples (pytest); `tools/` scripts (standard-library Python).

**Spec:** `docs/design/design-direction.md`; `docs/design/reviews/welcome/review.md` (v2), `working-trip/review.md`, `shared-trip/review.md`, `chat-widgets/review.md`, each with its `assets/after-*.webp` renders. The Page 1 tasks are in [2026-12-13-page1-welcome-v2.md](2026-12-13-page1-welcome-v2.md) (PR 1 and PR 3; updated by this plan). The map tickets' earlier plan is [2026-12-09-batch-c-map.md](2026-12-09-batch-c-map.md): its design review, external facts and agent's calls still hold unless this plan says otherwise. Issues: #296 (epic), #297, #302, #313, #93, #166, #241, #242. Decisions: 0011, 0017, 0022, 0023, and the register lines of 22 Nov, 29 Nov, 9 Dec and 13 Dec 2026.

## Global Constraints

- **Product integrity (decision 0011, `.claude/rules/product-integrity.md`).** Every outside value keeps a visible source label (Live, Cached with its age, Fallback, Unavailable; web search results only: "From a web search, not checked by Layover" with the retrieval date). Missing data shows "Not known", never `0`, never "closed", never "none". Copy never calls a place "safe" (`tools/check_copy.py`). FCDO advice always links to the FCDO page and shows its update date. No figure is typed by hand: every figure on screen comes from the contract (sample or live) through tested code. A render's figure is a picture, never a source.
- **No existing test is deleted or weakened to fit a design** (owner, 13 Dec 2026: "be careful that the redesigns are not dropping any features"). A test may be renamed or moved when its component moves, keeping every assertion. Each PR description lists every test it changes, with the reason. A feature is removed only after the owner's recorded answer (register line); until then the plan's default is **keep**.
- **Feature parity.** Each PR's slice of the "Feature parity" table below holds at merge, shown by the named tests and by the visual review. A feature with no named test gets one in the PR that touches it.
- **WCAG 2.2 AA in both themes.** Text tokens at least 4.5:1 and control borders, focus rings and chart marks at least 3:1 on every background (`tools/check_contrast.py`, in `make check`); axe in `pages.spec.ts` on every page; every button, link, tab and input at least 44 × 44 px (`--target-min: 2.75rem`).
- **Contrast risk (found by the Page 1 plan, 13 Dec 2026).** Several approved tints fail 4.5:1 when mixed from `--color-highlight`: with the highlight mix, 13 text-on-tint pairs fail (for example dark `--color-text-secondary` on `--tint-surface-chart-band`, 3.66:1). The fix, in PR 1, mixes every `--tint-surface-*` from `--color-text-primary` instead (values in the Page 1 plan, Task 1.1). Any new tinted surface in a later PR (3b's notice pills, Page 2's folded strips) uses an existing rebased tint; none is added outside PR 1. Also: the light highlight `#D97706` is 2.89:1 on `--color-bg-primary`, 3.19:1 on `--color-bg-secondary` and 2.65:1 on `--color-bg-tertiary` (worked with the WCAG formula, 13 Dec 2026), so a highlight mark (the active index underline, the chosen-place border, the active pin ring) is never the only cue: it always comes with bold text, `aria-current` or words ("Chosen").
- **Logo guardrail.** The S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` is never edited; only `--logo-ink` and `--logo-sun` change. `Logo.test.tsx` (PR 1) pins its paths.
- **Lucide icons only** (`lucide-react` 1.77.0). Check every name in `node_modules/lucide-react` on the build day (1.77.0 renamed some: `circle-help` is `circle-question-mark`, `shield-alert` is `shield-exclamation-point`). No illustration on `/` or `/trip/[tripId]`.
- **Reduced motion.** Motion is 150 to 250 ms with `cubic-bezier(0.2, 0.8, 0.2, 1)`, CSS only, through `motion-ok:` classes (a custom Tailwind variant for `prefers-reduced-motion: no-preference`, used instead of Tailwind's own `motion-safe:` because `tools/check_copy.py` reads the word "safe" in any `.ts` or `.tsx` file) and duration tokens that become `0ms` under `prefers-reduced-motion: reduce`. Map camera moves use `flyTo` without `essential: true`. The plane flies once in under 5 s and starts at its end under reduced motion.
- **No new dependency beyond `maplibre-gl`.** PR 1 installs it (newest 6.x at least 7 days old on the build day, pinned exactly, with its `docs/references/third-party.md` row). Any other package, including a drawer or bottom-sheet package, stops the build and goes to the owner.
- **Media register.** Any image committed (a photo, an icon file, an illustration) is recorded in `docs/assets/README.md` before the commit (`tools/check_boards.py`). Generated screenshots in `frontend/e2e/screenshots/` are exempt.
- **Live services stay out of the merge check.** Every Playwright test routes `https://tiles.openfreemap.org/**` to the fixture style (PR 1's `e2e/fixtures.ts`); real-style tests are tagged `@live`.
- **Approved wording.** Copy from the approved reviews is used as written. Where a render's words differ from a shipped widget's copy, the widget's copy stays (register, 29 Nov 2026: rows "rearrange, not reword"), unless a question below says otherwise. New traveller-facing wording goes to the owner's copy review, listed in the PR.
- **British English. Conventional Commits. No `Co-Authored-By` or "generated with" lines** in commits or PR descriptions.
- **Checks.** `make check-fast` before every push; CI runs `make check`. Heavy jobs (`make check-fast` with browser tests, `make screenshots-frontend`, Docker builds) run one at a time across the two slots. Screenshots are regenerated only with `make screenshots-frontend` (Playwright's Linux image), never by another route.
- **Reviews.** Every PR: fresh-context Opus review under "Code Review Rules", `code-security-reviewer`, `visual-reviewer` at 390, 768, 1024 and 1440 px in light and dark against the renders, before-and-after screenshots in the PR, then `@codex review`. Merge only under "When merging", one at a time, never `gh pr merge --auto`.
- **Owner-only:** no PR in this batch changes `.claude/settings.json`, `.claude/hooks/`, rulesets or CI permissions. If one finds it must, it stops and asks.

## Review Focus

1. **The map does not load on a trip page** (no WebGL, the style blocked, slow, a lost context). The panel or sheet stays usable, the places list stays as the accessible alternative, and the static credit shows. Test: G2a, `TripMap.test.tsx`, "keeps the places list and the credit when the map fails".
2. **A working trip with only a brief** (no place, no positions, no facts). The map shows the Europe view with no pins, the panel shows only Brief, the switcher shows no "0 ready" badge, and the peek bar never says "0 facts ready". Test: G2a, `Workspace.test.tsx`, "a trip with no facts shows no ready badge"; G2b, `TripSheet.test.tsx`, "the peek bar of a trip with no facts names only the trip".
3. **A shared trip without the opt-in.** No budget, traveller count or "under/over budget" line anywhere: brief strip, key facts rows, map captions; and a share with no `as_of` shows no invented date. Test: Page 3, `SharedTrip.test.tsx`, "leaves budget and travellers out of every part of the dossier" and "shows no date anywhere when asOf is missing".
4. **A long trip name on a phone** ("A weekend in Newcastle upon Tyne, March"). The trip header wraps or clamps without sideways scroll and keeps Share and New trip at 44 px. Test: G2a, `journeys.spec.ts`, "a long trip name stays within 390 px".
5. **The phone sheet and the keyboard.** The sheet's heights change by buttons as well as by dragging, focus is never trapped under the sheet, and the full height never covers the map credit. Test: G2b, `TripSheet.test.tsx`, "the buttons step through peek, half and full" and `journeys.spec.ts`, "the phone sheet at 390 px keeps the map credit visible".

---

## Feature parity

Owner, 13 Dec 2026: "be careful that the redesigns are not dropping any features". This inventory comes from the code (`frontend/src/app/**`, `frontend/src/components/**`, `frontend/src/lib/**`), `docs/design/information-architecture.md`, the brief's "Component inventory" and "Widget states" tables, the widget samples (`schemas/samples/widgets/*/`) and the unit and e2e tests, read on 13 Dec 2026. **96 features** are listed: 21 routes and page states, 22 widget kinds (107 sample states between them), 23 controls, 18 honesty elements, 10 accessibility behaviours and 2 gallery features.

Columns: what the website does today; where it lives in the redesign ("not drawn" means no approved render shows it, and the default is **keep as now**, see the questions); the PR that keeps it; the test that proves it (an existing test kept, or "new:" a test that PR adds).

Not in the inventory because the website does not have them today: a skip link, "Jump to latest", the compact widget cards in the chat below 1280 px, the cheapest-day strip and photo pins (the brief lists them; none is built). The limit-reached notice exists only as a component shown in the gallery; no route shows it yet.

### Routes and page states

| ID | Feature today | Where in the redesign | PR | Test |
|---|---|---|---|---|
| R01 | Welcome `/`: one h1 "Where to next?", example prompts, message box | Page 1 v2, studio column | PR 1 | `page.test.tsx`, "has one main heading, the welcome question"; `journeys.spec.ts`, "the welcome screen has the chat and the empty canvas" is replaced by "the welcome screen has the composer, the four examples and the map" (approved v2: the h1 check stays; Edinburgh in place of Porto; no Trip tab click; the map card's text in place of the empty canvas's honesty line; listed in the PR as changed) |
| R02 | Welcome: the empty canvas with the honesty line and "How Layover works" link | Replaced by the approved map card ("Your trip builds on the map", legend, "How Layover works →"); Page 1 v2 approval (register, 13 Dec 2026) is the recorded answer | PR 1 | `page.test.tsx`, "shows the chat, the empty canvas with the honesty line, and no sample label" becomes "shows the composer, the map card with the honesty line and How Layover works, and no sample label" (listed in the PR as changed) |
| R03 | Welcome opens on Chat, no Chat/Trip tabs needed before a trip; no Share or trip name | Page 1 v2 drops the empty Trip tab (approved) | PR 1 | `page.test.tsx`, "has no Share trip or trip name on the welcome screen"; new: `welcome.spec.ts`, "shows no Chat or Trip tab on the welcome page" (replaces "opens on the Chat tab", listed in the PR) |
| R04 | After a first message on `/`: the conversation stays on `/`; a declined first message stays put | Per the owner's answer to Question 4 (recommended: the chat column pattern Page 2 draws, which is drawn only on a trip page) | PR 1 | `journeys.spec.ts`, "a declined first message stays on the welcome page"; `ConnectedChat.test.tsx`, "a declined first message creates no trip and stays put"; new: `welcome.spec.ts`, "a declined message keeps the composer on screen at every width" |
| R05 | A first message that makes a trip opens `/trip/{id}` | Page 1 → Page 2 | PR 1 | `journeys.spec.ts`, "a trip request opens its own trip page, with the conversation"; `ConnectedChat.test.tsx`, "tells the page about a new trip once its first run has finished" |
| R06 | Sample trip `/trip/sample-lisbon`, labelled sample, one h1, opens on Trip tab on a phone | Page 2 | G2a | `trip/[tripId]/page.test.tsx`, "shows the sample trip with the Sample trip label and one h1", "opens on the Trip tab, because there is a trip to show"; `journeys.spec.ts`, "/trip/sample-lisbon opens the Trip tab on a phone" |
| R07 | Working trip: saved messages and brief, chat connected | Page 2 chat column and panel | G2a, G2b | `page.test.tsx`, "shows the saved messages and the brief, with the chat connected, and one h1"; `pages.spec.ts`, "/trip/{id}, a working trip, is accessible…" |
| R08 | Working trip with no brief yet is still named | Page 2 header | G2a | `page.test.tsx`, "names a trip with no brief yet" |
| R09 | One stored card that no longer loads shows `unloadable`, the rest of the trip loads | Panel section (not drawn) | G2b | `page.test.tsx`, "shows an unloadable widget from the API with the owner…" |
| R10 | Unknown trip id or missing trip → 404 "link not found" page with Plan a new trip and How Layover works | Not redesigned yet (Page 5); tokens only | PR 1 | `not-found.test.tsx` (both tests); `journeys.spec.ts`, "answers 404 with the link-not-found page"; `page.test.tsx`, "rejects any other id as not found", "is not found when the backend has no such trip" |
| R11 | API failure → error page with Try again | Not redesigned yet (Page 5); tokens only | PR 1 | `error-message.test.tsx` (all four); `page.test.tsx`, "fails when the API cannot give the sample trip…" (trip and shared) |
| R12 | Global error page | Not redesigned yet (Page 5); tokens only | PR 1 | none today; new: `global-error.test.tsx`, "shows the page and Try again" |
| R13 | Shared trip `/s/sample-lisbon`: read-only copy, as-of header, one h1 | Page 3 | Page 3 | `s/[shareId]/page.test.tsx`, "shows the sample trip with the Sample trip label, the as-of header and one h1"; `journeys.spec.ts`, "/s/sample-lisbon is a read-only copy with the as-of header" |
| R14 | Shared trip shows its sections but not Booking, and no Compare choice; the Compare section says "Compared 3 places: you chose Lisbon" | Page 3 sticky index, per the owner's answer to Question S1; the shipped Compare sentence stays (the render's "Lisbon was chosen" is copy Question C1) | Page 3 | `s/[shareId]/page.test.tsx`, "shows the sections but not Booking, and no Compare choice" |
| R15 | How Layover works page (six parts, no results invented, Plan a trip) | Not redesigned yet (Page 4); tokens only | PR 1 | `how-it-works/page.test.tsx` (all six); `journeys.spec.ts`, "/how-it-works shows its six parts…" |
| R16 | Limit reached notice (component, shown in the gallery) | Not drawn (Page 5) | 3b (frame) | `LimitReached.test.tsx` (both) |
| R17 | Page titles "{name} · Layover" | Unchanged | every PR | `pages.spec.ts`, "is titled"; trip and shared "titles the page from the trip name, with Layover last" |
| R18 | Security headers and CSP on every page | Unchanged; PR 1 adds the map host | every PR | `headers.spec.ts`; `pages.spec.ts`, "is accessible and runs within its CSP" |
| R19 | Self-hosted Source Serif 4 and Source Sans 3 load | Unchanged | every PR | `pages.spec.ts`, "the Source Serif 4 and Source Sans 3 fonts load" |
| R20 | No sideways scroll at any width | Unchanged | every PR | `pages.spec.ts`, "fits the screen width" |
| R21 | The sample trip's chat answers offline: a sent message gets "This is a sample trip, so Layover can't answer here. Start a new trip to chat.", with no network call | Page 2 chat column (Question N3: the sample chat shows its offline state) | G2a | `ChatColumn.test.tsx`, "says a sample trip can't answer when a message is sent, and makes no network call" |

### Widget kinds and their states

Every kind keeps every sample state (`schemas/samples/widgets/{kind}/`) and its gallery section (`dev-widgets-{kind}-*.png`). "Shared frame" means 3b's card frame (16 px radius, hairline, kicker, serif title, source footer) reaches the kind with no other change.

| ID | Kind and its states today | Where in the redesign | PR | Test |
|---|---|---|---|---|
| W01 | `brief_summary`: loading, filled, waiting, editing, confirmed; an older brief becomes "Earlier version" | 3b `BriefSummary`; Page 2 panel: folded Brief strip that opens the widget; Page 3 brief chips | 3b, G2b, Page 3 | `BriefSummary.test.tsx`; `actions.test.tsx`; `ConnectedChat.test.tsx`, "an older brief becomes an earlier version once a newer one arrives"; new: `FoldedStrip.test.tsx`, "Edit opens the full brief widget" |
| W02 | `choices`: loading, filled, chosen; options send their label and lock | 3b `Choices` | 3b | `Choices.test.tsx`; `ConnectedChat.test.tsx`, "the which-one options are buttons that send their label, and lock after the answer"; `journeys.spec.ts`, "which one? shows choices that send their label" |
| W03 | `comparison_table`: loading, filled, empty, error, not_known, swapped, chosen; Choose action | Page 2 folded Compare strip ("Show" opens the table); Page 3 "Compared N places" pills | G2b, Page 3 | `ComparisonTable.test.tsx`; new: `FoldedStrip.test.tsx`, "Show opens the comparison with its Choose buttons" |
| W04 | `fare_card`: loading, filled, error, not_known, older_fare; Aviasales link | Page 2 and 3 fact row "Flights" | G2c | `FareCard.test.tsx`; new: "row variant keeps the figure and its source label" |
| W05 | `fare_list`: loading, filled, empty, error, not_known, one_place_not_known | Not drawn (chat) | 3b (frame) | `FareList.test.tsx`; gallery |
| W06 | `climate_chart`: loading, filled, error, not_known; the chart's table alternative | Fact row "Weather in May"; the chart itself is not drawn (Question P2) | G2c | `ClimateChart.test.tsx`; new: row test |
| W07 | `sea_conditions`: loading, filled, error, not_known; not shown inland | Merged into the weather row in the render; kept as its own row (agent's call below) | G2c | `SeaConditions.test.tsx`; new: row test |
| W08 | `daylight`: loading, filled, error, not_known | Not drawn in the Page 2 or 3 renders; kept as a row (Question P2) | G2c | `Daylight.test.tsx`; new: row test |
| W09 | `money`: loading, filled, error, not_known, conversion, pounds_only | Fact row "Money" | G2c | `Money.test.tsx`, `formatMoney.test.ts`; new: row test, "a pounds_only row says there is no exchange rate" |
| W10 | `advice_card`: loading, filled, error, not_known; FCDO link and date; never "safe" | Fact row "FCDO travel advice"; omitted on UK trips by data (no `advice_card`) | G2c | `AdviceCard.test.tsx`, "never calls the destination safe"; new: row test, "the error row keeps the GOV.UK link" |
| W11 | `place_intro`: loading, filled, error, not_known, fallback; hero line and paragraphs | Page 2 and 3 place hero (hero line and its source); the paragraphs are not drawn (Question P2) | G2b | `PlaceIntro.test.tsx`, `PlaceParts.test.tsx`; new: `PlaceHero.test.tsx` |
| W12 | `map`: loading, centre_only, filled, error; the places list with links | The live map behind the panel; the list moves into the place section | G2a, G2b | `MapWidget.test.tsx`; new: `TripMap.test.tsx`; `sections.test.ts`, "the place section lists the map's places" |
| W13 | `itinerary_day`: loading, filled, empty, error, not_known, from_centre, rebuilt; "Look in a wider area" | Days section; Page 3 Day cards | G2b (kept), Page 3 | `ItineraryDay.test.tsx` |
| W14 | `hotel_list`: loading, filled, empty, error, not_known, chosen, skipped, changed; Stay here, Skip | Stay section (not drawn on Page 2); Page 3 stay card | G2b (kept), Page 3 | `HotelList.test.tsx`; `SharedTrip.test.tsx` hotel tests |
| W15 | `cost_estimate`: loading, filled, error, not_known, over_budget, partial | Fact row "Known costs"; the line breakdown is not drawn (Question P2) | G2c | `CostEstimate.test.tsx`, `formatMoney.test.ts`; new: row test, "a partial total says partial" |
| W16 | `booking_approval`: loading, filled, empty, error, waiting, approved, declined, price_changed, flights_only; sandbox label | 3b `BookingApproval`; Booking section | 3b | `BookingApproval.test.tsx` |
| W17 | `web_results`: loading, filled, error; Web search label; no Add to trip | 3b `WebResults` | 3b | `WebResults.test.tsx`; `ConnectedChat.test.tsx`, "a web_results reply has no Add to trip button (WIDGET-15)"; `journeys.spec.ts`, "a web question shows results labelled as a web search" |
| W18 | `not_known`: says what is missing, why, and what instead | 3b `NotKnownWidget` | 3b | `NotKnownWidget.test.tsx`, `NotKnown.test.tsx`; `ConnectedChat.test.tsx`, "a not_known reply shows the not-known widget, never a zero" |
| W19 | `unloadable`: Unavailable, Layover's stand-in | Not drawn | 3b (frame) | `UnloadableWidget.test.tsx` |
| W20 | `public_holidays`: loading, filled, empty, error, not_known; `has_regions` note | Not drawn (Page 2 text mentions UK regional holidays, #245) | G2b (kept in place section) | `PublicHolidays.test.tsx` |
| W21 | `time_difference`: loading, filled, error, not_known, same_time, hours_ahead | 3b side-answer card; trip panel place section (kept as a card) | 3b, G2b | `TimeDifference.test.tsx`; `sections.test.ts`, "time_difference keeps its card in the place section" |
| W22 | `transport_route`: loading, filled, error, not_known | Not drawn | 3b (frame) | `TransportRoute.test.tsx` |

### Controls

| ID | Feature today | Where in the redesign | PR | Test |
|---|---|---|---|---|
| C01 | Send: Enter sends, the box clears, empty text is ignored | Page 1 composer; Page 2 sticky follow-up composer | PR 1, G2a | `ChatColumn.test.tsx`, "ignores an empty message", "clears the box after sending"; new: `Composer.test.tsx` |
| C02 | Stop while Layover answers; Stop keeps the partial reply and offers "Ask again" | Composer's Send position | PR 1, G2a | `ConnectedChat.test.tsx`, "puts Stop in Send" |
| C03 | Example prompts send their text; offline they answer with no network; they follow the conversation once it starts | Page 1 2×2 grid | PR 1 | `WelcomeStudio.test.tsx`, "shows the four example prompts by name and the message box", "a prompt sends its text", "the examples follow the conversation once it has started" (moved from `ChatColumn.test.tsx` and `ConnectedChat.test.tsx` in G2a, assertions kept). The offline half ("gives the same answer for an example prompt, with no network call") ended in G2a: a trip's chat, the sample's included, has no prompts any more, and the offline answer is still tested by `ChatColumn.test.tsx`, "says a sample trip can't answer when a message is sent, and makes no network call" (R21) |
| C04 | The chat's own Try again after a failed run, a RUN_ERROR or a failed web search | Not drawn (Page 2 chat column) | G2a | `ConnectedChat.test.tsx`, the three Try again tests; `journeys.spec.ts`, "a retry after trip_created keeps one trip" |
| C05 | "Not sent" on a message that never reached Layover, text kept | Not drawn | G2a | `ConnectedChat.test.tsx`, "a message that never reached Layover is marked Not sent…", "an error answer from the route says the message was not sent…" |
| C06 | "What is happening now" line (`ChatNow`) outside the log | Not drawn; kept while a reply streams, and each finished reply gets a trace row from its widgets' sources (owner's answer to N3; a web search is counted apart, "Count it, labelled", 14 Dec 2026) | G2a | `ConnectedChat.test.tsx`, "keeps what is happening now outside the log…" (kept); new: `TraceRow.test.tsx`, `traceSources.test.ts`, `ConnectedChat.test.tsx`, "the trace row appears only on a finished reply", "a web-only reply says '1 web search', never '1 check'" |
| C07 | Message box disabled while answering | Composer | PR 1, G2a | `ConnectedChat.test.tsx`, "disables the message box while Layover is answering" |
| C08 | Logo links home, on every page | `SiteHeader` (Pages 1 and 2), shared header (Page 3) | PR 1, G2a, Page 3 | `TopBar.test.tsx`, "links the logo home…" (kept while `TopBar` serves How it works and not found); new: `SiteHeader.test.tsx`, "links the logo home" |
| C09 | "How it works" link; icon-only with its name on a phone; left out on its own page | Page 1 header; Page 2 desktop map controls `?`; Page 3 header; not in the Page 2 phone trip header (owner's answer to N5: follow the render) | PR 1, G2a, Page 3 | `TopBar.test.tsx` (kept); new: `SiteHeader.test.tsx`, "names How it works even when its text is hidden"; `MapControls.test.tsx`; `TripHeader.test.tsx`, "has no How it works link" |
| C10 | Share trip (not on a shared trip, not before a trip) | Page 2 desktop map controls; Page 2 phone header | G2a | `TopBar.test.tsx`, "has no Share trip on a shared trip", "…when there is no trip yet" (kept); new: `TripHeader.test.tsx`, `MapControls.test.tsx` |
| C11 | New trip | Page 2 chat column header `+`; phone header `+` | G2a | new: `TripHeader.test.tsx`, "shows New trip" |
| C12 | Plan your own trip (shared), Plan a trip (How it works, not found) | Page 3 header primary pill (one only); How it works and not found unchanged | Page 3 | `s/[shareId]/page.test.tsx`, "links to Plan your own trip"; new: `SharedHeader.test.tsx`, "shows one Plan your own trip" |
| C13 | Section index: only sections with content, in journey order (brief, compare, place, stay, days, booking; the shared trip: brief, compare, place, stay, days), anchors, `aria-current` bold and underlined, place falls back to a plain label | Page 2 panel index (journey order, unchanged); Page 3 sticky index: the render lists place, stay, days, compare, with no Brief entry and Compare last, a change to this row that waits for the owner's answer to Question S1 | G2b, Page 3 | `SectionIndex.test.tsx` (all five, kept); if S1 is answered "follow Page 3": new `SectionIndex.test.tsx`, "a shared trip lists place, stay, days, compare" (through a new `order?: "journey" \| "shared"` prop, default `"journey"`) |
| C14 | Index click scrolls inside the canvas, keeps the top bar on screen; keyboard moves focus to the section heading; marks the section in view on scroll | Page 2 panel; Page 3 page | G2b, Page 3 | `Canvas.test.tsx` (all seven, moved with `Canvas` into `TripPanel`); `journeys.spec.ts`, the four index tests |
| C15 | Chat and Trip tabs: tab pattern, arrow keys, only the selected tab in the tab order, badge read with the tab name | Page 2 segmented switcher with "{n} ready" | G2a | `PhoneTabs.test.tsx` (all six); `page.test.tsx`, "switches between the Trip and Chat tabs on a phone" |
| C16 | Trip links open on the Trip tab; the welcome page has no trip tab | Page 2 phone (Trip tab, sheet at Half) | G2a | `page.test.tsx`, "opens on the Trip tab…" |
| C17 | Trip strip with "View trip" on the Chat tab below 1280 px | Not drawn: Page 2 shows the switcher badge and the Peek bar (Question P1) | G2a | `TripStrip.test.tsx` (all six, kept by default) |
| C18 | Choices: buttons send the label and lock; a typed answer marks no button | 3b `Choices` | 3b | `actions.test.tsx` choices tests |
| C19 | Brief: Confirm brief, Edit brief and a chip move focus to the message box | 3b `BriefSummary`; Page 2 strip "Edit" | 3b, G2b | `actions.test.tsx`, "a brief chip and Edit brief move focus to the message box and send nothing"; `ConnectedChat.test.tsx`, "moves focus to the message box after Confirm…" |
| C20 | Booking: Approve and Decline | 3b `BookingApproval` | 3b | `BookingApproval.test.tsx` |
| C21 | Compare: Choose {place} | Inside the opened Compare strip | G2b | `ComparisonTable.test.tsx` |
| C22 | Hotel: Stay here, Choose instead, Choose a hotel, Skip, start from the centre | Stay section | G2b (kept) | `HotelList.test.tsx` |
| C23 | Day: Look in a wider area (empty day) | Days section | G2b (kept) | `ItineraryDay.test.tsx` |

### Honesty elements

| ID | Feature today | Where in the redesign | PR | Test |
|---|---|---|---|---|
| H01 | Source labels: Live, Cached with age, Fallback, Unavailable, data dates (`date_kind` downloaded or released) | Every widget footer and every fact row | every PR | `SourceLabel.test.tsx`; every widget test; new row tests in G2c |
| H02 | Web search label with retrieval date; never Live or Cached | 3b `WebResults` notice pill and footer | 3b | `WebResults.test.tsx` |
| H03 | "Not known" (italic, empty dot), never zero | Rows, widgets, Page 3 | every PR | `NotKnown.test.tsx`; new: `FactRow.test.tsx`, "a missing figure shows Not known" |
| H04 | Widget error states: Unavailable, what could not be checked, no widget "Try again" (#203) | 3b `Unavailable` state | 3b | `WidgetFrame.test.tsx`, `WidgetParts.test.tsx` |
| H05 | FCDO link and update date; never "safe" | FCDO row; Page 3 key facts | G2c, Page 3 | `AdviceCard.test.tsx`; `tools/check_copy.py` |
| H06 | Sample label on every page that shows the sample trip | Page 2 map controls and Page 3 hero badge | G2a, Page 3 | `SampleBanner.test.tsx`; trip and shared page tests |
| H07 | Sandbox label on the booking | 3b | 3b | `BookingApproval.test.tsx` |
| H08 | Honesty line: "Every figure shows its source and age" (welcome); an empty trip canvas shows the honesty line and "How Layover works" | Page 1 caption and map card; Page 2 empty panel (not drawn: kept) | PR 1, G2a | `Canvas.test.tsx`, "shows the empty state with the honesty line and a link to How Layover works"; new: `Composer`/`WelcomeStudio` tests |
| H09 | Shared trip: every label "as of" the share date; no date invented when missing | Page 3 | Page 3 | `SharedTrip.test.tsx`, "shows the date it is given…"; `s/[shareId]/page.test.tsx`, "shows each age as of the share date" |
| H10 | Shared trip: budget and travellers only with the opt-in | Page 3 brief strip and key facts | Page 3 | `SharedTrip.test.tsx`, "adds the budget and traveller chips only when…", "leaves them out by default"; `s/[shareId]/page.test.tsx`, "shows no budget or traveller chips…" |
| H11 | Shared trip is read-only: no Edit, Choose, Add, Swap, Share, New trip or chat | Page 3 | Page 3 | `s/[shareId]/page.test.tsx`, "has no Edit, Choose, Add, Swap, Share or New trip buttons and no chat" |
| H12 | Stay text rules: chosen, changed, skipped, name not known | Page 3 stay card | Page 3 | `SharedTrip.test.tsx`, the four hotel tests |
| H13 | A partial total never looks complete; over or under budget in words | Known costs row | G2c | `CostEstimate.test.tsx`; new row test |
| H14 | "Compared 1 place", never "1 places" | Page 3 compared pills | Page 3 | `SharedTrip.test.tsx`, "says Compared 1 place, not 1 places" |
| H15 | No account needed (caption) | Page 1 caption | PR 1 | new: `WelcomeStudio.test.tsx`, "has one h1, the composer, the caption and four prompts" |
| H16 | A web search reply says "Web results stay in the chat. They are not added to your trip." (`ChatLog.tsx`) | Not drawn (3b draws the card, not this line): kept under the card | 3b | `ConnectedChat.test.tsx`, "says web results stay in the chat" |
| H17 | The sample trip and the gallery measure every age from the sample's own date (`SAMPLE_TODAY` through `TimeProvider`), so "Cached, 3 days old" never drifts | Unchanged; the rebuilt trip page keeps its `TimeProvider` | G2a, Page 3 | `TimeContext.test.tsx`, "measures a cached age against the page's own date, not the clock"; new: `trip/[tripId]/page.test.tsx`, "the sample trip measures ages from the sample date" |
| H18 | A kind the website does not know shows Not known and does not throw; empty sources show "Source: Not known" | Shared frame | 3b | `Widget.test.tsx`, "shows Not known for a kind it does not know, and does not throw", "every kind shows Source: Not known when sources are empty" |

### Accessibility behaviour

| ID | Feature today | Where in the redesign | PR | Test |
|---|---|---|---|---|
| A01 | One h1 per page | Every page | every PR | page tests ("one h1") |
| A02 | The chat log is a polite live region; the welcome and "what is happening now" stay outside it | Page 1 and 2 chat | PR 1, G2a | `ConnectedChat.test.tsx`, "keeps the log a polite live region"; `ChatColumn.test.tsx`, "keeps the chat's heading outside the live log, so it is not announced on mount", "puts messages inside the log"; `WelcomeStudio.test.tsx`, "keeps the polite log" (the welcome heading and prompts stay outside the log) |
| A03 | Only error cards that arrive in the stream are alerts; saved ones are not (#290) | 3b `Unavailable` | 3b | `ConnectedChat.test.tsx`, "a trip opened with saved error cards has no alert", "an error card that arrives in the stream is an alert" |
| A04 | Focus returns to the message box after a reply and after Confirm | Composer | PR 1, G2a | `ConnectedChat.test.tsx`, "gives the message box its focus back when the reply ends" |
| A05 | The scrolling chat is a focusable region | Page 2 chat column | G2a | `ChatColumn.test.tsx`, "makes the scrolling chat a focusable region…" |
| A06 | Keyboard: tabs by arrow keys; index links by keyboard | Page 2 switcher and index | G2a, G2b | `PhoneTabs.test.tsx`; `journeys.spec.ts`, "index link activated by keyboard moves focus to the section heading" |
| A07 | Reduced motion: no motion tokens today beyond defaults | Every page (new motion) | PR 1, G2b, G2d | new: `welcome.spec.ts`, "reduced motion turns off every transition…"; `TripSheet.test.tsx`; `plane.test.ts`, "reduced motion shows no flight" |
| A08 | 44 px targets (`min-h-11`) | Every control | every PR | new geometry tests per page (`welcome.spec.ts`, `trip-layout.spec.ts`, `shared.spec.ts`) |
| A09 | axe WCAG 2.2 AA on every page | Every page | every PR | `pages.spec.ts`, "is accessible and runs within its CSP" |
| A10 | The logo SVG is hidden from screen readers inside a named home link; the trip name is not clipped on a phone | Every header | PR 1, G2a, Page 3 | `TopBar.test.tsx`, "shows the Layover logo as an SVG inside the home link…"; `journeys.spec.ts`, "the trip name is not clipped on a phone" |

### The developer gallery

| ID | Feature today | Where in the redesign | PR | Test |
|---|---|---|---|---|
| G01 | `/dev/widgets`: every kind and state, each section compared with its screenshot (`dev-widgets-*`, light, dark and mobile) | Unchanged page; every kind in its new frame | 3b (regenerates), G2c | `pages.spec.ts`, "/dev/widgets: each section matches its screenshot" |
| G02 | `/dev/widgets` answers not found unless its setting is on | Unchanged | none | `dev/widgets/page.test.tsx`, "answers not found when the setting is unset" |

**Not covered by any design (default: keep as now):** R09, R10, R11, R12, R15, R16, W05, W06 (the chart), W08, W11 (the paragraphs), W14 (the full list), W15 (the breakdown), W19, W20, W22, C04, C05, C06, C17, H08 (empty panel), H16. They are listed for the owner in Questions P1 to P3; none is removed by this plan.

---

## The PRs at a glance

| PR | Issue | Branch | Size | Baselines it regenerates |
|---|---|---|---|---|
| PR 1, Page 1 look and layout | #297 (refs) | `feat/page1-look-and-layout` | L | all 87, plus new `explore-*` |
| G2a, trip frame and live map | #93 (closes) | `feat/trip-frame-and-map` | L | `trip-*` |
| G2b, trip panel and phone sheet | #166 (closes) | `feat/trip-panel-and-sheet` | L | `trip-*`, `s-sample-lisbon-*` (the index moves) |
| G2c, fact rows | #242 (closes) | `feat/fact-rows` | M | `trip-*` |
| G2d, map marks | #241 (closes); #302 (closes, scope moved) | `feat/map-marks` | M to L | `trip-*` (the panel's text alternative) |
| 3b, chat widgets | new `[164]` (closes) | `feat/chat-widgets-studio` | M | every `dev-widgets-*`, `trip-*`, `s-sample-lisbon-*` |
| 3c, "Add to trip" (owner's answer to N4) | new `[166]` (closes) | `feat/add-to-trip` | M | `dev-widgets-*` and `trip-*` that show a side answer |
| Page 3, shared trip dossier | #313 (closes) | `feat/shared-trip-dossier` | L | `s-sample-lisbon-*` |
| PR 3, "Near me" and `/privacy` | #297 (closes) | `feat/page1-near-me` | M | `home-*`, `explore-*`, new `privacy-*` |

**Parity check in every PR:** each PR's acceptance criteria include "the PR's rows of the Feature parity table hold": every named existing test still passes unchanged (or is listed as moved, with every assertion kept), every "new:" test exists, and the visual review confirms each row in the browser.

---

## Page 1 PR 1: look and layout (#297, refs)

Tasks 1.1 to 1.7 are in [the Page 1 plan](2026-12-13-page1-welcome-v2.md#pr-1-look-and-layout-297). This plan changed them as follows (already edited into that plan):

- **Shared tokens for the whole batch (Task 1.1).** Besides the Page 1 tokens, PR 1 adds the tokens Pages 2, 3 and 3b need, so no later PR edits `tokens.css` (and so later PRs can never conflict there): `--border-radius-map` (per the owner's answer to Question 3; recommended `18px`, the radius all three page reviews draw), `--border-radius-card: 1rem` (16 px, 3b), `--border-radius-choice: 0.6875rem` (11 px, 3b), `--width-chat-column: 26rem` (416 px, Page 2), `--width-trip-panel: 26rem` (Page 2), `--space-panel-inset: 0.875rem` (14 px, Page 2), `--width-dossier: 75rem` (1200 px, Page 3), `--space-dossier-gutter: 2rem` (32 px, Page 3), `--duration-sheet: 250ms` (0 ms under reduced motion), and `--breakpoint-trip: 80rem` (1280 px, Tailwind `@theme` custom breakpoint `trip`). Every value is from a review; each is cited in the token's comment.
- **A reusable map core (Task 1.3).** `WelcomeMap` is built on `BaseMap` (`frontend/src/components/map/BaseMap.tsx`) and `mapStatus.ts`, which hold the Liberty style, the worker URL, the four hidden layers, the 10 s timeout, the `loading | ready | failed` states and the static `MapCredit`. G2a's `TripMap` reuses them unchanged.
- **A header with slots (Task 1.4).** `SiteHeader` takes `current`, `nav` (default `true`) and `end` (default: the How it works link), so Page 2 (`end` = New trip) and Page 3 (`nav={false}`, its own `end`) reuse it.
- **The composer (Task 1.5)** takes `placeholder` (default the approved welcome placeholder), so Page 2's follow-up composer reuses it.
- **After the first message (Task 1.6)** is built per the owner's answer to Question 4 (recommended: the chat column pattern Page 2 draws on a trip page: user bubbles, replies with their labels, sticky composer at the bottom).
- **New tests from the parity table:** `global-error.test.tsx` (R12); the R01, R02 and R03 test changes are listed in the PR as approved replacements, and so are the `ChatColumn.test.tsx` example-prompt assertions that change from "Three days in Porto" to the v2 prompts (C03).

**Data contract:** none. **Dependencies:** none (PR 2, #305, is merged). **Owner-only:** no (`playwright.config.ts` gains a launch argument; if it is template-owned, log a `template-candidate`). **Questions to settle first:** 3, 4, 5, 6, 7.

**Visual review:** `/` at 390, 768, 1024 and 1440 px, light and dark: the empty page, after a declined message, the map failed (style aborted), reduced motion; `/explore` at the four widths; every other page checked for colour change only (no layout change).

---

## G2a: trip frame and live map (#93, closes)

**Goal:** the trip page opens in the Page 2 frame: from 1280 px the 416 px chat column, the inset live map and the 26rem panel floating over the map's left; below 1280 px the two-item header, the Chat | Trip switcher and the map with the panel content in a fixed half-height area (G2b makes it a sheet).

**Data contract first:**
- The sample trip gains the `map` widget: `schemas/samples/trip/sample-lisbon.json` adds `map` (the `filled` sample) to `place_widgets`, and `backend/tests/contract/test_samples.py::test_trip_matches_widget_samples` adds `"map"` to the kinds list (batch C's call: the widget joins the sample in this ticket, because it changes the trip screenshots).
- `schemas/samples/widgets/map/filled.json` positions: the centre becomes Lisbon's Wikidata position already in the sample's comparison card (`38.708, -9.139`, Wikidata P625, downloaded 11 Dec 2026). The hotel's sample position (`38.71, -9.09`) is checked on the live map by the builder; if it falls in the river, it moves to a point on land in Alfama, still labelled "Sample", and the PR says why. No schema change.

**Files:**
- Create: `frontend/src/components/map/TripMap.tsx`, `TripMap.test.tsx`, `pins.ts`, `pins.test.ts`, `camera.ts`, `camera.test.ts`, `MapControls.tsx`, `MapControls.test.tsx`
- Create: `frontend/src/components/trip/TripPanel.tsx`, `TripPanel.test.tsx`, `TripHeader.tsx`, `TripHeader.test.tsx`, `Workspace.test.tsx`, `frontend/e2e/trip-layout.spec.ts`
- Create (N3): `frontend/src/components/chat/TraceRow.tsx`, `TraceRow.test.tsx`, `frontend/src/components/chat/traceSources.ts`, `traceSources.test.ts`
- Modify: `frontend/src/components/trip/Workspace.tsx`, `frontend/src/components/layout/PhoneTabs.tsx` (+ test), `ChatColumn.tsx` (+ test), `frontend/src/app/trip/[tripId]/page.tsx` (+ test), `frontend/e2e/journeys.spec.ts`, `pages.spec.ts`, the `trip-*` screenshots
- Modify: `schemas/samples/trip/sample-lisbon.json`, `schemas/samples/widgets/map/filled.json`, `backend/tests/contract/test_samples.py`, `docs/decisions/README.md`, `docs/planning/status.md`, `docs/planning/backlog.md`

**Interfaces:**
- Consumes (PR 1): `BaseMap`, `mapStatus`, `MapCredit`, `LIBERTY_STYLE_URL`, `HIDDEN_LIBERTY_LAYERS`, `WELCOME_BOUNDS` (as the Europe view), `SiteHeader`, `Composer`, the tokens.
- Produces:
  - `pinsOf(trip: Trip): Pin[]` with `type Pin = { id: string; kind: "centre" | "hotel" | "stop"; name: string; lat: number; lon: number }`; reads only `map.centre`, `map.hotel`, `map.stops`; a missing position gives no pin, never `0, 0`.
  - `boundsOf(pins: Pin[]): [[number, number], [number, number]] | null` (null → the Europe view).
  - `cameraTo(map, target, { padding }): void` (always `flyTo` without `essential`).
  - `traceSources(widgets: Widget[]): TraceSource[]` with `type TraceSource = { name: string; label: SourceLabel }`: one entry per distinct source name across the reply's widgets, in first-seen order; widgets with no source label add nothing. `<TraceRow sources={TraceSource[]} />`: renders nothing when `sources` is empty; otherwise "{n} checks · {first names} · Show" (owner's answer to N3: "'4 checks' as rendered"); "Show" is a disclosure (`aria-expanded`) listing every source with its own `SourceLabel`, so an Unavailable or Not known source shows as such, never as a clean result.
  - `<TripMap trip={Trip} padding={{ left?: number; bottom?: number }} />` (`"use client"`; canvas `aria-label="Map of your trip. The places are listed in the trip panel."`, pins `aria-hidden`).
  - `<TripPanel title={string} open onClose onOpen>{children}</TripPanel>`: × (`aria-label="Hide trip details"`) and the floating "Open your trip" pill hand focus to each other.
  - `<TripHeader tripName nameAs="h1" sample? onShare? onNewTrip? />` for below 1280 px (logo mark, trip name, Share, New trip; no How it works, owner's answer to N5); from 1280 px the chat column uses `SiteHeader current="plan" end={<NewTripButton />}`.
  - `<MapControls sample={boolean} onShare? />`: the frosted top-right group (sample label, Share trip, `?` How it works).
  - `PhoneTabs` gains `readyCount?: number` (badge "{n} ready", hidden at 0); `newCount` stays.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| From 1280 px: chat column, map, floating panel side by side; at 1279 px the switcher shows | `trip-layout.spec.ts`, "the trip layout switches at 1280 px"; `Workspace.test.tsx`, "renders the panel over the map" |
| × hides the panel, "Open your trip" brings it back, focus moves between them | `TripPanel.test.tsx`, "× closes and focuses Open your trip", "Open your trip reopens and focuses ×"; `trip-layout.spec.ts`, "close and reopen the trip panel with the keyboard" |
| The map: Liberty, four layers hidden, centre and hotel pins from the `map` widget, none from missing positions | `pins.test.ts`, "pins from a map widget", "a widget with no places gives no pins and the Europe view", "a missing position gives no pin, never 0, 0"; `TripMap.test.tsx`, "pins are hidden from screen readers" |
| Error state (Review Focus 1): style error, no WebGL, lost context, 10 s timeout | `TripMap.test.tsx`, "keeps the places list and the credit when the map fails"; `trip-layout.spec.ts`, "the map falls back when the style is refused" |
| Loading state: the frame and the panel draw before the map is ready | `TripMap.test.tsx`, "shows the frame while loading, with the credit" |
| Camera moves never use `essential` | `camera.test.ts`, "never passes essential: true" |
| Empty state (Review Focus 2): a working trip with only a brief | `Workspace.test.tsx`, "a trip with no facts shows no ready badge"; `page.test.tsx`, "a working trip with a brief shows the Brief section over the map" |
| Map controls: sample label only on the sample; Share and `?` at 44 px | `MapControls.test.tsx`, "shows the sample label only for the sample trip", "names How it works" |
| Phone header: logo, trip name (h1), Share, New trip, and no How it works (N5); a long name fits (Review Focus 4) | `TripHeader.test.tsx`, including "has no How it works link"; `journeys.spec.ts`, "a long trip name stays within 390 px", "the trip name is not clipped on a phone" (kept) |
| The chat column on a trip shows no welcome heading or prompts; the follow-up composer reads "Ask a follow-up about {place}…" (approved Page 2 copy; "Ask a follow-up…" when no place) | `ChatColumn.test.tsx`, "a trip's chat shows no welcome heading or prompts"; "shows the four example prompts and the message box" moves to `WelcomeStudio.test.tsx` with its assertions (listed in the PR) |
| Each finished reply with sourced widgets shows "{n} checks", counting each source once (a web search is counted apart, "1 web search" or "{n} web searches", never as a check: owner, "Count it, labelled", 14 Dec 2026); a reply with no sourced widget (Choices, brief, booking only) shows no row, never "0 checks"; "Show" lists each source with its own label, so an Unavailable source says Unavailable; the row never shows while a reply streams (N3) | `traceSources.test.ts`, "counts each source once", "widgets with no source add nothing"; `TraceRow.test.tsx`, "renders nothing with no sources", "says 4 checks for four sources", "Show lists each source with its label", "an Unavailable source shows its Unavailable label"; `ConnectedChat.test.tsx`, new "the trace row appears only on a finished reply" |
| Gutters 16 / 24 / 20 px (chat column at 1440), no sideways scroll, 44 px targets | `trip-layout.spec.ts`, "fits at {width} with a {gutter} px gutter", "every control is at least 44 × 44 px" |
| Parity rows R06 to R08, R21, C01, C02, C04 to C11, C15 to C17, A02, A04 to A06, A10, H06, H08, H17, W12 | the tests named in those rows, unchanged |

**Screenshots:** `make screenshots-frontend`, alone. Changed: `trip-sample-lisbon-*`, `trip-working`, `trip-abc-*` (the not-found page, if its header changes: it should not). Map canvases masked (`.maplibregl-canvas`). Review each image against `working-trip/assets/after-1440-*.webp` and `after-1440-closed-*.webp`; commit images on their own.

**Visual review:** `/trip/sample-lisbon` and a working trip at 390, 768, 1024 and 1440 px, light and dark: panel open, panel closed, map failed, a long trip name, keyboard focus on × and "Open your trip".

**Dependencies:** PR 1 merged. **Owner-only:** no. **Questions settled (14 Dec 2026):** N3, N5, P1.

---

## G2b: trip panel and phone sheet (#166, closes)

**Goal:** the panel and the sheet hold the Page 2 content: the sheet's three heights, the map following the panel, the folded Brief and Compare strips, the place hero (with the sample trip's photo, N1), the Explore links (N2) and the places list in the place section.

**Data contract first (owner's answer to N1, 14 Dec 2026):** `place_intro` gains an optional `photo`: `null` or `{ url: string; alt: string; credit: string; credit_url: string; licence: string; licence_url: string }`, every field required when the object is present. Change, in this order, before any website code: `schemas/widgets/place_intro.schema.json`, the backend model `backend/src/app/contract/widgets/place_intro.py`, the samples (`schemas/samples/widgets/place_intro/*.json`: `photo: null` everywhere except the sample trip's filled intro), `schemas/samples/trip/sample-lisbon.json`, and the contract tests. Only the sample trip fills it: the photo `docs/design/boards/photos/lisbon.jpg` (João Reguengos, Unsplash Licence, already registered), served from `frontend/public/samples/lisbon.jpg`, which gets its own row in `docs/assets/README.md` before it is committed. No backend code ever sets `photo` on a real trip until `[165]`. Tests: `backend/tests/contract/test_widgets.py`, new "photo is null or complete" and "only the sample trip fills photo"; `test_samples.py` (kept).

**Files:**
- Create: `frontend/src/components/trip/TripSheet.tsx`, `TripSheet.test.tsx`, `FoldedStrip.tsx`, `FoldedStrip.test.tsx`, `PlaceHero.tsx`, `PlaceHero.test.tsx`, `ExploreBridge.tsx`, `ExploreBridge.test.tsx`, `sections.test.ts`, `frontend/src/components/map/follow.ts`, `follow.test.ts`, `frontend/public/samples/lisbon.jpg`
- Modify (N1 contract): `schemas/widgets/place_intro.schema.json`, `backend/src/app/contract/widgets/place_intro.py`, `schemas/samples/widgets/place_intro/*.json`, `schemas/samples/trip/sample-lisbon.json`, `backend/tests/contract/test_widgets.py`, `frontend/src/lib/api/schema.d.ts` (regenerated with `make api-types`), `docs/assets/README.md`
- Modify: `frontend/src/components/trip/sections.tsx`, `TripSections.tsx`, `TripPanel.tsx`, `Workspace.tsx`, `frontend/src/components/layout/Canvas.tsx` (renamed into `TripPanel`'s scroller only if every `Canvas.test.tsx` assertion moves with it; otherwise kept), `SectionIndex.tsx`, `frontend/src/components/map/TripMap.tsx`, `frontend/e2e/journeys.spec.ts`, `trip-layout.spec.ts`, screenshots

**Interfaces:**
- Produces:
  - `type SheetHeight = "peek" | "half" | "full"`; `<TripSheet height onHeightChange peek={ReactNode}>{children}</TripSheet>`: drag handle plus "Show more" / "Show less" buttons (44 px), starts at `"half"`, `"full"` stops above the map credit; the peek bar shows "{trip name}", "{n} facts ready · Tap to view details" (approved render copy; no count line when `n` is 0) and "Open your trip".
  - `followTarget(section: SectionId | null, trip: Trip): Pin[]`; `shouldFollow(event: "scroll" | "select" | "content" | "pan"): boolean` (content never moves the map; a hand pan pauses following until the next selection); `paddingFor(layout: "panel" | "sheet", size: number): { left?: number; bottom?: number }`.
  - `<FoldedStrip label="Brief" | "Compare" summary={string} action="Edit" | "Show">{widget}</FoldedStrip>`: a disclosure button (`aria-expanded`); opening shows the full widget with all its actions.
  - `<PlaceHero intro={PlaceIntro | null} place={string} sample={boolean} />`: serif place name, the hero line with its source label; when `intro.photo` is set, the photo with its `alt` and a visible credit line ("Photo: {credit}, {licence}", both linked); when it is null, the title band with no empty frame (N1). An "Explore {place} ↗" link to `/explore` (N2).
  - `<ExploreBridge place={string} />`: the "Dining & events → Explore" card at the end of the place section, a link to `/explore`; it names no dining place or event and shows no count (N2).
  - `PLACE_ORDER` loses `"map"`; the place section ends with the map's places list (`PlacesList`) when a `map` widget exists.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| The sheet starts at Half; buttons and drag move peek, half, full; full stops above the credit (Review Focus 5) | `TripSheet.test.tsx`, "starts at half", "the buttons step through peek, half and full", "the full height stops above the credit"; `journeys.spec.ts`, "the phone sheet at 390 px keeps the map credit visible" |
| The peek bar of a trip with no facts names only the trip (Review Focus 2) | `TripSheet.test.tsx`, "the peek bar of a trip with no facts names only the trip" |
| Sheet motion is 250 ms and instant under reduced motion | `TripSheet.test.tsx`, "uses the sheet duration token"; `trip-layout.spec.ts`, "reduced motion snaps the sheet" |
| The map follows the section in view or a selection, never new content; a pan pauses it; padding clears the panel or sheet | `follow.test.ts`, "follows the marked section", "ignores new content", "a pan by hand pauses until the next selection", "padding equals the panel width on wide screens and the sheet height on phones" |
| Folded Brief and Compare strips open the full widgets with every action | `FoldedStrip.test.tsx`, "Edit opens the full brief widget", "Show opens the comparison with its Choose buttons", "is a disclosure with aria-expanded" |
| Place hero: name, hero line and its label; a missing intro shows the place name only, never an empty quote | `PlaceHero.test.tsx`, "shows the hero line with its Wikivoyage label", "with no intro shows the name only" |
| The sample trip's hero shows the Lisbon photo with its credit and licence; a null photo shows the title band with no empty frame (N1) | `PlaceHero.test.tsx`, "shows the photo with its credit when the intro has one", "a null photo shows the title band only" |
| "Explore {place} ↗" and the "Dining & events → Explore" card link to `/explore` and name no venue or event (N2) | `PlaceHero.test.tsx`, "links Explore {place} to /explore"; `ExploreBridge.test.tsx`, "links to /explore and names no venue" |
| No `map` card in the panel; its places list is in the place section | `sections.test.ts`, "PLACE_ORDER has no map", "the place section lists the map's places" |
| A working trip shows its Brief; an empty panel keeps the honesty line and How Layover works (H08) | `page.test.tsx`, "a working trip with a brief shows the Brief section over the map"; `Canvas.test.tsx`, "shows the empty state with the honesty line…" (kept) |
| The index sits at the top of the panel and scrolls sideways on the sheet; the active section is bold and `aria-current` as well as underlined (highlight never the only cue) | `SectionIndex.test.tsx` (all five, kept); `Canvas.test.tsx` (all seven, kept or moved) |
| Parity rows W01, W03, W09 to W14, W20, C13, C14, C19, C21 to C23, R09 | the tests named in those rows |

**Screenshots:** `trip-*`; `s-sample-lisbon-*` if the index restyle reaches the shared page. **Visual review:** the sheet at peek, half and full at 390 and 768 px; the panel at 1024 (sheet) and 1440 (panel); strips open and closed; light and dark.

**Dependencies:** G2a merged. **Owner-only:** no. **Questions settled (14 Dec 2026):** N1, N2, P2.

---

## G2c: fact rows (#242, closes)

**Goal:** one-figure facts show as rows in the trip panel, as the Page 2 render draws them, by rearranging each widget's own copy, never rewording it.

**Data contract:** none.

**Files:** Create `frontend/src/components/widgets/FactRow.tsx`, `FactRow.test.tsx`; modify `FareCard.tsx`, `CostEstimate.tsx`, `AdviceCard.tsx`, `ClimateChart.tsx`, `SeaConditions.tsx`, `Money.tsx`, `Daylight.tsx` (each gains `variant?: "card" | "row"`, default `"card"`) and their tests, `frontend/src/components/trip/TripSections.tsx`, screenshots.

**Interfaces:** `<FactRow label={ReactNode} detail?={ReactNode} figure={ReactNode | null} source={ReactNode} />`: label and detail on the left, the figure (serif, tabular numerals) and its `SourceLabel` on the right; `figure={null}` renders "Not known". Row labels are the widgets' current headings: "Flights", "Cost estimate", "Travel advice", "Weather in {months}" (corrected 14 Dec 2026: the shipped heading names the months, for example "Weather in April, May and June"), "Money", "Sea temperature", "Daylight"; the render's labels ("Flights (MAN → LIS)", "Known costs", "FCDO travel advice", "Weather in May") are copy Question C1, and change only on the owner's answer. Row order is today's `PLACE_ORDER` and the information architecture's key-facts order: Flights, Cost estimate, Travel advice, Weather, Money, Sea temperature, Daylight. The render draws sea inside the weather row; it stays its own row (agent's call 4). `information-architecture.md` is not changed by G2c. The chat and the gallery keep cards; the shared page keeps cards until Page 3.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Each row keeps its figure and its source label | `FareCard.test.tsx`, `CostEstimate.test.tsx`, `AdviceCard.test.tsx`, `ClimateChart.test.tsx`, `SeaConditions.test.tsx`, `Money.test.tsx`, `Daylight.test.tsx`: each "row variant keeps the figure and its source label" |
| A missing figure shows Not known in a row, never zero | `FactRow.test.tsx`, "a missing figure shows Not known" |
| Each widget's error and not_known states as rows | each test file: "the error row says Unavailable and keeps its link" (FCDO keeps the GOV.UK link; Flights keeps the Aviasales search link) and "the not_known row says Not known" |
| A partial total says partial; over or under budget in words | `CostEstimate.test.tsx`, "the row says partial and the budget gap in words" |
| `pounds_only` money row | `Money.test.tsx`, "a pounds_only row says there is no exchange rate" |
| A trip with no `advice_card` (a UK trip) shows no FCDO row and no empty row | `TripSections.test.tsx` (new), "a trip without advice shows no FCDO row" |
| The chat and gallery keep cards | the existing widget tests, unchanged; `pages.spec.ts` gallery screenshots unchanged |
| Detail hidden by a row stays reachable (Question P2 default) | `FactRow.test.tsx`, "opens the full card in place" |
| Parity rows W04, W06 to W10, W15, H01, H03, H05, H13 | the tests named |

**Screenshots:** `trip-*` only (`dev-widgets-*` must not change: the gallery keeps cards). **Visual review:** the panel's rows at 1440 and in the sheet at 390 and 768, each state from the gallery samples loaded into the panel by a test trip, light and dark.

**Dependencies:** G2b merged. **Owner-only:** no. **Questions first:** P2, C1.

---

## G2d: map marks (#241, closes; also closes #302 with its unbuilt scope moved)

**Goal:** the map draws the marks the contract carries: the flight arc with the plane flying once, the Compare arcs and round pins, and each day's numbered stops joined by a line, each with its caption; the same facts are given as text in the panel.

**Data contract:** none (#239's fields are on `main`; the sample trip already carries routes, Compare positions and stop positions).

**Files:** Create `frontend/src/components/map/marks/arcs.ts`, `plane.ts`, `routes.ts`, `compare.ts`, `captions.ts`, each with its test; modify `TripMap.tsx`, `TripSections.tsx` (the text alternative), `frontend/e2e/pages.spec.ts`, screenshots.

**Interfaces:** `arcsOf(trip: Trip): Arc[]` (`{ id; from: GeoPoint; to: GeoPoint; style: "solid" | "faint" | "dashed" }`; a `null` route gives no arc); `planeFrames(arc, reducedMotion: boolean): Frame[]` (one pass under 5 s, or only the end frame); `dayRoutes(days: ItineraryDay[]): { day: number; stops: NumberedStop[]; line: GeoPoint[] | null; notOnMap: string[] }[]` (a day with under 2 positioned stops has no line; a `walk` stop is listed "Not on the map: this stop has no single position"); `MAP_CAPTIONS = { arc: "Arc is a symbol, not the flight path", route: "Order of stops, not a walking route" }` (approved Page 2 and Page 3 wording; Question 7 may change how they join the credit).

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| A null route draws no arc and keeps the text | `arcs.test.ts`, "a null route draws no arc" |
| One solid arc after the pick, the others faint | `arcs.test.ts`, "one solid arc after the pick, the others faint" |
| The plane flies once; reduced motion shows it at its end | `plane.test.ts`, "the plane flies once", "reduced motion shows no flight" |
| Numbered pins in list order, a line per day, unpinned stops listed | `routes.test.ts`, "numbered pins in list order", "fewer than two positioned stops draws no line", "a stop without a position is listed, not pinned" |
| Compare pins are round (photo pins wait for `[165]`) | `compare.test.ts`, "compared places get round pins" |
| The arc and routes are in the panel as text | `TripSections.test.tsx`, "the arc and routes are in the panel as text" |
| The captions sit with the credit and are never covered | `captions.test.ts`; `trip-layout.spec.ts`, "the map caption and credit are visible above the sheet" |
| Pins and marks are `aria-hidden`; axe finds nothing | `pages.spec.ts`, "the sample trip draws its arc and day routes" plus the existing axe check |
| Parity rows W12, A07 | the tests named |

**Screenshots:** `trip-*` (the panel's text alternative; the canvas stays masked). **Visual review:** the sample trip at the four widths, light and dark, the Compare state, a day with a walk stop, reduced motion.

**Closing #302:** the PR body lists what #302 asked for that batch G does not build, each moved to its own place: the dining and events cards themselves (Page 6 and #304's card; the "Dining & events → Explore" link is built in G2b, owner's answer to N2), real tool steps in the trace rows (#185; G2a draws them from sources, N3), the follow-up pills (#184), "Add to trip" (built in 3c, `[166]`, N4) and the real photo source (`[165]`; G2b shows the sample's photo, N1).

**Dependencies:** G2c merged (shares `TripSections.tsx` and the `trip-*` screenshots). Its pure `marks/*` functions may be written in slot 2 while G2c builds (see the round order). **Owner-only:** no. **Questions first:** 7.

---

## 3b: inline chat widgets (new issue `[164]`, closes)

**Issue to create (the owner):** `[164] Restyle the inline chat widgets to the approved Studio & Map sheet (3b)`, milestone "Build 3: Facts about one place", body pointing at `docs/design/reviews/chat-widgets/review.md` and this section; "Part of #296; linked to #302".

**Goal:** the shared widget frame and the seven designed widgets match the 3b sheet in both themes, keeping every contract state and invariant.

**Data contract:** none.

**Files:** modify `frontend/src/components/widgets/WidgetFrame.tsx`, `WidgetParts.tsx` (`ActionButton`: monochrome primary pill, outline secondary pill), `SourceLabel.tsx` (footer dot aligned to the first line: `items-start`, no wrap), `Choices.tsx`, `BriefSummary.tsx`, `BookingApproval.tsx`, `WebResults.tsx`, `TimeDifference.tsx`, `NotKnownWidget.tsx`, `NotKnown.tsx`, `announce.tsx` (only the look of the error body; #290's alert rules unchanged), and their tests; all `dev-widgets-*`, `trip-*`, `s-sample-lisbon-*` screenshots.

**Design details (from the review):** cards `--border-radius-card`, 1 px `--color-border-primary`, uppercase kicker, `font-display` title; `Choices` rows `--border-radius-choice`, at least 44 px, `ChevronRight`, the first (group) option with the stronger border; `BriefSummary` chips are pills with `Pencil`; `BookingApproval` order: kicker → title → `FlaskConical` sandbox pill → key/value rows (tabular numerals) → Approve (`Check`) and Decline (`X`) → footer; `WebResults` notice pill with `Globe`, left-accent blockquotes, underlined links; `TimeDifference` serif hero value; `NotKnownWidget` "Not known" pill with Why / Instead rows; the Unavailable state uses `--color-status-warning` with `CircleAlert` (agent's call below). Notice pills use `--tint-surface-pill` (rebased in PR 1).

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Every contract state of the seven widgets still renders, with its text and actions | each widget's existing test file, unchanged |
| Choices lock after a pick; a typed answer marks no button | `actions.test.tsx` (kept) |
| BriefSummary's superseded "Earlier version" has nothing to press | `ConnectedChat.test.tsx`, "an older brief becomes an earlier version…" (kept) |
| WebResults never has "Add to trip" | `WebResults.test.tsx`, `ConnectedChat.test.tsx` WIDGET-15 (kept) |
| BookingApproval keeps the sandbox label first among notices and re-asks on a price change | `BookingApproval.test.tsx` (kept) plus new "the sandbox pill follows the title" |
| Only streamed error cards are alerts (#290) | `ConnectedChat.test.tsx`, the two alert tests (kept) |
| Primary actions are pills at 44 px; every new icon is Lucide | new `WidgetParts.test.tsx`, "the primary action is a 44 px pill"; review |
| The footer dot sits on the first line of wrapped provenance | new `SourceLabel.test.tsx`, "aligns the dot to the first line" |
| Hover and focus transitions 150 to 200 ms, off under reduced motion | new `WidgetParts.test.tsx`, "uses motion-ok transitions only" |
| Parity rows W01, W02, W05, W16 to W19, W21, W22, R16, C18 to C20, H02, H04, H07, H16, H18, A03, G01 | the tests named |

**Screenshots:** every `dev-widgets-*` image (the frame changes every kind), `trip-*` and `s-sample-lisbon-*` (widgets in the panel and the copy). Review each against `chat-widgets/assets/after-*.webp`; the undesigned kinds are checked for "frame only" change.

**Visual review:** `/dev/widgets` at the four widths, light and dark, every section; a live chat on a working trip showing Choices, a brief, a web result and an error card.

**Dependencies:** G2d merged (shares the `trip-*` screenshots and, through `WidgetFrame`, every widget file G2c touched). **Owner-only:** no. **Questions settled (14 Dec 2026):** P3; N4 moves "Add to trip" to 3c, so 3b adds no "Add to trip" button.

---

## 3c: "Add to trip" (new issue `[166]`, closes)

Added by the owner's answer to N4 ("Build inside batch G", 14 Dec 2026). Built as its own PR straight after 3b, so the backend endpoint and contract change are reviewed apart from the restyle (agent's call, register 14 Dec 2026).

**Goal:** a side answer in the chat (a place fact card that is not already in the trip's place section) has an "Add to trip" button that pins it to the trip's place, offered only when the trip has a chosen place and the card is about it (owner, 15 Dec 2026); once pinned, the button becomes "Already in your trip · View" (owner, 15 Dec 2026), and the card shows in the place section. Web results never have the button (WIDGET-15, decision 0017).

**Data contract first:**
- `schemas/trip.schema.json`: `pinned` is today an always-empty list. It becomes a list of `{ message_seq: integer; widget_index: integer; kind: string; pinned_at: string (date-time) }`, pointing at a stored widget, never copying it, so the card keeps its own source label and age.
- OpenAPI (FastAPI): `POST /v1/trips/{trip_id}/pinned` with body `{ message_seq, widget_index }`; responses `200` (the updated `pinned` list; pinning the same widget twice returns the same list, not an error), `404` (no such trip, or no such message or widget, with no hint which), `409` with a problem body for a widget that cannot be pinned (`web_results`, `unloadable`, `choices`, `brief_summary`, `booking_approval`, or a widget in an `error` state). `WorkingTrip` gains `pinned`.
- `make api-types` regenerates `frontend/src/lib/api/schema.d.ts`.

**Who may pin:** only a holder of the working trip's id, the same capability that reads the trip today (`GET /v1/trips/{trip_id}`). The sample trip (`sample-lisbon`) is read-only: a pin answers `404` like an unknown trip. A shared trip (`/s/[shareId]`) is frozen and never shows the button; when share ids exist on the backend, a share id must never be accepted as a trip id here (a test in this PR asserts the route accepts only the `TripId` format, and the share route, when built, adds its own). The log line carries the trip id's hash and the kind only, never message text.

**Files:** backend: `backend/src/app/api/trips.py`, `backend/src/app/trips/` (store and a migration adding the pinned rows, `alembic`), `backend/src/app/contract/trip.py`, `schemas/trip.schema.json`, `schemas/samples/trip/sample-lisbon.json` (`pinned: []` stays), `backend/tests/api/test_trips_pinned.py` (new), `backend/tests/contract/test_trip.py`; website: `frontend/src/components/widgets/AddToTrip.tsx` (+ test), `WidgetFrame.tsx`, `ConnectedChat.tsx` (+ test), `TripSections.tsx` (pinned cards in the place section), `frontend/src/lib/trips.ts` (+ test), `frontend/e2e/journeys.spec.ts`; screenshots `dev-widgets-*` and `trip-*` that show a side answer.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Pinning a side answer adds it to `pinned` and to the place section, with its own source label | `test_trips_pinned.py::test_pinning_a_fact_card_adds_it_once`; `page.test.tsx`, "shows a pinned card in the panel, and offers nothing in the chat while no place is chosen" (the panel shows pins in their own section until #369 builds the place section; `TripSections` takes no `pinned` prop) |
| Pinning twice is harmless | `test_trips_pinned.py::test_pinning_twice_returns_the_same_list` |
| Web results, unloadable, choices, brief, booking and error cards can't be pinned | `test_trips_pinned.py::test_unpinnable_kinds_answer_409` (parametrised); `ConnectedChat.test.tsx`, "a web_results reply has no Add to trip button (WIDGET-15)" (kept) |
| Unknown trip, message or widget answers 404 with no hint | `test_trips_pinned.py::test_unknown_trip_message_or_widget_is_404` |
| The sample trip is read-only | `test_trips_pinned.py::test_the_sample_trip_cannot_be_pinned` |
| Only a `TripId`-shaped id is accepted | `test_trips_pinned.py::test_a_malformed_id_is_rejected` |
| The log line holds no message text | `test_trips_pinned.py::test_the_log_line_has_kind_only` |
| The button becomes "Already in your trip · View" (owner, 15 Dec 2026; View brings the card into view) after a pin and after a reload; a failed pin shows an error and leaves the button | `AddToTrip.test.tsx`, "becomes Already in your trip", "shows Already in your trip, with a View, for a card pinned before a reload", "a failed pin keeps the button and says so"; `Workspace.test.tsx`, "a card added from the chat shows in the panel at once, and View focuses it"; `journeys.spec.ts`, "a working trip with no chosen place offers no Add to trip" (no browser journey can give a working trip a place until #369) |
| A shared trip never shows the button | `SharedTrip.test.tsx`, new "shows no Add to trip" |
| 44 px target, Lucide icon, motion-ok only | `AddToTrip.test.tsx`, "is at least 44 px" |

**Screenshots:** none new (agent's call, 15 Dec 2026): a working trip has no chosen place yet (#369), so no browser journey can show the button or a pin; the pin flow is tested in `AddToTrip.test.tsx` and `Workspace.test.tsx`. A screenshot is added when #369 gives a working trip its place. **Visual review:** a working trip at 390 and 1440 px, light and dark: before and after a pin, a failed pin, the place section with a pinned card.

**Dependencies:** 3b merged (the frame and `ActionButton`). **Owner-only:** no (a migration is not on the list; no new dependency). **New traveller wording** ("Add to trip", "Already in your trip", the failed pin message) goes to the owner's copy review.

---

## Page 3: shared trip dossier (#313, closes)

**Goal:** `/s/[shareId]` becomes the frozen read-only dossier: the frameless header with one primary action, the photo-and-map masthead, the frozen notice and brief strip, the sticky index and the two-column dossier, each figure "as of" the share date.

**Data contract:** none. The privacy rule (`share.include_budget_and_travellers`) and `asOf` are unchanged.

**Files:** Create `frontend/src/components/trip/SharedHeader.tsx` (+ test), `SharedMasthead.tsx` (+ test), `SharedDossier.tsx` (+ test), `frontend/e2e/shared.spec.ts`; modify `SharedTrip.tsx` (+ test), `frontend/src/app/s/[shareId]/page.tsx` (+ test), `TripMap.tsx` (a `variant="banner"`: non-interactive, fitted to the hotel and Day 1 stops), screenshots `s-sample-lisbon-*`.

**Interfaces:** `<SharedHeader asOf={string | null} sample={boolean} />` (`SiteHeader nav={false}`; badge "Shared trip · as of {date}" or "Shared trip"; How it works; one "+ Plan your own trip" primary pill); `<SharedMasthead trip asOf />` (`PlaceHero` with "as of" provenance, and `TripMap variant="banner"` with the route caption and, per Question N2, the "Explore {place}" pill); `<SharedDossier trip asOf />` (index order per the owner's answer to Question S1, recommended place, stay, days, compare with the brief kept as chips in the frozen strip; from 1024 px two columns: key facts rows on the left; stay, days and compared places on the right; one column below; rows stacked below 640 px). Copy: the shipped sentences stay ("Shared trip, as of {date}"; "This is a copy of a trip, frozen on {date}. Fares and advice can change after that date, so check each source before you plan around it."; "Compared N places: you chose {place}"). The render's wording ("Shared trip · as of {date}", "Frozen on {date}. Fares and advice can change after that date — check each source before you plan around it.", "Lisbon was chosen") is copy Question C1.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| One primary "Plan your own trip", none in the body | `SharedHeader.test.tsx`, "shows one Plan your own trip"; `s/[shareId]/page.test.tsx`, "links to Plan your own trip" (kept) |
| Read-only: no Edit, Choose, Add, Swap, Share, New trip or chat | `s/[shareId]/page.test.tsx` (kept) |
| Budget and travellers left out everywhere without the opt-in (Review Focus 3) | `SharedTrip.test.tsx`, "leaves them out by default" (kept), new "leaves budget and travellers out of every part of the dossier" |
| Every label "as of" the share date; no date anywhere when `asOf` is missing | `SharedTrip.test.tsx`, "shows the date it is given…" (kept), new "shows no date anywhere when asOf is missing" |
| The masthead shows the photo only when the intro has one (only the sample trip, N1); a real shared trip shows the title band with no empty frame | `SharedMasthead.test.tsx`, "a shared trip with no photo shows the title band only", "the sample's photo shows its credit" |
| Key facts as rows with "as of"; UK shared trip shows no FCDO row | `SharedDossier.test.tsx`, "key facts are rows with their as-of labels", "a trip without advice shows no FCDO row" |
| Stay, days (empty and error days left out, as today) and compared places | `SharedTrip.test.tsx` hotel and "Compared 1 place" tests (kept); `SharedDossier.test.tsx`, "leaves out empty and failed days" |
| The chosen place is marked by words and border, not the highlight alone | `SharedDossier.test.tsx`, "marks the chosen place with the word Chosen" |
| The banner map: hotel and Day 1 stops, route caption, credit visible; failure keeps the lists | `SharedMasthead.test.tsx`, "the banner map shows the route caption and credit", "keeps the day list when the map fails" |
| Centred 1200 px container with 32 px padding at 1440; 16 / 24 px below; no sideways scroll; 44 px targets | `shared.spec.ts`, "fits at {width}", "every control is at least 44 × 44 px" |
| Parity rows R13, R14, C12 to C14, H05, H06, H09 to H12, H14, H17, W03, W13, W14 | the tests named |

**Screenshots:** `s-sample-lisbon-*`. **Visual review:** `/s/sample-lisbon` at the four widths, light and dark; a share with the opt-in and one without; `asOf` missing; the map failed.

**Dependencies:** 3c merged (round order), and so 3b (card frame), G2b (`PlaceHero`, index), G2c (`FactRow`) and G2d (`dayRoutes`). **Owner-only:** no. **Questions settled (14 Dec 2026):** N1, N2, S1, C1.

---

## Page 1 PR 3: "Near me" and `/privacy` (#297, closes)

Tasks 3.1 to 3.5 are in [the Page 1 plan](2026-12-13-page1-welcome-v2.md#pr-3-near-me-and-privacy-297). Re-checked against Pages 2, 3 and 3b: no later design changes the chip, the composer footer or the privacy claims; Page 2's follow-up composer has no "Near me" (the footer slot stays empty there). Two additions: the privacy claims table's OpenFreeMap row now also covers the trip and shared-trip maps (G2a, Page 3), and the PR's parity rows are C01 to C03, C07, H15 and A08 on `/`.

**Dependencies:** PR 1 merged (PR 2 is merged). **Owner-only:** no (`frontend/next.config.ts` is not on the list). **Questions first:** 8, 9.

---

## Round order

> **Replaced by batch H (14 Dec 2026):** [2026-12-14-batch-h.md](2026-12-14-batch-h.md) builds batch G as one serial lane in slot 1, with other tickets in slot 2. The slot 2 sub-work in the table below (G2d's marks in round 4, PR 3's Tasks 3.1 and 3.2 in round 5) is not split out; each PR builds whole in its turn.

Decision 0021: two builds at a time at most, only with no shared file (the handover files `status.md`, `backlog.md` and the register excepted), heavy checks one at a time, merges one at a time. Owner's rule for this batch: two screenshot-regenerating PRs never run at the same time. Every PR in batch G regenerates screenshots, so batch G is **one serial lane**; slot 2 takes only work with no screenshot and no shared file.

| Round | Slot 1 | Slot 2 | Why |
|---|---|---|---|
| 1 | PR 1 (tokens, layout, live map, `/explore`) | none from batch G | It regenerates all 87 baselines and changes `tokens.css`, `csp.ts`, `package.json`: everything else depends on it. Slot 2 may take a non-website ticket (for example #307, #308, #309, #320 on the backend or data) |
| 2 | G2a (frame and map) | none from batch G | Changes `Workspace.tsx`, the trip page and `trip-*`; nothing else can start without its frame |
| 3 | G2b (panel and sheet) | none from batch G | Changes `TripPanel`, `sections.tsx`, `TripSections.tsx`, `trip-*` and maybe `s-sample-lisbon-*` |
| 4 | G2c (fact rows) | G2d's `marks/*` pure functions only (new files, unit tests, no screenshots) | No shared file: G2c edits widgets and `TripSections.tsx`; the marks are new files. G2d waits to wire `TripMap.tsx` and `TripSections.tsx` and to regenerate `trip-*` until G2c merges |
| 5 | G2d (wire marks, text alternative) | PR 3's Tasks 3.1 and 3.2 only (`tools/build_near_me_towns.py`, `frontend/src/lib/nearMe/*`: no screenshots, no shared file) | PR 3's chip, page and screenshots wait for its own round |
| 6 | 3b (chat widgets) | none from batch G | Regenerates every `dev-widgets-*`, `trip-*` and `s-sample-lisbon-*` image; touches every widget file |
| 7 | 3c ("Add to trip") | none from batch G | Backend endpoint, contract and the button on side answers; needs 3b's frame (owner's answer to N4) |
| 8 | Page 3 (shared trip) | none from batch G | Regenerates `s-sample-lisbon-*`; needs 3b's frame |
| 9 | PR 3 ("Near me", `/privacy`) | none from batch G | Regenerates `home-*` and `explore-*`; last, as the owner ordered |

After each merge, the next PR (and any slot-2 branch) merges `main`, reruns `make check-fast`, and gets a fresh Codex review if its branch changed.

---

## Old map tickets: actions for the owner

The agent does not close or edit these on GitHub; the owner (or the main session, on the owner's word) does:

- **#93 `[58]`** stays open; its body is rewritten: "Built as batch G's G2a (`docs/superpowers/plans/2026-12-13-batch-g-redesign.md`). `maplibre-gl`, the CSP and the map core land in Page 1 PR 1 (#297); this issue draws the trip map, its pins and error state in the Page 2 frame." Closed by G2a's PR.
- **#166 `[92]`** stays open; retitle to "[92] Build the map-first trip layout in the website (Page 2 panel and sheet)" (the fact rows moved to #242 on 9 Dec 2026), body pointing at G2a (the frame) and G2b (the panel and sheet). Closed by G2b's PR.
- **#242 `[132]`** stays open; body updated: rows for seven kinds (adds `fare_card` and `sea_conditions`, per the Page 2 render), detail reachable per Question P2; the shared page's rows come with Page 3. Closed by G2c's PR.
- **#241 `[131]`** stays open; body updated: round Compare pins (photo pins wait for `[165]`), captions per Question 7. Closed by G2d's PR.
- **#302** gets milestone "Build 3" and is closed by G2d's PR, with its unbuilt scope listed and moved (see G2d).
- **#313** gets milestone "Build 3"; closed by Page 3's PR.
- **#297** gets milestone "Build 3"; PR 1 refs it, PR 3 closes it. A comment links this plan (its body still describes v1 in places).
- **#296** gets a comment: batch G builds Pages 1, 2, 3 and 3b in nine PRs (3c, "Add to trip", added by the owner's answer to N4), in this plan's order.
- **#185** gets a comment: G2a draws the trace rows from each reply's widget sources (owner's answer to N3, 14 Dec 2026); #185 later makes them real tool steps. **#184** gets a comment: the follow-up pills wait for it.
- **#247** (768 and 1024 px screenshots) stays out of batch G and is best built after it, so the baselines change once more, not in the middle.
- **Backlog numbers:** #297, #302 and #313 have no order number and no row in `backlog.md`; give each one when the new issues are made.

## New issues for the owner to create

| Title | Milestone | Why |
|---|---|---|
| `[164] Restyle the inline chat widgets to the approved Studio & Map sheet (3b)` | Build 3: Facts about one place | 3b has no issue of its own |
| `[165] Place photo: choose the photo source and add the photo to the place widgets` | Build 3: Facts about one place | Pages 2 and 3 draw a hero photo; the contract has no photo field and the owner put the photo in step 3 (register, 9 Dec 2026). Needed whatever Question N1's answer |
| `[166] "Add to trip": pin a side answer to the trip's place` | Build 3: Facts about one place | 3b draws the button; no backend endpoint or button exists today (`Trip.pinned` is always empty). Built in batch G as PR 3c (owner's answer to N4) |

`[164]` to `[166]` are the next free order numbers on 13 Dec 2026 (the highest open is `[163]`, #320); check again before creating. Once they exist, `backlog.md` gets a row for each, and for #297, #302 and #313.

---

## Agent's calls (defaults; the owner can change them)

1. **The Unavailable colour** is `--color-status-warning` (`#9A4310` light, `#F5A665` dark), not the 3b review's `#9A3412` / `#FDBA74`: the token table in `design-direction.md` is the source of colour, and both pass (6.59:1 and 8.70:1 on the card colours, worked with the WCAG formula, 13 Dec 2026).
2. **The sheet opens at Half**, as the Page 2 review, the direction (§4) and batch C say; the #296 epic's "starting in Peek" is the odd one out.
3. **PR 1 adds every shared token** for the batch, so no later PR edits `tokens.css`.
4. **Sea temperature stays its own row**, not merged into the weather row as the render draws it: each value keeps its own source label, and a merged label would be wrong if Open-Meteo and Open-Meteo Marine ever differ in status.
5. **Rows rearrange, never reword** (register, 29 Nov 2026): where a render's words differ from a widget's copy, the widget's copy stays.
6. **The sample label keeps its shipped words, "Sample trip"**; the renders' "Sample data, not real" is the boards' label. A change is a copy-review item, not part of this batch.
7. **The shared banner map is non-interactive** (batch C's call). The shared index order is not an agent's call: it is Question S1.
8. **The `map` sample's centre** becomes the Wikidata position already in the sample; the hotel's sample point is checked on the live map (G2a).
9. **The highlight is never the only cue** (contrast risk above).
10. **#247 stays out of batch G.**

---

## Self-review

- **Spec coverage:** every item of the four reviews maps to a PR: tokens, header, composer, map, `/explore` (PR 1); the Page 2 frame, panel, sheet, rows, marks (G2a to G2d); the seven widget targets (3b); the dossier (Page 3); "Near me" and `/privacy` (PR 3). Not built, each with an owner question and a home: the hero photo (N1, `[165]`), Explore links and the dining/events bridge (N2), tool-trace rows and follow-up pills (N3), "Add to trip" (N4).
- **Parity:** all 96 inventoried features have a PR and a test; 21 are not drawn by any design and default to keep (P1 to P3).
- **Types:** `Pin`, `SheetHeight`, `FactRow`, `dayRoutes` and `MAP_CAPTIONS` are defined once and used by the later PRs under the same names.
- **Proportion:** PR 1 and PR 3 keep their tasks in the Page 1 plan; this plan gives interfaces and test names, not bodies.

---

## Questions for the owner

Ask in prompt windows, up to four per window. Each answer and its reason are recorded in the register.

### The owner's answers (14 Dec 2026)

All 17 were answered in five prompt windows on 14 Dec 2026, with no reason given unless quoted. The register has one line for each. Where an answer differs from the recommendation, each PR's own section above is changed to match (its contract, files, criteria and tests), and "Changes from the answers" below summarises what each PR now does differently. The questions are kept below as they were asked.

| Question | Answer | Recommended? |
|---|---|---|
| 3. Sizes | "Page reviews (Recommended)": 18 px map radius; the column and heading as each page's review says; `design-direction.md` updated in PR 1 | Yes |
| 4. `/` after a message | "Reuse Page 2 chat (Recommended)" | Yes |
| 5. Welcome map | "Draggable on desktop": drag and zoom from 1280 px, fixed below | No |
| 6. Map card words | "Keep approved words", then, asked again with decision 0011 rule 1 in mind: "approved words as we complete before deploying". The approved words stay; everything the card promises (real fares, weather, events, FCDO advice, Explore) must work before Layover goes public, which step 7's plan checks | No |
| 7. Map credit | "Provider's own credit (Recommended)": OpenFreeMap's credit in full at every width | Yes |
| 8. "Near me" distance | "25 km (Recommended)" | Yes |
| 9a. Privacy link | "Footer link (Recommended)" | Yes |
| 9b. Model provider | "Name Anthropic (Recommended)" | Yes |
| N1. Hero photo | "Sample-only photo": a `photo` field now, filled only on the sample trip with the registered Lisbon photo | No |
| N2. Explore links | "Show all, to /explore": the header link, the place pills and the "Dining & events → Explore" card all go to `/explore` (coming soon) | No |
| N3. Chat parts | "Fake trace from sources" (the agent's label; the option drew trace rows from each reply's widget sources), then, on the row's wording: "'4 checks' as rendered" | No |
| N4. "Add to trip" | "Build inside batch G" | No |
| N5. Phone How it works | "Follow the render": no How it works button in the phone trip header | No |
| S1. Shared index | "Follow Page 3 (Recommended)" | Yes |
| C1. Copy | "Keep shipped, review list (Recommended)" | Yes |
| P1. Trip strip | "Keep on phone (Recommended)" | Yes |
| P2. Row detail | "Rows open full card (Recommended)" | Yes |
| P3. Undrawn parts | "Keep all as now (Recommended)" | Yes |

### Changes from the answers

- **PR 1 (Q5):** the welcome map can be dragged and zoomed from 1280 px, the layout's desktop width, and stays `interactive: false` below it. Agent's calls (register, 14 Dec 2026), not part of the owner's choice: the map also answers the keyboard and takes an accessible name; scroll-zoom needs a modifier key (MapLibre's `cooperativeGestures`) so the page still scrolls past it; it keeps the static credit. The Page 1 plan's test "creates a non-interactive map…" becomes two tests: "is fixed below 1280 px" and "can be dragged and zoomed from 1280 px". **(Q6):** the map card uses the approved words unchanged.
- **G2a (N3):** each finished reply shows a trace row, "{n} checks · {source names} · Show", built from the source labels of that reply's widgets (one per distinct source). "Show" opens the list of those sources with their labels. The row is never shown for a reply with no widgets, and never counts a source twice. The "what is happening now" line (C06) stays while a reply streams. The follow-up pills still wait for #184, and the sample trip's chat keeps its offline state (R21): N3's answer covered the trace rows only. New tests: `TraceRow.test.tsx`, "counts each source once", "shows no row for a reply with no widgets", "Show lists the sources with their labels". **(N5):** the phone trip header has the trip name, Share and New trip only; How it works stays in the desktop map controls and on the other pages (parity row C09 changes; `TopBar.test.tsx` keeps its assertions for the pages that still show the link, and the phone trip header test asserts no How it works link there).
- **G2b (N1):** the data contract gains an optional `photo` on `place_intro` (`{ url, alt, credit, credit_url, licence, licence_url }`, or null), and the JSON Schema, the backend model, the sample and the contract tests change first. Only the sample trip fills it, with `docs/design/boards/photos/lisbon.jpg` (registered in `docs/assets/README.md`, Unsplash Licence); the copy served by the website is registered as its own row before it is committed. A real trip's `photo` is always null, and `PlaceHero` then shows the title band with no empty frame. The credit shows under the photo. New tests: `PlaceHero.test.tsx`, "shows the photo with its credit when the intro has one", "a null photo shows the title band only"; `backend/tests/contract/test_widgets.py`, "only the sample fills photo". `[165]` still chooses the real photo source. **(N2):** `PlaceHero` shows "Explore {place} ↗" linking to `/explore`, and the place section ends with the "Dining & events → Explore" card linking to `/explore`; neither names a dining place or event, and both read as links to a page, not as results.
- **3b and a new PR, 3c (N4):** 3b stays the restyle. "Add to trip" (`[166]`) is built as its own PR, 3c, straight after 3b (agent's call), with its full section above (contract, who may pin, criteria and tests).
- **Round order (N4):** 3c becomes round 7; Page 3 moves to round 8 and PR 3 to round 9. Both stay alone in slot 1.
- **Step 7 (Q6, N2):** before Layover goes public, the welcome map card's promises and every Explore link must lead to working features. The owner turned down trimming ("approved words as we complete before deploying"), so if any is not working at step 7, the owner is asked again; nothing is trimmed or hidden without that answer. Tracked by #336 (`[170]`, Build 7 milestone) and in `status.md`.

### From the Page 1 plan, with new evidence from the later designs

- **3. Which numbers win where the page reviews and the shared direction differ?** The direction says a 16 px map radius, a 40% column (440 to 560 px) and a 40 px heading; the Page 1 review says 552 px, 18 px and 42 px, and Pages 2 and 3 also draw an 18 px map radius (Page 2's column is 416 px).
  - **Follow the page reviews, and update the direction (Recommended):** all three approved pages draw 18 px, so the build matches what you approved by eye; the column width and heading size follow each page's review. One small docs edit in PR 1.
  - Follow the direction: 16 px corners, a 560 px column at 1440 px and a 40 px heading; the pages differ a little from the renders.
- **4. What does `/` look like after the first message?** A declined message stays on `/`, and the Page 1 review shows only the empty page. Page 2 draws a chat column with bubbles, labelled replies and a sticky composer, but only on a trip page, so no approved design shows a declined message on `/`.
  - **Heading at the top, the conversation below it, the composer docked at the bottom of the column, as Page 2's chat column draws it (Recommended):** the pattern already exists in an approved design; no new design round.
  - A design pass for `/` after a message first: adds a review round before PR 1 can finish.

### Also still open from the Page 1 plan

- **5. Should the welcome map move?** Fixed, not draggable **(Recommended)**: it shows no trip, and a draggable map takes focus and phone scrolling for nothing; Page 2 brings the moving map. Or: draggable and zoomable on desktop only.
- **6. The welcome map card promises things not built yet** ("check real fares, weather, events and FCDO advice… or switch to Explore"). Trim to what works today and add each part back as it ships **(Recommended)**: decision 0011 rule 1 asks that nothing shown is invented. Or: keep the approved words.
- **7. The map credit's words, now on every map.** Pages 1, 2 and 3 draw "© OpenMapTiles · © OpenStreetMap contributors" (cut to "© OpenStreetMap" at 390 px), joined to a caption on Pages 2 and 3; OpenFreeMap's own credit is "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" (read 13 Dec 2026). Use the source's own credit, in full at every width, with the caption beside it **(Recommended)**: the words can't drift from the provider. Or: the reviews' custom pill.
- **8. How far can the nearest town be?** 25 km **(Recommended)**, or 50 km.
- **9. The privacy page.** A small "Privacy" footer link at the end of the studio column and below the map card on phones **(Recommended)**, or only from the "Near me" chip and How it works. Name Anthropic as the model provider **(Recommended)**, or "an AI model provider" until step 7.

### New choices the four designs leave open

- **N1. The hero photo on Pages 2 and 3.** The contract has no photo field; you put the photo in step 3 (9 Dec 2026).
  - **Title band without a photo until `[165]` ships (Recommended):** the place name, hero line and source on a calm surface, with the slot ready; no contract change now, and no photo pipeline built twice.
  - Add a `photo` field now and show the registered Lisbon board photo on the sample trip only: matches the renders sooner; a contract change and a sample-only photo path, and step 3 may still change the shape.
  - Build the Unsplash source now: matches the renders for real trips; needs a key, an adapter and its terms work; well beyond this batch.
- **N2. Explore links before Explore exists (Page 6).** Pages 2 and 3 draw "Explore {place} ↗" and a "Dining & events → Explore" card.
  - **The header's Explore goes to `/explore` (coming soon); the place pills and the bridge card wait for Page 6 (Recommended):** no link promises a place's events and lands on "coming soon".
  - Show them now, all pointing at `/explore`: matches the renders; each tap lands on "coming soon".
  - Add a `/explore/{place}` coming-soon page: matches the renders more closely; one more page, and the place in the address must be checked against the trip so it never shows made-up text.
- **N3. Chat parts the designs draw with no data behind them yet:** the tool-trace rows ("4 checks · Fares, weather… · Show"), the follow-up pills ("Where to eat in Alfama"), and the sample trip's conversation.
  - **Leave them out until their issues ship (#185 tool steps, #184 suggestions); the sample trip's chat shows its offline state (Recommended):** nothing invented; the chat keeps today's "what is happening now" line.
  - Draw the trace rows from the sources of each reply's widgets now: close to the render; it lists sources, not real tool steps, so it could mislead.
- **N4. "Add to trip" on side answers** (3b draws it; nothing behind it exists).
  - **Build it later as `[166]`, and show no button until then (Recommended):** it needs a backend endpoint and the "Already in your trip" rule from the information architecture.
  - Build it inside batch G: matches the render; adds backend and contract work to 3b.
- **N5. How it works on the phone trip header.** Page 2's phone header draws only the trip name, Share and New trip.
  - **Keep a 44 px `?` How it works button in the phone trip header (Recommended):** every page keeps How it works one tap away, as today; three small buttons still fit at 390 px.
  - Follow the render: How it works only from the desktop map controls and other pages.

- **S1. The shared trip's section index** (a change to parity row C13). Today the shared index lists Brief, Compare, the place, Stay and Days. The Page 3 render lists the place, Stay, Days and Compare: no Brief entry (the brief's chips move into the frozen-notice strip at the top, so nothing is lost) and Compare last.
  - **Follow Page 3: the brief as chips in the frozen strip, the index place, Stay, Days, Compare (Recommended):** it is what you approved; the brief's content stays on the page; costs one `order` prop on the index and one test.
  - Keep today's index with a Brief entry and Compare second: the dossier keeps a Brief section as well as the strip, unlike the render.
- **C1. Copy where the renders' words differ from the shipped words** (the default keeps the shipped words; any change goes through your copy review):
  - fact row labels: "Cost estimate" (render "Known costs"), "Travel advice" ("FCDO travel advice"), "Weather in {months}" ("Weather in May"; corrected 14 Dec 2026), "Flights" ("Flights (MAN → LIS)");
  - the shared trip: "Shared trip, as of {date}" ("Shared trip · as of {date}"); "This is a copy of a trip, frozen on {date}. Fares and advice can change after that date, so check each source before you plan around it." ("Frozen on {date}. Fares and advice can change after that date — check each source before you plan around it."); "Compared 3 places: you chose Lisbon" ("Lisbon was chosen");
  - the sample label: "Sample trip" ("Sample data, not real").
  - **Keep the shipped words for now, and send the render's words to your copy review as one list (Recommended):** no approved wording is rewritten without you; the screens match the renders except for these phrases.
  - Use the render's words now: closer to the renders; each change edits tested copy.

### Features no design draws (parity; the default is keep)

- **P1. The trip strip ("{trip} · {n} facts ready · View trip") on the phone Chat tab.** Page 2 draws the switcher badge and the Peek bar instead.
  - **Keep it on the phone Chat tab (Recommended):** it is the one-tap way from the chat to the trip; it is hidden from 1280 px, where the panel is visible.
  - Move its job to the switcher badge and remove it.
  - Remove it.
- **P2. The detail behind the one-figure rows:** the climate chart and its table, the cost breakdown with listing counts, the money conversion, the daylight times (no render draws a daylight row) and the place introduction's paragraphs.
  - **Keep it: each row opens its full card in place, and the place paragraphs stay under the hero (Recommended):** nothing is lost; one small disclosure per row.
  - Rows only in the panel; the full cards stay in the chat and the gallery.
  - Remove the detail.
- **P3. Pages, widgets and states no approved render shows,** kept as now in the new tokens and frame: the link-not-found, error and global-error pages and How Layover works (Pages 4 and 5 are not designed yet), the limit-reached notice, `fare_list`, `transport_route`, `public_holidays`, `unloadable`, the map's places list, the full hotel list with "Stay here" and "Skip", every day state, the booking states other than waiting, the Compare states other than chosen, the chat's own Try again, "Not sent" and "what is happening now" line, the "Web results stay in the chat" line, and the empty trip panel's honesty line.
  - **Keep all of them as now (Recommended).**
  - Keep all except the ones you name, each then moved or removed with its own register line.
