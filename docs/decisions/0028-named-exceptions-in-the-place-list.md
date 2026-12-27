# 0028. Hidden capitals, places kept by name, and names we keep

Status: Accepted (27 Dec 2026). Amends the place list's rules in [0020](0020-place-list-rules.md) and [0026](0026-capitals-in-the-place-list.md); the rest of both stands.

## Context

The place list is made from Wikidata by rule: a place needs 15,000 people or to be a national capital, and "a country entry beats a place of the same name". The refresh of 26 Dec 2026 ([report](../planning/places-refresh-2026-12-26.md)) met four cases that the rules get wrong:

- **Hidden capitals.** City of San Marino, Luxembourg City and Djibouti City are current capitals whose English label equals their country's name, so the country entry hides them. 0026 left this open as a known exception (#418).
- **Islands with no place to choose.** The Cook Islands, Niue and Tokelau join the list as countries (#491). Their largest island, Rarotonga, has 10,572 people, so a trip there would ask for a town and accept no answer.
- **A well-known place just under the floor.** Wikidata now gives Pointe-à-Pitre 14,328 people.
- **A name changed by one edit.** On 25 Dec 2026 one Wikidata editor renamed Ferizaj, in Kosovo, to "Uroševac". English Wikipedia still says [Ferizaj](https://en.wikipedia.org/wiki/Ferizaj) (read 27 Dec 2026).

## Decision

1. **A capital named as its country is is listed under Wikidata's qualified name:** its alias "X City", or else "City of X". It keeps its old label as an alias. With neither alias it stays out; a name is never made up. The country's name typed alone still means the country.
2. **A place under the floor can be added by its Wikidata ID**, as a row with a reason in `tools/data/added-places.json`. Today: Rarotonga, Aitutaki and Pointe-à-Pitre.
3. **A place can keep its name when Wikidata's changes**, as a row with a reason, a source and a date in `tools/data/kept-names.json`. Wikidata's new name still finds it. Today: Ferizaj.
4. **A new row in either table goes to the owner first.** A row that matches no place stops the tool.

The owner's answers, each in a prompt window with no reason given: "Use Wikidata's name (Recommended)" (21 Dec 2026, for San Marino and Luxembourg), "Add three islands too (Recommended)" (26 Dec 2026), "Keep it by name (Recommended)" and "Keep Ferizaj (Recommended)" (27 Dec 2026). Djibouti City follows from the first answer; that is the agent's call, told to the owner. Point 4 is the agent's call too: every row so far came from an answer.

## Consequences

- Tests: `tools/test_refresh_places.py` (`CapitalsNamedAsTheirCountry`, `KeptNames`, `ApplyTables`) and `backend/tests/tools/test_place_match.py`.
- Each exception needs a look when the list is refreshed: a population may pass the floor again, or Wikidata may change the name back.
- Which country a place in a disputed area takes is still decided by `tools/data/disputed-places.json` (register, 24 Dec 2026).

## Alternatives considered

- **Show a country's capital only when the list would offer no town (#418):** Luxembourg has other towns, so its capital would still be missing.
- **Lower the floor of 15,000 for everyone:** many more places that share a name, and so more questions to a traveller.
- **List every town of the three island countries:** the Cook Islands have a "Nassau", so Nassau in the Bahamas would need a question.
- **Follow Wikidata's name whatever it is:** one editor could change the name shown for a place in a disputed area.

## Sources

- [Wikidata's query service](https://query-next.wikidata.org/sparql), read 26 and 27 Dec 2026 (CC0): [Q1848](https://www.wikidata.org/wiki/Q1848), [Q1842](https://www.wikidata.org/wiki/Q1842), [Q3604](https://www.wikidata.org/wiki/Q3604), [Q471793](https://www.wikidata.org/wiki/Q471793), [Q223379](https://www.wikidata.org/wiki/Q223379), [Q335322](https://www.wikidata.org/wiki/Q335322), [Q738901](https://www.wikidata.org/wiki/Q738901).
- Issues #418 and #491.
