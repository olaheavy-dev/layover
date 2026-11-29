# End-to-end runs never reuse another run's server (#97) — design

Issue: [#97](https://github.com/olaheavy-dev/layover/issues/97) (`[60]`). A small change. Planned on 29 Nov 2026 as the second issue of the ticket batch #117, #97 and #111 ([0015](../../decisions/0015-unattended-ticket-batches.md)).

## Intent

`frontend/playwright.config.ts` sets `reuseExistingServer: !CI` for both web servers (the backend on port 8100, the website on port 3100). Outside CI, if anything already listens on one of those ports, Playwright tests against it instead of starting this branch's servers ([Playwright: web server](https://playwright.dev/docs/test-webserver)). In PR E's final review (#55), 38 end-to-end failures came from another worktree's servers. `make e2e-frontend` builds first, so reuse there can test a stale build too. The goal: a local run tests this branch's code, or fails with a clear message.

## Approaches

- **A. Off unless asked.** Never reuse by default, in `make check` and in `make e2e-frontend`. A busy port fails with Playwright's "already used" error. Setting `PW_REUSE_SERVER=1` turns reuse back on, outside CI only, for someone who runs their own servers on purpose. Each run starts its own servers (about 10 to 20 seconds). **Chosen.**
- **B. Off in `make check` only**, as the issue suggests. `make e2e-frontend` can still test a stale build.
- **C. Check the server's identity** (a header that names the worktree). The most convenient, but more code to maintain.

Owner's choice, 29 Nov 2026: "Off unless asked (Recommended)", in a prompt window; no further reason was given.

## Design

- In `playwright.config.ts`: `const REUSE = !CI && process.env.PW_REUSE_SERVER === "1";` and `reuseExistingServer: REUSE` on both servers, with a comment that says why (this issue) and how to opt in. CI never reuses, even with the variable set.
- Only the exact value `1` turns reuse on; any other value, or none, leaves it off.
- Document the variable where the end-to-end tests are described (`.claude/rules/nextjs.md`, and the `e2e-frontend` help line in `mk/nextjs.mk` if it fits in one line).
- Both files are owned by the Next.js template layer (`.github/template-owned/nextjs.txt`). The PR gets the `template-candidate` label, and the backlog gets a line to carry the change upstream, as #129 did for the ping test.
- A register line in `docs/decisions/README.md` records the owner's choice.

## Goals, non-goals

- Goal: by default, a local run never tests another run's servers.
- Non-goal: changing ports, the build, or CI.
- Anti-goal: a run that silently passes against the wrong build.

## Left to the builder

How the test reads the config (see the plan) and the exact comment wording.
