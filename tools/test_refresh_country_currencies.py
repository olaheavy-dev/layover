"""Tests for tools/refresh_country_currencies.py: the pure rules, on a recorded Wikidata answer, no network.

The recording is backend/tests/recorded/wikidata/country-currencies.json (captured 13 Dec 2026 from
https://query-next.wikidata.org/sparql for Q45, Q145, Q804, Q224, Q142, Q29999, Q213, Q37, Q36, Q756617, Q865 and Q43).
Wikidata data is CC0 (https://www.wikidata.org/wiki/Wikidata:Licensing, read 9 Dec 2026).

Run with: make check-design (it runs every tools/test_*.py). The live query is a `live` test in
backend/tests, never here.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import refresh_country_currencies as r  # noqa: E402

RECORDING = Path(__file__).resolve().parent.parent / "backend" / "tests" / "recorded" / "wikidata" / "country-currencies.json"
TODAY = date(2026, 12, 9)
# The same twelve countries as RECORDED_COUNTRIES in backend/tests/sources/test_currency.py, whose
# live test writes the recording: add a country to both, then refresh the recording.
NAMES = {
    "Q45": "Portugal",
    "Q145": "United Kingdom",
    "Q804": "Panama",
    "Q224": "Croatia",
    "Q142": "France",
    "Q29999": "Netherlands",
    "Q213": "Czech Republic",
    "Q37": "Lithuania",
    "Q36": "Poland",
    "Q756617": "Denmark",
    "Q865": "Taiwan",
    "Q43": "Turkey",
}


def recorded_rows() -> list[dict]:
    return r.parse_results(json.loads(RECORDING.read_text(encoding="utf-8"))["response"])


def codes(entries: list[dict], qid: str) -> list[str]:
    return [c["code"] for e in entries if e["wikidata"] == qid for c in e["currencies"]]


class Parsing(unittest.TestCase):
    def test_parse_reads_country_code_name_end_and_rank(self) -> None:
        rows = recorded_rows()
        escudo = next(x for x in rows if x["code"] == "PTE")
        # The recording holds the escudo for Portugal (Q45), ended 28 Feb 2002 (Wikidata Q468474 P498 PTE).
        self.assertEqual((escudo["country"], escudo["currency"], escudo["end"]), ("Q45", "Q468474", "2002-02-28"))
        euro = next(x for x in rows if x["country"] == "Q45" and x["code"] == "EUR")
        self.assertEqual((euro["name"], euro["end"], euro["rank"]), ("euro", None, "PreferredRank"))


    def test_parse_reads_the_code_statement_and_the_capital_links(self) -> None:
        rows = recorded_rows()
        # Wikidata Q123213 P498: PLZ ended 1997-01-01; PLN has no end time (read 13 Dec 2026).
        plz = next(x for x in rows if x["code"] == "PLZ")
        pln = next(x for x in rows if x["code"] == "PLN")
        self.assertEqual((plz["code_end"], pln["code_end"], pln["code_rank"]), ("1997-01-01", None, "NormalRank"))
        # Wikidata Q29999 P36 Q727; Q2118709 P460 Q55; Q55 P36 Q727 (read 13 Dec 2026).
        euro = next(x for x in rows if x["country"] == "Q29999" and x["code"] == "EUR")
        self.assertEqual((euro["capital"], euro["part"], euro["same"], euro["same_capital"]),
                         ("Q727", "Q2118709", "Q55", "Q727"))


class CurrentCurrencies(unittest.TestCase):
    def test_drops_ended_currencies(self) -> None:
        """Croatia: HRK ended 31 Dec 2022 and HRD ended 30 May 1994, so only the euro is current."""
        entries = r.current_currencies(recorded_rows(), NAMES, TODAY)
        self.assertEqual(codes(entries, "Q224"), ["EUR"])
        self.assertEqual(codes(entries, "Q45"), ["EUR"])

    def test_keeps_two_current_currencies(self) -> None:
        """Panama keeps the balboa and the US dollar (neither has an end time in the recording)."""
        entries = r.current_currencies(recorded_rows(), NAMES, TODAY)
        self.assertEqual(codes(entries, "Q804"), ["PAB", "USD"])

    def test_an_end_date_in_the_future_is_still_current(self) -> None:
        row = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": "2030-01-01", "rank": "NormalRank"}
        self.assertTrue(r.is_current(row, TODAY))
        self.assertFalse(r.is_current({**row, "end": "2026-12-09"}, TODAY))

    def test_drops_deprecated_statements(self) -> None:
        row = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": None, "rank": "DeprecatedRank"}
        self.assertFalse(r.is_current(row, TODAY))

    def test_a_country_with_no_row_is_kept_with_no_currencies(self) -> None:
        entries = r.current_currencies([], {"Q9": "Nowhere"}, TODAY)
        self.assertEqual(entries, [{"wikidata": "Q9", "name": "Nowhere", "currencies": []}])


class Qualifiers(unittest.TestCase):
    """Wikidata's own rank, "applies to part" and code rules. Working is from the recorded answer."""

    def entries(self) -> list[dict]:
        return r.current_currencies(recorded_rows(), NAMES, TODAY)

    def test_one_preferred_statement_wins(self) -> None:
        """Lithuania (Q37): EUR is preferred rank; LTT (no end time) is normal rank, so EUR alone.

        Working: recorded rows for Q37: LTT normal, no end; LTL normal, ended 2014-12-31; EUR preferred.
        LTL is ended, leaving LTT (normal) and EUR (preferred); exactly one preferred, so EUR.
        """
        self.assertEqual(codes(self.entries(), "Q37"), ["EUR"])

    def test_an_ended_code_is_dropped(self) -> None:
        """Poland (Q36): the zloty's old code PLZ ended in 1997, so PLN alone is current (rule 6).

        Working: recorded rows for Q36 (read 13 Dec 2026): one currency item, the zloty (Q123213), with
        two ISO 4217 code statements (P498): PLZ with an end time (P582) of 1997-01-01, and PLN with no
        end time. 1997-01-01 is before today (2026-12-09), so PLZ goes; PLN stays.
        Source: https://www.wikidata.org/wiki/Q123213, property P498, read 13 Dec 2026.
        This replaces `test_two_preferred_statements_stay_unresolved`, which pinned the old,
        wrong answer ["PLN", "PLZ"] that rule 6 corrects.
        """
        self.assertEqual(codes(self.entries(), "Q36"), ["PLN"])

    def test_a_preferred_code_outranks_a_normal_one_on_the_same_currency(self) -> None:
        """Turkey (Q43): the lira has TRL (normal) and TRY (preferred), so TRY alone (rule 6, best rank).

        Working: recorded rows for Q43 (read 13 Dec 2026): the Turkish lira (Q172872) has two code
        statements (P498) with no end time: TRL (normal rank) and TRY (preferred rank). Wikidata's
        best-rank rule keeps the preferred one, as the earlier query did through the truthy property.
        The old lira's own item (Q14961002) ends 2008-12-31, and its code TRY is deprecated, so it is
        dropped. One code is left, TRY. First found in the #249 data refresh (a change the new query made, not Wikidata drift): without this
        rule Turkey gained TRL.
        Source: https://www.wikidata.org/wiki/Q172872, property P498, read 13 Dec 2026.
        """
        self.assertEqual(codes(self.entries(), "Q43"), ["TRY"])

    def test_a_deprecated_code_is_dropped(self) -> None:
        """A code statement of deprecated rank is not used, even with no end time (rule 6).

        Working: a hand-made row for country Q1 with code "XXX" whose P498 statement has
        DeprecatedRank and no end time: not current. The same row with NormalRank is current.
        Source: Wikidata ranks, https://www.wikidata.org/wiki/Help:Ranking, read 13 Dec 2026.
        """
        row = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": None, "rank": "NormalRank",
               "code_rank": "DeprecatedRank", "code_end": None}
        self.assertFalse(r.is_current(row, TODAY))
        self.assertTrue(r.is_current({**row, "code_rank": "NormalRank"}, TODAY))

    def test_a_code_that_ends_in_the_future_is_still_current(self) -> None:
        """Working: a code with an end time of 2030-01-01 is still current on 2026-12-09, as for currencies."""
        row = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": None, "rank": "NormalRank",
               "code_rank": "NormalRank", "code_end": "2030-01-01"}
        self.assertTrue(r.is_current(row, TODAY))

    def test_drops_statements_that_apply_to_a_part(self) -> None:
        """France (Q142): XPF carries "applies to part" (P518: Q35555, Q33788, Q30971), so it goes.

        Working: recorded rows for Q142: FRF ended 1999-01-01; XPF three rows with P518; EUR with none.
        Left after dropping parts and ended: EUR.
        """
        self.assertEqual(codes(self.entries(), "Q142"), ["EUR"])

    def test_a_country_whose_only_current_statements_name_parts_has_none(self) -> None:
        """A country with two part codes and no capital link has none (shaped like Saint Helena).

        Changed from the Netherlands (#249): rule 8 now gives the Netherlands EUR, so this test uses a
        hand-made country instead; the Netherlands' answer is in the rule 8 test below.

        Working: hand-made rows for Q7, each with a part (P518) and no "same as" link: GBP for Q8 and
        SHP for Q9, both current. Two different codes, so rule 7 gives none; no capital link, so rule 8
        gives none: [].
        """
        rows = [
            {"country": "Q7", "currency": "Q10", "code": "GBP", "name": "pound", "end": None, "rank": "NormalRank",
             "part": "Q8"},
            {"country": "Q7", "currency": "Q11", "code": "SHP", "name": "St Helena pound", "end": None,
             "rank": "NormalRank", "part": "Q9"},
        ]
        entries = r.current_currencies(rows, {"Q7": "Somewhere"}, TODAY)
        self.assertEqual(codes(entries, "Q7"), [])

    def test_a_jurisdiction_that_is_the_country_itself_is_kept(self) -> None:
        base = {"country": "Q1", "currency": "Q2", "code": "XXX", "name": "x", "end": None,
                "rank": "NormalRank", "part": None}
        self.assertTrue(r.is_current({**base, "jurisdiction": "Q1"}, TODAY))
        self.assertFalse(r.is_current({**base, "jurisdiction": "Q9"}, TODAY))

    def test_drops_codes_that_are_not_three_letters(self) -> None:
        """Czech Republic (Q213): code "203" (numeric) is dropped, leaving CZK (both preferred rank).

        Working: recorded rows for Q213 (read 13 Dec 2026): CSK ended 1993-02-07, so it is not
        current; "203" and CZK are current. "203" does not match ^[A-Z]{3}$, so CZK alone. The
        "200" row (Czechoslovak koruna, ended 1993-02-07) has left Wikidata's answer since the 9 Dec
        2026 recording; "203" is the numeric code this test still needs.
        """
        self.assertEqual(codes(self.entries(), "Q213"), ["CZK"])


