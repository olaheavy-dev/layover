# Ways to move faster (proposals)

Written on 30 Nov 2026, after a session that fixed #170 and #173 and decided the city-group source. Proposal 1 is decided (7 Dec 2026), and proposal 2 is decided for unattended batches (8 Dec 2026); the rest are not adopted yet. Each proposal says whether it needs the owner's decision; proposals 3 and 4 still need it for unattended ticket batches, where [0021](../decisions/0021-batches-two-in-parallel.md) allows two tickets at once and no more. A rule change follows rule 8 of `AGENTS.md` (a prompt window, then a register line or decision record). Process changes for every project belong in [agent-workflows](https://github.com/olaheavy-dev/agent-workflows) as `process` issues; the points here are on agent-workflows #73.

## Where the time went on 30 Nov 2026

These are observations from that one session in the agent sandbox, taken from the session's own command timings and its PRs.

| What | Time | Why it repeated |
|---|---|---|
| `make check` before each push | about 8 to 10 minutes; the end-to-end tests about 4 to 5 of them | Run before every push, docs-only pushes included: #172 and #175 each needed three or four runs |
| Waiting for Codex and CI | 1 to 8 minutes per round | The agent waited instead of starting other work |
| Work done one item at a time | — | One ticket, its review and its PR, then the next |
| Rework | one full check-and-review round each | A merge conflict with `main` (#172), a lint error, a wrong PR title (#176) and a claim without a source that Codex caught (#175) |

## The limit: shared heavy-work slots

The agent sandbox lets only a small number of heavy commands (`make`, `docker build`, `docker compose up`) run at once across all sandboxes; the others wait for a free slot. So only a few agents can run `make check` at the same time; more just wait. Codex reviews and CI run on GitHub and don't use a slot.

## Proposals

### 1. A docs-only push runs `make check-fast` (owner decision: rule change)

**Decided, 7 Dec 2026:** the owner chose "Docs-only pushes: quick check" (register, 7 Dec 2026). A docs-only push runs `make check-fast`; CI still runs the full check before any merge. Proposals 3 and 4 are still open for batches.

- **What:** a push that changes only Markdown runs `make check-fast` (the pre-push hook already does) instead of the full `make check`. CI still runs the full check before any merge, so nothing unchecked reaches `main`.
- **Gain:** about 8 minutes per docs push; about 30 minutes on 30 Nov 2026.
- **Risk:** a docs change can still fail a docs check (for example the evaluation-ID check in `make check-design`). CI catches it before the merge, but later. `check-fast` includes `check-design`, so most such failures are still caught before the push.
- **Update, 11 Dec 2026 (#251):** `make check-fast` now also runs the tests (the browser tests only when the website or `schemas/` changed), so a docs-only push is slower than the 8 minutes above. The lint, format and type checks are `make check-quick`.
- **Update, 14 Dec 2026 (#334):** `make check-fast` now also skips the backend and website unit tests when nothing they read changed, so a docs-only push runs only `make check-quick` (except `docs/evaluations/` and `docs/product/`, which the backend tests read) (`tools/changed_suites.py`; `FAST_ALL=1` runs everything). CI still runs the full check.
- **Changes:** the "One check command" rule in the house rules and `AGENTS.md` ("Checks"), so it is a convention change with a recorded reason.

### 2. Run independent tickets in parallel, at most two at a time (owner decision for unattended batches)

**Decided for unattended batches, 8 Dec 2026:** the owner chose "Allow two in parallel" ([0021](../decisions/0021-batches-two-in-parallel.md)). The rule below is now in `AGENTS.md`.

- **What:** one agent per ticket, each in its own git worktree (a second checkout of the repository on its own branch), so their files don't collide. At most two at once, because of the shared heavy-work slots.
- **Next use:** build step 2's PR B (#155, backend) and PR C (#156, website). The plan already says they run in parallel.
- **Cost:** agent time rises with the number of agents.
- **Rule:** fine in a session the owner directs (the build step 2 plan already runs PR B and PR C in parallel). In an unattended ticket batch it changed the rule "Build, one issue at a time" (decision [0015](../decisions/0015-unattended-ticket-batches.md)); [0021](../decisions/0021-batches-two-in-parallel.md) replaces that rule.

### 3. Split PR B's tasks by what they need (owner decision for unattended batches)

From the [build step 2 plan](../superpowers/plans/2026-11-29-build-step-2.md):

| Stream | Tasks | Needs |
|---|---|---|
| A | Task 6 (UK airports file), then Task 7 (departure lookup) | Wikidata (decided 30 Nov 2026) |
| B | Task 8 (budget parsing, test-first) | Nothing |
| C | Task 9's set-up: the monthly $20 check and one gateway per model | Nothing; the model call itself waits for the key wiring |
| Then | Task 9's model call, Task 10 (brief agent), Task 11 (supervisor) | Streams A to C |

Streams A to C can be built at the same time, then joined before Task 9's first model call. As for proposal 2, this is fine in a session the owner directs; in an unattended batch it still needs the owner's decision first (0021 covers only parallel tickets).

### 4. Use waiting time (owner decision for unattended batches)

While one PR waits for Codex or CI, start the next item's plan and failing tests. Never merge or push from that waiting state without the checks the merge rules need. In an unattended ticket batch this breaks the limit of two tickets in flight ([0021](../decisions/0021-batches-two-in-parallel.md)), so there it still needs the owner's decision first; elsewhere it needs none.

### 5. Group small docs changes in one PR (already allowed)

`AGENTS.md` ("Keeping agent cost down") already allows grouping small related documentation changes into one PR. On 30 Nov 2026, three docs PRs could have been one.

### 6. Avoid the rework seen on 30 Nov 2026 (no rule change)

- **Before opening a PR:** update the branch from `main`, so a conflict shows before review, not after.
- **PR titles:** the subject starts with a lowercase letter and has no full stop at the end (`.github/workflows/pr-title.yml`).
- **Every fact in a doc carries its source and date,** research notes included (rule 1, "No unsourced claims"), before Codex sees it.
- **Run `make check-quick` before committing,** not only before pushing, so lint errors show early (`make check-fast` now runs the tests too, #251).

## Suggested order

1. Proposal 1, if the owner agrees (it saves the most time for the least risk).
2. Proposal 2 is decided for unattended batches (0021). Proposal 3 for build step 2's PR B and PR C, in a session the owner directs. For unattended batches, proposals 3 and 4 wait for the owner's decision.
3. Proposals 5 and 6 from now on; they need no decision.
