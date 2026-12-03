# Status

Overwritten at the end of every session by the agent that ran it (AGENTS.md, "How work flows"); git history keeps the earlier ones.

Last updated: 1 Dec 2026, end-of-session update. The third ticket batch (build step 2's PR B and PR C) merged: PR C (#156) in #187 and PR B (#155) in #189. Two security fixes merged on the way: #188 (`cross-spawn`) and #190 (`minimatch`). The update on 30 Nov 2026 covered the fix for #170 (#172), the map-first trip design (#169), the pinned Python for the tools (#175), and the city-group source, Anthropic's terms and the speed-up proposals (#176).

## Stage

Build step 1 ("Build 1: Foundation and data contract") is finished: all 20 tasks of build plan 1 merged in PRs A to E (#57, #67, #84, #94, #98). Its gate (#106) merged in #112 on 23 Nov 2026, and the Build 1 milestone is closed. Build step 2 ("Chat, intents and the brief") is under way: its plan merged in #159 and PR A (the contract and the Microsoft Agent Framework switch) in #163. PR C (#156, the website chat) merged in #187 and PR B (#155, the backend core) in #189, both on 1 Dec 2026. The two were built at the same time in their own worktrees (register, 30 Nov 2026: "Two in parallel (Recommended)"). PR D (#157) and PR E (#158) are next, then the gate.

The build order is in [01 §4](../product/01-research-and-direction.md#4-build-order): eight steps, each a milestone. `make repo-settings` was run on 21 Nov 2026, so CodeQL for Python and TypeScript is a required check.

FastAPI moved to 0.165.0 on 29 Nov 2026 (#125), checked against its release notes from 0.163.2: no breaking change (0.164.0 adds an optional request body size limit, off unless set; 0.165.0 makes form parsing limits configurable, and Starlette's defaults still apply when they are not set; the backend parses no forms). The range stays on one minor (`>=0.165.0,<0.166`). The move before, to 0.163.1 on 23 Nov 2026 (#105), had no breaking change that affects the backend.

Dependency updates on 3 Dec 2026 (Dependabot): `types-pyyaml` 6.0.12.20261122 (#196); the backend's patch group, `langchain-anthropic` 1.7.13, `langchain-core` 1.8.5, `langsmith` 0.16.2 and `boto3` 1.44.12 (#195); the app host's `@types/node` 26.6.11 (#192); the zizmor pre-commit hook 1.33.1 (#193); and five action pins (#194), including `zizmor-action` 0.9.2. Under the `0.x` rule that counts as a major update, so it had a Codex review and a `third-party.md` row; the workflow still pins the zizmor scanner at 1.31.1. The version rows in `third-party.md` were brought up to date afterwards.

Dependency updates on 29 Nov 2026: seven action pins (#144, which replaced #122); the backend's minor and patch group (#150, which replaced #124), with `holidays` 0.109 recorded in `holidays_release.json` and its floor raised to `>=0.109`, and `langsmith` 0.16.0, whose release notes show no change the backend uses.

Other dependency updates on 23 Nov 2026: tsx 4.23.15 (#99); langchain-core 1.8.1 and pytest-recording 0.15.0 (#102); the app host's TypeScript 7 and Node types 26 (#100). #101 and #103 were closed and held for #71, like #60.

`make check` now passes in the locked-down agent sandbox (#127, 28 Nov 2026): the ping timeout test makes the slow connection itself instead of relying on how the network treats `10.255.255.1`, and a new test checks that a refused connection fails at once. The template still has the old test: #129 upstreams the fix.

Hosting is decided ([0014](../decisions/0014-hosting-and-database.md), 23 Nov 2026): a DigitalOcean server in London, shared with another of the owner's apps, with the database in Neon. Neon's plan, region and cost, deployment, backups and the trace destination are settled in step 7's plan.

The Claude GitHub App is installed on this repository, as on FastPilot and Vestagraph (owner, 29 Nov 2026: "so agents react faster to PR events"; register, 29 Nov 2026). GitHub grants it its full permission set, including write to contents, pull requests, issues, workflows and actions; it acts only when a Claude feature uses it. The agent sandbox keeps its own narrower token.

## Open pull requests

- **Dependabot #123** (the website's npm-major group, which replaced #119 on 26 Nov 2026): fails `make check` and stays the tracker for #71. Review it as a major update once it turns green.

## The first ticket batch (29 Nov 2026)

Run unattended in the agent sandbox under "Ticket batches" ([0015](../decisions/0015-unattended-ticket-batches.md)). All three were planned first, with the owner's answers in one prompt window, then built and merged one at a time. Each had a fresh-context pre-push review and a Codex review with no findings on its last commit.

- **#117, merged in #134:** `fetchWithTimeout` makes its own timer, so `timeout.test.ts` moves a fake clock and can't time out under load (owner: "Fake timers (Recommended)").
- **#97, merged in #137:** end-to-end runs never reuse a running server unless `PW_REUSE_SERVER=1` is set outside CI (owner: "Off unless asked (Recommended)"). Template candidate; upstreaming is #135.
- **#111, merged in #141:** `tools/check-numeric-tests.mjs` fails `make check` when a website money test (in `formatMoney.test.ts`) has no "Working:" or "Source:" in its comments, and a test checks the website's decimal places against `currencies.json` (owner: "Check + matching test (Recommended)"). The pre-push review found that common Vitest forms skipped the check (a P1); fixed before the push.
- **New `noticed` issues:** #133 (the proxy test waits on a real timer), #135 (upstream #97), #138 (the Python numeric check passes a file with no tests), #139 (nothing lints `tools/*.mjs`) and #140 (`.pnpm-store/` is not git-ignored).
- **Board:** #97 was missing from the board; it was added. The stale #130 row was removed from the backlog (it merged in #132).

## The second ticket batch (29 Nov 2026)

Run unattended in the agent sandbox under "Ticket batches" ([0015](../decisions/0015-unattended-ticket-batches.md)). The owner chose the scope and the approach in one prompt window ("All four + Dependabot (Recommended)"); every plan was written first, then each item was built and merged one at a time. Each had a fresh-context pre-push review, and Codex found no issues on the last commit of any of them.

- **#140, merged in #145:** `.pnpm-store/` is git-ignored, so `git add .` can't commit pnpm's package store (owner: "Fix here + upstream issue (Recommended)"). Template candidate; upstreaming is #143.
- **#138, merged in #146:** `tools/check_numeric_tests.py` fails a listed numeric test file that has no `test_` functions (`<file>: no tests found`), the same as the website check.
- **#139, merged in #148:** `make check` and `make check-fast` format-check and lint `tools/*.mjs` (`make check-tools-js`) with the website's own Prettier and ESLint, in place. `tools/eslint.config.mjs` uses ESLint's recommended rules and Node globals, loaded through ESLint's own install, so no dependency was added (owner: "Prettier + ESLint in place (Recommended)").
- **#133, merged in #151:** the proxy's 504 test runs on fake timers, with no real wait: `forward` in `proxy.ts` makes its own timer, as `timeout.ts` does, and clears it when the call fails. A new test pins that a caller's cancel is still a 502, not a 504. Upstream issue #149 (owner: "Fix here + upstream issue (Recommended)").
- **Dependabot:** #144 (seven action pins, which replaced #122) merged on green checks. #125 (FastAPI 0.165) and #150 (the backend's minor and patch group, which replaced #124) counted as major updates (`0.x` minor bumps): their release notes were read and summarised in the PR, and each merged after a Codex review (owner: "Fix if small, else stop (Recommended)"; no change was needed).
- **New `noticed` issues:** #143 (upstream the `.pnpm-store/` ignore), #147 (`tools/__pycache__/` is not git-ignored) and #149 (upstream the proxy's own timer).
- **What the reviews caught before the push:** a register line that stated a wider rule than the owner was asked (narrowed to #140 and #133); the ESLint config missing the recommended rules the plan asked for; wrong wording of FastAPI's form limits ("off unless configured": Starlette's defaults apply); and the holidays and langsmith release notes not recorded in `third-party.md`.

## Build step 2, PR A (#154, merged in #163, 29 Nov 2026)

Built with subagent-driven development: five tasks, each with a task review and fix rounds, then a whole-branch review and one fix wave, then Codex.

- The backend uses the template's `llm: maf` answer: the model gateway (`app/llm/`, budget and redaction), MAF core 1.26.0 and `mcp` 2.3.0, with Claude prices from Anthropic's pricing page (read 29 Nov 2026). No model call is made yet.
- The contract holds the chat routes and AG-UI events (written by Layover; widgets as `ACTIVITY_SNAPSHOT`, `SUBAGENT_*` for which agent works), the intent result, the departure (UK airport or city group), the `choices` widget (`WIDGET-21`), children in the brief, the brief's state (#79) and the traveller's answer keys (#82), plus `BRIEF-04`.
- Working trips, their messages and the brief are stored in PostgreSQL (migration `7dbf93c86567`). The chat routes stream sample runs under real trips, closed in production until step 7, JSON only, one run per trip; trip IDs stay out of logs, error bodies and spans; database errors hide their values.
- LangSmith is refused in code (tests, `make eval`, and the app's settings) until decision 0016's check.
- Owner answers recorded in the register: the `choices` contract (each option carries its departure; type to say "none of these"; a pick is sent as a message, then locked; more than 8 matches asks to narrow).
- Codex found one P1 (a NUL character in a message made the database error log the traveller's text and trip ID), fixed before the merge. A gallery screenshot was refreshed because the new `choices` section shifted the page by a sub-pixel.
- New issues: #160 and #161 (template candidates), #162 (a concurrent resend test).

## Build step 2, PR C (#156, website chat, merged in #187 on 1 Dec 2026)

Built in the agent sandbox, unattended, from the plan's Tasks 12 to 14, alongside PR B. Owner answers on 30 Nov 2026, in a prompt window: "Chat only, layout later (Recommended)" (the chat is connected; the trip layout stays until #166) and "Keep it on quick answers" (D2 covers only the `choices` widget); both are register lines.

- The website reads the chat stream with `@ag-ui/client` 1.0.5 (`frontend/src/lib/chat/client.ts`): text builds as it arrives, widgets come from `ACTIVITY_SNAPSHOT`, and a failed reply shows why with "Try again". Stop ends a reply while it streams. `choices` options and the brief's Confirm send the traveller's answer, and lock once answered.
- The welcome page opens `/trip/{id}` only on the `trip_created` event; `/trip/{id}` reads the saved trip, and an unknown trip is a 404 before the page streams (the proxy asks the backend).
- The chat routes' proxy limit is 3 minutes, provisional: only sample replies could be measured (0.03 to 0.09 s). Task 18 measures real replies.
- The end-to-end tests now start a throwaway PostgreSQL in Docker for the backend (`frontend/scripts/e2e-backend.sh`).
- Two e2e helpers in `frontend/e2e/chat.ts` stood in for PR B (#155): `announceNewTrips` (added `trip_created`) and `streamSample` (served the declined and "which one?" runs). PR B removes those its backend now covers.
- Zod (inside `@ag-ui/client`) is set to `jitless` before it loads, so it never probes for `eval` under the Content Security Policy (`frontend/src/lib/chat/zodJitless.ts`).
- A visual review (390 to 1440 px, light and dark) found no P0 or P1; its fixes are in the PR: focus returns to the message box after an in-chat button, an older brief shows as "Earlier version", web results say they stay in the chat, a "Not sent" message no longer locks the widget before it, and the welcome examples follow the conversation.
- Not built: the quick-answer chips (no contract data yet), "Continue the answer" and "Nothing from this answer was added to your trip" after Stop (both need the backend's answer), editing the brief in place (a chip moves focus to the message box), saying which part of the team is working (`SUBAGENT_*`, the "Searching the web…" row), and keeping a reply's widget-and-text order after a reload.

## Build step 2, PR B (#155, merged in #189 on 1 Dec 2026)

Built by one agent in its own worktree (`.worktrees/pr-b`), while another built PR C, test-first, with Sonnet helpers for Tasks 6 to 8; merged with `main` after PR C (#187).

- **UK airports (Task 6):** `backend/src/app/data/uk_airports.json`, made by `tools/refresh_uk_airports.py` from OurAirports (54 UK airports with scheduled service) and Wikidata P931 (the four decided groups: London with Southend, Belfast, Glasgow, Shetland Islands), both downloaded 30 Nov 2026. A refresh that finds a different set of groups refuses to write unless run with `--accept-group-change` (the owner's call).
- **Departure lookup (Task 7):** `find_departure` gives one airport, a "which one?" choice (the group first), "not a UK airport" or no match.
- **Budget (Task 8):** `parse_budget` reads pounds exactly into pence; another currency, a missing currency, ranges, per-person figures and more than whole pence are asked about, never guessed or converted.
- **Classifier and spending (Task 9):** one structured call on `CLASSIFIER_MODEL`; one gateway per model; Layover's own $20 monthly limit (`LLM_MONTHLY_BUDGET_USD`) is checked before every model call. Model answers are recorded cassettes (`make record-agents`).
- **Brief (Task 10):** tested code decides each step (ask, "which one?", summary, confirmed); the model only reads the traveller's words, through the airport and budget tools.
- **Supervisor and stream (Task 11):** a MAF graph (classify, then brief, decline, "not yet" or one clarifying question); the `trip_created` event; a declined first message creates no trip; a reply is saved once per traveller message. The routes stream the samples unless `CHAT_REPLIES=agents` (production always runs the agents), so model calls, which cost money, are opt-in; `sample: declined` streams the declined sample for the website's end-to-end tests.
- PR C's e2e stand-ins (`announceNewTrips`, `streamSample`) are removed: the journeys use the backend's own `trip_created` and the `sample: declined` and `sample: departure-choices` runs.
- New issues: #178 (a lost `trip_created` on a retried first message) and #179 (`make record-llm` scope).
- Codex round 1 (on `c20979f`, three P1s, fixed): the month and the day's spend are read in one statement; an open airport choice stays open and a replaced departure never falls back to the old one; each reply is linked to its traveller message (`reply_to_client_message_id`, migration `186a21c3c5ed`), a retry that a newer message has overtaken runs nothing, and only the newest turn changes the brief. #178 stays open.
- Codex round 2 (on `504b8ff`, two P1s, fixed): each widget gets its own message ID (`<reply id>-w<index>`), so it no longer erases its reply's text on the website; a turn that clears the brief's last field is saved (an empty brief removes the stored one).
- Codex round 3 (on `c897429`) and the review after `main` was merged in (on `9a5677c`) found no issues. It merged on green checks with no alert open.
- The PR's "Assumptions made" still says the reply is keyed "with no new column". Codex round 1 replaced that with the `reply_to_client_message_id` column. The merged code and the round 1 section are right; that one line of the description is out of date.

## The third ticket batch (30 Nov to 1 Dec 2026)

- **Security alerts:** two new advisories, published on 1 Dec 2026, raised Dependabot alerts on `main`. Both were fixed the same day, and no Dependabot, secret-scanning or code-scanning alert (other than the Scorecard grades) is open:
  - Alert #1, `cross-spawn` 7.0.6 ([GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m), critical, development only, through ESLint): fixed by Dependabot's #188 (7.1.2).
  - Alert #2, `minimatch` 11.0.1 ([GHSA-cf2h-pxjq-68xw](https://github.com/advisories/GHSA-cf2h-pxjq-68xw), high, development only): the version came from our own override in `frontend/pnpm-workspace.yaml`, so Dependabot could not fix it. #190 moved the override to 11.0.9, which was past the seven-day wait for new releases.
- **One heavy check at a time:** the sandbox has 3.8 GB of memory and no swap. Two agents' checks at once got `make check` killed for memory three times (exit 137, "Killed", during `next build`): 30 Nov 2026 at 23:44:50 UTC, and 1 Dec 2026 at 10:13:53 and 10:22:43 UTC. The stop hook's `make check-fast` was also killed once (`tsc`). From then on, agents built in parallel (at most two), but `make check`, the website build and the e2e and screenshot runs ran one at a time across the whole sandbox (agent-workflows [#78](https://github.com/olaheavy-dev/agent-workflows/issues/78)).
- **Gallery timeouts (#180):** under load, the `/dev/widgets` tests passed the 30 s limit three times on code they don't cover. Run again alone, they passed every time. No timeout was raised.
- **Interruptions:** two container restarts and two usage-limit stops paused the agents. No work was lost, because each agent committed before its long checks.
- **Merge order:** PR C merged first. Its e2e helpers stood in for `trip_created`, and PR B replaced them with the real event in the same PR, so only PR B needed an extra round.

## `make check` on the pinned Python (#173, 30 Nov 2026)

The project's make files (`mk/design.mk`, `mk/numeric.mk`, `mk/aspire.mk`) ran the `tools/` checks with the machine's own `python3`: 3.11 on the agent sandbox, 3.12 in CI. Since #169, `tools/test_check_boards.py` needs 3.12 or later, so `make check` failed on the sandbox. They now run `$(TOOLS_PYTHON)` (`mk/tools-python.mk`): the version in `.python-version`, through uv. CI now runs them on that version too (3.14, which uv downloads), not 3.12. `tools/test_project_make_python.py` fails if a project make file calls `python3` directly again, and checks that the tools tests ran on the pinned version. This session also corrected the earlier "cloud session" wording: the work on 30 Nov 2026 ran in the agent sandbox.

## Tests that failed on slow machines (#170, merged in #172, 30 Nov 2026)

On the agent sandbox's 2-CPU server, two backend tests failed while CI passed. The cause was in the tests, not the product code. This closes point (4) of #161. Codex found no issues on the last commit; every check passed.

- **The redaction timing tests** checked a fixed number of seconds. Now five tests in `test_llm_core_redaction.py` time a small input and one 16 times larger, and check the ratio (`grows_linearly`): under 32 passes, and 64 or more fails at once. Linear code measured 15 to 26 times, idle and with both CPUs busy; a simulated quadratic slowdown measured 172 to 177 times. A slowdown that stays linear (the same factor at every size) is no longer caught; #170 accepted that.
- **The dropped-stream test** read the database while the background settle used the same connection, which broke the settle's savepoint. It now waits for the closing task before it reads.
- Both files came from house-template-fastapi, so the PR is a template candidate.
- New issues: #171 (the stop hook runs `make check-fast` in the current folder, so it fails from `backend/`; owner-only) and #173 (`make check` runs the `tools/` checks on the system Python, so it fails on 3.11).

## The build step 1 gate (#106, merged in #112)

One PR, with the whole-repository review run last (owner: "A: one PR, review last (Recommended)").

- **Evaluation baseline:** the runner now writes its own report (`--report`), so no figure is retyped: [reports/build-1.md](../evaluations/reports/build-1.md). Later gates compare against it, and a drop blocks a gate.
- **Floorplan:** a map of the real code, [docs/floorplan/build-1.html](../floorplan/build-1.html), from Floorplan 0.11.0 (the reviewed version), exported without Health. The owner looked at it and answered "Accurate enough (Recommended)"; it was exported again afterwards to correct labels and wording (gate review G2 and G3). `design.html` stays as the Design-gate snapshot.
- **Deferred review points:** the 90 points that the build step 1 reviews put off were sorted against the code (owner: "Fix small, file the rest (Recommended)"): 36 already fixed, 27 tracked in issues, 13 accepted earlier with a reason, 9 fixed in the gate, 5 no longer apply. The table is in the PR description.
- **Traveller text:** three broken lines fixed, four strings in all (owner: "Fix now, you review in PR (Recommended)"); the owner approved them before the merge ("Approve and merge (Recommended)").
- **Triage:** #85 fixed; the other 16 Build 1 issues moved, each with a reason comment (14 to Build 2, #86 to Build 4, #90 to Build 7). New issues: #107 to #111.
- **Whole-repository review:** 18 findings (1 P1, 6 P2, 11 P3), 15 fixed in the gate and 3 opened as issues (#109, #110, #111). The P1 was a missing data-sources row for SIX Group's ISO 4217 list; the owner chose "Cite SIX, record the risk (Recommended)" (register, 23 Nov 2026).
- **CodeQL alert #19** (`js/missing-origin-check` in `build-1.html`, the elkjs message handler that Floorplan bundles) blocked the merge. The owner dismissed it as "won't fix", the same decision as #16 for `design.html` (owner: "Dismiss it like #16 (Recommended)"); the reason is recorded on #112. Each gate's new snapshot can raise it again.
- Codex found no issues; every check passed. No `review-followup` issue is open.

The Design gate (#42, 20 Nov 2026) is recorded in its PR and in [its design](../superpowers/specs/2026-11-20-design-gate-design.md).

## Next steps

0. **Map-first trip (#165, merged in #169 on 30 Nov 2026):** next, #93 builds the real map with MapLibre and OpenFreeMap (Liberty, with `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` off), and #115 and #116 add the contract fields for the arc, the strip and the routes.
0b. **Build the map-first layout in the website (#166, with #93):** PR C (#156) connected the chat only and left the trip layout for #166 (owner, 30 Nov 2026: "Chat only, layout later (Recommended)"). The boards are the minimum for each screen, and improvements beyond them are welcome (register, 30 Nov 2026). The viewer artifact "Layover design boards" shows the map-first board since 30 Nov 2026 (the repository stays the master copy). Also noticed in #165: #167 (`.gitignore` lacks `__pycache__`) and #168 (board pages scroll sideways at 390 px).
0c. **City groups for PR B's Task 6 ("Any London airport"): decided 30 Nov 2026, built in PR B (#155)** ([register](../decisions/README.md#register)): Wikidata's "place served" ([P931](https://www.wikidata.org/wiki/Property:P931)), the four groups that two or more listed airports served on 30 Nov 2026; a refresh that finds a new group, or loses one, goes to the owner first (owner: "Wikidata (Recommended)", "All four groups (Recommended)"). A query that day on the [Wikidata Query Service](https://query.wikidata.org/) (items with an IATA code, `P238`, in the United Kingdom, `P17` = `Q145`, with their `P931` values), checked against the UK airports with scheduled service in OurAirports' [`airports.csv`](https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv), gave London (LHR, LGW, STN, LTN, LCY, SEN), Belfast (BFS, BHD), Glasgow (GLA, PIK) and Shetland Islands (LSI, LWK), the same as the `city_code` in Travelpayouts' [`airports.json`](https://api.travelpayouts.com/data/en/airports.json) (downloaded the same day; its terms not found). OurAirports' `keywords` tag only five London airports "LON" (no Southend). For the refresh tool: three codes match two Wikidata items each (CAL, CWL, NQY: an RAF station or heliport shares the code), so pick the airport item; five small airports have no P931 and get no group.
1. **Build step 2:** PR C (#156) merged in #187, and PR B (#155) in #189, both on 1 Dec 2026. Next is PR D (#157, web search and MCP). It needs your label for web results first, and a Tavily key (the agent sandbox now has `TAVILY_API_KEY`). Then PR E (#158), then the gate. Fix #178 (a retried first message whose `trip_created` was lost starts a second trip) before Task 18 joins the website to the agents.
2. **Step 2: check the full trace.** The first step with a database route checks that one Aspire trace runs from the website through the backend to PostgreSQL (register, 22 Nov 2026).
3. **Step 7 (hosting, [0014](../decisions/0014-hosting-and-database.md)):** an image-publishing workflow must pass `--build-context samples=schemas/samples` to the backend build. A failed trip page answers HTTP 200, so uptime checks should watch the backend's `/health/ready`.
4. **Template candidates** (labelled `template-candidate`, Build 2, now including #143, #149 and the fix for #170): offer them to the template layers in one batch.
5. **Small Build 2 tickets left for a later batch:** #147 (`tools/__pycache__/`, with #143), #87, #89, #108, #92, #96. #131 and #171 are in `.claude/hooks/`, owner-only.
6. **Watch for upstream support (#71):** OpenTelemetry SDK 3, ESLint 10, TypeScript 7; jsdom 31 moves with that batch.
7. **Watch: the app host's `vscode-jsonrpc` hold (#100).** The app host moved to TypeScript 7 and Node types 26 on 23 Nov 2026, separately from the website's upgrades in #71. `vscode-jsonrpc` stays on 8.x, and Dependabot ignores its major versions, because Aspire 17's generated transport imports `vscode-jsonrpc/node.js`, which version 10 doesn't export (`aspire run` fails at start-up). Lift the hold when Aspire's generated code supports version 10.

## Blockers

None. Owner decisions still open, needed later:

- How long a working trip link and a shared trip link last (before step 7).
- The cost-cap figures, after step 4 measures a whole trip's cost.
- The vector database (step 3). Hosting and the database are decided ([0014](../decisions/0014-hosting-and-database.md)); Neon's plan, region and cost, deployment, backups and the trace destination are settled in step 7's plan.
- Before build step 2's first model call: done on 30 Nov 2026. Anthropic's terms are accepted, the key is in the agent sandbox as `SHARED_ANTHROPIC_API_KEY` (the backend reads `ANTHROPIC_API_KEY`; Task 9 connects them), and the owner says the key has a limit (amount not recorded; the key is shared, so Layover's own $20 monthly check in Task 9 is the only limit that is Layover's; register). Prices were confirmed on Anthropic's pricing page on 29 Nov 2026 and the plan records them. LangSmith stays off in step 2 (traces go to Aspire only); its region, retention and terms are checked before Layover first sends anything to it or turns on MAF's sensitive-data setting ([0016](../decisions/0016-langsmith-check-at-first-use.md), changing 0013 point 5's timing).
- Build step 4: Layover's own token figures for the agent team against the single-agent baseline (`TRIP-01`); any outside figure quoted before then cites its source.
- Build step 7: how to stop scripts from starting trips. ALTCHA (a free, open-source bot check that doesn't track visitors) is one option to weigh alongside the hashed-address limit (spec §5c).

## Owner to-dos

- **Still blocked for the agent sandbox** (checked 30 Nov 2026): `www.iata.org` and `docs.ag-ui.com` (the network proxy refuses them; add them in your infrastructure repository if needed); `support.travelpayouts.com` refuses automated readers itself, so read Travelpayouts' partner terms in a browser; `ourairports.com` fails the sandbox's certificate check (its GitHub data mirror works). Wikidata, `api.travelpayouts.com`, Duffel, Anthropic's and LangChain's pages, ESLint and Prettier are now reachable.
- **Copy review of PR B's new wording** (#189's description, "New fixed copy for the owner's review"): the brief's questions, the problems said before a question, the "which one?", summary and confirmed lines, the "not yet" answers, the two errors, the step descriptions, and the line for a retry that a newer message has overtaken: "A later message has already been answered, so Layover won't answer this one now. Send it again if you still need it."
- **More memory for the agent sandbox (your call, infra):** With 3.8 GB and no swap, two website checks at once were killed for memory, and one at a time passed (see "The third ticket batch"). More memory might let two agents check at once, but no larger size has been measured: test two checks together on a bigger sandbox before relying on it. It is a change in your infrastructure repository, and it may have a running cost.
- **Review the issues filed on 30 Nov 2026** in the weekly process review: agent-workflows [#74](https://github.com/olaheavy-dev/agent-workflows/issues/74) (waiting for Codex missed findings), [#75](https://github.com/olaheavy-dev/agent-workflows/issues/75) (wrong environment named), [#76](https://github.com/olaheavy-dev/agent-workflows/issues/76) (run `make install` after a sandbox restart), new cases on #37, #40, #68 and #73; infra #147 (no git identity) and #148 (allow `docs.ag-ui.com`); house-template-base #58 (stop hook folder) and #59 (bare `python3`); house-template-fastapi #156 (the dropped-stream test) and a comment on #130 (the timing tests).
- **Before PR D (#157):** choose a label for web results. Decision 0011 rule 2 allows Live, Cached, Fallback and Unavailable, and none fits "From a web search, not checked by Layover"; the samples carry `live` only as a marked gap.
- **Copy review of PR C's new wording** (#156's PR description): "Layover is answering…", "Layover is answering" (the message box), "Stop", "Layover could not take your message just now, so it was not sent.", "Layover could not finish this answer.", "You stopped this answer.", "Ask again", "Not sent", "A new trip", "Earlier version", "Web results stay in the chat. They are not added to your trip." (board wording), and the sample trip's "This is a sample trip, so Layover can't answer here. Start a new trip to chat."
- **Copy review of PR A's new wording** (#163's description): "Choose one", "Nothing is searched until you pick one.", "Or type your own answer.", "Layover is looking up the choices", "Any London airport", "From any London airport", the children chips.
- **Process issues for agent-workflows (from PR A):** builders twice reported `make check-fast` as passing when it failed (the controller now re-runs lint itself and asks for pasted output); one fix agent was told by its own instructions not to write its report file; the stop hook runs on a subagent's half-finished edits; the end-to-end gallery accessibility test runs close to its 30 s limit (29.8 s alone) as the gallery grows.
- **An existing local database** (made before PR A switched migrations): run `uv --directory backend run --extra db --extra maf alembic stamp 0001`, then `make migrate`.
- **Speed-up proposals:** read [speed-proposals.md](speed-proposals.md) and decide proposal 1 (docs-only pushes run `make check-fast`) and whether unattended batches may use proposals 2 to 4 (that changes decision 0015's "one issue at a time") (the same points are on agent-workflows #73).
- **Confirm SIX Group's terms in a browser:** the [data sources](../references/data-sources.md) row for the ISO 4217 list summarises an automated read of SIX's [terms of use](https://www.six-group.com/en/services/legal/terms-of-use.html); check the wording matches.
- Make the mood scenes in ChatGPT from the prompts in [mood-scene-prompts.md](../design/boards/mood-scene-prompts.md) (welcome and "How Layover works" only), and send them to the agent to register before they are committed ([#35](https://github.com/olaheavy-dev/layover/issues/35)).
- Before Layover goes public: read OpenAI's sharing and publication policy again by hand, for the mood scenes' labelling.
- Pin Floorplan in agent-workflows ([agent-workflows#30](https://github.com/olaheavy-dev/agent-workflows/issues/30)); until then the installed plugin follows the author's latest version. Afterwards, uninstall `floorplan@floorplan` from the author's marketplace.
- Review the process issues in the weekly process review: [agent-workflows#31](https://github.com/olaheavy-dev/agent-workflows/issues/31) (brainstorming's open questions bypassed the prompt-window rule), [#32](https://github.com/olaheavy-dev/agent-workflows/issues/32) (research quotes reached docs unchecked), [#33](https://github.com/olaheavy-dev/agent-workflows/issues/33) (design options as whole screens; restrained palettes), [#35](https://github.com/olaheavy-dev/agent-workflows/issues/35) (a readiness review before a phase that builds from approved documents) [#38](https://github.com/olaheavy-dev/agent-workflows/issues/38) (ask for the feel and reference logos before drawing logo options) and [#39](https://github.com/olaheavy-dev/agent-workflows/issues/39) (generated files changed by commit hooks; check them in a browser) and [#41](https://github.com/olaheavy-dev/agent-workflows/issues/41) (the alert check before merging missed alerts that a newly turned-on CodeQL language brings in); from 22 Nov 2026, [#43](https://github.com/olaheavy-dev/agent-workflows/issues/43) (confirm each required check reported on the head commit), [#45](https://github.com/olaheavy-dev/agent-workflows/issues/45) (the pre-flight check should search recorded owner answers for the settings a change touches), [#51](https://github.com/olaheavy-dev/agent-workflows/issues/51) (test a plan's end-to-end checks against what the code can do by then) and [#52](https://github.com/olaheavy-dev/agent-workflows/issues/52) (parallel reviewers in one worktree collide on test server ports); from 23 Nov 2026, [#54](https://github.com/olaheavy-dev/agent-workflows/issues/54) (the push hook's two messages contradict each other), [#55](https://github.com/olaheavy-dev/agent-workflows/issues/55) (register lines put the agent's reasons in the owner's mouth), a new case on [#41](https://github.com/olaheavy-dev/agent-workflows/issues/41) (the alert check looked at the PR's head, not its merge ref), and [#58](https://github.com/olaheavy-dev/agent-workflows/issues/58) (a local `make check` skips the screenshot tests, so a text change passed locally and failed in CI).
- Review the copy in [PR #94's description](https://github.com/olaheavy-dev/layover/pull/94) (the list of new fixed wording, including the page titles and "This link does not work").
- Confirm the fixed TfL Journey Planner link in the transport widget, and check TfL's terms for the "Geomni UK Map data" credit ([#86](https://github.com/olaheavy-dev/layover/issues/86)).
- Follow-ups opened from PR D's reviews: [#89](https://github.com/olaheavy-dev/layover/issues/89) (widget consistency), [#90](https://github.com/olaheavy-dev/layover/issues/90) (a shared trip reveals the party size: your privacy decision), [#91](https://github.com/olaheavy-dev/layover/issues/91) (template drift) and [#92](https://github.com/olaheavy-dev/layover/issues/92) (layout drift from the boards).
- Review the new fixed wording from PR E: the error page title "Something went wrong · Layover" ([#98](https://github.com/olaheavy-dev/layover/pull/98)).
- Copy review of the holiday names' American spelling ("Labor Day", [#80](https://github.com/olaheavy-dev/layover/issues/80)).
- Watch Portugal's Proposta de Lei 77/XVII/1 (labour reform) in case it changes article 234 of the Labour Code, the list the holidays test relies on.
- Travelpayouts: join the Aviasales programme and find the API token (Profile → API token). Keep the token out of chat and out of git.
- Duffel: create a test-mode account and token (`duffel_test_...`).
- Tavily: create a free account and API key before build step 2's PR D (#157) records its first search.
- Nuitee: create an account and sandbox key before build step 6 (owner's call, 21 Nov 2026: use the sandbox without asking Nuitee, #46).
- Before build step 4: read the Travelpayouts partner agreement (or ask the agent to read it in a browser) to confirm fares may link to Aviasales without a partner marker.
- Travelpayouts project: create it once Layover has a site (Travelpayouts asks for a link to a traffic source). It is needed before commission is switched on, not before.
- Travelpayouts payouts: set up the payout method yourself when earnings start (agents never enter payment details).
- Six OpenSSF Scorecard alerts are open on `main`: branch protection, code review, maintained, fuzzing, CII best practices, and pinned dependencies (in the template's `frontend/Dockerfile`). They are repository-health grades and don't block merges (owner: "Exempt Scorecard grades (Recommended)"); improve them when possible.
- **Sandbox limits found in the ticket batch** (log them as `process` issues in agent-workflows, which the sandbox can reach since 30 Nov 2026):
  - **What works on GitHub (tested 1 Dec 2026):** the session's own notes say GitHub GraphQL is refused and that `gh` porcelain commands (`gh pr`, `gh issue`) fail. Both are wrong in the agent sandbox. `gh api graphql` read and moved cards on the Layover build board and resolved review threads; `gh pr view`, `gh pr create`, `gh pr comment`, `gh pr merge` and `gh issue create` all worked (agent-workflows [#77](https://github.com/olaheavy-dev/agent-workflows/issues/77)). Test with one small read before calling something blocked.
  - **Security alerts:** since 1 Dec 2026, the sandbox can read the Dependabot, code-scanning and secret-scanning alert lists. On 30 Nov 2026 they answered HTTP 403, and the alert check rested on the PR's own CodeQL and Dependency review checks plus gitleaks. Check the lists themselves before each merge.
  - **Worktrees:** worktrees outside `/workspace` are refused. The third batch used `/workspace/.worktrees/`, excluded through `.git/info/exclude` (not committed), and that worked. Adding `.worktrees/` to `.gitignore` would make it the default.
  - The push hook refuses any redirect on `git push` (for example `2>&1`); only the bare form works.
  - Second batch: the network proxy refuses eslint.org and prettier.io, so the ESLint and Prettier behaviour for #139 was checked against the installed versions and test runs, not the official pages (said in PR #148). fastapi.tiangolo.com, pypi.org and github.com release pages were reachable.
  - Second batch: when an agent's working directory is a subfolder (for example `frontend/`), the stop hook's `make check-fast` fails with "No rule to make target". The hook should run from the repository root.
  - Second batch: Dependabot closes a group PR and opens a new one when an earlier merge changes the lock file or a rebase is asked for (#122 became #144, #124 became #150). A batch plan should name the group, not the PR number.
  - Second batch: updating a reviewed PR's branch from `main` makes a new head commit, so Codex has to review again before the merge (#146). Merging PRs in an order that keeps the next one up to date saves a round.
- Template updates: add `TEMPLATE_UPDATE_TOKEN` to the `template-update` environment in the repository settings (a fine-grained token with contents and pull-requests write on this repository). Without it, template updates arrive as an issue instead of a pull request.
