# Place list refresh, 13 Dec 2026 (#305)

The full refresh of `backend/src/app/data/places.json` for decision [0023](../decisions/0023-uk-places-searchable.md): UK places on the list, under the same rule as abroad. The tool changed in this PR (`tools/refresh_places.py`); the data and the tool's tests are in the same pull request. Every figure below compares the new file with the file on `main` (the one committed on 12 Dec 2026, #286), by Wikidata ID and country.

## The run

- Command: `tools/refresh_places.py` (generic User-Agent, no `--accept-drop`, no `--accept-position-loss`), wrapped in a small script that also saved the raw query answers so entries could be traced while writing this report. **The raw answers were not kept**: they were deleted after this report was written. The drop guard compared with the file on `main`.
- Query time: 983 s (16 min 23 s); 986 s with the parsing. The last full run, on 12 Dec 2026, took 1,004 s (16 min 44 s). The run started after waiting for the shared lock.
- The 0020 drop guard did **not** stop the run: the total rose, no country is gone and none lost more than half. The position guard did not stop it either: 0 positions lost.
- The first parse of the answers listed 3 extra UK entries that are not in the UK: Suakin (Q571215, Sudan) and the islands Ireland (Q22890) and Cyprus (Q644636). Wikidata also reaches them under the UK (a P17 statement; Cyprus through Akrotiri and Dhekelia). The old `uk_names` always left out an item that Wikidata also reaches under another country, so the new rule does the same: such an item is not listed under the UK (12 items in all, nine of them under a Crown Dependency or Overseas Territory). Suakin is listed under Sudan; the islands Ireland and Cyprus are not listed at all, because in their own countries the country entry of the same name wins (as on `main`). The fix has its own test (`test_a_place_wikidata_also_puts_in_another_country_is_not_listed_under_the_uk`), and the same saved answers were parsed again with it, with no second download. The Wikidata answers are the same as the first parse's; the figures below are from the second parse.

## Counts

| | `main` | New |
|---|---|---|
| country entries | 213 | 214 |
| region entries | 3,334 | 3,338 |
| place entries | 33,873 | 34,893 |
| total | 37,420 | 38,445 |
| with a position | 35,652 | 36,673 |
| file size | 2,771,262 bytes | 2,819,699 bytes |

The limit for this file is 3 MiB (`.pre-commit-config.yaml`, `--maxkb=3072`, 3,145,728 bytes): 326,029 bytes (10.4%) are left, down from about 374 KB. `backend/tests/data/test_places.py::test_places_file_is_under_the_size_limit` checks it.

## UK entries added: 1,022

- 1 country entry: United Kingdom (Q145).
- 4 regions, from Wikidata's P150: England (Q21), Northern Ireland (Q26), Scotland (Q22) and Wales (Q25).
- 1,017 places: cities, towns and islands with 15,000 or more people and an English Wikipedia article. Edinburgh (Q23436), Cardiff, Belfast, London, Wolverhampton, Inverness, the Isle of Wight and Anglesey are among them.
- Positions: the country, the 4 regions and 1,014 of the 1,017 places have one. The three without are Birmingham metropolitan area (Q4916862), Great Linford (Q1776550) and Ystrad Mynach (Q1774850): Wikidata gives them no single usable coordinate.

The first 50 places, in alphabetical order: Abbey Wood; Abbeydale; Aberdeen; Abingdon-on-Thames; Accrington; Acocks Green; Acomb; Acton; Addlestone; Adel; Adwick le Street; Airdrie; Aldershot; Aldridge; Almondbury; Alton; Altrincham; Alvaston; Amersham; Andover; Anglesey; Antrim; Appley Bridge; Arbroath; Ardwick; Armagh; Armley; Arnold; Ash; Ashby-de-la-Zouch; Ashford; Ashington; Ashton-in-Makerfield; Ashton-under-Lyne; Aspley; Aston; Aston cum Aughton; Atherton; Aylesbury; Ayr; Baffins; Baildon; Balby; Ballymena; Banbury; Bangor; Banstead; Barking; Barnet; Barnsley.

Wikidata's "human settlement" class reaches suburbs and wards as well as towns (Abbey Wood, Acocks Green, Armley, Ardwick, Baffins, Balby), and "Birmingham metropolitan area" and "Great Britain" (the island) are listed. This is the same rule as abroad; it is not a bug in the tool.

## Names in the UK and abroad: 134

