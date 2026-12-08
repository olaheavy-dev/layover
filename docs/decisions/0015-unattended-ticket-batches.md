# 0015. Unattended ticket batches: the agent pushes and merges without prompting

Status: Accepted (29 Nov 2026).

Superseded in part by [0021](0021-batches-two-in-parallel.md) on 8 Dec 2026: two tickets may be built at once.

## Context

The owner runs Claude Code unattended in an agent sandbox and steers it from the Claude app. The sandbox's set-up is in the owner's private infrastructure repository; this public repository names no server, address or host ([0014](0014-hosting-and-database.md)).

The owner wants to plan a few tickets with the agent, answer its questions once, and then have it build, review and merge each ticket without prompting. In the first test (#127, PR #128), `.claude/settings.json` stopped the agent at every push and merge: `git push` and `gh pr merge` were `ask` rules, and Claude Code applies `ask` rules before `allow` rules, so the sandbox could not override them.

## Decision

1. `Bash(git push *)` and `Bash(gh pr merge *)` move from `ask` to `allow` in `.claude/settings.json`, for every agent and machine. The other `ask` rules stay: `gh api` writes, `gh repo edit`, `make repo-settings`, `copier`, and adding packages. Owner's choice, 29 Nov 2026: "A: Allow push + merge (Recommended)".
2. `AGENTS.md` gains "Ticket batches (agent sandbox)": plan every listed issue first with all questions asked at once, then build one issue at a time through the normal steps, and stop for everything the existing rules stop for plus the owner-only merge list, a disputed finding, a plan that proves wrong, or a site the sandbox proxy refuses.
3. The review loop's GitHub writes are allowed too, so a batch doesn't stop at each PR: `gh pr create`, `gh pr comment` (for `@codex review`), `gh pr edit`, `gh issue create`, `gh issue comment`, `gh issue edit`, `gh project item-add` and `gh project item-edit`. Owner's choice, 29 Nov 2026: "Allow all eight (Recommended)", after noticing that `gh pr comment` prompted during the first test.
4. `gh api graphql *` is allowed, so the agent can reply to and resolve review threads (needed by "When merging" point 2). Owner's choice, 29 Nov 2026: "Allow gh api graphql" (over a narrow helper script allowed by name, and over keeping it on `ask`). This rule allows any GraphQL write with the token in use: in the sandbox that token works on this repository only and cannot change settings; on the owner's machine it is the owner's own token.
5. Two merge rules are written rules only, and the owner accepts that. With merging allowed, nothing technical stops an agent from merging before Codex has reviewed the latest commit, or from merging a PR on the owner-only list: the `main` ruleset requires no approving or code-owner review, and the agent works with the owner's own GitHub account, so any GitHub-side approval it could give itself. Asked whether to add a guard in the sandbox that refuses such merges, the owner chose "Note in 0015 only" (29 Nov 2026, over the sandbox guard and over keeping merge on `ask`). `AGENTS.md` tells agents to check both rules before every merge and never to use `gh pr merge --auto`.

## What still guards a push and a merge

Enforced:

- `.claude/hooks/guard-bash.py` (unchanged; identical to the house template at v0.7.0, whose tests are in that repository's `tests/test_hooks.py`) runs before the permission rules and refuses pushes to `main`, force pushes, `--all`, `--mirror` and configuration overrides.
- The `main` ruleset requires a pull request, passing checks and resolved review threads, and lets nobody bypass it. It requires no review.
- In the sandbox, the agent's GitHub token works on this repository only and cannot change workflow files or repository settings, and its network goes through an allow-list proxy.

Written rules only: Codex on the latest commit before a merge, and the owner-only list (point 5).

## Consequences

- The owner's own machine no longer asks before a push or a merge either; the hook and the ruleset still apply there. From a Layover session on the owner's machine, `gh pr merge` also runs unprompted against other repositories (`-R`), with the owner's rights.
- An agent can now merge any PR that meets the enforced checks without the owner seeing it first. The owner sees the one-line summaries, the board and the PRs.
- Reversible: moving the two rules back to `ask` restores the prompts.

## Alternatives considered

- **B: keep the prompts only on the owner's machine:** remove the two rules from the shared settings and keep them in the owner's untracked `settings.local.json`. The sandbox flows and the owner's machine still asks, but the rule lives outside the repository.
- **C: allow push, keep merge on `ask`:** the agent works unattended up to a reviewed, green PR, and the owner taps merge for each one.
- **A merge guard in the sandbox** that refuses `--auto`, PRs touching owner-only paths, and merges without a Codex review of the head commit. Not chosen (point 5).

## Sources

- Claude Code permissions: rule order (`deny`, then `ask`, then `allow`) and hooks running before permission rules, https://code.claude.com/docs/en/permissions and https://code.claude.com/docs/en/hooks
- Issue #130 (this change), issue #127 and PR #128 (the first test)
- `.github/rulesets/main.json` (the `main` ruleset)
