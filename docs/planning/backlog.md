# Ordered backlog

Every open issue, in the order it is worked on (AGENTS.md, "How work flows"). Each issue's title starts with its order number (for example `[01]`) and the issue sits in its stage's milestone. When an issue's plan changes, update the issue, not this list.

The [Layover build](https://github.com/orgs/olaheavy-dev/projects/5) board (To do, In progress, In review, Done) shows progress. This list stays the ordered list. Whoever opens, closes or moves an issue updates both: the list changes in the PR that does it. A card moves by its Status: set it to In progress when work starts, In review when the issue's PR opens, and Done when it merges.

Each stage ends with a gate (`AGENTS.md`, "Review rounds and debt"): a whole-repository audit, its findings cleared in a tidy-up PR, `noticed` issues triaged, no open `review-followup` issue, a Floorplan map snapshot, and evaluations (a coverage table at the Design gate, a score report at build gates once evaluation cases exist).

## Stage: Design (milestone "Design")

The repository held documents and their checks only until the design was approved ([0010](../decisions/0010-repository-and-stages.md)).

| # | Issue | Item | Notes |
|---|---|---|---|
| — | — | None open: the Design stage closed with the gate (#42) | |

## Build steps

The build order is approved ([01 §4](../product/01-research-and-direction.md#4-build-order), 20 Nov 2026). Each step is a milestone named "Build N: …" and ends with a gate. Issues for each step's own work are opened when its plan is written.

| # | Issue | Item | Milestone | Notes |
|---|---|---|---|---|
| 20 | #35 | Mood scenes for the welcome and How Layover works pages | Build 7 | Waits for the owner's images |
| 24 | #41 | How Layover works board leaves out Nuitee Connect | Build 6 | `noticed` in the Design gate audit |
| 34 | #56 | Remove the minimatch override once typescript-eslint uses minimatch 11 | Build 3 | `noticed` in PR A's final review |
| 39 | #71 | Website major upgrades: OpenTelemetry SDK 3, ESLint 10, TypeScript 7, jsdom 31 | Build 3 | Waits for `@vercel/otel`, the ESLint plugins and typescript-eslint to support them; replaces Dependabot's #60 |
| 40 | #72 | No check keeps `third-party.md` in step with the lock files | Build 3 | `noticed` while triaging the Dependabot PRs; template candidate |
| 41 | #73 | PR title check is cancelled when Dependabot rebases and renames a PR at once | Build 3 | `noticed` while triaging the Dependabot PRs; template candidate, owner-only (`.github/`) |
| 43 | #76 | `backend/pyproject.toml` says Dependabot groups the agent-framework packages for review, but no such group exists | Build 3 | `noticed` in the 0013 review; template candidate, owner-only (`.github/`) |
| 52 | #87 | Prefetch requests skip the proxy, so their response has no CSP header | Build 3 | `noticed` in PR D's reviews; template candidate |
| 54 | #89 | Widget consistency: one link check, one Not known value, and source fallbacks in every widget | Build 3 | In review (branch `fix/widget-consistency`); `noticed` in PR D's reviews |
| 56 | #91 | Template drift from PR D: proxy, the API proxy rename and the e2e page list | Build 3 | `noticed` in PR D's reviews; template candidate |
| 57 | #92 | Website layout drift from the approved boards | Build 7 | `noticed` in PR D's visual review |
| 59 | #96 | Aspire hosting packages in apphost/aspire.config.json get no update alerts | Build 7 | `noticed` in PR E's final review |
| 64 | #109 | Template comments in `backend/pyproject.toml` point at the wrong Layover references | Build 3 | `noticed` in the build step 1 gate review (#106); template candidate |
| 65 | #110 | `AGENTS.md` has two stale lines (template-owned) | Build 3 | `noticed` in the build step 1 gate review (#106); template candidate |
| 71 | #129 | Upstream the network-independent ping test to house-template-fastapi | Build 3 | `noticed` in #128 (fix for #127); template candidate |
| 73 | #131 | `guard-bash.py` docstring says a bare push from a feature branch is allowed; the code refuses it | Build 3 | `noticed` in the pre-push review of the PR for #130; template candidate |
| 75 | #135 | Upstream "never reuse a running server" to house-template-nextjs | Build 3 | `noticed` in the fix for #97; template candidate |
| 79 | #143 | Upstream the `.pnpm-store/` ignore to house-template-base | Build 3 | `noticed` in the fix for #140; template candidate |
| 81 | #149 | Upstream the proxy's own timer (#133) to house-template-nextjs | Build 3 | `noticed` in the fix for #133; template candidate |
| 88 | #160 | Template: keep IDs out of problem instances, error logs and spans | Build 3 | `noticed` in #154; template candidate |
| 89 | #161 | Template: stale text and test isolation after `llm: maf` | Build 3 | `noticed` in #154; template candidate; point (4) fixed with #170 |
| 100 | #183 | Measure real chat replies and set the proxy's chat limit from them | Build 4 | `noticed` in PR C (#156); the scripted replies of PR E1 (#158) take no model time, so the first real replies are E2's live runs (#220) |
| 101 | #184 | Quick-answer chips need contract data | Build 3 | `noticed` in PR C (#156); the owner chose "Keep it on quick answers" (register, 30 Nov 2026) |
| 102 | #185 | Chat: say which part is working, and the board's after-Stop options | Build 4 | `noticed` in PR C (#156) |
| 103 | #186 | Edit the brief in place in the chat | Build 4 | `noticed` in PR C (#156) |
| 105 | #198 | MAF's MCP tool needs tenacity, which the llm: maf extra doesn't bring | Build 3 | `noticed` in PR D (#157); `template-candidate` |
| 109 | #207 | Monthly automatic PR that refreshes Layover's data files | Build 7 | Owner chose "Monthly automatic PR" (5 Dec 2026, register); sets up a scheduled workflow, so owner-only (`.github/`); refreshes `places.json` among other files |
| 94 | #168 | Board pages scroll sideways at 390 px (the phone frame is 408 px wide) | Build 7 | `noticed` in #165's review; layout polish before going public, with #92; found by the step 2 gate's review (no milestone before) |
| 137 | #249 | Currency: countries whose only currency applies to their main territory (Netherlands, Denmark) show Not known | Build 3 | `noticed` in #252 (#34); a data-rule follow-up |
| 138 | #257 | Refresh the Wikidata currency recording: the live answer has changed | Build 3 | `noticed` in #252 (#34); a refresh PR of its own after #252 merges |
| 139 | #260 | `/dev/widgets` logs a React hydration error (#418, text mismatch) | Build 3 | `noticed` in #108's visual review; not yet checked on `main` |
| 141 | #266 | Links that open a new tab don't say so | Build 3 | `noticed` in #114's visual review; project-wide, not new in #114 |
| 142 | #267 | "Middle of the month" in TimeDifference has no check; one bad stored widget fails the whole trip | Build 3 | `noticed` in #114's re-review; part 2 is a product choice for the owner or the step 3 plan |
| 144 | #270 | Wikidata is replacing English labels with "mul" labels, so a full place-list refresh drops Angola | Build 3 | `noticed` in #240; the owner chose "Accept 'mul' as a fallback" (11 Dec 2026) (code: #279; refresh: next PR) |
| 145 | #271 | A redaction timing test failed once on main's CI (84x at 16x the size) | Build 3 | `noticed` in #269's review; did not repeat on the next run; `template-candidate` |
| 146 | #275 | A real retry for widget errors: re-run a message whose reply had an error | Build 3 | from #203; the owner chose to plan it separately |
| 46 | #80 | Holidays adapter: regional lists, the error state and holiday-name language | Build 3 | `noticed` in PR C's final review |
| 92 | #166 | Build the map-first trip layout in the website (1280 px panel, sheet, fact rows) | Build 3 | `noticed` in #165's review; found by the step 2 gate's review (no milestone before); with #93; PR C (#156, merged in #187) kept the old layout for it |
| 58 | #93 | Draw the map widget with MapLibre GL JS and OpenFreeMap tiles | Build 3 | Owner's choice, 22 Nov 2026 (register) |
| 126 | #235 | The step 2 runner's pre-trial estimate is far above the real trial cost | Build 3 | `noticed` at the step 2 gate: the gate's rerun needed the limit raised to $21 for one run. **In review** (each trial trip is checked alone; an errored run names its kind) |
| 127 | #126 | Use prebuilt gitleaks and actionlint binaries instead of building them from Go | Build 3 | **Parked (owner, 9 Dec 2026)**: a low-priority template idea, out of batch D. Template-candidate CI tooling; no milestone until the step 2 gate |
| 131 | #241 | Map marks: the flight arc and plane, Compare arcs, numbered day routes, "Not on the map" lines | Build 3 | Batch C, ticket C3; after #166 |
| 132 | #242 | Fact rows: restyle five fact widgets as rows in the trip panel | Build 3 | Batch C, ticket C4; split out of #166 (owner, 9 Dec 2026) |
| 133 | #243 | Template: record-llm's key check asks only for the OpenAI key, but its Anthropic cassettes need one too | Build 3 | `noticed` in the plan for #179 (batch A); template candidate |
| 134 | #244 | Evaluations: "no search was made" should say what the traveller got instead | Build 3 | `noticed` in the plan for #236 (batch A) |
| 135 | #245 | Holidays: choose a place's region so regional holidays (England's Easter Monday, August bank holiday) can show | Build 3 | `noticed` in the plan for #80 (batch B) |
| 47 | #81 | `money.py` has no function that rounds a part to the pound | Build 4 | `noticed` in PR C's final review |
| 51 | #86 | TfL credit: check whether the Geomni UK Map data line applies to Layover's transport widget | Build 4 | `noticed` in PR D's reviews |
| 68 | #115 | Contract fields for the comparison, cost and fare widgets (from #79) | Build 4 | `noticed`; step 4's plan proposes them for the owner |
| 69 | #116 | Contract fields for the map, hotel and itinerary widgets (from #79) | Build 5 | `noticed`; step 5's plan proposes them for the owner |
| 36 | #65 | No contract state for the booking widget asking for dates | Build 6 | `noticed` in PR B |
| 44 | #78 | Booking idempotency: key the order on Layover's own booking-attempt ID, not MAF's `request_id` | Build 6 | `noticed` in PR C's final review |
| 27 | #48 | No privacy notice page in the site map | Build 7 | `noticed` in the build step 1 brainstorm |
| 37 | #66 | Rate limits for the public API routes | Build 7 | `noticed` in PR B's security review |
| 55 | #90 | A shared trip can still reveal how many people are travelling | Build 7 | `noticed` in PR D's reviews; owner's privacy decision |
| 119 | #222 | Before step 7: the first-message lock needs a direct database connection and pool headroom | Build 7 | `noticed` in PR E1 (#158); settle before step 7 opens chat to the public |

Milestones: Build 1: Foundation and data contract; Build 2: Chat, intents and the brief; Build 3: Facts about one place; Build 4: Fares and compare; Build 5: Itinerary and where to stay; Build 6: Sandbox booking; Build 7: Trip links and going public; Build 8: Earnings dashboard.

Done: `[01]` #4, `[02]` #5, `[03]` #6 and `[04]` #7, closed by the PR that adopted Vestagraph's practices; `[06]` #10, decision 0011 accepted; `[07]` #11, data sources and the earnings decision; `[08]` #14, free APIs chosen for integration; `[09]` #16, simple-english and Floorplan adopted; `[10]` #18, prompt-window rule and rules from homescout; `[11]` #20, the main journey design and decision 0012; `[12]` #22, evaluations at each stage gate; `[13]` #25, design foundations (brief, information architecture and tokens); `[14]` #31, boards readiness (widget state table, sample data, image rules, board checks); `[15]` #28, the design boards for every screen and widget state (#37); `[18]` #33, the owner's reason for decision 0004 recorded in the register; `[22]` #39, the Design gate (#42); `[45]` #79 and `[48]` #82, settled in build step 2's PR A; `[82]` #153, build plan 2 (#159); `[83]` #154, build step 2's PR A (#163); `[25]` #45, widgets first: the website and all widgets in build step 1 (#44); `[26]` #46, Nuitee: the sandbox used without asking, the city price index dropped; `[28]` #49, build plan 1: the design and plan for build step 1; `[17]` #27, CodeQL scans Python (with the template layers); `[29]` #51, the template layers (PR A); `[21]` #36, the board checks read pages with `html.parser`, and the CodeQL warnings on `main` are cleared (#68); `[16]` #26, the four new widget kinds' schemas, and `[30]` #52, the data contract, samples and sample endpoints (PR B); `[38]` #70, the website's minor and patch updates (#75); `[42]` #74, decision 0013, Microsoft Agent Framework (#77); `[31]` #53, PR C, the backend foundation (#84); `[32]` #54, PR D, the website, widgets and gallery, and `[53]` #88, page titles (#94); `[33]` #55, PR E, the website joined to the API and Aspire (#98); `[50]` #85, the board heading's weekday, and `[61]` #106, the build step 1 gate (#112); `[05]` #9, the `task` label; `[62]` #107, the copy review of widget wording; `[49]` #83, the recording secret check, fixed in build step 2's PR D (#157) before the first real recording; `[104]` #197, `[106]` #199 and `[107]` #202, closed by the PR for decision 0019 (web search from a checked place and a fixed topic); `[98]` #180, the gallery tests' time limits tripled; `[110]` #208, `[111]` #209, `[112]` #210, `[113]` #211 and `[116]` #214, the place refresh follow-ups; `[114]` #212, the Tavily recording re-recorded from a built query; `[120]` #223, the model-client surface check follows renamed imports; `[124]` #232, the build step 2 gate (merged in #237 on 9 Dec 2026, Build 2 milestone closed); `[23]` #40, closed without a change (the Floorplan excludes stay in Layover, owner, 9 Dec 2026); `[95]` #171 and #251 (an infra request: its title keeps "Request from infra", with no order number), `make check-fast` runs the tests and the stop hook runs `make check-quick` from the repository root (11 Dec 2026, the PR for #251; owner-only: `.claude/hooks/`); `[19]` #34, a place's currency from a Wikidata data file (#252); `[63]` #108, widget polish: the averages period under the climate chart, the dashed legend, the alert on the message only, the footer note on its own line, no repeated "What is missing" row (#261); `[99]` #182, a reply's text comes before its widgets in every sample chat run, so the live stream and a reload read the same (#262); `[129]` #239, map contract fields: `route` on the fare card and each Compare card, `position` on each Compare card, stop and hotel, built on the shared `GeoPoint`, `Airport` and `FlightRoute` (#264); `[128]` #236, the classifier sorts a question about a listed topic (such as things to do with children) as a web question even when it says who is going, so the Haiku team searches `with_children` (INTENT-09 3/3; #265); `[67]` #114, contract fields for the place widgets: the money card's currency line with its source and the rate's publisher, the daylight and climate lines, and a link on each source name (#268); `[143]` #269, the widget gallery's section screenshots allow 4 pixels of anti-aliasing difference (#272); `[130]` #240, map position data: `lat` and `lon` for each airport in `uk_airports.json` (OurAirports) and a `position` field for each place in `places.json` (Wikidata P625), both rounded to 4 places (#273); `[35]` #64, the money card's pounds-only state: a place that uses pounds has no rate, and the card says so (#274); `[108]` #203, a widget's error state no longer shows a "Try again" button that did nothing; the real retry is #275 (#277); `[140]` #263, a cached label reads "downloaded {date}" for a data file Layover downloads (the currency file, OurAirports, Wikidata) and "data released {date}" for a publisher's own date, by a new `date_kind` on `SourceLabel` (#282); `[148]` #280, the place list's Latin-script check folds the same letters as the backend's matching (Ł, Đ, ð, Ø, æ, œ, ß, þ, ı), so Łowicz is kept (#283); `[147]` #276, a failed web search shows "Unavailable, Tavily web search" in its footer (decision 0017 keeps the Web search label for results only), and the hotel list error's Skip link lines up with the message above it (this PR); `[97]` #179, `make record-llm` leaves the agents' tests out of its run (a hook in `backend/tests/agents/conftest.py`, unless `RECORD_AGENTS=1`), so only `make record-agents` records their cassettes (this PR).
