# Place list refresh, 21 Dec 2026 (#395)

The full refresh of `backend/src/app/data/places.json` for decision [0026](../decisions/0026-capitals-in-the-place-list.md): a national capital stays on the list whatever its population. The tool cannot take only the capitals, so the file also carries every other Wikidata change since the refresh of 14 Dec 2026 (all tool output, no hand edits). Every figure compares the new file with the file on `main` (the second refresh of 14 Dec 2026, [places-refresh-2026-12-14b.md](places-refresh-2026-12-14b.md)), by Wikidata ID and country.

## The run

- Command: `tools/refresh_places.py` (generic User-Agent, no `--accept-drop`, no `--accept-position-loss`). Query time: about 17 minutes (not timed to the second).
- Earlier runs that day, none committed: the first stopped on a parse error (a capital with no population comes back with a blank-node ID in `?population`; fixed in `_population_value`). The second was refused by the drop guard because Wikidata had relabelled Ireland (Q27) "Republic of Ireland" and the country entry "Ireland" disappeared; the next two runs used `--accept-drop` to measure the effect while the tool was being fixed (the `"Republic of "` prefix in `_LONG_PREFIXES`, then the P36 end-date check). **The committed run did not need `--accept-drop`:** the drop guard passed.
- `source.query` changed (the capital branch); `source.downloaded` is 21 Dec 2026; `source.url` is unchanged.

## Counts

| | `main` | New |
|---|---|---|
| country entries | 214 | 214 |
| region entries | 3,337 | 3,336 |
| place entries | 34,910 | 34,944 |
| total | 38,461 | 38,494 |
| file size | 2,856,841 bytes | 2,860,440 bytes |

The limit is 3 MiB (3,145,728 bytes), checked by `backend/tests/data/test_places.py::test_places_file_is_under_the_size_limit`; 285,288 bytes are left. `frontend/src/lib/nearMe/towns.json` was rebuilt from it (1,163 towns: 1,005 UK, 158 other).

## The eight capitals the rule adds or changes

Populations are Wikidata P1082, the latest statement (preferred rank where there is one), read 21 Dec 2026. All eight are current capitals: the state's P36 statement for them has no end date and is not deprecated.

| Capital | Country | Population (date of figure) | Change |
|---|---|---|---|
| Valletta (Q23800) | Malta | 5,197 (31 Dec 2021) | added |
| Basseterre (Q41295) | Saint Kitts and Nevis | 12,920 (1 Jan 2025) | added |
| Funafuti (Q34126) | Tuvalu | 6,025 (1 Jan 2012) | added |
| Palikir (Q42751) | Federated States of Micronesia | 6,227 (no date) | added |
| Ciudad de la Paz (Q1140136) | Equatorial Guinea | 2,000 (1 Jan 2022) | added |
| Ngerulmud (Q515229) | Palau | 0 (no date; Wikidata holds a zero) | added |
| Vaduz (Q1844) | Liechtenstein | 5,668 (30 Jun 2019) | region to place |
| Yaren District (Q31026) | Nauru | 747 (1 Jan 2011) | region to place |

Populations are used only to choose between two entries with the same name; they are not stored in the file or shown (Ngerulmud's zero is never shown).

## Added: 40 (8 capital entries, 32 other)

- The 6 capitals above that are new entries.
- 26 in Burundi (Wikidata edits since 14 Dec, each with 15,000 or more people; not traced further): Q5153997 Bururi Commune, Q55625581 Commune Ntahangwa, Q3853840 Commune of Bugendana, Q5153999 Commune of Busoni, Q4018246 Commune of Gishubi, Q5154013 Commune of Gitega, Q14823641 Commune of Isale, Q5154015 Commune of Kayanza, Q5154018 Commune of Kiganda, Q5154020 Commune of Kiremba, Q5154021 Commune of Kirundo, Q5154022 Commune of Makamba, Q4400859 Commune of Muhanga, Q5154026 Commune of Muramvya, Q5154027 Commune of Musongati, Q5154032 Commune of Ngozi, Q3346557 Commune of Nyabihanga, Q4453916 Commune of Nyanza-Lac, Q3196995 Commune of Rumonge, Q5154040 Commune of Rutana, Q5154044 Commune of Tangara, Q3196710 Matana Commune, Q14823659 Muhuta, Q55624072 Mukaza, Q130050575 Rwibaga, Q4252384 Shombo.
- 8 elsewhere, also Wikidata edits: Zliten (Libya), Malacca (Malaysia, a region), Ibihwa (Tanzania), Şabat (Turkmenistan), Soroti (Uganda), Haivoron and Oleksandriia urban hromadas (Ukraine) and Henry County, United States (Q492053).

## Dropped: 7

Nada (China), Batu (Ethiopia), 1st arrondissement of Paris and Château-Thierry (France), Ovruch urban hromada (Ukraine), Branford and Henry County (Q501000) (United States). All are Wikidata edits (a lower population, a lost article or a changed type), not traced further. The drop guard did not stop the run.

## Renamed: 17. Changed kind: 2

Wikidata label edits, not traced further (for example Malacca, Malaysia, now "Malacca City"; Chalkída now "Chalcis"; five South African municipalities swapped names). The 2 kind changes are the capitals Vaduz and Yaren District.

## Aliases

On entries that stay, counted as exact strings: 36 added and 32 dropped, over 48 entries. Two stand out:

- **"UK" is no longer an alias of India's Uttarakhand (Q1499)**: Wikidata dropped it between 14 and 21 Dec 2026. "UK" now belongs to no entry, so the real-file tests of the UK rule pass without testing it; the fixture in `backend/tests/tools/test_search_query.py` keeps the alias and tests the rule. The alias was not added back by hand (the recorded alias list is for corrections, and this one would be an invented alias).
- **Ireland (Q27)**: Wikidata relabelled it "Republic of Ireland" (alias "Ireland"). The tool now takes "Republic of " off a country label when Wikidata lists the short form as an alias, so the entry stays "Ireland" (the old label is kept as an alias). A country is also listed only once: Q27 comes back from the islands query too, and a row with a country entry's item ID is dropped (a first run listed "Republic of Ireland" as a town of Ireland; `test_no_entry_shares_the_id_of_a_country_entry`).

## Positions

Changed on entries that stay: 11. Not traced further.

## Not changed by this refresh

San Marino and Luxembourg: their capitals (City of San Marino, Luxembourg City) are hidden by the older rule that a country entry beats a place of the same name; tracked in #418.
