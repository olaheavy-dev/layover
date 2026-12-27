# Place list refresh, 26 Dec 2026 (#467, #418, #490, #491)

The full refresh of `backend/src/app/data/places.json` for the [place list job](../superpowers/plans/2026-12-26-place-list.md). The tool cannot take only this job's changes, so the file also carries every other Wikidata change since the refresh of 21 Dec 2026 (all tool output, no hand edits). Every figure compares the new file with the file on `main` (the 21 Dec refresh with the disputed-places table of 24 Dec), by Wikidata ID and country.

## For the owner to decide or check

1. **"DC" and "D.C." now mean only Dasmariñas, in the Philippines.** Wikidata removed both aliases from the District of Columbia and "D.C." from Washington, D.C. "Washington DC" still finds Washington. Choice: add "DC" back for Washington with a row in `tools/data/place-aliases.json` (as was done for "US"), or leave it.
2. **"Ferizaj", in Kosovo, can no longer be found.** A Wikidata edit of 25 Dec renamed Q738901 to "Uroševac" (the Serbian name) and the list holds no alias for it. Choice: add "Ferizaj" back with an alias row, or leave it until Wikidata settles.
3. **Three towns for the three islands**, chosen by the agent under the rule for islands (the main coastal town, owner, 22 Dec 2026). The owner has not seen them:

| Island | Town (Wikidata ID) | Why |
|---|---|---|
| Rarotonga | Avarua (Q170482) | Wikidata's capital of Rarotonga and of the Cook Islands, on the north coast |
| Aitutaki | Arutanga (Q2717494) | "town in Aitutaki" on Wikidata, on the west coast; Wikidata names no capital for Aitutaki |
| Niue | Alofi (Q30966) | Wikidata's capital of Niue, on the west coast |

4. **A trip to Tokelau** asks "Which town in Tokelau should this trip be about?". Tokelau has no town or island on the list, so the only answer is "carry on without a place". Vatican City behaves the same today. No wording changed.

## The run

- Command: `tools/refresh_places.py` (generic User-Agent, no `--accept-drop`, no `--accept-position-loss`). Query time: about 17 minutes (not timed to the second).
- One earlier run that day was refused by the drop guard and wrote nothing: "Ireland falls from 58 to 27 entries". Wikidata was changing Ireland's (Q27) English label, and queries minutes apart answered "Ireland" and "Republic of Ireland", which split the country in two. The tool now takes each row's country by its ID, and a listed country keeps its name.
- After the run, `--reapply-alias-rules` (no download) took off one alias: "el panteón de Adolf hitler" on San Pablo Atlazalpan, Mexico, which is vandalism on Wikidata. It is a row in the recorded alias list.
- `source.downloaded` is 26 Dec 2026; `source.query` changed (sitelinks, capitals and the added places).

## Counts

| | `main` | New |
|---|---|---|
| country entries | 215 | 218 |
| region entries | 3,328 | 3,328 |
| place entries | 34,886 | 34,902 |
| total | 38,429 | 38,448 |
| file size | 2,857,467 bytes | 2,863,933 bytes |

The limit is 3 MiB (3,145,728 bytes). The new file `place_links.json` holds 4,362 figures in 83,714 bytes (the plan estimated about 50 KB; it now covers countries and regions too).

## Country names kept against a new label

None: the run printed no kept name. Ireland has all 58 of its entries under "Ireland", with "Republic of Ireland" as an alias.

## Moved: 1

