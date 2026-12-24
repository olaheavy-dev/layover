# Build step 3, wave 1: a trip's place and its facts. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This is an unattended ticket batch ([0015](../../decisions/0015-unattended-ticket-batches.md), [0021](../../decisions/0021-batches-two-in-parallel.md), [0024](../../decisions/0024-three-builds-on-the-mac.md)): one subagent, worktree and branch per PR.

**Goal:** A traveller agrees a place in the chat, the trip panel and map fill with sourced facts about it, and a research agent answers questions about a place.

**Architecture:** The chat run saves the place after a yes. The website then calls a facts route, where tested code runs every fact source at once and streams each card; no model is called. Questions go to one MAF agent whose tools, on Layover's own MCP server, call the same fact sources.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy and Alembic, PostgreSQL, Microsoft Agent Framework, `mcp`, `httpx`; Next.js, Vitest, Playwright. New: `astral` 3.2, `timezonefinder` 9.2.0, `tzdata` 2026.6.

**Spec:** [2026-12-22-build-step-3-place-and-facts-design.md](../specs/2026-12-22-build-step-3-place-and-facts-design.md). Wave 2: [its own plan](2026-12-22-build-step-3-wave-2.md).

## Global Constraints

- Decision 0011 applies to every value: labelled, sourced, never invented, missing never zero, no model arithmetic, never "safe".
- A place joins a trip only after a yes to an open offer. No other path writes it.
- New packages in this wave: `astral` 3.2, `timezonefinder` 9.2.0 and `tzdata` 2026.6 only (the last approved on 22 Dec 2026, during the build). Each gets its `third-party.md` entry in the PR that adds it.
- Every figure is test-first (`test-first` skill): "Working:" and "Source:" in each test, and its file added to `NUMERIC_TEST_FILES` in `tools/check_numeric_tests.py`.
- Live calls are marked `live`. The merge check reads `backend/tests/recorded/<provider>/`.
- Keep the owner's exact words: "Plan this trip around Lisbon?", "Yes, use Lisbon", "Not yet", "Change this trip from Lisbon to Porto?", "Yes, change to Porto", "Keep Lisbon", "Which Barcelona should this trip be about?", "Your trip is now about Lisbon.", "Tell Layover when you would go to see the weather, daylight and holidays."
- Other new wording goes in the PR under "For the copy review".
- The new route is closed in production (503), as chat is.
- No traveller words, trip ID or key in any log or outside call. Outside calls carry a position, dates, a currency code or a place's page title only.
- British spelling; no attribution lines; push only as `git push origin <branch>`; never force-push.
- `make check-fast` before each push. UI PRs add before-and-after screenshots and a `visual-reviewer` pass.
- Each PR moves its board card and updates `backlog.md` and `status.md`.

## Review Focus

1. "What may I need in Lisbon?" and "We march around cities": "may" and "march" are verbs here, so no month is read (PR 2).
2. A plain "yes" when an offer has just been answered, or when the brief's summary is the latest question: it answers only the latest question and never sets a place by accident (PR 2).
3. The traveller changes from Lisbon to Porto while Lisbon's facts are still arriving: no Lisbon card appears under Porto (PRs 3 and 4).
4. A January or December trip: the three months cross a year, and each month still averages 1991 to 2020 (PR 5).
5. A place where the sun does not rise or set that day (Tromsø in June or December): the card says so, with no times and no error (PR 3).

## Files and who owns them

| Path | Responsibility | PR |
|---|---|---|
| `backend/src/app/contract/place.py`, `facts.py`, `widgets/place_offer.py`, `widgets/passages.py` | The new contract | 1 |
| `backend/src/app/data/trip_islands.json`, `country_codes.json` | The reviewed island list; ISO country codes | 1 |
| `backend/src/app/tools/place_match.py` | Words to one listed place, several, or none | 2 |
| `backend/src/app/brief/travel_time.py` | The brief's "when" to a month and day | 1 |
| `backend/src/app/chat/offer.py` | When to offer, and reading the answer | 2 |
| `backend/src/app/facts/` | The registry, the gathering service, and `kinds/`: one module for each fact | 3 |
| `backend/src/app/sources/<name>.py` | One adapter for each outside source | 3, 5, 6 |
| `backend/src/app/agents/research.py`, `sentences.py` | The research agent and the sentences code writes from its cards | 7 |
| `frontend/src/lib/facts.ts`, `components/trip/useTripFacts.ts`, `components/widgets/PlaceOffer.tsx` | The offer and the filling panel | 4 |

