# Build step 2, PR E1: join the website to the agents, and fix #178

Part of build step 2's PR E (#158), which the owner split into three PRs on 7 Dec 2026 ("Three PRs (Recommended)"):

- **E1 (this design):** join the website to the agents, and fix #178.
- **E2:** the single-agent baseline, the evaluation runner and cases (with #213), and the first report.
- **E3:** the full trace.

E1 is Task 18 of the [build step 2 plan](../plans/2026-11-29-build-step-2.md), plus #178.

## Why

Today the chat routes stream **sample replies** unless a developer opts in to paid model calls (`CHAT_REPLIES=agents`). The website's end-to-end tests run on those samples, so the website has never been tested against the real agent workflow: the supervisor, the brief agent, the checked web search, and the saved trip. E1 makes the real workflow the only path, keeps the tests free, and fixes the one known way a retry makes a second trip (#178).

## Goals

- The chat routes always run the real agent workflow. The sample stream is removed from them.
- The website's end-to-end journeys run against that workflow, with no paid model call and no Tavily call.
- A "Try again" after a lost connection never creates a second trip (#178).

## Non-goals

- The baseline, the evaluations and the trace (E2 and E3).
- #203 (widget error states show a "Try again" that does nothing). It stays a separate issue.
- New traveller-facing copy. If a journey needs a new line, it goes to the owner's copy review.

## Anti-goals

- Any path where the scripted model can run in production.
- A website test that passes only because the sample stream answered.
- A retry fix that lets someone who doesn't own a trip reach it.

## Approaches considered

**What the agents answer with in the website's tests.** Owner, 7 Dec 2026: "Scripted model (Recommended)".
- **Chosen: a scripted model.** A fake model client answers from a script keyed by the traveller's message. It runs through the real agent framework and the gateway's real middleware (redaction and budget), so only the call to Anthropic is replaced. It costs nothing, and a prompt change doesn't break it. The real model's behaviour is covered by the backend's recorded tests and by E2's evaluations.
- *Recorded model answers:* these test the prompts end to end, but every prompt change means re-recording the website journeys, for a small cost each time.
- *Keep the samples in the website tests:* rejected, because the website would never meet the real workflow.

**#178.** Owner, 7 Dec 2026: "Backend recognises the retry (Recommended)".
- **Chosen: the backend recognises a retried first message.** It works even when the website never saw the trip's ID, and for any client.
- *Website-only fix:* this misses the case where the connection drops before `trip_created` reaches the website.

## Design

### Where replies come from

`Settings.chat_replies` becomes `Literal["agents", "scripted"] | None`.
- When it is unset: `agents` in production and `scripted` everywhere else. This keeps today's rule that paid calls are opt-in (*agent's call*).
- Production refuses `scripted` at start-up. The settings check names it, as it names `samples` today.
- `samples` goes away.

The website gallery's sample endpoints and the `schemas/samples/` files stay. Only the chat routes stop streaming samples.

### The scripted model

- **Where it lives:** in `backend/src/app/llm/maf/`, because only that package may import the agent framework. It's built from the harness the backend tests already use (`backend/tests/harness/maf.py`, `ScriptedBase`). The tests then import it from `app`, so there's one copy.
- **How it gets into the workflow:** `AgentModels` builds the gateway's clients with it when `chat_replies == "scripted"`. The budget and redaction middleware stay in the chain, and the gateway's chain check still passes.
- **The script:** a data file, `backend/src/app/llm/maf/scripted_replies.json`.
  - It maps exact traveller messages, and which agent is asking (classifier, brief extractor), to the structured answer that agent returns.
  - The journeys' messages are listed there: a new trip, the airport "which one?", the budget, the summary and confirm, a declined message, a web question.
  - A message with no script entry gets a fixed "not scripted" answer that ends the run with `RUN_ERROR`, so a missing entry fails loudly in tests.
- **The web search:** with `scripted`, the team always gets a search, even with no Tavily key (the end-to-end backend has none) (*agent's call*). With `scripted`, the checked web search uses a fixed results fixture for the built query (the Tavily recording, `lisbon-public-transport.json`). No Tavily call is made, and the label and retrieval date work as for a real search.
- **Spend records** (*agent's call*): scripted calls report zero usage, so the gateway records them at $0 under the model name `scripted`. A long local session can never use up the monthly $20 limit, and E2's cost report leaves them out by that name.
- **Logging:** "scripted" is logged at start-up, so a developer never mistakes it for real replies.

### Website end-to-end journeys

- **Journeys show what the real workflow shows** (*agent's call*). Assertions that only the samples could satisfy are rewritten to the real flow's messages and fixed copy: for example the heading "Warm break, May" (no real run sets a trip name) and "From Manchester (MAN)" for a message that names no airport. The script never invents a value the traveller didn't type. A line the journeys need that isn't already approved copy goes to the owner's copy review in the PR.
- **One web-question journey** checks that results show with the Web search label ("From a web search, not checked by Layover") and the retrieval date.

- The journeys that used `sample: declined` and `sample: departure-choices` send real traveller messages that the script covers.
- Every journey in `frontend/e2e/` that chats now runs on the scripted workflow.
- The Review Focus journeys named in the build step 2 plan pass on the joined app.

### #178: a retried first message

- `POST /v1/chat` takes the message's `client_message_id`, as the website already sends. Before it creates a trip, it looks for a trip whose **first** traveller message has:
  - the same `client_message_id`;
  - the same text;
  - a creation time in the last **15 minutes** (*agent's call*, register line).
- **A retry that arrives while the first run is still going** (*agent's call*): the trip is created only once the classifier has answered (`run_chat`), so a quick retry could miss it. A first-message run therefore holds a Postgres advisory lock on a hash of its `client_message_id` for the whole run. A retry with the same ID waits for that lock, for at most 10 seconds, then looks for the trip. If the wait times out, the retry gets the existing busy answer (the run lease's 409 and its fixed copy), not a new trip. A first message that was declined creates no trip, so its retry is classified again, as today.
- If one matches, the run continues on that trip: it sends `trip_created` with the existing ID again, and nothing is saved twice, because `append_message` already reuses a matching `client_message_id`. If none matches, a new trip is created, as today.
- **Why both the text and the time window:** the trip ID is the only key to a trip, so the lookup must not hand a trip to anyone who merely guesses an ID. The website makes `client_message_id` as a random UUID. Matching the text too, and only within 15 minutes, means a guess needs both the random ID and the exact message, quickly.
- A migration adds an index for the lookup.
- On the website, `trip_created` is already kept as soon as it arrives (`client.ts`), so a retry after it goes to `/v1/trips/{id}/chat`. A test pins that.

## Tests (each criterion has one)

- **Settings:** production refuses `scripted`; the default is `scripted` outside production and `agents` in production; `samples` is rejected.
- **Scripted model:** it runs through the gateway's middleware chain (the chain check passes); a message without a script entry ends in `RUN_ERROR`; no network call (`block_network`).
- **Chat routes:** a new-trip message gives `trip_created` and a saved trip with no sample code path (the sample module is deleted, and a test asserts the route never imports it).
- **#178 (backend):**
  - a retry that arrives while the first run holds its lock waits, then joins the first run's trip; past 10 seconds it gets the busy answer, never a second trip;
  - the same first message and `client_message_id` sent twice within 15 minutes give one trip and the same `trip_created` ID;
  - a different text with the same ID gives a new trip;
  - the same pair after 15 minutes gives a new trip;
  - a message that isn't the trip's first doesn't match.
- **#178 (website):** after `trip_created`, "Try again" posts to `/v1/trips/{id}/chat` (Vitest, on `client.ts`).
- **End to end:** the existing chat journeys pass on the scripted workflow, and one new journey covers the retry: the connection drops after `trip_created`, "Try again" is pressed, and one trip remains.

## Left to the builder

- The script file's exact shape, and how journeys name their messages.
- Whether the web-search fixture is the Tavily recording itself or a copy made from it.
- The index's exact form.
