# Pages 4 to 6 of the redesign: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan PR by PR. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): each PR gets a fresh subagent, its own worktree and branch, and follows "How work flows" in `AGENTS.md`. Nothing here is built until the owner has agreed this plan and answered "Questions for the owner".

**Goal:** build the last three approved Studio & Map pages (Page 4 How Layover works, Page 5 Recovery, edge and loading states, Page 6 Explore a destination) in six pull requests, after batch G, without dropping any feature the website has today.

**Architecture:** Pages 4 and 5 are website-only and reuse batch G's parts: tokens, `SiteHeader`, `BaseMap`, `TripMap variant="banner"` (Page 3), `FactRow` (G2c), `PlaceHero` and the served Lisbon photo (G2b), `TraceRow` (G2a). Page 6 is data first: one backend PR adds the Explore contract, the place lookup, a sights source and one endpoint (`GET /v1/explore/{slug}`) that joins dining (#304) and sights, with each section's own state; then the website PR builds `/explore` and `/explore/[place]`; events (Ticketmaster) come last, after the owner's key and terms re-check. No model call anywhere in Explore.

**Tech stack:** as batch G: Next.js 16, React, Tailwind v4 over `tokens.css`, `lucide-react` 1.77.0, `maplibre-gl` 6.x, Vitest, Playwright with axe; FastAPI, Pydantic, pytest, `httpx`, Alembic. **No new package** (see Global Constraints).

