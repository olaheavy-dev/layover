# 0027. A web search for a shared name uses the trip's place

Status: Accepted (24 Dec 2026). Amends point 5 of [0019](0019-web-search-place-and-topic.md) (a name shared by several countries). The rest of 0019 stands.

## Context

[0019](0019-web-search-place-and-topic.md) point 5 asks "Which country is {name} in?" when a place name exists in more than one country. On 5 Dec 2026 the owner chose "Always ask (current)" for famous shared names, against the agent's recommendation. Since then a trip can be about one place, which says which country the traveller means ([#287](https://github.com/olaheavy-dev/layover/issues/287)).

The owner chose in a prompt window on 24 Dec 2026 ([recorded on #287](https://github.com/olaheavy-dev/layover/issues/287)): "Use the trip's place (Recommended)". No reason was given.

## Decision

1. When the trip's own place is one of the places a shared name could mean, the web search is for the trip's place, with no question. On a trip to Valencia, Spain, "taxis in Valencia" searches Valencia, Spain.
2. A trip about another place, or a trip with no place, is still asked.
3. This narrows "Always ask (current)" (5 Dec 2026). It does not replace it.

## Consequences

- The query is still built only from a place on the place list and a topic on the topic list (0019 point 1). The trip's place is a list entry.
- A traveller on a Valencia, Spain trip who means another Valencia has to name its country.
- Tests in `backend/tests/api/test_chat_places.py`: `test_a_web_search_on_a_valencia_spain_trip_searches_spain` and `test_a_web_search_for_valencia_elsewhere_still_asks_which_country`.

## Alternatives considered

- **Keep asking on every shared name:** the trip already says which country.

## Sources

- Owner's answer in a prompt window, 24 Dec 2026, [recorded on #287](https://github.com/olaheavy-dev/layover/issues/287).
