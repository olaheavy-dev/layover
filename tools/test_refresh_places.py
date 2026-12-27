"""Tests for tools/refresh_places.py: the pure rules, on small fixed payloads, no network.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import contextlib
import importlib
import http.client
import io
import json
import re
import socket
import socketserver
import sys
import threading
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import refresh_places as r  # noqa: E402


def b(item: str, label: str, country: str, country_label: str, aliases: str = "", population: str | None = None, article: bool = True, positions: str = "") -> dict:
    """One SPARQL JSON binding, in the shape the Wikidata Query Service returns."""
    row = {
        "item": {"type": "uri", "value": f"http://www.wikidata.org/entity/{item}"},
        "itemLabel": {"type": "literal", "value": label},
        "country": {"type": "uri", "value": f"http://www.wikidata.org/entity/{country}"},
        "countryLabel": {"type": "literal", "value": country_label},
    }
    if aliases:
        row["aliases"] = {"type": "literal", "value": aliases}
    if population is not None:
        row["population"] = {"type": "literal", "value": population}
    # P625 coordinate locations: "<rank> POINT(<lon> <lat>)" entries joined by "|" (the query's ?positions).
    if positions:
        row["positions"] = {"type": "literal", "value": positions}
    # How many English Wikipedia articles the item has (0 or 1). Settlement and island rows carry it.
    row["articles"] = {"type": "literal", "value": "1" if article else "0"}
    return row


def payload(*rows: dict) -> dict:
    return {"results": {"bindings": list(rows)}}


def payloads(countries=(), regions=(), settlements=(), islands=()) -> dict:
    return {
        "countries": payload(*countries),
        "regions": payload(*regions),
        "settlements": payload(*settlements),
        "islands": payload(*islands),
    }


COMMITTED_LIST = r.DEFAULT_COMPARE
REAL_ALIASES = r.ALIASES_PATH
REAL_DISPUTED = r.DISPUTED_PATH
REAL_ADDED = r.ADDED_PATH
REAL_KEPT = r.KEPT_PATH
_EMPTY_ALIASES: tempfile.TemporaryDirectory


def setUpModule() -> None:
    # Tests must never compare with the real committed list.
    r.DEFAULT_COMPARE = Path("/nonexistent/places.json")
    # ... nor use the real alias list: its rows name real Wikidata IDs, which these small fixtures do not hold.
    global _EMPTY_ALIASES
    _EMPTY_ALIASES = tempfile.TemporaryDirectory()
    empty = Path(_EMPTY_ALIASES.name) / "place-aliases.json"
    empty.write_text('{"source": {}, "add": [], "remove": []}', encoding="utf-8")
    r.ALIASES_PATH = empty
    # ... nor the real disputed-places table (#287), for the same reason.
    empty_table = Path(_EMPTY_ALIASES.name) / "disputed-places.json"
    empty_table.write_text('{"countries": [], "places": []}', encoding="utf-8")
    r.DISPUTED_PATH = empty_table
    # ... nor the real table of places added by ID (#491).
    empty_added = Path(_EMPTY_ALIASES.name) / "added-places.json"
    empty_added.write_text('{"places": []}', encoding="utf-8")
    r.ADDED_PATH = empty_added
    empty_kept = Path(_EMPTY_ALIASES.name) / "kept-names.json"
    empty_kept.write_text('{"places": []}', encoding="utf-8")
    r.KEPT_PATH = empty_kept


def tearDownModule() -> None:
    _EMPTY_ALIASES.cleanup()


PORTUGAL = b("Q45", "Portugal", "Q45", "Portugal")


class Parse(unittest.TestCase):
    def test_parse_keeps_countries_regions_and_places(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[PORTUGAL],
                regions=[b("Q244", "Faro District", "Q45", "Portugal", aliases="Algarve|Distrito de Faro")],
                settlements=[b("Q597", "Lisbon", "Q45", "Portugal", population="545796")],
            )
        )
        self.assertEqual(
            found,
            [
                {"id": "Q244", "name": "Faro District", "aliases": ["Algarve", "Distrito de Faro"], "country": "Portugal", "kind": "region"},
                {"id": "Q597", "name": "Lisbon", "aliases": [], "country": "Portugal", "kind": "place"},
                {"id": "Q45", "name": "Portugal", "aliases": [], "country": "Portugal", "kind": "country"},
            ],
        )

    def test_uk_places_follow_the_same_rule_as_abroad(self) -> None:
        # Decision 0023: the United Kingdom is a country entry; its regions and settlements are listed under it.
        found = r.parse_results(
            payloads(
                countries=[PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom")],
                regions=[b("Q21", "England", "Q145", "United Kingdom")],
                settlements=[
                    b("Q84", "London", "Q145", "United Kingdom", population="8799800"),
                    b("Q9", "Q9", "Q145", "United Kingdom", population="20000"),  # no label: dropped as abroad
                    b("Q7", "Smallville", "Q145", "United Kingdom", population="20000", article=False),  # no article: dropped
                ],
            )
        )
        self.assertEqual(
            [(p["name"], p["country"], p["kind"]) for p in found if p["country"] == "United Kingdom"],
            [("England", "United Kingdom", "region"), ("London", "United Kingdom", "place"), ("United Kingdom", "United Kingdom", "country")],
        )

    def test_uk_regions_are_kept(self) -> None:
        regions = [b(q, n, "Q145", "United Kingdom") for q, n in (("Q21", "England"), ("Q22", "Scotland"), ("Q25", "Wales"), ("Q26", "Northern Ireland"))]
        found = r.parse_results(payloads(countries=[b("Q145", "United Kingdom", "Q145", "United Kingdom")], regions=regions))
        self.assertEqual(sorted(p["name"] for p in found if p["kind"] == "region"), ["England", "Northern Ireland", "Scotland", "Wales"])

    def test_uk_islands_are_kept(self) -> None:
        found = r.parse_results(
            payloads(countries=[b("Q145", "United Kingdom", "Q145", "United Kingdom")], islands=[b("Q1", "Isle of Wight", "Q145", "United Kingdom", population="140000")])
        )
        self.assertIn(("Isle of Wight", "United Kingdom", "place"), [(p["name"], p["country"], p["kind"]) for p in found])

    def test_duplicate_name_in_one_country_keeps_most_populous(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[b("Q298", "Chile", "Q298", "Chile")],
                settlements=[
                    b("Q-small", "Santiago", "Q298", "Chile", population="20000"),
                    b("Q2887", "Santiago", "Q298", "Chile", population="6000000"),
                ],
            )
        )
        santiago = [p for p in found if p["name"] == "Santiago"]
        self.assertEqual([p["id"] for p in santiago], ["Q2887"])

    def test_same_name_in_two_countries_keeps_both(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[b("Q29", "Spain", "Q29", "Spain"), b("Q717", "Venezuela", "Q717", "Venezuela")],
                settlements=[
                    b("Q8818", "Valencia", "Q29", "Spain", population="800000"),
                    b("Q-ven", "Valencia", "Q717", "Venezuela", population="1400000"),
                ],
            )
        )
        self.assertEqual(
            [(p["name"], p["country"]) for p in found if p["name"] == "Valencia"],
            [("Valencia", "Spain"), ("Valencia", "Venezuela")],
        )

    def test_a_place_with_no_english_label_is_skipped(self) -> None:
        # With no English label, Wikidata returns the bare Q-number as the label.
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[b("Q9", "Q9", "Q45", "Portugal", population="20000")]))
        self.assertEqual([p["name"] for p in found], ["Portugal"])

    def test_an_item_with_only_a_mul_label_is_kept_by_that_name(self) -> None:
        # Recorded shape: Wikidata EntityData for Angola (Q916), read on 12 Dec 2026, has no "en" label and the "mul"
        # label "Angola". The query returns the mul label as itemMul and countryMul when there is no English one.
        angola = b("Q916", "", "Q916", "")
        for key in ("itemLabel", "countryLabel"):
            del angola[key]
        angola["itemMul"] = {"type": "literal", "value": "Angola"}
        angola["countryMul"] = {"type": "literal", "value": "Angola"}
        luanda = b("Q3897", "Luanda", "Q916", "", population="2000000")
        del luanda["countryLabel"]
        luanda["countryMul"] = {"type": "literal", "value": "Angola"}
        found = r.parse_results(payloads(countries=[angola], settlements=[luanda]))
        self.assertEqual(
            [(p["id"], p["name"], p["country"], p["kind"]) for p in found],
            [("Q916", "Angola", "Angola", "country"), ("Q3897", "Luanda", "Angola", "place")],
        )

    def test_an_english_label_wins_over_mul(self) -> None:
        both = b("Q45", "Portugal", "Q45", "Portugal")
        both["itemMul"] = {"type": "literal", "value": "Portugal (mul)"}
        both["countryMul"] = {"type": "literal", "value": "Portugal (mul)"}
        found = r.parse_results(payloads(countries=[both]))
        self.assertEqual([(p["name"], p["country"]) for p in found], [("Portugal", "Portugal")])

    def test_latin_letters_without_a_decomposition_count_as_latin(self) -> None:
        """Ł, ð, œ, ø, æ, ß and þ are Latin letters that Unicode NFKD does not fold (#280): Łowicz (Q109992),
        whose Wikidata "mul" label is "Łowicz" (read 12 Dec 2026 in #270b), must be kept."""
        for name in ("Łowicz", "Hafnarfjörður", "Plœmeur", "Tromsø", "Ærø", "Großbeeren", "Þingvellir"):
            with self.subTest(name=name):
                self.assertEqual(r._label({"itemMul": {"value": name}}, "item"), name)
        self.assertEqual(r._fold("Łowicz"), "lowicz")
        # Greek is still not Latin.
        self.assertEqual(r._label({"itemMul": {"value": "Ελλάδα"}}, "item"), "")

    def test_the_letter_table_matches_the_backends(self) -> None:
        """The refresh folds the same letters as the backend's place matching (#280 review): a letter folded in
        one and not the other would let the refresh drop an alias the backend then can't match."""
        backend_src = Path(__file__).resolve().parent.parent / "backend" / "src"
        sys.path.insert(0, str(backend_src))
        try:
            folding = importlib.import_module("app.tools.folding")
        finally:
            sys.path.remove(str(backend_src))
        self.assertEqual(r._LATIN_WITHOUT_DECOMPOSITION, folding._FOLD)

    def test_a_mul_label_not_in_latin_script_is_not_used(self) -> None:
        """A "mul" name a UK traveller cannot type is not used (0019: names a UK traveller could type;
        the same Latin-script test as for aliases). Pre-push review of #270a."""
        self.assertEqual(r._label({"itemMul": {"value": "Ελλάδα"}}, "item"), "")
        self.assertEqual(r._label({"itemMul": {"value": "Angola"}}, "item"), "Angola")
        # An English label is used as it comes, as before.
        self.assertEqual(r._label({"itemLabel": {"value": "Greece"}, "itemMul": {"value": "Ελλάδα"}}, "item"), "Greece")

    def test_an_item_with_neither_label_is_still_dropped(self) -> None:
        bare = b("Q9", "", "Q45", "Portugal", population="20000")
        del bare["itemLabel"]
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[bare]))
        self.assertEqual([p["name"] for p in found], ["Portugal"])

    def test_the_queries_ask_for_the_mul_label_as_a_fallback(self) -> None:
        for name, query in {**r.build_queries(), **{"t-" + k: v for k, v in r.build_territory_queries().items()}}.items():
            with self.subTest(query=name):
                self.assertIn('FILTER(LANG(?itemMul) = "mul")', query)
                self.assertIn('FILTER(LANG(?countryMul) = "mul")', query)
                # The fallback only works if each query keeps an item with either label, and groups by both.
                self.assertIn("BOUND(?itemLabel) || BOUND(?itemMul)", query)
                self.assertIn("BOUND(?countryLabel) || BOUND(?countryMul)", query)
                group_by = query[query.index("GROUP BY"):]
                for var in ("?itemMul", "?countryMul"):
                    self.assertIn(var, group_by)

    def test_alias_equal_to_the_name_is_dropped(self) -> None:
        found = r.parse_results(payloads(countries=[b("Q45", "Portugal", "Q45", "Portugal", aliases="Portugal|Portuguese Republic")]))
        self.assertEqual(found[0]["aliases"], ["Portuguese Republic"])

    def test_sorted_by_name_then_country(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[b("Q29", "Spain", "Q29", "Spain"), b("Q717", "Venezuela", "Q717", "Venezuela")],
                settlements=[b("Q2", "Valencia", "Q717", "Venezuela", population="1"), b("Q1", "Valencia", "Q29", "Spain", population="1")],
            )
        )
        self.assertEqual([(p["name"], p["country"]) for p in found], [("Spain", "Spain"), ("Valencia", "Spain"), ("Valencia", "Venezuela"), ("Venezuela", "Venezuela")])


    def test_a_country_stays_a_country_when_a_place_has_its_name(self) -> None:
        # Luxembourg the country (Q32) and Luxembourg the city (Q1842) share a name and a country.
        # The city has a population, the country row has none; the country entry must still win.
        found = r.parse_results(
            payloads(
                countries=[b("Q32", "Luxembourg", "Q32", "Luxembourg")],
                settlements=[b("Q1842", "Luxembourg", "Q32", "Luxembourg", population="130000")],
            )
        )
        self.assertEqual([(p["id"], p["kind"]) for p in found], [("Q32", "country")])

    def test_a_country_row_also_wins_when_it_comes_after_the_place(self) -> None:
        # Japan (Q17) is also returned by the settlements query, with a population.
        found = r.parse_results(
            payloads(
                countries=[b("Q17", "Japan", "Q17", "Japan")],
                settlements=[b("Q17", "Japan", "Q17", "Japan", population="125000000")],
            )
        )
        self.assertEqual([(p["id"], p["kind"]) for p in found], [("Q17", "country")])

    # Decision 0026 (owner, 20 Dec 2026, #395): a national capital stays whatever its population.
    # Valletta (Q23800): P1082 is 5,197 at 31 Dec 2021 on Wikidata, checked 20 Dec 2026; P1376 (capital of) Malta (Q233).
    def test_a_capital_under_the_floor_is_kept(self) -> None:
        # Working: 5,197 < MIN_POPULATION (15,000), so the old query dropped it; the capital branch returns the row
        # and parse_results keeps it as a place of Malta.
        # Source: Wikidata Q23800 P1082 and P1376, read 20 Dec 2026.
        self.assertLess(5197, r.MIN_POPULATION)
        found = r.parse_results(
            payloads(
                countries=[b("Q233", "Malta", "Q233", "Malta")],
                settlements=[b("Q23800", "Valletta", "Q233", "Malta", population="5197")],
            )
        )
        self.assertIn(("Valletta", "Malta"), [(p["name"], p["country"]) for p in found])

    def test_ireland_keeps_its_short_name_when_wikidata_labels_it_republic_of_ireland(self) -> None:
        # Wikidata's English label of Q27 became "Republic of Ireland" (seen 20 Dec 2026) and lists "Ireland" as an
        # alias; without the "Republic of " prefix the list would lose its "Ireland" country entry.
        found = r.parse_results(
            payloads(countries=[b("Q27", "Republic of Ireland", "Q27", "Republic of Ireland", aliases="Ireland|Irish Republic")])
        )
        self.assertEqual({(p["name"], p["country"], p["kind"]) for p in found}, {("Ireland", "Ireland", "country")})

    def test_an_item_that_is_a_country_entry_is_not_also_listed_as_a_place(self) -> None:
        # Q27 comes back from the countries query and again from the islands query (it is also an island).
        # Wikidata labels it "Republic of Ireland", so the place row's name would differ from the country
        # entry's short name "Ireland" and both would survive (21 Dec 2026). A row whose item ID is a
        # country entry's ID is the country itself, whatever its label.
        found = r.parse_results(
            payloads(
                countries=[b("Q27", "Republic of Ireland", "Q27", "Republic of Ireland", aliases="Ireland|Irish Republic")],
                islands=[b("Q27", "Republic of Ireland", "Q27", "Republic of Ireland", population="5000000")],
            )
        )
        self.assertEqual([(p["id"], p["name"], p["kind"]) for p in found], [("Q27", "Ireland", "country")])

    def test_a_capital_with_no_population_is_kept(self) -> None:
        # Wikidata has no P1082 for some capitals: the service then returns a blank-node ID in ?population
        # (seen in the refresh of 20 Dec 2026). The row is kept, and the value only ranks duplicates.
        row = b("Q1", "Capitalia", "Q233", "Malta", population="http://www.wikidata.org/.well-known/genid/abc")
        found = r.parse_results(payloads(countries=[b("Q233", "Malta", "Q233", "Malta")], settlements=[row]))
        self.assertIn("Capitalia", [p["name"] for p in found])

    def test_the_population_query_keeps_capitals(self) -> None:
        # The built query lets an item through when it is "capital of" (P1376) a sovereign state (Q3624078)
        # that still exists, whatever its population; settlements and islands both.
        for name in ("settlements", "islands"):
            query = r.build_queries()[name]
            self.assertIn("?item wdt:P1376 ?capitalOf", query)
            self.assertIn("?capitalOf wdt:P31 wd:Q3624078", query)
            self.assertIn("FILTER NOT EXISTS { ?capitalOf wdt:P576 [] }", query)
            # Only a current capital: the state's own P36 statement for it has no end date (P582).
            self.assertIn("?capitalOf p:P36 ?capitalStatement . ?capitalStatement ps:P36 ?item", query)
            self.assertIn("FILTER NOT EXISTS { ?capitalStatement pq:P582 [] }", query)
            # A deprecated P36 statement does not count (Wikidata marks a wrong or replaced capital so).
            self.assertIn("?capitalStatement wikibase:rank ?capitalRank", query)
            self.assertIn("FILTER(?capitalRank != wikibase:DeprecatedRank)", query)

    def test_a_non_capital_under_the_floor_is_still_dropped(self) -> None:
        # The only other way through the query is the floor itself: the population pattern is exactly
        # "population of 15,000 or more" or "capital", and the capital branch needs P1376. Territories keep
        # their own rule (no floor, article required) and are not touched.
        query = r.build_queries()["settlements"]
        self.assertEqual(query.count(f"FILTER(?pop >= {r.MIN_POPULATION})"), 1)
        branch = query.split("UNION {", 1)[1].split("}", 1)[0]
        self.assertIn("wdt:P1376", branch)
        self.assertNotIn("FILTER(?pop", branch)
        # Each population band keeps the capital branch and narrows only the floor.
        banded = r._band_query(query, 30000, 100000)
        self.assertIn("FILTER(?pop >= 30000 && ?pop < 100000)", banded)
        self.assertIn("wdt:P1376", banded)
        self.assertNotIn("wdt:P1376", r.build_territory_queries()["settlements"])

    def test_a_municipality_of_spain_with_a_population_is_kept(self) -> None:
        # Valencia (Q8818) is a "municipality of Spain" and not a human settlement in Wikidata's classes;
        # the settlements query must ask for municipalities too, and the row it returns is kept.
        queries = r.build_queries()
        self.assertIn("wd:Q15284", queries["settlements"])
        self.assertIn("wd:Q486972", queries["settlements"])
        found = r.parse_results(
            payloads(
                countries=[b("Q29", "Spain", "Q29", "Spain")],
                settlements=[b("Q8818", "Valencia", "Q29", "Spain", population="840792")],
            )
        )
        self.assertIn(("Valencia", "Spain", "place"), [(p["name"], p["country"], p["kind"]) for p in found])

    def test_aliases_keep_only_latin_names_up_to_60_characters_without_duplicates(self) -> None:
        long_alias = "A" * 61
        found = r.parse_results(
            payloads(
                countries=[
                    b(
                        "Q45",
                        "Portugal",
                        "Q45",
                        "Portugal",
                        aliases="\u0e1e\u0e2d\u0e23\u0e4c\u0e15\u0e38\u0e40\u0e01\u0e2a|" + long_alias + "|portugal|Portugália|Portugalia|Lusitania|A" * 1,
                    )
                ]
            )
        )
        # Thai dropped (not Latin); 61 characters dropped; "portugal" repeats the name once folded;
        # "Portugália" folds to "portugalia", the same as "Portugalia", so only the first is kept.
        self.assertEqual(found[0]["aliases"], ["Lusitania", "Portugalia"])

    def test_a_long_country_name_becomes_its_short_name_everywhere(self) -> None:
        # Working: Wikidata labels Q29999 "Kingdom of the Netherlands" and lists "Netherlands" as an alias.
        # The country entry takes the short name, the long name becomes an alias, and a place in it
        # (Amsterdam, Q727) names the short country. The region "Netherlands" (Q55) then has the country's
        # name in that country, so the country entry wins.
        found = r.parse_results(
            payloads(
                countries=[
                    b("Q29999", "Kingdom of the Netherlands", "Q29999", "Kingdom of the Netherlands", aliases="Netherlands|Nederlanden"),
                    b("Q148", "People's Republic of China", "Q148", "People's Republic of China", aliases="China|PR China"),
                ],
                regions=[b("Q55", "Netherlands", "Q29999", "Kingdom of the Netherlands")],
                settlements=[b("Q727", "Amsterdam", "Q29999", "Kingdom of the Netherlands", population="900000")],
            )
        )
        got = {(p["name"], p["country"], p["kind"]) for p in found}
        self.assertEqual(got, {("Netherlands", "Netherlands", "country"), ("Amsterdam", "Netherlands", "place"), ("China", "China", "country")})
        netherlands = next(p for p in found if p["id"] == "Q29999")
        self.assertEqual(netherlands["aliases"], ["Kingdom of the Netherlands", "Nederlanden"])

    def test_a_bracketed_suffix_on_an_alias_is_removed(self) -> None:
        found = r.parse_results(payloads(countries=[b("Q230", "Georgia", "Q230", "Georgia", aliases="Georgia (country)|Sakartvelo")]))
        self.assertEqual(found[0]["aliases"], ["Sakartvelo"])

    def test_the_item_with_more_wikipedia_links_wins_over_a_higher_old_population(self) -> None:
        # Lisbon: Q33690701 has one sitelink and an old figure of 658,236 recorded; Q597 has 267 sitelinks
        # and 547,733 (sitelink counts read from Wikidata on 5 Dec 2026). The well-known item wins.
        found = r.parse_results(
            payloads(
                countries=[PORTUGAL],
                settlements=[
                    {**b("Q33690701", "Lisbon", "Q45", "Portugal", population="658236"), "sitelinks": {"type": "literal", "value": "1"}},
                    {**b("Q597", "Lisbon", "Q45", "Portugal", population="547733"), "sitelinks": {"type": "literal", "value": "267"}},
                ],
            )
        )
        self.assertEqual([p["id"] for p in found if p["name"] == "Lisbon"], ["Q597"])

    def test_population_breaks_a_tie_in_wikipedia_links(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[b("Q298", "Chile", "Q298", "Chile")],
                settlements=[
                    {**b("Q-small", "Santiago", "Q298", "Chile", population="20000"), "sitelinks": {"type": "literal", "value": "5"}},
                    {**b("Q2887", "Santiago", "Q298", "Chile", population="6000000"), "sitelinks": {"type": "literal", "value": "5"}},
                ],
            )
        )
        self.assertEqual([p["id"] for p in found if p["name"] == "Santiago"], ["Q2887"])

    def test_the_place_queries_ask_for_the_sitelink_count(self) -> None:
        for name in ("settlements", "islands"):
            text = r.build_queries()[name]
            self.assertIn("wikibase:sitelinks", text)
            self.assertIn("PREFIX wikibase:", text)

    def test_a_crown_dependency_is_a_country_entry_and_its_place_is_not_listed_under_the_uk(self) -> None:
        # Jersey (Q785) has P17 = the United Kingdom (Q145) in Wikidata, but it is not part of the UK.
        # The country query returns it as its own country; St Helier (Q147738) comes back once under
        # Jersey (the Jersey group) and once under the UK (the UK group, which reaches it through P17/P17).
        pl = payloads(
            countries=[PORTUGAL, b("Q785", "Jersey", "Q785", "Jersey")],
            settlements=[
                b("Q147738", "Saint Helier", "Q785", "Jersey", population="35822"),
                b("Q147738", "Saint Helier", "Q145", "United Kingdom", population="35822"),
                b("Q18125", "Manchester", "Q145", "United Kingdom", population="552000"),
            ],
        )
        found = r.parse_results(pl)
        self.assertIn(("Jersey", "Jersey", "country"), [(p["name"], p["country"], p["kind"]) for p in found])
        self.assertIn(("Saint Helier", "Jersey", "place"), [(p["name"], p["country"], p["kind"]) for p in found])
        self.assertNotIn(("Saint Helier", "United Kingdom", "place"), [(p["name"], p["country"], p["kind"]) for p in found])
        self.assertIn(("Manchester", "United Kingdom", "place"), [(p["name"], p["country"], p["kind"]) for p in found])

    def test_the_country_queries_include_the_three_crown_dependencies(self) -> None:
        queries = r.build_queries()
        for name in ("countries", "regions", "settlements", "islands"):
            for qid in ("Q785", "Q25230", "Q9676"):
                self.assertIn("wd:" + qid, queries[name], name)

    def test_a_short_name_becomes_an_alias_even_past_the_alias_filter(self) -> None:
        row = b("Q30", "United States", "Q30", "United States", aliases="America|United States of America")
        row["shortNames"] = {"type": "literal", "value": "USA|U.S."}
        found = r.parse_results(payloads(countries=[row]))
        self.assertEqual(found[0]["aliases"], ["America", "U.S.", "USA", "United States of America"])

    def test_the_country_query_asks_for_english_short_names(self) -> None:
        self.assertIn("wdt:P1813", r.build_queries()["countries"])

    def test_a_place_under_a_territory_is_not_listed_under_the_uk(self) -> None:
        # Q147738 comes back under Jersey and, through P17/P17, under the UK: only Jersey lists it.
        pl = payloads(
            countries=[PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom"), b("Q785", "Jersey", "Q785", "Jersey")],
            settlements=[
                b("Q147738", "Saint Helier", "Q785", "Jersey", population="35822"),
                b("Q147738", "Saint Helier", "Q145", "United Kingdom", population="35822"),
            ],
        )
        found = [(p["name"], p["country"]) for p in r.parse_results(pl)]
        self.assertIn(("Saint Helier", "Jersey"), found)
        self.assertNotIn(("Saint Helier", "United Kingdom"), found)

    def test_a_place_wikidata_also_puts_in_another_country_is_not_listed_under_the_uk(self) -> None:
        # Found in the 13 Dec 2026 refresh: Suakin (Sudan, Q571215) and the islands Ireland (Q22890) and Cyprus (Q644636)
        # also come back under the UK (a P17 statement, or Akrotiri and Dhekelia). They stay in their own country only,
        # as `uk_names` always left them out.
        pl = payloads(
            countries=[PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom"), b("Q1049", "Sudan", "Q1049", "Sudan")],
            settlements=[
                b("Q571215", "Suakin", "Q1049", "Sudan", population="43337"),
                b("Q571215", "Suakin", "Q145", "United Kingdom", population="43337"),
                b("Q18125", "Manchester", "Q145", "United Kingdom", population="552000"),
            ],
        )
        found = [(p["name"], p["country"]) for p in r.parse_results(pl)]
        self.assertIn(("Suakin", "Sudan"), found)
        self.assertNotIn(("Suakin", "United Kingdom"), found)
        self.assertIn(("Manchester", "United Kingdom"), found)

    def test_a_uk_place_keeps_its_aliases_and_the_comma_rule_applies(self) -> None:
        pl = payloads(
            countries=[PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom")],
            settlements=[b("Q171", "Derry", "Q145", "United Kingdom", aliases="Londonderry|Derry, Northern Ireland|Derry", population="85000")],
        )
        found = {p["name"]: p for p in r.parse_results(pl)}
        self.assertEqual(found["Derry"]["aliases"], ["Londonderry"])

    def test_an_alias_with_a_comma_is_dropped(self) -> None:
        # "Amsterdam, Netherlands" is a place with its country, not another name for it.
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[b("Q597", "Lisbon", "Q45", "Portugal", aliases="Lisboa|Lisbon, Portugal", population="545796")]))
        self.assertEqual([p["aliases"] for p in found if p["name"] == "Lisbon"], [["Lisboa"]])

    def test_places_are_written_grouped_by_country_as_short_lists(self) -> None:
        text = r.render(
            {
                "source": {"name": "Wikidata"},
                "places": [
                    {"id": "Q244", "name": "Faro District", "aliases": ["Algarve"], "country": "Portugal", "kind": "region"},
                    {"id": "Q597", "name": "Lisbon", "aliases": [], "country": "Portugal", "kind": "place"},
                    {"id": "Q29", "name": "Spain", "aliases": [], "country": "Spain", "kind": "country"},
                ],
            }
        )
        doc = json.loads(text)
        self.assertEqual(doc["fields"], ["id", "name", "kind", "aliases", "position"])
        self.assertEqual(
            doc["places"],
            {
                "Portugal": [["Q244", "Faro District", "region", ["Algarve"]], ["Q597", "Lisbon", "place"]],
                "Spain": [["Q29", "Spain", "country"]],
            },
        )


    def test_render_writes_no_uk_names(self) -> None:
        # An old document that still carries uk_names (decision 0023 removed it) is written without it.
        text = r.render({"source": {"name": "Wikidata"}, "uk_names": ["Manchester"], "places": []})
        self.assertNotIn("uk_names", json.loads(text))
        self.assertNotIn("uk_names", text)

    def test_load_document_ignores_an_old_uk_names_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "places.json"
            old.write_text(
                json.dumps({"source": {"name": "Wikidata"}, "fields": r.FIELDS, "uk_names": ["Leeds"], "places": {"Portugal": [["Q597", "Lisbon", "place"]]}}),
                encoding="utf-8",
            )
            document = r.load_document(old)
        self.assertNotIn("uk_names", document)
        self.assertEqual([p["name"] for p in document["places"]], ["Lisbon"])


class Positions(unittest.TestCase):
    """P625 "coordinate location" (#240). The service gives a WKT point, "POINT(<lon> <lat>)" (longitude first),
    with the statement's rank. Rule: round half up, away from zero, to 4 places (tools/position.py).

    Worked examples come from the service's own rows, read on 11 Dec 2026 (query-next.wikidata.org, P625 of
    Q597, Q1492 and Q45): Lisbon POINT(-9.139016 38.708042), Barcelona POINT(2.176944 41.382500), Portugal
    POINT(-9.183333 38.700000), all NormalRank."""

    def position(self, positions: str) -> list | None:
        found = r.parse_results(
            payloads(countries=[PORTUGAL], settlements=[b("Q597", "Lisbon", "Q45", "Portugal", population="545796", positions=positions)])
        )
        (lisbon,) = [p for p in found if p["name"] == "Lisbon"]
        return lisbon.get("position")

    def test_position_rounds_to_four_places(self) -> None:
        """Working, longitude first in the point:
        Lisbon POINT(-9.139016 38.708042): lat 38.708042, the 5th place is 4, so 38.7080; lon -9.139016, the 5th
        place is 1, so -9.1390. Result [38.708, -9.139].
        Barcelona POINT(2.176944 41.382500): lat 41.3825 has 4 places; lon 2.176944, the 5th place is 4, so 2.1769.
        Portugal POINT(-9.183333 38.700000): lat 38.7; lon -9.183333, the 5th place is 3, so -9.1833.
        Rule cases, made up to show the rule: 10.000049 just below half gives 10.0, 10.00005 exactly half gives
        10.0001, 10.000051 just above gives 10.0001; -10.000049 gives -10.0, -10.00005 gives -10.0001, -10.000051
        gives -10.0001 (half away from zero)."""
        self.assertEqual(self.position("NormalRank POINT(-9.139016 38.708042)"), [38.708, -9.139])
        found = r.parse_results(
            payloads(
                countries=[b("Q45", "Portugal", "Q45", "Portugal", positions="NormalRank POINT(-9.183333 38.700000)")],
                regions=[b("Q1492", "Barcelona", "Q45", "Portugal", positions="NormalRank POINT(2.176944 41.382500)")],
            )
        )
        by_name = {p["name"]: p["position"] for p in found}
        self.assertEqual(by_name, {"Portugal": [38.7, -9.1833], "Barcelona": [41.3825, 2.1769]})
        for raw, expected in [
            ("10.000049", 10.0), ("10.00005", 10.0001), ("10.000051", 10.0001),
            ("-10.000049", -10.0), ("-10.00005", -10.0001), ("-10.000051", -10.0001),
        ]:
            self.assertEqual(self.position(f"NormalRank POINT(1.5 {raw})"), [expected, 1.5], raw)

    def test_a_single_normal_position_is_kept(self) -> None:
        self.assertEqual(self.position("NormalRank POINT(-9.139016 38.708042)"), [38.708, -9.139])

    def test_preferred_rank_position_wins(self) -> None:
        """Working: an item with a normal value POINT(1.0 2.0) and a preferred value POINT(3.0 4.0) keeps the
        preferred one, [4.0, 3.0] (lat 4, lon 3). Rule: the plan, 9 Dec 2026, "keeps the preferred-rank value";
        Wikidata's help on ranks says a preferred statement is the best one for use
        (https://www.wikidata.org/wiki/Help:Ranking)."""
        self.assertEqual(self.position("NormalRank POINT(1.0 2.0)|PreferredRank POINT(3.0 4.0)"), [4.0, 3.0])
        # A deprecated value is never used, even when it is the only one.
        self.assertIsNone(self.position("DeprecatedRank POINT(3.0 4.0)"))
        self.assertEqual(self.position("DeprecatedRank POINT(1.0 2.0)|NormalRank POINT(3.0 4.0)"), [4.0, 3.0])

    def test_several_positions_without_a_preferred_one_gives_none(self) -> None:
        """Working: two normal values POINT(1.0 2.0) and POINT(3.0 4.0) are two places, and the tool never
        averages: no position (not [3.0, 2.0], the average of the latitudes 2 and 4 and the longitudes 1 and 3).
        Two preferred values that differ are also no position; two that round to the same point are one."""
        self.assertIsNone(self.position("NormalRank POINT(1.0 2.0)|NormalRank POINT(3.0 4.0)"))
        self.assertIsNone(self.position("PreferredRank POINT(1.0 2.0)|PreferredRank POINT(3.0 4.0)"))
        self.assertEqual(self.position("PreferredRank POINT(1.00001 2.00001)|PreferredRank POINT(1.00002 2.00002)"), [2.0, 1.0])

    def test_invalid_positions_are_dropped(self) -> None:
        """A point of 0, 0, outside latitude -90 to 90 or longitude -180 to 180, on another globe, or not a number
        is dropped and the entry stays. Source: the contract's GeoPoint refuses 0, 0 (decision 0011, rule 4);
        WGS84 ranges. Wikidata writes another globe as POINT with a leading entity IRI (the Moon is
        <http://www.wikidata.org/entity/Q405> Point(...))."""
        for raw in [
            "NormalRank POINT(0 0)",
            "NormalRank POINT(0.00001 -0.00001)",
            "NormalRank POINT(10 90.5)",
            "NormalRank POINT(180.5 10)",
            "NormalRank POINT(abc def)",
            "NormalRank POINT(10)",
            "NormalRank <http://www.wikidata.org/entity/Q405> Point(10.0 20.0)",
            "NormalRank nothing",
            "SomeOtherRank POINT(10 20)",
        ]:
            self.assertIsNone(self.position(raw), raw)
        self.assertEqual(self.position("NormalRank POINT(32.4 0)"), [0.0, 32.4])

    def test_an_item_without_a_position_keeps_its_entry(self) -> None:
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[b("Q597", "Lisbon", "Q45", "Portugal", population="545796")]))
        lisbon = [p for p in found if p["name"] == "Lisbon"]
        self.assertEqual(len(lisbon), 1)
        self.assertNotIn("position", lisbon[0])

    def test_every_query_asks_for_the_coordinate_location(self) -> None:
        """P625 is read in the same queries (the plan's first choice), for the four and the two territory queries."""
        texts = {**r.build_queries(), **{f"{k} (territories)": v for k, v in r.build_territory_queries().items()}}
        for name, text in texts.items():
            self.assertIn("p:P625", text, name)
            self.assertIn("wikibase:rank", text, name)
            self.assertIn("AS ?positions", text, name)