These UK entries share their own name (compared as the backend's matching compares names: without accents, case or punctuation) with an entry in another country, so a traveller who types the name without a country is asked "Which country is ... in?" (owner, 13 Dec 2026: "Ask which country (Recommended)"). Plymouth (UK, Montserrat, United States), Stanley (UK, Falkland Islands), Hamilton (UK, Bermuda, Canada, New Zealand, United States) and Manchester (UK, United States) are among them. "London" asks too, because of London, Canada. The list, with the other countries:

Aberdeen (United States); Acton (United States); Airdrie (Canada); Alton (United States); Andover (United States); Arnold (United States); Bangor (United States); Bedford (United States); Birmingham (United States); Blantyre (Malawi); Bolton (Canada); Boston (Philippines, United States); Bourne (United States); Braintree (United States); Brentwood (United States); Brighton (Australia, United States); Bristol (United States); Cambridge (Canada, New Zealand, United States); Canton (United States); Carlisle (United States); Chatham (United States); Chelmsford (United States); Chelsea (United States); Cheltenham (Australia); Chester (United States); Chesterfield (United States); Christchurch (New Zealand); Clifton (United States); Colchester (United States); Coventry (United States); Crosby (Isle of Man); Croydon (Australia); Denton (United States); Derby (United States); Derry (United States); Doncaster (Australia); Dover (United States); Durham (United States); Eastwood (Australia); Edmonton (Canada); Elgin (United States); Eltham (Australia); Enfield (United States); Exeter (United States); Falmouth (United States); Glasgow (United States); Gloucester (United States); Greenwich (United States); Guildford (Australia); Halifax (Canada); Hamilton (Bermuda, Canada, New Zealand, United States); Hampton (United States); Hastings (New Zealand, United States); Haverhill (United States); Horsham (Australia, United States); Ipswich (Australia); Irvine (United States); Kendal (Indonesia); Kensington (Australia); Kettering (United States); Lancaster (United States); Langley (Canada); Leek (Netherlands); Lincoln (United States); Liverpool (Australia); Livingston (Guatemala, United States); London (Canada); Manchester (United States); Mansfield (United States); Margate (United States); Middleton (United States); Milton (Canada, United States); Mitcham (Australia); Morley (Australia); Morningside (South Africa); Nelson (New Zealand); New Brighton (United States); Newmarket (Canada); Newport (United States); Northampton (United States); Norton (United States, Zimbabwe); Norwich (United States); Oxford (United States); Penrith (Australia); Perth (Australia); Peterborough (Canada); Plymouth (Montserrat, United States); Portsmouth (United States); Preston (Australia); Queensbury (United States); Radford (United States); Reading (United States); Richmond (Australia, Canada, New Zealand, United States); Ripon (United States); Rochester (United States); Ryde (Australia); Sale (Morocco); Salisbury (United States); Scarborough (Australia, Canada, Trinidad and Tobago, United States); Seaford (Australia, United States); Sherwood (United States); Shirley (United States); Shrewsbury (United States); Somerset (United States); Southampton (United States); Southport (Australia); Springfield (Canada, United States); St Albans (Australia); St Andrews (United States, as "St. Andrews"); St Ives (Australia); Stafford (United States); Stamford (United States); Stanley (Falkland Islands); Stratford (Canada, United States); Sudbury (United States); Swansea (United States); Tamworth (Australia); Taunton (United States); Thornton (United States); Tiverton (United States); Uxbridge (Canada); Wakefield (United States); Warrington (United States); Warwick (United States); Washington (United States); Wellington (New Zealand, United States); Westbury (United States); Weymouth (United States); Whitehaven (United States); Winchester (United States); Windsor (Canada, United States); Woodside (United States); Worcester (South Africa, United States); York (United States)

## Added abroad: 3

Maintirano and Tsiroanomandidy (Madagascar) and Ovruch urban hromada (Ukraine, Q30650069). All three are Wikidata edits since 12 Dec; Ovruch urban hromada was in the dropped list of the 12 Dec report and is back.

## Dropped: 0

No entry on `main` is gone.

## Renamed: 1

Nigeria, Q946097: "Ikere" on `main`, "Ikere Ekiti" now (a Wikidata label edit; it was "Ikere Ekiti" before the 12 Dec refresh).

## Positions

Lost: 0. Gained on an entry that stays: 0. Changed: 0. The 1,019 new UK entries with a position, and 2 of the 3 new entries abroad (Tsiroanomandidy and Ovruch urban hromada), account for the whole rise of 1,021, from 35,652 to 36,673.

## Aliases changed

- **Removed by the UK rule in this run (20 entries, 21 aliases; counted from the raw answers, which were not kept).** None of these aliases is in the file on `main` either (the old rule against `uk_names` removed them too), so against `main` they are unchanged. A place abroad no longer keeps an alias that is the name or alias of a UK region or place (0023, the 0020 rule now checked against the UK entries): Bendigo "Sandhurst"; Canterbury Region (New Zealand) "Canterbury"; County Louth "Louth"; Devonport (Australia) "Formby" and "Torquay"; Edinburgh of the Seven Seas "Edinburgh"; Folsom "Granite City"; Greater Sudbury "Sudbury"; Guangdong and Guangzhou "Canton"; Hamilton Parish (Bermuda) and Hamilton Township (United States) "Hamilton"; Kinston "Kingston"; Lower Saxony "NI"; Negros Island Region "NIR"; Plymouth Township "Plymouth"; Regional Municipality of Durham "Durham"; Regional Municipality of York "York"; Saint-Jean-sur-Richelieu "Dorchester"; Springfield Township "Springfield"; Town of Milton "Milton". The entries themselves are kept, and each still matches by its own name. The rule does not touch a UK entry's own aliases.
- **Wikidata edits (2 entries):** Horodok (Ukraine) lost the aliases "Grodek" and "Grodek Jagiellonski"; Mörbylånga Municipality (Sweden) gained "Mörbylånga kommun". Not traced further.

## Other things noticed

- "NI" is an alias of a UK entry (Northern Ireland, by Wikidata), so Lower Saxony no longer keeps it; the entry itself is unchanged.
- `source.query` is unchanged (the query templates did not change); only `source.downloaded` moved to 13 Dec 2026. The tool now asks for the UK's settlements and its islands, like any other country, with a `VALUES ?country { wd:Q145 }` line added when the query is sent.
- `tools/refresh_country_currencies.py` still adds the UK by hand; it is now redundant (noticed, not changed).
- Found in review: Kowloon Walled City (Q1022918, position 22.3323, 114.1903, in Hong Kong) is listed under the United Kingdom, because Wikidata reaches it under the UK. It is the only UK entry whose position is outside the British Isles. Leaving it out needs a query rule and a new run (noticed, not changed).