## Lanes

PR 1 merges first, alone. Then PRs 2, 3 and 4 build at once. PRs 5 and 6 start once PR 3 has merged, and may build together: PR 3 leaves each fact its own module, so they share no code file. PR 7 is last. Only PR 4 and PR 7 regenerate screenshots, so the two never overlap. After each merge, the open PRs merge `main` in, rerun `make check-fast` and get a fresh `@codex review`.

---

### PR 1: the contract, storage and documents (#429)

**Files:**
- Create: the four contract files and two data files above; `tools/refresh_trip_islands.py`, `tools/refresh_country_codes.py` with tests; one Alembic migration
- Modify: `contract/widgets/{choices,sea_conditions,money,daylight,climate_chart,time_difference,not_known,__init__}.py`, `contract/common.py` (`NO_OUTSIDE_SOURCE` gains `place_offer`), `contract/chat.py`, `trips/models.py`, `trips/store.py`, `api/trips.py`, samples, exported `schemas/`, `frontend/src/lib/api/schema.d.ts`
- Test: `backend/tests/contract/test_place.py`, `test_facts.py`, `test_widgets.py`; `backend/tests/test_trips_store.py`

**Interfaces, produced for every later PR:**

```python
class FactsPoint(Part):      # the point the figures are for, when it is not the place itself
    name: str; position: GeoPoint
class TripPlace(Part):
    id: str; name: str; country: str; country_code: str | None  # Wikidata ID; ISO alpha-2
    kind: Literal["town", "island", "country", "region"]        # only a town or island can be a trip's place
    position: GeoPoint | None; facts_at: FactsPoint | None
class PlaceOffer(WidgetBase):
    kind: Literal["place_offer"]; place: TripPlace; replaces: str | None
    question: str; yes_label: str; no_label: str
class PlaceRef(Part): id: str; country: str      # `about: PlaceRef | None = None` on every fact widget and `passages`
class Passage(Part):
    id: str; licence: str; licence_url: HttpUrl
    heading: str; text: str; url: HttpUrl; source_name: str; updated_on: date
class Passages(WidgetBase):
    kind: Literal["passages"]; place: str; passages: list[Passage]

FactKind = Literal["map", "place_intro", "climate_chart", "sea_conditions", "daylight",
                   "time_difference", "public_holidays", "money", "advice_card"]
class FactReady(BaseModel):  type: Literal["fact"]; place_id: str; widget: Widget
class FactAbsent(BaseModel): type: Literal["absent"]; place_id: str; kind: FactKind
class FactsStart(BaseModel): type: Literal["start"]; place_id: str; month_key: str | None; kinds: list[FactKind]   # never sea_conditions
class FactsDone(BaseModel):  type: Literal["done"]; place_id: str
FactEvent = FactsStart | FactReady | FactAbsent | FactsDone          # discriminated on `type`
class FactsRequest(BaseModel): retry: FactKind | None = None

class TripUpdateValue(BaseModel): place: TripPlace | None; name: str | None; month_key: str | None   # CUSTOM event "trip_update"; all three always sent

# sources/country_codes.py: the place's own ISO code first, else its country's (`country` is the name, as TripPlace.country)
def country_code_for(place_id: str, country: str) -> str | None
class WorkingTrip: ...existing...; place: TripPlace | None; name: str | None; month_key: str | None; facts: list[Widget]

# travel_time.py
@dataclass(frozen=True)
class TravelTime: year: int; month: int; day: date; last_day: date | None; dates_set: bool
def travel_time(when: str | None, today: date) -> TravelTime | None
```

