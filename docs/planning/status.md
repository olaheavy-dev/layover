# Status

Overwritten at the end of every session by the agent that ran it (AGENTS.md, "How work flows"); git history keeps the earlier ones.

Last updated: 27 Dec 2026, at the end of the session. Next: finish the three template pull requests (step 2 below).

## Where we are

- **Steps 1 and 2 are finished** (gates #112 and #237). **Step 3 ("Facts about one place") is built**, waves 1 and 2, and merged by 26 Dec 2026. Its gate, #503, has two parts: the review and tidy-up now (owner: "Start the gate's review (Recommended)", 26 Dec 2026), and the paid run (#456) from January 2027. The gate and the Build 3 milestone stay open until both are done.
- **The build order** is in [01 §4](../product/01-research-and-direction.md#4-build-order). The MVP is that order through step 7, public (register, 8 Dec 2026).
- **Hosting is decided** ([0014](../decisions/0014-hosting-and-database.md)): a shared DigitalOcean server in London, with the database in Neon.
- **Step 3's plans:** [design](../superpowers/specs/2026-12-22-build-step-3-place-and-facts-design.md), [wave 1](../superpowers/plans/2026-12-22-build-step-3-wave-1.md), [wave 2](../superpowers/plans/2026-12-22-build-step-3-wave-2.md). The owner's answers are in the [register](../decisions/README.md#register).

| Issue | What it built | PR |
|---|---|---|
| #429 | Contract and storage for a trip's place and facts | #441 |
| #430 | Choose and change the place | #449 |
| #431 | Facts route, map, daylight, time difference, holidays | #445 |
| #432 | Typical weather and sea temperature | #446 |
| #433 | Money and the introduction | #448 |
| #369 | The website: place offer and trip panel | #452 |
| #434 | The research agent and wave 1's evaluation cases | #462 |
| #436 | Stored travel guides and text search | #489 |
| #435 | Travel advice in GOV.UK's own words | #493 |
| #437 | Search by meaning, off by default (`GUIDE_VECTORS`) | #495 |
| #438 | The chat quotes travel guides | #502 |

Batch H is merged apart from P6c, events from Ticketmaster ([plan](../superpowers/plans/2026-12-14-batch-h.md)). Unattended ticket batches may build two tickets at once, three on the owner's Mac ([0021](../decisions/0021-batches-two-in-parallel.md), [0024](../decisions/0024-three-builds-on-the-mac.md)).

## Open pull requests

- **[house-template-base#64](https://github.com/olaheavy-dev/house-template-base/pull/64)**: ready for the owner to merge, but only together with the other two templates (step 2 below).
- **#123** (Dependabot, the website's npm major group): `make check` fails on `pnpm peers check` until other packages support the new versions. The owner keeps it open as the tracker (#71).

## Next steps

1. **Done:** part 1 of the step 3 gate (review, tidy-up, triage, map), and the place list job ([plan](../superpowers/plans/2026-12-26-place-list.md)): #467, #418, #490 and #491 in #523, #487 in #521. Part 2 of the gate is the paid run in January, step 3 below.
2. **The shared templates** ("After the place list (Recommended)", 26 Dec 2026; plan and answers: [batch D](../superpowers/plans/2026-12-09-batch-d-template-upstreams.md)). Each template repository has a branch named `feat/layover-upstreams`. The owner merges all three, close together: the fast check runs a layer's tests only when both the base and that layer are new.

   | Template | Where it is | What is left |
   |---|---|---|
   | base | [#64](https://github.com/olaheavy-dev/house-template-base/pull/64): Codex found no major issues, all checks pass | The owner's merge, with the other two |
   | nextjs | Built and reviewed twice; 136 tests pass. Branch pushed, no pull request yet | The third review, stopped at the end of the session, of the last six commits (`git diff 8267725..HEAD`: the `copier update` fixes, house-template-nextjs#35). Then the pull request and Codex |
   | fastapi | Built; 308 tests pass, and four rendered variants pass their full checks. Branch pushed, no pull request yet | The first fresh review, stopped at the end of the session (privacy of IDs in problems, logs and spans first). Then the pull request and Codex |

   - **Merge order:** house-template-nextjs#24 first (Dependabot's `next` 16.4.5: without it a coding agent's build stops on every other run), then the three pull requests, then the release pull requests.
   - **To ask the owner:** the FastAPI template adds `tenacity` to its `maf` extra (#198), but Agent Framework's MCP tools also need `mcp`. Both, one or neither? Layover has both. The review was to check the licences and the need first.
   - **To mention to the owner:** a problem's `instance` becomes the route, not the address asked for, in every project that takes the FastAPI update.
   - **Then Layover's own update.** The nextjs layer can't go from v0.3.0 to the new version with `copier update`; it needs `copier recopy` once, which overwrites Layover's edits to template files. Follow "Update a project" in that template's README, on a branch, and read every overwritten line. Expect conflicts in the base layer too (seven files). It changes `.claude/hooks/`, so the owner merges it.
   - **For the owner to decide:** house-template-fastapi has four open Dependabot alerts on `orjson` (one critical), with no fixed version on 27 Dec 2026. The owner dismissed the same kind of alerts in Layover in December; the template's are still open.
   - #126 stays parked.
3. **From January 2027, the paid evaluation run (#456, `make eval-step3`):** $6 to $10 (a reviewer's estimate; $284 is only the ceiling), inside $20 a month. Run `INTENT-08`, `INTENT-11`, `WIDGET-23` and `GUIDE-01` to `GUIDE-03` with the rest. It closes #494 with its counts, informs #499 and closes the gate (#503).
4. **Step 4** (fares and compare). Do #508 first (split the two largest chat modules).

## Blockers and open decisions

- **P6c (events, #326, now in step 7)** waits for Ticketmaster to approve the owner's access request (submitted 20 Dec 2026).
- **CI's time limit (#517)** is 45 minutes now (owner, 26 Dec 2026); the template's copy is in house-template-base#64. The pull request runs of #519, #521 and #523 took about 27, 22 and 26 minutes. Close #517 after five runs in a row finish; if they stay over 25 minutes, propose splitting the browser tests.
- **January's budget:** #456, and so closing the gate, waits for it.
- **The sandbox's disk** was 92 to 97% full at times on 12 and 13 Dec 2026 (olaheavy-dev/infra#209, #333).
- **The owner's decisions, needed later:**
  - After trying the guides: whether to search the web when a guide has nothing (#499).
  - Whether a tap water question shows GOV.UK's health advice (#500).
  - Before step 7: how long a working trip link and a shared link last.
  - After step 4 measures a whole trip's cost: the cost-cap figures.
  - Step 7's plan: Neon's plan, region and cost, deployment, backups and the trace destination.
  - Step 7: how to stop scripts from starting trips. ALTCHA (free, open source) is one option beside the hashed-address limit (spec §5c).
  - Step 7: #207, the token for the monthly data refresh pull request.
  - #90: a shared trip can still reveal the party size (privacy).

## Notes later steps need

**Step 4**
- Report Layover's own token figures for the agent team against the single-agent baseline (`TRIP-01`); an outside figure quoted before then cites its source.

**Step 7 (going public)**
- #336: every promise on the welcome card, every Explore link, and "How Layover works" must be true. If one is not, ask the owner again: they turned down trimming.
- The image-publishing workflow must pass `--build-context samples=schemas/samples` to the backend build.
- A failed trip page answers HTTP 200, so uptime checks should watch the backend's `/health/ready`.
- Search by meaning (#437) needs more memory and storage when on, and a larger image either way; the figures are in the register (25 Dec 2026). Check that Neon offers the `vector` extension.
- #222 (the first-message lock needs a direct database connection and pool headroom) must be settled first.
- LangSmith is off. Check its region, retention and terms before the first send ([0016](../decisions/0016-langsmith-check-at-first-use.md)).

**Holds and watches**
- **`vscode-jsonrpc`** stays on 8.x (#100): Aspire 17's generated code imports `vscode-jsonrpc/node.js`, which version 10 doesn't export. Lift the hold when it does.
- **`pillow`:** `fastembed` installs 13.0.0, which has a flaw with no fix yet. The owner accepted it; its Dependabot alert (11) is dismissed. #497 removes the exception.
- **`meteorjson`** is a temporary fork of `orjson`, maintained until 31 May 2027 (#474).
- **Website major upgrades** (#71): OpenTelemetry SDK 3, ESLint 10, TypeScript 7, jsdom 31 wait for upstream support.
- **Scorecard:** seven grade alerts are open (checked 26 Dec 2026). The vulnerabilities one now names only the `pillow` flaw. They don't block merges.
- **Data files:** until #207, refresh `places.json` by hand with `tools/refresh_places.py`.
- **A local database made before build step 2** needs `uv --directory backend run --extra db --extra maf alembic stamp 0001`, then `make migrate`.

**Agent sandbox**
- The model key is `SHARED_ANTHROPIC_API_KEY` (the backend reads `ANTHROPIC_API_KEY`). It is shared, so Layover's own $20 monthly limit is the only limit that is Layover's.
- Heavy checks run one at a time (3.8 GB of memory, no swap; agent-workflows#78).
- The push hook refuses any redirect on `git push`. Worktrees outside `/workspace` are refused (use `/workspace/.worktrees/`, excluded through `.git/info/exclude`; `.worktrees/` in `.gitignore` would make it the default).
- Dependabot may replace a group pull request with a new one, so a batch plan names the group, not the number.
- Refused or failing sites: `www.iata.org`, `docs.ag-ui.com` (proxy; infra#148) and `ourairports.com` (certificate; its GitHub mirror works). `support.travelpayouts.com` refuses automated readers.

## Owner to-dos

**First**
- **Replace the Overpass.ch key: it appeared in chat** (#304). Put the new one in the git-ignored `backend/.env` as `OVERPASS_CH_KEY`. `make record-overpass` refreshes the recordings when due.
- **Try waves 1 and 2.** Ask "What's Lisbon like for food?" and "Do I need a visa for Portugal?". `CHAT_REPLIES=agents` in `backend/.env` gives real facts and replies (paid model calls); without it, facts are samples marked "not real data".
- **Start the paid run (#456)** from January 2027.

**Soon**
- Check the island list in section 11 of step 3's design: the town each island's weather is measured at.
- Merge the three template pull requests together, in the order in "Next steps", step 2, when all three are ready, then Layover's own template update (owner-only: `.claude/hooks/`).
- Add `TEMPLATE_UPDATE_TOKEN` to the `template-update` environment (a fine-grained token with contents and pull requests write). Without it, template updates arrive as an issue.
- olaheavy-dev/infra#203: list the three house templates in the sandbox notes, pull requests only.
- infra#209: more disk, or a cache cleanup policy.
- Decide whether to close #48 (the privacy page is live at `/privacy`).
- Open Aspire, send one chat message and see one trace from the website to PostgreSQL (register, 22 Nov 2026).

**Before their step**
- **Step 4:** join Travelpayouts' Aviasales programme and find the API token (Profile → API token); read the partner agreement, to confirm fares may link to Aviasales without a partner marker; then one test call on a UK route (for example Heathrow to Edinburgh).
- **Step 6:** create a Duffel test-mode account and token (`duffel_test_...`), and a Nuitee account and sandbox key (#46).
- Keep every token out of chat and out of git.
- **Rail sources (free, not urgent):** register on the Rail Data Marketplace and the Rail Delivery Group's DTD portal, and say what their terms allow. Without one, UK trips show no trains.
- **P6c:** when Ticketmaster approves, re-check its terms (commercial use later included), put the key into the secrets and allow `app.ticketmaster.com` through the sandbox proxy. Then say "start P6c". The request keeps the name "vestagraph" (owner, 21 Dec 2026).
- **Before going public:** one VoiceOver check, with the Tab stops on Cached labels (#385).
- **Once Layover has a site:** create the Travelpayouts project. **When earnings start:** set up the payout method yourself.

**Copy reviews** (the wording ships as written; the linked text lists it)
- Steps 1 and 2: #94, #98, #163 (PR A), #200 (web search, and whether the rule card on "How Layover works" names the fifth label), #187 (PR C), #189 (PR B), #224 (PR E1), decision 0019's two replies (#216) and its topic words.
- Batch B: climate chart, holidays, currency and rate lines ([plan](../superpowers/plans/2026-12-09-batch-b-widgets-contract.md)). The line of #295, "No national public holidays in {Month} {year}. Regional holidays may still apply." shows for most countries. Holiday names in American English where a country has no English of its own, and local names in others, such as Hong Kong's "The first day of January".
- #250: the cost estimate and the compare card word the over-budget line differently; decide whether they match. "Source: Not known" now shows on every filled widget with no source label.
- #282 ("Cached, downloaded {date}"), #291 (the card that cannot load), #285 (the failed web search footer).
- Batch G: the renders' words against the shipped ones (register, 14 Dec 2026, C1; on the shared trip, "as of {date}" is now in the age tooltip).
- Batch H: #384, #391, #392, #394, #396.

**Watch or confirm**
- The fixed TfL Journey Planner link in the transport widget, and TfL's terms for the "Geomni UK Map data" credit (#86).
- Portugal's Proposta de Lei 77/XVII/1, in case it changes article 234 of the Labour Code, which the holidays test relies on.
- Optional: a dark-theme export of the two recovery illustrations (the steam is faint on the dark page).
- More memory for the agent sandbox (your call; it may have a running cost, and no size has been measured).

**Process**
- Speed-up proposals 3 and 4: decide whether unattended batches may use them ([speed-proposals.md](speed-proposals.md)). Proposal 1 is decided, but the rule text in AGENTS.md and the house rules does not say it yet.
- agent-workflows#30 (pin Floorplan) is closed: uninstall `floorplan@floorplan` from the author's marketplace if it is still there.
- Not yet logged as process issues: builders twice reported `make check-fast` as passing when it had failed (ask for pasted output), one fix agent's own instructions told it not to write its report file, and the stop hook runs on a subagent's half-finished edits.
- Weekly review, agent-workflows: #31, #32, #33, #35, #37, #38, #39, #40, #41, #43, #45, #51, #52, #54, #55, #58, #68, #73, #74, #75, #76, #77, #78, #108, #110. Also infra#148, house-template-base #58 and #59, house-template-fastapi #130 and #156.
