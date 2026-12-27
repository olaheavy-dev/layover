"""Make backend/src/app/data/places.json from Wikidata: the fixed list of real places for web search.

Run from the repository root:

    uv run --no-project --python "$(cat .python-version)" python3 tools/refresh_places.py

Standard library only. Needs the network, so it is never part of `make check`.

What goes in the list: every sovereign state (Q3624078); each state's first-level regions
("contains the administrative territorial entity", P150); and every city, town, other human
settlement (Q486972 and its subclasses) and island (Q23442) with a population (P1082) of 15,000
or more (municipalities, Q15284, too: Wikidata calls Valencia, Spain only a municipality), or that is the current
capital of a sovereign state (P1376, with the state's P36 statement for it not ended or deprecated) whatever its
population (decision 0026, #395: Valletta), and only when it has an
English Wikipedia article (owner's choice, 6 Dec 2026, #210; countries and regions always stay). For the Crown
Dependencies and Overseas Territories there is no population floor, but the article is still needed (#214). Each entry has
Wikidata's English label as its name (or its "mul" label when it has no English one: Angola, Q916; owner's choice, 11 Dec 2026, #270), the English aliases and the "mul" (multiple languages) aliases of 3 or more folded letters that a UK traveller could type (Latin script, at most 60
characters, no comma, no repeat of the name) and the name of its country; a long country label such as "Kingdom of
the Netherlands" becomes its short name when Wikidata lists that as an alias. Jersey, Guernsey and the Isle of Man
(CROWN_DEPENDENCIES, owner's choice, 5 Dec 2026) and the 14 British Overseas Territories (OVERSEAS_TERRITORIES,
owner's choice, 6 Dec 2026) are added to the country set, so they are country entries and their own regions,
settlements and islands are listed, although Wikidata gives them P17 = the United Kingdom. A country's English short
name (P1813, for example "USA") is added to its aliases. Any alias that folds to fewer than 3 characters is dropped
unless it is an English alias that is exactly 2 ASCII capitals ("US", "DC"; not "by", "oz" or "Am"; #226); a "mul" alias has no such exception (#308, owner, 14 Dec 2026). The United Kingdom (Q145) follows the same rule as every other country (decision 0023, 13 Dec 2026): a
country entry, its first-level regions (England, Scotland, Wales, Northern Ireland), and its cities, towns and islands
of 15,000 people or more (or a national capital, decision 0026) with an English Wikipedia article; an item Wikidata
also reaches under another country (Saint Helier
under Jersey, Suakin under Sudan) is listed only there. The tool never types a place or a position: the list is only
what Wikidata returns. Hand-kept tables change that. The first is the table of places in disputed areas,
tools/data/disputed-places.json (#287, owner's choice, 24 Dec 2026: "Follow GOV.UK"). For each place it names the
country whose GOV.UK travel advice page covers it, with the page, a quote and the date read; the place is left once,
under that country (or left out, where the row names another entry for the same area). It also holds the Western
Sahara country entry, which is not a sovereign state on Wikidata. It is applied last, and a row that matches no
place stops the tool. `--apply-disputed` applies it to the file given by --output with no download. After a refresh,
every place whose country changed since the compared list is printed under "Needs the owner", in the table or not.

The second is the recorded alias list, tools/data/place-aliases.json (#308, owner's
choice, 14 Dec 2026): each row names a Wikidata ID that is already in the list and an alias to add to it or take off it,
with its reason, issue and date. It never adds an entry, a name or a position, and a row for an ID not in the list stops
the tool. It is applied after Wikidata's aliases and before the generic-word, short-alias and UK rules.

Service: query-next.wikidata.org is Wikidata's own query service built on QLever, with the same CC0
Wikidata data. Wikidata lists it at https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service. The old
endpoint (query.wikidata.org) stays available until June 2027, according to that page, but it stops any
query after 60 seconds and timed out on large countries; this one answered Germany's full settlements
query in 1.5 seconds. QLever needs explicit PREFIX lines, which the old service added by itself. A
generic User-Agent is enough here. The population bands and the splitting below stay, as a guard
against time-outs (TIMEOUT_SECONDS here, or the service stopping a query).

Positions (#240): each query also reads P625 "coordinate location" (CC0; https://www.wikidata.org/wiki/Property:P625),
as `?positions`: every statement's rank and its WKT point, "PreferredRank POINT(<lon> <lat>)", joined by "|". An entry
gets a fifth field, `position`, `[lat, lon]` to 4 places (tools/position.py), and has none when Wikidata has none. With
several values the tool keeps the preferred-rank one; with no preferred rank it needs exactly one normal value;
deprecated values are never used; it never averages. A point of 0, 0, out of range, or on another globe is dropped.

Guard: a refresh, full or positions-only, that would strip positions from entries that stay in the list is refused
when it loses more than 0.25% of the file's positions (MAX_POSITION_LOSS, the agent's call: a lost answer for one chunk
of 200 IDs is 200 of 35,360 positions, 0.57%), unless --accept-position-loss is given. The 0020 drop guard is unchanged.

Positions only (`--positions-only`, the plan's fallback "P625 as a separate query joined by ID"): reads the file given by
--output, asks for P625 of its entries' IDs only, 200 at a time, and rewrites it with `position` set from the answer
(and removed where the answer has none). No entry is added, dropped or renamed, so it also works when a full refresh
would change the list for another reason. `source.positions` records its date, licence and query; `source.downloaded`
and `source.query` still describe the list.

Why: a web search query is built from a place on this list, never from the traveller's own words
(docs/superpowers/specs/2026-12-04-web-search-place-and-topic-design.md). Wikidata is CC0.

A row takes its country by the country's Wikidata ID, never from the label in its own answer, and a country
in the compared list keeps the name it has there. The four queries can be answered differently while a label
is being changed (Ireland, Q27, on 26 Dec 2026: "Ireland" in one and "Republic of Ireland" in another), which
split the country in two; and saved trips, the disputed-places table and other data files are keyed by the
country's name. When Wikidata would give another name, the tool keeps ours, adds Wikidata's label as an alias
and prints it under "Needs the owner". Only a country new to the list takes its name from the label and the
short-name rule.

A capital whose label is its country's name ("Luxembourg") is named with Wikidata's alias "X City", or
else "City of X", and keeps the old label as an alias (#418). With neither alias it stays out. No name is
made up.

The Cook Islands, Niue and Tokelau are not sovereign states on Wikidata. They are country entries because
GOV.UK has a travel advice page for them (#491). tools/data/added-places.json adds Rarotonga and Aitutaki by
ID, under the population floor, each with its reason; a row Wikidata returns nothing for stops the tool.

tools/data/kept-names.json keeps a name the list had when Wikidata changes it (Ferizaj, owner, 27 Dec 2026),
with Wikidata's new name as an alias; each row has its reason, source and dates, and one that matches no entry
stops the tool. Two countries with one name, or places under a country with no country entry, stop it too.

`--apply-tables` applies the added places, the kept names and the recorded alias list to the file given by
--output without querying the whole list again. It asks Wikidata only for an added item the file does not hold,
and for the link count of a listing that newly shares a name, and records both under `source.applied`. The same
tables give the same entries in a full refresh. It trusts the file it is given: there is no drop guard here, a row
deleted from a table is not undone, and the table of disputed places is not applied. A full refresh does all three.

A full refresh also writes place_links.json beside the list (#467): how many Wikipedia and sister-site pages
link to each listing that shares a name or an alias with another (Wikidata's sitelink count, CC0). The app
puts the best-known place first with it. A listing with no count is left out, never written as 0.

When a name appears twice in one country, the item with more Wikipedia links (then the more populous) is kept. A name in two countries
(Valencia in Spain and Venezuela) keeps both. Four queries run, not one, because a query that takes too
long is stopped; the settlement and island queries also run for groups
of countries (a `VALUES ?country` line added when the query is sent), halving a group the service
stops.

The file's `source.query` holds the four templates from `build_queries`, the two territory templates
from `build_territory_queries` and the query for the places added by ID. The queries actually sent are
those templates with the `VALUES ?country` line (`_run_for_countries`) and, for a country fetched in
bands, the narrowed population filter (`_band_query`): the templates plus this code reproduce them.

Safety: the file is written to a temporary file and swapped in. A refresh that loses more than 10% of the entries, more
than half of a country that had 20 or more, or a whole country is refused unless --accept-drop is given.

User-Agent: a generic one is enough. To send your own (a name and contact details), set
WIKIDATA_USER_AGENT before a refresh (docs/references/data-sources.md).
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from position import round_position  # noqa: E402

SPARQL_URL = "https://query-next.wikidata.org/sparql"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent / "backend" / "src" / "app" / "data" / "places.json"
# The list the drop guard compares a refresh with, unless --compare-with says another.
DEFAULT_COMPARE = DEFAULT_OUTPUT
# The recorded alias list (#308): aliases to add to or take off places already in the list, each with its reason.
ALIASES_PATH = Path(__file__).resolve().parent / "data" / "place-aliases.json"
# Places in disputed areas and the country each takes, hand-kept (#287).
DISPUTED_PATH = Path(__file__).resolve().parent / "data" / "disputed-places.json"
# Western Sahara (Q6250), the Cook Islands (Q26988), Niue (Q34020) and Tokelau (Q36823): not sovereign states on
# Wikidata, and country entries here because GOV.UK has a travel advice page for each (#287, #491). They join the
# country set, so a place Wikidata puts only there is listed too, under the same population floor as anywhere.
ADVICE_COUNTRIES = ("Q6250", "Q26988", "Q34020", "Q36823")
# Places under the floor that join by ID, each with its reason (#491).
ADDED_PATH = Path(__file__).resolve().parent / "data" / "added-places.json"
# The names the list keeps when Wikidata changes them (owner, 27 Dec 2026), by ID, each with its reason and source.
KEPT_PATH = Path(__file__).resolve().parent / "data" / "kept-names.json"
# The sitelink counts, written beside the list (#467).
LINKS_NAME = "place_links.json"
# Generic on purpose: it names no person and no project.
DEFAULT_USER_AGENT = "places-refresh/1.0 (python-urllib)"
TIMEOUT_SECONDS = 120
MIN_POPULATION = 15000
UK = "Q145"
UK_NAME = "United Kingdom"  # the country key of the UK entries in places.json (decision 0023)
COUNTRY_GROUP = 3
MAX_ALIAS_LENGTH = 60
FIELDS = ["id", "name", "kind", "aliases", "position"]
# A single large country whose query the service still stops is fetched in bands:
# (low, high) with the low end included and the high end excluded; None means no upper end.
POPULATION_BANDS: tuple[tuple[int, int | None], ...] = ((MIN_POPULATION, 30000), (30000, 100000), (100000, None))

Row = dict[str, Any]


_DROPPED = (http.client.RemoteDisconnected, http.client.IncompleteRead)


class QueryTimeout(Exception):
    """The Query Service stopped a query that ran too long."""

_PREFIXES = (
    "PREFIX wd: <http://www.wikidata.org/entity/>\n"
    "PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
    "PREFIX p: <http://www.wikidata.org/prop/>\n"
    "PREFIX ps: <http://www.wikidata.org/prop/statement/>\n"
    "PREFIX pq: <http://www.wikidata.org/prop/qualifier/>\n"
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
    "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
    "PREFIX schema: <http://schema.org/>\n"
    "PREFIX wikibase: <http://wikiba.se/ontology#>\n"
)
# An item's country, or the country that country belongs to: Amsterdam is in Netherlands (Q55), which is
# in the sovereign Kingdom of the Netherlands (Q29999). The second hop skips a middle country that has ended
# (a dissolution date, P576): Kowloon Walled City (Q1022918) is in British Hong Kong (Q1054923), which ended and
# whose country is the United Kingdom, so the walled city is not a UK place (#309).
_P17_COUNTRY = (
    "{ ?item wdt:P17 ?country } UNION "
    "{ ?item wdt:P17 ?mid . ?mid wdt:P17 ?country . FILTER NOT EXISTS { ?mid wdt:P576 [] } }"
)
_ITEM_COUNTRY = "{ " + _P17_COUNTRY + " } ."
# For a territory: Wikidata also puts some of its places in it only by location (P131), with P17 = the United Kingdom
# (Providenciales: P131 = Turks and Caicos Islands).
_TERRITORY_COUNTRY = "{ " + _P17_COUNTRY + " } UNION { ?item wdt:P131+ ?country } ."
# P625 coordinate location, with each statement's rank (#240): the rank decides which value is kept.
_POSITIONS_SELECT = (
    '(GROUP_CONCAT(DISTINCT CONCAT(STRAFTER(STR(?rank), "#"), " ", STR(?coord)); separator="|") AS ?positions)'
)
# English aliases come in ?aliases and "mul" (multiple languages) ones in ?mulAliases. Wikidata's bots move an English alias
# that other languages share to "mul" (Newcastle, Q1425428, on 16 Nov 2025), so reading only English lost it (#308, owner,
# 14 Dec 2026: "Read multi-language names"). A "mul" alias must fold to 3 letters or more (`_mul_aliases`): 92 two-letter
# "mul" codes ("UK" for India's Uttarakhand and the United Kingdom) made new "which country?" clashes (owner, 14 Dec 2026: "Skip 2-letter, keep US by hand").
_TAIL = (
    # An English label, else the "mul" (multiple languages) one: Wikidata is replacing English labels that equal the
    # "mul" label with it (Angola, Q916; owner's choice, 11 Dec 2026, #270). parse_results picks the English one first.
    '  OPTIONAL { ?item rdfs:label ?itemLabel . FILTER(LANG(?itemLabel) = "en") }\n'
    '  OPTIONAL { ?item rdfs:label ?itemMul . FILTER(LANG(?itemMul) = "mul") }\n'
    "  FILTER(BOUND(?itemLabel) || BOUND(?itemMul))\n"
    '  OPTIONAL { ?country rdfs:label ?countryLabel . FILTER(LANG(?countryLabel) = "en") }\n'
    '  OPTIONAL { ?country rdfs:label ?countryMul . FILTER(LANG(?countryMul) = "mul") }\n'
    "  FILTER(BOUND(?countryLabel) || BOUND(?countryMul))\n"
    '  OPTIONAL { ?item skos:altLabel ?alias . FILTER(LANG(?alias) = "en") }\n'
    '  OPTIONAL { ?item skos:altLabel ?mulAlias . FILTER(LANG(?mulAlias) = "mul") }\n'
    "  OPTIONAL { ?item p:P625 ?statement . ?statement ps:P625 ?coord ; wikibase:rank ?rank }\n"
    "}\n"
    "GROUP BY ?item ?itemLabel ?itemMul ?country ?countryLabel ?countryMul ?population"
)
# Jersey, Guernsey and the Isle of Man: not sovereign states and not part of the United Kingdom, but common UK
# holiday places. Wikidata gives them P17 = the United Kingdom. They are added to the country set (not listed by
# hand as places), so the settlement and island queries run over them like any country (owner's choice, 5 Dec 2026).
CROWN_DEPENDENCIES = ("Q785", "Q25230", "Q9676")
# The British Overseas Territories: every instance of "British Overseas Territory" (Q46395) that Wikidata listed
# on 6 Dec 2026, read with a live query. Wikidata also gives them P17 = the United Kingdom, but a UK traveller
# goes there on holiday, so they are country entries like the Crown Dependencies (owner's choice, 6 Dec 2026:
# "Add them as places (Recommended)"). Montserrat, Gibraltar, British Antarctic Territory, Turks and Caicos
# Islands, Saint Helena, Ascension and Tristan da Cunha, Bermuda, Anguilla, British Virgin Islands, South Georgia
# and the South Sandwich Islands, Pitcairn Islands, Akrotiri and Dhekelia, British Indian Ocean Territory,
# Cayman Islands, Falkland Islands.
OVERSEAS_TERRITORIES = (
    "Q13353", "Q1410", "Q165783", "Q18221", "Q192184", "Q23635", "Q25228",
    "Q25305", "Q35086", "Q35672", "Q37362", "Q43448", "Q5785", "Q9648",
)
NOT_UK = CROWN_DEPENDENCIES + OVERSEAS_TERRITORIES
_ADDED_IDS = " ".join("wd:" + q for q in NOT_UK + ADVICE_COUNTRIES)


def _country_set(var: str) -> str:
    """A pattern that binds ?var to a sovereign state that is not dissolved, a Crown Dependency, a British
    Overseas Territory or Western Sahara."""
    return (
        f"{{ ?{var} wdt:P31 wd:Q3624078 . FILTER NOT EXISTS {{ ?{var} wdt:P576 [] }} }} "
        f"UNION {{ VALUES ?{var} {{ {_ADDED_IDS} }} }}\n"
    )


_SOVEREIGN = _country_set("country")
# The sitelink count of a country or region. Not ?sitelinks: that one decides which of two items of one name the
# list keeps, and countries and regions have never counted there.
_WIKI_LINKS = "  OPTIONAL { ?item wikibase:sitelinks ?sites }\n"
# A national capital stays whatever its population (decision 0026, owner's choice, 20 Dec 2026, #395): the item is
# "capital of" (P1376) a sovereign state that still exists, and that state's capital statement (P36) for it has no
# end date and is not deprecated. The end-date test leaves out former capitals (Memphis, Edo) and the odd P1376 on a
# Burundi commune; the rank test leaves out a deprecated P36 statement (a wrong or replaced capital).
# Valletta has 5,197 people on Wikidata, under the floor.
_CAPITAL = (
    "?item wdt:P1376 ?capitalOf . ?capitalOf wdt:P31 wd:Q3624078 . "
    "FILTER NOT EXISTS { ?capitalOf wdt:P576 [] } "
    "?capitalOf p:P36 ?capitalStatement . ?capitalStatement ps:P36 ?item . "
    "FILTER NOT EXISTS { ?capitalStatement pq:P582 [] } "
    "?capitalStatement wikibase:rank ?capitalRank . FILTER(?capitalRank != wikibase:DeprecatedRank) "
    "OPTIONAL { ?item wdt:P1082 ?pop }"
)
# ?capitalIn is the row's country when the item is its current capital (#418). Its own OPTIONAL, not the variable of
# the floor's capital branch: a large capital matches both halves of that UNION, and QLever leaves a joined list out
# altogether when one of its rows has no value.
_CAPITAL_FLAG = (
    "  OPTIONAL { ?country p:P36 ?held . ?held ps:P36 ?item ; wikibase:rank ?heldRank . "
    "FILTER(?heldRank != wikibase:DeprecatedRank) FILTER NOT EXISTS { ?held pq:P582 [] } "
    "BIND(?country AS ?capitalIn) }\n"
)
_POPULATION = f"  {{ ?item wdt:P1082 ?pop . FILTER(?pop >= {MIN_POPULATION}) }} UNION {{ {_CAPITAL} }}\n"


_ARTICLE = "?article schema:about ?item . ?article schema:isPartOf <https://en.wikipedia.org/> ."


def _population_query(kind_clause: str, territory: bool = False) -> str:
    """The settlement or island query. It also returns ?articles, how many English Wikipedia articles the item has
    (#210). For a territory (a Crown Dependency or Overseas Territory) there is no population floor but the
    article is required (#214)."""
    # Camps (Q1326028, which holds internment and labour camps) are not towns (#210).
    camps = "  FILTER NOT EXISTS { ?item wdt:P31/wdt:P279* wd:Q1326028 }\n" if "Q486972" in kind_clause else ""
    population = "  OPTIONAL { ?item wdt:P1082 ?pop }\n" if territory else _POPULATION
    article = f"  {_ARTICLE}\n" if territory else f"  OPTIONAL {{ {_ARTICLE} }}\n"
    return _PREFIXES + (
        "SELECT ?item ?itemLabel ?itemMul ?country ?countryLabel ?countryMul (MAX(?pop) AS ?population) (MAX(?links) AS ?sitelinks) "
        '(GROUP_CONCAT(DISTINCT STR(?capitalIn); separator="|") AS ?capitals) '
        '(COUNT(DISTINCT ?article) AS ?articles) (GROUP_CONCAT(DISTINCT ?alias; separator="|") AS ?aliases) (GROUP_CONCAT(DISTINCT ?mulAlias; separator="|") AS ?mulAliases) '
        + _POSITIONS_SELECT
        + " WHERE {\n"
        f"  {kind_clause}\n"
        f"{population}"
        f"{article}"
        f"{camps}"
        "  ?item wikibase:sitelinks ?links .\n"
        f"  {_TERRITORY_COUNTRY if territory else _ITEM_COUNTRY} {_SOVEREIGN}"
        f"{_CAPITAL_FLAG}"
        + _TAIL.replace("?countryMul ?population", "?countryMul")
    )


def build_queries() -> dict[str, str]:
    """The four SPARQL queries, by name."""
    countries = _PREFIXES + (
        "SELECT ?item ?itemLabel ?itemMul ?country ?countryLabel ?countryMul (GROUP_CONCAT(DISTINCT ?alias; separator=\"|\") AS ?aliases) (GROUP_CONCAT(DISTINCT ?mulAlias; separator=\"|\") AS ?mulAliases) "
        "(GROUP_CONCAT(DISTINCT ?short; separator=\"|\") AS ?shortNames) (MAX(?sites) AS ?wikiLinks) " + _POSITIONS_SELECT + " WHERE {\n"
        f"  {_country_set('item')}"
        "  BIND(?item AS ?country)\n"
        '  OPTIONAL { ?item wdt:P1813 ?short . FILTER(LANG(?short) = "en") }\n'
        f"{_WIKI_LINKS}"
        + _TAIL.replace(" ?population", "").replace(
            '  OPTIONAL { ?item skos:altLabel ?alias . FILTER(LANG(?alias) = "en") }\n',
            # The English Wikipedia title is a common name too: "China" for "People's Republic of China".
            '  OPTIONAL {\n'
            '    { ?item skos:altLabel ?alias . FILTER(LANG(?alias) = "en") }\n'
            '    UNION { ?sitelink schema:about ?item . ?sitelink schema:isPartOf <https://en.wikipedia.org/> . ?sitelink schema:name ?alias }\n'
            '  }\n',
        )
    )
    regions = _PREFIXES + (
        "SELECT ?item ?itemLabel ?itemMul ?country ?countryLabel ?countryMul (GROUP_CONCAT(DISTINCT ?alias; separator=\"|\") AS ?aliases) (GROUP_CONCAT(DISTINCT ?mulAlias; separator=\"|\") AS ?mulAliases) (MAX(?sites) AS ?wikiLinks) "
        + _POSITIONS_SELECT
        + " WHERE {\n"
        f"  {_SOVEREIGN}"
        # Regions of the country, and of a country (Q6256) that is part of it (the Dutch provinces).
        "  { ?country wdt:P150 ?item } UNION { ?part wdt:P17 ?country . ?part wdt:P31 wd:Q6256 . ?part wdt:P150 ?item }\n"
        "  FILTER NOT EXISTS { ?item wdt:P576 [] }\n"
        f"{_WIKI_LINKS}"
        + _TAIL.replace(" ?population", "")
    )
    return {
        "countries": countries,
        "regions": regions,
        # Q15284 (municipality) as well as Q486972 (human settlement): Wikidata classes Valencia, Spain
        # (Q8818, about 840,000 people) only as "municipality of Spain", which is not a settlement.
        "settlements": _population_query(_SETTLEMENT_KIND),
        "islands": _population_query(_ISLAND_KIND),
    }


_SETTLEMENT_KIND = "?item wdt:P31/wdt:P279* ?kind . VALUES ?kind { wd:Q486972 wd:Q15284 }"
_ISLAND_KIND = "?item wdt:P31/wdt:P279* wd:Q23442 ."


def build_territory_queries() -> dict[str, str]:
    """The settlement and island queries for the Crown Dependencies and Overseas Territories: no population floor,
    an English Wikipedia article required."""
    return {
        "settlements": _population_query(_SETTLEMENT_KIND, territory=True),
        "islands": _population_query(_ISLAND_KIND, territory=True),
    }


def load_added(path: Path | None = None) -> Row:
    """The table of places added by ID, as written in `tools/data/added-places.json`."""
    return json.loads((path or ADDED_PATH).read_text(encoding="utf-8"))


def build_added_query(ids: list[str]) -> str:
    """The query for the places added by ID: as a territory's, so with no population floor, an English Wikipedia
    article required. The IDs go into the query text, so each must be a Q-number."""
    bad = [i for i in ids if not re.fullmatch(r"Q[0-9]+", i)]
    if bad:
        raise ValueError(f"{len(bad)} IDs are not Q-numbers")
    return _population_query("VALUES ?item { " + " ".join("wd:" + i for i in ids) + " }", territory=True)


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def _label(b: dict[str, Any], var: str) -> str:
    """The English label of ?item or ?country, else its "mul" label (#270), else "" (the item is then dropped).

    A "mul" label is used only in Latin script, the test aliases pass (`_useful_alias`): 0019 keeps names
    a UK traveller could type."""
    english = b.get(f"{var}Label", {}).get("value", "")
    if english:
        return english
    mul = b.get(f"{var}Mul", {}).get("value", "")
    if mul and all(c.isascii() for c in _fold(mul) if c.isalpha()):
        return mul
    return ""


# Latin letters that Unicode NFKD does not fold, mapped to their usual ASCII forms (#280): without this, a
# Latin-script name such as Łowicz or Hafnarfjörður failed the Latin-script test. It must stay the same as
# the backend's table (`_FOLD` in backend/src/app/tools/folding.py), which matches what travellers type:
# otherwise the refresh could drop an alias as a duplicate that the backend would not match.
# tools/test_refresh_places.py checks that the two tables are equal.
_LATIN_WITHOUT_DECOMPOSITION = str.maketrans({
    "Ł": "L", "ł": "l", "Đ": "D", "đ": "d", "Ð": "D", "ð": "d", "Ø": "O", "ø": "o",
    "Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe", "ß": "ss", "Þ": "Th", "þ": "th", "ı": "i",
})


def _fold(text: str) -> str:
    """Letters without accents, lower case: only used to spot duplicates and Latin script."""
    text = text.translate(_LATIN_WITHOUT_DECOMPOSITION)
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def _useful_alias(alias: str) -> bool:
    """An alias a UK traveller could type: Latin script, at most 60 characters."""
    if len(alias) > MAX_ALIAS_LENGTH or "," in alias:
        return False  # a comma means "place, region": a label, not another name
    return all(c.isascii() for c in _fold(alias) if c.isalpha())


# Words that are not names of one place (agent's call, with its register line): as an alias they would send a
# search to the wrong place. Folded. They are dropped as aliases only, never as an entry's own name.
GENERIC_ALIASES = frozenset(
    {
        "village", "the village", "settlement", "the settlement", "town", "city", "capital", "port", "cape", "old town",
        "downtown", "main island", "big island", "island", "harbour", "harbor", "centre", "center", "the district",
        "the mainland", "the north", "the mountain", "the hub", "the loop", "the spring", "the heights",
    }
)


def _search_fold(text: str) -> str:
    """Close to `app.tools.folding.fold`, which this script can't import: no accents, lower case, and every run
    of non-word characters is one space. It uses the same letter table as `fold` (`_LATIN_WITHOUT_DECOMPOSITION`),
    but leaves out its apostrophe table and its removal of invisible characters. Those can only make this count fewer characters, so the refresh never
    keeps an alias that the backend's committed-file test (which uses the real `fold`) rejects."""
    return " ".join(re.sub(r"[\W_]+", " ", _fold(text)).split())


def _is_code(alias: str) -> bool:
    """2 ASCII capitals, perhaps written with dots, spaces or a sign ("U.S.", "B&H"), and no digit."""
    return not any(c.isdigit() for c in alias) and re.fullmatch(r"[A-Z]{2}", re.sub(r"[\W_]+", "", alias)) is not None


def _long_enough(alias: str) -> bool:
    """An alias must be 3 characters or more once the web search folds it, counting its letters and digits
    without the spaces (#226): shorter ones ("by", "li", "Sé", ".re", "Ky.") are ordinary words or fragments that
    send a search to the wrong place, and one that folds to nothing matches any text. The one exception is a
    code: exactly 2 ASCII capitals once dots, spaces and signs are left out ("US", "U.S.", "DC", "D.C.", "B&H"),
    with no digit. Applies to every kind of place."""
    if _is_code(alias):
        return True
    return len(_search_fold(alias).replace(" ", "")) >= 3


def _mul_aliases(joined: str) -> str:
    """The "mul" aliases that fold to 3 letters or more, joined by "|" (owner, 14 Dec 2026). Unlike an English alias,
    a "mul" one gets no two-capitals exception: "UK", "CA" and "U.S." are ignored here."""
    stripped = (re.sub(r" \([^)]*\)$", "", a) for a in joined.split("|"))  # as `_clean_aliases` does
    return "|".join(a for a in stripped if len(_search_fold(a).replace(" ", "")) >= 3)


def _clean_aliases(name: str, raw: str) -> list[str]:
    """Aliases worth keeping: Latin script, not a duplicate, and long enough (see `_long_enough`)."""
    seen = {_fold(name)}
    kept: list[str] = []
    for alias in sorted({re.sub(r" \([^)]*\)$", "", a) for a in raw.split("|") if a}):
        folded = _fold(alias)
        if folded in seen or not _useful_alias(alias):
            continue
        if not _long_enough(alias):
            continue
        seen.add(folded)
        kept.append(alias)
    return kept


_WKT = re.compile(r"POINT\((-?[0-9.]+) (-?[0-9.]+)\)")


def _position(positions: str) -> list[float] | None:
    """`[lat, lon]` from the query's ?positions, or None.

    The preferred-rank values are used when there are any, otherwise the normal ones; deprecated values and
    anything that is not a plain WGS84 `POINT(<lon> <lat>)` (another globe, a word) are left out. Exactly one
    distinct point must remain, so several that differ give None: the tool never averages."""
    by_rank: dict[str, set[tuple[float, float]]] = {"PreferredRank": set(), "NormalRank": set()}
    for entry in positions.split("|"):
        rank, _, point = entry.partition(" ")
        match = _WKT.fullmatch(point)
        if rank not in by_rank or match is None:
            continue
        found = round_position(match.group(2), match.group(1))  # the point is longitude first
        if found is not None:
            by_rank[rank].add(found)
    chosen = by_rank["PreferredRank"] or by_rank["NormalRank"]
    if len(chosen) != 1:
        return None
    lat, lon = next(iter(chosen))
    return [lat, lon]


_KINDS = {"countries": "country", "regions": "region", "settlements": "place", "islands": "place", "added": "place"}


_LONG_PREFIXES = ("Kingdom of the ", "Kingdom of ", "People's Republic of ", "Republic of ")


def _short_country_names(payloads: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Long country label to short name, only where Wikidata itself lists the short form as an alias."""
    short: dict[str, str] = {}
    for b in payloads.get("countries", {"results": {"bindings": []}})["results"]["bindings"]:
        label = _label(b, "item")
        # "mul" too: Wikidata moves a short name there (Ireland, Q27, 26 Dec 2026).
        aliases = [a for key in ("aliases", "mulAliases") if key in b for a in b[key]["value"].split("|")]
        for prefix in _LONG_PREFIXES:
            if label.startswith(prefix) and label[len(prefix) :] in aliases:
                short[label] = label[len(prefix) :]
                break
    return short


def _population_value(b: dict[str, Any]) -> float:
    """The row's population as a number, used only to rank duplicates. A capital with no P1082 comes back from the
    service with a blank-node ID in ?population (MAX of nothing), which counts as 0.0 here: it is never shown."""
    try:
        return float(b["population"]["value"])
    except (KeyError, ValueError):
        return 0.0


def _links_value(b: dict[str, Any]) -> int:
    """The row's sitelink count, or 0 when the answer has none."""
    try:
        return int(float(b.get("sitelinks", b.get("wikiLinks", {}))["value"]))
    except (KeyError, ValueError):
        return 0


def _capital_name(b: dict[str, Any], country_id: str, name: str, country: str, raw: str) -> str:
    """The name of a capital whose label is its country's name: Wikidata's alias "X City", or else "City of X",
    as Wikidata writes it (#418). The name as it was for any other place, and when neither alias exists."""
    capitals = {_qid(uri) for uri in b.get("capitals", {}).get("value", "").split("|")}
    if country_id not in capitals or _fold(name) != _fold(country):
        return name
    aliases = {_fold(a): a for a in sorted(raw.split("|"), reverse=True) if _useful_alias(a)}
    for wanted in (f"{name} City", f"City of {name}"):
        if _fold(wanted) in aliases:
            return aliases[_fold(wanted)]
    return name


def _listed_countries(
    payloads: dict[str, dict[str, Any]], known: dict[str, str], notes: list[str]
) -> dict[str, str]:
    """Each country entry's name, by ID: the one in `known`, else Wikidata's label, shortened where it has a short
    name. A kept name that differs from Wikidata's goes into `notes`."""
    short = _short_country_names(payloads)
    names: dict[str, str] = {}
    for b in payloads.get("countries", {"results": {"bindings": []}})["results"]["bindings"]:
        cid, label = _qid(b["item"]["value"]), _label(b, "item")
        given = short.get(label, label)
        names[cid] = known.get(cid) or given
        if given and names[cid] != given:
            notes.append(f"{cid} keeps the country name {names[cid]!r}; Wikidata now gives {given!r}")
    ids: dict[str, list[str]] = {}
    for cid, name in names.items():
        if name and not re.fullmatch(r"Q\d+", name):
            ids.setdefault(name, []).append(cid)
    shared = [f"{' and '.join(found)} are both {name!r}" for name, found in sorted(ids.items()) if len(found) > 1]
    if shared:
        raise SystemExit(f"Two countries have one name, so nothing was written: {'; '.join(shared)}.")
    return names


def parse_results(
    payloads: dict[str, dict[str, Any]],
    recorded: Row | None = None,
    known: dict[str, str] | None = None,
    notes: list[str] | None = None,
) -> list[Row]:
    """Wikidata's JSON results into the place list: one entry per name and country, the United Kingdom included.

    `recorded` is the recorded alias list (`load_extra_aliases`); without it no alias is added or removed by hand.
    `known` is the country names of the compared list, by ID, which are kept; `notes` takes a line for each one
    Wikidata would now name otherwise."""
    short = _short_country_names(payloads)
    known = known or {}
    countries = _listed_countries(payloads, known, [] if notes is None else notes)
    # An item Wikidata also reaches under another country is not listed under the United Kingdom: Saint Helier
    # (Jersey) comes back through the UK too (P17/P17), and so do Suakin (Sudan) and the islands Ireland and Cyprus. It
    # stays in its own country only, and must not be listed twice (decision 0023, the same rule `uk_names` had).
    elsewhere = {
        _qid(b["item"]["value"])
        for q in ("regions", "settlements", "islands")
        for b in payloads.get(q, {"results": {"bindings": []}})["results"]["bindings"]
        if _qid(b["country"]["value"]) != UK
    }
    best: dict[tuple[str, str], tuple[tuple[int, float, float], Row]] = {}
    # A country is listed once, as a country: a region, settlement or island row with a country entry's own item ID
    # is that country again under another label (Ireland, Q27: Wikidata calls it "Republic of Ireland" and also
    # reaches it as an island), so it is left out whatever its name.
    country_rows = payloads.get("countries", {"results": {"bindings": []}})["results"]["bindings"]
    country_ids = {_qid(b["item"]["value"]) for b in country_rows}
    for query_name, kind in _KINDS.items():
        for b in payloads.get(query_name, {"results": {"bindings": []}})["results"]["bindings"]:
            item = _qid(b["item"]["value"])
            if kind != "country" and item in country_ids:
                continue
            name = _label(b, "item")
            country_id = _qid(b["country"]["value"])
            # By ID. The row's own label is read only for a country with no entry at all, which the queries,
            # asking for one set of countries, do not give.
            label = _label(b, "country")
            country = countries.get(country_id) or known.get(country_id) or short.get(label, label)
            if country_id == UK and (item in elsewhere or item in NOT_UK):
                continue
            label_given, listed = name, countries.get(item, "") if kind == "country" else ""
            if listed and not re.fullmatch(r"Q\d+", listed):
                name = listed  # also when Wikidata gives no label: a country never loses its entry
            if not name or not country or re.fullmatch(r"Q\d+", name) or re.fullmatch(r"Q\d+", country):
                continue  # no English or mul label (Wikidata may return the bare Q-number)
            raw = b["aliases"]["value"] if "aliases" in b else ""
            if "mulAliases" in b:
                raw += "|" + _mul_aliases(b["mulAliases"]["value"])
            if label_given != name and not re.fullmatch(r"Q\d+", label_given):
                raw += "|" + label_given  # Wikidata's label stays findable as an alias
            if kind == "place":
                renamed = _capital_name(b, country_id, name, country, raw)
                if renamed != name:
                    raw, name = raw + "|" + name, renamed
            aliases = _clean_aliases(name, raw)
            aliases = [a for a in aliases if _fold(a) not in GENERIC_ALIASES]
            if kind == "country" and "shortNames" in b:
                # English short names (P1813: "USA", "UAE") are added after the alias filter.
                known = {_fold(name)} | {_fold(a) for a in aliases}
                extra = {s for s in b["shortNames"]["value"].split("|") if s and _fold(s) not in known and _long_enough(s)}
                aliases = sorted(set(aliases) | extra)
            if kind == "place" and int(b.get("articles", {}).get("value", "0")) < 1:
                continue  # no English Wikipedia article (#210): a place a traveller would not ask about
            population = _population_value(b)
            # Wikipedia links first: Wikidata records a second, near-empty item for some places (Lisbon,
            # Q33690701, 1 link) with an older, higher population than the real one (Q597, 267 links).
            links = float(b["sitelinks"]["value"]) if "sitelinks" in b else 0.0
            row = {"id": item, "name": name, "aliases": aliases, "country": country, "kind": kind}
            position = _position(b["positions"]["value"]) if "positions" in b else None
            if position is not None:
                row["position"] = position
            if _links_value(b) > 0:
                row["links"] = _links_value(b)
            key = (name, country)
            # A country entry beats a place of the same name in the same country (Luxembourg, Japan);
            # otherwise the item with more Wikipedia links wins, then the more populous.
            rank = (1 if kind == "country" else 0, links, population)
            if key not in best or rank > best[key][0]:
                best[key] = (rank, row)
    rows = apply_alias_rules([row for _, row in best.values()], recorded)
    return sorted(rows, key=lambda p: (p["name"], p["country"]))


def _check_countries(rows: list[Row]) -> None:
    """Stops the tool when places are listed under a country that has no country entry."""
    listed = {row["country"] for row in rows if row["kind"] == "country"}
    missing = sorted({row["country"] for row in rows} - listed)
    if missing:
        raise SystemExit(f"No country entry for {', '.join(missing)}, so nothing was written.")


def load_kept(path: Path | None = None) -> Row:
    """The table of kept names as written in `tools/data/kept-names.json`."""
    return json.loads((path or KEPT_PATH).read_text(encoding="utf-8"))


def apply_kept_names(rows: list[Row], table: Row, notes: list[str]) -> list[Row]:
    """The places with the kept names applied (a new list, sorted as `render` writes it).

    The name Wikidata gives stays findable as an alias. A row never adds an entry: one that matches no place stops
    the tool, and so does a name another entry of the same country has. `notes` takes a line for each change."""
    out = [{**row, "aliases": list(row["aliases"])} for row in rows]
    for entry in table["places"]:
        qid, name = entry["wikidata"], entry["name"]
        found = [row for row in out if row["id"] == qid]
        if not found:
            raise SystemExit(f"kept-names.json: {qid} ({name!r}) is not in the place list, so nothing was written.")
        for row in found:
            if row["name"] == name:
                continue
            if any(other["id"] != qid and (other["name"], other["country"]) == (name, row["country"]) for other in out):
                raise SystemExit(f"kept-names.json: another entry of {row['country']} is called {name!r}, so nothing was written.")
            note = f"{qid} keeps the name {name!r}; Wikidata now gives {row['name']!r}"
            if note not in notes:
                notes.append(note)
            aliases = {a for a in [*row["aliases"], row["name"]] if _fold(a) != _fold(name)}
            row["name"], row["aliases"] = name, sorted(aliases)
    return sorted(out, key=lambda p: (p["name"], p["country"]))


def _shared_key(name: str) -> str:
    """A name as the app's `fold` reads it: `_search_fold`, with its apostrophes and invisible characters."""
    visible = "".join(c for c in name if unicodedata.category(c) != "Cf")
    return _search_fold(re.sub("[\u2019\u2018\u201b\u02bc\u02bb\u2032\u00b4\u0060\uff07]", "'", visible))


def _shared_ids(rows: list[Row]) -> set[str]:
    """The IDs that share a name or an alias with another listing."""
    named: dict[str, set[tuple[str, str]]] = {}
    for row in rows:
        for name in (row["name"], *row["aliases"]):
            named.setdefault(_shared_key(name), set()).add((row["id"], row["country"]))
    return {qid for listings in named.values() if len(listings) > 1 for qid, _ in listings}


def build_links(rows: list[Row]) -> dict[str, int]:
    """Each ID that shares a name or an alias with another listing, and its sitelink count, in ID order. A listing
    with no count is left out."""
    shared = _shared_ids(rows)
    links = {row["id"]: row["links"] for row in rows if row["id"] in shared and row.get("links")}
    return {qid: links[qid] for qid in sorted(links, key=lambda q: (len(q), q))}


def render_links(links: dict[str, int], downloaded: str) -> str:
    """place_links.json, one place per line."""
    about = (
        "How many Wikipedia and sister-site pages link to each place that shares a name or an alias with another "
        "(Wikidata's sitelink count). It orders those places, best known first, and is never shown (#467). A place "
        "with no figure is left out. Made by tools/refresh_places.py."
    )
    source = {"name": "Wikidata", "url": SPARQL_URL, "licence": "CC0", "downloaded": downloaded}
    body = ",\n".join(f"    {json.dumps(qid)}: {count}" for qid, count in links.items())
    return f'{{\n  "about": {json.dumps(about)},\n  "source": {json.dumps(source)},\n  "links": {{\n{body}\n  }}\n}}\n'


def load_extra_aliases(path: Path = ALIASES_PATH) -> Row:
    """The recorded alias list (#308) as written in `tools/data/place-aliases.json`."""
    return json.loads(path.read_text(encoding="utf-8"))


def apply_extra_aliases(rows: list[Row], extra: Row) -> list[Row]:
    """The places with the recorded aliases added and removed; only the `aliases` of a listed place change.

    A row never adds an entry, a name, a country, a kind or a position, and an alias equal to the entry's own name is not
    added. A row for an ID that is not in `rows` stops the tool (SystemExit): a wrong ID must be fixed, not skipped."""
    out = [{**row, "aliases": list(row["aliases"])} for row in rows]
    copies: dict[str, list[Row]] = {}
    for row in out:
        copies.setdefault(row["id"], []).append(row)
    for kind in ("add", "remove"):
        for entry in extra.get(kind, []):
            places = copies.get(entry["wikidata"])
            if not places:
                raise SystemExit(f"place-aliases.json: {entry['wikidata']} ({entry['alias']!r}) is not in the place list, so nothing was written.")
            for place in places:
                if kind == "add":
                    if _fold(entry["alias"]) != _fold(place["name"]) and _fold(entry["alias"]) not in {_fold(a) for a in place["aliases"]}:
                        place["aliases"] = sorted({*place["aliases"], entry["alias"]})
                else:
                    place["aliases"] = [a for a in place["aliases"] if _fold(a) != _fold(entry["alias"])]
    return out


def load_disputed(path: Path | None = None) -> Row:
    """The table of places in disputed areas as written in `tools/data/disputed-places.json`."""
    return json.loads((path or DISPUTED_PATH).read_text(encoding="utf-8"))


def apply_disputed(rows: list[Row], table: Row) -> tuple[list[Row], list[str]]:
    """The places with the table applied (a new list, sorted as `render` writes it), and notes for the owner.

    A row leaves its place once, under `take`: the copy already there is kept, or else one is moved there. `take` null
    leaves the place out, because `same_as` is another entry for the same area. A row that matches no place, or names a
    country that is not listed, stops the tool (SystemExit): the table must be fixed, not skipped. A copy under a
    country the row does not name is dropped too, and noted."""
    out = [dict(row) for row in rows]
    listed_ids = {row["id"] for row in out}
    for added in table.get("countries", []):
        if added["wikidata"] not in listed_ids:
            country = {"id": added["wikidata"], "name": added["name"], "aliases": list(added["aliases"]), "country": added["name"], "kind": "country"}
            if added.get("position"):
                country["position"] = list(added["position"])
            out.append(country)
    countries = {row["country"] for row in out if row["kind"] == "country"}
    copies: dict[str, list[Row]] = {}
    for row in out:
        copies.setdefault(row["id"], []).append(row)
    notes: list[str] = []
    dropped: set[int] = set()
    for entry in table.get("places", []):
        qid, take = entry["wikidata"], entry["take"]
        found = copies.get(qid, [])
        # A place left out is matched by the entry it is the same as, so applying the table twice is safe.
        if not (found if take is not None else copies.get(entry["same_as"])):
            raise SystemExit(f"disputed-places.json: {qid} ({entry['name']!r}) matches no place in the list, so nothing was written.")
        for row in found:
            if row["name"] != entry["name"]:
                raise SystemExit(f"disputed-places.json: {qid} is called {entry['name']!r}, but the list has {row['name']!r}, so nothing was written.")
        if take is not None and take not in countries:
            raise SystemExit(f"disputed-places.json: {qid} takes {take!r}, which is not a listed country, so nothing was written.")
        for row in found:
            if row["country"] != take and row["country"] not in entry["drops"]:
                notes.append(f"{qid} {entry['name']}: also listed under {row['country']}, which its table row does not name")
        if take is None:
            dropped.update(id(row) for row in found)
            continue
        kept = next((row for row in found if row["country"] == take), found[0])
        kept["country"] = take
        dropped.update(id(row) for row in found if row is not kept)
    return sorted((row for row in out if id(row) not in dropped), key=lambda p: (p["name"], p["country"])), notes


def moved_places(before: list[Row], after: list[Row]) -> list[str]:
    """One line for each place listed in both whose countries differ."""

    def by_id(rows: list[Row]) -> dict[str, tuple[str, set[str]]]:
        found: dict[str, tuple[str, set[str]]] = {}
        for row in rows:
            found.setdefault(row["id"], (row["name"], set()))[1].add(row["country"])
        return found

    old, new = by_id(before), by_id(after)
    return [
        f"{qid} {new[qid][0]}: {', '.join(sorted(old[qid][1]))} -> {', '.join(sorted(new[qid][1]))}"
        for qid in sorted(old.keys() & new.keys())
        if old[qid][1] != new[qid][1]
    ]


def formerly(table: Row) -> dict[str, list[str]]:
    """Each place's ID and the countries the table took it from, so the app still finds it named with one of them.
    A place left out passes them to the entry that is the same area (`same_as`)."""
    found: dict[str, set[str]] = {}
    for entry in table.get("places", []):
        if entry.get("match") == "error":
            continue  # a wrong country in Wikidata was never right, so nobody should find the place by it
        found.setdefault(entry["wikidata"] if entry["take"] is not None else entry["same_as"], set()).update(entry["drops"])
    return {qid: sorted(found[qid]) for qid in sorted(found)}


def newly_shared(before: list[Row], after: list[Row]) -> list[str]:
    """One line for each place listed under several countries that was not listed under all of them before."""

    def by_id(rows: list[Row]) -> dict[str, tuple[str, set[str]]]:
        found: dict[str, tuple[str, set[str]]] = {}
        for row in rows:
            found.setdefault(row["id"], (row["name"], set()))[1].add(row["country"])
        return found

    old, new = by_id(before), by_id(after)
    return [
        f"{qid} {name}: listed under {', '.join(sorted(countries))}"
        for qid, (name, countries) in sorted(new.items())
        if len(countries) > 1 and not countries <= old.get(qid, ("", set()))[1]
    ]


def _changes(before: list[Row], after: list[Row]) -> list[str]:
    """The owner's lines for what changed between two lists."""
    moves, shared = moved_places(before, after), newly_shared(before, after)
    lines = [f"places that moved between countries: {len(moves)}", *moves] if moves else []
    return lines + ([f"places newly listed under several countries: {len(shared)}", *shared] if shared else [])


def _reviewed(table: Row) -> Row:
    """What the file's `source` says about the hand-kept table."""
    return {"table": "tools/data/disputed-places.json", "read": table["read"]}


def _needs_owner(lines: list[str]) -> None:
    if lines:
        print("Needs the owner:\n  " + "\n  ".join(lines))


def apply_alias_rules(rows: list[Row], extra: Row | None = None) -> list[Row]:
    """The alias rules that come after Wikidata's aliases, in order (a new list; the rows are not changed).

    1. The recorded alias list, when given. 2. The Latin-script, comma, length, generic-word and short-alias rules, for the aliases it added.
    3. The UK rule (agent's call, 0020, now checked against the UK entries, 0023): a non-UK place's alias that is the
    name or alias of a UK region or place is dropped, so "Edinburgh" must not reach Edinburgh of the Seven Seas. A
    place's own name is never dropped, so real same-name places (Stanley) still clash, and a UK place's aliases are
    never touched. The UK country entry's own names ("the UK", "Great Britain") are not part of the set."""
    if extra:
        added = {(e["wikidata"], _fold(e["alias"])) for e in extra.get("add", [])}
        rows = apply_extra_aliases(rows, extra)
        for row in rows:
            row["aliases"] = [
                a for a in row["aliases"]
                if (row["id"], _fold(a)) not in added
                or (_useful_alias(a) and _fold(a) not in GENERIC_ALIASES and _long_enough(a))
            ]
    uk_folded = {
        _fold(n) for row in rows if row["country"] == UK_NAME and row["kind"] != "country" for n in [row["name"], *row["aliases"]]
    }
    return [
        {**row, "aliases": [a for a in row["aliases"] if _fold(a) not in uk_folded]}
        if row["kind"] != "country" and row["country"] != UK_NAME
        else row
        for row in rows
    ]


POSITION_CHUNK = 200  # IDs per query: a GET URL carries them all, and 500 gave HTTP 414 (URI too long)


def chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[start : start + size] for start in range(0, len(items), size)]


def build_positions_query(ids: list[str]) -> str:
    """P625 with each statement's rank, for these items only (the plan's fallback: joined by ID). The IDs go into
    the query text, so each must be a Q-number."""
    bad = [i for i in ids if not re.fullmatch(r"Q[0-9]+", i)]
    if bad:
        raise ValueError(f"{len(bad)} IDs are not Q-numbers")
    return _positions_query(" ".join("wd:" + i for i in ids))


def _positions_query(items: str) -> str:
    return _PREFIXES + (
        f"SELECT ?item {_POSITIONS_SELECT} WHERE {{\n"
        f"  VALUES ?item {{ {items} }}\n"
        "  OPTIONAL { ?item p:P625 ?statement . ?statement ps:P625 ?coord ; wikibase:rank ?rank }\n"
        "}\n"
        "GROUP BY ?item"
    )


def fetch_positions(ids: list[str]) -> dict[str, str]:
    """The ?positions text of each item that has any, by ID."""
    found: dict[str, str] = {}
    for chunk in chunks(ids, POSITION_CHUNK):
        for b in _tries(build_positions_query(chunk), 3):
            if "positions" in b and b["positions"]["value"]:
                found[_qid(b["item"]["value"])] = b["positions"]["value"]
    return found


def build_links_query(ids: list[str]) -> str:
    """The sitelink count of these items only, for `--apply-tables`."""
    bad = [i for i in ids if not re.fullmatch(r"Q[0-9]+", i)]
    if bad:
        raise ValueError(f"{len(bad)} IDs are not Q-numbers")
    values = " ".join("wd:" + i for i in ids)
    return _PREFIXES + f"SELECT ?item ?sites WHERE {{\n  VALUES ?item {{ {values} }}\n  ?item wikibase:sitelinks ?sites\n}}"


def fetch_rows(query: str) -> list[Any]:
    """One small query's rows, tried up to 3 times."""
    return _tries(query, 3)


def _fetch_one(query: str) -> dict[str, Any]:
    agent = os.environ.get("WIKIDATA_USER_AGENT") or DEFAULT_USER_AGENT
    url = SPARQL_URL + "?" + urllib.parse.urlencode({"query": query})
    for attempt in range(6):
        # A new Request for every try: through a proxy, urllib changes the Request the first time it
        # is used, and a reused one then asks the proxy for port 80 (CONNECT host:80), which is refused.
        request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/sparql-results+json"})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URL
                body = response.read()
            try:
                return dict(json.loads(body))
            except json.JSONDecodeError as error:
                # On a time-out the service answers HTTP 200 with part of the JSON, then Java error text.
                raise QueryTimeout("the Query Service stopped the query: its answer was cut off") from error
        except urllib.error.HTTPError as error:
            # 429: too many requests. 502 to 504: the service's backend was busy. Wait, then try again;
            # anything else is a real error.
            if error.code == 500:
                # The service answers HTTP 500 when it stops a query that runs too long: do not retry here.
                raise QueryTimeout("the Query Service stopped the query: HTTP 500") from error
            if error.code not in (429, 502, 503, 504) or attempt == 5:
                raise
            time.sleep(65 if error.code == 429 else 15)
        except (urllib.error.URLError, http.client.RemoteDisconnected, http.client.IncompleteRead):
            # A network error (a dropped connection, a refused tunnel, a connection closed with no answer,
            # an answer cut short; infra#180): wait and try again.
            if attempt == 5:
                raise
            time.sleep(20)
    raise AssertionError("unreachable")


def _country_ids(payload: dict[str, Any]) -> list[str]:
    """Country IDs from the service, checked: they go back into later queries, so anything but a Q-number stops
    the run (nothing is written)."""
    ids = {_qid(b["country"]["value"]) for b in payload["results"]["bindings"]} - {UK}
    bad = sorted(i for i in ids if not re.fullmatch(r"Q[0-9]+", i))
    if bad:
        raise ValueError(f"the Query Service returned {len(bad)} country IDs that are not Q-numbers")
    return sorted(ids)


def _tries(sent: str, tries: int) -> list[Any]:
    """Run one query up to `tries` times, waiting between tries; the last error is raised."""
    for attempt in range(tries):
        try:
            return list(_fetch_one(sent)["results"]["bindings"])
        except (QueryTimeout, urllib.error.HTTPError, urllib.error.URLError, TimeoutError, *_DROPPED):
            if attempt == tries - 1:
                raise
            time.sleep(20)
    raise AssertionError("unreachable")


def _band_query(sent: str, low: int, high: int | None) -> str:
    """The query with its population filter narrowed to one band."""
    old = f"FILTER(?pop >= {MIN_POPULATION})"
    condition = f"?pop >= {low}" if high is None else f"?pop >= {low} && ?pop < {high}"
    return sent.replace(old, f"FILTER({condition})")


def _run_in_bands(sent: str, country: str) -> list[Any]:
    """Fetch one country in population bands. A row may match two bands; parse_results keeps one."""
    if f"FILTER(?pop >= {MIN_POPULATION})" not in sent:
        raise QueryTimeout(f"{country} still timed out when asked alone, after 3 tries")
    rows: list[Any] = []
    for low, high in POPULATION_BANDS:
        label = f"{low} and up" if high is None else f"{low} to under {high}"
        try:
            rows += _tries(_band_query(sent, low, high), 3)
        except QueryTimeout as error:
            raise QueryTimeout(f"{country} still timed out in the population band {label}, after 3 tries") from error
    return rows


def _run_for_countries(query: str, countries: list[str]) -> list[Any]:
    """Run a query for these countries; when the service times out, run it again for each half.

    A single country that still times out is fetched in population bands.
    """
    values = "VALUES ?country { " + " ".join("wd:" + c for c in countries) + " } "
    marker = _TERRITORY_COUNTRY if _TERRITORY_COUNTRY in query else _ITEM_COUNTRY
    sent = query.replace(marker, values + marker)
    if len(countries) == 1:
        try:
            return _tries(sent, 3)
        except QueryTimeout:
            return _run_in_bands(sent, countries[0])
    try:
        return _tries(sent, 1)
    except (QueryTimeout, urllib.error.HTTPError, urllib.error.URLError, TimeoutError, *_DROPPED):
        middle = len(countries) // 2
        return _run_for_countries(query, countries[:middle]) + _run_for_countries(query, countries[middle:])


def fetch(queries: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Run each query on the Wikidata Query Service.

    The settlement and island queries are too heavy to run for every country at once, so they run for
    groups of countries (the ones the countries query found), splitting a
    group in half whenever the service stops it.
    """
    results = {name: _fetch_one(queries[name]) for name in ("countries", "regions")}
    if "added" in queries:
        results["added"] = {"results": {"bindings": _tries(queries["added"], 3)}}
    countries = _country_ids(results["countries"])
    territory = build_territory_queries()
    for name in ("settlements", "islands"):
        bindings: list[Any] = []
        sovereign = [c for c in countries if c not in NOT_UK]
        for start in range(0, len(sovereign), COUNTRY_GROUP):
            bindings += _run_for_countries(queries[name], sovereign[start : start + COUNTRY_GROUP])
            print(f"  {name}: {len(bindings)} rows after {min(start + COUNTRY_GROUP, len(sovereign))} countries", file=sys.stderr)
        # The Crown Dependencies and Overseas Territories: no population floor, an English Wikipedia article instead.
        dependencies = [c for c in countries if c in NOT_UK]
        for start in range(0, len(dependencies), COUNTRY_GROUP):
            bindings += _run_for_countries(territory[name], dependencies[start : start + COUNTRY_GROUP])
        print(f"  {name}: {len(bindings)} rows after the territories", file=sys.stderr)
        # The United Kingdom follows the same rule as every other country (0023), on its own: it is not in `countries`.
        bindings += _run_for_countries(queries[name], [UK])
        print(f"  {name}: {len(bindings)} rows after the United Kingdom", file=sys.stderr)
        results[name] = {"results": {"bindings": bindings}}
    return results


def render(document: Row) -> str:
    """JSON with one place per line, so a refresh shows as a small diff.

    Places are grouped by country, and a place is a short list in the order of "fields"; the aliases come
    last and are left out when empty; the position `[lat, lon]` follows them (an empty aliases list holds
    their place when there is a position and no alias). The field names and each country's name are written
    once, not for each of the 38,000 places, which keeps the file about a quarter smaller than one object per place.
    """
    groups: dict[str, list[str]] = {}
    for p in document["places"]:
        row: list[Any] = [p["id"], p["name"], p["kind"]]
        if p["aliases"] or p.get("position"):
            row.append(p["aliases"])  # an empty list holds the aliases' place when there is a position
        if p.get("position"):
            row.append(p["position"])
        groups.setdefault(p["country"], []).append("      " + json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    body = ",\n".join(
        f"    {json.dumps(country, ensure_ascii=False)}: [\n" + ",\n".join(groups[country]) + "\n    ]" for country in sorted(groups)
    )
    head = json.dumps(document["source"], indent=2, ensure_ascii=False).replace("\n", "\n  ")
    # One place per line here too: the countries the disputed-places table took each from.
    former = ",\n".join(f"    {json.dumps(qid)}: {json.dumps(left, ensure_ascii=False)}" for qid, left in document.get("formerly", {}).items())
    former = f'\n  "formerly": {{\n{former}\n  }},' if former else ""
    return f'{{\n  "source": {head},\n  "fields": {json.dumps(FIELDS)},{former}\n  "places": {{\n{body}\n  }}\n}}\n'


def reapply_alias_rules(document: Row, extra: Row | None = None) -> tuple[Row, dict[str, int]]:
    """The committed list with the alias rules applied again, and how many aliases were removed per kind.

    Used after a rule changes, to bring the committed file in line without downloading from Wikidata. Only
    aliases change (the short-alias rule, the recorded alias list and the UK rule); the source block, the order and
    everything else stay as they were. Aliases the recorded list adds are not counted as removed."""
    short_kept = [{**p, "aliases": [a for a in p["aliases"] if _long_enough(a)]} for p in document["places"]]
    places = apply_alias_rules(short_kept, extra)
    removed: dict[str, int] = {}
    for before, after in zip(document["places"], places):
        gone = len(set(before["aliases"]) - set(after["aliases"]))
        if gone:
            removed[before["kind"]] = removed.get(before["kind"], 0) + gone
    return {**document, "places": places}, removed


def load_document(path: Path) -> Row:
    """Read a committed list (the format `render` writes) back into the form `render` takes."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    places = [
        {
            "id": row[0], "name": row[1], "kind": row[2], "aliases": list(row[3]) if len(row) > 3 else [],
            "country": country, **({"position": list(row[4])} if len(row) > 4 else {}),
        }
        for country, rows in raw["places"].items()
        for row in rows
    ]
    return {"source": raw["source"], **({"formerly": raw["formerly"]} if "formerly" in raw else {}), "places": places}


MAX_TOTAL_DROP = 0.10  # the agent's call (default): refuse a refresh that loses more than 10% of the entries
MAX_COUNTRY_DROP = 0.50  # the agent's call (default): ... or more than 50% of a big country's entries
BIG_COUNTRY = 20  # the agent's call (default): "big" means 20 or more entries before


def _drop_problems(path: Path, places: list[Row]) -> list[str]:
    """What the new list loses against the file on disk, as messages; empty when the change is fine.

    Counts every entry (countries, regions and places) in total and per country, like the file's own groups.
    A file that cannot be read gives no messages: there is nothing to compare with.
    """
    try:
        before = {country: len(rows) for country, rows in json.loads(path.read_text(encoding="utf-8"))["places"].items()}
    except (OSError, ValueError, KeyError, AttributeError):
        return []
    after: dict[str, int] = {}
    for p in places:
        after[p["country"]] = after.get(p["country"], 0) + 1
    problems: list[str] = []
    old_total, new_total = sum(before.values()), sum(after.values())
    if old_total and new_total < old_total * (1 - MAX_TOTAL_DROP):
        problems.append(f"the total falls from {old_total} to {new_total} entries (more than {MAX_TOTAL_DROP:.0%})")
    for country, count in sorted(before.items()):
        if country not in after:
            problems.append(f"{country} is gone (it had {count} entries)")
        elif count >= BIG_COUNTRY and after[country] < count * (1 - MAX_COUNTRY_DROP):
            problems.append(f"{country} falls from {count} to {after[country]} entries (more than {MAX_COUNTRY_DROP:.0%})")
    return problems


MAX_POSITION_LOSS = 0.0025  # the agent's call (default): refuse a refresh that strips more than 0.25% of the positions


def _position_loss(before: list[Row], after: list[Row]) -> int:
    """How many entries had a position and are still in the list without one.

    An entry that disappears is not counted: the drop guard is about entries."""
    kept = {(p["country"], p["id"]): "position" in p for p in after}
    return sum(1 for p in before if p.get("position") and kept.get((p["country"], p["id"])) is False)


def _position_problems(before: list[Row], after: list[Row]) -> list[str]:
    """A message when the new list loses more than MAX_POSITION_LOSS of the positions the old one holds."""
    held = sum(1 for p in before if p.get("position"))
    lost = _position_loss(before, after)
    if lost > held * MAX_POSITION_LOSS:
        return [f"{lost} positions of the {held} in the file would vanish (more than {MAX_POSITION_LOSS:.2%})"]
    return []


def _refuse_position_loss(problems: list[str]) -> None:
    print(
        "The new list has far fewer positions than the current file, so nothing was written:\n  "
        + "\n  ".join(problems)
        + "\nCheck the result, then run again with --accept-position-loss if the loss is right.",
        file=sys.stderr,
    )


def apply_tables(
    document: Row,
    links: dict[str, int],
    added: Row,
    kept: Row,
    extra: Row,
    notes: list[str],
    ask: Callable[[str], list[Any]],
) -> tuple[Row, dict[str, int]]:
    """The committed list with the hand-kept tables applied, and its link figures, as a full refresh would make them.

    Only two things are asked of Wikidata (through `ask`): an added item the list does not hold yet, and the link
    count of a listing that now shares a name and has no figure. Every other entry is as it was, and the source
    block keeps its download date and records what was fetched under "applied"."""
    places = [dict(p) for p in document["places"]]
    listed = {p["id"] for p in places}
    wanted = [row["wikidata"] for row in added["places"] if row["wikidata"] not in listed]
    query, new = "", []
    if wanted:
        query = build_added_query(wanted)
        known = {p["id"]: p["country"] for p in places if p["kind"] == "country"}
        new = parse_results({"added": {"results": {"bindings": ask(query)}}}, known=known)
        taken = {(p["name"], p["country"]) for p in places}
        for row in new:
            if (row["name"], row["country"]) in taken:
                raise SystemExit(f"added-places.json: {row['country']} already has a {row['name']!r}, so nothing was written.")
    places = apply_kept_names(places + new, kept, notes)
    names = {(p["id"], p["name"]) for p in places}
    for row in added["places"]:
        if (row["wikidata"], row["name"]) not in names:
            raise SystemExit(f"added-places.json: {row['wikidata']} ({row['name']!r}) is not in the place list, so nothing was written.")
    places = apply_alias_rules(places, extra)
    _check_countries(places)

    figures = {**links, **{p["id"]: p["links"] for p in new if p.get("links")}}
    missing = sorted(_shared_ids(places) - set(figures), key=lambda q: (len(q), q))
    fetched: list[str] = []
    for chunk in chunks(missing, POSITION_CHUNK):
        for b in ask(build_links_query(chunk)):
            figures[_qid(b["item"]["value"])] = int(float(b["sites"]["value"]))
            fetched.append(_qid(b["item"]["value"]))
    without = [i for i in missing if i not in figures]
    if without:
        raise SystemExit(f"Wikidata gave no sitelink count for {', '.join(without)}, so nothing was written.")

    source = dict(document["source"])
    if wanted or fetched:
        before = source.get("applied", {})
        source["applied"] = {
            "name": "Wikidata, for the hand-kept tables only, with the list not queried again",
            "date": datetime.now(timezone.utc).date().isoformat(),
            "fetched_by_id": sorted({*before.get("fetched_by_id", []), *wanted}),
            "sitelinks_by_id": sorted({*before.get("sitelinks_by_id", []), *fetched}),
            "query": query or before.get("query", ""),
        }
    made = build_links([{**p, "links": figures.get(p["id"])} for p in places])
    return {**document, "source": source, "places": places}, made


def _write_whole(path: Path, text: str) -> None:
    """Write to a temporary file in the same folder, then swap it in: an interrupted run leaves the old file whole."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main(
    argv: list[str] | None = None,
    fetch: Callable[[dict[str, str]], dict[str, dict[str, Any]]] = fetch,
    fetch_positions: Callable[[list[str]], dict[str, str]] = fetch_positions,
    fetch_rows: Callable[[str], list[Any]] = fetch_rows,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--compare-with", type=Path, default=None, help="the list the drop guard compares with (default: the committed list)"
    )
    parser.add_argument(
        "--accept-position-loss",
        action="store_true",
        help="write even when the new list has far fewer positions than the file (see MAX_POSITION_LOSS)",
    )
    parser.add_argument("--accept-drop", action="store_true", help="write even when the list shrinks past the limits")
    parser.add_argument(
        "--positions-only",
        action="store_true",
        help="read P625 for the entries already in the file given by --output, joined by ID, and change nothing else",
    )
    parser.add_argument(
        "--reapply-alias-rules",
        action="store_true",
        help="apply the alias rules and the recorded alias list to the file given by --output again, with no download, and say what was removed",
    )
    parser.add_argument(
        "--apply-disputed",
        action="store_true",
        help="apply the table of places in disputed areas to the file given by --output, with no download",
    )
    parser.add_argument(
        "--apply-tables",
        action="store_true",
        help="apply the added places, kept names and alias list to the file given by --output, fetching only what it lacks",
    )
    parser.add_argument("--kept", type=Path, default=KEPT_PATH, help="the names the list keeps (default: tools/data/kept-names.json)")
    parser.add_argument("--disputed", type=Path, default=DISPUTED_PATH, help="the table of places in disputed areas (default: tools/data/disputed-places.json)")
    parser.add_argument("--added", type=Path, default=ADDED_PATH, help="the places added by ID (default: tools/data/added-places.json)")
    parser.add_argument("--aliases", type=Path, default=ALIASES_PATH, help="the recorded alias list (default: tools/data/place-aliases.json)")
    args = parser.parse_args(argv)

    if args.reapply_alias_rules:
        document, removed = reapply_alias_rules(load_document(args.output), load_extra_aliases(args.aliases))
        _write_whole(args.output, render(document))
        print(f"Rewrote {args.output}: removed {sum(removed.values())} aliases ({json.dumps(removed, sort_keys=True)}).")
        return 0

    if args.apply_tables:
        document = load_document(args.output)
        beside = args.output.with_name(LINKS_NAME)
        links = json.loads(beside.read_text(encoding="utf-8"))["links"]
        notes: list[str] = []
        made, figures = apply_tables(
            document, links, load_added(args.added), load_kept(args.kept), load_extra_aliases(args.aliases), notes, fetch_rows
        )
        _write_whole(args.output, render(made))
        _write_whole(beside, render_links(figures, made["source"]["downloaded"]))
        print(f"Rewrote {args.output}: {len(document['places'])} entries before, {len(made['places'])} after.")
        _needs_owner(notes)
        return 0

    if args.apply_disputed:
        document, table = load_document(args.output), load_disputed(args.disputed)
        places, notes = apply_disputed(document["places"], table)
        source = {**document["source"], **({"reviewed": _reviewed(table)} if "read" in table else {})}
        _write_whole(args.output, render({"source": source, "formerly": formerly(table), "places": places}))
        print(f"Rewrote {args.output}: {len(document['places'])} entries before, {len(places)} after.")
        _needs_owner(notes + _changes(document["places"], places))
        return 0

    if args.positions_only:
        document = load_document(args.output)
        before = [dict(p) for p in document["places"]]
        answer = fetch_positions([p["id"] for p in document["places"]])
        for p in document["places"]:
            position = _position(answer[p["id"]]) if p["id"] in answer else None
            p.pop("position", None)
            if position is not None:
                p["position"] = position
        problems = _position_problems(before, document["places"])
        if problems and not args.accept_position_loss:
            _refuse_position_loss(problems)
            return 1
        document["source"]["positions"] = {
            "name": "Wikidata P625 (coordinate location), joined by ID",
            "downloaded": datetime.now(timezone.utc).date().isoformat(),
            "licence": "CC0",
            "query": _positions_query(f"<wd:Q-numbers of the entries, {POSITION_CHUNK} at a time>"),
        }
        _write_whole(args.output, render(document))
        found = sum(1 for p in document["places"] if "position" in p)
        print(f"Wrote {args.output}: {found} of {len(document['places'])} entries have a position.")
        return 0

    compare = args.compare_with or DEFAULT_COMPARE
    try:
        old_places = load_document(compare)["places"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        old_places = []  # nothing readable to compare with
        print(f"Could not compare with {compare} ({type(error).__name__}), so no move between countries is listed.")
    known = {p["id"]: p["country"] for p in old_places if p["kind"] == "country"}
    renamed: list[str] = []
    queries = build_queries()
    added = load_added(args.added)["places"]
    if added:
        queries["added"] = build_added_query([row["wikidata"] for row in added])
    try:
        results = fetch(queries)
        table = load_disputed(args.disputed)
        parsed = parse_results(results, load_extra_aliases(args.aliases), known, renamed)
        # The alias rows run again: a kept name puts Wikidata's own name back as an alias, which a row may remove.
        parsed = apply_alias_rules(apply_kept_names(parsed, load_kept(args.kept), renamed), load_extra_aliases(args.aliases))
        listed = {(row["id"], row["name"]) for row in parsed}
        for row in added:
            if (row["wikidata"], row["name"]) not in listed:
                raise SystemExit(f"added-places.json: {row['wikidata']} ({row['name']!r}) is not in the place list, so nothing was written.")
        places, notes = apply_disputed(parsed, table)
        notes = renamed + notes
        _check_countries(places)
    except QueryTimeout as error:
        print(f"The Query Service timed out, so nothing was written: {error}.", file=sys.stderr)
        return 1
    counts = {kind: sum(1 for p in places if p["kind"] == kind) for kind in ("country", "region", "place")}
    if counts["country"] == 0:
        print("The result has no countries, so nothing was written.", file=sys.stderr)
        return 1

    document: Row = {
        "source": {
            "name": "Wikidata",
            "url": SPARQL_URL,
            "downloaded": datetime.now(timezone.utc).date().isoformat(),
            "licence": "CC0",
            **({"reviewed": _reviewed(table)} if "read" in table else {}),
            "query": "\n\n".join(
                [f"# {name}\n{text}" for name, text in queries.items()]
                + [f"# {name} (territories)\n{text}" for name, text in build_territory_queries().items()]
            ),
        },
        "formerly": formerly(table),
        "places": places,
    }
    if compare.exists():
        refusal = _drop_problems(compare, places)
        if refusal and not args.accept_drop:
            print(
                "The new list is much smaller than the current file, so nothing was written:\n  "
                + "\n  ".join(refusal)
                + "\nCheck the result, then run again with --accept-drop if the drop is right.",
                file=sys.stderr,
            )
            return 1
        if refusal:
            print("Accepted (--accept-drop):\n  " + "\n  ".join(refusal))
    if old_places:
        position_problems = _position_problems(old_places, places)
        if position_problems and not args.accept_position_loss:
            _refuse_position_loss(position_problems)
            return 1
        if position_problems:
            print("Accepted (--accept-position-loss):\n  " + "\n  ".join(position_problems))
        notes += _changes(old_places, places)
    _write_whole(args.output, render(document))
    links = build_links(places)
    _write_whole(args.output.with_name(LINKS_NAME), render_links(links, document["source"]["downloaded"]))
    print(f"Wrote {args.output.with_name(LINKS_NAME)}: a figure for {len(links)} places that share a name.")
    print(f"Wrote {args.output}: {counts['country']} countries, {counts['region']} regions, {counts['place']} places.")
    _needs_owner(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
