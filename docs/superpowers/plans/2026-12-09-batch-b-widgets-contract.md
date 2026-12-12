# Batch B: widgets and contract: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan ticket by ticket. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): build one issue per fresh subagent, follow "How work flows" in `AGENTS.md`, and use the "Build order and pairing" section at the end of this plan.

Planned on 9 Dec 2026 from `main` at `ff64fc5`.

**Goal:** the widgets show the same things in the same way, the place widgets get the contract fields the approved boards draw, a widget's "Try again" works or is not shown, the holidays adapter is right for regional holidays, and the brief's nights question carries quick-answer buttons from contract data.

**Architecture:** website changes in `frontend/src/components/widgets/` (one shared helper per job), and contract changes (Pydantic models in `backend/src/app/contract/widgets/`, exported to `schemas/` and `schema.d.ts`) with samples. One new data file (`country_currencies.json`) and one new widget kind (`quick_answers`, with a new `WIDGET` evaluation case). No model call, no new dependency.

**Spec:** GitHub issues #89 `[54]`, #34 `[19]`, #108 `[63]`, #182 `[99]`, #203 `[108]`, #80 `[46]`, #114 `[67]`, #64 `[35]`, #184 `[101]`; decisions 0011 (integrity rules), 0017, 0021; the approved design boards under `docs/design/boards/`; `docs/design/sample-data.md`.

## Global Constraints