- `TripUpdateValue` is the trip's full current state: its own fields are camelCase and all three are always present, with an explicit null for one that is not set, so a cleared month is said. The place inside it keeps snake_case, as widgets do. City-states have the kind `town`.
- PR 2 builds a `TripPlace.country_code` with `country_code_for`. `country_codes.json` also holds `own`: the places whose code is not their country's (Hong Kong, Greenland, Curaçao, and towns in Puerto Rico and other territories), from Wikidata P297.
- `month_key` is `TravelTime` as text ("2027-05", or "2027-05-12/2027-05-17" with dates), and null when no month can be read.
- Changed widgets: `Choices.sets_place: bool = False` (true when a pick is the yes); `PublicHolidays.end_year` and `end_month`, both or neither, for dates that touch later months; `ChoiceOption.place: TripPlace | None` (option labels are unique; when `sets_place` is false, all options carry a place or none do; when it is true, there are at most seven places and exactly one option, "Not yet", without one); `SeaConditions.averages_period: str | None`, required when `sea_temp_c` is set; `Money.rate_kind: Literal["official", "average"] | None`, required when `rate` is set; `Daylight.sun: Literal["rises", "always_up", "always_down"] = "rises"`, with no times allowed for the last two, and `credit_url` removed; `measured_at: str | None` on `climate_chart`, `sea_conditions`, `daylight` and `time_difference`; `NotKnown.link: HttpUrl | None`, limited to `https://www.gov.uk/foreign-travel-advice`.
- Storage: `trips.place` (JSONB, nullable) and `trips.declined_places` (JSONB list of IDs); `trips.open_question` (null or `"place"`); `trip_facts(trip_id, place_id, kind, params, widget, fetched_at)`, primary key `(trip_id, place_id, kind)`, where a null `widget` means the fact does not apply; `trip_pins.place_id` and `place_name`. A pin never moves: its key is trip, `message_seq`, `widget_index` and place (`place_id` is `""` in the table for no place, null in the API), so a card can be pinned under each of two places; pinning again under the same place changes nothing. Once the trip has a place, an `advice_card` can be pinned only when its `about.country` is the place's `country`, and any other card of a kind that has `about` only when its `about.id` is the place's `id`; such a card with no `about` cannot be pinned (no kind is exempt). With no trip place, no `about` is checked. The check runs on every pin request, repeated or not, under the trip's lock. So every producer of these cards sets `about`.
- Store functions: `set_place(session, trip_id, place)`, `decline_place(session, trip_id, place_id)`, `set_open_question(session, trip_id, question)`, `save_fact(session, trip_id, place_id, kind, params, widget)`, `load_facts(session, trip_id, place_id) -> list[StoredFact]`. `Pin` gains `place_id` and `place_name`, and `_pins` returns every pin, so a reload still knows "Saved with Lisbon"; the website shows in the panel only those for the trip's place or with none, and shows one card once when both a pin with no place and a pin for the trip's place point at it. `save_fact` refuses a card of another kind, and `FactReady` a card that is not a fact; both refuse a card whose `about` is missing or whose `about.id` is not the `place_id` it is saved or sent under, `advice_card` included. A saved place that no longer reads counts as none. `WorkingTrip.facts` leaves out a dated fact whose `params` are not the trip's current `month_key`. `UNPINNABLE_KINDS` gains `place_offer`; `passages` can be pinned. None of them commits.

- [ ] **Step 1: Write the failing contract tests**, one per rule above. `test_a_sea_temperature_needs_its_period`, `test_a_rate_needs_its_kind`, `test_no_times_when_the_sun_stays_up_or_down`, `test_place_choices_all_carry_a_place`, `test_choice_labels_are_unique`, `test_not_known_links_only_to_travel_advice`, `test_a_passage_needs_its_link_and_date`; each asserts `ValidationError` on the bad value and success on the good one.
- [ ] **Step 2: Write the failing store tests.** `test_pins_and_facts_come_back_with_their_place`: set Lisbon, pin a card, save a fact; set Porto, assert no facts, and the pin still names Lisbon; set Lisbon again, assert the fact returns. `test_facts_for_an_old_month_are_left_out`. `test_an_offer_cannot_be_pinned`. `test_a_working_trip_with_no_place_reads_as_before`.
- [ ] **Step 3: Run** `uv run pytest tests/contract tests/test_trips_store.py` in `backend/`. Expected: FAIL (names not defined).
- [ ] **Step 4: Write the failing month tests** in `tests/brief/test_travel_time.py` (`today` is 22 Dec 2026). `"May 2027"` gives May 2027, day 15, `dates_set=False`; `"mid May"` the same; `"12 to 17 May"` gives 12 May 2027, `dates_set=True`; `"December"` gives December 2026; `"3 December"` gives 3 Dec 2027; `"28 May to 4 June"` gives 28 May with `last_day` 4 June; `"May or June"` gives May; `"sometime warm"`, `"next summer"`, `"What may I need?"` and `"We march around cities"` give `None`; `"31 June"` gives June, day 15, `dates_set=False`.
- [ ] **Step 5: Implement** the models, `travel_time`, the migration (with its downgrade) and the store functions. Export the schemas and the website's types. Add a filled, empty and error sample for each new or changed widget.
- [ ] **Step 6: Build the data files with refresh tools**, never by hand. `trip_islands.json`: the 22 rows in the spec's section 11, each `{island_id, island_position, town_id | null, town_name, town_position, source, island_retrieved, town_retrieved}`; both positions come from `places.json` where listed, else Wikidata (CC0). `country_codes.json`: Wikidata country ID to ISO alpha-2 (property P297). Tests: `test_every_island_is_in_the_place_list`, `test_every_island_and_its_town_have_a_position` (Kos and Zakynthos have none in `places.json`), `test_every_country_has_a_code_or_is_listed_as_without`.
- [ ] **Step 7: Check the documents.** The design's own pull request (#439) already updated the reference documents. Change one only if the code you wrote makes it wrong.
- [ ] **Step 8: Run** `make check`. Expected: exit 0. Commit.

