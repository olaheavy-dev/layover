# Ignore the pnpm store (#140) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `git add .` can never commit pnpm's package store at `.pnpm-store/`.

**Architecture:** one line in the root `.gitignore`, under "Tool caches and build output". The file belongs to house-template-base, so the fix is also carried upstream (owner, 29 Nov 2026: "Fix here + upstream issue (Recommended)").

**Issue:** #140 (`[78]`). Branch: `chore/ignore-pnpm-store`. Second batch, decision 0015.

## Criteria to tests

| Criterion | Proof |
|---|---|
| A file under `.pnpm-store/` is ignored | `git check-ignore -q .pnpm-store/any/file` exits 0 (run in the PR's "How it was tested") |
| Nothing else changes in what is ignored | `git status --porcelain` shows no new or lost files apart from `.pnpm-store/` disappearing |
| The upstream fix is tracked | a new `template-candidate` issue "Upstream the `.pnpm-store/` ignore to house-template-base", in the backlog |

No unit test: `.gitignore` is data for git, and `git check-ignore` is the check. Rule 7: CI can't see the sandbox's store, so the check stays the manual command above (say so in the PR).

## Tasks

- [ ] Add `.pnpm-store/` with a one-line comment (pnpm's package store, which the agent sandbox puts in the repository root).
- [ ] Run the two checks above; `make check`.
- [ ] Open the upstream issue (labels `template-candidate`, `noticed`; milestone Build 2) and add its row to `docs/planning/backlog.md` with the next order number; remove the #140 row.
- [ ] Register line in `docs/decisions/README.md`: template-owned fixes in this batch are made here and carried upstream; owner chose "Fix here + upstream issue (Recommended)" in a prompt window; no further reason was given.
- [ ] `docs/planning/status.md`: note the PR under the second batch. Board: In progress → In review → Done.
- [ ] Pre-flight: search for `pnpm-store` and fix stale mentions (for example, the status file's sandbox list).
- [ ] Pre-push review (fresh context, Opus), PR from the template, `@codex review`, merge under "When merging".
