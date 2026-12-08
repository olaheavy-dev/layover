# PR E3: one trace from the chat to the database: design

Issue #221, split from #158 (owner, 7 Dec 2026: "Three PRs (Recommended)"). Task 21 of the [build step 2 plan](../plans/2026-11-29-build-step-2.md). The owner approved this short design on 8 Dec 2026: "Approve, write the plan (Recommended)".

## Intent

When a developer runs Layover under Aspire, one chat message should show as one trace in the dashboard: the website's request, the backend's route, what the agents did, each model call, and every database query. That is how a developer sees where a chat turn spends its time. Traces stay on the machine until LangSmith has been checked (decision [0016](../../decisions/0016-langsmith-check-at-first-use.md)).

## What exists today (checked 8 Dec 2026)

- The website passes the W3C `traceparent` header to the backend only (`frontend/src/lib/telemetry.ts`, step 1, with its unit test).
- With FastAPI's auto-configure on (Aspire sets `FASTAPI_OTEL_AUTO_CONFIGURE=true` and the OTLP endpoint), FastAPI installs the process-wide tracer provider with one OTLP exporter. The database instrumentation (`app/tracing.py`) and the agent framework's instrumentation (turned on in `app/llm/maf/tracing.configure`, sensitive data off) both use that provider.
- A throwaway check, not committed, used a process-wide in-memory tracer and sent one scripted chat message ("How do I get around Lisbon?"). It gave one trace of 51 spans: the request, the workflow and agent spans, the gateway's `llm.call` and MAF's `chat`, and the database queries.
- The LangSmith export is in the code (`app/llm/maf/tracing.py`), and the app already refuses to start with `LANGSMITH_TRACING=true` (`Settings.no_langsmith_uploads`, tested by `test_langsmith_tracing_is_refused` in `backend/tests/test_layover_settings.py`; `.env.example` says so). The agent first told the owner that nothing stopped it. That was wrong, and was corrected before this document.

## Owner decisions (8 Dec 2026, prompt window)

- Agent steps in the local trace: "Show agent steps too (Recommended)". The check above found they are already there, so this PR pins them with a test.
- LangSmith: "Refuse until checked (Recommended)". This is already how the app behaves (see above), so this PR adds nothing for it beyond naming the existing test in the PR.

## Approaches

- **Chosen: tests that pin today's trace.** The trace already works, and the LangSmith refusal already exists, so tests are the least change that proves both.
- *A new constant-based LangSmith guard:* dropped. The existing settings check already refuses the setting, and a second guard would only duplicate it.
- *Delete the LangSmith export code until the check:* rejected. It is tested code the owner chose to keep (decision 0013).

## Design

1. **One trace test** (in-memory exporter on a process-wide provider, scripted mode, a real database). One `POST /v1/chat` gives spans that all share one trace ID, including:
   - the route span, which joins a `traceparent` the test sends (the website's part of the trace);
   - MAF's `invoke_agent` and `chat` spans (scope `agent_framework`);
   - the gateway's `llm.call`;
   - at least one PostgreSQL query span.

   No span attribute holds the traveller's message text.
2. **`test_no_exporter_but_local_otlp`** (`app_env=local`, Aspire's environment variables, the gateway configured):
   - FastAPI's set-up, run on a tracer provider of the test's own, adds one span processor, and its exporter is OTLP sending to the given local endpoint;
   - the gateway's `Tracing` has no processor;
   - MAF's sensitive-data setting is off;
   - the gateway's configuration and the app's start-up add no span processor to the process-wide provider and do not replace it.

   Known limit: because the test passes its own provider, FastAPI takes its "explicit provider" branch. The branch Aspire uses (no provider passed, so FastAPI installs or extends the process-wide one) is not run, because it would leave a live exporter on the process-wide provider for every later test, and OpenTelemetry cannot remove one. The last check shows that nothing else on that provider adds an exporter; it does not show what FastAPI itself adds there under Aspire.
3. **LangSmith:** no change. The existing refusal and its test cover the owner's answer.
4. **Docs:**
   - register lines for the two answers;
   - `status.md` and `backlog.md`;
   - the build step 2 plan's Task 21 points to this design.

## Non-goals

- A live run under Aspire. This sandbox may not run the Aspire app host. The owner can check it by hand, and the in-process test proves the backend's part.
- Production tracing (step 7), or any change to MAF's sensitive-data rule.

## Left to the builder

- The test file names.
- How the trace test reaches the process-wide provider. OpenTelemetry sets it once per process, so use a fixture that sets it once, or the provider FastAPI is given if that proves equivalent; say which in the test.