### PR 2: choosing and changing the place (#430)

**Files:**
- Create: `tools/place_match.py`, `chat/offer.py`
- Modify: `tools/search_query.py` (its matching moves to `place_match`, behaviour unchanged), `agents/classifier.py` and `prompts/classifier.md` (places kept for `plan_trip`, `itinerary`, `destination_facts`), `agents/supervisor.py`, `agents/brief.py` (`SUMMARY_TEXT` and `CONFIRMED_TEXT` for a trip with a place), `chat/run.py`, `api/trips.py`, `llm/maf/scripted_replies.json`
- Test: `backend/tests/tools/test_place_match.py`, `tests/agents/test_supervisor.py`, `tests/api/` chat tests

**Interfaces:**

```python
# place_match.py
class OnePlace: place: Place
class SeveralPlaces: places: tuple[Place, ...]      # 2 to 7, each choosable
class TooManyPlaces: name: str                     # 8 or more ("Victoria"): ask for the country too
class NoPlace: reason: Literal["none", "unknown"]    # two named places give SeveralPlaces
def match(asks: Sequence[PlaceAsk]) -> OnePlace | SeveralPlaces | TooManyPlaces | NoPlace
def about_place(place: Place) -> TripPlace          # any listed place, for questions; `kind` says what it is
def trip_place(place: Place) -> TripPlace | None    # None: a country or region that can't be a trip's place

# offer.py
def offer_for(place: TripPlace, current: TripPlace | None) -> PlaceOffer
def should_offer(place, current, declined: Sequence[str], intent: Intent) -> bool
def pending_offer(messages: Sequence[StoredMessage]) -> PlaceOffer | None   # the latest reply only
def which_place(places: Sequence[TripPlace], sets_place: bool) -> Choices    # ends with "Not yet" when sets_place
def read_answer(text: str, offer: PlaceOffer) -> Answer | None    # Answer(kind: "yes" | "no", rest: str | None)
def trip_name(place: TripPlace, when: TravelTime | None) -> str             # "Lisbon", "Lisbon, May 2027"
```

- [ ] **Step 1: Write the failing match tests.** "Lisbon, Portugal" gives one place; "Barcelona" gives three; "Lisbon or Porto" gives both; "New York" gives the city; "Bali" lists Indonesia's Bali once; "Kos" gives the island, not Kosovo (a name on the island list beats a country's alias); every other island on the list matches by its bare name or is among the choices; "Victoria" gives `TooManyPlaces`; "Positano" gives `unknown`; "Tuscany" and "Portugal" match but `trip_place` is `None`; "Madeira" gives a `TripPlace` with `facts_at.name == "Funchal"`; "Malta" gives `facts_at.name == "Valletta"`; "Singapore" has `facts_at is None`. Every existing `test_search_query.py` test passes unchanged.
- [ ] **Step 2: Write the failing supervisor and run tests:**
  - `test_a_planning_message_with_a_place_gets_the_offer`: the brief's fields are kept, the reply has the offer and not the brief's next question;
  - `test_yes_saves_the_place_and_asks_the_next_brief_question`, with no model call and one `trip_update` event;
  - `test_not_yet_saves_nothing_and_is_not_offered_again`, and `test_an_itinerary_request_offers_again`;
  - `test_yes_after_the_offer_is_answered_does_not_set_a_place`, `test_yes_to_the_summary_confirms_the_brief_only`;
  - `test_picking_barcelona_for_a_trip_sets_the_place`, `test_picking_barcelona_after_a_side_question_gets_the_offer`, `test_not_yet_on_which_barcelona_sets_nothing`;
  - `test_lisbon_in_may_from_manchester_offers_lisbon`, with those exact words; `test_lisbon_or_porto_asks_which`;
  - `test_an_ignored_offer_lapses_and_use_lisbon_still_works`, `test_yes_but_in_june_sets_the_place_and_the_month`;
  - `test_sorrento_after_positano_is_read_as_a_town_not_an_airport`, `test_carry_on_without_a_place`;
  - `test_change_to_porto_in_september_replaces_may`, `test_a_month_given_later_sends_trip_update`;
  - `test_the_brief_text_with_a_place_makes_no_false_promise`;
  - `test_a_country_asks_which_town`; `test_an_unknown_place_asks_for_a_larger_town`;
  - `test_changing_place_asks_first_and_keep_changes_nothing`;
  - `test_a_question_never_writes_the_month_but_a_yes_does`;
  - `test_a_resent_yes_replays_the_same_reply`.
