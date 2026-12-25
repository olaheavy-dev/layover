# Build step 3: a trip's place and its facts (design)

Status: approved by the owner on 22 Dec 2026 ("Approve (Recommended)", prompt window), after a fresh-context check against the code. Amended the same day after the design review; section 12 lists what changed. Covers #369 and build step 3 ("Facts about one place", [01 §4](../../product/01-research-and-direction.md#4-build-order)), planned together as one batch in two waves.

## 1. Intent

A traveller names a place in the chat. Layover asks whether to plan the trip around it. After a yes, the trip panel and the map fill with facts about that place, each with its source. The traveller can also ask questions about a place, and a research agent answers from official advice, travel guides and Layover's fact sources.

Today a working trip shows only its brief: it cannot record a place, and place questions get "Layover can't answer questions about a place yet".

## 2. Goals, non-goals and anti-goals

**Goals**

1. A working trip records one place, and only after the traveller agrees.
2. The panel fills by itself with the same set of facts every time, with no model calls.
3. Questions about a place get a sourced answer, with the agent's tool calls visible.
4. A reload shows the same trip.
5. Step 4 can reuse the fact-gathering code to compare three places.

**Non-goals**

- Fares, costs and comparing places (step 4). Stay and days (step 5): asking for a day plan still gets "Layover can't make day-by-day plans yet", now followed by the offer to plan the trip around the place.
- The place photo and its source (#342), regional holidays (#245) and dining in the chat (#361).
- Hosting. Step 7 measures memory on the real server.

**Anti-goals** (a failure even if it works)

- A place joins a trip without a yes.
- A figure in an answer that no source gave.
- An average shown as an official rate, or four years of sea data called a climate average.
- An empty or failed fact shown as zero or as good news.

## 3. The owner's decisions

All answered in prompt windows. Where no reason is given, the owner gave none.

| Question | Answer |
|---|---|
| Once a place is confirmed, how do facts reach the panel? (20 Dec 2026) | "Automatic for the trip (Recommended)"; side answers stay in the chat unless pinned |
| Travel advice and "Add to trip" (20 Dec 2026) | "Yes, match on country (Recommended)" |
| Scope of this batch (22 Dec 2026) | "#369 + step 3, two waves (Recommended)", after asking "can we plan in batch" |
| When does a named place become the trip's place? | "Always ask", over the recommended "Plan sets, question offers", after seeing clickable samples of all three |
| The traveller names a different place | "Ask, then swap (Recommended)" |
| Searching the guides | "Both, on our own server", over the recommended keywords first: keyword and vector search, with vectors made on Layover's server. Decision [0008](../../decisions/0008-retrieval-no-knowledge-graph.md) stands |
| Weather history | "3 months, 30 years (Recommended)" |
| Exchange rates | "ECB, then labelled average (Recommended)" |
| Sunrise and sunset | "Calculate with astral (Recommended)"; replaces sunrise-sunset.org (19 Nov 2026) |
| Time zones | "Add timezonefinder (Recommended)" |
| Model spending on evaluations | "One per wave, $20 limit (Recommended)", from January 2027 |
| Sea temperature | "Average since late 2022 (Recommended)" |
| A trip to a city whose name exists in several countries | "One question, pick is yes (Recommended)" |
| Which point on an island the facts use | "Main coastal town, named (Recommended)" |
| Sardinia, Corsica, Madeira, Bali, Malta and Cyprus as a trip's place | "Allow a reviewed list (Recommended)" |
| Where vectors are stored | "pgvector in PostgreSQL (Recommended)" |
| Who decides which facts to fetch | "Code fills, agent answers (Recommended)" |

These answers change these documents, all updated with this design:

- the [information architecture](../../design/information-architecture.md) ("Itinerary only", step 2) says the canvas starts at the place at once; now it waits for a yes;
- the evaluation case `WIDGET-07` says a currency outside the reference rates is "Not known"; now it shows a labelled average, and "Not known" only when there is no rate at all;
- `INTENT-07` is split: the brief and place part is built here, the comparison part stays with step 4;
- [data sources](../../references/data-sources.md): sunrise-sunset.org is replaced, sea temperature history starts in late 2022 (not 1940), and `timezonefinder`'s map data is added.

## 4. Approaches considered

1. **Code does everything.** No model calls for facts, but questions outside the fixed cards get a poor answer, and it shows little agent work.
2. **The agent does everything.** Every new place costs model calls and time, and two trips to one place could show different facts.
3. **Code fills the panel, the agent answers questions (chosen).** The panel is complete and predictable; questions get a real agent. Two paths to test, sharing the same fact sources.

## 5. Constraints

- The [product integrity rules](../../../.claude/rules/product-integrity.md) (decision 0011) apply to every value.
- **Open-Meteo's free limits:** 600 calls a minute, 5,000 an hour, 10,000 a day; a request longer than 14 days counts as several ([pricing](https://open-meteo.com/en/pricing), checked 22 Dec 2026). Estimate for one new place and month:
  - weather: 30 requests of about 92 days, each counted as 7 calls (92 ÷ 14, rounded up to be safe) = 210;
  - sea, for the travel month only: up to 5 requests of 31 days, each counted as 3 = 15;
  - together 225. Layover stops at 90% of each limit, so that is 40 new place-and-month pairs a day (9,000 ÷ 225) and 2 a minute.
  - As built (#432): a December or January trip takes 31 weather requests and 211 calls, so no day is asked twice; the sea takes one request for each year the month has ended since late 2022 (4 in December 2026, one more each year). A year with too little sea data for the month is left out and named on the card; with fewer than 3 full years the card is Not known (owner, 22 Dec 2026). At most 5 requests are in the air at once, the sea's ahead of the weather's; at 3 seconds an answer two places at once need 45 seconds for the weather, so its time limit is 50 seconds (20 before). Open-Meteo's own code appears to weigh requests lighter than this count, which is spare room ([data sources](../../references/data-sources.md)). The sea card says how far the reading is when over 15 km (register, 22 Dec 2026).
- **Memory (estimates):** the vector model adds up to 0.44 GB for each backend process, or about 0.9 GB while two overlap in a deploy, on a server shared with another app. The owner has given its size, which stays out of this public repository; vectors may fit, so they have an off switch. Measured on a Mac, not on Linux; the operating system's own use comes on top.
- **Database size (estimate):** about 39 MB for travel advice and 343 MB for 1,000 guides, against 1 GB on Neon's free plan ([pricing](https://neon.com/pricing), checked 22 Dec 2026).
- One wave holds about seven pull requests (owner, 20 Dec 2026).

## 6. The design

### 6a. Choosing the place

1. **Reading the place.** The classifier already reads place names for the web search. It now also does so for `plan_trip`, `itinerary` and `destination_facts`, so "a holiday in Lisbon in May from Manchester" gets the offer too. The name is never trusted as written: it must match one entry in Layover's place list (`places.json`), as in [0019](../../decisions/0019-web-search-place-and-topic.md). **No match** (Positano, Mykonos): Layover says it can't find that place and asks for a larger town nearby (changed 24 Dec 2026, register).
2. **More than one match** ("Barcelona"), using the existing `choices` widget. When the message asks for a trip, one question does both jobs: "Which Barcelona should this trip be about?", with each place and "Not yet". The pick is the yes. After a side question ("What's Barcelona like?"), a pick only names the place, and the offer follows the answer. Where one match can be chosen and another can't ("New York", the city and the state), Layover uses the one that can.
3. **The offer.** Layover answers the message, then shows a new `place_offer` widget: "Plan this trip around Lisbon?", with "Yes, use Lisbon" and "Not yet". Like `choices`, a button sends the traveller's answer as a message and then locks. A typed "yes" works too. Tested code reads the answer, with no model call.
4. **One question at a time.** The offer comes before the brief's next question, and what the message said about the brief is kept. The brief carries on after the answer. The offer and the brief's summary are never open together, so a "yes" answers only the latest question.
5. **When to offer.** Only for a place that is not already the trip's place. After "Not yet", Layover does not offer the same place again unless the traveller asks for a plan there. The departure never counts as a place: "Lisbon in May from Manchester" offers Lisbon. For a real pair ("Lisbon or Porto"), Layover asks which one, and the pick is the yes. A name with eight or more matches ("Victoria") asks for the country too. A name on the island list beats a country's alias, so "Kos" is the island and not Kosovo. An offer the traveller ignores lapses. Typed "use Lisbon" sets the place only when the trip has none and Layover has offered Lisbon, and the reply to "Not yet" says so; when the trip has another place, it gets the change offer. "Yes, use Lisbon" or "Yes, change to Porto" for an offer that is no longer open shows that offer again and writes nothing. "Yes, but in June" is a yes, and the rest goes to the brief: more words after "yes" count only when all of them are a month or date, "from" a UK airport or its city, nights, people, a budget or polite words. Some short messages are a yes as the whole message only, such as "ok", "sure", "go on then", "yes of course" or "yes to Lisbon". Any other "yes ..." shows the same offer again, and so does a "yes" with a question mark or a symbol such as an emoji ("£" and ordinary punctuation aside). On months, a "yes" that stays unclear keeps the month if it only adds doubt, gives the date if it adds doubt words and one date, and otherwise takes no month from the question or an earlier "yes", and clears a held month that any of them named or gave another date for (owner, 23 Dec 2026; register). When Layover has asked for a town, the next message is read as that town first, and "carry on without a place" is accepted.
6. **Changing the place.** The offer reads "Change this trip from Lisbon to Porto?", with "Yes, change to Porto" and "Keep Lisbon". After a yes, Porto's facts fill the panel. Lisbon's facts and pinned cards leave the panel, stay in the chat, and return if the traveller goes back to Lisbon. The reply says "Lisbon's cards are kept if you go back", and a pinned card in the chat says "Saved with Lisbon". When both places have the same name, the question, the buttons and the replies name the countries too ("Change this trip from Jerusalem, Israel to Jerusalem, Palestine?"), and the line about kept cards reads "The cards for Jerusalem, Israel are kept if you go back." (owner, 24 Dec 2026, #287).
7. **Islands.** Popular islands are on a short reviewed list (section 11), including six that the place list files as regions or countries. Each is paired with a main coastal town. Weather, sea, daylight and time use that town's position, and each card names it: "Weather at Santa Cruz de Tenerife". The map shows the island.
8. **Other countries and regions**, such as Portugal or Tuscany, can be asked about but not chosen: Layover asks which town. Travel advice, money and holidays answer for the country. Weather, sea, daylight and time need a town, so those tools refuse a country. City-states (Singapore, Monaco) are on the reviewed list too, at their own position.
9. **Name of the trip.** The place, then the place and month once the traveller gives dates (register, 20 Nov 2026). Code sets it.

### 6b. Filling the panel

1. Saying yes saves the place, and the chat replies: "Your trip is now about Lisbon."
2. The website then calls a new facts route. It fetches every fact that is missing or too old, all at the same time, and streams each card as it arrives. Each source has its own time limit, so one slow source never holds up the rest.
3. The same route runs after a reload that finds facts missing, after the travel dates change, and from "Try again" on a failed card. It is safe to call twice: a trip has one run at a time for each place, so a swap never waits for the old place.
4. **The travel month** comes from the brief's "when", read by tested code ("May 2027", "mid May", "12 to 17 May"). A month with no year means the next one. A planning message updates the brief at once, so "change to Porto in September" replaces May. A month in a side question is saved only after a yes, and only if the brief has none. The reply names the month used. Words it can't read ("sometime warm") give no month.
5. **Without a month**, the panel shows the introduction, the map, money and travel advice, and says "Tell Layover when you would go to see the weather, daylight and holidays." If the brief has words it can't read, the panel says so: "Layover can't tell which month “sometime warm” is. Name a month to see the weather, daylight and holidays." If the brief's month is over, it says, for example, "December 2026 has passed. Name a new month to see the weather, daylight and holidays." (changed 24 Dec 2026, register). The holidays card covers every month the dates touch.
6. **The map** moves to the place after a yes, even if the traveller has moved the map or scrolled the panel, using the position in the place list. Islands get a wider view, so the whole island shows. This is a second change to the information architecture ("never moves when new content arrives"): a yes is the traveller's own choice, not new content. A place with no position keeps the current view, and the panel says the place is not on the map. Its weather, sea, daylight and time cards say Not known.

| Card | Source | Wave | Fetched again |
|---|---|---|---|
| `place_intro` | Wikivoyage's opening text, quoted; Wikipedia as a labelled fallback | 1 | After 30 days |
| `climate_chart` | Open-Meteo Historical: averages for 1991 to 2020, for the travel month and the months either side | 1 | Never |
| `sea_conditions` | Open-Meteo Marine: the average for the travel month since late 2022, with the period on the card. No card for an inland place | 1 | After 90 days |
| `daylight` | Calculated with `astral` | 1 | When the dates change, or the release of the clock rules or zone map (#444) |
| `time_difference` | `timezonefinder` for the zone, Python's `zoneinfo` for the hours | 1 | When the dates change, or the release of the clock rules or zone map (#444) |
| `public_holidays` | The `holidays` library, as already built | 1 | When the dates change |
| `money` | Frankfurter v2, ECB rates first | 1 | After 1 day |
| `advice_card` | GOV.UK Content API; matched on the place's country | 2 | After 1 day |

Weather and sea results are stored once per place and month and shared by every trip. All averages are worked out by tested code (the `test-first` skill).

**Labels**
- Calculated values (daylight, time difference) are Cached, dated by the release of the library or time zone data, as `public_holidays` already is. No new label is needed.
- A rate not from the Bank says "Worked out by Frankfurter, not an official rate", and is Not known when the currency's own central bank is more than 10% apart. An ECB rate says it is worked out from the European Central Bank's rates ([register](../../decisions/README.md#register), 22 Dec 2026).
- **Places in the UK:** no travel advice card, no time difference card, and the money card says the place uses pounds.
- **Far north and south:** when the sun does not rise or set that day, the daylight card says so and shows no times. On a day with only a sunrise or only a sunset, it shows the one time and says "No sunset after that" or "Already up" for the other (#443). A night or day of a few minutes is still found, so neither is said by mistake.

### 6c. The research agent

1. `destination_facts` questions go to one agent built with Microsoft Agent Framework. Its tools come from Layover's own MCP server ([0009](../../decisions/0009-tools-as-mcp-servers.md)): the fact cards in 6b, and in wave 2 `advice_section` and `search_guides`. Each tool takes a place that tested code has already matched.
2. The answer is one or more cards, each with a sentence that tested code writes from it. The model only picks which facts answer the question; no word it writes reaches the traveller. The clarifying question is Layover's own too, in the agent team and in the baseline: it names places only when the traveller's message is just a list of places ("Rome or Florence?"), and is otherwise "What would you like Layover to help with?". The reading rule and its list of ordinary words are the agent's call ([register, 24 Dec 2026](../../decisions/README.md), #453). Each fact looked up shows in the chat: "Checked …" for a filled card, "Couldn't get …" when a source fails.
3. **Quoted, not retold.** Text from travel advice and guides is shown word for word by code in a new `passages` widget: the heading, the quoted text, a link, the source and its date. The model chooses which passages to show; it never rewrites them.
4. **Layover's own sentences.** One function for each fact reads the card and writes the sentence, with the card's rounding, dates and symbols. It names the place and, where the fact depends on it, the month or date. It never says "safe" and adds no judgement. This replaces the check on the model's words that was planned here: a check can test a figure, but not the claim around it (register, 24 Dec 2026). A question that names no month uses the trip's; a question that names two gets a card and a sentence for each; the time difference with neither uses today and says so. An amount in pounds is converted only when the traveller's question holds that amount. A question that names no place, straight after an answer about a named place, is about that place.
5. **Entry and safety questions** always show the official link and its update date (`INTENT-08`), from PR 8. Until then they get "Layover can't answer that yet" with a link to the [official travel advice](https://www.gov.uk/foreign-travel-advice).
6. **Nothing found:** the `not_known` widget says what is missing. The agent never falls back to the web search by itself.
7. A question during planning leaves the brief and the place unchanged (`INTENT-07`).
8. The single-agent baseline gets the same tools, so the two can be compared.

### 6d. Travel advice and guides (wave 2)

1. **Travel advice** is read by country and section from the [GOV.UK Content API](https://content-api.publishing.service.gov.uk/) (Open Government Licence). A reviewed table links each country and territory in the place list to its page. A country with no page shows the general advice link and says so.
2. **Guides** are Wikivoyage pages (CC BY-SA 4.0, with credit and link). A place's guide is fetched when the place is first chosen or asked about, then split by section and stored. Nothing is loaded in bulk, so the database grows only with use.
3. **Search** joins two lists: PostgreSQL's text search and `pgvector` similarity. Vectors are made on Layover's server with `fastembed` and the `bge-small-en-v1.5` model. No question leaves Layover to be turned into a vector. The question does go to Claude, as every chat message does.
4. **The switch.** `GUIDE_VECTORS` turns vectors on or off. When off, the model is never loaded and text search answers alone. Tests cover both.
5. **Evaluation:** a small set of questions with a known right passage, scored with vectors on and off, so the memory they use can be justified in step 7.

### 6e. Data contract (fixed first, in PR 1)

- **New widget kinds:** `place_offer` and `passages`.
- **Changed widgets:** `choices` options may carry a place; `sea_conditions` gains the period of its average; `money` gains whether the rate is official or an average; `daylight` no longer needs the sunrise-sunset.org link.
- **`GET /v1/trips/{id}`** adds the chosen place (list ID, name, country, position) and its facts.
- **`POST /v1/trips/{id}/facts`** first lists the cards to expect, then streams the facts as they arrive.
- **Chat stream:** a new `trip_update` event says that the place, the travel month or the trip's name changed.
- **Storage:** the trip's place; its facts, one per place and kind; shared weather and sea averages; which place each pin belongs to, and the island list. Guide passages join in wave 2.

### 6f. The website

- The panel uses the sections already built for the sample trip. Cards show their loading state, then fill, in the approved order. Loading cards hold their final height. The sea card is the exception: it has no loading card, because Layover learns whether a place is by the sea only when the source answers.
- When the dates change, the dated cards go back to loading at once, so May's figures never sit under June.
- The brief's fixed text changes once a trip has a place: it no longer says that nothing is searched until the traveller confirms, or that comparing places comes next.
- After "Try again", keyboard focus moves to the card's heading.
- Pinned cards move into the place section, at its end, under "Added from the chat". "Add to trip" now appears on a card about the trip's place, and on travel advice for its country. A card with the same kind, place and month as one in the panel says "Already in your trip · View".
- On a phone, the Trip tab shows how many filled cards are new, and the count clears when the tab is opened.
- "How Layover works" and the privacy page name the new sources and what is sent: a place's position and dates, never the traveller's words or trip.

### 6g. When things fail

| What happens | What the traveller sees |
|---|---|
| One source fails or is slow | That card shows Unavailable with "Try again"; the others fill. In the chat the sentence says it couldn't be got, and the trace line says "Couldn't get …" |
| The model picks no fact from those it fetched | Every fetched card shows, with its sentence; with none, the `not_known` card |
| Open-Meteo's limit is reached | The weather and sea cards say Unavailable; nothing is guessed |
| The connection drops while the panel fills | Finished cards are saved; the rest are fetched when the page opens again |
| The model budget is used up | Questions get the existing budget message; the panel still fills |

## 7. New packages

Approved by the owner on 22 Dec 2026 ("Approve all three (Recommended)", prompt window).

| Package | Licence | Why | Size |
|---|---|---|---|
| `astral` 3.2 | Apache-2.0 | Sunrise and sunset. Last released in Nov 2022, so tests compare it with published times | Small |
| `tzdata` 2026.6 | Apache-2.0 | The clock rules, the same on every machine (added on 22 Dec 2026, during the build) | Small |
| `timezonefinder` 9.2.0 | MIT; map data ODbL, credited | Time zone from a position | 33 MB, about 29 MB of memory |
| `fastembed` 0.10.0, with `bge-small-en-v1.5` | Apache-2.0; model MIT | Vectors on Layover's server (wave 2) | Model 67 MB; up to 0.44 GB of memory |

The model file is downloaded when the image is built, at a fixed version, never while the app runs.

## 8. How the work is split

| PR | Wave 1 | Needs |
|---|---|---|
| 1 | Data contract, storage, samples, and the documents this design changes | alone, first |
| 2 | Choosing and changing the place (backend) | 1 |
| 3 | The facts route, with daylight, time difference and holidays | 1 |
| 4 | Website: the offer, the panel, the map and pins, built on samples | 1 |
| 5 | Weather and sea | 3 |
| 6 | Money and the introduction | 3 |
| 7 | The research agent with wave 1's tools, everything joined, evaluations | 2 to 6 |

| PR | Wave 2 | Needs |
|---|---|---|
| 8 | Travel advice: the card, sections, entry and safety answers | wave 1 |
| 9 | Guides: fetching, storing and text search | wave 1 |
| 10 | Vectors, the switch and the search evaluation | 9 |
| 11 | The agent uses advice and guides; `passages` on the website; evaluations | 8 to 10 |

The step 3 gate follows, as `AGENTS.md` requires. Up to three PRs build at once, and merges happen one at a time. New copy ships as drafted and is listed in each PR for the owner's review.

## 9. Evaluations

Built in this step: `INTENT-07`, `INTENT-08`, `WIDGET-04` to `WIDGET-09`, `WIDGET-17`, `WIDGET-18`, `WIDGET-22`, `TRIP-04`, plus new cases for the offer, changing place, the figure check, `passages` and guide search. One real-model run closes each wave, estimated at $5 to $11, inside the $20 monthly limit. If the second run would pass the limit, it waits for the next month or for the owner's answer.

## 10. Left to the builder

Table and column names; the event's exact fields; each source's time limit; prompts; the month reader's full word list; passage length; how the two search lists are joined; which GOV.UK date field matches the date on the page (checked against the live page); the rainy-day threshold, taken from an official definition and cited; and how an inland place is recognised.

## 11. The island list, for the owner's review

Chosen by the agent. "Listed" means the town's position is already in `places.json`. The others need a position from Wikidata (CC0), recorded with its source and date in PR 1.

| Island | Town | Position |
|---|---|---|
| Tenerife | Santa Cruz de Tenerife | Listed |
| Gran Canaria | Las Palmas | Listed |
| Lanzarote | Arrecife | Listed |
| Fuerteventura | Puerto del Rosario | Listed |
| Mallorca | Palma de Mallorca | Listed |
| Menorca | Maó | Listed |
| Ibiza | Ibiza Town | Needed |
| Crete | Heraklion | Listed |
| Sicily | Palermo | Listed |
| Sardinia | Cagliari | Needed |
| Corsica | Ajaccio | Listed |
| Madeira | Funchal | Listed |
| Bali | Denpasar | Listed |
| Malta | Valletta | Listed |
| Cyprus | Larnaca | Listed |
| Rhodes, Corfu, Kos, Zakynthos | The island's main town | Needed |
| Santorini | Fira | Needed |
| Singapore, Monaco (city-states) | None: the entry's own position | Listed |

## 12. Changed after the design review, 22 Dec 2026

The review walked eight journeys and reported 15 gaps. One went to the owner (cities with the same name in several countries); 16 of 39 popular destinations checked against the place list are affected. The rest are the agent's calls, made in sections 6a, 6b, 6e and 6f: the departure is never a place; the month updates the panel without a reload; which message may change the month; the brief's fixed text; "New York"; the map after a yes; ignored offers; replies that name a town; unreadable and split dates; cards kept with their place; the sea card's loading; focus after "Try again"; and when cards and counts match or clear.

A second review, before the push, checked the plans against the code. It changed the call estimate in section 5 (from about 48 a day to 40), added the rules for "Kos" and "Victoria", and fixed names and file lists in the plans.
