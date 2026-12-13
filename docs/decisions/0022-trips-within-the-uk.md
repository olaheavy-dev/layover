# 0022. Layover also plans trips within the UK

Status: Accepted (13 Dec 2026). Amends point 3 of [0003](0003-purpose-and-traveller.md). Item 2 of "What a UK trip needs" (UK places on the place list) is done by [0023](0023-uk-places-searchable.md) (13 Dec 2026).

## Context

[0003](0003-purpose-and-traveller.md) set the traveller as "a UK-based traveller planning a holiday abroad". Everything built or planned so far assumes the trip leaves the UK:
- departures from UK airports, and flight fares (build step 4);
- the money card converting pounds into the local currency;
- FCDO foreign travel advice for the destination;
- the web search's place list, which leaves out every UK place on purpose ([0019](0019-web-search-place-and-topic.md), consequences; pinned by `backend/tests/tools/test_search_query.py::test_no_uk_place_is_listed`).

On 13 Dec 2026, while looking at new discovery ideas (events, dining, experiences), the owner asked whether Layover covers trips within the UK, from one city to another. It doesn't. The agent recommended adding UK trips to the source research first (#292), so the scope decision would be made with the facts in hand.

## Decision

Layover plans trips within the UK as well as holidays abroad: a UK-based traveller going from one UK place to another, for example London to Edinburgh.

The owner was asked in a prompt window on 13 Dec 2026: "Layover covers only holidays abroad today (decision 0003). Should the source research (#292) also check what UK trips between cities would need, such as train and coach times and fares, so you can decide whether to widen Layover's scope?" The owner chose "Widen scope now" over the recommended "Add it to the research". No reason given.

Points 1, 2 and 4 of 0003 stand. Point 3 now reads: a UK-based traveller planning a holiday abroad **or a trip within the UK**. Departures stay in the UK, and prices stay in pounds.

## Consequences

**What could carry over to a UK trip once Layover can find a UK place:** weather, sea, daylight and climate, the fixed-topic web search's topics, and the itinerary and hotels (OpenStreetMap works anywhere). Each of these still needs the place: the place list is planned as the source of a place's position for the map ([batch C plan](../superpowers/plans/2026-12-09-batch-c-map.md)), and it has no UK places (item 2 below).

**What a UK trip needs that Layover doesn't have yet.** Each item is planned work, not built by this record:
1. **Getting there by train or coach.** No UK rail or coach source has been checked yet. The Rail Data Marketplace's pages blocked automated reading or showed no terms on 19 Nov 2026 ([data sources](../references/data-sources.md)). #292 now also covers UK rail and coach sources: coverage, free tiers, licences and terms. Rule 5 (no scraping) applies as everywhere.
2. **UK places on the place list.** The web search can't search a UK place today ([0019](0019-web-search-place-and-topic.md)). Changing that also touches the alias rule that drops a non-UK alias equal to a UK place name ([0020](0020-place-list-rules.md)), and the 5 Dec register line on names that are both a UK place and a place abroad (#202). The 5 Dec register line that drops the departure guard ("UK places are not on the list, so the guard could never fire") would also no longer hold. That needs its own design, and probably a record that amends 0019 and 0020.
3. **Cards that work differently.** The money card already has a pounds-only state: "This place uses pounds sterling, so there is no exchange rate to show." (#274). The time difference card already has a same-time state, "Same time as the UK" (`frontend/src/components/widgets/TimeDifference.test.tsx`). FCDO foreign travel advice has nothing to show for a UK place, and how the advice card says so is a design question. Decision 0011 still holds: no card may show a missing value as zero, a favourable value or a clean result (rule 4), and none may call a place "safe" (rule 6).
4. **Public holidays for a UK place.** The holidays library's national GB list leaves out Easter Monday and the August bank holiday, so an English place in August 2027 would show no public holidays (#245). #80 keeps the national list and says regional holidays may apply; #245 covers choosing a place's region.
5. **Flights within the UK** (for example London to Inverness) fit the existing fare cards, if the fare source covers UK routes. That is to be checked in #292.

**The build order is not changed by this record.** Build 3 continues as planned. Once #292 reports, the UK trip work is planned and placed in the build order with the owner (a design review first, under "How work flows" step 1b).

**Wording:** "UK-based holidaymakers" in `AGENTS.md` still describes the traveller. Docs that describe the trip abroad stay true for that trip.

## Alternatives considered

- **Add UK trips to the research first, decide later** (recommended): it would have shown whether usable rail and coach sources exist before committing. The owner chose to decide now.
- **Keep abroad only:** no change to 0003.

## Sources

- Conversation with the owner, 13 Dec 2026.
- The money card's pounds-only state (#274, `frontend/src/components/widgets/Money.tsx`), the time difference's same-time state (`frontend/src/components/widgets/TimeDifference.test.tsx`), and UK public holidays (#80, #245).
- [0003](0003-purpose-and-traveller.md), [0019](0019-web-search-place-and-topic.md), [0020](0020-place-list-rules.md), [data sources](../references/data-sources.md).