- [ ] **Step 3: Run** the test files. Expected: FAIL.
- [ ] **Step 4: Implement.** `_route` checks in this order: a pending offer, a pending place choice, an open place question, a pending departure choice, a brief confirmation, then the classifier. `read_answer` accepts the button labels, the existing yes forms, and "no", "no thanks", "not yet"; "yes" followed by more words sets the place and sends the rest to the brief agent; anything else returns `None` and goes to the classifier. The next brief question after an answer comes from `next_step(state, Extracted())`, so no model is called. The place, the reply and the brief are saved in one transaction.
- [ ] **Step 5: Record** the classifier's changed requests (state the cost first), run `make check-fast`, commit.

### PR 3: the facts route, daylight, time difference and holidays (#431)

**Files:**
- Create: `facts/__init__.py`, `facts/registry.py`, `facts/service.py`, `facts/scripted.py`, `facts/kinds/` (one module for each fact in this wave; `climate.py`, `sea.py`, `money.py` and `intro.py` return Unavailable until PRs 5 and 6 fill them), `api/facts.py`, `sources/daylight.py`, `sources/time_difference.py`
- Modify: `main.py`, `api/__init__.py`, `sources/holidays.py` (a range of months, not one), `backend/pyproject.toml`, `uv.lock`, `docs/references/third-party.md`
- Test: `backend/tests/facts/test_service.py`, `tests/api/test_facts.py`, `tests/sources/test_daylight.py`, `tests/sources/test_time_difference.py`

**Interfaces:**

```python
@dataclass(frozen=True)
class FactContext: place: TripPlace; when: TravelTime | None; client: httpx.AsyncClient; cache: SourceCache; today: date
@dataclass(frozen=True)
class FactSource:
    kind: FactKind; needs_month: bool; max_age: timedelta | None; timeout_s: float
    params: Callable[[FactContext], str]                       # from month_key; a change makes the fact due
    fetch: Callable[[FactContext], Awaitable[Widget | None]]   # None: does not apply here
    unavailable: Callable[[FactContext], Widget]
SOURCES: tuple[FactSource, ...]                                # lists every module in kinds/; PR 8 adds advice
def due(sources, stored: Sequence[StoredFact], ctx, retry: FactKind | None) -> list[FactSource]
async def gather(ctx: FactContext, sources: Sequence[FactSource]) -> AsyncIterator[tuple[FactKind, Widget | None]]
```

- `POST /v1/trips/{trip_id}/facts` takes `FactsRequest` and streams `FactEvent`s as server-sent events; 404 for no trip, 409 for a trip with no place or a run already going for this trip and place, 503 in production.