- Yakassé-Feyassé (Q3571353): France to Ivory Coast, by the disputed-places table (#490). A trip already saved under France opens as saved.

## Added: 29

8 come from this job: the three countries, Rarotonga and Aitutaki (#491), and the capitals Luxembourg City, City of San Marino and Djibouti City (#418; each keeps its old name as an alias). The other 21 are Wikidata changes, not traced further.

| Entry | Country | Kind |
|---|---|---|
| Jiangzhang Town (Q13696967) | China | place |
| Aitutaki (Q223379) | Cook Islands | place |
| Cook Islands (Q26988) | Cook Islands | country |
| Rarotonga (Q471793) | Cook Islands | place |
| Djibouti City (Q3604) | Djibouti | place |
| Chenôve (Q20319) | France | place |
| L'Étang-Salé (Q1014771) | France | place |
| Le Raincy (Q259203) | France | place |
| Morangis (Q1365599) | France | place |
| Ollioules (Q840237) | France | place |
| Saint-François (Q608483) | France | place |
| Saint-Gilles (Q243024) | France | place |
| Saint-Jean-de-Luz (Q232135) | France | place |
| Saint-Orens-de-Gameville (Q1429082) | France | place |
| Woippy (Q22300) | France | place |
| Kewaigue (Q10984336) | Isle of Man | place |
| Luxembourg City (Q1842) | Luxembourg | place |
| Niue (Q34020) | Niue | country |
| Raduzhny (Q184537) | Russia | place |
| City of San Marino (Q1848) | San Marino | place |
| Stenungsund (Q1001939) | Sweden | place |
| Farkwa (Q5435392) | Tanzania | place |
| Jangalo (Q6153996) | Tanzania | place |
| Tokelau (Q36823) | Tokelau | country |
| Lozova urban hromada (Q65204382) | Ukraine | place |
| Merefa Urban Hromada (Q56374955) | Ukraine | place |
| Ovruch urban hromada (Q30650069) | Ukraine | place |
| Zlatopil urban hromada (Q101013941) | Ukraine | place |
| Liberty County (Q487692) | United States | place |

## Dropped: 10

All are Wikidata changes. Wikidata now gives Bouc-Bel-Air, Issoire, Pointe-à-Pitre, Rive-de-Gier and Tarascon fewer than 15,000 people; Sange has no English Wikipedia article. The entries for Monserrat and the Hanover district of Mitte have a type that is no longer a settlement (not traced further). Raduzhny and Liberty County each swapped to another item of the same name.

| Entry | Country | Kind |
|---|---|---|
| Monserrat (Q1027282) | Argentina | place |
| Sange (Q10367644) | Democratic Republic of the Congo | place |
| Bouc-Bel-Air (Q117438) | France | place |
| Issoire (Q133824) | France | place |
| Pointe-à-Pitre (Q335322) | France | place |
| Rive-de-Gier (Q659298) | France | place |
| Tarascon (Q234924) | France | place |
| Mitte (Q883803) | Germany | place |
| Raduzhny (Q184562) | Russia | place |
| Liberty County (Q26719) | United States | place |

## Renamed: 15

| Was | Now | Country |
|---|---|---|
| Abadan Etrap (Q304522) | Büzmeýin | Turkmenistan |
| Autonomous Republic of Adjara (Q45693) | Adjara | Georgia |
| Bezirk Mitte (Q163966) | Mitte | Germany |
| Boda Bazar (Q4089935) | Boda | Bangladesh |
| Caucete (Q2280901) | Rojas | Argentina |
| Ferizaj (Q738901) | Uroševac | Kosovo |
| Governador Edison Lobão (Q2012559) | Ribeirãozinho do Maranhão | Brazil |
| Mhlontlo Local Municipality (Q1926544) | Kumkani Mhlontlo Local Municipality | South Africa |
| Municipio 6 of Milan (Q4024695) | Municipio 6 | Italy |
| Ngquza Hill Local Municipality (Q2194994) | Ingquza Hill Local Municipality | South Africa |
| Pravdinsk, Balakhna (Q4375848) | Pravdinsk | Russia |
| Rybnitsa (Q216363) | Rîbnița | Moldova |
| Sokhumi (Q40811) | Sukhumi | Georgia |
| Zone 5 of Milan (Q2648246) | Municipio 5 | Italy |
| Zone 7 of Milan (Q2647784) | Municipio 7 | Italy |

Besides Ferizaj above, the item listed as "Caucete" now carries the name, description and Wikipedia page of Rojas (edited on 26 Dec), so "Caucete" is no longer found. A trip saved under an old name opens as it was saved.

## Newly shared names: 10

Counted over names and aliases, folded as the app reads them (2,177 shared names before, 2,185 after).

- "san marino", "luxembourg", "luxemburg" and "djibouti": the country and its capital (#418). The name alone still means the country.
- "saint gilles": Belgium and France.
- "cok": the Cook Islands and Kigali.
- "hokkaidou": Hokkaido Prefecture and Hokkaidō.
- "municipio 5", "municipio 6" and "municipio 7": two Milan entries each.

No longer shared: "dc" and "d c" (see above).

## No kind changes. Positions: 5 changed

Suhl (Germany) lost its one position. Torre del Mar, San Pedro de Alcántara (Spain), Kara (Togo) and Mountain View (United States) moved.

## Aliases on entries that stay: 60 added, 22 dropped, on 49 entries

- Andorra (Andorra): +[] -['AND']
- Boda (Bangladesh): +['Boda Bazar'] -['Boda']
- Antwerp (Belgium): +['Antwerpen'] -[]
- Comines-Warneton (Belgium): +['Komen-Waasten'] -[]
- Ghent (Belgium): +['Gent'] -[]
- Alberta (Canada): +[] -['AB']
- Chengdu (China): +[] -['Baghshūr']
- China (China): +['Chinese PR', "Chinese People's Republic", 'Mainland China', "The People's Republic of China"] -['P.R.C.', 'The PRC', "the People's Republic of China"]
- Rijeka (Croatia): +['Sankt Veit an der Flaum'] -[]
- Falkland Islands (Falkland Islands): +['Malvines'] -[]
- Adjara (Georgia): +['Autonomous Republic of Adjara'] -[]
- Sukhumi (Georgia): +['Sokhumi'] -['Sukhumi']
- Mitte (Germany): +['Bezirk Mitte'] -[]
- Chalcis (Greece): +['Chalkís'] -['Chalkis']
- Xanthi (Greece): +[] -['KSánthi']
- Dadra and Nagar Haveli district (India): +['Dadra & Nagar Haveli', 'Dadra and Nagar Haveli'] -[]
- Metropolitan City of Naples (Italy): +[] -['contiene entità territoriale amministrativa']
- Municipio 5 (Italy): +['Zone 5 of Milan'] -[]
- Municipio 6 (Italy): +['Municipio 6 of Milan'] -[]
- Municipio 7 (Italy): +['Zone 7 of Milan'] -[]
- Naples (Italy): +['Napule'] -[]
- Hokkaido Prefecture (Japan): +['Hokkaidou'] -[]
- Kitakyūshū (Japan): +['Kitakyuushuu', 'Kitakyuushuu-shi'] -[]
- Pavlodar (Kazakhstan): +[] -['Pavldar']
- Uroševac (Kosovo): +[] -['Uroševac']
- Laos (Laos): +['LPDR', 'Laotian PDR', "Laotian People's Democratic Republic", 'PDR Laos', 'PDRL', "People's Democratic Republic of Laos"] -[]
- Johor Bahru (Malaysia): +[] -['Iskandar Puteri']
- Putrajaya (Malaysia): +[] -['Federal Territory of Purajaya']
- Rîbnița (Moldova): +['Rybnitsa'] -['Rîbnița']
- Bergen op Zoom (Netherlands): +['Markiezenstad'] -[]
- North Korea (North Korea): +['KDPR', 'KPDR', 'Korean DPR', "Korean Democratic People's Republic", 'Korean PDR', "Korean People's Democratic Republic", 'PDR Korea', 'PDRK', "People's Democratic Republic of Korea"] -[]
- Pyongyang (North Korea): +['Phyŏngyang', 'P’yŏngyang'] -[]
- Calauag (Philippines): +['Municipality of Calauag'] -[]
- Don Salvador Benedicto (Philippines): +['DSB'] -[]
- Legazpi (Philippines): +['Legaspi'] -[]
- Magdalena (Philippines): +['Municipality of Magdalena'] -[]
- Morong (Philippines): +['Municipality of Morong'] -[]
- Vigan (Philippines): +['Dakbayan sa Vigan'] -[]
- Jeddah (Saudi Arabia): +['Jeddah City'] -[]
- Ingquza Hill Local Municipality (South Africa): +['Ingquza Hill', 'Ngquza Hill Local Municipality'] -[]
- Kumkani Mhlontlo Local Municipality (South Africa): +['Mhlontlo Local Municipality'] -[]
- Xàbia (Spain): +['Jávea', 'Xàbia/Jávea'] -[]
- Develi (Turkey): +['Everek'] -[]
- Büzmeýin (Turkmenistan): +[] -['Buzmeyin']
- Horodok (Ukraine): +[] -['Grodek', 'Grodek Jagiellonski']
- District of Columbia (United States): +[] -['D.C.', 'DC']
- Miami (United States): +['The 305', 'Vice City'] -[]
- Washington, D.C. (United States): +['Washington D.C.', 'Washington DC'] -['D.C.']
- Đồng Đăng (Vietnam): +['Thị Trấn Đồng Đăng'] -[]

## The other data files

| File | What changed |
|---|---|
| `country_codes.json` | CK, NU and TK; the places' own codes follow the added and dropped places. Western Sahara's row date went: the whole file is dated 26 Dec |
| `country_currencies.json` | New Zealand dollar for the three; no other currency changed. Read 26 Dec, so the sample money cards show that date |
| `territory_currencies.json` | Not committed: only its date changed |
| `trip_islands.json` | 25 rows (Rarotonga, Aitutaki and Niue) |
| `fcdo_pages.json` | GOV.UK's shared page for the three; Yakassé-Feyassé's own row removed. The tool dated every row 26 Dec |
| `frontend/src/lib/nearMe/towns.json` | 1,164 towns (Kewaigue added) |

The holiday library has a calendar for CK, NU and TK. All three use the New Zealand dollar. The time zones at the three towns are Pacific/Rarotonga and Pacific/Niue.
