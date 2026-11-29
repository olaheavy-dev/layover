# 0016. The LangSmith check happens before Layover first sends anything to LangSmith

Status: Accepted (29 Nov 2026). Changes the timing in point 5 of [0013](0013-microsoft-agent-framework.md); the rest of that point stands.

## Context

[0013](0013-microsoft-agent-framework.md) point 5 sends MAF's OpenTelemetry traces to Aspire's dashboard locally and also to LangSmith (owner: "Keep LangSmith as well"). It keeps MAF's sensitive-data setting off, and says LangSmith's region, retention and terms are "checked and approved before step 2's first model call".

Build step 2's plan ([design](../superpowers/specs/2026-11-29-build-step-2-design.md), [plan](../superpowers/plans/2026-11-29-build-step-2.md)) keeps the LangSmith export off for the whole step: traces go only to Aspire on the owner's own machine, and sensitive data stays off. Codex's review of the plan (#159) pointed out that this contradicts 0013's timing. The agent sandbox also can't open LangSmith's pages, so the check can't be done from there today.

## Decision

The check of LangSmith's region (US or EU), retention and terms happens before Layover first sends any trace to LangSmith, and before MAF's sensitive-data setting is turned on, whichever comes first, not before step 2's first model call. Until then, traces go to Aspire only. Owner chose "Move the check to first use (Recommended)" in a prompt window on 29 Nov 2026; no further reason was given.

## Consequences

- Build step 2's model calls don't wait for the LangSmith check; they wait only for the owner's acceptance of Anthropic's terms (register, 29 Nov 2026).
- The first plan that turns on the LangSmith export (step 3's, or later) asks the owner about region, retention and terms first, with the official pages read.
- A test in step 2 checks that no trace exporter other than the local OTLP endpoint is configured.

## Alternatives considered

- **Keep the gate as written:** settle LangSmith before step 2's first model call. Safe, but the check would cover a service step 2 doesn't use, and step 2's model calls would wait for pages the sandbox can't open.

## Sources

- Owner's answer in a prompt window, 29 Nov 2026 (PR #159).
- Codex review of PR #159.
