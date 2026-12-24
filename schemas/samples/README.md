# Sample files

These files are **samples**. They are not real data. Layover never uses them for a real figure: no fare, rate, forecast, advice date or total a traveller sees comes from here.

They exist so that every widget has one example in every state. They feed the backend tests, the sample API endpoints (`GET /v1/sample/trip` and `GET /v1/sample/widgets`), the website's widget gallery and the website's unit tests. No chat route streams them: since PR E1 the chat runs the real workflow (on a scripted model outside production).

- `widgets/<kind>/<state>.json`: one file for each widget kind and state in `WIDGET_STATES` (`backend/src/app/contract/widgets/__init__.py`). The file name is the state, for example `swapped.json`. The widget's own `state` field can differ: `swapped` is a `filled` comparison with one swapped card.
- `sources/dining/<state>.json`: samples of the dining source contract, `DiningResult` (`backend/src/app/contract/dining.py`, #304), outside the widget union until the card is designed. Venue names are made up ("Sample ..."), as are the FHRS IDs and the York and Lisbon positions; none is real data. `filled` shows a rated venue, an unrated one and a real rating of "0" with no date; `filled_abroad` shows `not_in_scheme`.
- `sources/sights/<state>.json`, `sources/events/<state>.json` and `explore/<place>.json`: samples of the Explore contract (`backend/src/app/contract/explore.py`, #326). Every name, Wikidata ID, link and price in them is made up ("Sample ...", `example.com`); the Lisbon and York place entries (QID, name, country, position) are the values in `backend/src/app/data/places.json`. `explore/york.json` shows one source failing (sights unavailable, dining filled). Events are sample data only: no Ticketmaster call is made before P6c, so `events` is `null` in the explore samples.
- `chat/<name>.json`: one sample run of the streamed chat (AG-UI events from `RUN_STARTED` to `RUN_FINISHED` or `RUN_ERROR`), written as `{"is_sample": true, "events": [...]}`. Load with `app.contract.samples` (`sample_chat_names(root)`, `load_sample_chat(root, name)`). A reply's text comes before its widgets in every run, as in the live stream and in a reloaded trip (#182; `test_samples_send_text_before_widgets`). The widgets inside reuse the widget samples above; the messages are written for these samples, and the figures are the boards' ("The brief", "Web results", "Vague and unclear messages" in `sample-data.md`). `clarifying.json` is text only: the reply is Layover's own question for "Lisbon or Porto?" (#453), not the board's line; `departure-choices.json` shows the `choices` widget ("Several airports" in `sample-data.md`); its "Any London airport" group is a sample group: the real groups come from Wikidata and are kept in `backend/src/app/data/uk_airports.json` (register, 30 Nov 2026; the real London group also holds Southend). The runs that start a trip (`brief-first-message`, `clarifying`, `departure-choices`) carry the `trip_created` event (AG-UI's `CUSTOM`) after `RUN_STARTED`; `declined` does not, because a declined first message creates no trip. `new-trip-run-error` is a first message that fails after its trip was created, in the order a real run sends: the classify step, `trip_created`, then `RUN_ERROR` (the website keeps the trip and offers "Try again" on it). `web-search-error` is a web search that fails (Tavily timed out or answered with an error): after the classify step, the search step starts, then `RUN_ERROR`, and no reply is saved, so the website's "Try again" runs the search again (Codex round 4 on #200).
- `trip/sample-lisbon.json`: the sample Lisbon trip, with `is_sample` set to `true`.

Load them with `app.contract.samples` (`load_sample_trip(root)`, `load_sample_widgets(root)`), passing the folder. The API gets the folder from the `SAMPLES_DIR` setting; it defaults to this folder.

## Where each value comes from

Every value is copied from [`docs/design/boards/sample-data.md`](../../docs/design/boards/sample-data.md) and the design boards that use it. Apart from the values the notes below call out (the step 3 samples, made-up map coordinates, the `fare_list` empty age and the made-up fares, holidays, times and journeys), nothing here was typed fresh. Dates are the boards' sample dates: "today" is 18 Nov 2026, and an age of "3 days old" is a `captured_at` of 15 Nov 2026 at 09:00 UTC.

| Samples | Section of `sample-data.md` |
|---|---|
| `brief_summary`, the trip's brief | "The brief" |
| `choices` | "Several airports (the `choices` widget)"; the `captured_at` and `data_date` of 15 Nov 2026 are made-up sample dates |
| `comparison_table`, `fare_card`, `cost_estimate`, the cards' weather | "The three places", "Comparison card labels", "Widget gallery: journey widgets" |
| `cost_estimate` `partial` (fares failed) | "Widget gallery: place widgets" |
| `money`, `daylight`, `climate_chart`, `place_intro`, `advice_card` | "The chosen place: Lisbon" |
| `sea_conditions` | "The three places" (sea temperature) |
| `hotel_list` | "Where you're staying" |
| `itinerary_day` | "Days", "Widget gallery: journey widgets" |
| `booking_approval` | "Booking (sandbox)" |
| `web_results`, `not_known` | "Web results", "Widget gallery: journey widgets" |
| `public_holidays`, `time_difference`, `fare_list`, `transport_route` | "Widget gallery: proposed widgets" |

Notes on values the boards give only in part:

- **Step 3 samples (22 Dec 2026).** The `place_offer` samples use Lisbon's ID, country and position from `places.json`. The `passages` samples are made up ("Sample", `example.com`). The sea temperature's averaging period and the money card's `rate_kind` are sample values. The `daylight` samples hold the times Layover calculates for Lisbon (`app.sources.daylight`, 15 May 2027: 06:25, 20:42, 857 minutes), labelled Cached with the `astral` release.
- **Cached ages** use the age on the board. A label that covers several lines (known costs, "3 to 4 days old") uses the oldest of them.
- The `fare_list` `empty` sample's "3 days old" is a sample value the boards don't give. It matches the Faro row's age.
- **Wikivoyage "page edited March 2026"** gives a month and no day on the boards, so `page_edited` holds the month only (`2026-03`) and no sample invents a day.
- **Sample coordinates.** The `map` samples use made-up coordinates with the source name **"Sample"**, and the map is **not** part of the sample trip. The position fields on the other widgets use sourced values: places and stops are the Wikidata values in `sample-data.md` ("Map positions"), and airports are the OurAirports values in `sample-data.md` (the second table under "Map positions", read 11 Dec 2026); the Wikidata airport rows above it are for the boards and differ in the 3rd decimal. Stops are rounded to 5 decimal places. The hotels in that table are made up, so the hotel samples carry no position: a made-up position cannot take a real source label.
- **Fares, holidays, times and journeys** in `fare_list`, `public_holidays`, `time_difference` and `transport_route` are made up for the boards, as `sample-data.md` says. The two holiday rows are named "Sample holiday". The release date `2026-11-01` is the boards' "sample date".
- **Same data twice.** Where a state has no separate board (for example `time_difference` `filled` and `same_time`, or `comparison_table` `not_known`, which is the board's "Filled, with a Not known row"), the files differ only where the state needs it.

## Rounding working for `MoneyEstimate.shown`

Every estimate has an `exact` value and a `shown` value. `shown` is the exact value rounded to the nearest £10, half up. The working is below. The rounding function comes later and is tested against these figures. Money is in pence, so £782 is 78200.

| Estimate | Exact working | Exact | Rounded to the nearest £10, half up | Shown |
|---|---|---|---|---|
| Lisbon known costs | £192 + £350 + £240 = £782 | 78200 | £782 is between £780 and £790, and nearer £780 | 78000 |
| Lisbon gap to the £800 budget | £800 − £782 = £18 (under) | 1800 | £18 is between £10 and £20, and nearer £20 | 2000 |
| Valencia known costs | £168 + £220 = £388 | 38800 | £388 is between £380 and £390, and nearer £390 | 39000 |
| Valletta known costs | £242 + £400 + £260 = £902 | 90200 | £902 is between £900 and £910, and nearer £900 | 90000 |
| Valletta gap to the £800 budget | £902 − £800 = £102 (over) | 10200 | £102 is between £100 and £110, and nearer £100 | 10000 |
| Lisbon known costs, fares failed | £350 + £240 = £590 | 59000 | already a whole ten | 59000 |

The lines are already whole tens, so their `shown` equals their `exact`: stay £70 × 5 = £350 (35000), £80 × 5 = £400 (40000), meals £12 × 2 × 5 × 2 = £240 (24000), £11 × 2 × 5 × 2 = £220 (22000), £13 × 2 × 5 × 2 = £260 (26000). Flights are exact cached fares, so they carry `is_estimate: false` with equal `exact` and `shown`: £96 × 2 = £192 (19200), £84 × 2 = £168 (16800), £121 × 2 = £242 (24200). Every other estimate above, including each known-costs total, is `is_estimate: true`.

The money conversion is not an estimate: £500 × 1.15 = €575 (50000 pence, 57500 cents).

## The `web_results` label

The `web_results` samples (the widget file and `chat/web-results.json`) carry the status `web_search`, the fifth label that [decision 0017](../../docs/decisions/0017-web-search-label.md) added to 0011 rule 2 on 3 Dec 2026. It is shown as "From a web search, not checked by Layover" with the retrieval date (`captured_at`), and only `web_results` may use it. Until then the samples carried `live` as a marked gap; a trip saved with that old label is read as `web_search`.
