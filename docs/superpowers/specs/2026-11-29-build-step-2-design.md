# Build step 2: chat, intents and the brief (design)

Status: approved by the owner on 29 Nov 2026 ("Approve, write the plan (Recommended)"). Build step 2 of the approved build order ([01 §4](../../product/01-research-and-direction.md#4-build-order)), milestone "Build 2: Chat, intents and the brief". It builds on the [journey design](2026-11-19-layover-journey-design.md) (§5a intents, §5 step 1 brief, §6 agent team), [0009](../../decisions/0009-tools-as-mcp-servers.md) (tools as MCP servers), [0011](../../decisions/0011-product-integrity-rules.md) (product integrity), [0012](../../decisions/0012-agent-team.md) (agent team and baseline) and [0013](../../decisions/0013-microsoft-agent-framework.md) (Microsoft Agent Framework, MAF).

## 1. Intent

Step 2 is the first step where Layover talks back. A traveller types in the chat; every message is sorted into one of the six intents; a trip request becomes a brief through conversation, ending in a summary the traveller confirms; a travel question Layover can't answer yet gets a labelled web search; text and widgets stream into the chat as they are written.

Why: the owner's stated aim for the agent design is "Show multi-agent skills" ([0012](../../decisions/0012-agent-team.md)), measured honestly against a single-agent baseline. Step 2 lays the parts every later step uses: the model connection, the supervisor, streaming, conversation storage, the first MCP tool server and the evaluation runner for MAF.

## 2. Goals, non-goals and anti-goals

**Goals**

- The chat on the working trip page is connected to the backend and streams text and widgets.
- The supervisor classifies every message into one of the six intents in [journey design §5a](2026-11-19-layover-journey-design.md#5a-intents-classify-first-then-route) as structured output, and routes it.
- The brief agent gathers departure airport, when (month or dates), nights, people, budget in pounds and feel; asks "which one?" when a place name has several matches; and restates the brief as one summary the traveller confirms or corrects.
- `unsupported_travel` gets a Tavily web search shown in the `web_results` widget, with links, the retrieval date and "From a web search, not checked by Layover".
- The first tools are plain Python functions, then move into Layover's own MCP servers in this step ([0009](../../decisions/0009-tools-as-mcp-servers.md)).
- The single-agent baseline starts: one agent with the same step 2 tools, run only by the evaluations.
- Evaluation cases `INTENT-01` to `INTENT-06`, `BRIEF-01` to `BRIEF-04`, `WIDGET-01`, `WIDGET-15`, `WIDGET-16` and `WIDGET-21` run, and their results are reported at the step 2 gate.

**Non-goals (later steps)**

- Comparing places, facts about a place, fares, itineraries, booking and shared links (steps 3 to 7).
- Public use, the limits per visitor and the cost cap (step 7).
- A model as judge: all twelve step 2 cases are scored by code ([cases](../../evaluations/cases.md)).

**Anti-goals (a failure even if it works)**

- Any answer that invents a fact, a figure or a place (0011 rule 1), or shows a missing value as zero or a clean result (rule 4).
- A web-search query that carries the traveller's details (Tavily keeps queries under a "perpetual, and irrevocable" licence; journey design §8 point 4).
- Guessing an intent or a place instead of asking (`INTENT-06`, `BRIEF-03`).
- Model spending past the owner's limit, or a live model call in `make check` or CI.

## 3. Constraints

- **Who it's for:** UK-based holidaymakers ([0003](../../decisions/0003-purpose-and-traveller.md)); departures are UK airports only (decision 6 below).
- **Product integrity** ([0011](../../decisions/0011-product-integrity-rules.md)): every outside value labelled Live, Cached (with its age), Fallback or Unavailable, and web search results Web search ([0017](../../decisions/0017-web-search-label.md), 3 Dec 2026); no model arithmetic; FCDO and "safe" rules (no destination facts are shown in step 2, but the copy check still applies).
- **Framework:** MAF in Python, graph workflows (`WorkflowBuilder`), the Anthropic connector `agent-framework-anthropic` (a pre-release; every update is reviewed as a major update, 0013).
- **Template answer:** step 2's first PR changes `llm: none` to `llm: maf` (0013 point 1).
- **Tests:** no live service in `make check` or CI. Tests that call Anthropic or Tavily are marked `live`; the merge check uses recorded responses in `backend/tests/recorded/<provider>/` with their capture date and source, and no key, token or personal data (AGENTS.md).
- **Traces:** MAF's OpenTelemetry output goes to the Aspire dashboard locally. MAF's sensitive-data setting stays off, and nothing is sent to LangSmith in step 2. LangSmith's region, retention and terms are checked before Layover first sends anything to it ([0016](../../decisions/0016-langsmith-check-at-first-use.md), which changes the timing in 0013 point 5).
- **Spending:** $20 a month for development and evaluation model calls (owner, 29 Nov 2026). An evaluation run that would pass it stops and asks.
- **Dependencies:** every new package needs the owner's approval and a `third-party.md` row (AGENTS.md rule 3); the 7-day wait on new releases (`exclude-newer`, Dependabot's cooldown) stays.
- **Accessibility and design:** the chat follows the approved boards and the [brief's widget states](../../design/brief.md#widget-states); UI changes get the `visual-reviewer` pass and before-and-after screenshots.

## 4. Approaches

The owner chose in prompt windows on 29 Nov 2026.

**How the chat streams**

| Approach | What it means | Trade-off |
|---|---|---|
| Layover's own stream events (agent's recommendation) | Server-Sent Events whose event types live in Layover's JSON Schema | No new packages and the widgets plug in; not a standard other tools understand |
| **AG-UI events, our own mapping (chosen)** | The AG-UI event format ([@ag-ui/core](https://www.npmjs.com/package/@ag-ui/core) 1.0.5, MIT) on the wire, written by Layover's backend; the website reads it with `@ag-ui/client` | A known protocol employers recognise, with events for sub-agents and, later, approvals; adds website packages, and every widget is still mapped by Layover |
| AG-UI through MAF's adapter | `agent-framework-ag-ui` 1.8.1 (MIT) | Least code of our own, but it requires FastAPI below 0.163 (its PyPI metadata, read 29 Nov 2026), and Layover moved to 0.165 in #125 |

Owner chose "AG-UI events, our own mapping".

**Where a conversation is kept**

| Approach | Trade-off |
|---|---|
| **PostgreSQL (chosen)** | A reload continues the trip; the server owns the confirmed brief; gives step 2 its planned full-trace check (website, backend, PostgreSQL; register, 22 Nov 2026). Needs a migration and tests |
| Server memory | Simplest, but every restart loses every trip |

Owner chose "PostgreSQL (Recommended)".

## 5. The owner's decisions for this step

All in prompt windows on 29 Nov 2026:

1. **Routes not built yet:** "Honest 'not yet' (Recommended)". After the traveller confirms the brief, Layover keeps it and says that comparing places isn't built yet. A `destination_facts`, `itinerary` or `fares_and_transport` question gets the `not_known` widget: what's missing, why, and what Layover can do now. Later steps replace each "not yet" with the real route.
2. **Models:** "Can we start with haiku and measure against sonnet if it will improve". The classifier and the brief agent use Claude Haiku 5.5 (`claude-haiku-5-5`) first. The evaluations run the same cases with Claude Sonnet 5.5 (`claude-sonnet-5-5`), and the report puts quality, speed and tokens side by side. A model change after that is one setting.
3. **Spending:** "$20 a month (Recommended)" for development and evaluation runs. The owner sets the same limit in Anthropic's console (an owner step; agents have no access to it). (30 Nov 2026: the key is shared with the owner's other apps and has a limit of its own, so the plan's monthly check is the only limit that is Layover's; register.)
4. **Streaming:** "AG-UI events, our own mapping".
5. **Storage:** "PostgreSQL (Recommended)".
6. **Departure airports:** "UK airports only (Recommended)". The airport lookup holds UK airports only. A traveller who names an airport outside the UK is told that Layover plans trips from the UK.
7. **Cities with several airports:** "Any London airport is OK (Recommended)". For a city served by more than one UK airport, Layover offers the whole group ("Any London airport") as well as each airport, so the brief can hold a city group. Which airports form a group comes from a cited dataset, never a hand-typed list (the plan names the source and checks its terms).

Prices quoted to the owner (Haiku 5.5 $0.10 / $0.50, Sonnet 5.5 $2 / $10, Opus 5.5 $4 / $20, per million input / output tokens) came first from Anthropic's model table cached on 3 Nov 2026, then were confirmed on Anthropic's [pricing page](https://platform.claude.com/docs/en/about-claude/pricing), read in the sandbox on 29 Nov 2026 (Haiku's are for prompts up to 100,000 tokens). The plan records them, with that date, before any cost figure uses them.

## 6. The design

### 6a. Data contract first

Fixed in the first PR, as JSON Schema generated from Pydantic models (`backend/src/app/contract/`, exported to `schemas/`), with samples, before the backend and website tasks start:

1. **Chat routes.** As the [information architecture](../../design/information-architecture.md) describes, the first message is typed on the welcome page (`/`), and Layover creates the working trip then and moves to `/trip/{trip_id}`; a `not_travel` message creates no trip.
   - `POST /api/v1/chat` takes a first message with no trip. The stream says when a trip has been created (its ID), so the website can move to the trip page.
   - `POST /api/v1/trips/{trip_id}/chat` takes each later message.
   - `GET /api/v1/trips/{trip_id}` returns the working trip, its messages and its brief, so a reload draws the chat and the canvas again.

   Both chat routes take a subset of AG-UI's `RunAgentInput`: `threadId` (the working trip's ID, absent on the first message), `runId`, and the new user message. The server keeps the history; it ignores any earlier messages a client sends, so a client can't rewrite the conversation or the brief.
2. **Chat events.** The subset of AG-UI 1.0.5 events Layover sends, each with a schema and sample:
   - `RUN_STARTED`, `RUN_FINISHED`, `RUN_ERROR`;
   - `TEXT_MESSAGE_START`, `TEXT_MESSAGE_CONTENT` (with `delta`), `TEXT_MESSAGE_END`;
   - `ACTIVITY_SNAPSHOT` for a widget: `activityType` is the widget `kind`, and `content` is the widget, valid against its existing schema in `schemas/widgets/`. AG-UI's own description of this event: "structured progress that is not conversation content, such as a step a UI renders as its own widget";
   - `SUBAGENT_STARTED` and `SUBAGENT_FINISHED` (or `STEP_STARTED` and `STEP_FINISHED`, the plan picks after reading the event fields) so the chat can say which part of the team is working.

   The backend writes these with its own Pydantic models that mirror the AG-UI types (agent's call: no Python AG-UI package, since `ag-ui-protocol` is 0.1 and the owner chose our own mapping). A contract test checks every sample against `@ag-ui/core`'s published schemas on the website side.
3. **Intent result.** `{intent: one of the six labels, confident: bool, clarifying_question?: string}`, the classifier's structured output. `INTENT-06`: when `confident` is false, the reply is the one clarifying question and no tool runs. Changed on 24 Dec 2026 (#453, [register](../../decisions/README.md)): Layover writes that question, and the model's `clarifying_question` is never shown.
4. **The brief.** `brief_summary` keeps its fields (`origin`, `when`, `nights`, `adults`, `budget`, `feel`). The stored brief holds the departure as one UK airport or one city group (decisions 6 and 7), with the codes the lookup returned; `origin` stays the text the widget shows. #79 is settled here: `brief_state` is set whenever the widget is shown (`waiting`, `editing` or `confirmed`), and the filled sample gets one. The plan checks whether "how many people" needs children as well as adults and proposes it if so (a contract change for the owner).
5. **Choices.** A "which one?" question (`BRIEF-03`) carries its matches as choices (in step 2, the departure airports or city group that match a name; destinations arrive in step 4) the website shows as buttons. The plan decides whether this is a new widget `kind` or a field on an existing one; a new `kind` is a contract change for the owner.
6. **Storage.** PostgreSQL tables for working trips, their messages (traveller and Layover, in order), the current brief and its state, with an Alembic migration. **(Agent's call)** In step 2 the supervisor keeps state between messages only in these tables, not in MAF checkpoints: checkpoints arrive with booking in step 6, in Layover's own JSON store (0013 point 4). The first PR reads what the template's `llm: maf` answer adds (its empty migrations for agent sessions, workflow checkpoints and the model budget). Tables that step 2 doesn't use stay unused, and anything that saves with pickle is not used, so 0013 point 4 holds. How long a working trip is kept is still the owner's decision before step 7; until then nothing is deleted automatically, and step 2 runs only locally and in tests.

### 6b. Backend

1. **`llm: maf`.** The template answer moves to `llm: maf`; the packages it brings are listed for the owner's approval in the plan (see 7). Model IDs come from settings, so Haiku and Sonnet runs differ by one value.
2. **Supervisor workflow** (MAF `WorkflowBuilder`). Each message: classify, then route:
   - `plan_trip` → the brief agent;
   - `unsupported_travel` → the web-search step;
   - `not_travel` → a polite decline that says what Layover can do (`INTENT-02`, and no web search, `INTENT-04`);
   - `destination_facts`, `itinerary`, `fares_and_transport` → the `not_known` widget (decision 1);
   - not confident → one clarifying question, in Layover's own words since 24 Dec 2026 (`INTENT-06`).

   A conversation can move between intents; the supervisor keeps the trip state.
3. **Intent classifier.** One structured-output call on Haiku. Tested against every example in journey design §5a (`INTENT-01`).
4. **Brief agent.** Asks for missing fields, confirms a misread before searching (`BRIEF-02`), and asks "which one?" when a departure name matches more than one UK airport, offering the city group where there is one (`BRIEF-03`). Its tool: a lookup of UK airports from OurAirports (public domain; [data sources](../../references/data-sources.md)), held as a data file with its download date and source, never typed by hand. Budget figures are parsed and held as `Decimal` pounds by tested code, never by the model (0011 rule 3).
5. **Web search step** (a tool step, not an agent). The query is the travel question only. The check lives inside the search tool itself, so the supervisor, the single-agent baseline and any MCP client all pass through it (Codex review of #159). The trip it checks against is bound by the server, never a model-supplied argument, and an unknown or missing trip refuses the search. Before any call, tested code checks the query holds no part of the trip (budget, dates, nights, people, airport, the trip name) and rejects it if it does (`INTENT-05`). Results become a `web_results` widget: short quotes with links and the retrieval date, labelled as a web search and never Live or Cached (`WIDGET-15`). Nothing usable found: "I can't help with that yet" (`INTENT-03`). Tavily is called with `httpx` (already a backend dependency), so no Tavily package is needed. The key comes from an environment variable or header, never a URL (0009).
6. **MCP servers.** The airport lookup and the web search start as plain functions with tests, then move into Layover's own MCP server(s), and the agents connect through MAF's MCP tools (0009, 0013). The plan confirms the `mcp` package's server API for the pinned version from its official documentation.
7. **Single-agent baseline.** One MAF agent with the same tools and instructions covering all six intents, behind the same chat events. Only the evaluations run it.
8. **Tracing.** OpenTelemetry to Aspire locally, so one trace runs from the website through the backend to PostgreSQL (the step 2 trace check). Sensitive data stays off. LangSmith export stays off until the owner's decision.

### 6c. Website

1. The chat column sends the traveller's message to the chat route through the website's API proxy, and reads the AG-UI stream with `@ag-ui/client`.
2. Text deltas build Layover's message as it is written; each `ACTIVITY_SNAPSHOT` draws its widget with the existing widget registry (no new widget design unless the plan adds a `kind`).
3. States, from the boards: sending, streaming, a failed reply ("Try again"), the brief's waiting, editing and confirmed states, "which one?" choices, and the `not_known` widget.
4. **The proxy's time limit.** The proxy stops any response at 60 seconds (`TIMEOUT_MS` in `frontend/src/lib/api/proxy.ts`). The chat route gets its own limit, long enough for a streamed reply, with a test (agent's call; the figure is set in the plan from a measured reply).

### 6d. Evaluations

- **Runner for MAF.** 0013 left the choice to this step. Proposal: Layover's own runner reads the recorded AG-UI event stream and MAF's run events (not traces, since sensitive data is off), and scores each case in code. The scripted traveller (from step 1) answers the brief's questions.
- **Cases:** `INTENT-01` to `INTENT-06`, `BRIEF-01` to `BRIEF-04`, `WIDGET-01`, `WIDGET-15`, `WIDGET-16`, `WIDGET-21`, each moved from "planned" to built in [cases.md](../../evaluations/cases.md).
- **Runs are `live`:** they call Anthropic and Tavily, so they never run in `make check` or CI. Each run states its trip set's size and its estimated cost before it starts.
- **The spending meter (agent's call).** Every model call Layover makes, in development and in evaluations, adds its tokens times the confirmed prices to a running total for the month, kept in the model budget store that the template's `llm: maf` answer brings (if it fits; otherwise a small table of Layover's own). A run that would pass $20 stops before its first call and asks the owner. Anthropic's console limit, set by the owner, is the backstop, because only the console knows the true bill.
- **Report:** Haiku and Sonnet side by side (quality, speed, tokens), and the team against the baseline, written by the runner (`--report`) so no figure is retyped. The step 2 gate compares with [reports/build-1.md](../../evaluations/reports/build-1.md).

### 6e. How the work is split (agent's call)

Like build step 1 (PRs A to E), one issue per PR:

1. **Contract and switch:** `llm: maf` and the approved packages, the chat request and event schemas, the intent result, the brief's `brief_state` (#79), choices, storage tables. Nothing else starts until this merges.
2. **Backend core** and **website chat**, built in parallel against the contract and its samples:
   - backend: storage, the supervisor, the classifier, the brief agent and the airport lookup, with recorded model responses;
   - website: the streamed chat, widgets from `ACTIVITY_SNAPSHOT`, the states, the proxy limit.
3. **Web search and MCP:** the web-search step with the privacy check, then both tools moved into MCP servers.
4. **Join, baseline and evaluations:** the website and backend joined end to end, the single-agent baseline, the MAF runner and the step 2 cases, with the first live run inside the budget.
5. **The step 2 gate** (AGENTS.md, "Stage gates").

## 7. Owner decisions still needed before building

Asked in the plan's prompt window on 29 Nov 2026; the answers are in the [plan](../plans/2026-11-29-build-step-2.md#owner-questions) and the register: packages approved, a `choices` widget, children in the brief, and Anthropic's pages read and accepted by the owner in a browser. LangSmith stays off in step 2; its check happens before its first use ([0016](../../decisions/0016-langsmith-check-at-first-use.md)). Still open:

1. **Anthropic:** the owner confirms acceptance of the commercial terms, data retention and usage policy, creates the API key (kept out of chat and git) and sets the $20 limit in the console, before the first model call.
2. **Tavily:** the owner's free account and key, before the first web search is recorded.
3. **The sandbox's network:** the owner allows `docs.ag-ui.com` (and `eslint.org`, `prettier.io`, the Anthropic and LangSmith pages). Until then, the AG-UI event types are read from the published `@ag-ui/core` package's own type definitions, and each PR says which official pages were and weren't read.

## 8. Left to the builder

Prompts; the classifier's examples beyond §5a; how the brief agent phrases questions; table and column names; the exact AG-UI fields for which agent is working; the chat route's time limit (measured); the MCP server layout (one server or two); retry and error handling inside each step, within the states above.