class PartRules(unittest.TestCase):
    """Rules 7 and 8 (#249). Working is from the recorded answer, read 13 Dec 2026."""

    def entries(self) -> list[dict]:
        return r.current_currencies(recorded_rows(), NAMES, TODAY)

    def test_one_currency_in_every_part_is_kept(self) -> None:
        """Denmark (Q756617): DKK in both of its parts, so DKK (rule 7).

        Working: recorded rows for Q756617: no whole-country statement. Two current statements with an
        ISO 4217 code, both the Danish krone (Q25417, P498 DKK), with P518 Denmark (Q35) and Greenland
        (Q223). Wikidata's third current statement, the Faroese krona (Q191068, P518 Faroe Islands Q4628),
        has no P498 code, so the query does not return it. Every coded part statement names the same
        single code, DKK, so DKK.
        Source: https://www.wikidata.org/wiki/Q756617, property P38, and
        https://www.wikidata.org/wiki/Q191068 (no P498), read 13 Dec 2026.
        """
        self.assertEqual(codes(self.entries(), "Q756617"), ["DKK"])

    def test_a_single_part_statement_is_kept(self) -> None:
        """Taiwan (Q865): one current statement, TWD for the Taiwan Area, so TWD (rule 7).

        Working: recorded rows for Q865: one statement, the New Taiwan dollar (Q208526, P498 TWD), with
        P518 Taiwan Area (Q245107). One code in every part, so TWD.
        Source: https://www.wikidata.org/wiki/Q865, property P38, read 13 Dec 2026.
        """
        self.assertEqual(codes(self.entries(), "Q865"), ["TWD"])

    def test_rule_7_never_overrides_a_whole_country_statement(self) -> None:
        """Working: a country with a whole-country EUR and a part-only XPF keeps EUR (rule 7 is not run)."""
        rows = [
            {"country": "Q1", "currency": "Q2", "code": "EUR", "name": "euro", "end": None, "rank": "NormalRank"},
            {"country": "Q1", "currency": "Q3", "code": "XPF", "name": "franc", "end": None, "rank": "NormalRank",
             "part": "Q4"},
        ]
        self.assertEqual(codes(r.current_currencies(rows, {"Q1": "France-like"}, TODAY), "Q1"), ["EUR"])

    def test_the_capital_link_picks_the_part_with_the_same_capital(self) -> None:
        """The Netherlands (Q29999): EUR, because European Netherlands is the same as the country Netherlands (rule 8).

        Working: recorded rows for Q29999: current statements AWG, EUR, USD, XCG, each with a part, so rules
        1 to 7 give none (four codes). The country's capital (P36) is Amsterdam (Q727). Of the parts, only
        the European Netherlands (Q2118709) has a "said to be the same as" (P460) item, Q55 (the
        Netherlands, the constituent country), and Q55's capital (P36) is also Amsterdam (Q727). Exactly one
        part qualifies, and its statement is EUR, so EUR.
        Source: https://www.wikidata.org/wiki/Q2118709 (P460 Q55), https://www.wikidata.org/wiki/Q55 (P36
        Q727) and https://www.wikidata.org/wiki/Q29999 (P36 Q727), read 13 Dec 2026.
        """
        self.assertEqual(codes(self.entries(), "Q29999"), ["EUR"])

    def test_rule_8_changes_exactly_these_countries(self) -> None:
        """Rule 8 fills only the Netherlands from the recording: any other country is a loud failure.

        Working: of the twelve recorded countries, only Q29999 is left with no answer after rule 7 and has
        a part whose P460 item shares its capital (see the test above). Taiwan's part (Q245107) is also
        "same as" Q865 with Taipei (Q1867) as both capitals, but rule 7 has already given TWD, so rule 8 does
        not run for it. The refresh tool also records the real run's list in the data file
        (`source.capital_link`), which backend/tests/sources/test_currency.py checks the same way.
        Source: the recording (captured 13 Dec 2026); https://www.wikidata.org/wiki/Q245107 (P460 Q865) and
        https://www.wikidata.org/wiki/Q865 (P36 Q1867), read 13 Dec 2026.
        """
        _, by_capital_link = r.resolve(recorded_rows(), NAMES, TODAY)
        self.assertEqual(by_capital_link, ["Q29999"])

    def test_two_capital_links_give_none(self) -> None:
        """Two parts with the same capital as the country make rule 8 ambiguous, so none.

        Working: a hand-made country Q7 with capital Q70 and two part statements: EUR for part Q8 and GBP
        for part Q9, each part "same as" an item (Q80, Q90) whose capital is Q70. Two parts qualify, so none.
        """
        base = {"country": "Q7", "end": None, "rank": "NormalRank", "capital": "Q70"}
        rows = [
            {**base, "currency": "Q10", "code": "EUR", "name": "euro", "part": "Q8", "same": "Q80",
             "same_capital": "Q70"},
            {**base, "currency": "Q11", "code": "GBP", "name": "pound", "part": "Q9", "same": "Q90",
             "same_capital": "Q70"},
        ]
        entries, by_capital_link = r.resolve(rows, {"Q7": "Somewhere"}, TODAY)
        self.assertEqual(codes(entries, "Q7"), [])
        self.assertEqual(by_capital_link, [])

    def test_a_part_with_a_different_capital_is_not_a_capital_link(self) -> None:
        """Working: hand-made country Q7 (capital Q70), parts Q8 (same as Q80, capital Q71) and Q9, no link: none."""
        base = {"country": "Q7", "end": None, "rank": "NormalRank", "capital": "Q70"}
        rows = [
            {**base, "currency": "Q10", "code": "EUR", "name": "euro", "part": "Q8", "same": "Q80",
             "same_capital": "Q71"},
            {**base, "currency": "Q11", "code": "GBP", "name": "pound", "part": "Q9"},
        ]
        self.assertEqual(r.resolve(rows, {"Q7": "Somewhere"}, TODAY)[1], [])


