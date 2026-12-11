# Batch D: template upstreams: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan ticket by ticket. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md)): build one issue per fresh subagent, follow "How work flows" in `AGENTS.md`, and use the "Build order and pairing" section at the end of this plan.

**Goal:** the fixes Layover made to template-owned files, and the template fixes Layover found, reach `house-template-base`, `-fastapi` and `-nextjs` as pull requests the owner merges, Layover's own small fixes land, and a copier update brings the released templates back into Layover.

**Architecture:** no new Layover code beyond one check (`tools/check_third_party.py`) and one record (`docs/references/template-drift.md`). Three template PRs (one per repository), four Layover PRs, and one owner-merged copier update.

**Spec:** GitHub issues #72, #73, #76, #87, #91, #109, #110, #129, #131, #135, #143, #149, #160, #161, #258 (replaces #171), #198; infra request `olaheavy-dev/infra#203`; decision 0021; the `AGENTS.md` of each template repository (read it before working there).

## Global Constraints

- Every ticket follows `AGENTS.md`: one issue per branch (`type/short-description`), test first, `make check` before every push (a subagent runs `make check-fast`; the main session runs `make check`), a fresh-context pre-push review, then a PR with `@codex review`. Squash-merge only under "When merging", one merge at a time, never `gh pr merge --auto`.
- Numbers are test-first (`test-first` skill): each expected figure is worked by hand and cites its source.
- No new dependency, no model call and no spending beyond what a ticket names. No secrets. British English. No attribution lines in commits or PRs.
- Check the official documentation for the pinned version before using any package API, and cite it in `docs/references/third-party.md`.
- Each PR updates `docs/planning/status.md` and `docs/planning/backlog.md` when it changes what is done, open or next, and uses `.github/pull_request_template.md` (feature PRs add "How it works" and "Concepts to learn"; every PR lists "Noticed, not changed", each item also opened as a `noticed` issue).
- Generated files (`schemas/**`, `frontend/src/lib/api/schema.d.ts`, gallery screenshots) are regenerated after merging `main` (`make api-types`, `python -m app.contract.export`, the screenshot refresh), never merged by hand.
- Decision 0021: at most two tickets build at once, only when they share no files (the handover files `status.md`, `backlog.md` and the register in `docs/decisions/README.md` don't count); heavy checks run one at a time; merges are one at a time.
- Stop and ask the owner for: an undecided product choice, a dependency not approved, work well beyond the issue, three failed attempts at one problem, a plan that proves wrong, a finding you dispute, a PR on the owner-only list, or a site the network proxy refuses.
- **Template repositories:** open pull requests and branches only; never merge in `house-template-base`, `-fastapi` or `-nextjs`. Read each repository's `AGENTS.md` first and follow it. No attribution lines there either.
- Check each package or tool against its official documentation for the pinned version (the Dependabot options reference, the GitHub concurrency docs, the Next.js Content Security Policy guide, the Claude Code hooks reference).
- Layover PRs that touch `.github/` are not owner-only unless they change permissions, rulesets or merge rules (owner, 9 Dec 2026). Anything under `.claude/hooks/` stays owner-only.

## Review Focus

1. **Each change is in the right repository.** #72 and #110 are Layover's own files, not the template's.
2. **Template golden files** (`tests/test_golden_render.py`) are updated with each rendered change in the FastAPI template.
3. **No new template dependency without a note.** `tenacity` in the `maf` extra (#198) is the owner's to approve when merging.
4. **#72 never fails a Dependabot PR on a version difference**, only on a missing row.
5. **The copier update keeps Layover's intended differences**, each recorded, and brings in no conflict markers.

## Summary

| Issue | Title (short) | Where the fix belongs | Size | Files touched (Layover unless marked) | Depends on |
|---|---|---|---|---|---|
| #72 | Check that `third-party.md` matches the lock files | Layover only | M | new `tools/check_third_party.py`, `tools/test_check_third_party.py`, a `mk/*.mk` target or the template-owned `Makefile`, `docs/references/third-party.md` | C1 (#93) |
| #73 | PR title check cancelled on a Dependabot rebase plus rename | base, then copier update | S | base: `template/.github/workflows/pr-title.yml`, `tests/test_workflows.py` | none |
| #76 | No Dependabot group for agent-framework | base + fastapi (comment) + Layover now | S | `.github/dependabot.yml`, `backend/pyproject.toml` (comment); base: `template/.github/dependabot.yml.jinja`; fastapi: `template/backend/pyproject.toml` | shares a file with #109 |
| #87 | Prefetch responses have no CSP header | nextjs template | S | nextjs: `template/frontend/src/proxy.ts`, `src/proxy.test.ts` | none |
| #91 | Drift from PR D | nextjs + Layover (record) | M | nextjs: `template/frontend/src/lib/api/proxy.ts`, `.claude/rules/nextjs.md.jinja`; Layover: new `docs/references/template-drift.md` | shares a file with #149 |
| #109 | Wrong references in pyproject comments | fastapi + Layover | S | `backend/pyproject.toml`; fastapi: `template/backend/pyproject.toml` + golden files | with #76 |
| #110 | Two stale lines in AGENTS.md | Layover only | S | `AGENTS.md` | none |
| #129 | Network-free ping test | fastapi only | S | fastapi: `template/backend/tests/test_db.py` | none |
| #131 | guard-bash docstring | base only | S | base: `template/.claude/hooks/guard-bash.py` | none |
| #135 | "Never reuse a running server" | nextjs only | S | nextjs: `template/frontend/playwright.config.ts`, new `playwright.config.test.ts`, `.claude/rules/nextjs.md.jinja` | shares the rules file with #91 |
| #143 | `.pnpm-store/` in the base `.gitignore` | base only | S | base: `template/.gitignore` | none |
| #149 | Proxy's own timer | nextjs only | S | nextjs: `template/frontend/src/lib/api/proxy.ts`, `proxy.test.ts` | same file as #91 (one PR) |
| #160 | IDs out of problem instances, logs and spans | fastapi + Layover | M | `backend/src/app/limits.py`, `problems.py`, tests; fastapi: `log.py`, `problems.py`, `limits.py`, `db.py`, `llm/core/errors.py`, tests, golden files | none |
| #161 | Stale text and test isolation after `llm: maf` | fastapi + Layover | S | `.claude/rules/fastapi.md`, `backend/tests/evals/conftest.py`; fastapi: `.claude/rules/fastapi.md.jinja`, `tests/test_telemetry.py` | none |
| #258 (replaces #171) | `check-quick` and `check-fast` split; the stop hook runs `check-quick` from the repository root (Layover's #251) | base, FastAPI, Next.js; Layover via the copier update | M | base: `Makefile`, `template/.claude/hooks/stop-checks.py`, `tests/test_hooks.py`; FastAPI and Next.js: their `mk/*.mk` | none |
| #198 | MAF MCP tool needs tenacity | fastapi only | S | fastapi: `template/backend/pyproject.toml`, `uv.lock` | links to fastapi#75 |
| (new) | Copier update of the three layers | Layover | L | many template-owned files | all template PRs released |

Sizes for the 16 issues: **S 13, M 3 (#72, #91, #160)**. The new copier update ticket is L. #40 (closed) and #126 (parked) are not in this batch.

## Grouped by target repository

**house-template-base** (one PR, or two if the owner wants the workflow change apart): #131 (docstring), #258 (the `check-quick` split, the stop hook from the root, and a test), #143 (`.gitignore` line), #73 (pr-title concurrency), #76 (dependabot group).

**house-template-fastapi** (D2, one PR): #129 (ping tests), #160 (route template everywhere, `hide_parameters=True`, 413 `instance`), #161 points 1 and 3, #109 (references), #76 (comment), #198 (tenacity in the `maf` extra). Its `tests/test_golden_render.py` golden files change with it.

**house-template-nextjs** (D3, one PR): #149 (own timer), #91 (rename and the real-404 note), #135 (reuse setting, its test, the rules line), #87 (comment and test).

**Layover only** (these can merge in the batch): #110, #72, and the Layover parts of #109, #160, #161 and #91, plus #76's local Dependabot group. Suggested PRs: D4 `docs:`/`chore:` for #110, #109 local, #161 local, #76 local (no shared files with D5 or D6); D5 `fix:` #160 local (limits.py and problems.py); D6 `feat:`/`chore:` #72; D7 `docs:` #91's drift record.

**After the template releases:** one Layover PR, "chore: update the template layers" (D8), owner-only (it brings `.claude/hooks/` changes). Then close the template-only issues (#129, #131, #135, #143, #149, #171, #258, #198) with links.

## Scope after the owner's answers

- **#40** is closed, and **#126** is parked: neither is in this plan.
- **Write access is confirmed.** The three template repositories take pull requests from the sandbox's token. Agents open PRs and never merge them; the owner merges the template PRs and the release-please PRs. Before working in a template repository, read its `AGENTS.md`.
- **The batch ends with the owner.** Only the Layover-side PRs (D4 to D7) can go all the way to a merge by an agent. The template PRs (D1 to D3) and the copier update (D8) wait for the owner. If the owner has not merged the template PRs by round 14, D8 waits; nothing else is blocked by it.

## Tickets

| Ticket | What | Issues | Repository | Size | Merged by |
|---|---|---|---|---|---|
| D1 | Base template PR | #131 (docstring), #258 (the `check-quick` split and the stop hook from the root), #143 (`.gitignore` line), #73 (pr-title concurrency), #76 (Dependabot group) | `house-template-base` | M together | owner |
| D2 | FastAPI template PR | #129 (ping tests), #160 (route template, `hide_parameters=True`, 413 `instance`), #161 points 1 and 3, #109 (references), #76 (comment), #198 (tenacity in the `maf` extra) | `house-template-fastapi` | L together | owner |
| D3 | Next.js template PR | #149 (own timer), #91 (`badSegment` rename, real-404 note), #135 (reuse setting, test, rules line), #87 (comment and test) | `house-template-nextjs` | M together | owner |
| D4 | Layover docs and chore group | #110, #109 (Layover part), #161 (Layover part), #76 (local Dependabot group and comment) | Layover | S | agent, under "When merging" |
| D5 | #160 Layover part | the 413 `instance` | Layover | S | agent |
| D6 | #72 | `tools/check_third_party.py` in `make check` | Layover | M | agent |
| D7 | #91 drift record | `docs/references/template-drift.md` | Layover | S | agent |
| D8 | Copier update of the three layers | every template PR above, once released | Layover | L | **owner** (`.claude/hooks/`) |

Per-issue detail follows. For each template issue the template PR comes first; the Layover issue closes with a link when the Layover side has taken it (D8).

## Per issue

### #72 Check that `third-party.md` matches the lock files
- **Goal:** a check in `make check` that fails when a listed package has no row, and warns when a row's version differs from the lock file.
- **Finding:** `docs/references/third-party.md` is Layover's own file; no template has one. So this is a Layover change, and the `template-candidate` label can go. The versions sit in free-text table rows (for example "fastapi 0.165.0").
- **Approach:** `tools/check_third_party.py` reads the direct dependencies from `backend/pyproject.toml` with their locked versions from `backend/uv.lock` (standard-library `tomllib`), and from `frontend/package.json` (exact pins); then the first cell of each row in `third-party.md`. It fails on a missing row and only warns on a version mismatch (the owner's choice). Add it to the project's check list (a `mk/*.mk` file or the template-owned `Makefile`).
- **Acceptance criteria:** tests in `tools/test_check_third_party.py`: a matching file passes; a direct dependency with no row fails and names it; a changed version only warns (the check still passes); an extra that the answers leave out ("Locked in `uv.lock`, not installed") is accepted; a missing lock file gives a clear error, not a crash; the real repository passes.
- **Owner-only?** No. **Money?** No. **Note:** because a version difference only warns, Dependabot PRs still merge on green checks; an agent updates the versions in batches (for example at each gate). Some rows will be out of date for a while, and the warning makes that visible.

### #73 PR title check cancelled by a Dependabot rebase plus rename
- **Goal:** a rename at the same moment as a push never leaves the required title check "Expected".
- **Approach:** in base `template/.github/workflows/pr-title.yml`, set `cancel-in-progress: false` (the run takes seconds). The other fix in the issue, grouping by head SHA and event, is more complex for no gain. Check the GitHub concurrency docs ("Control the concurrency of workflows and jobs") before the change.
- **Acceptance criteria:** `tests/test_workflows.py` in base asserts the pr-title workflow does not cancel in progress; `actionlint` and `zizmor` pass.
- **Owner-only?** No. The owner chose to follow `AGENTS.md`'s list (only permission, ruleset and merge-rule changes are owner-only); this changes no permission. **Money?** No.

### #76 No Dependabot group for the agent-framework packages
- **Goal:** an agent-framework pre-release bump arrives in its own PR, never in the minor-and-patch group.
- **Approach:** add a group `maf-packages` (patterns `agent-framework*`, `msgspec`) before `python-minor-and-patch` in the uv entry. Dependabot puts a dependency in the first group it matches (Dependabot options reference, `groups`), and a group whose packages are absent does nothing, so base can add it for every FastAPI project. The template repository already uses a `maf-packages` group for its own `/template/backend`. In the fastapi template, change the pyproject comment so it matches. In Layover, add the same group to `.github/dependabot.yml` now and correct the comment in `backend/pyproject.toml` (with #109).
- **Acceptance criteria:** base `tests/test_render.py` asserts the rendered `dependabot.yml` has the group first; Layover: `actionlint` and the Dependabot config schema pass in `make check` (the `check-dependabot` hook, if present; else review).
- **Owner-only?** No (same decision on `.github/`). **Money?** No.

### #87 Prefetch responses have no CSP header
- **Goal:** confirm the prefetch skip is correct for Next.js 16.4 and say so in the code.
- **Approach:** read the Next.js "Content Security Policy" guide for the pinned version (16.4.x, linked from `third-party.md`). The guide's middleware/proxy matcher skips prefetches on purpose (read on 9 Dec 2026, [Content Security Policy guide](https://nextjs.org/docs/app/guides/content-security-policy): "We recommend ignoring matching prefetches (from next/link) and static assets that don't need the CSP header", with a `matcher` that skips requests carrying the `next-router-prefetch` header or `purpose: prefetch`; the builder still checks it against the pinned 16.4.x page). A prefetch answer is an RSC payload that the app fetches; it is never rendered as a document, so a CSP header there has no effect. If the docs confirm it: add a comment with the link in the template's `proxy.ts` and a test that a prefetch request is skipped. If the docs don't confirm it: remove the skip, with a test that a prefetch response carries the CSP.
- **Acceptance criteria:** nextjs `src/proxy.test.ts`: "a prefetch request is passed through untouched" (or "carries the CSP"). Then close Layover #87 with the docs link.
- **Owner-only?** No. **Money?** No. **Related:** house-template-nextjs#29 (API proxy responses carry no CSP) is a different gap; mention it, don't fold it in.

### #91 Template drift from PR D
- **Goal:** the next update doesn't bring back `unsafe` or the 200-streaming not-found, and the Layover-only parts are written down.
- **Approach:** upstream the `unsafe` to `badSegment` rename (generic: other projects may run a copy check too). For the real-404 pattern: the template has no dynamic routes to show it on, so add a short note in `.claude/rules/nextjs.md.jinja` (under Cache Components, `notFound()` streams a 200; rewrite to a not-found path in `proxy.ts` with status 404 and the CSP headers). The `pages.spec.ts` page list and the trip-link logic in `proxy.ts` stay Layover-only. Record them in a new `docs/references/template-drift.md` (Agent's call, default: one table of template-owned files Layover changed on purpose, with the reason and the PR). This is the "local patches" record the issue asks for; none exists yet.
- **Acceptance criteria:** nextjs `src/lib/api/proxy.test.ts` still passes with the rename (no behaviour change); nextjs `tests/test_render.py` renders the rules note; Layover: the drift file lists proxy.ts, lib/api/proxy.ts, pages.spec.ts and playwright.config.ts (review).
- **Owner-only?** No. **Money?** No.

### #109 Wrong references in `backend/pyproject.toml` comments
- **Finding:** in the template, "docs/decisions/0002", "#59" and "#29" are the **template repository's** own decision and issues (house-template-fastapi#59, #29). Copied into a project, they point at the project's own, unrelated items. The fourth point is out of date: `make eval` exists now (`mk/fastapi.mk` line 68, since `llm: maf`), so that comment is correct.
- **Approach:** template: write the references as full links (`olaheavy-dev/house-template-fastapi#59`, and the template's decision by URL). Layover: the same fix locally (0002 → Layover's 0013 for MAF, and the full links for #59 and #29), in the same PR as #76's comment.
- **Acceptance criteria:** fastapi `test_golden_render.py` golden files updated; a grep test in fastapi `tests/test_render.py` that the rendered pyproject has no bare `#<number>` reference. Layover: review only (comment text).
- **Owner-only?** No. **Money?** No.

### #110 Two stale lines in AGENTS.md
- **Finding:** both lines are Layover's own text. The base template's AGENTS.md (98 lines) has neither the Floorplan bullet nor the "Live services" bullet. So this is a Layover-only fix, and a copier update merges around it.
- **Approach:** Floorplan bullet: say that `tools/check_floorplan.py` (in `make check`) checks for local paths. Live services bullet: `backend/tests/recorded/<provider>/`. Pre-flight: grep for `tests/recorded/` elsewhere in docs and rules.
- **Acceptance criteria:** review; `make check` passes. Neither line is a merge rule, so the PR is not owner-only.
- **Size:** S. **Money?** No.
### #129 Network-free ping test into house-template-fastapi
- **Approach:** copy Layover's `test_ping_gives_up_instead_of_hanging` and `test_ping_reports_a_refused_connection_at_once` (`backend/tests/test_db.py`, from #128) into `template/backend/tests/test_db.py`, replacing the `10.255.255.1` test.
- **Acceptance criteria:** the template's rendered-project test run passes both tests, with no route to `10.255.255.1` needed. Then close Layover #129.
- **Owner-only?** No.

### #131 guard-bash docstring on bare pushes
- **Approach:** in base `template/.claude/hooks/guard-bash.py`, lines 10 and 143: say that bare pushes are refused (`NAME_THE_BRANCH`). Docstring only. Layover's copy matches the template byte for byte, so the copier update brings it in cleanly.
- **Acceptance criteria:** base `tests/test_hooks.py`, the existing test that a bare push is refused, still passes.
- **Owner-only?** In Layover yes (`.claude/hooks/`, through the copier update PR). The upstream PR is in another repository, so the owner merges it.

### #135 "Never reuse a running server" into house-template-nextjs
- **Approach:** in the template's `playwright.config.ts`, add `REUSE = !CI && process.env.PW_REUSE_SERVER === "1"` on its one web server. Copy Layover's `frontend/playwright.config.test.ts`, cut down to the template's one server. Add the rules sentence to `.claude/rules/nextjs.md.jinja` (port 3100 only; the template has no backend server).
- **Acceptance criteria:** the copied `playwright.config.test.ts` tests (reuse off by default, on with the variable, never in CI). Then close Layover #135.

### #143 `.pnpm-store/` in the base `.gitignore`
- **Approach:** add `.pnpm-store/` with its comment under "Tool caches and build output" in `template/.gitignore`. A render test checks the line.
- **Acceptance criteria:** base `tests/test_render.py` asserts the rendered `.gitignore` has `.pnpm-store/`. Then close Layover #143.

### #149 The proxy's own timer into house-template-nextjs
- **Approach:** copy Layover's `AbortController` + `setTimeout(...).unref()` block in `src/lib/api/proxy.ts` and its fake-timer test. Do it in the same nextjs PR as #91, because both change `lib/api/proxy.ts`.
- **Acceptance criteria:** the template's `proxy.test.ts` timeout test runs on fake timers (`vi.useFakeTimers`) and passes without waiting in real time.

### #160 IDs out of problem instances, logs and spans
- **Layover part (open points):** `backend/src/app/limits.py` line 65 still puts the raw path (`scope["path"]`) in the 413 `instance`. RFC 9457 §3.1.5 says `instance` is a URI reference, so the braces in `/v1/trips/{trip_id}` are not valid there (RFC 3986 doesn't allow `{` or `}` unencoded). Agent's call: percent-encode the template (`/v1/trips/%7Btrip_id%7D`) in one helper used by every problem response. The website doesn't read `instance` (checked: no use in `frontend/src`), so nothing breaks. The 413 middleware runs before routing, so it has no route template: use `unmatched` (the existing placeholder).
- **Template part:** carry `route_template`, the span fix, `problems.py`, `llm/core/errors.py` (`failure_response`), `db.py` (`hide_parameters=True`) and the `_unexpected` log change upstream, with their tests.
- **Acceptance criteria (Layover):** in `backend/tests/test_limits.py` (or the existing limits test file), "an oversized body on a trip route has no trip ID in the 413 instance"; in the problems tests, "the instance is a valid URI reference" (parse with `urllib.parse` and check no raw braces). Template: the same tests plus `test_an_llm_error_on_a_trip_route_logs_and_shows_no_trip_id`, made generic.
- **Owner-only?** No. **Money?** No.

### #161 Stale text and test isolation after `llm: maf`
- **Point 1:** `.claude/rules/fastapi.md` line 34 (Layover) and the template's line 53 say the app does not yet refuse to start with `ENABLE_SENSITIVE_DATA` on. It does now; the template's own line 45 says so. Fix both places.
- **Point 2:** `backend/tests/evals/conftest.py` docstring says results upload to LangSmith. That is right for the template; Layover's decision 0016 turns uploads off. Fix in Layover only, and list it in the drift record (#91).
- **Point 3:** in the fastapi template, the test that sets the global tracer provider: restore the provider in a fixture (or use a local `TracerProvider` instead of the global one), so later tests are not affected.
- **Point 4:** done in Layover (#172) and raised upstream (house-template-fastapi#130, #156). Leave those to the template issues.
- **Acceptance criteria:** Layover: review of the two text changes. Template: a test after the tracer test asserts the global provider is the one the session started with.

### #171 Stop hook runs `make check-fast` in the current folder

**Update, 11 Dec 2026:** Layover's #251 built this in Layover (the stop hook runs `make check-quick` from the repository root), so #171 closes there. #258 carries the whole change to the templates; read it, not this section, for D1.
- **Approach:** upstream issue house-template-base#58 exists. In `template/.claude/hooks/stop-checks.py`, pass `cwd=os.environ.get("CLAUDE_PROJECT_DIR")` (the hooks reference documents this variable: https://code.claude.com/docs/en/hooks.md), falling back to the git top-level folder when it is unset.
- **Acceptance criteria:** base `tests/test_hooks.py`: "the stop hook runs from a subfolder and still finds the Makefile"; "with `CLAUDE_PROJECT_DIR` unset it uses the git root".
- **Owner-only?** In Layover yes (through the copier update). Close base#58 and Layover #171 when released and taken.

### #198 MAF's MCP tool needs tenacity
- **Finding:** Layover's part is done (`backend/pyproject.toml` line 60, owner 3 Dec 2026). The template still pins `agent-framework-core==1.25.0`. Check whether 1.25.0 also needs `tenacity` before adding it. house-template-fastapi#75 ("feat(maf): MCP tools") is where an MCP helper belongs.
- **Approach:** add `tenacity` to the template's `maf` extra (in the same release as any core bump to 1.26), and comment on fastapi#75 with Layover's wrapper (`backend/src/app/llm/maf/mcp.py`) as a starting point. The MCP helper itself is out of scope here.
- **Acceptance criteria:** a template test that imports `agent_framework`'s MCP tool module's tenacity use (or `import tenacity`) in the `maf` render passes. Then close Layover #198.
- **Note:** tenacity in the template is a new dependency for every project on `llm: maf`. The owner approved it for Layover; the template's own approval is the owner's when they merge.

### D8 Copier update of the three layers into Layover (new issue, opened when the template PRs are released)

- **Goal:** Layover takes the new releases of `house-template-base`, `-fastapi` and `-nextjs`, so the template-only issues can close.
- **Approach:** after the owner has merged D1 to D3 and their release-please PRs, run `copier update -a .copier-answers.base.yml` (and the same for the FastAPI and Next.js answer files) on a branch. The base layer brings `.claude/hooks/` changes (#131, #171). The FastAPI and Next.js layers will conflict with Layover's own changes to template-owned files (`log.py`, `problems.py`, `proxy.ts`, `playwright.config.ts` and others): resolve the conflict markers by hand, keeping Layover's intended differences, and record each kept difference in `docs/references/template-drift.md` (D7). Then run `make check`, close the template-only issues (#129, #131, #135, #143, #149, #171, #198) with links, and close Layover #87 with the docs link.
- **Acceptance criteria:** `make check` passes with no conflict markers left (the existing merge-conflict check); `.copier-answers.*.yml` name the new template versions; every kept local difference is in `template-drift.md` (review); the template-only issues are closed with links.
- **Owner-only?** Yes: it changes `.claude/hooks/` (the owner merges it). **Size:** L. **Depends on:** D1 to D3 merged and released, D4 to D7 merged. **Model calls or money?** None. It runs alone: it touches template-owned files all over the repository.

## Decided (owner, 9 Dec 2026)

- **Scope.** Decided (owner, 9 Dec 2026): "A: step 2 leftovers (Recommended), B: widgets and contract (Recommended), C: map, D: template upstreams" (all four batches).
- **How template changes are made.** First the owner chose "Check you can request PRs first". After the check (the token has push and admin rights on all three templates; the sandbox notes don't list them), Decided (owner, 9 Dec 2026): "Yes, PRs only (Recommended)". Agents open PRs and branches in `house-template-base`, `-fastapi` and `-nextjs` and never merge there. Infra request `olaheavy-dev/infra#203` asks for the sandbox notes to list them.
- **`.github/` changes.** Decided (owner, 9 Dec 2026): "As AGENTS.md says (Recommended)". Only permission, ruleset and merge-rule changes are owner-only.
- **#40.** Decided (owner, 9 Dec 2026): "Keep it local, close #40 (Recommended)". #40 is closed.
- **#72, how strict the check is.** Decided (owner, 9 Dec 2026): "Fail missing, warn version (Recommended)".
- **#126.** Decided (owner, 9 Dec 2026): "Park it (Recommended)". It stays open as a low-priority template idea and leaves this batch.
- **New `noticed` issue from this batch's planning:** #243 (the template's `record-llm` key check), which came from #179 in batch A; see that plan.

## Build order and pairing

- **D1, D2 and D3 are in different repositories.** They share no Layover file and may build beside any Layover ticket that has no file in common (they have none). They are placed in rounds 7 to 9 of the cross-batch order, beside batch C's website tickets, so the owner can merge them while the other work builds. Each PR runs that repository's own checks; the sandbox's heavy-work slots still apply. If the owner wants the template changes sooner, swap D1 to D3 with the batch B backend tickets in rounds 2 to 5.
- **D4 and D5 may pair** (D4: `AGENTS.md`, `.github/dependabot.yml`, `backend/pyproject.toml` comments, `.claude/rules/fastapi.md`, `backend/tests/evals/conftest.py`; D5: `backend/src/app/limits.py`, `problems.py`, their tests). In the cross-batch order D4 pairs with D5, and D6 with D7, which share no file with them.
- **D6 (#72) runs after C1 (#93)**, which adds a row to `docs/references/third-party.md`. It must not edit `mk/agents.mk`.
- **D7 runs after D4** (it records #161's Layover-only docstring) and before D8.
- **D8 runs alone and last.**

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