class PositionFile(unittest.TestCase):
    """The file: "position" is the fifth field, `[lat, lon]`, left out when there is none."""

    PLACES = [
        {"id": "Q244", "name": "Faro District", "aliases": ["Algarve"], "country": "Portugal", "kind": "region", "position": [37.0194, -7.9304]},
        {"id": "Q597", "name": "Lisbon", "aliases": [], "country": "Portugal", "kind": "place", "position": [38.708, -9.139]},
        {"id": "Q1", "name": "Porto", "aliases": ["Oporto"], "country": "Portugal", "kind": "place"},
        {"id": "Q29", "name": "Spain", "aliases": [], "country": "Spain", "kind": "country"},
    ]

    def doc(self) -> dict:
        return {"source": {"name": "Wikidata"}, "places": self.PLACES}

    def test_the_position_is_the_fifth_field_and_aliases_hold_its_place_when_empty(self) -> None:
        written = json.loads(r.render(self.doc()))
        self.assertEqual(written["fields"], ["id", "name", "kind", "aliases", "position"])
        self.assertEqual(
            written["places"]["Portugal"],
            [
                ["Q244", "Faro District", "region", ["Algarve"], [37.0194, -7.9304]],
                ["Q597", "Lisbon", "place", [], [38.708, -9.139]],
                ["Q1", "Porto", "place", ["Oporto"]],
            ],
        )
        self.assertEqual(written["places"]["Spain"], [["Q29", "Spain", "country"]])

    def test_the_file_reads_back_the_same(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "places.json"
            path.write_text(r.render(self.doc()), encoding="utf-8")
            loaded = r.load_document(path)
        self.assertEqual(sorted(loaded["places"], key=lambda p: p["id"]), sorted(self.PLACES, key=lambda p: p["id"]))

    def test_reapplying_the_alias_rules_keeps_positions(self) -> None:
        document, removed = r.reapply_alias_rules(self.doc())
        self.assertEqual(removed, {})
        self.assertEqual([p.get("position") for p in document["places"]], [[37.0194, -7.9304], [38.708, -9.139], None, None])

    def test_main_writes_the_position_through(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = r.main(
                    ["--output", str(out)],
                    fetch=lambda queries: payloads(
                        countries=[PORTUGAL],
                        settlements=[b("Q597", "Lisbon", "Q45", "Portugal", population="545796", positions="NormalRank POINT(-9.139016 38.708042)")],
                    ),
                )
            self.assertEqual(code, 0)
            doc = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["fields"], ["id", "name", "kind", "aliases", "position"])
            self.assertEqual(doc["places"]["Portugal"], [["Q597", "Lisbon", "place", [], [38.708, -9.139]], ["Q45", "Portugal", "country"]])


class PositionsOnly(unittest.TestCase):
    """The plan's fallback (#240): P625 as a separate query joined by ID, run over the entries already in the file.

    It is used when a full refresh would change the list for reasons that have nothing to do with positions
    (11 Dec 2026: Wikidata's bot removed Angola's English label, so a full refresh lost all 140 Angola entries).
    No entry is added, dropped or renamed; only `position` changes."""

    PLACES = PositionFile.PLACES

    def run_main(self, answer: dict[str, str], keep: bool = False, *extra: str) -> tuple[int, dict, dict]:
        asked: list[list[str]] = []

        def fake(ids: list[str]) -> dict[str, str]:
            asked.append(ids)
            return {i: answer[i] for i in ids if i in answer}

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            out.write_text(r.render({"source": {"name": "Wikidata", "downloaded": "2026-12-06"}, "places": [p if keep else {k: v for k, v in p.items() if k != "position"} for p in self.PLACES]}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = r.main(["--output", str(out), "--positions-only", *extra], fetch_positions=fake)
            return code, json.loads(out.read_text(encoding="utf-8")), {"asked": asked}

    def test_positions_are_added_by_id_and_no_entry_changes(self) -> None:
        """Working: Lisbon Q597 NormalRank POINT(-9.139016 38.708042) gives [38.708, -9.139] (as in
        Positions.test_position_rounds_to_four_places). Faro District Q244 has two normal values, so none."""
        code, doc, seen = self.run_main(
            {"Q597": "NormalRank POINT(-9.139016 38.708042)", "Q244": "NormalRank POINT(1 2)|NormalRank POINT(3 4)", "Q29": "NormalRank POINT(0 0)"}
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            doc["places"],
            {
                "Portugal": [["Q244", "Faro District", "region", ["Algarve"]], ["Q597", "Lisbon", "place", [], [38.708, -9.139]], ["Q1", "Porto", "place", ["Oporto"]]],
                "Spain": [["Q29", "Spain", "country"]],
            },
        )
        self.assertEqual(doc["fields"], ["id", "name", "kind", "aliases", "position"])
        self.assertNotIn("uk_names", doc)
        self.assertEqual(sorted(i for ids in seen["asked"] for i in ids), ["Q1", "Q244", "Q29", "Q597"])

    def test_the_source_records_the_positions_query_and_date(self) -> None:
        _, doc, _ = self.run_main({})
        self.assertEqual(doc["source"]["downloaded"], "2026-12-06")  # the entries' own date is not changed
        positions = doc["source"]["positions"]
        self.assertRegex(positions["downloaded"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("p:P625", positions["query"])
        self.assertEqual(positions["licence"], "CC0")

    def test_the_query_joins_by_id_in_chunks_and_checks_the_ids(self) -> None:
        self.assertIn("VALUES ?item { wd:Q1 wd:Q2 }", r.build_positions_query(["Q1", "Q2"]))
        self.assertEqual([len(c) for c in r.chunks([f"Q{i}" for i in range(1, 1202)], 500)], [500, 500, 201])
        # A full chunk of the longest IDs must fit in a GET URL: 500 IDs gave HTTP 414 on 11 Dec 2026.
        full = r.build_positions_query([f"Q{10**8 + i}" for i in range(r.POSITION_CHUNK)])
        self.assertLess(len(r.SPARQL_URL + "?" + urllib.parse.urlencode({"query": full})), 8000)
        with self.assertRaises(ValueError):
            r.build_positions_query(["Q1", "Q2 } DROP"])

    def test_a_position_the_file_held_is_replaced_by_the_new_answer(self) -> None:
        # The file holds positions for Faro District and Lisbon; the service now answers for neither.
        _, doc, _ = self.run_main({}, True, "--accept-position-loss")
        self.assertTrue(all(len(row) <= 4 for rows in doc["places"].values() for row in rows))


class PositionLossGuard(unittest.TestCase):
    """A refresh that would strip positions the file already has is refused unless --accept-position-loss is given.

    Threshold: more than 0.25% of the positions the file holds, counting only entries that are still in the new
    list (an entry that disappears is the drop guard's business). Working: the committed file holds 35,360
    positions (11 Dec 2026); 0.25% of that is 88.4, so 88 lost positions are allowed and 89 are refused. A lost
    answer for one chunk of 200 IDs (POSITION_CHUNK) is 200 positions, 0.57%, so it is refused. A
    full refresh and a positions-only run on 11 Dec 2026 gave the same position for all 36,964 entries in both,
    so ordinary change is far below the threshold (agent's call, default)."""

    @staticmethod
    def doc(with_position: int, without: int = 0) -> dict:
        places = [
            {"id": f"Q{i}", "name": f"Town {i}", "aliases": [], "country": "Portugal", "kind": "place", "position": [38.0 + i / 10000, -9.0]}
            for i in range(1, with_position + 1)
        ] + [
            {"id": f"Q{10**6 + i}", "name": f"Hamlet {i}", "aliases": [], "country": "Portugal", "kind": "place"}
            for i in range(without)
        ]
        return {"source": {"name": "Wikidata"}, "places": places}

    def positions_only(self, count: int, lost: int, *extra: str) -> tuple[int, str, str, str]:
        """A file of `count` positions; the service answers for all but the first `lost` IDs."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "places.json"
        out.write_text(r.render(self.doc(count)), encoding="utf-8")
        before = out.read_text(encoding="utf-8")
        answer = {f"Q{i}": f"NormalRank POINT(-9.0 {38.0 + i / 10000})" for i in range(lost + 1, count + 1)}
        err, so = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(so):
            code = r.main(["--output", str(out), "--positions-only", *extra], fetch_positions=lambda ids: {i: answer[i] for i in ids if i in answer})
        return code, before, out.read_text(encoding="utf-8"), err.getvalue()

    def test_a_chunk_that_answers_nothing_does_not_strip_positions_silently(self) -> None:
        # 1,000 positions, 200 answered with nothing: 200 lost is 20%.
        code, before, after, err = self.positions_only(1000, 200)
        self.assertNotEqual(code, 0)
        self.assertEqual(after, before)
        self.assertIn("200 positions", err)
        self.assertIn("--accept-position-loss", err)

    def test_the_threshold_is_a_quarter_of_one_percent(self) -> None:
        # Working: 0.25% of 1,000 is 2.5, so 2 lost is allowed and 3 is refused.
        self.assertEqual(self.positions_only(1000, 2)[0], 0)
        self.assertNotEqual(self.positions_only(1000, 3)[0], 0)

    def test_accept_position_loss_writes_and_says_what_was_lost(self) -> None:
        code, before, after, _ = self.positions_only(1000, 200, "--accept-position-loss")
        self.assertEqual(code, 0)
        self.assertNotEqual(after, before)
        self.assertEqual(sum(1 for rows in json.loads(after)["places"].values() for row in rows if len(row) > 4), 800)

    def test_the_guard_counts_only_entries_that_stay(self) -> None:
        old = self.doc(1000)
        gone = [p for p in old["places"] if int(p["id"][1:]) > 100]  # 900 entries vanish with their positions
        kept = [{k: v for k, v in p.items()} for p in old["places"][:100]]
        self.assertEqual(r._position_loss(old["places"], kept), 0)
        self.assertEqual(len(gone), 900)
        stripped = [{k: v for k, v in p.items() if k != "position"} for p in old["places"][:100]]
        self.assertEqual(r._position_loss(old["places"], stripped), 100)

    def test_a_full_refresh_that_loses_positions_is_refused_too(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            doc = self.doc(0)
            doc["places"] = [
                {"id": "Q45", "name": "Portugal", "aliases": [], "country": "Portugal", "kind": "country", "position": [38.7, -9.1833]}
            ]
            out.write_text(r.render(doc), encoding="utf-8")
            before = out.read_text(encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = r.main(["--output", str(out), "--compare-with", str(out)], fetch=lambda q: payloads(countries=[PORTUGAL]))
            self.assertNotEqual(code, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), before)
            self.assertIn("1 positions", err.getvalue())
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                code = r.main(["--output", str(out), "--compare-with", str(out), "--accept-position-loss"], fetch=lambda q: payloads(countries=[PORTUGAL]))
            self.assertEqual(code, 0)


class EnglishWikipediaArticle(unittest.TestCase):
    """Owner's answers, 6 Dec 2026. #210: "Need an English Wikipedia article (Recommended)". #214: "No population
    floor there (Recommended)"."""

    def kept(self, **rows) -> set[tuple[str, str, str]]:
        return {(p["name"], p["country"], p["kind"]) for p in r.parse_results(payloads(**rows))}

    def test_a_town_without_an_english_article_is_dropped_and_one_with_stays(self) -> None:
        found = self.kept(
            countries=[PORTUGAL],
            settlements=[
                b("Q597", "Lisbon", "Q45", "Portugal", population="545000"),
                b("Q9", "Odd Village", "Q45", "Portugal", population="20000", article=False),
            ],
            islands=[b("Q8", "Odd Island", "Q45", "Portugal", population="20000", article=False)],
        )
        self.assertIn(("Lisbon", "Portugal", "place"), found)
        self.assertNotIn(("Odd Village", "Portugal", "place"), found)
        self.assertNotIn(("Odd Island", "Portugal", "place"), found)

    def test_a_row_with_no_article_answer_is_dropped(self) -> None:
        row = b("Q9", "Odd Village", "Q45", "Portugal", population="20000")
        del row["articles"]
        self.assertNotIn(("Odd Village", "Portugal", "place"), self.kept(countries=[PORTUGAL], settlements=[row]))

    def test_a_country_and_a_region_stay_without_an_article(self) -> None:
        found = self.kept(
            countries=[b("Q45", "Portugal", "Q45", "Portugal", article=False)],
            regions=[b("Q1", "Faro District", "Q45", "Portugal", article=False)],
        )
        self.assertIn(("Portugal", "Portugal", "country"), found)
        self.assertIn(("Faro District", "Portugal", "region"), found)

    def test_the_place_queries_ask_for_the_article_and_countries_and_regions_do_not_need_it(self) -> None:
        queries = r.build_queries()
        for name in ("settlements", "islands"):
            self.assertIn("https://en.wikipedia.org/", queries[name])
            self.assertIn("?articles", queries[name])
            self.assertIn("PREFIX schema:", queries[name])
            self.assertIn("?pop >= 15000", queries[name])

    def test_a_territory_query_has_no_population_floor_but_needs_the_article(self) -> None:
        # Providenciales (Turks and Caicos Islands) has about 23,000 people, but Saint Peter Port (Guernsey) and
        # most territory towns have fewer than 15,000.
        territory = r.build_territory_queries()
        self.assertEqual(set(territory), {"settlements", "islands"})
        for name, text in territory.items():
            self.assertNotIn("?pop >=", text)
            self.assertIn("wd:Q486972" if name == "settlements" else "wd:Q23442", text)
            self.assertRegex(text, r"\n  \?article schema:about \?item \. \?article schema:isPartOf <https://en\.wikipedia\.org/> \.\n")

    def test_the_country_path_skips_a_dissolved_middle_country(self) -> None:
        # Kowloon Walled City (Q1022918) has P17 = British Hong Kong (Q1054923), whose P17 is the United Kingdom, and
        # British Hong Kong has a dissolution date (P576): Wikidata, read 14 Dec 2026. The second hop must skip it.
        mid = "?item wdt:P17 ?mid . ?mid wdt:P17 ?country . FILTER NOT EXISTS { ?mid wdt:P576 [] }"
        for queries in (r.build_queries(), r.build_territory_queries()):
            for name in ("settlements", "islands"):
                self.assertIn(mid, queries[name])
                self.assertNotIn("wdt:P17/wdt:P17?", queries[name])

    def test_a_territory_query_also_finds_places_that_wikidata_puts_in_the_territory_by_location(self) -> None:
        # Providenciales (Q1616654) has P17 = the United Kingdom, but P131 (located in) = Turks and Caicos Islands (Q18221).
        for text in r.build_territory_queries().values():
            self.assertIn("?item wdt:P131+ ?country", text)
        sent: list[str] = []
        with mock.patch.object(r, "_tries", side_effect=lambda q, n: sent.append(q) or []):
            r._run_for_countries(r.build_territory_queries()["settlements"], ["Q18221"])
        self.assertIn("VALUES ?country { wd:Q18221 }", sent[0])
        self.assertLess(sent[0].index("VALUES ?country"), sent[0].index("wdt:P131+"))
        self.assertNotIn("wdt:P131+", r.build_queries()["settlements"])

    def test_a_territory_settlement_under_15000_with_an_article_stays_and_one_without_is_dropped(self) -> None:
        found = self.kept(
            countries=[b("Q25230", "Guernsey", "Q25230", "Guernsey")],
            settlements=[
                b("Q1", "Saint Peter Port", "Q25230", "Guernsey", population="18000"),
                b("Q2", "Tiny Hamlet", "Q25230", "Guernsey", population="300", article=False),
                b("Q3", "Small Parish", "Q25230", "Guernsey", population="900"),
            ],
        )
        self.assertIn(("Small Parish", "Guernsey", "place"), found)
        self.assertNotIn(("Tiny Hamlet", "Guernsey", "place"), found)

    def test_the_tool_runs_the_territory_queries_for_the_territories_and_the_normal_ones_for_the_rest(self) -> None:
        sent: list[tuple[str, list[str]]] = []

        def fake(query: str, countries: list[str]) -> list:
            sent.append((query, countries))
            return []

        pl = payloads(countries=[PORTUGAL, b("Q25230", "Guernsey", "Q25230", "Guernsey"), b("Q5785", "Cayman Islands", "Q5785", "Cayman Islands")])
        with mock.patch.object(r, "_fetch_one", return_value=payload(*pl["countries"]["results"]["bindings"])), mock.patch.object(
            r, "_run_for_countries", side_effect=fake
        ):
            r.fetch(r.build_queries())
        territory = {text for text in r.build_territory_queries().values()}
        for query, countries in sent:
            if query in territory:
                self.assertTrue(set(countries) <= set(r.NOT_UK), countries)
            elif countries != [r.UK]:
                self.assertFalse(set(countries) & set(r.NOT_UK), countries)
        self.assertTrue(any(q in territory and "Q25230" in c for q, c in sent))
        self.assertTrue(any(q not in territory and c == ["Q45"] for q, c in sent))


class AliasRules(unittest.TestCase):
    """Reviewer items 4 and 7 (agent's calls)."""

    def aliases(self, name: str, country: str, uk_rows=(), alias_text="", kind="place") -> list[str]:
        rows = dict(countries=[PORTUGAL, b("Q5785", "Cayman Islands", "Q5785", "Cayman Islands")], settlements=list(uk_rows))
        row = b("Q999", name, "Q5785", country, aliases=alias_text, population="20000")
        rows["settlements"].append(row)
        found = {p["name"]: p for p in r.parse_results(payloads(**rows))}
        return found[name]["aliases"]

    def test_an_alias_equal_to_a_uk_entry_name_is_dropped_abroad(self) -> None:
        uk = [b("Q23436", "Edinburgh", "Q145", "United Kingdom", population="500000")]
        got = self.aliases("Edinburgh of the Seven Seas", "Cayman Islands", uk, "Edinburgh|Tristan Settlement")
        self.assertNotIn("Edinburgh", got)
        self.assertIn("Tristan Settlement", got)

    def test_the_uk_name_check_ignores_accents_and_case(self) -> None:
        uk = [b("Q1", "Cardiff", "Q145", "United Kingdom", population="400000")]
        self.assertEqual(self.aliases("Odd Place", "Cayman Islands", uk, "cardiff|Fine Name"), ["Fine Name"])

    def test_an_alias_equal_to_a_uk_entry_alias_is_dropped_abroad(self) -> None:
        # Londonderry is an alias of the UK's Derry; a place abroad does not keep it as an alias.
        uk = [b("Q171", "Derry", "Q145", "United Kingdom", aliases="Londonderry", population="85000")]
        self.assertEqual(self.aliases("Odd Place", "Cayman Islands", uk, "Londonderry|Fine Name"), ["Fine Name"])

    def test_a_uk_places_alias_equal_to_another_uk_name_is_kept(self) -> None:
        # The rule only protects UK names from places abroad: it never strips a UK place's own aliases.
        uk = [
            b("Q1", "Cardiff", "Q145", "United Kingdom", population="400000"),
            b("Q2", "Odd Town", "Q145", "United Kingdom", aliases="Cardiff", population="40000"),
        ]
        found = {p["name"]: p for p in r.parse_results(payloads(countries=[PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom")], settlements=uk))}
        self.assertEqual(found["Odd Town"]["aliases"], ["Cardiff"])

    def test_a_place_whose_own_name_is_a_uk_name_keeps_it(self) -> None:
        # Stanley (Falkland Islands) and Stanley (UK) still clash: the name is the place's own.
        uk = [b("Q1", "Stanley", "Q145", "United Kingdom", population="40000")]
        rows = dict(countries=[PORTUGAL], settlements=[*uk, b("Q2", "Stanley", "Q45", "Portugal", population="20000")])
        names = {p["name"] for p in r.parse_results(payloads(**rows))}
        self.assertIn("Stanley", names)

    def test_generic_aliases_are_dropped_and_the_name_is_kept(self) -> None:
        got = self.aliases("Cayman Brac", "Cayman Islands", [], "Village|The Village|settlement|Old Town|Main Island|Harbor|Brac Bluff")
        self.assertEqual(got, ["Brac Bluff"])
        # A generic word as an entry's own name stays.
        pl = payloads(countries=[PORTUGAL], settlements=[b("Q7", "Port", "Q45", "Portugal", population="20000")])
        self.assertIn("Port", {p["name"] for p in r.parse_results(pl)})

    def test_every_stop_word_is_folded_lower_case(self) -> None:
        for word in r.GENERIC_ALIASES:
            self.assertEqual(word, r._fold(word))
        for word in ("village", "the village", "settlement", "town", "city", "capital", "port", "cape", "old town",
                     "downtown", "main island", "big island", "island", "harbour", "harbor", "centre", "center"):
            self.assertIn(word, r.GENERIC_ALIASES)


class Camps(unittest.TestCase):
    """Reviewer item 6: camps (Q1326028, "camp", which holds internment and labour camps) are not towns."""

    def test_both_settlement_queries_leave_out_camps(self) -> None:
        for text in (r.build_queries()["settlements"], r.build_territory_queries()["settlements"]):
            self.assertIn("FILTER NOT EXISTS { ?item wdt:P31/wdt:P279* wd:Q1326028 }", text)


class Queries(unittest.TestCase):
    def test_four_queries_with_the_fixed_rules(self) -> None:
        queries = r.build_queries()
        self.assertEqual(set(queries), {"countries", "regions", "settlements", "islands"})
        self.assertIn("wd:Q3624078", queries["countries"])
        self.assertIn("wdt:P150", queries["regions"])
        self.assertIn("wd:Q486972", queries["settlements"])
        self.assertIn("wd:Q23442", queries["islands"])
        self.assertIn("15000", queries["settlements"])
        self.assertIn("15000", queries["islands"])

    def test_places_in_a_countrys_parts_and_wikipedia_names_are_asked_for(self) -> None:
        queries = r.build_queries()
        # Amsterdam (Q727) is in Netherlands (Q55), which is in the sovereign Kingdom of the Netherlands.
        self.assertIn("?item wdt:P17 ?mid . ?mid wdt:P17 ?country", queries["settlements"])
        self.assertIn("?item wdt:P17 ?mid . ?mid wdt:P17 ?country", queries["islands"])
        # The Dutch provinces are regions of Q55, a country (Q6256) whose P17 is the kingdom.
        self.assertIn("wd:Q6256", queries["regions"])
        # "China" is the English Wikipedia title of Q148, whose label is "People's Republic of China".
        self.assertIn("schema:about", queries["countries"])
        self.assertIn("https://en.wikipedia.org/", queries["countries"])


    def test_every_query_declares_the_prefixes_it_uses(self) -> None:
        # QLever (query-next.wikidata.org) does not add PREFIX lines the way the old service did.
        for name, text in r.build_queries().items():
            declared = set(re.findall(r"^PREFIX (\w+):", text, flags=re.MULTILINE))
            used = set(re.findall(r"(?<![\w?])(wd|wdt|p|ps|rdfs|skos|schema|wikibase):", text))
            self.assertTrue(used, name)
            self.assertLessEqual(used, declared, f"{name} uses a prefix it does not declare")

    def test_the_endpoint_is_wikidatas_qlever_service(self) -> None:
        self.assertEqual(r.SPARQL_URL, "https://query-next.wikidata.org/sparql")


class UkFetch(unittest.TestCase):
    def test_the_settlements_and_islands_queries_are_run_for_the_united_kingdom(self) -> None:
        asked: list[str] = []

        def fake(query: str) -> dict:
            if "VALUES ?country" not in query:
                return payload(PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom"))
            asked.append(query)
            return payload()

        with mock.patch.object(r, "_fetch_one", side_effect=fake), mock.patch.object(r.time, "sleep"):
            r.fetch(r.build_queries())
        uk_asks = [q for q in asked if "VALUES ?country { wd:Q145 }" in q]
        self.assertEqual(len(uk_asks), 2)
        self.assertTrue(any("wd:Q486972" in q for q in uk_asks))

    def test_uk_islands_are_fetched(self) -> None:
        # Decision 0023: the United Kingdom's islands (Isle of Wight, Anglesey) are asked for like any country's.
        asked: list[str] = []

        def fake(query: str) -> dict:
            if "VALUES ?country" not in query:
                return payload(PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom"))
            asked.append(query)
            return payload()

        with mock.patch.object(r, "_fetch_one", side_effect=fake), mock.patch.object(r.time, "sleep"):
            r.fetch(r.build_queries())
        uk_asks = [q for q in asked if "VALUES ?country { wd:Q145 }" in q]
        self.assertTrue(any("wd:Q23442" in q for q in uk_asks), "no island query for the United Kingdom")


class Main(unittest.TestCase):
    def test_refuses_a_result_with_no_countries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            with contextlib.redirect_stderr(io.StringIO()):
                code = r.main(["--output", str(out)], fetch=lambda queries: payloads())
            self.assertNotEqual(code, 0)
            self.assertFalse(out.exists())

    def test_source_block_records_query_and_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = r.main(["--output", str(out)], fetch=lambda queries: payloads(countries=[PORTUGAL]))
            self.assertEqual(code, 0)
            doc = json.loads(out.read_text(encoding="utf-8"))
            source = doc["source"]
            self.assertEqual(source["name"], "Wikidata")
            self.assertEqual(source["licence"], "CC0")
            self.assertEqual(source["url"], "https://query-next.wikidata.org/sparql")
            self.assertRegex(source["downloaded"], r"^\d{4}-\d{2}-\d{2}$")
            for text in r.build_queries().values():
                self.assertIn(text, source["query"])
            self.assertEqual(doc["places"]["Portugal"][0][1], "Portugal")
            self.assertNotIn("uk_names", doc)


class DropGuard(unittest.TestCase):
    """#208: a refresh that shrinks the list is refused unless --accept-drop is given. The 10%, 50% and 20-place
    thresholds are the agent's call (defaults)."""

    @staticmethod
    def doc(per_country: dict[str, int]) -> dict:
        places = [
            {"id": f"Q{i}", "name": f"{c} {i}", "aliases": [], "country": c, "kind": "place"}
            for c, n in per_country.items()
            for i in range(n)
        ]
        return {"source": {"name": "Wikidata"}, "places": places}

    @staticmethod
    def fetched(per_country: dict[str, int]):
        cid = {c: f"Q{900 + i}" for i, c in enumerate(per_country)}
        countries = [b(cid[c], c, cid[c], c) for c in per_country]
        settlements = [
            b(f"Q{1000 + 100 * k + i}", f"{c} {i}", cid[c], c, population="20000")
            for k, (c, n) in enumerate(per_country.items())
            for i in range(n)
        ]
        return lambda queries: payloads(countries=countries, settlements=settlements)

    def run_main(self, before: dict[str, int], after: dict[str, int], *extra: str) -> tuple[int, Path, str, str]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "places.json"
        out.write_text(r.render(self.doc(before)), encoding="utf-8")
        old = out.read_text(encoding="utf-8")
        err, so = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(so):
            code = r.main(["--output", str(out), "--compare-with", str(out), *extra], fetch=self.fetched(after))
        self.old = old
        return code, out, err.getvalue(), so.getvalue()

    def test_a_total_drop_of_more_than_ten_percent_writes_nothing(self) -> None:
        # Working: before 100 + 100 = 200 entries. After 100 + 70 places and 2 country rows = 172.
        # 200 - 172 = 28, which is 14%, over 10%.
        code, out, err, _ = self.run_main({"A": 100, "B": 100}, {"A": 100, "B": 70})
        self.assertEqual(code, 1)
        self.assertEqual(out.read_text(encoding="utf-8"), self.old)
        self.assertIn("--accept-drop", err)

    def test_a_drop_of_exactly_ten_percent_is_allowed(self) -> None:
        # Working: before 100 + 100 = 200 entries. After 100 + 78 places and 2 country rows = 180.
        # 200 - 180 = 20, exactly 10%: the rule is "more than 10%", so this is allowed.
        code, _, _, _ = self.run_main({"A": 100, "B": 100}, {"A": 100, "B": 78})
        self.assertEqual(code, 0)

    def test_a_drop_just_over_ten_percent_is_refused(self) -> None:
        # Working: after 100 + 77 places and 2 country rows = 179. 200 - 179 = 21, which is 10.5%.
        code, out, _, _ = self.run_main({"A": 100, "B": 100}, {"A": 100, "B": 77})
        self.assertEqual(code, 1)
        self.assertEqual(out.read_text(encoding="utf-8"), self.old)

    def test_a_country_that_falls_to_exactly_half_is_allowed(self) -> None:
        # Working: B had 30 entries. After 14 places and its country row = 15, exactly half of 30: allowed.
        code, _, _, _ = self.run_main({"A": 400, "B": 30}, {"A": 400, "B": 14})
        self.assertEqual(code, 0)

    def test_a_country_with_20_places_that_loses_more_than_half_writes_nothing(self) -> None:
        # Working: B had 30 entries (20 or more). Now 13 places and its country row = 14, under half of 30 (15).
        # The total goes from 430 to 415, about 3.5%, so only the country rule fires.
        code, out, err, _ = self.run_main({"A": 400, "B": 30}, {"A": 400, "B": 13})
        self.assertEqual(code, 1)
        self.assertEqual(out.read_text(encoding="utf-8"), self.old)
        self.assertIn("B", err)

    def test_a_small_country_may_lose_more_than_half(self) -> None:
        # Working: B had 10 entries (under 20), now 3 places and its country row = 4. The rule covers 20 or more.
        code, _, _, _ = self.run_main({"A": 400, "B": 10}, {"A": 400, "B": 3})
        self.assertEqual(code, 0)

    def test_a_country_that_disappears_writes_nothing(self) -> None:
        code, out, err, _ = self.run_main({"A": 400, "B": 3}, {"A": 400})
        self.assertEqual(code, 1)
        self.assertEqual(out.read_text(encoding="utf-8"), self.old)
        self.assertIn("B", err)

    def test_accept_drop_writes_and_says_what_it_accepted(self) -> None:
        code, out, _, so = self.run_main({"A": 100, "B": 100}, {"A": 100, "B": 70}, "--accept-drop")
        self.assertEqual(code, 0)
        self.assertNotEqual(out.read_text(encoding="utf-8"), self.old)
        self.assertIn("Accepted", so)

    def test_compare_with_checks_a_file_other_than_the_output(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        current, out = Path(tmp.name) / "current.json", Path(tmp.name) / "new.json"
        current.write_text(r.render(self.doc({"A": 100, "B": 100})), encoding="utf-8")
        args = ["--output", str(out), "--compare-with", str(current)]
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = r.main(args, fetch=self.fetched({"A": 100, "B": 70}))
        self.assertEqual(code, 1)
        self.assertFalse(out.exists())  # the output did not exist, and the guard still ran
        self.assertIn("--accept-drop", err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(r.main([*args, "--accept-drop"], fetch=self.fetched({"A": 100, "B": 70})), 0)
        self.assertTrue(out.exists())

    def test_compare_with_defaults_to_the_committed_list(self) -> None:
        parser_default = r.DEFAULT_OUTPUT
        self.assertEqual(COMMITTED_LIST, parser_default)

    def test_an_interrupted_write_leaves_the_old_file_whole(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out = Path(tmp.name) / "places.json"
        out.write_text(r.render(self.doc({"A": 5})), encoding="utf-8")
        old = out.read_text(encoding="utf-8")
        with mock.patch.object(r.os, "replace", side_effect=OSError("disk gone")), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(OSError):
                r.main(["--output", str(out)], fetch=self.fetched({"A": 5}))
        self.assertEqual(out.read_text(encoding="utf-8"), old)
        self.assertEqual([p.name for p in Path(tmp.name).iterdir()], ["places.json"])  # no temporary file left


class _Body(io.BytesIO):
    """A stand-in for the HTTP response urlopen returns."""

    def __enter__(self) -> "_Body":
        return self

    def __exit__(self, *exc: object) -> None:
        return None


TIMEOUT_TAIL = b"\njava.util.concurrent.TimeoutException\n\tat java.base/java.util.concurrent.FutureTask.get"


class TimeOuts(unittest.TestCase):
    """The Query Service answers a query that runs too long with HTTP 200, part of the JSON, then Java error text."""

    def test_json_followed_by_extra_text_is_a_timeout_not_parsed(self) -> None:
        body = json.dumps(payload(PORTUGAL)).encode() + TIMEOUT_TAIL
        with mock.patch.object(r.urllib.request, "urlopen", return_value=_Body(body)), mock.patch.object(r.time, "sleep"):
            with self.assertRaises(r.QueryTimeout):
                r._fetch_one("SELECT")

    def test_valid_json_alone_is_parsed(self) -> None:
        body = json.dumps(payload(PORTUGAL)).encode()
        with mock.patch.object(r.urllib.request, "urlopen", return_value=_Body(body)):
            self.assertEqual(r._fetch_one("SELECT"), payload(PORTUGAL))

    def test_a_timed_out_group_is_split_down_to_single_countries(self) -> None:
        asked: list[list[str]] = []

        def fake(query: str) -> dict:
            ids = sorted(re.findall(r"wd:(Q\d+)", query.split("?item wdt:P17")[0].split("VALUES")[-1]))
            asked.append(ids)
            if len(ids) > 1:
                raise r.QueryTimeout("too slow")
            return payload(b(f"I{ids[0]}", "Town " + ids[0], ids[0], "Country " + ids[0], population="20000"))

        with mock.patch.object(r, "_fetch_one", side_effect=fake):
            rows = r._run_for_countries(r._ITEM_COUNTRY, ["Q1", "Q2", "Q3"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(asked[0], ["Q1", "Q2", "Q3"])
        self.assertIn(["Q1"], asked)
        self.assertIn(["Q3"], asked)

    def test_a_single_country_that_keeps_timing_out_fails_the_run_and_writes_nothing(self) -> None:
        def fake(query: str) -> dict:
            if "VALUES ?country { wd:Q45 }" in query:
                raise r.QueryTimeout("too slow")
            return payload(b("Q45", "Portugal", "Q45", "Portugal"))

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            err = io.StringIO()
            with mock.patch.object(r, "_fetch_one", side_effect=fake), mock.patch.object(r.time, "sleep"):
                with contextlib.redirect_stderr(err):
                    code = r.main(["--output", str(out)], fetch=r.fetch)
            self.assertNotEqual(code, 0)
            self.assertFalse(out.exists())
            self.assertIn("Q45", err.getvalue())
            self.assertIn("time", err.getvalue().lower())

    def test_a_dropped_connection_or_a_short_read_is_retried(self) -> None:
        # infra#180: a connection closed with no answer, and an answer cut short, are retried like any dropped connection.
        body = json.dumps(payload(PORTUGAL)).encode()
        for error in (http.client.RemoteDisconnected("closed"), http.client.IncompleteRead(b"par", 10)):
            with self.subTest(error=type(error).__name__):
                opener = mock.Mock(side_effect=[error, _Body(body)])
                with mock.patch.object(r.urllib.request, "urlopen", opener), mock.patch.object(r.time, "sleep"):
                    self.assertEqual(r._fetch_one("SELECT"), payload(PORTUGAL))
                self.assertEqual(opener.call_count, 2)
                first, second = (c.args[0] for c in opener.call_args_list)
                self.assertIsNot(first, second)  # a fresh Request for each try

    def test_http_500_is_a_timeout_with_no_retry(self) -> None:
        error = r.urllib.error.HTTPError("https://x", 500, "Server Error", None, None)  # type: ignore[arg-type]
        with mock.patch.object(r.urllib.request, "urlopen", side_effect=error) as opened, mock.patch.object(r.time, "sleep") as slept:
            with self.assertRaises(r.QueryTimeout):
                r._fetch_one("SELECT")
        slept.assert_not_called()
        self.assertEqual(opened.call_count, 1)

    def test_a_single_country_that_times_out_is_fetched_in_population_bands(self) -> None:
        sent: list[str] = []

        def fake(query: str) -> dict:
            sent.append(query)
            if "FILTER(?pop >= 15000)" in query:
                raise r.QueryTimeout("too slow")
            n = len(sent)
            return payload(b(f"Q{n}", f"Town {n}", "Q183", "Germany", population="20000"))

        query = r.build_queries()["settlements"]
        with mock.patch.object(r, "_fetch_one", side_effect=fake), mock.patch.object(r.time, "sleep"):
            rows = r._run_for_countries(query, ["Q183"])
        self.assertEqual(len(rows), 3)
        bands = sent[-3:]
        self.assertIn("FILTER(?pop >= 15000 && ?pop < 30000)", bands[0])
        self.assertIn("FILTER(?pop >= 30000 && ?pop < 100000)", bands[1])
        self.assertIn("FILTER(?pop >= 100000)", bands[2])
        self.assertNotIn("?pop <", bands[2])
        for band in bands:
            self.assertIn("VALUES ?country { wd:Q183 }", band)

    def test_a_band_that_times_out_three_times_fails_the_run_naming_country_and_band(self) -> None:
        def fake(query: str) -> dict:
            if "VALUES ?country" not in query:
                return payload(b("Q183", "Germany", "Q183", "Germany"))
            if "?pop >= 30000 && ?pop < 100000" in query or "FILTER(?pop >= 15000)" in query:
                raise r.QueryTimeout("too slow")
            return payload()

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            err = io.StringIO()
            with mock.patch.object(r, "_fetch_one", side_effect=fake), mock.patch.object(r.time, "sleep"):
                with contextlib.redirect_stderr(err):
                    code = r.main(["--output", str(out)], fetch=r.fetch)
            self.assertNotEqual(code, 0)
            self.assertFalse(out.exists())
            self.assertIn("Q183", err.getvalue())
            self.assertIn("30000", err.getvalue())
            self.assertIn("100000", err.getvalue())

    def test_an_item_returned_by_two_bands_appears_once(self) -> None:
        # An item with two population values (for example two census years) can match two bands.
        a = b("Q1726", "Munich", "Q183", "Germany", population="25000")
        c = b("Q1726", "Munich", "Q183", "Germany", population="1500000")
        found = r.parse_results(payloads(countries=[b("Q183", "Germany", "Q183", "Germany")], settlements=[a, c]))
        self.assertEqual([p["id"] for p in found if p["name"] == "Munich"], ["Q1726"])


class _ProxyHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        line = self.rfile.readline().decode("latin-1").strip()
        while self.rfile.readline().strip():  # skip the headers
            pass
        self.server.connects.append(line)  # type: ignore[attr-defined]
        status = self.server.statuses.pop(0) if self.server.statuses else 403  # type: ignore[attr-defined]
        # 200 opens the tunnel, then the connection ends: the first try fails after the proxy accepted it.
        self.wfile.write(f"HTTP/1.1 {status} refused\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())


class _FakeProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, statuses: list[int]) -> None:
        super().__init__(("127.0.0.1", 0), _ProxyHandler)
        self.connects: list[str] = []
        self.statuses = statuses


class RetryThroughAProxy(unittest.TestCase):
    def _run_through_a_fake_proxy(self) -> list[str]:
        proxy = _FakeProxy([200, 403, 403, 403, 403, 403])
        thread = threading.Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        address = f"http://127.0.0.1:{proxy.server_address[1]}"
        # The sandbox lists 127.0.0.1 in no_proxy, which would skip the fake proxy.
        env = {"https_proxy": address, "HTTPS_PROXY": address, "http_proxy": address, "HTTP_PROXY": address, "no_proxy": "", "NO_PROXY": ""}
        try:
            # urlopen builds one shared opener on its first call and reads the proxy settings only then.
            # Patching it to None gives this test a new opener under the patched environment, and puts the
            # old one back afterwards, so the test does not depend on, or change, any earlier state.
            with mock.patch.dict("os.environ", env), mock.patch.object(r.urllib.request, "_opener", None), mock.patch.object(r.time, "sleep"):
                with self.assertRaises(urllib.error.URLError):
                    r._fetch_one("SELECT * WHERE {}")
        finally:
            proxy.shutdown()
            proxy.server_close()
        return proxy.connects

    def test_every_retry_asks_the_proxy_for_port_443(self) -> None:
        """urllib changes a Request when it first goes through a proxy; reusing it made retries CONNECT to port 80."""
        connects = self._run_through_a_fake_proxy()
        self.assertGreaterEqual(len(connects), 2)
        for line in connects:
            self.assertRegex(line, r"^CONNECT [\w.-]+:443 ", line)

    def test_the_proxy_test_ignores_an_opener_installed_earlier_and_puts_it_back(self) -> None:
        earlier = r.urllib.request.build_opener(r.urllib.request.ProxyHandler({}))
        with mock.patch.object(r.urllib.request, "_opener", earlier):
            connects = self._run_through_a_fake_proxy()
            self.assertIs(r.urllib.request._opener, earlier)
        self.assertGreaterEqual(len(connects), 2)


# The British Overseas Territories as Wikidata lists them (instances of Q46395, read live on 6 Dec 2026).
OVERSEAS = {
    "Q13353": "Montserrat",
    "Q1410": "Gibraltar",
    "Q165783": "British Antarctic Territory",
    "Q18221": "Turks and Caicos Islands",
    "Q192184": "Saint Helena, Ascension and Tristan da Cunha",
    "Q23635": "Bermuda",
    "Q25228": "Anguilla",
    "Q25305": "British Virgin Islands",
    "Q35086": "South Georgia and the South Sandwich Islands",
    "Q35672": "Pitcairn Islands",
    "Q37362": "Akrotiri and Dhekelia",
    "Q43448": "British Indian Ocean Territory",
    "Q5785": "Cayman Islands",
    "Q9648": "Falkland Islands",
}


class OverseasTerritories(unittest.TestCase):
    """Owner's choice, 6 Dec 2026: "Add them as places (Recommended)", as for the Crown Dependencies."""

    def test_the_tool_lists_the_fourteen_territories(self) -> None:
        self.assertEqual(set(r.OVERSEAS_TERRITORIES), set(OVERSEAS))

    def test_every_query_includes_every_territory(self) -> None:
        queries = r.build_queries()
        for name in ("countries", "regions", "settlements", "islands"):
            for qid in OVERSEAS:
                self.assertIn("wd:" + qid, queries[name], name)

    def test_a_territory_is_a_country_entry_with_its_places_and_not_listed_under_the_uk(self) -> None:
        # Wikidata gives the Cayman Islands (Q5785) and Gibraltar (Q1410) P17 = the United Kingdom.
        # George Town (Q172996) comes back under the Cayman Islands and, through P17/P17, under the UK.
        # Gibraltar itself is also a UK settlement row: it must not be listed under the UK.
        pl = payloads(
            countries=[PORTUGAL, b("Q5785", "Cayman Islands", "Q5785", "Cayman Islands"), b("Q1410", "Gibraltar", "Q1410", "Gibraltar")],
            settlements=[
                b("Q172996", "George Town", "Q5785", "Cayman Islands", population="27704"),
                b("Q172996", "George Town", "Q145", "United Kingdom", population="27704"),
                b("Q1410", "Gibraltar", "Q145", "United Kingdom", population="32688"),
                b("Q18125", "Manchester", "Q145", "United Kingdom", population="552000"),
            ],
        )
        found = {(p["name"], p["country"], p["kind"]) for p in r.parse_results(pl)}
        self.assertIn(("Cayman Islands", "Cayman Islands", "country"), found)
        self.assertIn(("Gibraltar", "Gibraltar", "country"), found)
        self.assertIn(("George Town", "Cayman Islands", "place"), found)
        self.assertNotIn(("George Town", "United Kingdom", "place"), found)
        self.assertNotIn(("Gibraltar", "United Kingdom", "place"), found)
        self.assertIn(("Manchester", "United Kingdom", "place"), found)


class ShortCountryAliases(unittest.TestCase):
    def test_a_country_alias_of_two_letters_or_fewer_is_kept_only_in_capitals(self) -> None:
        # "by" (Belarus) and "oz" (Australia) are words a model could return by mistake; "US" and "EU"-style
        # capitals are written that way in Wikidata as abbreviations, so they stay.
        found = r.parse_results(
            payloads(
                countries=[
                    b("Q184", "Belarus", "Q184", "Belarus", aliases="by|Belorussia"),
                    b("Q408", "Australia", "Q408", "Australia", aliases="oz|Oz|AU|Straya"),
                ]
            )
        )
        aliases = {p["name"]: p["aliases"] for p in found}
        self.assertEqual(aliases["Belarus"], ["Belorussia"])
        self.assertEqual(aliases["Australia"], ["AU", "Straya"])

    def test_a_short_place_alias_is_dropped(self) -> None:
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[b("Q597", "Lisbon", "Q45", "Portugal", aliases="li|Lisboa", population="545796")]))
        self.assertEqual([p["aliases"] for p in found if p["name"] == "Lisbon"], [["Lisboa"]])


class ShortAliasRule(unittest.TestCase):
    """#226: an alias that folds to fewer than 3 characters is dropped, unless it is 2 ASCII capitals."""

    def test_the_rule(self) -> None:
        for dropped in ("", "I", "Am", "cx", "Sé", "Dc", "É", "\ufffd\ufffd\ufffd\ufffd", ".re", "Ky.", "K1", "A.", "D.c.", "K.1"):
            self.assertFalse(r._long_enough(dropped), dropped)
        # A code written with dots or a sign keeps its 2 capitals ("U.S.", "D.C.", "B&H"): the
        # classifier may name a place that way, and it folds to its own key ("u s").
        for kept in ("DC", "CA", "Man", "Ély", "St. Ives", "U.S.", "D.C.", "U. S.", "B&H"):
            self.assertTrue(r._long_enough(kept), kept)

    def test_it_applies_to_every_kind(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[PORTUGAL],
                regions=[b("Q1", "Quebec", "Q45", "Portugal", aliases="QC|Qc|Que")],
                settlements=[b("Q2", "Porto", "Q45", "Portugal", aliases="Am|PO|Oporto", population="20000")],
            )
        )
        aliases = {p["name"]: p["aliases"] for p in found}
        self.assertEqual(aliases["Quebec"], ["QC", "Que"])
        self.assertEqual(aliases["Porto"], ["Oporto", "PO"])

    def test_reapply_to_a_committed_document_removes_only_short_aliases(self) -> None:
        document = {
            "source": {"name": "Wikidata"},
            "places": [
                {"id": "Q1", "name": "Ab", "country": "X", "kind": "place", "aliases": ["Am", "Abc", "ZZ", "é"]},
                {"id": "Q2", "name": "Cd", "country": "X", "kind": "region", "aliases": ["cx"]},
            ],
        }
        out, removed = r.reapply_alias_rules(document)
        self.assertEqual(removed, {"place": 2, "region": 1})
        self.assertEqual([p["aliases"] for p in out["places"]], [["Abc", "ZZ"], []])
        self.assertEqual(out["source"], document["source"])
        again, none = r.reapply_alias_rules(out)
        self.assertEqual(none, {})
        self.assertEqual(again, out)


class RecordedAliases(unittest.TestCase):
    """The recorded alias list (#308, owner's choice, 14 Dec 2026): `tools/data/place-aliases.json`."""

    @staticmethod
    def rows() -> list[dict]:
        return [
            {"id": "Q1", "name": "Newcastle upon Tyne", "country": "United Kingdom", "kind": "place", "aliases": ["Geordieland"]},
            {"id": "Q2", "name": "Newcastle", "country": "Australia", "kind": "place", "aliases": []},
            {"id": "Q3", "name": "Neuchatel", "country": "Switzerland", "kind": "place", "aliases": ["Newcastle", "Neuenburg"]},
            {"id": "Q4", "name": "London", "country": "Canada", "kind": "place", "aliases": ["City of London"]},
        ]

    @staticmethod
    def extra(*add: tuple[str, str], remove: tuple[tuple[str, str], ...] = ()) -> dict:
        row = {"reason": "test", "issue": 308, "added": "2026-12-14"}
        return {
            "source": {"name": "test"},
            "add": [{"wikidata": i, "alias": a, **row} for i, a in add],
            "remove": [{"wikidata": i, "alias": a, **row} for i, a in remove],
        }

    def test_extra_aliases_are_added_and_removed(self) -> None:
        # Working: Q1 holds "Geordieland"; adding "Newcastle" gives the sorted pair. Q4 holds one alias; removing it leaves none.
        # Source: the alias list's own rows (the test's), not Wikidata.
        out = r.apply_extra_aliases(self.rows(), self.extra(("Q1", "Newcastle"), remove=(("Q4", "City of London"),)))
        by_id = {p["id"]: p["aliases"] for p in out}
        self.assertEqual(by_id["Q1"], ["Geordieland", "Newcastle"])
        self.assertEqual(by_id["Q4"], [])

    def test_an_extra_alias_never_replaces_a_name(self) -> None:
        # An alias never changes a name, a country, a kind or a position, and never adds an entry (Review Focus 2).
        before = [dict(p) for p in self.rows()]
        out = r.apply_extra_aliases(self.rows(), self.extra(("Q1", "Newcastle"), ("Q1", "Newcastle upon Tyne")))
        self.assertEqual(len(out), len(before))
        for old, new in zip(before, out):
            self.assertEqual({k: v for k, v in old.items() if k != "aliases"}, {k: v for k, v in new.items() if k != "aliases"})
        # An alias equal to the entry's own name is not added.
        self.assertEqual([p for p in out if p["id"] == "Q1"][0]["aliases"], ["Geordieland", "Newcastle"])

    def test_an_alias_row_for_a_missing_place_is_refused(self) -> None:
        with self.assertRaises(SystemExit) as caught:
            r.apply_extra_aliases(self.rows(), self.extra(("Q999", "Nowhere")))
        self.assertIn("Q999", str(caught.exception))
        with self.assertRaises(SystemExit):
            r.apply_extra_aliases(self.rows(), self.extra(remove=(("Q999", "Nowhere"),)))

    def test_every_alias_row_has_its_reason_and_date(self) -> None:
        document = json.loads(REAL_ALIASES.read_text(encoding="utf-8"))
        rows = document["add"] + document["remove"]
        self.assertTrue(document["add"])
        for row in rows:
            self.assertRegex(row["wikidata"], r"^Q\d+$")
            self.assertTrue(row["alias"].strip(), row)
            self.assertTrue(row["reason"].strip(), row)
            self.assertIsInstance(row["issue"], int)
            self.assertRegex(row["added"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertEqual(set(row), {"wikidata", "alias", "reason", "issue", "added"})
        # Every wikidata ID in the file is in the committed list (the tool refuses otherwise).
        ids = {p["id"] for p in r.load_document(COMMITTED_LIST)["places"]}
        for row in rows:
            self.assertIn(row["wikidata"], ids)

    def test_a_uk_alias_removes_the_same_alias_abroad(self) -> None:
        # The 0023 rule, after the extras: "Newcastle" now belongs to a UK entry, so Neuchatel's alias goes;
        # Australia's Newcastle keeps its own name.
        out = r.apply_alias_rules(self.rows(), self.extra(("Q1", "Newcastle"), ("Q1", "City of London")))
        by_id = {p["id"]: p for p in out}
        self.assertEqual(by_id["Q3"]["aliases"], ["Neuenburg"])
        self.assertEqual(by_id["Q4"]["aliases"], [])
        self.assertEqual(by_id["Q2"]["name"], "Newcastle")

    def test_the_committed_list_equals_the_committed_aliases_reapplied(self) -> None:
        # The committed places.json and tools/data/place-aliases.json stay in step: reapplying the list changes nothing.
        document = r.load_document(COMMITTED_LIST)
        out, removed = r.reapply_alias_rules(document, r.load_extra_aliases(REAL_ALIASES))
        self.assertEqual(removed, {})
        self.assertEqual(r.render(out), r.render(document))

    def test_the_reapply_mode_applies_the_list_and_the_uk_rule(self) -> None:
        document = {"source": {"name": "Wikidata"}, "places": self.rows()}
        out, _ = r.reapply_alias_rules(document, self.extra(("Q1", "Newcastle")))
        by_id = {p["id"]: p["aliases"] for p in out["places"]}
        self.assertEqual(by_id["Q1"], ["Geordieland", "Newcastle"])
        self.assertEqual(by_id["Q3"], ["Neuenburg"])
        self.assertEqual(out["source"], document["source"])
        again, _ = r.reapply_alias_rules(out, self.extra(("Q1", "Newcastle")))
        self.assertEqual(again, out)

    def test_the_queries_read_mul_aliases_in_their_own_column(self) -> None:
        # Wikidata's bots move an English alias that other languages share to "mul" (Newcastle, Q1425428),
        # so a refresh that read only "en" lost it (#308). They come in ?mulAliases, apart from the English ?aliases,
        # so the parser can hold them to a stricter length rule.
        queries = [*r.build_queries().values(), *r.build_territory_queries().values()]
        for query in queries:
            self.assertIn('FILTER(LANG(?mulAlias) = "mul")', query)
            self.assertIn("AS ?mulAliases", query)
            self.assertIn('FILTER(LANG(?alias) = "en")', query)
            self.assertNotIn('LANG(?alias) = "mul"', query)

    def test_a_two_letter_mul_alias_is_ignored_and_a_three_letter_one_is_kept(self) -> None:
        # Working: "UK" folds to "uk", 2 letters: ignored from mul (owner, 14 Dec 2026: 92 two-letter codes made new
        # clashes); "UK (country)" is measured as "UK", the way `_clean_aliases` strips a bracketed suffix. "Nyc" folds to "nyc", 3 letters: kept. "U.S." folds to "u s", 2 letters: ignored. A 2-letter code
        # in the English aliases is still kept (the short-alias rule).
        row = b("Q2", "Porto", "Q45", "Portugal", aliases="PO", population="20000")
        row["mulAliases"] = {"type": "literal", "value": "UK|UK (country)|Nyc (city)|Nyc|U.S.|\u30dd\u30eb\u30c8|Town|Po, Porto|Oporto"}
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[row]))
        self.assertEqual({p["name"]: p["aliases"] for p in found}["Porto"], ["Nyc", "Oporto", "PO"])

    def test_a_mul_alias_that_repeats_an_english_one_is_listed_once(self) -> None:
        row = b("Q2", "Porto", "Q45", "Portugal", aliases="Oporto", population="20000")
        row["mulAliases"] = {"type": "literal", "value": "Oporto"}
        found = r.parse_results(payloads(countries=[PORTUGAL], settlements=[row]))
        self.assertEqual({p["name"]: p["aliases"] for p in found}["Porto"], ["Oporto"])

    def test_a_row_with_a_too_short_or_generic_alias_is_dropped_by_the_rules(self) -> None:
        # "Ab" is too short, "Town" is generic, "Neu, X" has a comma and "\u30cb\u30e5\u30fc" is not Latin script.
        out = r.apply_alias_rules(self.rows(), self.extra(("Q1", "Ab"), ("Q1", "Town"), ("Q1", "Neu, X"), ("Q1", "\u30cb\u30e5\u30fc")))
        self.assertEqual([p for p in out if p["id"] == "Q1"][0]["aliases"], ["Geordieland"])


class CountryIds(unittest.TestCase):
    def test_country_ids_from_the_service_must_be_q_numbers(self) -> None:
        bad = payload(PORTUGAL, b("Q1 } . ?x ?y ?z . VALUES ?a { wd:Q2", "Bad", "Q1 } . ?x ?y ?z . VALUES ?a { wd:Q2", "Bad"))
        with self.assertRaises(ValueError):
            r._country_ids(bad)

    def test_good_country_ids_pass(self) -> None:
        self.assertEqual(r._country_ids(payload(PORTUGAL, b("Q5785", "Cayman Islands", "Q5785", "Cayman Islands"))), ["Q45", "Q5785"])



def place(qid: str, name: str, country: str, kind: str = "place") -> dict:
    return {"id": qid, "name": name, "aliases": [], "country": country, "kind": kind}


def entry(qid: str, take: str | None, **more: object) -> dict:
    name = {"Q128499": "Yalta", "Q15966495": "Republic of Crimea", "Q756294": "Crimea"}.get(qid, qid)
    return {"wikidata": qid, "name": name, "take": take, "drops": ["Russia"], **more}


YALTA_ROWS = [
    place("Q212", "Ukraine", "Ukraine", "country"),
    place("Q159", "Russia", "Russia", "country"),
    place("Q128499", "Yalta", "Russia"),
    place("Q128499", "Yalta", "Ukraine"),
]


class DisputedPlaces(unittest.TestCase):
    """The reviewed table of places in disputed areas (#287; owner, 24 Dec 2026: "Follow GOV.UK")."""

    def pairs(self, rows: list) -> list:
        return sorted((p["id"], p["country"]) for p in rows)

    def test_a_place_listed_twice_is_left_once_in_the_table_country(self) -> None:
        rows, notes = r.apply_disputed(YALTA_ROWS, {"places": [entry("Q128499", "Ukraine")]})
        self.assertEqual(self.pairs(rows), [("Q128499", "Ukraine"), ("Q159", "Russia"), ("Q212", "Ukraine")])
        self.assertEqual(notes, [])

    def test_a_place_listed_only_elsewhere_moves(self) -> None:
        rows, _ = r.apply_disputed(YALTA_ROWS[:3], {"places": [entry("Q128499", "Ukraine")]})
        self.assertEqual(self.pairs(rows), [("Q128499", "Ukraine"), ("Q159", "Russia"), ("Q212", "Ukraine")])

    def test_a_table_entry_with_no_match_stops_the_tool(self) -> None:
        with self.assertRaisesRegex(SystemExit, "Q999.*matches no place"):
            r.apply_disputed(YALTA_ROWS, {"places": [entry("Q999", "Ukraine")]})

    def test_a_country_that_is_not_listed_stops_the_tool(self) -> None:
        with self.assertRaisesRegex(SystemExit, "Narnia"):
            r.apply_disputed(YALTA_ROWS, {"places": [entry("Q128499", "Narnia")]})

    def test_a_place_left_out_needs_the_entry_it_is_the_same_as(self) -> None:
        rows = [*YALTA_ROWS, place("Q15966495", "Republic of Crimea", "Russia", "region")]
        table = {"places": [entry("Q15966495", None, same_as="Q128499")]}
        out, _ = r.apply_disputed(rows, table)
        self.assertNotIn("Q15966495", {p["id"] for p in out})
        # Applying it again changes nothing: the row is already out.
        again, _ = r.apply_disputed(out, table)
        self.assertEqual(again, out)
        with self.assertRaisesRegex(SystemExit, "matches no place"):
            r.apply_disputed(rows, {"places": [entry("Q15966495", None, same_as="Q999")]})

    def test_a_country_of_the_table_is_added_once(self) -> None:
        table = {"countries": [{"wikidata": "Q6250", "name": "Western Sahara", "aliases": ["ESH"], "position": [25.0, -13.0]}], "places": []}
        rows, _ = r.apply_disputed(YALTA_ROWS, table)
        again, _ = r.apply_disputed(rows, table)
        self.assertEqual(
            [p for p in again if p["id"] == "Q6250"],
            [{"id": "Q6250", "name": "Western Sahara", "aliases": ["ESH"], "country": "Western Sahara", "kind": "country", "position": [25.0, -13.0]}],
        )

    def test_a_copy_under_a_country_the_table_does_not_name_is_reported(self) -> None:
        rows = [*YALTA_ROWS, place("Q128499", "Yalta", "Moldova")]
        out, notes = r.apply_disputed(rows, {"places": [entry("Q128499", "Ukraine")]})
        self.assertEqual(self.pairs(out).count(("Q128499", "Ukraine")), 1)
        self.assertEqual(len(notes), 1)
        self.assertIn("Moldova", notes[0])

    def test_every_move_between_countries_is_reported(self) -> None:
        old = [place("Q1524664", "Gilo", "Palestine"), *YALTA_ROWS, place("Q1", "Gone", "Russia")]
        new = [place("Q1524664", "Gilo", "Israel"), place("Q128499", "Yalta", "Ukraine"), place("Q2", "New", "Russia")]
        self.assertEqual(
            r.moved_places(old, new),
            ["Q128499 Yalta: Russia, Ukraine -> Ukraine", "Q1524664 Gilo: Palestine -> Israel"],
        )

    def test_a_refresh_applies_the_table_and_lists_moves_for_the_owner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "disputed-places.json"
            table.write_text(json.dumps({"read": "2026-12-24", "countries": [], "places": [entry("Q128499", "Ukraine")]}), encoding="utf-8")
            before = [*YALTA_ROWS, place("Q1524664", "Gilo", "Palestine")]
            out.write_text(r.render({"source": {}, "places": before}), encoding="utf-8")
            answer = payloads(
                countries=[b("Q212", "Ukraine", "Q212", "Ukraine"), b("Q159", "Russia", "Q159", "Russia")],
                settlements=[
                    b("Q128499", "Yalta", "Q159", "Russia", population="76000"),
                    b("Q128499", "Yalta", "Q212", "Ukraine", population="76000"),
                    b("Q1524664", "Gilo", "Q212", "Ukraine", population="30000"),
                ],
            )
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                code = r.main(["--output", str(out), "--compare-with", str(out), "--disputed", str(table), "--accept-drop"], fetch=lambda _: answer)
            self.assertEqual(code, 0)
            self.assertEqual(
                self.pairs(r.load_document(out)["places"]),
                [("Q128499", "Ukraine"), ("Q1524664", "Ukraine"), ("Q159", "Russia"), ("Q212", "Ukraine")],
            )
            self.assertIn("Needs the owner", said.getvalue())
            self.assertIn("Q128499 Yalta: Russia, Ukraine -> Ukraine", said.getvalue())
            self.assertIn("Q1524664 Gilo: Palestine -> Ukraine", said.getvalue())  # not in the table

    def test_the_table_can_be_applied_to_the_file_without_a_download(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "disputed-places.json"
            table.write_text(json.dumps({"read": "2026-12-24", "countries": [], "places": [entry("Q128499", "Ukraine")]}), encoding="utf-8")
            out.write_text(r.render({"source": {"name": "Wikidata"}, "places": YALTA_ROWS}), encoding="utf-8")

            def no_fetch(_: object) -> dict:
                raise AssertionError("no download")

            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(r.main(["--apply-disputed", "--output", str(out), "--disputed", str(table)], fetch=no_fetch), 0)
            document = r.load_document(out)
            self.assertEqual(self.pairs(document["places"]).count(("Q128499", "Ukraine")), 1)
            self.assertNotIn(("Q128499", "Russia"), self.pairs(document["places"]))
            self.assertEqual(document["source"], {"name": "Wikidata", "reviewed": {"table": "tools/data/disputed-places.json", "read": "2026-12-24"}})

    def test_a_row_whose_name_is_not_its_entry_s_name_stops_the_tool(self) -> None:
        with self.assertRaisesRegex(SystemExit, "Q128499.*Sudak.*Yalta"):
            r.apply_disputed(YALTA_ROWS, {"places": [{**entry("Q128499", "Ukraine"), "name": "Sudak"}]})

    def test_the_countries_each_place_left_are_kept_for_the_app(self) -> None:
        # A place left out passes its former countries to the entry that is the same area.
        table = {"places": [entry("Q128499", "Ukraine"), entry("Q15966495", None, same_as="Q756294"), {**entry("Q756294", "Ukraine"), "drops": ["Moldova"]}]}
        self.assertEqual(r.formerly(table), {"Q128499": ["Russia"], "Q756294": ["Moldova", "Russia"]})
        document = {"source": {}, "formerly": r.formerly(table), "places": YALTA_ROWS}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            out.write_text(r.render(document), encoding="utf-8")
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["formerly"], document["formerly"])
            self.assertEqual(r.load_document(out)["formerly"], document["formerly"])

    def test_a_country_that_was_a_data_error_is_not_a_former_one(self) -> None:
        table = {"places": [{**entry("Q128499", "Ukraine"), "match": "error"}]}
        self.assertEqual(r.formerly(table), {})

    def test_applying_the_table_prints_the_moves_and_each_new_place_in_two_countries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "disputed-places.json"
            table.write_text(json.dumps({"read": "2026-12-24", "places": [entry("Q128499", "Ukraine")]}), encoding="utf-8")
            out.write_text(r.render({"source": {}, "places": YALTA_ROWS}), encoding="utf-8")
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                r.main(["--apply-disputed", "--output", str(out), "--disputed", str(table)])
            self.assertIn("Needs the owner", said.getvalue())
            self.assertIn("Q128499 Yalta: Russia, Ukraine -> Ukraine", said.getvalue())
            self.assertEqual(r.load_document(out)["formerly"], {"Q128499": ["Russia"]})

    def test_a_place_newly_in_two_countries_needs_the_owner(self) -> None:
        old = [place("Q1", "Old", "Russia"), place("Q1", "Old", "Ukraine"), place("Q2", "Kept", "Russia")]
        new = [*old, place("Q2", "Kept", "Ukraine"), place("Q3", "Born", "Russia"), place("Q3", "Born", "Ukraine")]
        self.assertEqual(
            r.newly_shared(old, new),
            ["Q2 Kept: listed under Russia, Ukraine", "Q3 Born: listed under Russia, Ukraine"],
        )

    def test_a_refresh_with_no_list_to_compare_with_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "disputed-places.json"
            table.write_text(json.dumps({"places": []}), encoding="utf-8")
            broken = Path(tmp) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            answer = payloads(countries=[b("Q212", "Ukraine", "Q212", "Ukraine")])
            for compare in (Path(tmp) / "absent.json", broken):
                said = io.StringIO()
                with contextlib.redirect_stdout(said):
                    code = r.main(["--output", str(out), "--compare-with", str(compare), "--disputed", str(table), "--accept-drop"], fetch=lambda _: answer)
                self.assertEqual(code, 0, compare)
                self.assertIn(f"Could not compare with {compare}", said.getvalue())

    def test_the_refresh_asks_about_western_sahara_as_a_country(self) -> None:
        for query in [*r.build_queries().values(), *r.build_territory_queries().values()]:
            self.assertIn("wd:Q6250", query)

    def test_every_row_has_its_page_quote_and_date(self) -> None:
        table = r.load_disputed(REAL_DISPUTED)
        self.assertEqual(len({row["wikidata"] for row in table["places"]}), len(table["places"]))
        for row in table["places"]:
            # A dispute rests on a GOV.UK page; a plain error in Wikidata (owner, 24 Dec 2026) on the item itself.
            source = rf"^https://www\.wikidata\.org/wiki/{row['wikidata']}$" if row["match"] == "error" else r"^https://www\.gov\.uk/foreign-travel-advice/[a-z-]+$"
            self.assertRegex(row["page"], source, row)
            self.assertTrue(row["quote"].strip(), row)
            self.assertRegex(row["read"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertTrue(row["drops"], row)
            # How the page covers the place: it names it, its position falls in the area, or the owner read it so.
            self.assertIn(row["match"], {"named", "position", "owner", "error"}, row)
            if row["match"] != "named":
                self.assertTrue(row["note"].strip(), row)
            self.assertNotIn(row["take"], row["drops"], row)

    def test_the_committed_list_already_holds_the_table(self) -> None:
        document = r.load_document(COMMITTED_LIST)
        rows, notes = r.apply_disputed(document["places"], r.load_disputed(REAL_DISPUTED))
        self.assertEqual(r.render({**document, "places": rows, "formerly": r.formerly(r.load_disputed(REAL_DISPUTED))}), r.render(document))
        self.assertEqual(notes, [])


def links(row: dict, count: int, field: str = "sitelinks") -> dict:
    """The row with Wikidata's sitelink count: ?sitelinks in the place queries, ?wikiLinks in the others."""
    return {**row, field: {"type": "literal", "value": str(count)}}


def capital_of(row: dict, *states: str) -> dict:
    """The row as the settlements query returns a capital: ?capitals holds the states it is the capital of."""
    value = "|".join(f"http://www.wikidata.org/entity/{q}" for q in states)
    return {**row, "capitals": {"type": "literal", "value": value}}


LUXEMBOURG = b("Q32", "Luxembourg", "Q32", "Luxembourg")


class CapitalsNamedAsTheirCountry(unittest.TestCase):
    """#418: a capital with its country's name takes Wikidata's own "X City", or else "City of X"."""

    def found(self, aliases: str, capitals: tuple[str, ...] = ("Q32",), mul: str = "") -> list[tuple[str, str, list[str]]]:
        city = b("Q1842", "Luxembourg", "Q32", "Luxembourg", aliases=aliases, population="134000")
        if mul:
            city["mulAliases"] = {"type": "literal", "value": mul}
        if capitals:
            city = capital_of(city, *capitals)
        rows = r.parse_results(payloads(countries=[LUXEMBOURG], settlements=[city]))
        return [(p["id"], p["name"], p["aliases"]) for p in rows if p["kind"] == "place"]

    def test_the_settlements_query_says_which_state_a_place_is_the_capital_of(self) -> None:
        for name in ("settlements", "islands"):
            query = r.build_queries()[name]
            self.assertIn('(GROUP_CONCAT(DISTINCT STR(?capitalIn); separator="|") AS ?capitals)', query)
            self.assertIn("OPTIONAL { ?country p:P36 ?held . ?held ps:P36 ?item", query)
            self.assertIn("BIND(?country AS ?capitalIn) }", query)

    def test_x_city_comes_first_and_the_old_label_stays_an_alias(self) -> None:
        self.assertEqual(
            self.found("City of Luxembourg|Luxembourg City"),
            [("Q1842", "Luxembourg City", ["City of Luxembourg", "Luxembourg"])],
        )

    def test_city_of_x_when_there_is_no_x_city(self) -> None:
        self.assertEqual(self.found("City of Luxembourg"), [("Q1842", "City of Luxembourg", ["Luxembourg"])])

    def test_a_mul_alias_counts(self) -> None:
        self.assertEqual(self.found("", mul="Luxembourg City"), [("Q1842", "Luxembourg City", ["Luxembourg"])])

    def test_with_neither_alias_it_stays_out(self) -> None:
        self.assertEqual(self.found("Lux"), [])

    def test_a_place_that_is_not_that_states_capital_keeps_the_old_rule(self) -> None:
        self.assertEqual(self.found("Luxembourg City", capitals=()), [])
        self.assertEqual(self.found("Luxembourg City", capitals=("Q142",)), [])

    def test_a_capital_with_another_name_is_not_renamed(self) -> None:
        city = capital_of(b("Q597", "Lisbon", "Q45", "Portugal", aliases="Lisbon City", population="545796"), "Q45")
        rows = r.parse_results(payloads(countries=[PORTUGAL], settlements=[city]))
        self.assertIn("Lisbon", [p["name"] for p in rows])


class Links(unittest.TestCase):
    """#467: the sitelink count of each place that shares a name, in a file of its own."""

    def test_the_country_and_region_queries_ask_for_the_count_under_another_name(self) -> None:
        # Another name, so the count never changes which of two same-named items the list keeps.
        for name in ("countries", "regions"):
            query = r.build_queries()[name]
            self.assertIn("(MAX(?sites) AS ?wikiLinks)", query)
            self.assertIn("wikibase:sitelinks ?sites", query)

    def test_a_regions_count_does_not_make_it_beat_the_town_of_its_name(self) -> None:
        region = links(b("Q1", "Braga", "Q45", "Portugal"), 900, "wikiLinks")
        town = links(b("Q2", "Braga", "Q45", "Portugal", population="140000"), 5)
        rows = r.parse_results(payloads(countries=[PORTUGAL], regions=[region], settlements=[town]))
        self.assertEqual([(p["id"], p["links"]) for p in rows if p["name"] == "Braga"], [("Q2", 5)])

    def test_only_listings_that_share_a_name_or_an_alias_have_a_figure(self) -> None:
        def row(qid: str, name: str, country: str, count: int | None = None, aliases: tuple[str, ...] = (), kind: str = "place") -> dict:
            made = {"id": qid, "name": name, "aliases": list(aliases), "country": country, "kind": kind}
            return made if count is None else {**made, "links": count}

        rows = [
            row("Q1492", "Barcelona", "Spain", 246),
            row("Q2", "Barcelona", "Venezuela", 40),
            row("Q3", "Big Town", "Spain", 12, aliases=("Pôrto",)),
            row("Q4", "Porto", "Portugal", 190),
            row("Q5", "Alone", "Spain", 99),
            row("Q6", "Nowhere", "Spain", aliases=("Barcelona",)),  # no figure: left out, never 0
            row("Q7", "Zero", "Spain", 0),
            row("Q8", "Zero", "Peru", 3),
            row("Q1218", "Jerusalem", "Israel", 320),  # one ID under two countries is two listings
            row("Q1218", "Jerusalem", "Palestine", 320),
        ]
        self.assertEqual(r.build_links(rows), {"Q2": 40, "Q3": 12, "Q4": 190, "Q8": 3, "Q1218": 320, "Q1492": 246})

    def test_apostrophes_fold_as_the_app_reads_them(self) -> None:
        rows = [
            {"id": "Q1", "name": "O\u02bcHara", "aliases": [], "country": "A", "links": 4},
            {"id": "Q2", "name": "O'Hara", "aliases": [], "country": "B", "links": 5},
        ]
        self.assertEqual(r.build_links(rows), {"Q1": 4, "Q2": 5})

    def test_main_writes_the_links_file_beside_the_list_with_the_same_date(self) -> None:
        answer = payloads(
            countries=[PORTUGAL, b("Q29", "Spain", "Q29", "Spain")],
            settlements=[
                links(b("Q10", "Santarém", "Q45", "Portugal", population="30000"), 80),
                links(b("Q11", "Santarem", "Q29", "Spain", population="30000"), 7),
            ],
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(r.main(["--output", str(out)], fetch=lambda _: answer), 0)
            made = json.loads((Path(tmp) / "place_links.json").read_text(encoding="utf-8"))
            listed = json.loads(out.read_text(encoding="utf-8"))["source"]
        self.assertEqual(made["links"], {"Q10": 80, "Q11": 7})
        self.assertEqual(made["source"], {"name": "Wikidata", "url": r.SPARQL_URL, "licence": "CC0", "downloaded": listed["downloaded"]})
        self.assertTrue(made["about"])


def kept_row(qid: str, name: str) -> dict:
    return {"wikidata": qid, "name": name, "reason": "x", "source": "y", "read": "2026-12-27", "date": "2026-12-27"}


FERIZAJ = {"id": "Q738901", "name": "Uroševac", "aliases": [], "country": "Kosovo", "kind": "place"}


class KeptNames(unittest.TestCase):
    """Owner, 27 Dec 2026, "Keep Ferizaj": the list keeps a name Wikidata has changed, and still finds the new one."""

    def test_the_kept_name_is_shown_and_wikidatas_name_stays_findable(self) -> None:
        notes: list[str] = []
        found = r.apply_kept_names([FERIZAJ], {"places": [kept_row("Q738901", "Ferizaj")]}, notes)
        self.assertEqual([(p["name"], p["aliases"]) for p in found], [("Ferizaj", ["Uroševac"])])
        self.assertEqual(notes, ["Q738901 keeps the name 'Ferizaj'; Wikidata now gives 'Uroševac'"])
        self.assertEqual(FERIZAJ["name"], "Uroševac")  # the rows given are not changed

    def test_a_list_that_already_has_the_name_is_not_changed(self) -> None:
        listed = {**FERIZAJ, "name": "Ferizaj", "aliases": ["Uroševac"]}
        notes: list[str] = []
        self.assertEqual(r.apply_kept_names([listed], {"places": [kept_row("Q738901", "Ferizaj")]}, notes), [listed])
        self.assertEqual(notes, [])

    def test_a_row_that_matches_no_entry_stops_the_tool_and_adds_nothing(self) -> None:
        with self.assertRaises(SystemExit) as stopped:
            r.apply_kept_names([FERIZAJ], {"places": [kept_row("Q1", "Nowhere")]}, [])
        self.assertIn("Q1", str(stopped.exception))

    def test_a_kept_name_another_entry_of_the_country_has_stops_the_tool(self) -> None:
        other = {**FERIZAJ, "id": "Q2", "name": "Ferizaj"}
        with self.assertRaises(SystemExit):
            r.apply_kept_names([FERIZAJ, other], {"places": [kept_row("Q738901", "Ferizaj")]}, [])

    def test_a_full_refresh_applies_the_table(self) -> None:
        answer = payloads(
            countries=[b("Q1246", "Kosovo", "Q1246", "Kosovo")],
            settlements=[b("Q738901", "Uroševac", "Q1246", "Kosovo", population="42000")],
        )
        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "kept.json"
            table.write_text(json.dumps({"places": [kept_row("Q738901", "Ferizaj")]}), encoding="utf-8")
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                self.assertEqual(r.main(["--output", str(out), "--kept", str(table)], fetch=lambda _: answer), 0)
            self.assertIn(("Ferizaj", ["Uroševac"]), [(p["name"], p["aliases"]) for p in r.load_document(out)["places"]])
            self.assertIn("keeps the name 'Ferizaj'", said.getvalue())

    def test_every_row_of_the_real_table_has_a_reason_a_source_and_dates(self) -> None:
        rows = r.load_kept(REAL_KEPT)["places"]
        self.assertEqual([(row["wikidata"], row["name"]) for row in rows], [("Q738901", "Ferizaj")])
        for row in rows:
            self.assertTrue(row["reason"].strip(), row)
            self.assertEqual(row["source"], "https://en.wikipedia.org/wiki/Ferizaj")
            self.assertRegex(row["read"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertRegex(row["date"], r"^\d{4}-\d{2}-\d{2}$")


class ApplyTables(unittest.TestCase):
    """Owner, 27 Dec 2026, "Approve the rest": the answers reach the approved list without querying it again."""

    FRANCE = b("Q142", "France", "Q142", "France")
    KOSOVO = b("Q1246", "Kosovo", "Q1246", "Kosovo")
    BASSE_TERRE = b("Q1", "Basse-Terre", "Q142", "France", aliases="La Pointe", population="20000")
    UROSEVAC = b("Q738901", "Uroševac", "Q1246", "Kosovo", population="42000")

    @staticmethod
    def linked(row: dict, count: int) -> dict:
        return {**row, "sitelinks": {"type": "literal", "value": str(count)}}

    def tables(self, tmp: str) -> list[str]:
        added, kept = Path(tmp) / "added.json", Path(tmp) / "kept.json"
        added.write_text(json.dumps({"places": [{"wikidata": "Q335322", "name": "Pointe-à-Pitre"}]}), encoding="utf-8")
        kept.write_text(json.dumps({"places": [kept_row("Q738901", "Ferizaj")]}), encoding="utf-8")
        return ["--added", str(added), "--kept", str(kept)]

    def pointe(self) -> dict:
        return self.linked(b("Q335322", "Pointe-à-Pitre", "Q142", "France", aliases="La Pointe", population="14328"), 60)

    def test_only_what_is_missing_is_fetched_and_the_result_is_a_refreshs(self) -> None:
        start = payloads(countries=[self.FRANCE, self.KOSOVO], settlements=[self.BASSE_TERRE, self.UROSEVAC])
        sent: list[str] = []

        def rows(query: str) -> list:
            sent.append(query)
            if "?sites" in query and "?itemLabel" not in query:
                return [{"item": {"value": "http://www.wikidata.org/entity/Q1"}, "sites": {"value": "7"}}]
            return [self.pointe()]

        with tempfile.TemporaryDirectory() as tmp:
            out, full = Path(tmp) / "places.json", Path(tmp) / "full" / "places.json"
            full.parent.mkdir()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(r.main(["--output", str(out)], fetch=lambda _: start), 0)
                before = r.load_document(out)["source"]
                self.assertEqual(r.main(["--output", str(out), "--apply-tables", *self.tables(tmp)], fetch_rows=rows), 0)
                first = out.read_bytes(), out.with_name(r.LINKS_NAME).read_bytes()
                asked = list(sent)
                self.assertEqual(r.main(["--output", str(out), "--apply-tables", *self.tables(tmp)], fetch_rows=rows), 0)
                answer = payloads(
                    countries=[self.FRANCE, self.KOSOVO],
                    settlements=[self.linked(self.BASSE_TERRE, 7), self.UROSEVAC],
                )
                answer["added"] = payload(self.pointe())
                self.assertEqual(r.main(["--output", str(full), *self.tables(tmp)], fetch=lambda _: answer), 0)

            self.assertEqual(asked[0], r.build_added_query(["Q335322"]))
            self.assertEqual(len(asked), 2)
            self.assertIn("VALUES ?item { wd:Q1 }", asked[1])  # the one newly shared listing with no figure
            self.assertEqual(sent, asked)  # a second run asks for nothing
            self.assertEqual((out.read_bytes(), out.with_name(r.LINKS_NAME).read_bytes()), first)
            made, again = r.load_document(out), r.load_document(full)
            self.assertEqual(made["places"], again["places"])
            links, full_links = (json.loads(p.with_name(r.LINKS_NAME).read_text(encoding="utf-8")) for p in (out, full))
            self.assertEqual(links["links"], {"Q1": 7, "Q335322": 60})
            self.assertEqual(links, full_links)
            self.assertEqual(made["source"]["downloaded"], before["downloaded"])
            self.assertEqual(made["source"]["query"], before["query"])
            self.assertEqual(made["source"]["applied"]["fetched_by_id"], ["Q335322"])
            self.assertEqual(made["source"]["applied"]["sitelinks_by_id"], ["Q1"])
            self.assertEqual(made["source"]["applied"]["query"], r.build_added_query(["Q335322"]))

    def test_both_routes_apply_the_alias_rows_after_the_kept_names(self) -> None:
        answer = payloads(countries=[self.KOSOVO], settlements=[self.UROSEVAC])
        with tempfile.TemporaryDirectory() as tmp:
            kept, aliases, added = (Path(tmp) / f"{n}.json" for n in ("kept", "aliases", "added"))
            kept.write_text(json.dumps({"places": [kept_row("Q738901", "Ferizaj")]}), encoding="utf-8")
            added.write_text(json.dumps({"places": []}), encoding="utf-8")
            aliases.write_text(json.dumps({"add": [], "remove": [{"wikidata": "Q738901", "alias": "Uroševac"}]}), encoding="utf-8")
            tables = ["--kept", str(kept), "--aliases", str(aliases), "--added", str(added)]
            out = Path(tmp) / "places.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(r.main(["--output", str(out), *tables], fetch=lambda _: answer), 0)
                full = r.load_document(out)["places"]
                self.assertEqual(r.main(["--output", str(out), "--apply-tables", *tables], fetch_rows=lambda _: []), 0)
            self.assertEqual([p["aliases"] for p in full if p["id"] == "Q738901"], [[]])
            self.assertEqual(full, r.load_document(out)["places"])

    def test_a_shared_name_with_no_figure_from_wikidata_stops_the_tool(self) -> None:
        start = payloads(countries=[self.FRANCE, self.KOSOVO], settlements=[self.BASSE_TERRE, self.UROSEVAC])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            with contextlib.redirect_stdout(io.StringIO()):
                r.main(["--output", str(out)], fetch=lambda _: start)
            before = out.read_bytes()
            with self.assertRaisesRegex(SystemExit, "Q1"), contextlib.redirect_stdout(io.StringIO()):
                r.main(
                    ["--output", str(out), "--apply-tables", *self.tables(tmp)],
                    fetch_rows=lambda query: [self.pointe()] if "?itemLabel" in query else [],
                )
            self.assertEqual(out.read_bytes(), before)

    def test_an_added_item_wikidata_does_not_return_stops_the_tool(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            answer = payloads(countries=[self.FRANCE, self.KOSOVO], settlements=[self.UROSEVAC])
            with contextlib.redirect_stdout(io.StringIO()):
                r.main(["--output", str(out)], fetch=lambda _: answer)
            before = out.read_bytes()
            with self.assertRaises(SystemExit) as stopped:
                r.main(["--output", str(out), "--apply-tables", *self.tables(tmp)], fetch_rows=lambda _: [])
            self.assertIn("Q335322", str(stopped.exception))
            self.assertEqual(out.read_bytes(), before)


class AddedById(unittest.TestCase):
    """#491: Rarotonga and Aitutaki are under the population floor, so they join by ID, with a reason."""

    COOKS = b("Q26988", "Cook Islands", "Q26988", "Cook Islands")

    def run_main(self, answer: dict, *ids: str) -> tuple[dict, dict]:
        asked: dict = {}

        def fake(queries: dict) -> dict:
            asked.update(queries)
            return answer

        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "added.json"
            rows = [{"wikidata": q, "name": "Rarotonga", "reason": "x", "source": "y", "read": "2026-12-26"} for q in ids]
            table.write_text(json.dumps({"places": rows}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(r.main(["--output", str(out), "--added", str(table)], fetch=fake), 0)
            return asked, r.load_document(out)

    def test_the_query_asks_for_these_items_only_with_no_population_floor(self) -> None:
        query = r.build_added_query(["Q471793", "Q223379"])
        self.assertIn("VALUES ?item { wd:Q471793 wd:Q223379 }", query)
        self.assertNotIn("FILTER(?pop", query)
        self.assertIn("?article schema:about ?item", query)
        with self.assertRaises(ValueError):
            r.build_added_query(["Rarotonga"])

    def test_an_added_item_is_listed_as_a_place_and_the_query_is_recorded(self) -> None:
        answer = {**payloads(countries=[self.COOKS]), "added": payload(b("Q471793", "Rarotonga", "Q26988", "Cook Islands"))}
        asked, document = self.run_main(answer, "Q471793")
        self.assertIn("wd:Q471793", asked["added"])
        self.assertIn(("Q471793", "place"), [(p["id"], p["kind"]) for p in document["places"]])
        self.assertIn("# added", document["source"]["query"])

    def test_an_added_item_wikidata_does_not_return_stops_the_tool(self) -> None:
        with self.assertRaises(SystemExit) as stopped:
            self.run_main(payloads(countries=[self.COOKS]), "Q471793")
        self.assertIn("Q471793", str(stopped.exception))

    def test_every_row_of_the_real_table_has_a_reason_a_source_and_a_date(self) -> None:
        rows = r.load_added(REAL_ADDED)["places"]
        self.assertEqual([row["wikidata"] for row in rows], ["Q471793", "Q223379", "Q335322"])
        for row in rows:
            self.assertTrue(row["reason"].strip(), row)
            self.assertEqual(row["source"], f"https://www.wikidata.org/wiki/{row['wikidata']}")
            self.assertRegex(row["read"], r"^\d{4}-\d{2}-\d{2}$")


class RecordedRows(unittest.TestCase):
    def test_the_washington_codes_and_the_video_game_name_are_recorded(self) -> None:
        table = r.load_extra_aliases(REAL_ALIASES)
        self.assertLessEqual({("Q61", "DC"), ("Q61", "D.C.")}, {(row["wikidata"], row["alias"]) for row in table["add"]})
        self.assertIn(("Q8652", "Vice City"), {(row["wikidata"], row["alias"]) for row in table["remove"]})


class AdviceCountries(unittest.TestCase):
    def test_every_query_counts_the_cook_islands_niue_and_tokelau_as_countries(self) -> None:
        for query in [*r.build_queries().values(), *r.build_territory_queries().values()]:
            for qid in ("wd:Q26988", "wd:Q34020", "wd:Q36823"):
                self.assertIn(qid, query)

    def test_they_bring_no_other_town(self) -> None:
        # They are not territories, so the floor of 15,000 applies to their towns: none reaches it.
        for qid in ("Q26988", "Q34020", "Q36823"):
            self.assertNotIn(qid, r.NOT_UK)



def mul(row: dict, aliases: str) -> dict:
    return {**row, "mulAliases": {"type": "literal", "value": aliases}}


class CountryNames(unittest.TestCase):
    """A row takes its country by the country's ID, and a listed country keeps its name. On 26 Dec 2026
    Wikidata was changing Ireland's (Q27) English label: one query answered "Ireland" and another
    "Republic of Ireland", with the English alias "Ireland" gone to "mul"."""

    @staticmethod
    def answers(countries_label: str, regions_label: str) -> dict:
        return payloads(
            countries=[mul(b("Q27", countries_label, "Q27", countries_label, aliases="Irish Republic|Southern Ireland"), "Ireland")],
            regions=[b("Q93195", "Ulster", "Q27", regions_label)],
            settlements=[b("Q36647", "Cork", "Q27", "Ireland", population="222000")],
        )

    def rows(self, answer: dict, known: dict[str, str] | None = None) -> tuple[set[tuple[str, str]], list[str]]:
        notes: list[str] = []
        found = r.parse_results(answer, known=known, notes=notes)
        return {(p["id"], p["country"]) for p in found}, notes

    ALL = {("Q27", "Ireland"), ("Q93195", "Ireland"), ("Q36647", "Ireland")}

    def test_two_labels_for_one_country_give_one_country(self) -> None:
        for countries_label, regions_label in (("Republic of Ireland", "Ireland"), ("Ireland", "Republic of Ireland"), ("Republic of Ireland", "Republic of Ireland")):
            for known in (None, {"Q27": "Ireland"}):
                with self.subTest(countries=countries_label, regions=regions_label, known=known):
                    self.assertEqual(self.rows(self.answers(countries_label, regions_label), known)[0], self.ALL)

    def test_a_listed_country_keeps_its_name_and_the_new_label_is_an_alias_and_reported(self) -> None:
        notes: list[str] = []
        answer = payloads(
            countries=[b("Q869", "Siam", "Q869", "Siam")],
            settlements=[b("Q1861", "Bangkok", "Q869", "Siam", population="5000000")],
        )
        found = r.parse_results(answer, known={"Q869": "Thailand"}, notes=notes)
        self.assertEqual({(p["id"], p["name"], p["country"]) for p in found}, {("Q869", "Thailand", "Thailand"), ("Q1861", "Bangkok", "Thailand")})
        self.assertEqual([p["aliases"] for p in found if p["kind"] == "country"], [["Siam"]])
        self.assertEqual(notes, ["Q869 keeps the country name 'Thailand'; Wikidata now gives 'Siam'"])

    def test_a_country_with_an_unchanged_name_is_not_reported(self) -> None:
        self.assertEqual(self.rows(self.answers("Ireland", "Ireland"), {"Q27": "Ireland"})[1], [])

    def test_a_new_country_still_takes_its_short_name(self) -> None:
        netherlands = b("Q29999", "Kingdom of the Netherlands", "Q29999", "Kingdom of the Netherlands", aliases="Netherlands")
        town = b("Q727", "Amsterdam", "Q29999", "Kingdom of the Netherlands", population="900000")
        for answer in (payloads(countries=[netherlands], settlements=[town]),):
            found, notes = self.rows(answer, {"Q45": "Portugal"})
            self.assertEqual(found, {("Q29999", "Netherlands"), ("Q727", "Netherlands")})
            self.assertEqual(notes, [])

    def test_a_disputed_place_still_takes_the_table_country(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out, table = Path(tmp) / "places.json", Path(tmp) / "disputed-places.json"
            table.write_text(json.dumps({"read": "2026-12-24", "countries": [], "places": [entry("Q128499", "Ukraine")]}), encoding="utf-8")
            before = [
                {"id": q, "name": n, "aliases": [], "country": n, "kind": "country"}
                for q, n in (("Q212", "Ukraine"), ("Q159", "Russia"))
            ]
            out.write_text(r.render({"source": {}, "places": before}), encoding="utf-8")
            answer = payloads(
                countries=[b("Q212", "Ukraina", "Q212", "Ukraina"), b("Q159", "Russia", "Q159", "Russia")],
                settlements=[b("Q128499", "Yalta", "Q159", "Russia", population="76000")],
            )
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                code = r.main(["--output", str(out), "--compare-with", str(out), "--disputed", str(table), "--accept-drop"], fetch=lambda _: answer)
            self.assertEqual(code, 0)
            self.assertIn(("Q128499", "Ukraine"), [(p["id"], p["country"]) for p in r.load_document(out)["places"]])
            self.assertIn("Needs the owner", said.getvalue())
            self.assertIn("Q212 keeps the country name 'Ukraine'; Wikidata now gives 'Ukraina'", said.getvalue())

    def test_a_country_with_no_label_keeps_its_known_name_and_its_entry(self) -> None:
        for label in ("", "Q869"):
            with self.subTest(label=label):
                answer = payloads(
                    countries=[b("Q869", label, "Q869", label)],
                    settlements=[b("Q1861", "Bangkok", "Q869", label, population="5000000")],
                )
                found = r.parse_results(answer, known={"Q869": "Thailand"})
                self.assertEqual(
                    {(p["id"], p["name"], p["country"], p["kind"]) for p in found},
                    {("Q869", "Thailand", "Thailand", "country"), ("Q1861", "Bangkok", "Thailand", "place")},
                )
                self.assertEqual([p["aliases"] for p in found if p["kind"] == "country"], [[]])

    def test_two_countries_with_one_name_stop_the_tool(self) -> None:
        answer = payloads(countries=[b("Q869", "Thailand", "Q869", "Thailand"), b("Q1", "Siam", "Q1", "Siam")])
        for known in ({"Q1": "Thailand"}, {"Q869": "Siam"}):
            with self.subTest(known=known), self.assertRaises(SystemExit) as stopped:
                r.parse_results(answer, known=known)
            for said in ("Q869", "Q1"):
                self.assertIn(said, str(stopped.exception))

    def test_towns_of_a_country_with_no_country_entry_stop_the_tool(self) -> None:
        answer = payloads(
            countries=[PORTUGAL],
            settlements=[b("Q1861", "Bangkok", "Q869", "Thailand", population="5000000")],
        )
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stdout(io.StringIO()):
                r.main(["--output", str(out)], fetch=lambda _: answer)
            self.assertIn("Thailand", str(stopped.exception))
            self.assertFalse(out.exists())

    def test_the_first_run_with_no_earlier_list_works(self) -> None:
        answer = self.answers("Republic of Ireland", "Ireland")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "places.json"
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                code = r.main(["--output", str(out), "--compare-with", str(Path(tmp) / "none.json")], fetch=lambda _: answer)
            self.assertEqual(code, 0)
            self.assertEqual(sorted(json.loads(out.read_text(encoding="utf-8"))["places"]), ["Ireland"])


if __name__ == "__main__":
    unittest.main()
