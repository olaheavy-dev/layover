# Place list refresh, 14 Dec 2026, second run (#308)

The full refresh of `backend/src/app/data/places.json` after `tools/refresh_places.py` started to read Wikidata's multi-language (`mul`) aliases that fold to 3 letters or more, with a recorded alias list (`tools/data/place-aliases.json`: "City of London" to Q84, "US" to Q30). Every figure compares the new file with the file on `main` (the refresh of 14 Dec 2026, #309), by Wikidata ID and country.

## The run

- Command: `tools/refresh_places.py` (generic User-Agent, no `--accept-drop`, no `--accept-position-loss`). Query time: 15 min 7 s.
- An earlier run the same day read every `mul` alias, two-letter codes included. It made 128 new "which country?" clashes (92 of them two-letter codes, such as "UK" for India's Uttarakhand and the United Kingdom, from the first, discarded run), so it was not committed. The owner then chose "Skip 2-letter, keep US by hand (Recommended)", and this run is the second one. A `mul` alias is read only when it folds to 3 letters or more.
- The drop guard and the position guard did not stop the run.
- `source.query` changed (a `?mulAliases` column); `source.downloaded` is 14 Dec 2026.

## Counts

| | `main` | New |
|---|---|---|
| country entries | 214 | 214 |
| region entries | 3,337 | 3,337 |
| place entries | 34,898 | 34,910 |
| total | 38,449 | 38,461 |
| file size | 2,820,411 bytes | 2,856,841 bytes |

The limit is 3 MiB (3,145,728 bytes), checked by `backend/tests/data/test_places.py::test_places_file_is_under_the_size_limit`.

## Dropped: 0

## Added: 12

All in Burundi. They are Wikidata edits, not caused by the alias change, and were not traced further: Q5154001 Butihinda Commune, Q2165314 Commune of Bubanza, Q3853920 Commune of Bukinanyana, Q4400828 Commune of Butaganzwa, Q5154003 Commune of Cankuzo, Q3373286 Commune of Gisagara, Q5154011 Commune of Gisuru, Q4401010 Commune of Matongo, Q2462776 Commune of Mpanda, Q3853908 Commune of Mugina, Q5154043 Commune of Ruyigi, Q5154028 Muyinga Commune. Five aliases came with them.

## Renamed: 4. Changed kind: 0

Wikidata label edits since the last refresh, not traced further.

## Aliases

On entries that stay, counted two ways: 2,568 added and 29 dropped as exact strings; by folded spelling, 2,544 added and 5 dropped. Most of the exact-string drops are spelling swaps, where a `mul` form replaced the English one (for example "per" became "PER", "Lérida" became "Lerida"). Most added ones are `mul` aliases of 3 letters or more (for example "Newcastle" on Newcastle upon Tyne, Q1425428).

The 5 aliases really lost (by folded spelling):

- "City of London" on London, Canada (Q92561): the UK rule, because the alias is now on London, United Kingdom (Q84).
- "Newcastle" on Neuchâtel (Q69345) and on Newcastle Local Municipality (Q1983450): the UK rule, because Newcastle upon Tyne (Q1425428) now has it.
- "Saint Andrews" on St. Andrews, United States (Q2189258): the UK rule, because a UK place has that name or alias.
- "Dakbayan sa Vigan" on Vigan (Q235004): a Wikidata edit, not our rule.

## Positions

Lost on an entry that stays: 0. Gained: 0. Changed: 0.

## New "which country?" clashes: 59

A clash here is a folded name or alias that now belongs to places in two or more countries and did not before. The count compares folded keys only. It ignores the rule that a place's own name beats an alias within one country, so a few of these may not ask "which country?" in practice. By this definition there are 59 new clashes. "westminster" (United Kingdom and United States) is the one this change intended: the City of Westminster now has the alias. The other 58 are the ones the owner was shown and accepted ("Accept, note the codes (Recommended)", 14 Dec 2026), listed below. The 21 three-letter codes are followed up in #359, and the UK rule in #358.

### Three-letter codes: 21

| Folded text | Countries |
|---|---|
| ala | Finland, United States |
| ant | Antigua and Barbuda, Turkey |
| aru | Democratic Republic of the Congo, Netherlands |
| bah | Bahrain, The Bahamas |
| bcn | Mexico, Spain |
| col | Colombia, India |
| cym | Cayman Islands, United Kingdom |
| esp | Papua New Guinea, Spain |
| gma | Mexico, Philippines |
| gum | Chad, United States |
| ina | Indonesia, Japan |
| ind | India, United States |
| iri | Eritrea, Iran |
| ita | Italy, Paraguay |
| jam | Iran, Jamaica |
| kos | Greece, Kosovo |
| lie | Belgium, Liechtenstein |
| mar | Italy, Morocco |
| pan | China, Panama |
| sin | France, Singapore |
| smr | Indonesia, San Marino |

### Longer names: 37

| Folded text | Countries |
|---|---|
| cali | Colombia, United States |
| eger | Czech Republic, Hungary |
| kashi | China, India |
| saida | Algeria, Lebanon |
| zaire | Angola, Democratic Republic of the Congo |
| al quds | Israel, Palestine |
| borneu | Brunei, Indonesia, Malaysia |
| mpanda | Burundi, Tanzania |
| pantar | Indonesia, Philippines |
| pilsen | Czech Republic, United States |
| batavia | Indonesia, United States |
| boirneo | Brunei, Indonesia, Malaysia |
| limburg | Germany, Netherlands |
| rosenau | Czech Republic, Romania |
| sebatik | Indonesia, Malaysia |
| sibatik | Indonesia, Malaysia |
| clermont | France, United States |
| edinburg | United Kingdom, United States |
| karlsbad | Czech Republic, Germany |
| misiones | Argentina, Paraguay |
| ascension | Mexico, Saint Helena, Ascension and Tristan da Cunha |
| entre rios | Argentina, Brazil |
| gallipoli | Italy, Turkey |
| montalban | France, Philippines, Venezuela |
| neuguinea | Indonesia, Papua New Guinea |
| placentia | Italy, United States |
| kalimantan | Brunei, Indonesia, Malaysia |
| kalimanten | Brunei, Indonesia, Malaysia |
| saint john s | Antigua and Barbuda, Canada |
| st augustin | Canada, Germany |
| sverdlovsk | Russia, Ukraine |
| terre neuve | Canada, Haiti |
| jasmine city | India, Syria |
| sint maarten | France, Netherlands |
| nueva granada | Colombia, Nicaragua |
| yerushalayim | Israel, Palestine |
| el paso del norte | Mexico, United States |

## Kept on purpose

"US" is a row of the alias list, because Wikidata holds it only as a two-letter `mul` alias, which the refresh does not read. "City of London" is a row because the City itself (Q23311, 8,583 people, 2021) is under the 15,000 floor.
