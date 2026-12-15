# 0021. Unattended ticket batches may build two tickets at once

Status: Accepted (8 Dec 2026), amended 14 Dec 2026 (up to three builds when a batch runs on the owner's Mac; see "Amendment"). Supersedes in part [0015](0015-unattended-ticket-batches.md): its rule to build one issue at a time. The rest of 0015 stands.

## Context

[0015](0015-unattended-ticket-batches.md) lets the agent sandbox plan a list of issues with the owner, then build, review and merge them without prompting. It builds one issue at a time. `AGENTS.md` says so in "Ticket batches".

[Speed proposal 2](../planning/speed-proposals.md) asks to build two independent tickets at once, each in its own git worktree (a second checkout of the repository, on its own branch). On 30 Nov 2026 the owner already allowed this for one batch (PR B and PR C, register line of that date). A rule change for every unattended batch needs its own decision.

The sandbox shares two heavy-work slots across all sandboxes. `make` and Docker commands wait for a free slot.

## Decision

Unattended ticket batches may build two tickets at once. Each ticket has its own subagent, its own git worktree and its own branch.

What stays the same:

- Every listed issue is planned first, with the owner present.
- Each ticket follows "How work flows" in `AGENTS.md`: test first, `make check`, pre-push review, a PR with `@codex review`, fixes.
- Merges happen one at a time. Before each merge, the agent checks every merge rule by hand.
- The agent never uses `gh pr merge --auto`.
- An owner-only PR, or a finding the agent disputes, still stops for the owner.

Practical rules (the agent's rules, to carry out the owner's choice; the owner can change them):

1. At most two builds at once, because of the two shared heavy-work slots.
2. A ticket that touches the same files as the other ticket in flight waits until that one has merged.
3. Heavy checks (`make check`, the end-to-end tests, Docker builds) run one at a time. While one ticket runs `make check`, the other waits, because two at once have caused memory kills (exit 137, `status.md`).
4. The shared handover files (`status.md`, `backlog.md` and the register) don't count for the "same files" wait. A conflict in them is resolved when `main` is merged in.
5. After one ticket merges, the other merges `main` into its branch and reruns `make check` before its own merge. It requests a fresh Codex review if the merge changes its branch.

Owner's answer, in a prompt window on 8 Dec 2026: "Allow two in parallel". The option said: "Unattended batches may run two tickets at once, each in its own worktree; merges stay one at a time under the merge rules. Faster batches, but more agent cost, and a new decision record replaces 0015's rule." The agent recommended "Keep one at a time (Recommended)". The owner gave no further reason.

Scope: this adopts speed proposal 2 for batches. Proposal 3 (split a PR's tasks into streams) and proposal 4 (use waiting time) stay open for batches, because the option described only parallel tickets.

## Amendment, 14 Dec 2026: three builds on the owner's Mac

Batch H ran on the owner's Mac, not the agent sandbox ([batch H](../superpowers/plans/2026-12-14-batch-h.md), register line of 14 Dec 2026). The Mac has no shared heavy-work slots, so the reason for practical rule 1 does not apply there in the same way.

- When a batch runs on the owner's Mac, up to **three** tickets may build at once. In the agent sandbox, the limit stays two.
- Heavy checks still run one at a time, behind one lock (`lockf` on a shared lock file), because the end-to-end tests use fixed ports.
- Merges still happen one at a time, under the merge rules.
- A shared test list or handover list is not a reason for a ticket to wait; only real code overlap is (owner, 14 Dec 2026, register). Rule 2 now applies to code files only; rule 4 already covered the handover files.

Owner's answer, in a prompt window on 14 Dec 2026: "Three on the Mac (Recommended)". The question was: "On this Mac, should batches build more than two tickets at once? Checks and merges still run one at a time (fixed test ports, GitHub's up-to-date rule)." The option said: "Three builders at once when the batch runs on this Mac; still two on the VPS. Builds overlap; checks queue on the lock. Worst case: a builder waits ~10–15 min per queued check. Recorded as an amendment to decision 0021." The owner gave no further reason.

## Consequences

- Batches finish faster when two tickets are independent.
- Agent cost rises, because two agents run at once.
- A second ticket may wait on the first, or redo its checks after a merge.
- Reversible: restore "one issue at a time" in `AGENTS.md` with a new record.

## Alternatives considered

- **Keep one at a time (recommended by the agent):** the cheapest, with no merge-order problems, but slower.
- **Also allow proposals 3 and 4:** not offered in the prompt window, so not decided.

## Sources

- The owner's answer in a prompt window, 8 Dec 2026 (#233).
- [Speed proposals](../planning/speed-proposals.md), proposal 2.
- The register line of 30 Nov 2026 for PR B and PR C.
- The owner's answers in prompt windows on 14 Dec 2026 ("Three on the Mac (Recommended)" and "Yes, and for similar cases (Recommended)"; register).
