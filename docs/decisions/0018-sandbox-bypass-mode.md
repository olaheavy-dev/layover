# 0018. Bypass mode allowed, and only `gh api` deletes ask

Status: Accepted (4 Dec 2026). Amends point 1 of [0015](0015-unattended-ticket-batches.md) (the `gh api` writes leave `ask`, except deletes); 0015's other points stand.

## Context

The owner's agent sandbox now starts every Claude Code session in Bypass permissions mode. That change is in the owner's private infrastructure repository. In Bypass mode, Claude Code runs every tool call without asking, except for deny rules, ask rules, hooks and a few built-in checks ([Permission modes](https://code.claude.com/docs/en/permission-modes)).

This repository's `.claude/settings.json` blocked that in two ways:

- It set `disableBypassPermissionsMode` to `disable`, so no session could use Bypass mode.
- It kept `gh api -X *` and `gh api --method *` on `ask`. An ask rule still prompts in Bypass mode, and an `allow` in another settings file never outranks it ([Permissions](https://code.claude.com/docs/en/permissions#settings-precedence)).

In Vestagraph's sandbox sessions of 1 to 3 Dec 2026, those prompts interrupted the owner many times during long multi-agent runs. The owner asked for prompt-free sessions in both sandboxes.

## Decision

1. `disableBypassPermissionsMode` is removed from `.claude/settings.json`.
2. The `gh api` ask rules are narrowed to the delete forms: `-X DELETE`, `-XDELETE`, `--method DELETE` and `--method=DELETE`, in capitals or lower case, at the start of the command or after a path. Other `gh api` writes (POST, PATCH, PUT) no longer ask.
3. Everything else stays: the deny rules, the other ask rules (`gh repo edit`, `make repo-settings`, `copier` and adding packages), the allow rules, and `.claude/hooks/guard-bash.py`. Hooks still run in Bypass mode.

These are the owner's choices of 4 Dec 2026, made in prompt windows: "Turn Bypass on in sandboxes", "Shared file + trim project asks (Recommended)", "Allow all 'gh api graphql'" and "Bypass from the start". The owner's reason, in their own words (3 Dec 2026): "I override the founder list for this session I want a prompt free interaction from now please".

## What still guards the work

Enforced:

- **The hook** refuses pushes to `main`, force pushes, `--all`, `--mirror` and configuration overrides. It asks before commands that discard local work.
- **The deny rules** stop the agent from reading `.env` files, secrets and keys.
- **The `main` ruleset** requires a pull request, passing checks and resolved review threads, and lets nobody bypass it.
- **In the sandbox:**
  - the token has no Administration or Workflows permission, so it cannot change settings or workflows. It covers the owner's three project repositories, not this one only, so an agent in another project's sandbox can also write here (issues, pull requests, branches other than `main`). 0015 point 4 said "this repository only"; that was wrong. The owner accepted this on 4 Dec 2026 ("Accept it, document it", over one token per sandbox);
  - the network goes through an allow-list proxy;
  - the sandbox's own managed settings deny further commands, including `gh api` deletes and `gh secret`.

## Consequences

- **The owner's machine:** `gh api` POST, PATCH and PUT no longer ask there either. In auto mode, Claude Code's automatic check still looks at each one. Bypass mode becomes possible there too, but it stays off unless the owner starts a session in it.
- **GraphQL deletes:** a GraphQL change that deletes something (for example, a branch) was already allowed by 0015 point 4. In Bypass mode it now runs without any check, and only the token's scope and the ruleset guard against it.
- **The house template still has the old rules** (`disableBypassPermissionsMode` and the broad `gh api` asks). A later template update may bring them back. Carry this change upstream, or keep it as a local difference when updating.
- **Reversible:** putting the two rules back and setting `disableBypassPermissionsMode` again restores the prompts.

## Alternatives considered

- **Keep Bypass off and add allow rules** (the agent's recommendation). Most prompts would go, and the automatic check would still look at anything unusual. Not chosen.
- **Make the sandbox ignore this repository's rules** (`allowManagedPermissionRulesOnly`). This is a single place to manage, but the sandbox would lose this repository's deny rules. Not chosen.
