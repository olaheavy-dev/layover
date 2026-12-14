# Place list refresh, 14 Dec 2026 (#309)

The full refresh of `backend/src/app/data/places.json` after the country rule changed in `tools/refresh_places.py`: a place is listed under a country only when Wikidata reaches it through a country that still exists. Every figure compares the new file with the file on `main` (the refresh of 13 Dec 2026, #312), by Wikidata ID and country.

## The run

- Command: `tools/refresh_places.py` (generic User-Agent, no `--accept-drop`, no `--accept-position-loss`). One run, no retry. Query time: 15 min 14 s.
- The drop guard and the position guard did not stop the run.
- `source.query` changed (the settlement and island queries now skip a middle country that has a dissolution date, P576); `source.downloaded` is 14 Dec 2026.

## Counts

| | `main` | New |
|---|---|---|
| country entries | 214 | 214 |
| region entries | 3,338 | 3,337 |
| place entries | 34,893 | 34,898 |
| total | 38,445 | 38,449 |
| with a position | 36,673 | 36,680 |
| file size | 2,819,699 bytes | 2,820,411 bytes |

The limit is 3 MiB (3,145,728 bytes), checked by `backend/tests/data/test_places.py::test_places_file_is_under_the_size_limit`.

## Dropped: 11

Nine are caused by the new rule. Wikidata reached each through a country that has ended, and each is still listed under its real country, except where noted:

- Frankfurt (Q1794) under France; still under Germany.
- Tripoli (Q3579) under Italy; still under Libya.
- Sfax (Q46325) under France; still under Tunisia.
- Estepona (Q492748) under Morocco; still under Spain.
- Pontianak (Q14168) and Serang (Q10126) under the Netherlands; still under Indonesia.
- Senftenberg (Q491754) under Poland; still under Germany.
- Babylon (Q5684) under Iran; still under Iraq.
- Kowloon Walled City (Q1022918) under the United Kingdom (its path is British Hong Kong, Q1054923, which has a dissolution date). It has no other country in the list, so it is gone.
- Greater Kushtia District (Q124726895) under Pakistan. It is not listed under another country now.

One is not caused by the rule: Sicily (Q1460, Italy) is gone and "Sicily" (Q4951156, Italy, with the alias "Island of Sicily") is new. This looks like a Wikidata change since 13 Dec (a merge or a changed ID); it was not traced further.

Eight of the eleven had a position.

## Added: 15

Q107619479 Uttara West Thana, Q107619583 Uttara East Thana, Q123539728 Mugda Thana and Q130581248 Bhashantek Thana (Bangladesh); Tarvita and Poroma (Bolivia); South Nicosia-Idalion (Cyprus); Bewar, Mainpuri (India); Sicily (Italy, above); Ķengarags and Teika (Latvia); Gombe (Nigeria); New Karachi Town (Pakistan); Centrum (Poland); Mkonze (Tanzania). None is caused by the rule: they are Wikidata edits since 13 Dec 2026, not traced further.

## Renamed: 8

Wikidata label edits since 13 Dec 2026: Shevchenko Raion to Shevchenkivskyi District, Solomianka Raion to Solomianskyi District, Obolon Raion to Obolonskyi District, Holosiiv Raion to Holosiivskyi District, Podil Raion to Podilskyi District, Dnipro Raion to Dniprovskyi District, Maibara to Maihara, and Ikere Ekiti to Ikere (Nigeria, Q946097).

## Positions

Lost on an entry that stays: 0. Gained on an entry that stays: 0. Changed: 2 (Wikidata edits, not traced). Aliases were not compared in this report.

## Kept on purpose

Places with their own dissolution date (232 on 14 Dec 2026, such as Biên Hòa, Cherbourg and Quảng Ngãi) stay listed: travellers still name them. No rule on a country statement's end date (P582) was added: no listed case needs it.
