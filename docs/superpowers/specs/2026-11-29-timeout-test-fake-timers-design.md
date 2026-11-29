# The timeout test without real time (#117) — design

Issue: [#117](https://github.com/olaheavy-dev/layover/issues/117) (`[70]`). A small change. Planned on 29 Nov 2026 as the first issue of the ticket batch #117, #97 and #111 ([0015](../../decisions/0015-unattended-ticket-batches.md)).

## Intent

`frontend/src/lib/api/timeout.test.ts` waits on a real 50 ms timer. On a busy machine the test once ran past Vitest's 5-second limit (23 Nov 2026, during `make check`). A test that depends on real time can fail CI at random. The goal: no test in the file waits on real time, so load can't make it fail.

## Why the test uses a real timer today

`fetchWithTimeout` uses `AbortSignal.timeout(ms)`. Node runs that timer itself, so Vitest's fake timers (`vi.useFakeTimers`, [docs](https://vitest.dev/guide/mocking/timers)) can't move it forward.

## Approaches

- **A. Own timer, fake timers in the test.** `fetchWithTimeout` makes its own `AbortController` and calls `setTimeout` to abort it after `ms`. The test moves a fake clock by hand. Nothing depends on load. Costs a small change to product code. **Chosen.**
- **B. A longer, explicit test limit.** No product change, but a busy enough machine can still fail it.

Owner's choice, 29 Nov 2026: "Fake timers (Recommended)", in a prompt window; no further reason was given.

## Design

- `fetchWithTimeout(inner, ms)` keeps its signature and its behaviour:
  - the call is cancelled, and rejects, `ms` after it starts;
  - the abort reason is a `DOMException` named `TimeoutError`, as `AbortSignal.timeout` gives today;
  - the caller's own signal still cancels the call (`AbortSignal.any`, as now);
  - the timer covers the whole call, including reading the body, as now (the timer is not cleared when the headers arrive);
  - the timer doesn't keep a Node process alive (call `unref()` where the timer has it), as `AbortSignal.timeout` doesn't.
- `SERVER_API_TIMEOUT_MS` stays 10 000 (register, 22 Nov 2026).
- The test file uses `vi.useFakeTimers()` and `vi.advanceTimersByTime` (or the async form), and no real wait.

## Goals, non-goals

- Goal: the file has no real waits; the tests prove the edge (still pending at `ms - 1`, rejected at `ms`).
- Non-goal: changing the 10-second limit or any other test.
- Anti-goal: a test that passes while the product timeout is broken.

## Left to the builder

The exact fake-timer calls and whether to use `vi.advanceTimersByTimeAsync`.
