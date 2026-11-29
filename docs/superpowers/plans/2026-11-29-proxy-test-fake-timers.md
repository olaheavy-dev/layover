# The proxy timeout test without real time (#133) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development or executing-plans, with superpowers:test-driven-development.

**Goal:** `frontend/src/lib/api/proxy.test.ts` ("answers 504 when the backend is too slow") no longer waits on a real 50 ms timer, so it can't fail under load.

**Architecture:** the same fix as #117 (`frontend/src/lib/api/timeout.ts`). `forward` in `proxy.ts` makes its own `AbortController` and `setTimeout` (with `unref()` when the timer has it) and aborts with `new DOMException("The operation timed out.", "TimeoutError")`, combined with `request.signal` by `AbortSignal.any`. Behaviour stays the same: the timer still covers reading the body, as `AbortSignal.timeout` does today. The test injects its own `fetch` (the `fetch` option `forward` already takes) that never answers but rejects with the signal's reason when aborted, and moves Vitest's fake clock. Template-owned (house-template-nextjs): fix here and carry upstream (owner, 29 Nov 2026: "Fix here + upstream issue (Recommended)").

**Issue:** #133 (`[74]`). Branch: `test/proxy-fake-timers`.

## Criteria to tests (`frontend/src/lib/api/proxy.test.ts`)

| Criterion | Test |
|---|---|
| A hung backend gets a 504 at the limit | "answers 504 when the backend is too slow" (rewritten on fake timers) |
| It is still waiting 1 ms before the limit | new: "is still waiting 1 ms before the time is up" |
| The caller's own abort still ends the call as a 502, not a 504 | new, if not already covered (check what `forward` returns today for a caller abort and keep that) |
| Every other proxy test is unchanged and passes | the rest of the file |
| No real waits in the timeout tests | review |

## Tasks

- [ ] Tests first. Expected failure: under fake timers, `AbortSignal.timeout` never fires, so both "1 ms before" (at its last step) and "at the limit" fail at once: the call is still unsettled after the clock reaches the limit. The tests check whether the call has settled, so nothing hangs.
- [ ] Change `proxy.ts` (comment says why it uses its own timer, as in `timeout.ts`). Run the file, then `make check`.
- [ ] Open an upstream issue "Upstream the proxy's own timer (#133) to house-template-nextjs" (`template-candidate`, `noticed`, Build 2) and add its backlog row; remove #133's row. Status and board as usual. Register: no new line (the template answer is recorded with #140's PR; refer to it).
- [ ] Pre-flight: search for `AbortSignal.timeout` and "real timer" mentions.
- [ ] Pre-push review, PR, `@codex review`, merge.
