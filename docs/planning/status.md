# Status

Overwritten at the end of every session by the agent that ran it (AGENTS.md, "How work flows"); git history keeps the earlier ones.

Last updated: 22 Dec 2026: **build step 3 is designed and planned, and wave 1 is being built** (see "Build step 3"). The four `orjson` alerts are dismissed (#426). Batch I wave 1 is merged (7 PRs, #411 to #423). Batch H is merged except P6c (Ticketmaster events), which waits for Ticketmaster to approve the owner's access request (see "Blockers").

## Stage

Build step 1 ("Build 1: Foundation and data contract") is finished: all 20 tasks of build plan 1 merged in PRs A to E (#57, #67, #84, #94, #98). Its gate (#106) merged in #112 on 23 Nov 2026, and the Build 1 milestone is closed. Build step 2 ("Chat, intents and the brief") is finished: its gate (#232) merged in #237 on 9 Dec 2026, and the Build 2 milestone is closed. its plan merged in #159 and PR A (the contract and the Microsoft Agent Framework switch) in #163. PR C (#156, the website chat) merged in #187 and PR B (#155, the backend core) in #189, both on 1 Dec 2026. The two were built at the same time in their own worktrees (register, 30 Nov 2026: "Two in parallel (Recommended)"). PR D (#157, web search and MCP) merged in #200 on 4 Dec 2026. The web search now builds its query from a checked place and a fixed topic ([0019](../decisions/0019-web-search-place-and-topic.md), #202, #199, #197; merged in #216 on 6 Dec 2026). The place refresh follow-ups (#208, #209, #210, #211, #214) merged in #217 and #212 in a PR of its own. PR E was split into three PRs (register, 7 Dec 2026): E1 (#158, with #178) merged in #224; E2 (#220, with #213: the baseline and the evaluations) merged in #228; its follow-ups #227 and #226 merged in #230; E3 (#221: the trace) merged in #231; the gate (#232) merged in #237.

The build order is in [01 §4](../product/01-research-and-direction.md#4-build-order): eight steps, each a milestone. `make repo-settings` was run on 21 Nov 2026, so CodeQL for Python and TypeScript is a required check.

FastAPI moved to 0.165.0 on 29 Nov 2026 (#125), checked against its release notes from 0.163.2: no breaking change (0.164.0 adds an optional request body size limit, off unless set; 0.165.0 makes form parsing limits configurable, and Starlette's defaults still apply when they are not set; the backend parses no forms). The range stays on one minor (`>=0.165.0,<0.166`). The move before, to 0.163.1 on 23 Nov 2026 (#105), had no breaking change that affects the backend.

Dependency updates on 3 Dec 2026 (Dependabot): `types-pyyaml` 6.0.12.20261122 (#196); the backend's patch group, `langchain-anthropic` 1.7.13, `langchain-core` 1.8.5, `langsmith` 0.16.2 and `boto3` 1.44.12 (#195); the app host's `@types/node` 26.6.11 (#192); the zizmor pre-commit hook 1.33.1 (#193); and five action pins (#194), including `zizmor-action` 0.9.2. Under the `0.x` rule that counts as a major update, so it had a Codex review and a `third-party.md` row; the workflow still pins the zizmor scanner at 1.31.1. The version rows in `third-party.md` were brought up to date afterwards.

Dependency updates on 29 Nov 2026: seven action pins (#144, which replaced #122); the backend's minor and patch group (#150, which replaced #124), with `holidays` 0.109 recorded in `holidays_release.json` and its floor raised to `>=0.109`, and `langsmith` 0.16.0, whose release notes show no change the backend uses.

Other dependency updates on 23 Nov 2026: tsx 4.23.15 (#99); langchain-core 1.8.1 and pytest-recording 0.15.0 (#102); the app host's TypeScript 7 and Node types 26 (#100). #101 and #103 were closed and held for #71, like #60.

`make check` now passes in the locked-down agent sandbox (#127, 28 Nov 2026): the ping timeout test makes the slow connection itself instead of relying on how the network treats `10.255.255.1`, and a new test checks that a refused connection fails at once. The template still has the old test: #129 upstreams the fix.

Hosting is decided ([0014](../decisions/0014-hosting-and-database.md), 23 Nov 2026): a DigitalOcean server in London, shared with another of the owner's apps, with the database in Neon. Neon's plan, region and cost, deployment, backups and the trace destination are settled in step 7's plan.

The Claude GitHub App is installed on this repository, as on FastPilot and Vestagraph (owner, 29 Nov 2026: "so agents react faster to PR events"; register, 29 Nov 2026). GitHub grants it its full permission set, including write to contents, pull requests, issues, workflows and actions; it acts only when a Claude feature uses it. The agent sandbox keeps its own narrower token.

## Open pull requests

- **#401** (Dependabot, the `fastapi` range to `<0.169`): a `0.x` minor bump counts as major, so it needs a review, not a merge on green checks. Its lock file moves FastAPI from 0.165.2 to 0.168.0.
- **#123** (Dependabot, the website's npm-major group, 7 updates): major bumps; `make check` fails on `pnpm peers check` until other packages support the new versions (#71). The owner keeps this group open as the tracker (#71, 23 Nov 2026).
- **The PR that adds step 3's design and plans.** Wave 1's PRs follow it; see "Build step 3".

## Build step 3 (started 22 Dec 2026)

[Design](../superpowers/specs/2026-12-22-build-step-3-place-and-facts-design.md), [wave 1 plan](../superpowers/plans/2026-12-22-build-step-3-wave-1.md), [wave 2 plan](../superpowers/plans/2026-12-22-build-step-3-wave-2.md); the owner's answers are in the register (22 Dec 2026). It replaces "batch I wave 2".

- **Wave 1, in order:** #429 alone (contract and storage); #430, #431 and #369 together, with #369 merged last of the three; #432 and #433 once #431 has merged; #434 last.
- **Then stop:** the owner tries wave 1 before wave 2 (#435 to #438) starts.
- **Real-model run:** one at the end of each wave, inside $20 a month, from January 2027.

## Batch I wave 1 (merged 21 Dec 2026)

Plan: [2026-12-20-batch-i-wave-1.md](../superpowers/plans/2026-12-20-batch-i-wave-1.md). All nine issues (#376, #378, #383, #386, #387, #388, #389, #393, #395) are closed.

- **#411** (#383): "Near me" finds a town within 50 km.
- **#413** (#388, #389): the header's focus ring and the phone switcher.
- **#415** (#386, #387): the sources line and the failed-map place list's name.
- **#417** (#393): loading placeholders keep the filled height.
- **#419** (#395): national capitals stay on the place list.
- **#421** (#378): the chat reads a loading card once.
- **#423** (#376): a Cached label shows its age in a tooltip, and saved Live values read back as Cached ([0025](../decisions/0025-cached-age-in-a-tooltip.md)).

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

- The backend uses the template's `llm: maf` answer: the model gateway (`app/llm/`, budget and redaction), MAF core 1.27.0 and `mcp` 2.3.0, with Claude prices from Anthropic's pricing page (read 29 Nov 2026). No model call is made yet.
- The contract holds the chat routes and AG-UI events (written by Layover; widgets as `ACTIVITY_SNAPSHOT`, `SUBAGENT_*` for which agent works), the intent result, the departure (UK airport or city group), the `choices` widget (`WIDGET-21`), children in the brief, the brief's state (#79) and the traveller's answer keys (#82), plus `BRIEF-04`.
- Working trips, their messages and the brief are stored in PostgreSQL (migration `7dbf93c86567`). The chat routes run the real agent workflow under real trips (on a scripted model outside production, [register](../decisions/README.md#register), 7 Dec 2026), closed in production until step 7, JSON only, one run per trip; trip IDs stay out of logs, error bodies and spans; database errors hide their values.
- LangSmith is refused in code (tests, `make eval`, and the app's settings) until decision 0016's check.
- Owner answers recorded in the register: the `choices` contract (each option carries its departure; type to say "none of these"; a pick is sent as a message, then locked; more than 8 matches asks to narrow).
- Codex found one P1 (a NUL character in a message made the database error log the traveller's text and trip ID), fixed before the merge. A gallery screenshot was refreshed because the new `choices` section shifted the page by a sub-pixel.
- New issues: #160 and #161 (template candidates), #162 (a concurrent resend test).

## Build step 2, PR C (#156, website chat, merged in #187 on 1 Dec 2026)

Built in the agent sandbox, unattended, from the plan's Tasks 12 to 14, alongside PR B. Owner answers on 30 Nov 2026, in a prompt window: "Chat only, layout later (Recommended)" (the chat is connected; the trip layout stays until #166) and "Keep it on quick answers" (D2 covers only the `choices` widget); both are register lines.

- The website reads the chat stream with `@ag-ui/client` 1.0.5 (`frontend/src/lib/chat/client.ts`): text builds as it arrives, widgets come from `ACTIVITY_SNAPSHOT`, and a failed reply shows why with "Try again". Stop ends a reply while it streams. `choices` options and the brief's Confirm send the traveller's answer, and lock once answered.
- The welcome page opens `/trip/{id}` only on the `trip_created` event; `/trip/{id}` reads the saved trip, and an unknown trip is a 404 before the page streams (the proxy asks the backend).
- The chat routes' proxy limit is 3 minutes, provisional: only sample replies could be measured (0.03 to 0.09 s). Scripted replies take no model time either, so the first real replies are E2's live runs (#220); #183 sets the limit from them.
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
- **Supervisor and stream (Task 11):** a MAF graph (classify, then brief, decline, "not yet" or one clarifying question); the `trip_created` event; a declined first message creates no trip; a reply is saved once per traveller message. Until PR E1 the routes streamed the samples unless `CHAT_REPLIES=agents`; since E1 they always run the workflow, on a scripted model unless `CHAT_REPLIES=agents` (production always runs the agents, and refuses `scripted`), so model calls, which cost money, stay opt-in.
- PR C's e2e stand-ins (`announceNewTrips`, `streamSample`) are removed: the journeys use the backend's own `trip_created`. Since PR E1 they run the real workflow on the scripted model (script: `backend/src/app/llm/maf/scripted_replies.json`) and no longer use the `sample:` runs.
- New issues: #178 (a lost `trip_created` on a retried first message) and #179 (`make record-llm` scope).
- Codex round 1 (on `c20979f`, three P1s, fixed): the month and the day's spend are read in one statement; an open airport choice stays open and a replaced departure never falls back to the old one; each reply is linked to its traveller message (`reply_to_client_message_id`, migration `186a21c3c5ed`), a retry that a newer message has overtaken runs nothing, and only the newest turn changes the brief. #178 stays open.
- Codex round 2 (on `504b8ff`, two P1s, fixed): each widget gets its own message ID (`<reply id>-w<index>`), so it no longer erases its reply's text on the website; a turn that clears the brief's last field is saved (an empty brief removes the stored one).
- Codex round 3 (on `c897429`) and the review after `main` was merged in (on `9a5677c`) found no issues. It merged on green checks with no alert open.
- The PR's "Assumptions made" still says the reply is keyed "with no new column". Codex round 1 replaced that with the `reply_to_client_message_id` column. The merged code and the round 1 section are right; that one line of the description is out of date.

## Build step 2, PR D (#157, merged in #200 on 4 Dec 2026)

- **The label:** [0017](../decisions/0017-web-search-label.md) adds a fifth label, Web search ("From a web search, not checked by Layover", with the retrieval date), amending 0011 rule 2 (owner: "Add a 5th label (Recommended)"). Trips saved with the old `live` label still load.
- **Search:** the Tavily client (`raw_search`, one basic search, the key in a header) and `web_search`, which checks the query against the trip bound on the server before any call. *(Replaced on 5 Dec 2026 by [0019](../decisions/0019-web-search-place-and-topic.md): the query is now built from a place and a topic, and the trip-details check is gone.)* Trip details or a known name got "I can't help with that yet" with the reason; a failed search ends the run with an error, so the chat's own "Try again" searches again; no key means no search.
- **MCP:** Layover's own MCP server serves `find_departure` and `web_search` (never `raw_search`; since 0019 the tool takes `place`, `country` and `topic`, not a free query), mounted at `/mcp/` outside production; the brief agent uses it through MAF's MCP tool, which needs `tenacity` (owner: "Add tenacity 9.2.1 (Recommended)"). The re-recording used 11 Haiku calls (about $0.003; owner: "Yes, re-record (Recommended)"). Tavily calls while building: 1 credit.
- **#83** (the recording secret check) is fixed.
- **Codex took six rounds.** Rounds 1, 2, 3 and 5 each found another phrasing that got past the pattern-based privacy check (curly apostrophes and accented names, a known name after a preposition, a companion after "compare", a stay given in months); round 4 found that a failed search could not be retried. All were fixed with failing tests first. After round 3 the owner chose to refuse when unsure ("A: tighten and refuse more (Recommended)"), which adds over-refusal (#197: "Is Lisbon busy at night?" is now refused). Known gap: in "Sarah, Tom and I" only Tom is found (on #202).
- **New issues:** #197 (over-refusal), #198 (`tenacity` for the template, `template-candidate`), #199 (health and contact details: decided 4 Dec 2026, see the register), #202 (option B: build the query from the place and a fixed topic), #203 (widget error states show a "Try again" that does nothing).

## The third ticket batch (30 Nov to 1 Dec 2026)

- **Security alerts:** two new advisories, published on 1 Dec 2026, raised Dependabot alerts on `main`. Both were fixed the same day, and no Dependabot, secret-scanning or code-scanning alert (other than the Scorecard grades) is open:
  - Alert #1, `cross-spawn` 7.0.6 ([GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m), critical, development only, through ESLint): fixed by Dependabot's #188 (7.1.2).
  - Alert #2, `minimatch` 11.0.1 ([GHSA-cf2h-pxjq-68xw](https://github.com/advisories/GHSA-cf2h-pxjq-68xw), high, development only): the version came from our own override in `frontend/pnpm-workspace.yaml`, so Dependabot could not fix it. #190 moved the override to 11.0.9, which was past the seven-day wait for new releases.
  - Alert #3, `minimatch` 11.0.9 ([GHSA-3924-r96c-gp9w](https://github.com/advisories/GHSA-3924-r96c-gp9w), low, development only), raised on 6 Dec 2026: the version came from our own override again. Fixed on 7 Dec 2026 by moving the override to 11.0.10, one day before the seven-day wait ended (owner: "Fix it now, skip the wait"; register).
- **One heavy check at a time:** the sandbox has 3.8 GB of memory and no swap. Two agents' checks at once got `make check` killed for memory three times (exit 137, "Killed", during `next build`): 30 Nov 2026 at 23:44:50 UTC, and 1 Dec 2026 at 10:13:53 and 10:22:43 UTC. The stop hook's `make check-fast` was also killed once (`tsc`). From then on, agents built in parallel (at most two), but `make check`, the website build and the e2e and screenshot runs ran one at a time across the whole sandbox (agent-workflows [#78](https://github.com/olaheavy-dev/agent-workflows/issues/78)).
- **Gallery timeouts (#180):** under load, the `/dev/widgets` tests passed the 30 s limit three times on code they don't cover. Run again alone, they passed every time. On 6 Dec 2026 the screenshot test timed out again (about 33 s) in two runs of #202's branch, so the three gallery tests' limits were tripled (the owner chose "Fix #180 first, tiny PR (Recommended)"; #180).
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

**Start of the next session:**
1. **Build step 3, wave 1:** carry on in the order under "Build step 3", from the first issue that is still open.
2. **The owner tries wave 1,** then says whether wave 2 starts.
3. **Triage the new `noticed` issues:** #412, #414, #420 and #422. #416 (keep the climate row's space, with "Unavailable") and #418 (capitals under Wikidata's name) are decided and ready to plan (register, 21 Dec 2026).
4. **Review Dependabot #401** (see "Open pull requests").
5. **Update `orjson` when a fixed version is released (#426):** its four Dependabot alerts were dismissed on 22 Dec 2026 because no fix existed, so GitHub will not remind anyone.

P6c (events from Ticketmaster; #326, [plan](../superpowers/plans/2026-12-14-pages-4-6-redesign.md)) waits for Ticketmaster (see "Blockers").

The MVP is the build order through step 7, public (owner, 8 Dec 2026: "Through step 7, public"; register).

Unattended ticket batches may build two tickets at once, three when a batch runs on the owner's Mac, with merges one at a time ([0021](../decisions/0021-batches-two-in-parallel.md), #233; [0024](../decisions/0024-three-builds-on-the-mac.md), 14 Dec 2026).

### Batches planned (9 Dec 2026)

The owner agreed four ticket batches, with every plan written and every question answered before any build (answers in the [register](../decisions/README.md#register), 9 Dec 2026). Building started on 9 Dec 2026: round 1 merged (#235 in #248, #89 in #250); #34 merged as #252 on 11 Dec 2026.

- **A, step 2 leftovers** (#235, #236, #179): [`2026-12-09-batch-a-step2-leftovers.md`](../superpowers/plans/2026-12-09-batch-a-step2-leftovers.md). The real-model rerun for #236 was expected at about $3.30 and cost $2.9688.
- **B, widgets and contract** (#89, #34, #108, #182, #203, #80, #114, #64, #184): [`2026-12-09-batch-b-widgets-contract.md`](../superpowers/plans/2026-12-09-batch-b-widgets-contract.md).
- **C, the map** (#239, #240, #93, #166, #241, #242): [`2026-12-09-batch-c-map.md`](../superpowers/plans/2026-12-09-batch-c-map.md). The owner chose to add the contract fields now (not the recommendation). #93, #166, #241 and #242 are now planned in batch G (see "Open pull requests"), which replaces their places in the cross-batch order below.
- **D, template upstreams** (#72, #73, #76, #87, #91, #109, #110, #129, #131, #135, #143, #149, #160, #161, #171, #198, then the copier update): [`2026-12-09-batch-d-template-upstreams.md`](../superpowers/plans/2026-12-09-batch-d-template-upstreams.md). #40 is closed and #126 is parked.

- **#89 (widget consistency) merged in #250**; **#235 (the runner's per-trip trial check) merged in #248**; **#34 merged as #252** (11 Dec 2026).

**Cross-batch order** (two tickets at a time at most, different files; the same table is in each plan): 1: #89 and #235. 2: #108 and #34. 3: #182 and #239. 4: #114 and #236. 5: #64 and #240. 6: #203, alone. 7: #184 and the base template PR. 8: #93 and the FastAPI template PR. 9: #166 and the Next.js template PR. 10: #241 and #80. 11: #242 and #179. 12: the Layover docs and chore group (#110, #109, #161, #76) and #160 (Layover part). 13: #72 and the #91 drift record. 14: the copier update, alone.

**Waiting on the owner:**

- Merge the three template PRs (base, FastAPI, Next.js) and their release PRs; agents open them and never merge there.
- Merge the copier update into Layover (round 14); it is owner-only because it brings `.claude/hooks/` changes.
- Infra request `olaheavy-dev/infra#203`: ask for the three template repositories to be listed in the sandbox notes.
- Copy review of the new traveller wording from batch B (it ships as written in each PR): "Averages for 1991–2020" under the climate chart; the legend "Typical low (dashed line)"; "No national public holidays in August 2027. Regional holidays may still apply."; "{country} uses the {currency name}" (for example "Morocco uses the Moroccan dirham"); "The rain still shows."; "15 May, the middle of the month: your dates are not set yet"; "Rate for 18 Nov 2026" (when no publisher is named); "Or type your own answer below."; and the one wording for stay and over budget picked from the boards in #89; the cost estimate and the compare card word the over-budget line differently, each as its own board says (the owner decides whether to unify them).
- Batch C: #48 (the privacy notice) now names OpenFreeMap.

0. **Map-first trip (#165, merged in #169 on 30 Nov 2026):** next, #93 builds the real map with MapLibre and OpenFreeMap (Liberty, with `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` off), and #239 (merged as #264) added the contract fields for the arcs, Compare pins and day routes. The strip stays in #115, and #116 shrinks to the hotel detail, hotel prices and wording, and the day's start line.
0b. **Build the map-first layout in the website (#166, with #93):** PR C (#156) connected the chat only and left the trip layout for #166 (owner, 30 Nov 2026: "Chat only, layout later (Recommended)"). The boards are the minimum for each screen, and improvements beyond them are welcome (register, 30 Nov 2026). The viewer artifact "Layover design boards" shows the map-first board since 30 Nov 2026 (the repository stays the master copy). #167 (`.gitignore` lacks `__pycache__`) is fixed in the gate PR with #147; #168 (board pages scroll sideways at 390 px) is in Build 7, and #166 is in Build 3.
0c. **City groups for PR B's Task 6 ("Any London airport"): decided 30 Nov 2026, built in PR B (#155)** ([register](../decisions/README.md#register)): Wikidata's "place served" ([P931](https://www.wikidata.org/wiki/Property:P931)), the four groups that two or more listed airports served on 30 Nov 2026; a refresh that finds a new group, or loses one, goes to the owner first (owner: "Wikidata (Recommended)", "All four groups (Recommended)"). A query that day on the [Wikidata Query Service](https://query.wikidata.org/) (items with an IATA code, `P238`, in the United Kingdom, `P17` = `Q145`, with their `P931` values), checked against the UK airports with scheduled service in OurAirports' [`airports.csv`](https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv), gave London (LHR, LGW, STN, LTN, LCY, SEN), Belfast (BFS, BHD), Glasgow (GLA, PIK) and Shetland Islands (LSI, LWK), the same as the `city_code` in Travelpayouts' [`airports.json`](https://api.travelpayouts.com/data/en/airports.json) (downloaded the same day; its terms not found). OurAirports' `keywords` tag only five London airports "LON" (no Southend). For the refresh tool: three codes match two Wikidata items each (CAL, CWL, NQY: an RAF station or heliport shares the code), so pick the airport item; five small airports have no P931 and get no group.
1. **Build step 2:** PRs A to D are merged (#163, #189, #187, #200). The web search built from a checked place and a fixed topic ([0019](../decisions/0019-web-search-place-and-topic.md), #202, #199, #197) merged in #216 on 6 Dec 2026. The follow-up batch (register, 6 Dec 2026: "Clear right after each merge (Recommended)") cleared #208, #209, #210, #211 and #214 in #217 (7 Dec 2026, decision 0020), and #212 (the Tavily recording, re-recorded on 7 Dec 2026 from a built query) merged on its own. PR E is split into three PRs (register, 7 Dec 2026): E1 (#158, with the fix for #178) merged in #224 on 8 Dec 2026, and its follow-up #223 is cleared; E2 (#220, with #213: the single-agent baseline and the evaluations) merged in #228 with the first report, and its follow-ups #227 and #226 merged in #230; E3 (#221: the full trace) merged in #231. The gate (#232) reran the evaluations (#229 lets it recheck single cases) and merged in #237 on 9 Dec 2026. #222 (the first-message lock's connections under load) must be settled before step 7. Then #207 (a monthly automatic pull request for the data files, owner-only because it adds a workflow; #208 is done; until then refresh `places.json` by hand with `tools/refresh_places.py`).
2. **Step 2: the full trace** is pinned by PR E3 (#221): `test_one_chat_message_gives_one_trace` (route, agent steps, model calls and database queries in one trace, no message text) and `test_no_exporter_but_local_otlp`. The live look in the Aspire dashboard is in "Owner to-dos".
3. **Step 7 (hosting, [0014](../decisions/0014-hosting-and-database.md)):** before Layover goes public, the welcome map card's promises (real fares, weather, events, FCDO advice, Explore) and every Explore link on Pages 2 and 3 must lead to working features (owner's batch G answers to Q6 and N2, 14 Dec 2026; #336). If one does not, ask the owner again: they turned down trimming. An image-publishing workflow must pass `--build-context samples=schemas/samples` to the backend build. A failed trip page answers HTTP 200, so uptime checks should watch the backend's `/health/ready`.
4. **Template candidates** (labelled `template-candidate`, Build 3, now including #143, #149 and the fix for #170): offer them to the template layers in one batch.
5. **Issues moved at the step 2 gate:** 35 issues moved to the step that needs them (33 earlier Build 2 issues, plus #166 and #168, which had no milestone), 25 of them to step 3; #126 had no milestone and is now in Build 3 (the template upstreams are taken at the step 3 gate); the gate PR lists each with its reason.
6. **Watch for upstream support (#71):** OpenTelemetry SDK 3, ESLint 10, TypeScript 7; jsdom 31 moves with that batch.
7. **Watch: the app host's `vscode-jsonrpc` hold (#100).** The app host moved to TypeScript 7 and Node types 26 on 23 Nov 2026, separately from the website's upgrades in #71. `vscode-jsonrpc` stays on 8.x, and Dependabot ignores its major versions, because Aspire 17's generated transport imports `vscode-jsonrpc/node.js`, which version 10 doesn't export (`aspire run` fails at start-up). Lift the hold when Aspire's generated code supports version 10.

## Blockers

P6c (Ticketmaster events) waits for Ticketmaster to approve the owner's access request (submitted 20 Dec 2026). Nothing else blocks work. The sandbox's disk was 92 to 97% full at times on 12 and 13 Dec 2026: service request olaheavy-dev/infra#209, tracked in #333. Owner decisions still open, needed later:

- How long a working trip link and a shared trip link last (before step 7).
- The cost-cap figures, after step 4 measures a whole trip's cost.
- Hosting and the database are decided ([0014](../decisions/0014-hosting-and-database.md)); Neon's plan, region and cost, deployment, backups and the trace destination are settled in step 7's plan.
- Before build step 2's first model call: done on 30 Nov 2026. Anthropic's terms are accepted, the key is in the agent sandbox as `SHARED_ANTHROPIC_API_KEY` (the backend reads `ANTHROPIC_API_KEY`; Task 9 connects them), and the owner says the key has a limit (amount not recorded; the key is shared, so Layover's own $20 monthly check in Task 9 is the only limit that is Layover's; register). Prices were confirmed on Anthropic's pricing page on 29 Nov 2026 and the plan records them. LangSmith stays off in step 2 (traces go to Aspire only); its region, retention and terms are checked before Layover first sends anything to it or turns on MAF's sensitive-data setting ([0016](../decisions/0016-langsmith-check-at-first-use.md), changing 0013 point 5's timing).
- Build step 4: Layover's own token figures for the agent team against the single-agent baseline (`TRIP-01`); any outside figure quoted before then cites its source.
- Build step 7: how to stop scripts from starting trips. ALTCHA (a free, open-source bot check that doesn't track visitors) is one option to weigh alongside the hashed-address limit (spec §5c).

## Owner to-dos

- **Check the island list** in section 11 of step 3's design: the town each island's weather is measured at.
- **Check the SIX ISO 4217 terms** so the currency list can be named on "How it works" (see also "Confirm SIX Group's terms" below).
- **One VoiceOver check before going public (#385)**, including the Tab stops on Cached labels.
- **Overpass.ch key (#304):** the key lives in the git-ignored `backend/.env` as `OVERPASS_CH_KEY`. Run `make record-overpass` when a refresh of the Overpass recordings is due. **Replace the key now** (#304 merged as #363 on 14 Dec 2026), because it appeared in chat; then put the new key in `backend/.env` yourself.
- **Copy review of the batch G wording questions** (C1 in the plan): the renders' words against the shipped ones.
- **P6c (events) needs you:** when Ticketmaster approves the access request, re-check its terms for Layover's use (commercial use later included), put the key into the secrets, and allow `app.ticketmaster.com` through the sandbox proxy if P6c builds there. Keep the key out of chat and out of git. Then say "start P6c". The request keeps the name "vestagraph" (owner, 21 Dec 2026).
- **Decisions waiting for you:** whether to close #48 (the privacy page is live at `/privacy`), and whether you still want the mood scenes for the welcome page (their issue, #35, is closed).
- **Copy review of batch H's new wording** (each PR lists it): 3b, 3c, Page 3, Near me and `/privacy` (#384), P4's sources drawer line and screen-reader names (#391), "Sample trip", P5a's alt texts, "Back to Layover" and the grey kicker (#392), P5b's "Checking fares, costs and weather" and the pill (#394), and P6b's landing, search, card, section and error lines (#396), including "Layover could not search its place list just now."
- **Illustrations (optional):** a dark-theme export of the two recovery illustrations; the steam stays faint on the dark page.
- **Batch H owner steps done:** the illustrations' tool (Google Antigravity, 15 Dec 2026); the VoiceOver check moved to #385. Still to do: merge the template PRs for #329 and #339 once they are opened upstream.
- **Rail sources for UK trips (free, not urgent):** register on the Rail Data Marketplace and the Rail Delivery Group's DTD portal, and say what their sign-up terms allow for journey times and fares. Without a rail source, UK trips show places, weather, events and dining, but not trains.
- **One Travelpayouts test call on UK routes** (for example Heathrow to Edinburgh), once the token exists, to see whether cached fares cover flights within the UK.
- **Copy review of #80's new line:** "No national public holidays in {Month} {year}. Regional holidays may still apply." It shows for most countries, not only the UK.
- **infra#209** (disk space for the sandbox): decide more disk or a cache-cleanup policy (tracking #333).
- **Process issues to review:** agent-workflows#110 (a PR's prose closed an issue it only described) and #108.
- **Process issue to review:** agent-workflows#108 (a research subagent disguised requests to get past bot protection; research briefs now forbid it).

- **Copy review from #250 (#89, merged):** the over-budget line now differs between widgets, each as its own board says. The cost estimate keeps "…on the known costs alone. The costs that are not known would add to it.", and the compare card ends at "alone." Decide whether they should match. "Source: Not known" now shows on every filled widget with no source label; it used to show on 5.
- **olaheavy-dev/infra#203:** list the three house templates in the sandbox notes (PRs only), per your answer "Yes, PRs only (Recommended)". It is needed before batch D's template PRs.

- **Decide when their step comes** (moved at the step 2 gate): #207 (the token for the monthly data-refresh PR, step 7). #182, #184 and #203 were decided on 9 Dec 2026 (batch B).
- **CodeQL on the step 2 snapshot (done):** alert #21 (`js/missing-origin-check`, `docs/floorplan/build-2.html`) was dismissed by the agent on the owner's instruction, with the reason in the alert (register, 9 Dec 2026).
- **The gate's evaluation limit:** the rerun on 8 Dec 2026 needed the limit raised to $21 for one run (your answer); #235 fixed the runner's over-cautious pre-trial estimate (merged in #248), so later runs need no raised limit.
- **Check the full trace under Aspire:** open Aspire, send one chat message, and see one trace from the website to PostgreSQL (register, 22 Nov 2026). The tests cover the backend's part, including joining the website's `traceparent`; this is the look at the real thing.
- **Still blocked for the agent sandbox** (checked 30 Nov 2026): `www.iata.org` and `docs.ag-ui.com` (the network proxy refuses them; add them in your infrastructure repository if needed); `support.travelpayouts.com` refuses automated readers itself, so read Travelpayouts' partner terms in a browser; `ourairports.com` fails the sandbox's certificate check (its GitHub data mirror works). Wikidata, `api.travelpayouts.com`, Duffel, Anthropic's and LangChain's pages, ESLint and Prettier are now reachable.
- **Copy review of PR E1's wording** (the PR description lists it): the busy answer now shows when a retried first message waits more than 10 seconds, and its wording says the message was not sent although it may have been received; the website's journeys now show real replies ("A new trip", "I read that as: …", "Is that right? Nothing is searched until you confirm.", "How many nights would you like to stay?", "Which airport would you fly from?", the web search lines).
- **Copy review of the two new web-search replies** (decision 0019; the PR description lists them): "Which country is {name} in? Tell Layover, and it will search for it." and "Ask about one place at a time, and Layover will search for it." Also the topic words the search sends (for example "drinking tap water") if you want to check them.
- **Copy review of PR B's new wording** (#189's description, "New fixed copy for the owner's review"): the brief's questions, the problems said before a question, the "which one?", summary and confirmed lines, the "not yet" answers, the two errors, the step descriptions, and the line for a retry that a newer message has overtaken: "A later message has already been answered, so Layover won't answer this one now. Send it again if you still need it."
- **More memory for the agent sandbox (your call, infra):** With 3.8 GB and no swap, two website checks at once were killed for memory, and one at a time passed (see "The third ticket batch"). More memory might let two agents check at once, but no larger size has been measured: test two checks together on a bigger sandbox before relying on it. It is a change in your infrastructure repository, and it may have a running cost.
- **Review the issues filed on 30 Nov 2026** in the weekly process review: agent-workflows [#74](https://github.com/olaheavy-dev/agent-workflows/issues/74) (waiting for Codex missed findings), [#75](https://github.com/olaheavy-dev/agent-workflows/issues/75) (wrong environment named), [#76](https://github.com/olaheavy-dev/agent-workflows/issues/76) (run `make install` after a sandbox restart), new cases on #37, #40, #68 and #73; infra #147 (no git identity) and #148 (allow `docs.ag-ui.com`); house-template-base #58 (stop hook folder) and #59 (bare `python3`); house-template-fastapi #156 (the dropped-stream test) and a comment on #130 (the timing tests).
- **#203 (`noticed`, Codex round 4 on #200):** the dead "Try again" in widget error states is removed (see Open pull requests); the real retry is #275.
- **Copy review of #267's new wording:** "Layover could not show this part of your trip. The rest is unchanged." (the owner's line, on a card that cannot load), with the title "Part of your trip" when the stored kind is unknown.
- **Copy review of #276's new wording:** the failed web search card's footer, "Unavailable" and "Tavily web search" (the message above it is unchanged). The card now shows "Unavailable" twice, in the status line and in the footer label, by design (decision 0011 rule 2); the owner judges whether that reads well.
- **Copy review of #263's new wording:** "Cached, downloaded {date}" (for example "Cached, downloaded 9 Dec 2026") on a data file Layover downloads; "Cached, data released {date}" stays for a publisher's own date.
- **Copy review of PR D's new wording** (#157's PR description): the web search replies ("These results come from a web search. Layover has not checked them. Layover can also help you plan a trip.", "I can't help with that yet." and the refusal that says why), the step name "Searches the web for your question", the label "From a web search, not checked by Layover, retrieved 18 Nov 2026", and whether the "How it works" rule card should name the fifth label.
- **Copy review of PR C's new wording** (#156's PR description): "Layover is answering…", "Layover is answering" (the message box), "Stop", "Layover could not take your message just now, so it was not sent.", "Layover could not finish this answer.", "You stopped this answer.", "Ask again", "Not sent", "A new trip", "Earlier version", "Web results stay in the chat. They are not added to your trip." (board wording), and the sample trip's "This is a sample trip, so Layover can't answer here. Start a new trip to chat."
- **Copy review of PR A's new wording** (#163's description): "Choose one", "Nothing is searched until you pick one.", "Or type your own answer.", "Layover is looking up the choices", "Any London airport", "From any London airport", the children chips.
- **Process issues for agent-workflows (from PR A):** builders twice reported `make check-fast` as passing when it failed (the controller now re-runs lint itself and asks for pasted output); one fix agent was told by its own instructions not to write its report file; the stop hook runs on a subagent's half-finished edits; the end-to-end gallery accessibility test runs close to its 30 s limit (29.8 s alone) as the gallery grows.
- **An existing local database** (made before PR A switched migrations): run `uv --directory backend run --extra db --extra maf alembic stamp 0001`, then `make migrate`.
- **Speed-up proposals:** proposal 1 is decided (docs-only pushes run `make check-fast`; register, 7 Dec 2026), but the rule text in `AGENTS.md` ("Checks") and the house rules still has to be changed to say so. Decide whether unattended batches may use proposals 3 and 4 (proposal 2 is decided in [0021](../decisions/0021-batches-two-in-parallel.md); see [speed-proposals.md](speed-proposals.md)) (the same points are on agent-workflows #73).
- **Confirm SIX Group's terms in a browser:** the [data sources](../references/data-sources.md) row for the ISO 4217 list summarises an automated read of SIX's [terms of use](https://www.six-group.com/en/services/legal/terms-of-use.html); check the wording matches.
- Make the mood scenes in ChatGPT from the prompts in [mood-scene-prompts.md](../design/boards/mood-scene-prompts.md) (welcome and "How Layover works" only; P4 now uses the served Lisbon photo on "How Layover works", and #35 is closed), and send them to the agent to register before they are committed ([#35](https://github.com/olaheavy-dev/layover/issues/35)).
- Before Layover goes public: read OpenAI's sharing and publication policy again by hand, for the mood scenes' labelling.
- Pin Floorplan in agent-workflows ([agent-workflows#30](https://github.com/olaheavy-dev/agent-workflows/issues/30)); until then the installed plugin follows the author's latest version. Afterwards, uninstall `floorplan@floorplan` from the author's marketplace.
- Review the process issues in the weekly process review: [agent-workflows#31](https://github.com/olaheavy-dev/agent-workflows/issues/31) (brainstorming's open questions bypassed the prompt-window rule), [#32](https://github.com/olaheavy-dev/agent-workflows/issues/32) (research quotes reached docs unchecked), [#33](https://github.com/olaheavy-dev/agent-workflows/issues/33) (design options as whole screens; restrained palettes), [#35](https://github.com/olaheavy-dev/agent-workflows/issues/35) (a readiness review before a phase that builds from approved documents) [#38](https://github.com/olaheavy-dev/agent-workflows/issues/38) (ask for the feel and reference logos before drawing logo options) and [#39](https://github.com/olaheavy-dev/agent-workflows/issues/39) (generated files changed by commit hooks; check them in a browser) and [#41](https://github.com/olaheavy-dev/agent-workflows/issues/41) (the alert check before merging missed alerts that a newly turned-on CodeQL language brings in); from 22 Nov 2026, [#43](https://github.com/olaheavy-dev/agent-workflows/issues/43) (confirm each required check reported on the head commit), [#45](https://github.com/olaheavy-dev/agent-workflows/issues/45) (the pre-flight check should search recorded owner answers for the settings a change touches), [#51](https://github.com/olaheavy-dev/agent-workflows/issues/51) (test a plan's end-to-end checks against what the code can do by then) and [#52](https://github.com/olaheavy-dev/agent-workflows/issues/52) (parallel reviewers in one worktree collide on test server ports); from 23 Nov 2026, [#54](https://github.com/olaheavy-dev/agent-workflows/issues/54) (the push hook's two messages contradict each other), [#55](https://github.com/olaheavy-dev/agent-workflows/issues/55) (register lines put the agent's reasons in the owner's mouth), a new case on [#41](https://github.com/olaheavy-dev/agent-workflows/issues/41) (the alert check looked at the PR's head, not its merge ref), and [#58](https://github.com/olaheavy-dev/agent-workflows/issues/58) (a local `make check` skips the screenshot tests, so a text change passed locally and failed in CI).
- Review the copy in [PR #94's description](https://github.com/olaheavy-dev/layover/pull/94) (the list of new fixed wording, including the page titles and "This link does not work").
- Confirm the fixed TfL Journey Planner link in the transport widget, and check TfL's terms for the "Geomni UK Map data" credit ([#86](https://github.com/olaheavy-dev/layover/issues/86)).
- Follow-ups opened from PR D's reviews: [#89](https://github.com/olaheavy-dev/layover/issues/89) (widget consistency), [#90](https://github.com/olaheavy-dev/layover/issues/90) (a shared trip reveals the party size: your privacy decision), [#91](https://github.com/olaheavy-dev/layover/issues/91) (template drift) and [#92](https://github.com/olaheavy-dev/layover/issues/92) (layout drift from the boards).
- Review the new fixed wording from PR E: the error page title "Something went wrong · Layover" ([#98](https://github.com/olaheavy-dev/layover/pull/98)).
- Copy review of the holiday names' American spelling ("Labor Day") for countries without `en_GB` (owner chose "British where available", 9 Dec 2026; [#80](https://github.com/olaheavy-dev/layover/issues/80)); and of #80's new empty line, "No national public holidays in {Month} {year}. Regional holidays may still apply." (the plan wrote it without the year, to match the existing "No public holidays in May 2027."). It shows for every country whose holidays library lists regions, which is most of them (Portugal, Spain, France, Italy, Germany and the UK among them), not only the UK.
- Watch Portugal's Proposta de Lei 77/XVII/1 (labour reform) in case it changes article 234 of the Labour Code, the list the holidays test relies on.
- Travelpayouts: join the Aviasales programme and find the API token (Profile → API token). Keep the token out of chat and out of git.
- Duffel: create a test-mode account and token (`duffel_test_...`).
- Nuitee: create an account and sandbox key before build step 6 (owner's call, 21 Nov 2026: use the sandbox without asking Nuitee, #46).
- Before build step 4: read the Travelpayouts partner agreement (or ask the agent to read it in a browser) to confirm fares may link to Aviasales without a partner marker.
- Travelpayouts project: create it once Layover has a site (Travelpayouts asks for a link to a traffic source). It is needed before commission is switched on, not before.
- Travelpayouts payouts: set up the payout method yourself when earnings start (agents never enter payment details).
- Seven OpenSSF Scorecard alerts are open on `main`: branch protection, code review, maintained, fuzzing, CII best practices, pinned dependencies (in the template's `frontend/Dockerfile`), and vulnerabilities (the four `orjson` advisories, #426). They are repository-health grades and don't block merges (owner: "Exempt Scorecard grades (Recommended)"); improve them when possible.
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