- [ ] **Step 1: Write the failing service tests** with fake sources. `test_facts_arrive_as_they_finish` (a slow source comes last), `test_a_failing_source_is_unavailable_and_the_rest_fill`, `test_a_slow_source_stops_at_its_limit`, `test_nothing_is_due_when_all_is_fresh`, `test_a_failed_fact_is_due_again`, `test_new_dates_make_dated_facts_due`, `test_retry_fetches_one_fact`, `test_no_month_skips_dated_facts`, `test_the_first_event_lists_the_expected_cards_without_the_sea`, `test_holidays_cover_both_months_of_a_split_stay`, `test_a_fact_that_does_not_apply_is_stored_and_not_asked_again`.
- [ ] **Step 2: Write the failing route tests.** Each status above; `test_each_finished_fact_is_saved_when_the_client_leaves`; `test_facts_for_the_old_place_are_saved_under_the_old_place` (the place changes mid-run); `test_another_place_can_run_at_once`; `test_a_place_with_no_position` (map, weather, sea, daylight and time are Not known and make no call; the rest fill).
- [ ] **Step 3: Write the failing daylight tests.** Lisbon and Tromsø on dates taken from the US Naval Observatory or HM Nautical Almanac Office tables, within 2 minutes, each with its working and source; `test_tromso_in_june_is_always_up` and `test_tromso_in_december_is_always_down` assert `sun` and no times; `test_a_day_crossing_midnight_utc_uses_the_local_day` (Auckland).
- [ ] **Step 4: Write the failing time tests.** Lisbon 0 minutes; New York on 20 Mar 2027 is -240 (US clocks have changed, UK clocks have not), and -300 on 15 May 2027; Kathmandu is +345 in January; a UK place returns `None`.
- [ ] **Step 5: Run** all four files. Expected: FAIL.
- [ ] **Step 6: Implement.** Labels are Cached with the library's or time zone data's release date. Timings and the map card come from `facts_at` where set, and `measured_at` names it. `public_holidays` uses `national_holidays` with `country_code`. The `map` card's centre is the place itself. `timezonefinder` loads once, at start-up. `facts/scripted.py` answers every kind from fixtures when `chat_mode` is `scripted`, so browser tests make no outside call.
- [ ] **Step 7: Run** `make check-fast`; record memory before and after `timezonefinder` in the PR; commit.

### PR 4: the website (#369)

**Files:**
- Create: `frontend/src/lib/facts.ts`, `components/trip/useTripFacts.ts`, `components/widgets/PlaceOffer.tsx`, `frontend/e2e/place.spec.ts`
- Modify: `lib/chat/client.ts`, `components/chat/{pins,ChatLog,useConnectedChat}.tsx|ts`, `components/trip/{Workspace,sections,TripSections,PinnedCards}.tsx`, `components/map/TripMap.tsx`, `components/map/camera.ts`, `components/layout/PhoneTabs.tsx`, `components/widgets/{Passages,AddToTrip,BriefSummary,PublicHolidays,WidgetFrame,Choices,SeaConditions,Money,Daylight,ClimateChart,TimeDifference,NotKnown,Widget}.tsx`, `app/trip/[tripId]/page.tsx`, `lib/trips.ts`, `app/how-it-works/content.ts`, `app/privacy/page.tsx`
- Test: a test beside each new file, plus the existing ones for each modified file

- `components/widgets/Passages.tsx` already exists (PR 1 added a minimal one, with its test): extend it.
- Saved facts (`WorkingTrip.facts`) go through `readBackAll`, so a value saved as Live shows as Cached ([0025](../../decisions/0025-cached-age-in-a-tooltip.md)).

**Interfaces:**

```ts
export async function* streamFacts(tripId: string, retry?: FactKind, send?: typeof fetch): AsyncGenerator<FactEvent>;
export function useTripFacts(tripId: string, place: TripPlace | null, initial: Widget[], monthKey: string | null):
  { widgets: Widget[]; loading: ReadonlySet<FactKind>; newCount: number; retry: (kind: FactKind) => void };
```

- [ ] **Step 1: Write the failing unit tests:**
  - `PlaceOffer.test.tsx`: both buttons send their label; they lock after an answer; the group is named by the question;
  - `useTripFacts.test.ts`: cards join as they arrive; an event whose `place_id` is not the current place is ignored; a `trip_update` with a new `month_key` puts dated cards back to loading and runs it again; a 409 waits, rereads the trip and posts again; changing May to June while May's facts arrive ends with June's facts and never shows May's under June; a dropped stream leaves finished cards and offers "Try again";
  - `pins.test.tsx`: "Add to trip" compares `about.id`, never names: it shows on a card about the trip's place (`money` too) and on an `advice_card` for its country, and not on a card about Barcelona in Venezuela when the trip is Barcelona in Spain; a card with the same kind, place and month as one in the panel says "Already in your trip · View", and a September card in a May trip does not; after a swap, a pinned card says "Saved with Lisbon";
  - the panel says "Tell Layover when you would go to see the weather, daylight and holidays." with no month, "Layover can't read a month from 'sometime warm'." with words it can't read, and that the place is not on the map when it has no position;
  - `sections.test.ts`: a working trip gives the approved `PLACE_ORDER`, with pinned cards last under "Added from the chat";
  - `TripMap.test.tsx`: a yes moves the map after the traveller has dragged it, and an island gets the wider view; `WidgetFrame.test.tsx`: focus moves to the card's heading after "Try again"; `PhoneTabs.test.tsx`: the count clears when the Trip tab opens;
  - one test for each changed widget: the sea period, "Average of several providers, not an official rate", the sun always up or down, "Weather at Santa Cruz de Tenerife", and the travel advice link.
