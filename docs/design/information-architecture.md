# Information architecture: Layover

Status: approved by the owner on 19 Nov 2026 ("Approve (Recommended)", prompt window). Issue [#25](https://github.com/olaheavy-dev/layover/issues/25). Amended on 20 Nov 2026 for the boards ([#31](https://github.com/olaheavy-dev/layover/issues/31)): one section order for the itinerary-only trip, and one place for pinned answers. Amended on 29 Nov 2026 for the map-first trip ([#165](https://github.com/olaheavy-dev/layover/issues/165); the owner's reason: "this design is much better"): the trip screen opens on a big map, with the trip in a panel over it. Amended on 22 Dec 2026 for build step 3 ([design](../superpowers/specs/2026-12-22-build-step-3-place-and-facts-design.md)): a place joins a trip only after the traveller agrees. It follows the approved [design brief](brief.md) and the [journey spec](../superpowers/specs/2026-11-19-layover-journey-design.md).

The owner's answers here come from prompt windows on 19 Nov 2026. They are quoted as chosen. The agent's own proposals are marked **(agent's call)**.

## Site map

| Screen | URL | Who sees it |
|---|---|---|
| Welcome and new trip | `/` | Every visitor. The studio with the message box and the map |
| Working trip | `/trip/{trip_id}` | Only the traveller who has the link. Chat and canvas |
| Shared trip | `/s/{share_id}` | Anyone with the link. The canvas only, as a frozen, read-only copy |
| How Layover works | `/how-it-works` | Every visitor, and recruiters in particular |
| Explore | `/explore`, `/explore/{place}` | Every visitor. The landing (search, Near me, four places) and a place page: dining and sights on a map, with each source labelled (Page 6, P6b; events follow in P6c) |
| Privacy | `/privacy` | Every visitor. What Layover keeps and sends, as the code does today (#48, #297). Linked from the footer of `/`, `/explore` and `/privacy` and from "Near me" |
| Link not found or expired | Shown at the requested URL | A visitor whose link is wrong, or whose link has passed its time limit |
| Limit reached | A state of `/` and `/trip/{trip_id}`, not a page | A visitor who has reached the limit per visitor or the cost cap (spec §5c) |

Both `trip_id` and `share_id` are long random values that are hard to guess. The owner chose "Working + shared links (Recommended)". A working link lets the traveller reload the page and continue planning. "Share trip" makes a separate frozen copy at its own link, so a friend cannot change the trip or use the traveller's limit.

What each link stores:

- Working trip: the chat and the trip state, on the server, so that a reload can continue the trip. This changes the agent's call in spec §8, item 2, which said that the chat transcript is not kept. The spec now has a note about this.
- Shared trip: the frozen canvas only, with no chat, as the spec says.
- How long each is kept is an open decision for the owner (see the open questions below).

## Navigation model

- Primary navigation: none in the usual sense. Layover has one main task, so each page has a light header: the working trip's holds the logo (a link to `/`), the trip name, "Share trip" and "New trip" (How it works is in the map controls from 1280 px); the shared trip's holds the logo, the "Shared trip, as of" badge, "How it works" and "Plan your own trip"; How it works and the not-found page use the studio header (`SiteHeader`) with the logo and the `Plan | Explore` switcher, with nothing marked current: How it works ends it with "Plan a trip", and the not-found page with "How it works".
- Secondary navigation: the section index at the top of the trip panel. The owner chose "One scroll + section index (Recommended)". Sections stack in journey order, and a small sticky index jumps between them: Brief, Compare, the chosen place, Stay, Days, Booking. "Getting there" is the part of the chosen place that holds the fares and the arc; the boards show it as the label above the `fare_card`, not as an index entry **(agent's call)**. A section appears in the index only when it has content. The current section is bold and underlined, so colour is never the only cue.
- The map and the index (29 Nov 2026): the map follows the section the traveller scrolls to or selects, as the table under "The map for each section" says. It never moves when new content arrives, and panning by hand pauses the following until the next selection. Agreeing to a place counts as a selection, so the map then moves to that place (22 Dec 2026).
- Utility navigation: "How it works", a small "Privacy" link in the footer of `/` (at the end of the studio column from 1280 px, below the map card on a phone or tablet), `/explore` and `/privacy` (owner, 14 Dec 2026: "Footer link"), and "New trip", which starts again at `/` after a confirmation inside the page.
- Phone and tablet, below 1280 px (owner: "1280 px (Recommended)", 29 Nov 2026; it was 1024 px **(agent's call)** before): two tabs, Chat and Trip. The Trip tab is the map, with the trip in a sheet over it (see "The phone sheet"). It shows a labelled badge, such as "3 new", when new content arrives. Once a trip exists, a trip strip sits above the message input on the Chat tab, with the place photo, the trip name, what is ready (for example "5 facts ready") and "View trip" (owner: "Trip strip + cards (Recommended)", 20 Nov 2026). The section index scrolls sideways at the top of the Trip tab.
- Desktop, from 1280 px: the chat column on the left, then the map, with the trip panel (26rem wide) floating over the left of the map. The chat and the panel scroll on their own. × closes the panel and leaves the map, and "Open your trip" opens it again; focus moves between the two (owner: "Open, can be closed (Recommended)").

## Content hierarchy

### Welcome and new trip (`/`)

1. One question and the message input. The traveller can start typing at once.
2. Four example prompts, one for each main intent. One is for a traveller who does not know where to go (benchmark rule 9).
3. Beside the chat (below it on a phone): the OpenFreeMap map with a summary card that says what will appear there. No illustration (Page 1 review v2, 13 Dec 2026). On a phone there is no empty Trip tab before a trip exists.
4. One short line about honesty: every figure shows its source and age.
5. A link to "How Layover works".

### Working trip (`/trip/{trip_id}`)

The chat column holds:

1. Messages, newest at the bottom.
2. One tool step line for each tool call.
3. Answers to side questions, inline.
4. The message input, always visible.

The canvas is the map with the trip panel over it. The panel holds these sections, in journey order. Earlier sections fold to a short row when the traveller moves on:

1. Brief: the `brief_summary` widget, with Edit.
2. Compare: the `comparison_table` widget. After the pick, it folds to a row such as "Compared 3 places: you chose Lisbon".
3. The chosen place: photo and name first, then the key facts on the first screen (benchmark rule 10). "Getting there" (the `fare_card` and its strip, with the airport arc on the map) comes first. The order is `fare_card`, `cost_estimate`, `advice_card`, `climate_chart`, `money`, then `sea_conditions`, `daylight` and `place_intro`. There is no `map` widget in this order: the map is the base of the screen, behind the panel. The places of `public_holidays` and `time_difference` (proposed for #26) in this order are set in the build step 3 plan.
4. Stay: the `hotel_list` widget. The chosen hotel becomes the base for the days.
5. Days: one `itinerary_day` widget for each day, built from the chosen hotel (spec §5, step 5).
6. Booking: the `booking_approval` widget, with the sandbox label.

Pinned answers: side answers that the traveller adds with "Add to trip" go at the end of the chosen place section, under the heading "Added from the chat". They have no index entry of their own, because they belong to the place **(agent's call, 20 Nov 2026, #31)**.

One-figure facts are rows in the panel (owner: "Rows (Recommended)"): `cost_estimate`, `advice_card`, `money`, `daylight` and the weather headline. Rich widgets keep their structure without the card frame (agent's call).

### The map for each section

The map is the base of the trip screen. It follows the panel (spec, Rules 5 and 9, "Which arc is drawn"):

| Section | What the map shows |
|---|---|
| Brief | The whole map of the first view. With a departure airport, no place yet, nothing is drawn |
| Compare | Photo pins for the three compared places. With an airport, three arcs of equal weight. With no airport, no arc |
| The chosen place, including "Getting there" | The map opens on the place, with one photo pin. After the choice, the chosen arc is solid and the others are faint. "Getting there" (see the chosen place above) is the airport arc, with its code and the caption that the line is not the flight path. With several airports ("Any London airport"), one arc from the airport of the cheapest cached fare shown, labelled with its code; the others are listed in the panel. The camera frames the place, its arc, the faint arcs and the compared places beside it, so every mark drawn is in view and none falls under the map's caption or credit (follows the Page 2 review, `docs/design/reviews/working-trip/review.md`, which draws the arc in view with the chosen pin) |
| Stay | The hotel as an icon pin. When the hotel is skipped, a centre pin |
| Days | Numbered pins for the stops, and a route line for each day with two or more stops, with the caption "the order of the stops, not a walking route". A stop with no coordinates is listed but not pinned, with a line saying so |
| Booking | The map stays on the place |

When the map can't load, the list of places with links stays, and the arc and the routes are given as text in the panel (spec, Rule 10).

The order of the key facts is the agent's call. Cost and fares come first because the brief has a budget, and FCDO advice comes next because it can stop a trip.

### Shared trip (`/s/{share_id}`)

1. A frameless header: the Layover logo and a badge "Shared trip, as of {date}" (just "Shared trip" when the copy has no date), How it works, and the page's one "Plan your own trip" link to `/`. There is no second one in the body.
2. A masthead: the trip's name as the page's one heading over the place's photo (the sample trip only, until the photo source is chosen; a real shared trip shows the title band with no empty frame), with the place line and its source label, and beside it a fixed map of the hotel and Day 1's stops, with the home airport arc, an "Explore {place}" link to `/explore` and the map's credit.
3. A frozen notice ("This is a copy of a trip, frozen on {date}. Fares and advice can change after that date, so check each source before you plan around it.") with the brief's chips.
4. A sticky section index (the place, Stay, Days, Compare; no Brief entry, because the brief is in the notice) and the dossier: from 1024 px two columns, the place's key facts on the left and the stay, the days and the compared places on the right. It is read only, with no chat and no input, and no Booking.
5. Each fare and advice date stays as it was when the trip was shared, with its "as of" date.

Page 3 design: [the review](reviews/shared-trip/review.md); owner's answers S1 (index order) and C1 (keep the shipped sentences), 14 Dec 2026.

Budget and travellers on a shared trip: the "Share trip" step has a tick box "Include my budget and who's travelling", off by default. Without it, the shared copy leaves out the budget and traveller chips and every "under/over your budget" line (owner: "Ask when sharing", 20 Nov 2026).

The shared map: the owner first chose "Hide them by default (Recommended)" and then reversed it on 29 Nov 2026: "we should not be hiding this they are sharing for a purpose", choosing "Show on map and in text (Recommended)". The shared trip shows the home airport arc and the hotel pin, and names the airport and the hotel in the text, like the traveller's own view. The tick box covers only the budget and who is travelling. On Page 3 the banner map draws the arc but is framed on the city, the hotel and Day 1's stops, so the arc's far end, Manchester, is off the edge; the camera frames the hotel, Day 1's stops and the arrival airport, so the arc enters from the top edge (owner, 15 Dec 2026: "Arc, framed on the city (Recommended)").

### How Layover works (`/how-it-works`)

The owner chose "Yes, one page (Recommended)":

1. What Layover does, in two sentences.
2. The agent team as a diagram: the supervisor, the brief agent, the three research agents, the itinerary agent and booking ([0012](../decisions/0012-agent-team.md)).
3. The integrity rules in plain words ([0011](../decisions/0011-product-integrity-rules.md)).
4. The data sources, with their terms.
5. The evaluation score, with the size of its trip set, and the team against the single-agent baseline. Until scores exist, the page says "no evaluation results yet". *(Changed 26 Dec 2026: the footer now reads "Layover's evaluation results are not shown here yet.", because an evaluation has run; and the page now says "confirm your brief before Layover plans your trip", because questions and a chosen place are looked up at once.)*
6. A link to the GitHub repository.

## User flows

### Plan a trip (`plan_trip`)

1. The traveller lands on `/` and types a request, or taps an example prompt.
2. Layover makes a working trip and moves to `/trip/{trip_id}`.
3. The brief agent asks for what is missing, then shows the `brief_summary` widget.
   - If the traveller edits a chip, the summary updates, and nothing is searched yet.
   - If the traveller confirms it, the comparison starts.
4. The Compare section shows three loading place cards. Each card fills in as its research agent finishes.
   - If one agent fails, its card shows the error state with "Try again". The other two cards stay.
     *Update, 11 Dec 2026 (#203): the failed card has no "Try again" yet; the real retry is #275.*
   - If a place has too little data for a row, that row says "not known".
5. The traveller chooses a place, or swaps one for a place of their own.
6. The canvas adds the chosen place, then the Stay section.
   - If the traveller picks a hotel, the Days section is built from it.
   - If the traveller skips the hotel, the days start from the centre of the place and say so **(agent's call)**.
   - If the traveller changes the hotel later, the days are rebuilt from the new base **(agent's call)**.
7. The traveller opens "Try booking". If the brief has only a month, Layover first asks which dates to fly and never picks them **(agent's call, 20 Nov 2026)**. The `booking_approval` widget then waits for approval.
   - If the traveller approves, the sandbox order runs, and the widget shows the sandbox result.
   - If the traveller declines, nothing is ordered.
8. The traveller presses "Share trip" and copies the `/s/{share_id}` link.

### The first message

**(Agent's call)** Layover makes a working trip at the first message of any intent except `not_travel`, so that a reload keeps the chat. The canvas stays empty until a widget joins it. A `not_travel` message makes no trip. Every message counts towards the limit per visitor, because the limit protects model spending (spec §5c).

### A side question (`destination_facts`, `fares_and_transport`)

1. The traveller asks a question in the chat, for example "Do I need a visa for Turkey?".
2. The answer widget appears inline in the chat, with its source and age. The owner chose "Chat, with 'Add to trip' (Recommended)".
3. If the answer is about the trip's place, the widget offers "Add to trip". The widget then also appears in the canvas, under that place. If the trip has no place yet, the widget does not offer "Add to trip". If the canvas already holds that widget, the answer says "Already in your trip · View" instead, so nothing shows twice (owner, 20 Nov 2026).

### Itinerary only (`itinerary`)

1. The traveller asks for a plan for a named place, for example "Three days in Porto".
2. Layover makes a working trip with no Compare section. Layover first asks "Plan this trip around Porto?", and the place joins the trip only after a yes (owner, 22 Dec 2026: "Always ask"). The canvas then starts at the place, then Stay and Days, because the days start from the hotel, or from the centre if the traveller skips it (spec §5, step 5). The trip is named by the place alone until the traveller gives dates. The place section shows the introduction and the map at once; fares, costs, weather and daylight appear only after the traveller gives dates or an airport, which Layover offers in the chat (owner, 20 Nov 2026). Money and travel advice need no dates, so they show at once too (22 Dec 2026).

### A travel question that Layover does not support (`unsupported_travel`)

1. The chat shows a `web_results` widget with the label "from a web search, not checked by Layover", and says what Layover can do.
2. If the search finds nothing usable, the chat says "I can't help with that yet". It shows no widget.
3. A web result never offers "Add to trip" **(agent's call)**, because Layover has not checked it.
4. Nothing the traveller typed is ever sent. The search query is built only from one place on Layover's list of places and one topic on its list of topics (`INTENT-05`, [0019](../decisions/0019-web-search-place-and-topic.md)), and the results show the query that was sent. If the question has no listed place or no listed topic, Layover searches nothing and the chat says "I can't help with that yet" **(owner, 4 Dec 2026, [0019](../decisions/0019-web-search-place-and-topic.md): "Checked list of places (Recommended)"; replaces the check for trip details of PR D)**.
5. If the place name exists in more than one country, Layover searches nothing and the chat says "Which country is {name} in? Tell Layover, and it will search for it." A reply of just the country completes the question **(agent's call; wording for the owner's copy review)**. Two cases differ (#287). When the trip's own place is one of the places the name could mean, it is searched with no question **(owner, 24 Dec 2026, [0027](../decisions/0027-web-search-uses-the-trips-place.md): "Use the trip's place (Recommended)")**. A place listed under two countries (Jerusalem) is otherwise asked about with the "Which Jerusalem do you mean?" choices, and the pick runs the search for the topic first asked about.
6. If the question names more than one place, Layover searches nothing and the chat says "Ask about one place at a time, and Layover will search for it." **(agent's call; wording for the owner's copy review)**.

### Vague or unclear messages

1. A trip request with missing details: the brief agent asks for what is missing, one short question at a time, with quick-answer chips where the answers are few (for example the nearest airports). The canvas stays empty until the brief has fields.
2. A message whose meaning is unclear: Layover asks one clarifying question rather than guessing (spec §5a).
3. A place name with more than one match, such as "Valencia": Layover asks "Which Valencia?" and offers the matches as choices. It never guesses (spec §5a, `BRIEF-03`).
4. A side question before any place is chosen: the answer shows in the chat without "Add to trip".

### Not about travel (`not_travel`)

1. The chat declines politely in one line and gives an example of what Layover can do. It shows no widget.

### Limits and errors

- Limit reached: the input turns off and a notice explains the limit and when it resets. The canvas stays readable, and the traveller can still share the trip.
- Lost connection: the message keeps its text, and the chat offers "Try again".
- Link not found or expired: the page says that the link does not work, without saying whether a trip ever existed, and offers "Plan a new trip".

## Naming conventions

| Concept | Label in the interface | Notes |
|---|---|---|
| The whole plan | Trip | Never "itinerary" for the whole thing |
| The traveller's request after confirmation | Your trip, in the Brief section | "Brief" is the section name only |
| The three options | Places | Not "destinations" in copy, which is longer |
| The day plan | Days | Each day is "Day 1", "Day 2" and so on |
| A hotel chosen as the base | Where you're staying | |
| The sandbox booking | Try booking | Always with the label "Sandbox: no real booking or payment" |
| A cached fare | Cached, with its age | The word "Cached" with its age in a tooltip, for example "3 days old" (decision 0011, rule 2, as amended by 0025). This is the interface wording; "found 2 days ago" in decision 0004 is the earlier form. The label for each source is in the [brief](brief.md#source-labels) |
| Missing data | Not known | Never "N/A", "0", "TBC" or a dash |
| A web search answer | From a web search, not checked by Layover | Spec §5a wording |
| The shared copy | Shared trip | With "as of" and a date |
| FCDO advice | FCDO travel advice | Always with "updated" and a date. Never "safe" (decision 0011, rule 6) |

## Component reuse map

| Component | Used on | Differences |
|---|---|---|
| Studio header (`SiteHeader`) | Home, Explore, How it works, Privacy, the not-found page and the error page | No trip name and no "Share trip"; How it works and the recovery pages mark neither Plan nor Explore as current. The working trip has its own header, and the shared trip its own frameless header (Page 3) |
| Canvas, the map and its section index | Working trip, shared trip | Shared: read only, with no Edit, Choose or Add actions; the map is a fixed banner in the masthead, with the home airport arc and the hotel pin (named on the map), framed on the city |
| Rows | The trip panel (one-figure facts) | The chat's compact cards and the shared trip page keep their card look. The cost estimate keeps its source labels on its breakdown lines |
| Widgets | Chat (inline or compact), the trip panel, shared trip | In the panel, rich widgets keep their structure without the card frame. Below 1280 px, a widget that is also on the canvas shows in the chat as a compact card that opens it in the Trip tab. A widget that lives only in the chat (a side answer not added to the trip, or `web_results`) shows in full inline, so that it stays readable without the canvas |
| Source and age label | Every widget | The shared trip adds "as of" with the share date |
| Chat column | Welcome, working trip | Welcome shows the example prompts |
| Trip sheet | Below 1280 px, Trip tab | The trip panel's content in a sheet over the map: peek, half (the start) and full. It never covers the map credit. See "The phone sheet" |
| Illustration | Welcome, empty states, errors, link not found | |

## The phone sheet

Owner: "A. Sheet over the map (Recommended)", 29 Nov 2026. Below 1280 px, the Trip tab is the map, and the trip slides up over it in three heights.

- **Peek:** a slim bar with the trip name and "Open your trip". The map shows nearly in full.
- **Half:** the start height. The section index and the first section show, and the map stays visible above.
- **Full:** the sheet fills the screen. The map is behind it.
- The traveller drags or taps the handle to move between heights, and a button does the same, so a keyboard works. Focus returns between "Open your trip" and × as on a wide screen.
- The camera `padding` frames the view in the visible part of the map above the sheet. The sheet never covers the map credit.
- The map moves only when the traveller scrolls the sheet or selects something, not when new content arrives (the "3 new" badge says it did).

## Content growth

A trip grows to at most one comparison, one place, a few days, one hotel list and one booking, plus pinned answers. A long trip relies on the section index and on folded sections, so it needs no pages or search. The chat grows without limit during a session. It scrolls, and the canvas keeps what matters. The tool steps for one answer fold into one row, such as "4 checks · Show", and "Jump to latest" appears when the traveller scrolls up (owner: "Group steps + jump (Recommended)", 20 Nov 2026). Layover has no list of trips, because it has no accounts.

## URL strategy

- Pattern: short fixed paths (`/`, `/how-it-works`, `/explore`, `/privacy`) and two kinds of link: `/trip/{trip_id}` and `/s/{share_id}`.
- Dynamic segments: only the two random values. The URL never contains a place name, a date, a budget or any traveller detail **(agent's call)**, so a link shows nothing about the trip if it is seen or logged.
- Query parameters: none.
- Section anchors: `#brief`, `#compare`, `#place`, `#stay`, `#days`, `#booking`, so the section index can link to a section.

## Open questions

- **Answered, 20 Nov 2026:** the four answers that had no widget `kind` (local holidays, the time difference, fares "to anywhere" and TfL journeys) now have proposed kinds `public_holidays`, `time_difference`, `fare_list` and `transport_route`, chosen by the owner ([register](../decisions/README.md#register)), with evaluation cases `WIDGET-17` to `WIDGET-20`; build step 1 fixes their schemas ([#26](https://github.com/olaheavy-dev/layover/issues/26)).

- How long working and shared links last. This was already open in spec §8, item 2, and it now applies to both kinds of link. A working link keeps the chat, so it holds more personal data than a shared link. The owner decides this before the build plan for trip links.
