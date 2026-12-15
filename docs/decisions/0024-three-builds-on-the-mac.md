# 0024. Batches on the owner's Mac may build three tickets at once

Status: Accepted (14 Dec 2026). Supersedes in part [0021](0021-batches-two-in-parallel.md): practical rule 1 (at most two builds at once) when a batch runs on the owner's Mac, and practical rule 2 (a ticket that touches the same files waits) for shared test and handover lists. The rest of 0021 stands.

## Context

[0021](0021-batches-two-in-parallel.md) lets an unattended batch build two tickets at once. Its practical rule 1 limits builds to two "because of the two shared heavy-work slots" of the agent sandbox. Its rule 2 makes a ticket wait while the other ticket in flight touches the same files.

Batch H ran on the owner's Mac, not the agent sandbox (register, 14 Dec 2026: "Here, on this Mac (Recommended)"; [batch H plan](../superpowers/plans/2026-12-14-batch-h.md)). The Mac has no shared heavy-work slots. Heavy checks there run one at a time behind one lock file (`lockf`), because the end-to-end tests use fixed ports.

During batch H, two tickets waited only because both changed one list of sample tests, not the same code (G2a with #304, then P6a with G2a).

## Decision

1. When a batch runs on the owner's Mac, up to **three** tickets may build at once. In the agent sandbox, the limit stays two (0021 rule 1).
2. A shared test list or handover list is not a reason for a ticket to wait; only real code overlap is. 0021's rule 4 already covered the handover files (`status.md`, `backlog.md`, the register); this widens it to shared lists of tests. A conflict in them is resolved when `main` is merged in.

What stays the same: heavy checks (`make check`, `make check-fast`, the end-to-end tests, Docker builds) run one at a time; merges happen one at a time under the merge rules; everything else in 0021 and 0015.

Owner's answers, in prompt windows on 14 Dec 2026:

- "Three on the Mac (Recommended)". The question was: "On this Mac, should batches build more than two tickets at once? Checks and merges still run one at a time (fixed test ports, GitHub's up-to-date rule)." The option said: "Three builders at once when the batch runs on this Mac; still two on the VPS. Builds overlap; checks queue on the lock. Worst case: a builder waits ~10–15 min per queued check. Recorded as an amendment to decision 0021." No further reason was given.
- "Yes, and for similar cases (Recommended)", to: "P6a (Explore data) can start now, but it shares the sample-tests file with G2a (in visual review). Start P6a now as the third builder and resolve that small conflict later, as you allowed for G2a?" The option said: "Start P6a now. Also, from now on, a shared test or handover list is not a reason to wait — only real code overlap is. Saves waiting time each time; costs a few minutes per merge resolving lists." No further reason was given.

## Consequences

- Batches on the Mac finish sooner when three tickets are independent.
- Agent cost rises with a third agent running at once.
- A builder may wait for the lock; the option text put the worst case at about 10 to 15 minutes per queued check.
- More merges need a small conflict fix in a shared list.
- Reversible: a new record restores two builds or the wait.

## Alternatives considered

- **Keep two everywhere:** the other option in the prompt window; slower on the Mac.
- **"Yes, just P6a":** start P6a only and ask again next time; offered and not chosen.

## Sources

- The owner's answers in prompt windows, 14 Dec 2026 (register, 14 Dec 2026).
- [0021](0021-batches-two-in-parallel.md), practical rules 1, 2 and 4.
- [Batch H plan](../superpowers/plans/2026-12-14-batch-h.md).
