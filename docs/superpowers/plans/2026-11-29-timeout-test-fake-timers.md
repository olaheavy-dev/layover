# The timeout test without real time (#117) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `frontend/src/lib/api/timeout.test.ts` no longer waits on real time, so it can't time out under load.

**Architecture:** `fetchWithTimeout` makes its own `AbortController` and `setTimeout`, so Vitest's fake timers control it. Its behaviour stays the same.

**Tech Stack:** TypeScript, Vitest 5.1 fake timers.

**Spec:** `docs/superpowers/specs/2026-11-29-timeout-test-fake-timers-design.md`. Issue: #117 (`[70]`). Branch: `test/timeout-fake-timers`.

## Global Constraints

- One branch, one PR that closes #117. No new dependency. No agent attribution. Conventional Commit title (`test:` or `fix:`).
- Assertions are never weakened. `SERVER_API_TIMEOUT_MS` stays 10 000.
- `make check` passes before every push.

## Criteria to tests

| Criterion | Test (`frontend/src/lib/api/timeout.test.ts`) |
|---|---|
| The limit is 10 seconds | "waits 10 seconds, the owner's choice of 22 Nov 2026" (kept) |
| A hung call is still pending 1 ms before the limit | new: "is still waiting 1 ms before the time is up" |
| A hung call rejects with a `TimeoutError` at the limit | "rejects a call that never answers once the time is up" (rewritten on fake timers) |
| A quick answer passes | "passes an answer that arrives in time" (kept) |
| The caller's own abort still cancels the call | new: "still stops when the caller cancels" |
| No real waits in the file | review: no real timer; the tests run under fake timers |

## Tasks

### Task 1: Tests first

- [ ] Rewrite the file with `beforeEach(() => vi.useFakeTimers())` and `afterEach(() => vi.useRealTimers())`.
- [ ] Hung call: advance by `ms - 1`, then check it hasn't settled (for example, race against a resolved marker); advance by 1, then expect it to reject with a `DOMException` named `TimeoutError`.
- [ ] Caller abort: pass a `Request` with a controller's signal, abort it, and expect the call to reject.
- [ ] Run `pnpm --dir frontend exec vitest run src/lib/api/timeout.test.ts`. Expected failure first: the "1 ms before" or "at the limit" test fails or hangs, because `AbortSignal.timeout` ignores the fake clock.

### Task 2: Own timer

- [ ] In `frontend/src/lib/api/timeout.ts`: make an `AbortController`; `setTimeout(() => controller.abort(new DOMException("The operation timed out.", "TimeoutError")), ms)`; call `unref()` on the timer when it has one; combine with `AbortSignal.any([request.signal, controller.signal])`. Update the comment (why it uses its own timer).
- [ ] Run the file again: all pass. Then `make check`.

### Task 3: Records and PR

- [ ] `docs/decisions/README.md` register: one line, the owner's answer "Fake timers (Recommended)", 29 Nov 2026, no further reason given.
- [ ] `docs/planning/backlog.md`: remove the #117 row. `docs/planning/status.md`: note the PR.
- [ ] Pre-flight: search for `AbortSignal.timeout` and "real 50 ms timer" elsewhere and fix stale mentions.
- [ ] Pre-push review (fresh context, Opus), then the PR with the template, then `@codex review`.
