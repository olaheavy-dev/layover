# 0020. Which places the web search's place list keeps

Status: Accepted (6 Dec 2026). Amends point 2 of [0019](0019-web-search-place-and-topic.md) (which places are listed) and its note on the file's size. The rest of 0019 stands. Its alias line is amended by [0023](0023-uk-places-searchable.md) (13 Dec 2026): the alias rule now checks the UK entries on the list. Amended by [0026](0026-capitals-in-the-place-list.md) (20 Dec 2026): a national capital stays on the list whatever its population. Amended by [0028](0028-named-exceptions-in-the-place-list.md) (27 Dec 2026): capitals hidden behind their country, places added by ID and names that are kept.

## Context

[0019](0019-web-search-place-and-topic.md) builds every web-search query from one entry of a fixed place list (`backend/src/app/data/places.json`, made by `tools/refresh_places.py` from Wikidata) and one of 21 topics. Its point 2 lists sovereign countries, their first-level regions, and cities, towns and islands of 15,000 or more people. It also lists the 3 Crown Dependencies and 14 British Overseas Territories as country entries.

Two follow-ups from #216 showed gaps in that list:

- **#210:** the settlement query follows Wikidata's whole subclass tree, so the list held rows that aren't towns. Examples: "… County", "… urban area" and "P.O.W. Camp 2226, Zedelgem". They can't leak anything, because every match is still a list entry, but they widen matches.
- **#214:** Wikidata gives few towns to the territories, because many have no population figure of 15,000 or more. Gibraltar had 1 listed place. Providenciales (Turks and Caicos) and Saint Peter Port (Guernsey) were missing.

## Decision

1. A town or island (kind `place`) is kept only if it has an English Wikipedia article. Countries and regions are always kept. The owner chose "Need an English Wikipedia article (Recommended)" in a prompt window on 6 Dec 2026 (#210).
2. For the 3 Crown Dependencies and 14 British Overseas Territories only, a town or island is kept whatever its population, provided it has an English Wikipedia article. The owner chose "No population floor there (Recommended)" in a prompt window on 6 Dec 2026 (#214).

The agent's calls that come with this decision are each a line in the [register](README.md#register), with its default:

- camps are left out;
- a short list of generic words ("Village", "Port", "Town"…) is never kept as an alias;
- a non-UK alias that equals a UK place name is dropped;
- the territory queries also find places linked to a territory only by location (P131);
- the refresh refuses a large drop in the list unless run with `--accept-drop`, comparing with the committed list.

## Consequences

- The refresh of 6 Dec 2026, counted from the file, has 213 country entries, 3,334 regions and 33,568 places (42,443 before). That is 9,275 Wikidata IDs gone and 447 new, and 2,054,400 bytes, compared with 2,511,847 before.
- Most of the drop is small towns with no English Wikipedia article. Against the list on `main`, the new drop guard reports:
  - total entries: 45,964 → 37,115;
  - China: 5,172 → 1,194;
  - Togo: 54 → 25;
  - Yemen: 236 → 116;
  - no country gone.

  Well-known places stay, for example Lisbon, Porto, Valencia (Spain), Dubrovnik, Santorini, Mallorca, Tuscany, Bali, Beijing, Shanghai, Xi'an and Guilin. A question about a dropped town gets "I can't help with that yet", never a wrong search.
- Providenciales and Saint Peter Port are now listed.
- A refresh takes about 9 to 10 minutes (558 s and 577 s on 6 Dec 2026), up from about 5, because of the territory location queries.
- "Edinburgh" on its own is still not searched: it is a UK-only name once Tristan da Cunha's alias for "Edinburgh of the Seven Seas" is dropped.
- Refugee-camp localities such as Rafah Camp stay. They are real places where people live, under a different Wikidata type.

## Alternatives considered

- **#210, block a list of Wikidata types:** this keeps everything else, but the list would need maintaining as new odd types turn up.
- **#210, leave the list as it is:** harmless, but noisy, and more names would ask "which country?".
- **#214, lower the floor to 1,000 people for the territories:** this misses places with no population figure in Wikidata, such as Saint Peter Port.
- **Rewrite 0019:** `.claude/rules/decisions.md` says accepted records are not rewritten, so this record amends it instead. Codex found the rewrite in its review of #217.

## Sources

- Owner's answers in a prompt window, 6 Dec 2026 (#210, #214).
- The plan: [place refresh follow-ups](../superpowers/plans/2026-12-06-place-refresh-followups.md).
- The counts: `backend/src/app/data/places.json` on this branch, compared by Wikidata ID with the file on `main` (5091c3a).
- The source: [Wikidata: SPARQL query service](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), CC0, queried on 6 Dec 2026.