- [ ] **Step 2: Write the failing browser tests** in `place.spec.ts` at 390 and 1280 px, on the scripted backend: name a place, agree, see the panel fill and the map move; reload and see the same cards; change place and return, with pins following; "Not yet" leaves the panel as it was. Scan with axe while loading and when full. New cards are announced once as a count, not card by card.
- [ ] **Step 3: Run** `pnpm --dir frontend exec vitest run` on the changed folders. Expected: FAIL.
- [ ] **Step 4: Implement.** Loading cards hold their final height; the sea card has none and joins when it arrives. The `trip_update` event updates the title, the map, the pins' place and the facts without a page load. For places, `Choices` drops the line "Nothing is searched until you pick one." and names Wikidata while loading.
- [ ] **Step 5: Run** `make check-fast` and `make screenshots-frontend`, look at every changed image, get the `visual-reviewer` pass, commit. The browser tests need PRs 2 and 3, so this PR merges after both.

### PR 5: weather and sea (#432)

**Files:**
- Create: `sources/open_meteo.py`, `sources/climate.py`, `sources/sea.py`
- Modify: `facts/kinds/climate.py`, `facts/kinds/sea.py`, `explore/cache.py`, `explore/models.py`, one migration
- Test: `tests/sources/test_climate.py`, `test_sea.py`, `test_open_meteo.py`; recordings in `tests/recorded/open_meteo/`

**Interfaces:**

```python
def windows(month: int) -> list[tuple[date, date]]            # the date ranges to request, 1991 to 2020
def monthly_averages(days: Sequence[DailyWeather], months: Sequence[int]) -> list[ClimateMonth]
def sea_average(days: Sequence[tuple[date, Decimal]], month: int) -> tuple[Decimal, str] | None   # value, period
def request_cost(days: int) -> int                            # days / 14, rounded up; up to 10 variables
# explore/cache.py
@dataclass(frozen=True)
class Limits: per_minute: int; per_hour: int; per_day: int     # by source, over a new table source_calls(source, at, cost)
class NoSeaHere(BaseModel): ...                               # stored like any answer, so an inland place asks once
async def through(..., cost: int = 1, ttl: timedelta | None = ..., limits: Limits | None = None) -> T | None   # None: over a limit
```