**Spec:** `docs/design/reviews/how-it-works/review.md` (v7), `recovery/review.md` (v1), `explore/review.md` (v1), each with its `assets/after-*.webp`; `docs/design/design-direction.md`; register lines of 13 Dec 2026 (Pages 4, 5, 6, dining, events, Near me, Ticketmaster key later, the `/explore` coming-soon page); [batch G plan](2026-12-13-batch-g-redesign.md) (Global Constraints, owner's answers of 14 Dec 2026); [batch F plan](2026-12-13-batch-f.md) F6 (#304, the dining contract); `docs/references/discovery-sources.md`. Issues: #322 (Page 4), #324 (Page 5), #326 (Page 6), #304, #296 (epic).

## Global Constraints

Batch G's Global Constraints apply unchanged (product integrity, no test deleted or weakened, feature parity, WCAG 2.2 AA and the contrast risk, logo guardrail, Lucide only, reduced motion, media register, live services out of the merge check, approved wording, British English, checks, reviews, owner-only). In addition:

- **No new dependency.** Date controls are native `<input type="date">`; OpenStreetMap `opening_hours` is shown as tagged, never parsed into "open now"; the bottom sheet is G2b's; the place search is a plain ARIA combobox. Any package (a date picker, an opening-hours parser, a geohash library) stops the build and goes to the owner.
- **No figure typed by hand.** Page 4's ledger and comparison strip are drawn from the sample trip (`getSampleTrip()`, measured from `SAMPLE_TODAY`), not from the render's numbers ("£96", "22°C / 14°C", "about £780"). Where the sample's figure differs from the render, the sample wins and the PR lists the difference. "17 data sources" is `SOURCES.length`, never the typed "17".
- **Sample label.** Sample figures carry the shipped "Sample trip" label (owner's answer C1, 14 Dec 2026: keep shipped words); the renders' "Sample data, not real" joins C1's copy-review list.
- **No em-dash in traveller copy** (owner, 13 Dec 2026). New test helper `expectNoEmDash(container)` in `frontend/src/test/copy.ts`, used by every page test in this plan.
- **Every new outside source** gets its `docs/references/data-sources.md` row with its terms before its first call (rule 5), recorded responses under `backend/tests/recorded/<provider>/` with `captured_at` and `source`, no key, no personal data; its `live` test is the only thing that rewrites the recording.
- **Explore sends no position anywhere.** "Near me" is batch G PR 3's `useNearMe`: only the town name leaves the device, and Explore's URL carries a place slug, never coordinates.
- **Owner-only:** no PR here changes `.claude/settings.json`, `.claude/hooks/`, rulesets or CI permissions. Putting the Ticketmaster key into the sandbox or hosting secrets, and adding `app.ticketmaster.com` to the sandbox proxy, are owner steps (infrastructure), listed under P6c.

## Review Focus

1. **Page 4 when the sample can't be read.** `/how-it-works` becomes a request-time page (it reads the sample through the API). If the API fails, the page still renders: the ledger and strip show "Not known" rows, never a 500 and never a typed figure. Test: P4, `page.test.tsx`, "still renders when the sample trip can't be read".
2. **A source fails on Explore.** Dining down, sights up: the dining section says Unavailable with "Try again"; sights and the map stay. No section ever shows "0 places" for a failure. Test: P6b, `ExploreSections.test.tsx`, "a failed section shows its banner and keeps the others".
3. **Missing values on Explore cards.** No opening hours → "Opening hours: Not known" (never "Closed"); no diet tag → "Not known" (never "No"); no price → "Price: Not known" (never "£0" or "Free"); FHRS "0" shown as 0, a missing rating "Not known". Tests: P6b, `DiningCard.test.tsx`; P6c, `EventCard.test.tsx`.
4. **The Ticketmaster key never leaks.** It travels as a query parameter, so recordings, logs and traces must strip it. Test: P6c, `test_ticketmaster.py::test_the_key_is_never_recorded_or_logged`.
5. **Error pages never show the raw error.** The restyle keeps digest-only wording. Test: P5a, `error-message.test.tsx`, "shows the server's reference, never the error's message" (kept).

---

## Feature parity

Owner, 13 Dec 2026: "be careful that the redesigns are not dropping any features". Read from the code and tests on 14 Dec 2026 (`frontend/src/app/how-it-works/*`, `not-found.tsx`, `error.tsx`, `global-error.tsx`, `error-message.tsx`, `components/LimitReached.tsx`, `components/widgets/WidgetFrame.tsx` and `WidgetParts.tsx`, `components/chat/ChatLog.tsx`, `e2e/*.spec.ts`) and from batch G's plan for what it adds (`/explore`, "Near me", `/privacy`). `frontend/src/app/explore` does not exist on `main` yet; batch G PR 1 creates the coming-soon page. **Default: keep.** A removal needs a recorded owner answer; an approval of a page that says it removes something counts (as batch G R02).

### Page 4: How Layover works

| ID | Feature today | In the redesign | PR | Test |
|---|---|---|---|---|
| HW01 | One h1 "How Layover works"; page title "How Layover works · Layover" | h1 becomes the approved headline; the title stays | P4 | `page.test.tsx`, "has one h1 and the six parts in order" becomes "has one h1, the approved headline" (listed as changed); `pages.spec.ts`, "is titled" (kept) |
| HW02 | Header: no self-link; "Plan a trip" → `/` | `SiteHeader` with "+ Plan a trip" pill | P4 | `page.test.tsx`, "does not link to itself in the top bar, and still offers Plan a trip" (kept; `+` is an `aria-hidden` icon, so the name stays) |
| HW03 | Sticky section index (6 anchors) | Removed: v7 review §1.2 names the double sticky bar as a fault; approval of 13 Dec 2026 is the answer | P4 | "links to … the section index anchors" removed, listed with that reason |
| HW04 | "What Layover does" (brief, three places, days) | Hero lead and Row 2 text | P4 | new "explains the brief, the comparison and Not known" |
| HW05 | Agent team diagram and its text alternative | Removed: register 13 Dec 2026 ("agent-team section") | P4 | "lists the agent team…" loses its two agent assertions, listed with the register line |
| HW06 | Six rules, each with a one-line explanation | Six promise pills (approved words); the explanations are **removed** (owner's answer to Q1, "Drop them", 14 Dec 2026) | P4 | new "shows the six promises"; new "shows no explanation lines" |
| HW07 | 17 sources, each with link, Gives, Terms; checked 19 Nov 2026 | `<details>` drawer, closed by default | P4 | "lists … each data source with its terms" kept as "lists every source with its link, Gives and Terms in the drawer" (h3 count `SOURCES.length`) |
| HW08 | Link to the data sources list on GitHub; "Layover on GitHub" button | Removed: register 13 Dec 2026 ("zero GitHub link") | P4 | "links to the code on GitHub" becomes "has no link to Layover's GitHub" |
| HW09 | "No evaluation results yet", no invented % | Footer line (approved) | P4 | "says there are no evaluation results yet and invents none" (kept; text match becomes a substring, listed) |
| HW10 | Sandbox booking stated | Hero dot and footer line | P4 | new "says booking is sandbox only" |
| HW11 | No Sample label (no sample shown) | The page now shows sample figures: every one carries "Sample trip" | P4 | "holds no Sample trip label" becomes "labels every sample figure Sample trip" (listed) |
| HW12 | axe, CSP, fonts, no sideways scroll, screenshot | Unchanged | P4 | `pages.spec.ts` (kept); `how-it-works-*` regenerated |
| HW13 | e2e "shows its six parts and says there are no results yet" | Two rows, promises, drawer | P4 | becomes "shows the two rows, the promises, the drawer and no results" (listed) |

### Page 5: recovery, edge and loading states

| ID | Feature today | In the redesign | PR | Test |
|---|---|---|---|---|
| RC01 | 404: one h1, "Link not found" kicker, privacy wording (never says a trip existed) | Same words, editorial stage | P5a | `not-found.test.tsx`, "shows the board's wording…" (kept) |
| RC02 | 404: "Plan a new trip" → `/`, "How Layover works" → `/how-it-works` | Pills at 44 px | P5a | `not-found.test.tsx`, "offers Plan a new trip and How Layover works" (kept) |
| RC03 | `/trip/abc`, `/s/abc`, any unknown path answer 404 with security headers | Unchanged | P5a | `journeys.spec.ts`, "answers 404 with the link-not-found page"; `headers.spec.ts` (kept) |
| RC04 | 404 header: logo home | `SiteHeader current={null}` | P5a | new `not-found.test.tsx`, "marks neither Plan nor Explore as current" |
| RC05 | Error: digest only, never the message; copes with a non-Error; Try again; `<title>` | Same, with "Back to Layover" added; Try again at 44 px | P5a | `error-message.test.tsx` (all four, kept); new "Back to Layover links home" |
| RC06 | Global error brings its own document and `globals.css` | Same, plus the illustration | P5a | `global-error.test.tsx` (batch G PR 1, kept); new "shows the illustration with its alt text" |
| RC07 | Limit reached: status role named by its heading, approved words, no quota number, gallery only | Spot art added; still gallery only (wired in step 7) | P5a | `LimitReached.test.tsx` (both, kept); new "states no number" |
| RC08 | Every widget's loading state: `role="status"` "Loading {title}", `aria-busy` | Shimmer bars of the filled height | P5b | each widget test "loading: …" (22 kinds, kept) |
| RC09 | `Skeleton` static under reduced motion | Shimmer, static under reduced motion | P5b | new `WidgetParts.test.tsx`, "Skeleton is hidden from screen readers and static under reduced motion" |
| RC10 | Choices and ComparisonTable own loading shapes | Kept, restyled | P5b | `Choices.test.tsx`, `ComparisonTable.test.tsx` loading tests (kept) |
| RC11 | Chat "Layover is answering…" status while a reply streams (C06) | A pill in the trace row's place: words per **Question Q2** | P5b | `ConnectedChat.test.tsx`, "keeps what is happening now outside the log…" (kept) |

### Page 6: Explore (features batch G adds before it)

| ID | Feature before Page 6 | In the redesign | PR | Test |
|---|---|---|---|---|
| EX01 | `/explore` coming-soon page: one h1, a way back to planning, title "Explore · Layover" | The landing (search, Near me, chips); "Plan" in the switcher is the way back | P6b | `explore/page.test.tsx`, "says Explore is coming soon and links back to planning" becomes "the landing has one h1, search, Near me and four chips, and links to Plan" (listed); `pages.spec.ts` title (kept) |
| EX02 | Footer "Privacy" link on `/explore` (PR 3) | Kept in the rail and sheet footer | P6b | new `ExploreLanding.test.tsx`, "keeps the Privacy link" |
| EX03 | "Explore {place} ↗" and the "Dining & events → Explore" card go to `/explore` (N2) | Go to `/explore/{slug}` when the place resolves, else `/explore` | P6b | `PlaceHero.test.tsx`, `ExploreBridge.test.tsx` link assertions updated (listed); "names no venue" (kept) |
| EX04 | `/privacy` lists outside services and what they receive | Gains Overpass, FSA and Wikivoyage for Explore (P6b), Ticketmaster (P6c) | P6b, P6c | `privacy/page.test.tsx`, new "lists every Explore source" |
| EX05 | `Permissions-Policy: geolocation=(self)`; Near me sends only a town | Unchanged; Explore reuses `useNearMe` | P6b | `next.config.test.ts`, `near-me.spec.ts` (kept); new `explore.spec.ts`, "Near me on Explore sends no position" |

---

## The PRs at a glance

| PR | Issue | Branch | Size | Screenshots it regenerates |
|---|---|---|---|---|
| P4, How Layover works | #322 (closes) | `feat/how-it-works-studio` | M | `how-it-works-*` |
| P5a, recovery pages | #324 (refs) | `feat/recovery-pages` | M | `trip-abc-*`, `dev-widgets-notices-*`, new `dev-widgets-recovery-*` |
| P5b, loading skeletons | #324 (closes) | `feat/p5b-loading-skeletons` | M | every `dev-widgets-*` with a loading state |
| P6a, Explore data | #326 (refs) | `feat/explore-data` | L (backend only) | none |
| P6b, Explore pages | #326 (refs) | `feat/explore-pages` | L | `explore-*`, new `explore-lisbon-*` |
| P6c, events | #326 (closes) | `feat/explore-events` | M | `explore-lisbon-*` |

#322 `[176]`, #324 `[177]` and #326 `[178]` were numbered, given milestones and backlog rows by the batch H planning PR (14 Dec 2026).

---

## P4: How Layover works (#322, closes)

**Goal:** `/how-it-works` becomes the v7 consumer page: frameless header, hero split (headline, lead, three dots, banner map with the sample ledger), Row 2 (Lisbon photo with the comparison strip, explanation, three status pills), closing band (six promises, sources drawer, "Ready for your next break?", footer line).

**Data contract:** none. Reads `getSampleTrip()` (already in `frontend/src/lib/samples.ts`) inside a `TimeProvider` at `SAMPLE_TODAY`. **Media:** none new: the photo is G2b's `frontend/public/samples/lisbon.jpg` (registered there); the map is Page 3's live `TripMap variant="banner"` on the sample trip (agent's call: no static `shared-1440.jpg` copy, so pins come from the sample, not a picture).

**Files:** modify `frontend/src/app/how-it-works/page.tsx`, `content.ts` (add `PROMISES` with the approved pill words; `SUPERVISOR` and `TEAM_STEPS` removed; `RULES` loses its explanation lines (Q1: "Drop them")), `page.test.tsx`, `frontend/e2e/journeys.spec.ts`; create `frontend/src/components/howItWorks/SampleLedger.tsx`, `ComparisonStrip.tsx`, `SourcesDrawer.tsx`, `PromisePills.tsx` (+ a test each), `frontend/e2e/how-it-works.spec.ts`, `frontend/src/test/copy.ts`; screenshots `how-it-works-*`.

**Interfaces:**
- `<SampleLedger trip={Trip | null} />`: two `FactRow`s from the trip's `fare_card` and `climate_chart` (G2c row variants, their own copy and `SourceLabel`); a missing trip or widget gives a "Not known" row.
- `<ComparisonStrip trip={Trip | null} />`: one pill per compared place from `comparison_table` (Page 3's compared-place pill), each with its total and label; a place with no stay figure says "Stay Not known".
- `<SourcesDrawer sources={typeof SOURCES} />`: `<details>`, summary "See all {n} data sources & licences" with `n = sources.length`; inside, every source with link, Gives, Terms and "checked 19 Nov 2026" (as today).
- `<PromisePills promises={typeof PROMISES} />`.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| One h1, the approved headline; header has "+ Plan a trip" and no How it works self-link | `page.test.tsx`, "has one h1, the approved headline"; "does not link to itself…" (kept) |
| Ledger and strip figures come from the sample, each with "Sample trip" and its own label | `SampleLedger.test.tsx`, "rows come from the sample's fare and climate widgets"; `ComparisonStrip.test.tsx`, "one pill per compared place with its label"; `page.test.tsx`, "labels every sample figure Sample trip" |
| Empty and error: a missing widget or an unreadable sample shows Not known, never a figure or a 500 (Review Focus 1) | `SampleLedger.test.tsx`, "a missing widget shows Not known"; `page.test.tsx`, "still renders when the sample trip can't be read" |
| The banner map fails: ledger, credit and photo stay | `how-it-works.spec.ts`, "keeps the ledger and the credit when the map style is refused" |
| Every source in the drawer with link, Gives, Terms; count from the list | `SourcesDrawer.test.tsx`, "lists every source", "the count is the number of sources" |
| Six promises, with no explanation lines (Q1: "Drop them") | `PromisePills.test.tsx`, "shows the six promises", "shows no explanation lines" |
| No GitHub link to Layover; no em-dash; never "safe" | `page.test.tsx`, "has no link to Layover's GitHub", "has no em-dash"; `tools/check_copy.py` |
| "Explore places" → `/explore`; "+ Start planning" → `/`; footer line says no results and sandbox only | `page.test.tsx`, "the closing links go to Explore and planning", "says there are no evaluation results yet and invents none" (kept) |
| Gutters 16 / 24 / 152 px, no sideways scroll, every link, pill and `<summary>` at least 44 × 44 px, motion off under reduced motion | `how-it-works.spec.ts`, "fits at {width}", "every control is at least 44 × 44 px", "reduced motion turns off transitions" |
| Parity rows HW01 to HW13 | the tests named there |

**Agent's calls:** the Python holidays library's link goes to its documentation site (`https://holidays.readthedocs.io`), not GitHub, so the page has no GitHub link at all; listed in the PR. Comment on #41 (Nuitee is "considered and not used", so not in the drawer) and #35 (mood scenes: the page now uses the Lisbon photo); the owner decides whether to close them.

**Screenshots and visual review:** `how-it-works-*` (map canvas masked); 390, 768, 1024, 1440 px, light and dark, drawer open and closed, map failed. **Dependencies:** batch G merged (PR 1, G2b, G2c, Page 3). **Owner-only:** no. **Questions first:** Q1.

---

## P5a: recovery pages (#324, refs)

**Goal:** 404, error, global error and the limit-reached notice in the v1 recovery design, with the two illustrations.

**Media (blocker check):** `lost-link.webp` and `paused-journey.webp` are registered at `docs/design/reviews/recovery/assets/` (`docs/assets/README.md`, rows of 13 Dec 2026), but the rows say only "Generated for Layover by the agent": the tool and its terms are not named (**Question Q3**). The served copies, `frontend/public/illustrations/lost-link.webp` and `paused-journey.webp`, each get their own register row before they are committed (as G2b did for `lisbon.jpg`).

**Data contract:** none.

**Files:** create `frontend/src/components/recovery/RecoveryStage.tsx` (+ test), the two served illustrations, `frontend/e2e/recovery.spec.ts`; modify `not-found.tsx`, `error-message.tsx`, `global-error.tsx`, `LimitReached.tsx` and their tests, `frontend/src/app/dev/widgets/page.tsx` (a "Recovery" section: `ErrorMessage` with a fake digest, and `LimitReached`), `docs/assets/README.md`; screenshots.

**Interfaces:** `<RecoveryStage art="lost-link" | "paused-journey" kicker? title titleAs="h1" | "h3" actions={ReactNode}>{body}</RecoveryStage>`: illustration floated on the surface (no box), fixed `width` and `height` so it causes no layout shift, descriptive `alt` (review guardrail). `not-found.tsx` uses `SiteHeader current={null}`; `error.tsx` uses `SiteHeader` only if it has no server-only code (else the logo link alone); `global-error.tsx` has no header and uses a plain `<a href="/">` and `<img>`, so a broken layout can't break it again.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| 404 keeps its words, links and status | `not-found.test.tsx` (both, kept); `journeys.spec.ts` (kept); new "shows the lost-link art with its alt text" |
| Error keeps digest-only wording (Review Focus 5); Try again and "Back to Layover" | `error-message.test.tsx` (four, kept); new "Back to Layover links home", "shows the paused-journey art" |
| Global error brings its own document | `global-error.test.tsx` (kept) plus "shows the illustration with its alt text" |
| Limit reached keeps its words, status role, no number, and adds the art; still gallery only | `LimitReached.test.tsx` (kept), new "states no number" |
| The kicker never relies on the amber highlight for contrast (light highlight is 2.89:1, batch G) | `tools/check_contrast.py`; review: text in a passing token, amber icon only |
| Try again and every recovery pill at least 44 × 44 px; no sideways scroll; gutters 16 / 24 / 152 px | `recovery.spec.ts`, "every control is at least 44 × 44 px" (on `/trip/abc` and `/dev/widgets#recovery`), "fits at {width}" |
| Parity rows RC01 to RC07 | the tests named there |

**Pre-flight note:** batch G's constraint "no illustration on `/` or `/trip/[tripId]`" and `design-direction.md` ("map-free recovery") meet `LimitReached`, which step 7 will show on those pages. The Page 5 approval puts the art there; P5a adds a line to `design-direction.md` naming the limit-reached notice as the one exception.

**Screenshots:** `trip-abc-*`, `dev-widgets-notices-*`, new `dev-widgets-recovery-*`. **Visual review:** `/trip/abc` and the gallery section at the four widths, light and dark; halo check on both themes. **Dependencies:** batch G PR 1 (and the whole of batch G merged, for the screenshot lane). **Owner-only:** no. **Questions first:** Q3.

---

## P5b: zero-layout-shift loading skeletons (#324, closes)

**Goal:** loading placeholders have the exact height of what replaces them (fact rows, compared-place cards, the chat's trace row) and shimmer, static under reduced motion.

**Data contract:** none. **Files:** modify `WidgetParts.tsx` (`Skeleton` gains `shape: "line" | "row" | "card" | "pill"`), `WidgetFrame.tsx` (default loading body uses `Skeleton`), `FactRow.tsx` (`loading` prop), `ComparisonTable.tsx` (loading card), `TraceRow.tsx` (pending pill, per Q2), `frontend/src/app/globals.css` (one `@keyframes`; motion tokens from PR 1, no `tokens.css` edit), tests; create `frontend/e2e/loading.spec.ts`.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Every kind's loading state keeps its busy status and name | each widget's "loading: …" test (kept) |
| A fact row, a compared-place card and a trace row keep their height from loading to filled | `loading.spec.ts`, "{shape} keeps its height from loading to filled" (gallery specimens, measured with `boundingBox`) |
| Shimmer is hidden from screen readers and static under `prefers-reduced-motion: reduce` | `WidgetParts.test.tsx`, "Skeleton is hidden from screen readers and static under reduced motion"; `loading.spec.ts`, "reduced motion shows no animation" (`animationName` is `none`) |
| The pending pill says only what Q2 allows, and goes when the reply ends | `TraceRow.test.tsx`, "the pending pill shows while streaming and goes at the end" |
| Parity rows RC08 to RC11 | the tests named there |

**Screenshots:** every `dev-widgets-*` with a loading state (shimmer frozen by `reducedMotion: "reduce"` in the screenshot run, so images are stable). **Dependencies:** P5a merged. **Owner-only:** no. **Questions first:** Q2.

---

## P6a: Explore data (#326, refs)

**Goal:** the backend can answer "what is in this place on these dates" for dining and sights, from one endpoint, without a model, with every value labelled and cached within each source's terms.

**Data contract first** (in this order, before any adapter: Pydantic models, `python -m app.contract.export`, samples, contract tests, then the OpenAPI route and `make api-types`):

```python
class ExplorePlace(BaseModel):          # from backend/src/app/data/places.json
    qid: str; name: str; country: str; slug: str; position: GeoPoint | None
    # None for the 1,773 places.json entries with no position (corrected 14 Dec 2026 from 1,772; counted 14 Dec 2026, e.g.
    # Dibër Municipality Q13037427, Akrotiri and Dhekelia Q37362). Never 0, 0.

class Sight(Part):
    osm_id: str; name: str
    kind: Literal["attraction", "museum", "gallery", "viewpoint", "castle", "monument"]
    position: GeoPoint
    wikidata: str | None
    opening_hours: str | None          # OSM verbatim; None shown "Not known"
    website: HttpUrl | None
    summary: str | None                # Wikivoyage listing text, only when its wikidata id matches
    summary_source: SourceLabel | None # set exactly when summary is set

class SightsResult(BaseModel):          # extra="forbid", frozen; same states and rules as DiningResult
    place: str; state: Literal["filled", "empty", "error"]; sights: list[Sight]; sources: list[SourceLabel]

class EventsResult(BaseModel): ...      # defined here, filled in P6c (fields below)

class ExploreResult(BaseModel):
    place: ExplorePlace; date_from: date; date_to: date
    dining: DiningResult                # #304's source contract, unchanged
    sights: SightsResult
    events: EventsResult | None         # None: events not offered (no key, or before P6c)
```

`EventsResult` fields (so P6c adds no contract change): `state` (`filled | empty | error`), `events: list[Event]`, `sources`; `Event`: `id`, `name`, `start_date: date`, `start_time: time | None` (local, as given), `venue: str | None`, `position: GeoPoint | None`, `url: HttpUrl`, `price: EventPrice | None`, `category: str | None`; `EventPrice`: `currency` (ISO 4217), `min: Decimal`, `max: Decimal | None`. Validators: `price` is never 0 made up from a missing value; `min <= max`; `filled` needs at least one event and a Ticketmaster label.

Files: `docs/references/data-sources.md` (Overpass row widened to sights, Wikivoyage row to "See" listings, before any call), `backend/src/app/contract/explore.py`, `schemas/sources/sights.schema.json`, `schemas/sources/events.schema.json`, `schemas/explore.schema.json` (generated), samples `schemas/samples/sources/sights/*.json`, `events/*.json` (marked sample), `schemas/samples/explore/lisbon.json`, `york.json`, `backend/tests/contract/test_explore.py`.

**Endpoints:**
- `GET /v1/places?q={text}`: at most 8 `ExplorePlace`, name or alias prefix, case and accents folded (the chat's place normaliser reused); `q` under 2 characters gives `[]`.
- `GET /v1/explore/{slug}?from=&to=`: `200 ExploreResult` whenever the place resolves, even when every source fails (each section says so); `404` unknown slug; `409` with `{"choices": [ExplorePlace]}` for a shared name ("Which country is {name} in?", register 13 Dec 2026); `422` when `to < from` or the range is over 31 days (agent's call). Dates per Q5.
- `slug`: lower-case ASCII of the name (`unicodedata` folding, standard library). A name shared across countries adds `-{country}`. A slug still shared after that within one country (11 pairs on 14 Dec 2026, for example Lohne Q539693 and Löhne Q14863 in Germany, Aracoiaba and Araçoiaba in Brazil) adds `-{qid}` in lower case to every member of the group, so the slug stays stable when the list is refreshed. Unique by a test over the whole place list.
- **A place with no position** (`position` None) still resolves: the endpoint answers `200` with the place, and every section that needs coordinates (dining, sights, events) is in its `error` state with an Unavailable label and the reason "Layover has no map position for this place" (new wording, for the owner's copy review). No Overpass, Wikivoyage or Ticketmaster call is made. The page shows the country view on the map and no pins. Never an empty list, never 0.

**Sources:** dining is #304's `dining.py` unchanged. Sights: the #304 Overpass client with a second query (`tourism=attraction|museum|gallery|viewpoint`, `historic=castle|monument`, nearest 20), plus Wikivoyage "See" listings from the guide Layover already reads (decision 0008), matched **only** by Wikidata id, never by name. Caching: a `source_cache` table (Alembic migration), keyed by source, place and dates, 24 hours, so a repeat visit shows "Cached, {age}"; a daily cap on uncached Overpass calls well inside the Overpass row's limits (the figure quoted from `data-sources.md` in the code comment), beyond which the section is Unavailable. #66 (public route rate limits) gets a comment.

**Amended 14 Dec 2026 (owner's answers and the pre-push review):** Explore opens only for towns and cities ("Towns and cities only (Recommended)"): `/v1/places` leaves countries and regions out, and `/v1/explore/{slug}` for one answers 409 with eight towns (the places of the same country nearest its listed position; the list has no population) or 404 when it has none. The no-position test therefore uses Dibër Municipality (Q13037427, a place), not Akrotiri and Dhekelia (Q37362, a country). The daily cap stays at 200 ("200 a day, limits before launch (Recommended)"). Dates must lie from yesterday to today + 366 days (422 outside). Overpass calls go one at a time per server process. Cache keys use the country and QID.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Contracts validate; samples validate; export is current | `test_explore.py`, "summary needs its source", "events price min is never above max", "filled sights need an OpenStreetMap label"; `test_samples.py`, "explore samples validate"; `make check` export check |
| Every slug in the place list is unique; shared names get a country; same-country collisions get the Wikidata ID | `tests/explore/test_slugs.py::test_slugs_are_unique`, `::test_shared_names_carry_the_country`, `::test_lohne_and_loehne_get_their_wikidata_ids` |
| A place with no position resolves; its coordinate sections are Unavailable with the reason; no outside call is made | `tests/explore/test_contract.py::test_a_place_may_have_no_position`; `tests/api/test_explore.py::test_a_place_with_no_position_makes_no_calls` (uses Akrotiri and Dhekelia, Q37362) |
| Place search: prefix, accents, at most 8, short query empty | `tests/api/test_places.py` (four tests) |
| Unknown slug 404; shared name lists choices; bad range 422 | `tests/api/test_explore.py::test_unknown_place_is_404`, `::test_a_shared_name_offers_choices`, `::test_a_reversed_or_long_range_is_422` |
| Sights read from the recorded Lisbon and York answers; missing tags are None | `tests/sources/test_osm_sights.py::test_reads_sights_from_the_recording`, `::test_missing_tags_are_none` |
| Wikivoyage text joins a sight only by Wikidata id | `test_osm_sights.py::test_summary_only_by_wikidata_id` (a hand-made listing with the same name and a different id gets no summary) |
| One source failing leaves the others filled (Review Focus 2) | `test_explore.py::test_sights_failing_keeps_dining`, `::test_dining_failing_keeps_sights` |
| A cached answer is labelled Cached with its age; past 24 h it is fetched again | `tests/explore/test_cache.py::test_a_repeat_is_cached_with_its_age`, `::test_a_stale_entry_is_refetched` |
| Over the daily cap the section is Unavailable, not empty | `test_cache.py::test_over_the_cap_is_unavailable` |
| `events` is None in this PR | `test_explore.py::test_events_are_not_offered_yet` |
| With no dates, the range is today to today + 30 days (owner's answer to Q5); given dates are used as sent | `tests/api/test_explore.py::test_no_dates_means_the_next_30_days`, `::test_given_dates_are_used` |
| The Overpass row's use widens to sights and the Wikivoyage row covers "See" listings, before the first call (rule 5) | review: `docs/references/data-sources.md` in this PR |

Recordings: `backend/tests/recorded/overpass/sights-lisbon.json`, `sights-york.json`, written by the `live` tests `tests/sources/test_osm_sights.py::test_record_sights_lisbon` and `::test_record_sights_york` that keep only the tags read (no phone, email, address or operator). **Screenshots:** none. **Dependencies:** #304 and #305 merged. **Owner-only:** no (a migration is not on the list). **Questions first:** Q5.

---

## P6b: Explore pages (#326, refs)

**Goal:** `/explore` (landing) and `/explore/[place]` as approved: rail and inset map from 1280 px, map and Peek / Half / Full sheet below; search, Near me, filters (All, Dining, Sights; Events per P6c), dates, source-labelled cards, map pins, selected-pin card, partial-source banners, "Plan a trip →".

**Files:** create `frontend/src/app/explore/[place]/page.tsx` (+ test), `frontend/src/components/explore/ExploreLanding.tsx`, `ExploreWorkspace.tsx`, `PlaceSearch.tsx`, `CategoryFilter.tsx`, `DateRange.tsx`, `ExploreSections.tsx`, `DiningCard.tsx`, `SightCard.tsx`, `PinPreview.tsx`, `explorePins.ts` (+ a test each), `frontend/src/components/layout/BottomSheet.tsx` (extracted from G2b's `TripSheet`; `TripSheet` wraps it and every `TripSheet.test.tsx` assertion stays), `frontend/src/lib/explore.ts` (+ test), `frontend/src/data/fsa-descriptors.json` (the FSA's wording for each FHRS value, with source URL and date checked, quoted, never typed from memory), `frontend/e2e/explore.spec.ts`; modify `frontend/src/app/explore/page.tsx` (+ test), `PlaceHero.tsx`, `ExploreBridge.tsx`, `Composer.tsx` (`initialText`), `WelcomeStudio.tsx` (reads `?q=` into the composer, never sends it), `frontend/src/app/privacy/page.tsx`, `content.ts` (FSA row in the sources drawer), `pages.spec.ts`; screenshots.

**Amended 14 Dec 2026 (pre-push review of P6a):** a Wikivoyage summary is shown with "CC BY-SA 4.0" beside it and a link to the guide page (the licence of the text; `data-sources.md`, Wikivoyage row), and a card with no summary shows none.

**Interfaces:**
- `explorePins(result: ExploreResult, filter: Filter): Pin[]` (G2d's `Pin`, `kind` extended with `"dining" | "sight" | "event"`): an item with no position gives no pin, never `0, 0`.
- `<DiningCard venue />`: name, type, cuisine; `opening_hours` verbatim or "Opening hours: Not known"; each `diet:*` as tagged or "Not known"; UK `rated`: "FHRS {value} ({descriptor})" or "FHIS {value}", its date and "Contains public sector information licensed under the Open Government Licence v3.0."; `not_known`: "Hygiene rating: Not known"; `not_in_scheme`: no hygiene line; `unavailable`: "Hygiene rating: Unavailable". No stars, ever.
- `<ExploreSections result onRetry(section) />`: one section per source; `error` shows "{Section} unavailable right now" with a 44 px "Try again" that refetches; `empty` names the source ("OpenStreetMap lists no places to eat here"), never "0".
- "Plan a trip →" goes to `/?q={encoded prompt}`; the welcome composer shows it, focused, unsent. "Add to a new trip" opens `/?q={place and venue name}` the same way, unsent (owner's answer to Q6, "Prefill the message").
- Place thumbnail: none until `[165]` (owner's N1 answer: a real place has no photo yet); the banner shows the title band.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Landing: one h1, search, Near me with its privacy note, four chips, Plan link, Privacy link | `ExploreLanding.test.tsx`; `explore/page.test.tsx` (changed, listed) |
| Unknown place → 404 page; shared name → "Which country is {name} in?" with choices | `explore/[place]/page.test.tsx`, "an unknown place is not found", "a shared name offers its countries" |
| Missing hours, diet and rating show Not known; FHRS 0 stays 0; non-UK venues show no hygiene line; no stars (Review Focus 3) | `DiningCard.test.tsx` (one test each) |
| Sights show OSM and Wikivoyage labels separately; a sight without summary shows no empty quote | `SightCard.test.tsx` |
| A failed section shows its banner and Try again and keeps the others (Review Focus 2); an empty one names its source | `ExploreSections.test.tsx` |
| Filters narrow cards and pins together; a card and its pin select each other; the highlight ring never stands alone (bold name and `aria-current`) | `CategoryFilter.test.tsx`; `explorePins.test.ts`, "no position, no pin"; `explore.spec.ts`, "selecting a card marks its pin" |
| Dates live in the URL; a reversed range can't be sent; with no dates the picker shows today to today + 30 days; a link from a trip carries the trip's dates (Q5) | `DateRange.test.tsx`, including "defaults to the next 30 days" and "takes the dates from a trip link" |
| "Add to a new trip" opens `/` with the place and venue name in the composer, unsent; nothing is stored (Q6) | `PinPreview.test.tsx`, "Add to a new trip fills the composer and sends nothing" |
| Near me fills the place and sends no position; abroad says it works only in the UK | `explore.spec.ts`, "Near me on Explore sends no position", "a position in France says UK only" |
| "Plan a trip →" prefills and never sends | `WelcomeStudio.test.tsx`, "a q link fills the composer and sends nothing" |
| Map fails: list, banners and credit stay; the sheet's full height never covers the credit | `explore.spec.ts`, "the map falls back when the style is refused", "the sheet keeps the credit visible at 390 px" |
| Layout switches at 1280 px; gutters 16 / 24 px; 44 px targets; no sideways scroll; no em-dash; never "safe" | `explore.spec.ts`, "fits at {width}", "every control is at least 44 × 44 px"; `expectNoEmDash` in each component test |
| Parity rows EX01 to EX05; `TripSheet.test.tsx` unchanged after the extraction | the tests named there |

**Screenshots:** `explore-*`, new `explore-lisbon-*` (recorded API answer through Playwright route mocking; map canvas masked). **Visual review:** landing and `/explore/lisbon` and `/explore/york` at four widths, light and dark, sheet at three heights, a failed section, the map failed. **Dependencies:** P6a and P5a merged (the 404 page), batch G merged. **Owner-only:** no. New traveller wording (empty and error lines, the prefill prompt) goes to the owner's copy review, listed in the PR.

---

## P6c: events from Ticketmaster (#326, closes)

**Goal:** the Events filter and event cards, from the Ticketmaster Discovery API, labelled, with "Price: Not known" when no price is given.

**Owner steps, in order** (the build waits for each):
1. Create a free Ticketmaster developer account and key (no cost; "5000 API calls per day", discovery-sources.md).
2. Re-read the terms with the agent (last read: "last updated 27 June 2023"): the agent re-reads them on the build day, updates the `discovery-sources.md` row and adds the `data-sources.md` "Chosen" row with the date; the owner confirms in a prompt window, recorded in the register. If the terms changed in a way that clashes, stop.
3. Put `TICKETMASTER_API_KEY` in the local `.env` (the agent never reads `.env` files) and in the sandbox and hosting secrets (infrastructure, owner-only).
4. Allow `app.ticketmaster.com` through the sandbox's network proxy (the owner's private infrastructure repository).

**Data contract:** none new (P6a's `EventsResult`). **Files:** create `backend/src/app/sources/ticketmaster.py`, `backend/tests/sources/test_ticketmaster.py`, `backend/tests/recorded/ticketmaster/lisbon.json`, `york.json`, `frontend/src/components/explore/EventCard.tsx` (+ test); modify `backend/src/app/settings.py` (optional key), `.env.example` (placeholder), `backend/src/app/api/explore.py`, `CategoryFilter.tsx`, `privacy/page.tsx`, `content.ts` (Ticketmaster row), docs rows; screenshots `explore-lisbon-*`.

**Interfaces:** `async def events_for(place: ExplorePlace, date_from, date_to) -> EventsResult`: searches by the place's position and a radius (agent's call, 15 km, a register line), the dates, sorted by date, one page of 50; prices parsed as `Decimal` from the JSON text (`parse_float=Decimal`), never through a float. No key → `events = None` and the Events filter is hidden. Event content is cached at most 24 hours (the terms' "reasonable periods" and "within 24 hours" removal). No event data goes to a model.

**Acceptance criteria and tests:**

| Criterion | Test |
|---|---|
| Events read from the recorded answers; a missing price is None; min and max kept as given | `test_ticketmaster.py::test_reads_events_from_the_recording`, `::test_a_missing_price_is_none` (Working: the recording's `priceRanges` quoted) |
| No key: no call and `events` is None | `::test_no_key_offers_no_events` |
| 429, timeout or bad body: `error`, dining and sights unchanged | `::test_a_refusal_is_an_error`; `test_explore.py::test_events_failing_keeps_the_rest` |
| The key is never in a recording, log line or trace (Review Focus 4) | `::test_the_key_is_never_recorded_or_logged` |
| The card shows name, local date and time, venue, link; "Price: Not known" when none; the price in its own currency, never converted; "Smaller local events may be missing" | `EventCard.test.tsx` (one test each) |
| An event with no venue position has no pin | `explorePins.test.ts`, "an event without a position gives no pin" |
| `/privacy` says Ticketmaster receives the place and dates from Layover's server, nothing about the visitor | `privacy/page.test.tsx`, "lists every Explore source" |
| The live test is marked `live` and alone rewrites the recordings | `::test_live_ticketmaster_rewrites_the_recording` |

**Dependencies:** P6b merged; owner steps 1 to 4. **Owner-only:** no for the code; steps 3 and 4 are the owner's. **Questions first:** Q4.

---

## Round order

After batch G's nine rounds. One screenshot lane (batch G's rule: two screenshot-regenerating PRs never run at once); slot 2 takes only P6a, which has no screenshot.

| Round | Slot 1 | Slot 2 | Why |
|---|---|---|---|
| Batch G round 6 or 8 | (batch G) | P6a, once #304 is merged | Backend only; never beside G2b or 3c, which also regenerate `schema.d.ts` |
| 10 | P4 | P6a, if not done | Needs Page 3's banner map and G2c's rows |
| 11 | P5a | none | Shares the gallery screenshots with P5b |
| 12 | P5b | owner steps for P6c may start | Touches every widget's loading body |
| 13 | P6b | none | Needs P6a and P5a's 404 |
| 14 | P6c | none | Needs P6b and the owner's key and terms check |

After each merge, the next PR merges `main`, reruns `make check-fast`, and gets a fresh Codex review if its branch changed.

## Agent's calls (defaults; the owner can change them)

1. Page 4's map is the live banner map on the sample trip, not a static image copy.
2. The holidays library's link goes to its documentation site, so the page has no GitHub link.
3. `global-error.tsx` has no header and plain HTML elements.
4. `LimitReached` stays gallery-only; step 7 wires it.
5. Explore's sights join Wikivoyage text only by Wikidata id.
6. Explore caches each source for 24 hours, labelled Cached with its age, with a daily cap on uncached Overpass calls.
7. Event prices show in the event's currency, not converted.
8. Explore shows no place photo until `[165]`.
9. Ticketmaster search radius 15 km; a date range of at most 31 days.

## Questions for the owner

**Answered by the owner, 14 Dec 2026** (prompt windows; no reasons given). Each is also a register line.

| Question | Answer | What the build does |
|---|---|---|
| Q1. Page 4 explanations | "Drop them" (over the recommended closed drawer) | The six one-line explanations go; parity row HW06 changes from keep to removed, on this answer. P4 shows the six promise pills only; `RULES` loses its explanation lines; decision 0011 and `.claude/rules/product-integrity.md` keep the full wording |
| Q2. Page 5 loading words | "\"Layover is answering…\" (Recommended)" | The pending pill uses today's tested words |
| Q3. Page 5 illustrations | "You confirm tool + terms (Recommended)" | Owner step before P5a: name the tool that made `lost-link.webp` and `paused-journey.webp` and its terms (nothing in the repository or #325 names it, checked 14 Dec 2026); the register rows are updated first. P5a waits for it; nothing else does |
| Q4. Page 6 events | "Last PR; key when P6b merges (Recommended)" | As planned: P6c last; the owner's four steps (key, terms re-check, secrets, proxy) start when P6b merges; the Events filter is hidden until then |
| Q5. Page 6 dates | "Next 30 days (Recommended)" | Explore with no dates uses today to today + 30 days, with "Change dates" |
| Q6. Page 6 "Add to a new trip" | "Prefill the message (Recommended)" | Opens `/` with the place and venue name in the message box, unsent; no backend change |

The batch-wide order is in [2026-12-14-batch-h.md](2026-12-14-batch-h.md).


Ask in prompt windows, up to four per window; record each answer and reason in the register.

- **Q1. Page 4: the six promises' explanations.** The approved page shows six short pills; today each rule also has a one-line explanation ("A price, rule or opening time comes from a named source, or Layover does not show it."). The approval removed the agent team and the GitHub link, but said nothing about these lines.
  - **Keep them in a second closed drawer, "What each promise means" (Recommended):** nothing lost, the page stays as short as approved, one extra 44 px control.
  - Each pill opens its own line: closer to the render; six small disclosures.
  - Drop them: matches the render exactly; the rules' wording is then only in the decision record.
- **Q2. Page 5: the words in the chat's loading pill.** The approved sheet draws "Checking fares and weather...", but nothing tells the website which tools are running (real tool steps are #185), so the words could be untrue.
  - **"Layover is answering…" in the pill shape (Recommended):** today's tested words, nothing claimed; the pill matches the design.
  - "Checking fares and weather..." as drawn: matches the render; can be wrong for a question about money or holidays.
  - Wait for #185 and show the real tool's name: true and specific; the pill waits.
- **Q3. Page 5: where the two illustrations came from.** The register says "Generated for Layover by the agent" but names no tool or terms, so the right to use them can't be checked.
  - **You confirm the tool and its terms, and the rows are updated before P5a (Recommended):** keeps the approved art; one short check.
  - Redraw them as simple SVG under the illustration guide: no outside terms; new art to approve.
  - Ship the pages without art: no risk; the approved look loses its art.
- **Q4. Page 6: when to get the Ticketmaster key.** The register (13 Dec 2026) says the key is asked for "after the redesign" and "no events work is built before then", but Page 6, part of the redesign, draws events.
  - **Events as the last PR (P6c), the key asked for when P6b merges (Recommended):** the rest of the redesign ships first; until P6c the Events filter is hidden, so nothing says "unavailable".
  - Get the key now and build events inside P6b: Explore ships complete once; the key and terms work come sooner.
  - Ship Explore without events and decide later: smallest work; the approved page lacks a third of its content.
- **Q5. Page 6: which dates Explore uses before you choose.** Events need dates; dining and sights don't. A link from a trip carries its dates.
  - **The next 30 days from today (Recommended):** events show at once; "Change dates" is there.
  - No dates until you pick them: dining and sights show; events ask for dates first.
  - This calendar month: simple; near a month's end it shows few days.
- **Q6. Page 6: what "Add to a new trip" does.** No backend can start a trip with a venue in it.
  - **Open planning with the place and the venue's name in the message box, unsent (Recommended):** no backend change, nothing stored; you edit and send.
  - Start a trip and pin the venue: what the words say; a new endpoint, a contract for pinned venues, more tests.
  - Leave the button out until later: smallest; the preview card differs from the render.

## Self-review

- **Spec coverage:** every element of the three reviews maps to a PR: Page 4 header, rows, band, drawer, footer (P4); 404, error, global error, limit reached, illustrations (P5a); skeletons (P5b); Explore contract, sources, endpoint (P6a); landing, workspace, sheet, cards, banners, Near me (P6b); events (P6c).
- **Parity:** 29 features listed; 4 are removed, each by an approval or register line (HW03, HW05, HW08, and HW06 by the owner's answer to Q1, 14 Dec 2026); the rest are kept or changed with their tests listed.
- **Types:** `Pin`, `FactRow`, `TripMap`, `TripSheet`, `useNearMe`, `DiningResult` are batch G's or batch F's names, used unchanged.