- Every ticket follows `AGENTS.md`: one issue per branch (`type/short-description`), test first, `make check` before every push (a subagent runs `make check-fast`; the main session runs `make check`), a fresh-context pre-push review, then a PR with `@codex review`. Squash-merge only under "When merging", one merge at a time, never `gh pr merge --auto`.
- Numbers are test-first (`test-first` skill): each expected figure is worked by hand and cites its source.
- No new dependency, no model call and no spending beyond what a ticket names. No secrets. British English. No attribution lines in commits or PRs.
- Check the official documentation for the pinned version before using any package API, and cite it in `docs/references/third-party.md`.
- Each PR updates `docs/planning/status.md` and `docs/planning/backlog.md` when it changes what is done, open or next, and uses `.github/pull_request_template.md` (feature PRs add "How it works" and "Concepts to learn"; every PR lists "Noticed, not changed", each item also opened as a `noticed` issue).
- Generated files (`schemas/**`, `frontend/src/lib/api/schema.d.ts`, gallery screenshots) are regenerated after merging `main` (`make api-types`, `python -m app.contract.export`, the screenshot refresh), never merged by hand.
- Decision 0021: at most two tickets build at once, only when they share no files (the handover files `status.md`, `backlog.md` and the register in `docs/decisions/README.md` don't count); heavy checks run one at a time; merges are one at a time.
- Stop and ask the owner for: an undecided product choice, a dependency not approved, work well beyond the issue, three failed attempts at one problem, a plan that proves wrong, a finding you dispute, a PR on the owner-only list, or a site the network proxy refuses.
- A new data source gets its row in `docs/references/data-sources.md`, with its terms, before it is used (rule 5). The #34 PR adds the Wikidata currency row.
- No contract field without its source. A missing value is `null` or "Not known", never zero (decision 0011 rule 4).
- Traveller wording follows the approved boards; anything new is listed in the PR for the owner's copy review.

## Review Focus

1. **One shared helper per job** (#89): no widget keeps its own link check, its own "Not known" value or its own missing-source note.
2. **No widget invents a source label.** `FareCard` must not make up a Travelpayouts label; a filled widget with no sources shows "Source: Not known".
3. **Contract changes:** every new field has a validator or a test for its rule, a sample, and its source; `make check` includes `check-api-types`.
4. **#203:** the button appears only where it can work (the latest reply, nothing streaming).
5. **#80:** expected holiday dates are worked from GOV.UK `bank-holidays.json` and cited; the library's failure gives the error state, never a crash.
6. **#184:** the quick answers are Layover's own choices, not facts: the widget carries no departure, price or outside value.

## Summary

| Issue | Title | Size | Owner decision? | Main files touched | Depends on |
|---|---|---|---|---|---|
| #89 | [54] Widget consistency: one link check, one Not known value, source fallbacks | L | No (copy list only) | `frontend/src/components/widgets/` (about 20 widgets), `WidgetFrame.tsx`, `WidgetParts.tsx`, `ProposedParts.tsx`, `SourceLabel.tsx`, `costLines.tsx`, `Widget.tsx`; `schemas/samples/widgets/comparison_table/*.json` | None |
| #34 | [19] No chosen source for a place's currency | M | Decided | `tools/refresh_country_currencies.py` (new), `backend/src/app/data/country_currencies.json` (new), `backend/src/app/sources/currency.py` (new), `docs/references/data-sources.md` | None |
| #108 | [63] Widget polish from build step 1 | M | No (copy list only) | `costLines.tsx` → `costLines.ts`, `ClimateChart.tsx`, `PlaceParts.tsx`, `FareCard.tsx`, `BookingApproval.tsx`, `WidgetFrame.tsx`, `NotKnownWidget.tsx` | #89 |
| #182 | [99] A reloaded reply shows text before widgets | S | No | `schemas/samples/chat/brief-confirmed.json`, `web-results.json`, `schemas/samples/README.md`, `backend/src/app/contract/chat.py` (docstring), tests | None |
| #203 | [108] Widget error states show a "Try again" that does nothing | M | Decided | `PlaceParts.tsx`, `FareCard.tsx`, `BookingApproval.tsx`, `ComparisonTable.tsx`, `components/chat/actions.tsx`, `ChatLog.tsx` | #108 |
| #80 | [46] Holidays adapter: regional lists, error state, name language | M | Decided | `backend/src/app/sources/holidays.py`, `backend/tests/sources/test_holidays.py`, `PublicHolidays.tsx` (empty-state line) | None |
| #114 | [67] Contract fields for the place widgets | M | Decided | `backend/src/app/contract/widgets/money.py`, money schema and samples, `schema.d.ts`, `Money.tsx`, `Daylight.tsx`, `ClimateChart.tsx`, `SourceLabel.tsx` | #34, #89, #108 |
| #64 | [35] No contract state for the pounds-only money card | S | No | `money.py`, `widgets/__init__.py` (`WIDGET_STATES`), `schemas/samples/widgets/money/pounds_only.json` (new), `Money.tsx` | #34, #114 |
| #184 | [101] Quick-answer chips need contract data | L | Decided | new widget kind (contract, schema, samples), `widgets/__init__.py`, `backend/src/app/agents/brief.py`, `Widget.tsx`, new `QuickAnswers.tsx`, `docs/evaluations/cases.md` | #89, #64 |

Counts: 9 issues; 6 owner questions, all answered on 9 Dec 2026; sizes S 2, M 5, L 2. No issue touches an owner-only area. No issue makes model calls or spends money.

---

## #89 [54] Widget consistency (L)

**Goal:** the 20 widgets check links, show Not known and show missing sources in one shared way.

**Approach:** one shared helper per job. `ActionLink` calls `httpUrl` itself (moved from `ProposedParts.tsx` into `WidgetParts.tsx`) and renders plain text, or nothing, for a non-http(s) address; the copies in `HotelList.tsx` and `WebResults.tsx` and `OutLink`'s own check go. One `NotKnownValue` (in `NotKnown.tsx`). `WidgetFrame` shows "Source: Not known" for a filled widget with no sources and no footer note, so the five widgets' own copies (`missingSourceNote`, `FareList`, `ItineraryDay`) go, and `FareCard` stops making up an `{unavailable, Travelpayouts}` label. `ComparisonTable` decides "Unavailable" from each line's own `source` label (`CostLine.source` with status `unavailable`, which the contract already allows), not from widget-level sources, and shows the `not_known` summary. Points 5 to 10 below.

- Point 5 (wording differs between `CostEstimate` and `ComparisonTable`): **Agent's call:** use the wording on the approved boards (`widgets-journey.html`, `compare.html`) in both; list the result for copy review.
- Point 6: `WidgetState` comes from `components["schemas"]` (the generated types); the `Widget` registry gets a typed map (`{[K in Kind]: Component<Extract<…>>}`) instead of `any`.
- Point 7 (clock skew): **Agent's call:** a `captured_at` up to 5 minutes ahead of `now` counts as age 0; further ahead stays "age not known". The 5 minutes is a code constant with a comment, not a product figure.
- Point 8: bus and coach legs get lucide's `Bus` icon (lucide-react is already a dependency; check the icon name on lucide.dev for the pinned version).
- Point 9: add the missing tests (below).
- Point 10 (`AVIASALES_URL`): **Agent's call:** move it into `BookingApproval.tsx`, its only user; nothing else changes.

**Acceptance criteria and tests:**
- A `javascript:` or relative URL in any contract link field renders no link: `WidgetParts.test.tsx` "ActionLink drops a non-http link" (new file), plus one case each in `AdviceCard.test.tsx`, `Daylight.test.tsx`, `FareCard.test.tsx`, `MapWidget.test.tsx`.
- Every kind, filled with `sources: []`, shows "Source: Not known" once: `WidgetFrame.test.tsx` "filled with no sources says Source: Not known", and `Widget.test.tsx` "every kind shows Source: Not known when sources are empty" (loops over the samples).
- `FareCard` error with no sources shows no made-up Travelpayouts label: `FareCard.test.tsx` "error with no sources invents no label".
- One card's unavailable fare does not mark another card's missing fare "Unavailable": `ComparisonTable.test.tsx` "unavailable is decided per line"; the `not_known` summary shows: "shows the not_known summary".
- A `captured_at` 2 minutes ahead shows the age-0 wording; 2 hours ahead shows "age not known": `SourceLabel.test.tsx` "small clock skew", "large clock skew".
- Bus and coach legs show the bus icon: `TransportRoute.test.tsx` "bus and coach legs use the bus icon".
- Mixed live and cached TfL sources: `TransportRoute.test.tsx` "Live TfL plan with a cached step"; advice footer note absent in error and not_known: `AdviceCard.test.tsx` "no footer note in error or not_known".
- `make check` passes, including `check-api-types` and the gallery screenshots (refreshed where the footer changed).

**Files touched:** `frontend/src/components/widgets/`: `WidgetParts.tsx`, `ProposedParts.tsx`, `NotKnown.tsx`, `WidgetFrame.tsx`, `SourceLabel.tsx`, `Widget.tsx`, `AdviceCard.tsx`, `Daylight.tsx`, `FareCard.tsx`, `FareList.tsx`, `MapWidget.tsx`, `HotelList.tsx`, `WebResults.tsx`, `ItineraryDay.tsx`, `TimeDifference.tsx`, `TransportRoute.tsx`, `ComparisonTable.tsx`, `CostEstimate.tsx`, `costLines.tsx`, `BookingApproval.tsx`, and their tests; `schemas/samples/widgets/comparison_table/error.json` and `not_known.json` (line-level unavailable labels); `frontend/e2e/screenshots/pages.spec.ts/dev-widgets-*.png` as needed.

**Depends on:** none. **Owner-only?** No. **Model calls or money?** None.

## #34 [19] A source for a place's currency (M)

**Goal:** choose and record a cited source for "which currency a country uses", and give the backend a tested lookup, so the `money` widget can show its currency line (#114).

**Approach:** (the owner chose the Wikidata data file) a refresh script in the pattern of `tools/refresh_places.py` runs one Wikidata SPARQL query: each country's ISO 3166-1 alpha-2 code (P297) and its current currency (P38, no end date, not deprecated) with the currency's ISO 4217 code (P498) and English label. It writes `backend/src/app/data/country_currencies.json` with the source, query, download date and licence (CC0), keyed by the country's Wikidata ID, which `places.json` already holds for every country. `app/sources/currency.py` gives `currency_for(country_qid) -> CountryCurrency | None` with a Cached source label dated by the download. A country with no currency or with more than one current currency returns None (shown as Not known, never guessed: **Agent's call**). **Refined while building (controller's instruction, 9 Dec 2026; Wikidata's own qualifiers, no hand-picked answers):** a statement counts only when it is not deprecated, has no end time in the past, has no "applies to part" (P518) or "applies to jurisdiction" (P1001) other than the country, and its code matches `^[A-Z]{3}$`; when several remain and exactly one has preferred rank, that one is used. A country left with none or several is Not known; the Netherlands, Denmark (the kingdom) and Taiwan have only part-qualified statements, so they are Not known too. The row goes in the "Chosen" table of `data-sources.md`, and a register line records the choice.

**Acceptance criteria and tests:**
- Portugal (Q45) gives EUR, "euro", Cached with the file's date: `backend/tests/sources/test_currency.py::test_portugal_uses_the_euro` (expected value cited to the Wikidata licensing page (read 9 Dec 2026: Wikidata data is CC0, so P38 and P498 are free to use) and Wikidata Q45 P38 and Q4916 P498, with the date read).
- The UK gives GBP: `test_united_kingdom_uses_pounds` (cited to Wikidata Q145).
- A country with two current currencies gives None: `test_two_currencies_is_not_known`. The builder picks the example from the recorded answer and cites it (Panama, which uses the balboa and the US dollar, is a likely one; not checked against Wikidata yet).
- An unknown ID gives None, never GBP: `test_unknown_country_is_not_known`.
- The script parses a recorded SPARQL answer (`tests/recorded/wikidata/`, with capture date) and drops ended currencies: `tools/test_refresh_country_currencies.py::test_drops_ended_currencies`, `::test_writes_source_and_date`. The live query test is marked `live`.
- `data-sources.md` has the row with terms: reviewer check (rule 5).

**Files touched:** `tools/refresh_country_currencies.py` (new), `tools/test_refresh_country_currencies.py` (new), `backend/tests/recorded/wikidata/` (new recording), `backend/src/app/data/country_currencies.json` (new), `backend/src/app/sources/currency.py` (new), `backend/tests/sources/test_currency.py` (new), `docs/references/data-sources.md`, the register in `docs/decisions/README.md`.

**Depends on:** none. **Owner-only?** No. **Model calls or money?** None (Wikidata is free; one query when the file is refreshed).

## #108 [63] Widget polish (M)

**Goal:** fix the six small look-and-structure points from build step 1.

**Approach:**
1. Rename `costLines.tsx` to `costLines.ts` and update its three importers.
2. **Agent's call:** show the averages period as a visible line under the chart ("Averages for 1991–2020", from `averages_period`), as well as in the table caption. New wording: in the copy list.
3. The low line uses `strokeDasharray="3 4"`, which is dashed: **Agent's call:** change the legend word to "dashed line" so word, swatch and line match; check by eye in the gallery screenshot.
4. `role="alert"` moves from the whole error body to the message line in `ErrorNote` (`PlaceParts.tsx`), `FareCard.tsx` and `BookingApproval.tsx`.
5. `footerNote` gets its own line below the source labels in `WidgetFrame`, checked in light, dark and phone width screenshots.
6. `NotKnownWidget`: drop the "What is missing" row, which repeats the title.

**Acceptance criteria and tests:**
- The period shows without opening the table: `ClimateChart.test.tsx` "shows the averages period by the chart"; no period → no line: "no period, no line".
- The legend says "dashed": `ClimateChart.test.tsx` "legend matches the dashed line".
- The alert holds only the message, not the source label: `PlaceParts.test.tsx` (new) "alert wraps only the message"; same check in `FareCard.test.tsx` and `BookingApproval.test.tsx`.
- `NotKnownWidget` shows the missing text once: `NotKnownWidget.test.tsx` "does not repeat the title".
- Footer note: screenshots refreshed and checked by the `visual-reviewer`.
- `make check` passes.

**Files touched:** `costLines.tsx` → `costLines.ts`, `ComparisonTable.tsx`, `CostEstimate.tsx` (imports), `ClimateChart.tsx`, `PlaceParts.tsx` (+ new `PlaceParts.test.tsx`), `FareCard.tsx`, `BookingApproval.tsx`, `WidgetFrame.tsx`, `NotKnownWidget.tsx`, their tests, gallery screenshots.

**Depends on:** #89 (same files). **Owner-only?** No. **Model calls?** None.

## #182 [99] Text before widgets after a reload (S)

**Goal:** a reply reads the same live and after a reload.

**Finding:** the backend's `reply_events` (`backend/src/app/chat/run.py:120`) always streams a reply's text first and its widgets after, and since PR E1 no route streams the sample files. The approved boards (`screens/chat-web-results.html`, `start-brief-confirmed.html`) also put text first. Only two sample runs, `brief-confirmed.json` and `web-results.json`, send the widget first. So the live stream and the reload already agree; the samples are the odd ones out.

**Approach (Agent's call, the issue's "accept and document" option, no contract change):** reorder the two samples to text then widget, state the rule ("a reply's text comes before its widgets") in `chat.py`'s docstring and the samples README, and add tests that pin it.

**Acceptance criteria and tests:**
- Every sample chat run sends a reply's text before its widgets: `backend/tests/contract/test_chat.py::test_samples_send_text_before_widgets`.
- `reply_events` puts every `ACTIVITY_SNAPSHOT` after `TEXT_MESSAGE_END`: `backend/tests/api/test_chat_run.py::test_reply_events_text_before_widgets`.
- The website tests that stream the two samples still pass with the new order: `ConnectedChat.test.tsx`, `client.test.ts` (updated where they assumed widget first).

**Files touched:** `schemas/samples/chat/brief-confirmed.json`, `schemas/samples/chat/web-results.json`, `schemas/samples/README.md`, `backend/src/app/contract/chat.py` (docstring only), `backend/tests/contract/test_chat.py`, `backend/tests/api/test_chat_run.py`, `frontend/src/components/chat/ConnectedChat.test.tsx`, `frontend/src/lib/chat/client.test.ts`.

**Depends on:** none. **Owner-only?** No. **Model calls?** None.

## #203 [108] "Try again" in widget errors does nothing (M)

**Goal:** a widget's "Try again" either works or isn't shown.

**Approach (the owner chose "Latest reply only"):** `ChatActionsValue` gains an optional `retry`. `ChatLog` gives it only to the latest Layover reply, while nothing is streaming; it resends the traveller's last message, as the chat's own "Try again" does. `ErrorNote`, `FareCard`, `BookingApproval` and `ComparisonTable`'s failed card show "Try again" only when `retry` is there. In the gallery, the trip canvas, a shared trip and older replies, the button is not shown and nothing else replaces it.

**Acceptance criteria and tests:**
- Outside the chat, an error widget shows no "Try again": `PlaceParts.test.tsx` "no Try again without a retry"; same in `FareCard.test.tsx`, `BookingApproval.test.tsx`, `ComparisonTable.test.tsx`.
- In the latest reply, pressing it sends the traveller's last message once: `ConnectedChat.test.tsx` "a widget's Try again resends the last message".
- In an older reply, or while a reply streams, it is not shown: `ConnectedChat.test.tsx` "no widget Try again on an older reply", "no widget Try again while streaming".
- `make check` passes; gallery screenshots of the error states refreshed.

**Files touched:** `frontend/src/components/widgets/PlaceParts.tsx`, `FareCard.tsx`, `BookingApproval.tsx`, `ComparisonTable.tsx`, their tests, `frontend/src/components/chat/actions.tsx`, `ChatLog.tsx`, `ConnectedChat.test.tsx`, gallery screenshots.

**Depends on:** #108 (same files). **Owner-only?** No. **Model calls?** None.

**11 Dec 2026: the plan proved wrong while building.** A resend replays the saved reply (`run.py`), so the button couldn't re-run anything. The owner chose "Remove now, plan retry (Recommended)"; the real retry is #275. #203 now removes the button from every widget error state; the approach above is kept for #275.

## #80 [46] Holidays adapter (M)

**Goal:** the holidays adapter is right for countries with regional holidays, never crashes, and uses the agreed language for holiday names.

**Findings (checked with `holidays` 0.109, the pinned version):**
- GB's national list holds only the holidays common to all four nations. For 2027 it has no Easter Monday and no August bank holiday, which England and Wales have (GOV.UK `bank-holidays.json`). So an English place in August 2027 would show "No public holidays".
- Language support differs by country: GB has `en_GB`; Portugal has `en_US`, `pt_PT` and `uk`; Spain, France and Italy have `en_US` and local languages; none of those has `en_GB`.

**Approach:**
1. Regions (**Agent's call**): keep the national list (no place-to-region data exists), and for a country that has subdivisions in the library, the empty state says regional holidays may still apply instead of a clean "none". New wording in the copy list. Open a `noticed` issue for picking a place's region later.
2. Error: any `Exception` from the library (not only `NotImplementedError` for an unsupported country) gives the `error` state with an Unavailable label, and is logged by type only.
3. Language: British English where the library has it for the country (GB has `en_GB`), otherwise American English as the library gives it (`en_US`), quoted as they come. The language is chosen per country from the library's supported languages, never by translating.

**Acceptance criteria and tests** (each expected value worked by hand and cited):
- GB, May 2027: the two dates 3 May and 31 May 2027, cited to GOV.UK `bank-holidays.json` (`england-and-wales` and `scotland` both list them; the file at `https://www.gov.uk/bank-holidays.json` was read on 9 Dec 2026): `test_holidays.py::test_gb_national_may_2027`.
- GB, August 2027: empty national list, and the widget marks regional holidays as possible; cited to GOV.UK (`scotland` 2 Aug, `england-and-wales` 30 Aug): `::test_gb_august_regional_may_apply`.
- The library raising `RuntimeError` gives `state="error"` with an Unavailable label, and no crash: `::test_library_failure_is_the_error_state`.
- Holiday names use British English where the library has it and American English otherwise, for Portugal (`en_US`) and GB (`en_GB`): `::test_holiday_name_language_pt`, `::test_holiday_name_language_gb`.
- The website shows the regional line in the empty state: `PublicHolidays.test.tsx` "empty with subdivisions says regional holidays may apply".

**Files touched:** `backend/src/app/sources/holidays.py`, `backend/src/app/contract/widgets/public_holidays.py` (only if a flag `has_regions: bool` is needed for the empty line; **Agent's call:** add it, default False), `schemas/widgets/public_holidays.schema.json` and `schema.d.ts` (generated), `backend/tests/sources/test_holidays.py`, `frontend/src/components/widgets/PublicHolidays.tsx` and its test.

Note: the `has_regions` flag makes #80 touch generated files. That is safe beside a website-only ticket (C3 in the cross-batch order), because that ticket touches neither the contract nor `schema.d.ts`.

**Depends on:** none. **Owner-only?** No. **Model calls?** None.

## #114 [67] Contract fields for the place widgets (M)

**Goal:** the place widgets show the details the approved boards draw, each from the contract with its source.

**Approach, point by point:**
- **Money currency line** ("Portugal uses the euro"): `Money` gains `country: str | None`, `currency_name: str | None` and `currency_source: SourceLabel | None`. A validator requires `currency_source` whenever `currency_name` is set (rules 1 and 2). The value comes from #34's lookup.
- **Rate publisher** ("European Central Bank rate for 18 Nov 2026", board wording): `Money` gains `rate_publisher: str | None`, set by the Frankfurter adapter in step 3. **Agent's call:** a field, not text parsed from the source label's name.
- **Daylight "the middle of the month":** no contract change; `dates_set: false` already says so. `Daylight.tsx` shows "15 May, the middle of the month: your dates are not set yet".
- **Climate not known:** no contract change; when one series is missing, `ClimateChart.tsx` adds the board's "The temperatures still show." (or "The rain still shows.").
- **Per-source links:** no contract change; `SourceLabel.tsx` makes the source name a link when `source_url` is an http(s) address (using #89's `httpUrl`), as the boards draw ("Source: Travelpayouts" as a link).
- **Place photo and credit:** left to build step 3's `place_intro` work, when a photo source is chosen (the owner chose "In step 3"). No photo field is added here.

**Acceptance criteria and tests:**
- A `money` widget with `currency_name` and no `currency_source` is rejected: `backend/tests/contract/test_widgets.py::test_money_currency_needs_its_source`.
- The `filled` and `conversion` samples carry Portugal, euro and a Cached Wikidata label from `sample-data.md`: `test_samples.py::test_every_sample_validates` (existing), and `Money.test.tsx` "shows Portugal uses the euro with its source".
- Without a currency source, no currency line shows: `Money.test.tsx` "no currency line without a source".
- "European Central Bank rate for 18 Nov 2026" shows when `rate_publisher` is set, and "Rate for 18 Nov 2026" when not: `Money.test.tsx` "names the rate's publisher", "no publisher, plain rate date".
- Daylight with `dates_set: false`: `Daylight.test.tsx` "says the middle of the month".
- Climate with no rain series: `ClimateChart.test.tsx` "one series not known, the temperatures still show".
- A source with `source_url` renders a link; a `javascript:` URL renders plain text: `SourceLabel.test.tsx` "links the source name", "no link for a non-http address".
- `make check` passes (schemas, `schema.d.ts` and screenshots regenerated).

**Files touched:** `backend/src/app/contract/widgets/money.py`, `schemas/widgets/money.schema.json` (generated), `frontend/src/lib/api/schema.d.ts` (generated), `schemas/samples/widgets/money/filled.json`, `conversion.json`, `schemas/samples/trip/sample-lisbon.json` (its money widget), `backend/tests/contract/test_widgets.py`, `frontend/src/components/widgets/Money.tsx`, `Daylight.tsx`, `ClimateChart.tsx`, `SourceLabel.tsx` and their tests, screenshots (`dev-widgets-money-*`, `-daylight-*`, `-climate-chart-*`, `trip-sample-lisbon-*`, `s-sample-lisbon-*`).

**Depends on:** #34 (the currency source), #89 (`httpUrl`, `SourceLabel.tsx`), #108 (`ClimateChart.tsx`). **Owner-only?** No. **Model calls?** None.

## #64 [35] The pounds-only money card (S)

**Goal:** the `money` widget has a contract state for a place that uses pounds, as the approved edge-states board draws it.

**Approach (Agent's call: follow the approved board `screens/edge-gbp.html`):** a `money` widget in state `filled` with the currency line from #34 and #114 (`currency_source` set, `to_currency` = "GBP") and no rate. A validator: when the place's currency is GBP, there is no rate and no conversion. It therefore has a source (the currency label), so no change to the "kinds that need no source" list is needed, which answers the issue's question. `WIDGET_STATES["money"]` gains `pounds_only`, with a sample. `Money.tsx` shows the board's line "This place uses pounds sterling, so there is no exchange rate to show."

**Acceptance criteria and tests:**
- The sample `money/pounds_only.json` validates, and every kind still has every state: `test_samples.py::test_every_kind_has_every_state` (existing, now with `pounds_only`).
- A GBP place with a rate, or with a conversion, is rejected: `test_widgets.py::test_money_pounds_has_no_rate`.
- The card shows the board's line and the currency source label, and never "£1 = £1": `Money.test.tsx` "pounds-only shows no rate", "pounds-only never shows a rate of 1".
- `make check` passes (gallery screenshot refreshed).

**Files touched:** `backend/src/app/contract/widgets/money.py`, `backend/src/app/contract/widgets/__init__.py`, `schemas/samples/widgets/money/pounds_only.json` (new), `backend/tests/contract/test_widgets.py`, `frontend/src/components/widgets/Money.tsx` and its test, `dev-widgets-money-*` screenshots.

**Depends on:** #34, #114. **Owner-only?** No. **Model calls?** None.

## #184 [101] Quick-answer chips (L)

**Goal:** the brief agent's questions can carry quick-answer buttons, as the approved "Vague brief" board shows, from contract data.

**Approach (the owner chose a new widget kind, and nights only):** a new widget kind `quick_answers`, with a new evaluation case in the `WIDGET` area: `question`, `options` (2 to 4 labels with a stable `value`), `other_label` ("Something else" or "Somewhere else"), and `chosen`. Its options are Layover's own choices, not facts, so it joins `NO_OUTSIDE_SOURCE`, and a validator stops it from carrying a departure, a price or any outside value. States: `filled`, `chosen`. The brief agent's `reply_for` adds one for the nights question with the options in `sample-data.md` ("3 nights", "5 nights", "7 nights", "Something else"). A pick is sent as the traveller's message and the buttons lock, like `choices` (the existing `send` and `locked`). The "other" button moves focus to the message box and sends nothing (owner, 30 Nov 2026, register). The coverage table in `docs/evaluations/cases.md` gets the next free `WIDGET` case number (22 when this was planned).

**Acceptance criteria and tests:**
- The schema is exported and `quick_answers` is in `WIDGET_KINDS` and `WIDGET_STATES`, with samples: `test_samples.py::test_every_kind_has_every_state`, `test_export.py` (existing).
- A `quick_answers` widget with a departure or a money value, fewer than 2 or more than 4 options, or a `chosen` that is not an option, is rejected: `test_widgets.py::test_quick_answers_rules`.
- The nights question carries the four answers; the other questions carry none (the owner chose "Nights only"): `backend/tests/agents/test_brief.py::test_nights_question_has_quick_answers`, `::test_other_questions_have_no_quick_answers`.
- Pressing "5 nights" sends "5 nights" once and locks the buttons: `QuickAnswers.test.tsx` "a pick is sent once, then locked".
- "Something else" moves focus to the message box and sends nothing: `QuickAnswers.test.tsx` "other moves focus and sends nothing".
- Outside the chat, nothing can be pressed: `QuickAnswers.test.tsx` "no provider, nothing sends".
- The new `WIDGET` case (the next free number, 22 when planned) is in `cases.md` and the coverage table: `tools/check_eval_ids.py` (in `make check`).
- `make check` passes, with a new gallery screenshot.

**Files touched:** `backend/src/app/contract/widgets/quick_answers.py` (new), `backend/src/app/contract/widgets/__init__.py`, `backend/src/app/contract/common.py` (`NO_OUTSIDE_SOURCE`), `schemas/widgets/quick_answers.schema.json` (generated), `schemas/chat/chat-event.schema.json` (generated), `frontend/src/lib/api/schema.d.ts` (generated), `schemas/samples/widgets/quick_answers/*.json` (new), `backend/src/app/agents/brief.py`, `backend/tests/agents/test_brief.py`, `backend/tests/contract/test_widgets.py`, `frontend/src/components/widgets/QuickAnswers.tsx` (new) and test, `Widget.tsx`, the gallery page, `docs/evaluations/cases.md`, `docs/design/brief.md` (state table row), new `dev-widgets-quick-answers-*` screenshots.

**Depends on:** #89 (`Widget.tsx`), #64 (`widgets/__init__.py`, contract tests). **Owner-only?** No. **Model calls?** None for the build. The brief agent's evaluation cases run on the scripted model in `make check`; no live run is needed.

---

## New traveller wording for the owner's copy review

Board-approved wording is marked "(board)"; everything else is new.

- #89: the one wording for stay and over budget, picked from the boards (board), and listed in the PR.
- #108: "Averages for 1991–2020" under the climate chart (new); the legend "Typical low (dashed line)" (changed from "dotted line").
- #80: the empty state for a country with regional holidays, for example "No national public holidays in August. Regional holidays may still apply." (new). Error state: the website's existing error line for the holidays card (no change planned).
- #114: "Portugal uses the euro" (board), built as "{country} uses the {currency name}", so other places read "Morocco uses the Moroccan dirham" (new pattern); "European Central Bank rate for 18 Nov 2026" (board); "15 May, the middle of the month: your dates are not set yet" (board words, new join); "The temperatures still show." (board) and "The rain still shows." (new).
- #114: "Rate for 18 Nov 2026" when no publisher is named (the fallback, new).
- #64: "This place uses pounds sterling, so there is no exchange rate to show." (board).
- #184: "3 nights", "5 nights", "7 nights", "Something else" (`sample-data.md`); the hint under the buttons, "Or type your own answer below." (new, adapted from the board's "Or type another airport below.").

## Issues to close or reshape

None is already done. Two notes:
- **#182** needs no contract change: the live stream and the reload already agree, and only two samples differ (see its section). It stays in the batch as a small samples-and-tests fix.
- **#114** is partly a build step 3 item: its own text says "Step 3's plan proposes which of these the contract carries". Every point except the place photo can be built now (the photo waits for step 3, as the owner chose).

---

## Decided (owner, 9 Dec 2026)

- **Scope.** Decided (owner, 9 Dec 2026): "A: step 2 leftovers (Recommended), B: widgets and contract (Recommended), C: map, D: template upstreams" (all four batches).
- **#34, the currency source.** Decided (owner, 9 Dec 2026): "Wikidata data file (Recommended)". Free, CC0, one refresh tool in the pattern of `tools/refresh_places.py`.
- **#114, the place photo.** Decided (owner, 9 Dec 2026): "In step 3 (Recommended)". No photo field now.
- **#203, "Try again".** Decided (owner, 9 Dec 2026): "Latest reply only (Recommended)". The button works in the chat's latest reply and is not shown anywhere else.
- **#184, how the contract carries quick answers.** Decided (owner, 9 Dec 2026): "New widget kind (Recommended)" (`quick_answers`, with a new `WIDGET` evaluation case).
- **#184, which questions get quick answers.** Decided (owner, 9 Dec 2026): "Nights only (Recommended)".
- **#80, the language of holiday names.** Decided (owner, 9 Dec 2026): "British where available (Recommended)".
- **New `noticed` issue from this batch's planning:** #245 (holidays: choosing a place's region), from #80. It is in `docs/planning/backlog.md`.
- **Copy review.** The owner's copy review of the new traveller wording above is still to do; it is listed in `docs/planning/status.md`. The wording ships as written in each PR and is changed there if the owner asks.

## Build order and pairing

Inside this batch, two tickets may build at once only when they share no files:

- **The website lane runs in order, one ticket at a time:** #89, #108, #114, #64, #203, #184. They share the widget files, the generated files (`schemas/**`, `schema.d.ts`), `widgets/__init__.py` and `money.py`, the contract tests (`test_widgets.py`, `test_samples.py`) and the gallery screenshots.
- **Backend-only tickets pair with that lane:** #34 with #89 or #108 (no shared file; #34 must merge before #114); #182 with any lane ticket that touches no contract file (it must merge before #203, which edits the same `ConnectedChat.test.tsx`); #80 with a website-only ticket such as C3 (it touches `schema.d.ts`, so never with #114, #64 or #184). **#203 runs alone**, after #64: both change the money gallery screenshots (the money error state shows "Try again").
- **#182 changes no generated file.** If its docstring edit in `contract/chat.py` changes an exported schema description, it runs alone.
- **#184 merges after #236 (batch A)** and after #64.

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