- [ ] **Step 1: Write the failing numeric tests.** A hand-worked month of few values for the high, low and rainy days; `test_january_averages_december_1991_to_2020_too` (30 Decembers, 30 Januaries, 30 Februaries); `test_a_missing_day_is_left_out_never_zero`; `test_a_month_with_too_few_years_is_not_known` (fewer than 24 of 30 years, the World Meteorological Organization's 80% rule: confirm and cite it in the test); `test_a_half_rounds_up`; `test_sea_period_names_its_first_and_last_month`; `test_part_of_the_current_month_is_left_out`; `test_a_92_day_request_costs_seven`.
- [ ] **Step 2: Write the failing limit tests.** At 9,000 calls in a day, 4,500 in an hour or 540 in a minute (90% of each limit), the card is Unavailable and no request is sent; two trips asking for one place and month make one set of requests. `test_over_the_limit_is_unavailable_never_inland`; `test_an_inland_place_asks_once`. Explore's own daily cap still works.
- [ ] **Step 3: Run.** Expected: FAIL. **Step 4: Implement.** Averages use `Decimal`. A rainy day has at least 1 mm (cite the official definition). Weather is kept for ever; sea for 90 days. A position with no sea data returns `None`. At most five requests at once.
- [ ] **Step 5: Record** one live Lisbon response of each kind, check the attribution line in `data-sources.md`, run `make check-fast`, commit.

### PR 6: money and the introduction (#433)

**Files:**
- Create: `sources/exchange_rate.py`, `sources/place_intro.py`
- Modify: `facts/kinds/money.py`, `facts/kinds/intro.py`; share the Wikivoyage request code with `sources/wikivoyage_see.py`
- Test: `tests/sources/test_exchange_rate.py`, `test_place_intro.py`; recordings for Frankfurter, Wikivoyage and Wikipedia

**Interfaces:**

```python
async def money_for(place: TripPlace, *, client) -> Money
async def intro_for(place: TripPlace, *, client) -> PlaceIntro
```

- [ ] **Step 1: Write the failing money tests.** ECB first, `rate_kind="official"`, publisher "European Central Bank"; a currency the ECB does not cover (Moroccan dirham) gives `"average"`; no rate anywhere gives "Not known"; ECB down gives Unavailable and never the average; a UK place gives the pounds card and makes no call; the rate is parsed as `Decimal` from the response text; a hand-worked £100 conversion.
- [ ] **Step 2: Write the failing introduction tests.** Text is word for word, at most three paragraphs, with templates and footnotes removed; a missing Wikivoyage guide uses Wikipedia, labelled Fallback; a guide whose Wikidata ID is not the place's is refused; a disambiguation page is refused; neither found is "Not known"; markup is plain text, never HTML.
- [ ] **Step 3: Run.** Expected: FAIL. **Step 4: Implement** against Frankfurter's v2 documentation. **Step 5: Record**, run `make check-fast`, commit.

### PR 7: the research agent, joined up (#434)

**Files:**
- Create: `agents/research.py`, `agents/sentences.py`, `prompts/research.md`
- Modify: `mcp/server.py`, `agents/supervisor.py`, `agents/baseline.py`, `agents/models.py`, `settings.py`, `llm/maf/scripted_replies.json`, `chat/run.py`, `components/chat/TraceRow.tsx`, `docs/evaluations/cases.md`, the evaluation runner
- Test: `tests/agents/test_research.py`, `test_sentences.py`, `tests/mcp/`, `tests/layover_evals/`

**Changed on 24 Dec 2026** ([register](../../decisions/README.md)): the model writes no words about a place (a clarifying question, from the classifier or the baseline, could still be the model's until #453, when the owner chose Layover's own question, the same day). The check on its sentences (`figure_check.py`) was built, reviewed and removed: it could test a figure, not the claim around it.

**Interfaces:**

```python
class ResearchReply(BaseModel): show: list[FactKind]; about: Literal["facts", "entry_or_safety", "other"]
async def research(question: str, place: TripPlace, when: TravelTime | None, *, models, server, on_tool) -> Reply
def sentence(card: Widget, *, place: TripPlace, today: date) -> str
# on_tool(kind: FactKind, filled: bool)
# MCP tool: place_fact(kind: FactKind, month: int | None, amount: str | None). `amount` is read by tested code, for `money` only, and only when the question holds it. The server binds the place; the model never names one.
```

- [ ] **Step 1: Write the failing sentence tests.** A hand-worked sentence for each fact: filled, one series missing, not known, unavailable, an average rate ("Worked out by Frankfurter, not an official rate"), an at-par currency, no sunrise or sunset, a coastal town used for an island, a sea reading over 15 km away, a month with no holiday.
- [ ] **Step 2: Write the failing agent tests.** No model-written text reaches the reply (a marker string in every free-text field the model controls, for the team and the baseline); `test_no_place_named_uses_the_trips_place`; `test_no_place_at_all_asks_which_place`; `test_a_country_question_answers_its_currency` ("What currency does Portugal use?"); `test_a_country_question_refuses_weather_and_asks_for_a_town`; `test_an_entry_question_links_to_official_advice_and_shows_no_card`; `test_nothing_found_is_not_known_with_no_web_search`; `test_a_side_question_leaves_the_brief_place_and_pins_unchanged` (`INTENT-07`); `test_each_tool_call_shows_in_the_trace`; `test_a_question_about_the_trips_place_reuses_its_saved_facts`.
- [ ] **Step 3: Run.** Expected: FAIL. **Step 4: Implement.** `NOT_YET` loses `destination_facts`. At most four tool calls for each question. The baseline gets the same tool.
- [ ] **Step 5: Write the evaluation cases:** `WIDGET-04` to `WIDGET-07`, `WIDGET-09`, `WIDGET-17`, `WIDGET-18`, `WIDGET-22`, `TRIP-04`, `INTENT-07`, and a new area `PLACE`: `PLACE-01` offered, never assumed; `PLACE-02` "Not yet" is kept; `PLACE-03` ask, then swap, and return; `PLACE-04` which one, and the pick is the yes; `PLACE-05` every figure in the words is the shown card's value.
- [ ] **Step 6: Run** `make check-fast`, regenerate screenshots, commit.
- [ ] **Step 7: The wave's one real-model run** ([#456](https://github.com/olaheavy-dev/layover/issues/456)), in January 2027: estimated $6 to $10 (the reviewer's estimate, 24 Dec 2026), inside $20 for the month. State the estimate first; stop if it would pass the limit.