class Countries(unittest.TestCase):
    def test_takes_country_entries_only(self) -> None:
        """Working: a place list with Portugal (Q45) and the UK (Q145) as country entries gives those two,
        and the city entry (Lisbon, Q597) is left out, so 2 countries. A list with only Portugal gives 1
        country, and Q145 is not among them: the tool adds none by hand.
        Source: places.json entries are [wikidata id, name, kind, ...] (tools/refresh_places.py); Q145 read 14 Dec 2026.
        """
        with_uk = {
            "places": {
                "Portugal": [["Q45", "Portugal", "country"], ["Q597", "Lisbon", "place"]],
                "United Kingdom": [["Q145", "United Kingdom", "country"]],
            }
        }
        self.assertEqual(r.countries(with_uk), {"Q45": "Portugal", "Q145": "United Kingdom"})
        without_uk = {"places": {"Portugal": [["Q45", "Portugal", "country"], ["Q597", "Lisbon", "place"]]}}
        self.assertEqual(r.countries(without_uk), {"Q45": "Portugal"})


class Writing(unittest.TestCase):
    def run_main(self, rows: list[dict], places: dict) -> tuple[int, Path, str]:
        directory = Path(tempfile.mkdtemp())
        (directory / "places.json").write_text(json.dumps(places), encoding="utf-8")
        output = directory / "out.json"
        errors = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
            status = r.main(
                ["--output", str(output), "--places", str(directory / "places.json")],
                fetch=lambda query: rows,
                today=TODAY,
            )
        return status, output, errors.getvalue()

    def test_writes_source_and_date(self) -> None:
        places = {
            "places": {
                "Portugal": [["Q45", "Portugal", "country"]],
                "United Kingdom": [["Q145", "United Kingdom", "country"]],
            }
        }
        status, output, errors = self.run_main(recorded_rows(), places)
        self.assertEqual(status, 0)
        document = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(document["source"]["name"], "Wikidata")
        self.assertEqual(document["source"]["downloaded"], "2026-12-09")
        self.assertEqual(document["source"]["licence"], "CC0")
        self.assertIn("P38", document["source"]["query"])
        self.assertEqual(codes(document["countries"], "Q45"), ["EUR"])
        self.assertEqual(codes(document["countries"], "Q145"), ["GBP"])

    def test_refuses_a_place_list_with_no_united_kingdom(self) -> None:
        """Working: GBP is the traveller's home currency, so a list with Portugal (Q45) but no Q145 country
        entry is broken: the tool exits with status 1 and writes no file, even though the recorded rows hold GBP.
        Source: plan H2 (14 Dec 2026), answers table.
        """
        places = {"places": {"Portugal": [["Q45", "Portugal", "country"]]}}
        status, output, errors = self.run_main(recorded_rows(), places)
        self.assertEqual(status, 1)
        self.assertFalse(output.exists())
        self.assertIn("United Kingdom (Q145)", errors)
        self.assertIn("nothing was written", errors)

    def test_refuses_when_most_countries_have_no_currency(self) -> None:
        """Working: 2 countries (Portugal Q45, the UK Q145); the recorded rows are empty, so 0 of 2 have a
        currency; 0 < 0.8 x 2 = 1.6, so the run is refused and no file is written.
        Source: MIN_SHARE_WITH_CURRENCY = 0.8 in tools/refresh_country_currencies.py.
        """
        places = {
            "places": {
                "Portugal": [["Q45", "Portugal", "country"]],
                "United Kingdom": [["Q145", "United Kingdom", "country"]],
            }
        }
        status, output, errors = self.run_main([], places)
        self.assertEqual(status, 1)
        self.assertFalse(output.exists())
        self.assertIn("Only 0 of 2 countries", errors)


if __name__ == "__main__":
    unittest.main()
