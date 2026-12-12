# Place list refresh, 12 Dec 2026 (#270b)

The full refresh of `backend/src/app/data/places.json` after the `mul` label fix (#279) and the Latin-letter fix (#283). Data only: `tools/refresh_places.py` is unchanged in this PR. The owner chose "Accept 'mul' as a fallback" and "Own PR after the fix" on 11 Dec 2026. Every figure below compares the new file with the file on `main` (the one committed on 6 Dec and given positions on 11 Dec).

## The run

- Command: `tools/refresh_places.py` (generic User-Agent, no `--accept-drop`, no `--accept-position-loss`), wrapped in a small script that also saved the raw query answers so entries could be traced while writing this report (they were deleted afterwards to free disk space, so they are not kept); the drop guard compared with the file on `main`.
- Query time: 1,004 s (16 min 44 s); 21 min 4 s with the wait for the shared lock and start-up. The last full run, on 11 Dec 2026, took 16 min 38 s.
- The 0020 drop guard did **not** stop the run: the total rose, no country is gone and none lost more than half. The position guard did not stop it either: 0 positions lost.
- An earlier run the same day, before #283, gave the same result except for six entries (Łowicz, Hafnarfjörður and Plœmeur, which the old Latin-script test refused, and Erbaa, Karasu and Kericho, which Wikidata edited within hours) and one more drop (Ovruch urban hromada, below).
- **Angola** (Q916): all 140 entries are in the new file (the country and 139 places and regions), the same 140 as on `main`; its names come from `mul` labels where Wikidata has no English one. It shows in none of the drift lists. Test: `backend/tests/data/test_places.py::test_angola_is_back` (it passes on `main`'s file too: it guards against a later refresh losing Angola).
- **Łowicz** (Q109992, Poland) is kept: its English label is gone and its `mul` label "Łowicz" now passes the Latin-script test. So are Hafnarfjörður (Q103725, Iceland) and Plœmeur (Q128369, France), which were not on `main`'s list.

## Counts

| | `main` | New |
|---|---|---|
| country entries | 213 | 213 |
| region entries | 3,334 | 3,334 |
| place entries | 33,568 | 33,873 |
| total | 37,115 | 37,420 |
| with a position | 35,360 | 35,652 |
| file size | 2,744,727 bytes | 2,771,262 bytes |

The limit for this file is 3 MB (`.pre-commit-config.yaml`, `--maxkb=3072`, 3,145,728 bytes): about 374 KB (12%) is left.

## Positions

- Entries with a position: 35,360 before, 35,652 after (of 37,420).
- Lost: 0. Gained on an entry that stays: 1 (India, Q1025396). Changed: 2, both Wikidata edits: Morocco, Zghira Q8070008 (34.6369, -5.2158 to 34.6384, -5.2186), and Serbia, Bor Q462461 (44.1303, 22.1036 to 44.0833, 22.1).
- `source.positions` (the note the positions-only run wrote) is gone from the file: a full refresh reads P625 in its own queries, so `source.query` now holds it.

## Added: 326

Philippines 119, Bangladesh 102, Spain 14, Tanzania 8, United States 8, Belgium 7, Morocco 6, Poland 6, Italy 5, Turkey 5, France 4, Colombia 3, Ecuador 3, Greece 3, Ukraine 3, Brazil 2, Cuba 2, Germany 2, Israel 2, Kenya 2, Netherlands 2, Argentina 1, Australia 1, British Indian Ocean Territory 1, Canada 1, Guatemala 1, Guernsey 1, Hungary 1, Iceland 1, India 1, Indonesia 1, Mexico 1, Norway 1, Pakistan 1, Paraguay 1, Peru 1, Uganda 1, Uruguay 1, Venezuela 1.

Bangladesh (102): 56 are police-station areas named "... Thana" and 22 are "... Municipality" or "Paurashava" entries; Wikidata now has population and an English Wikipedia article for them. Philippines (119): towns and cities that lost their English label (see `mul` below). The other 105 are listed in full; the first 50 of the Bangladesh and Philippines ones follow.

Other countries (105):

- Argentina: El Palomar; Australia: Penrith; Belgium: Schaerbeek; Belgium: Molenbeek-Saint-Jean/Sint-Jans-Molenbeek; Belgium: Elsene/Ixelles; Belgium: Koekelberg; Belgium: Saint-Ghislain; Belgium: Bornem; Belgium: Charleroi; Brazil: Osasco; Brazil: Pernambuco; British Indian Ocean Territory: Diego Garcia; Canada: Fredericton; Colombia: Puerto Tejada; Colombia: Cúcuta; Colombia: Cota; Cuba: Ciego de Ávila; Cuba: Venezuela; Ecuador: Balzar; Ecuador: El Triunfo; Ecuador: Lomas de Sargentillo; France: Plœmeur; France: Sfax; France: Éragny-sur-Oise; France: Boulogne-sur-Mer; Germany: Aalen; Germany: Strausberg; Greece: Argos; Greece: Pyrgos; Greece: Efkarpia; Guatemala: La Gomera; Guernsey: Renonquet; Hungary: Kispest; Iceland: Hafnarfjörður; India: Pahāṛpur; Indonesia: Ciamis; Israel: Karmiel; Israel: Gilo; Italy: Carpi; Italy: Correggio; Italy: Sicily; Italy: Ispica; Italy: Tremestieri Etneo; Kenya: Nakuru; Kenya: Kericho; Mexico: Valle de Bravo; Morocco: Kalaat Bouqorra; Morocco: Issaguen; Morocco: Bab Berred; Morocco: Abdelghaya Souahel; Morocco: Younane; Morocco: Tamorot; Netherlands: 's-Hertogenbosch; Netherlands: Meerssen; Norway: Oslo; Pakistan: Kabal; Paraguay: Gran Asunción; Peru: Tingo María; Poland: Gryfino; Poland: Bytów; Poland: Żory; Poland: Rawicz; Poland: Rumia; Poland: Nowogard; Spain: Cieza; Spain: Almería; Spain: Elche; Spain: Níjar; Spain: Huércal-Overa; Spain: Martorell; Spain: El Plan; Spain: Algorta; Spain: Aluche; Spain: Alovera; Spain: Mijas; Spain: Aguadulce; Spain: La Ràpita; Spain: Triana; Tanzania: Mudida; Tanzania: Kidaru; Tanzania: Mbelekese; Tanzania: Msamalo; Tanzania: Mtekente; Tanzania: Nkonko; Tanzania: Ntwike; Tanzania: Nzihi; Turkey: Karasu; Turkey: Ayazağa; Turkey: Fethiye; Turkey: Erbaa; Turkey: Malazgirt; Uganda: Kyotera; Ukraine: Karlivka urban hromada; Ukraine: Khorol Hromada; Ukraine: Zviahel urban hromada; United States: Burton; United States: Brookhaven; United States: Jacksonville; United States: Harlem; United States: Juneau; United States: Broome County; United States: Lafayette County; United States: Campbell; Uruguay: Paysandú; Venezuela: Barcelona

Bangladesh, first 50 of 102:

- Khalishpur Thana; Shah Makdam Thana; Shahjahanpur Thana; Kotwali Thana; Islampur Municipality; Kalaroa Municipality; Keshabpur Municipalities; Golapganj Municipality; Bheramara Municipality; Mirkadim Municipality; Mirsharai Municipality; Jashore Municipality; Raipura Municipality; Lalmohan Municipality; Hazirhat Thana; Bangsal police station; Hatirjheel; Patenga Thana; Adabor Thana; Kadamtali Thana; New Market Thana; Uttar Khan Thana; Boalkhali Municipality; Tejgaon Industrial Area Thana; Patharghata Municipality; Sandwip Municipality; Hatiya Municipality; Gafargaon Municipality; Ishwarganj; Mohanganj Paurashava; Kalihati; Morrelgonj Municipality; Bera Municipality; Derai; Elenga; Kalabagan; Bonpara; Ghorashal; Dakshinkhan Thana; Banani (neighbourhood); Joydebpur Thana; Pirganj Municipality; Mohammadpur Thana; Dhanmondi Thana; Gulshan Thana; Shahbag; Pallabi Thana; Tejgaon Thana; Mirpur Thana; Gauripur

Philippines, first 50 of 119:

- Alabat; Calauag; Catanauan; General Nakar; Gumaca; Mauban; Mulanay; Sariaya; Tagkawayan; Unisan; Lucena; Merville; Moonwalk; Angono; Baras; Binangonan; Cainta; Cardona; Jalajala; Pililla; Rodriguez; San Mateo; Tanay; Teresa; Boac; Gasan; Mogpog; Torrijos; Abra de Ilog; Sablayan; Quiapo; Mansalay; Naujan; Puerto Galera; Ermita; El Nido; Pembo; Calabarzon; Mimaropa; Himamaylan; Makati; General Luna; Ayala Alabang; Valenzuela; Antipolo; Parañaque; Panglao; Baguio; Enrique B. Magalona; Libmanan

## Dropped: 21

Philippines 11, Mexico 3, United States 3, Italy 1, Palestine 1, South Sudan 1, Ukraine 1.

Each was checked in the query answers and, where noted, on Wikidata (EntityData and page history, 12 Dec 2026). None is a bug in the tool.

| Country | Entry | Why |
|---|---|---|
| Italy | Q4951156 Sicily | Sicily the island; Q1460, the region of Italy (also labelled "Sicily"), is new to the list and has more Wikipedia links, so the one-name-per-country rule keeps it. Italy still lists "Sicily" |
| Mexico | Q1962172 Matamoros | a smaller Matamoros loses the name to Q738353, now labelled "Matamoros" (was "Heroica Matamoros"); same name rule |
| Mexico | Q79918 Durango | state of Durango loses the name to the city Q112813, now labelled "Durango" (was "Victoria de Durango"); same name rule |
| Mexico | Q79952 Aguascalientes | state of Aguascalientes loses the name to the city Q200805, now labelled "Aguascalientes" (was "Aguascalientes City"); same name rule |
| Palestine | Q1524664 Gilo | Gilo is now listed under Israel (Wikidata's country statement changed); it is in Israel's list, not gone. For the owner: this is Wikidata's country statement, not a Layover choice |
| Philippines | Q103889 General Luna | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q131917 Naga | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q174162 Casiguran | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q187225 Mabini | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q196097 Calamba | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q274150 Bacolod | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q314486 Santo Tomas | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q314808 Hagonoy | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q40584 San Fernando | same name, same country: a newly listed item with more Wikipedia links takes the name; the old item was a smaller place of that name. The new item (Q55740) has an English label on Wikidata (12 Dec 2026), so it is probably not a `mul` arrival; the saved query answers were deleted to free disk space, so this was not confirmed |
| Philippines | Q50171 San Mateo | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| Philippines | Q816471 Santa Rita | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |
| South Sudan | Q25101043 Raga County | not in the query answer: an editor changed its type (P31) on 12 Dec 2026 at 15:53 UTC, so it no longer matches "human settlement" (a county of South Sudan) |
| Ukraine | Q30650069 Ovruch urban hromada | not in the query answer: Wikidata still has it (types Q4291381 and Q104841013, with population), but it no longer reaches "human settlement" through the class chain; the item itself was last edited on 9 Dec, so a class edit is the likely cause (not traced). It is an administrative unit (an urban hromada), not a place a traveller names |
| United States | Q490009 Lafayette County | same name, same country: a newly listed item with more Wikipedia links takes the name; the old item was a smaller place of that name. The new item (Q485383) has an English label and no `mul` one on Wikidata (12 Dec 2026), so it is not a `mul` arrival; why it is new to the list was not traced |
| United States | Q550032 Brookhaven | same name, same country: a newly listed item with more Wikipedia links takes the name; the old item was a smaller place of that name. The new item (Q154462) has an English label and no `mul` one on Wikidata (12 Dec 2026), so it is not a `mul` arrival; why it is new to the list was not traced |
| United States | Q577853 Jacksonville | same name, same country: a newly listed item with more Wikipedia links (a place that lost its English label and now arrives by its `mul` name) takes the name; the old item was a smaller place of that name |

The Philippines and United States rows are the one-name rule at work: for example "Naga" was Q131917 (population 42,270 in the answer) and is now Q2207 (Naga, Camarines Sur, with many more links), which had no English label and so was missing before. `main`'s list therefore holds the wrong Jacksonville (Q577853, 17,616 people) and no Jacksonville, Florida (Q16568); that is fixed.

## Renamed: 23

Mexico 9, Japan 3, Bangladesh 2, Spain 2, Argentina 1, China 1, Dominican Republic 1, Georgia 1, India 1, Nigeria 1, Samoa 1. One more entry changed kind: Serere District in Uganda (Q1114927) moved from region to place after two type edits on Wikidata at 19:28 UTC on 12 Dec.

| Country | Id | Before | After |
|---|---|---|---|
| Argentina | Q671742 | General Pueyrredón Partido | General Pueyrredon Partido |
| Bangladesh | Q21757105 | Saltha | Saltha Upazila |
| Bangladesh | Q3347829 | Saltha Upazila | Nagarkanda Upazila |
| China | Q125378 | Pudong | Pudong New Area |
| Dominican Republic | Q988413 | Luperon pto pta | Puerto Plata |
| Georgia | Q1953363 | Signagi Municipality | Sighnaghi Municipality |
| India | Q582993 | Amudalavalasa | Amadalavalasa |
| Japan | Q202907 | Otsu | Ōtsu-shi |
| Japan | Q386508 | Otsuki | Ōtsuki-shi |
| Japan | Q824020 | Maihara | Maibara |
| Mexico | Q112813 | Victoria de Durango | Durango |
| Mexico | Q189128 | León de Los Aldama | León |
| Mexico | Q200805 | Aguascalientes City | Aguascalientes |
| Mexico | Q207935 | Chilpancingo de los Bravo | Chilpancingo |
| Mexico | Q209034 | Toluca de Lerdo | Toluca |
| Mexico | Q40194 | Ecatepec de Morelos | Mazatlán |
| Mexico | Q738353 | Heroica Matamoros | Matamoros |
| Mexico | Q81398 | Acapulco de Juárez | Acapulco |
| Mexico | Q8969 | Cancun | Cancún |
| Nigeria | Q946097 | Ikere Ekiti | Ikere |
| Samoa | Q337519 | Savai'i | Savaiʻi |
| Spain | Q11974 | Las Palmas de Gran Canaria | Las Palmas |
| Spain | Q8826 | Palma | Palma de Mallorca |

All are Wikidata label edits. Notable: Q40194 was "Ecatepec de Morelos" on Mazatlán's position and is now "Mazatlán" (Wikidata fixed its error, so the new entry is right and the wrong alias "Edo de Méx" is gone); Mexican cities now use their short names (Durango, León, Toluca, Acapulco, Cancún); Q3347829 and Q21757105 in Bangladesh swapped labels on Wikidata (Saltha Upazila and Nagarkanda Upazila).

## Aliases changed by the Latin-letter fix (#283)

The same query answers were parsed with the old and the new `_fold`. The only entries that differ are the three above. For aliases, 105 entries gain at least one alias and 55 lose one:
- **Gained** (letters the old test refused): Polish (Łódź "Łodzi", Białystok "Biełastok", Nakło nad Notecią "Nakło", Lesser Poland Voivodeship "Małopolska Voivodeship", four "Gmina" entries such as "Łańcut"), Icelandic (Akureyri "Akureyrarkaupstaður", Reykjavík North and South, Northeast, Northwest, South Constituency), Danish and Norwegian (Bodø Municipality "Bodø" and "Bodø kommune", Brøndby Municipality "Brøndby", Copenhagen Municipality "Københavns Kommune", Faroe Islands "Færeyjar", Møre og Romsdal "Møre og Romsdal County", Trøndelag "Trøndelag county", Bærum, Færder, Halsnæs, Solrød and Sorø entries), Vietnamese (Đ: Hanoi "Đại La", Ho Chi Minh City "Gia Định", Châu Đốc, Lâm Đồng, Đắk Lắk and others), and some Turkish and other entries with ı, ð, œ, æ (Turkey, Belarus, Ukraine, Russia, Azerbaijan, Moldova, Bulgaria, Kosovo, Croatia, Libya, France "Vitræ", Armenia, Laos, Lithuania, Mauritius).
- **Lost**: aliases that are now seen as the name written without accents or with the plain letter, so they were duplicates, for example "Lodz" for Łódź, "Bodo" for Bodø, "Slupsk" for Słupsk, "Dak Lak" for Đắk Lắk, "Aydin" for Aydın. The backend folds the same way, so a traveller who types "Lodz" still matches the entry by its name. Nothing is lost for matching.
- Some gained aliases are other-language names in Latin script (for example Belarusian or Polish names for Ukrainian towns). They pass the existing alias rule (Latin script, at most 60 characters, no comma); this PR does not change that rule.

## Names that now come from a `mul` label

209 entries have no English label in the query answer and take their `mul` name. 200 are new to the list; 9 were on `main` and keep their names (Angola, Binche, Kruisem, Speyer, Bugasong, Padre Burgos, Pagbilao, Tagbilaran, and Łowicz, which was dropped by the old Latin-script test in an earlier run of this refresh but is on `main`).

By country: Philippines 122, Spain 12, Poland 7, Tanzania 7, Morocco 6, United States 6, Belgium 5, Italy 4, Colombia 3, Ecuador 3, France 3, Germany 3, Greece 3, Brazil 2, Cuba 2, Netherlands 2, Turkey 2, Angola 1, Argentina 1, Australia 1, British Indian Ocean Territory 1, Guatemala 1, Guernsey 1, Iceland 1, India 1, Indonesia 1, Israel 1, Kenya 1, Mexico 1, Norway 1, Paraguay 1, Peru 1, Uruguay 1, Venezuela 1.

- Spain (12): Aguadulce; Algorta; Aluche; Cieza; El Plan; Elche; Huércal-Overa; La Ràpita; Martorell; Mijas; Níjar; Triana
- Poland (7): Bytów; Gryfino; Nowogard; Rawicz; Rumia; Łowicz; Żory
- Tanzania (7): Kidaru; Mbelekese; Mtekente; Mudida; Nkonko; Ntwike; Nzihi
- Morocco (6): Abdelghaya Souahel; Bab Berred; Issaguen; Kalaat Bouqorra; Tamorot; Younane
- United States (6): Broome County; Burton; Campbell; Harlem; Jacksonville; Juneau
- Belgium (5): Binche; Bornem; Charleroi; Kruisem; Saint-Ghislain
- Italy (4): Carpi; Correggio; Ispica; Tremestieri Etneo
- Colombia (3): Cota; Cúcuta; Puerto Tejada
- Ecuador (3): Balzar; El Triunfo; Lomas de Sargentillo
- France (3): Boulogne-sur-Mer; Plœmeur; Éragny-sur-Oise
- Germany (3): Aalen; Speyer; Strausberg
- Greece (3): Argos; Efkarpia; Pyrgos
- Brazil (2): Osasco; Pernambuco
- Cuba (2): Ciego de Ávila; Venezuela
- Netherlands (2): 's-Hertogenbosch; Meerssen
- Turkey (2): Fethiye; Malazgirt
- Angola (1): Angola
- Argentina (1): El Palomar
- Australia (1): Penrith
- British Indian Ocean Territory (1): Diego Garcia
- Guatemala (1): La Gomera
- Guernsey (1): Renonquet
- Iceland (1): Hafnarfjörður
- India (1): Pahāṛpur
- Indonesia (1): Ciamis
- Israel (1): Karmiel
- Kenya (1): Nakuru
- Mexico (1): Valle de Bravo
- Norway (1): Oslo
- Paraguay (1): Gran Asunción
- Peru (1): Tingo María
- Uruguay (1): Paysandú
- Venezuela (1): Barcelona
- Philippines (122), first 50: Abra de Ilog; Agno; Alabat; Angeles; Angono; Antipolo; Aparri; Asingan; Ayala Alabang; Bacolod; Baguio; Balaoan; Bangar; Banilad; Baras; Basista; Bayambang; Bel-Air; Binangonan; Boac; Borongan; Bugasong; Cainta; Calabarzon; Calamba; Calatagan; Calauag; Candaba; Candijay; Canduman; Cardona; Casiguran; Catanauan; Dagupan; Don Bosco; Dumaguete; Echague; El Nido; Enrique B. Magalona; Ermita; Gasan; General Luna; General Mariano Alvarez; General Nakar; Guadalupe Nuevo; Guindulman; Gumaca; Hagonoy; Himamaylan; Ilagan

Flagged as odd for a UK traveller (none blocks anything):
- **Ayala Alabang, Bel-Air, Banilad, Harlem, Aluche, Triana, Kispest** are neighbourhoods; **Calabarzon** is a Philippine region, **Pernambuco** a Brazilian state, **Gran Asunción** a metropolitan area, **Broome County** and **Lafayette County** counties. Real, but not cities.
- **Pahāṛpur** (India) keeps its dot-below and macron, as Wikidata writes it.
- **Venezuela** (a place in Cuba), **Barcelona** (Venezuela), **Campbell** and **Burton** (United States) share names with better-known places; each entry is right for its own country.
- Ukraine adds three "hromada" entries and Bangladesh the "Thana" entries: Wikidata's names for administrative areas, not what a traveller types.

## Other things noticed

- **Sfax (Q46325) is also listed under France**, as well as Tunisia: Wikidata gives it two countries (P17). The tool never types or removes a place, so the entry stays. Tracked in #281.
- **Gilo** moved from Palestine to Israel because Wikidata's country statement changed (above). It is Wikidata's statement, not Layover's; the owner may want to look at it.
