"""Tests for tools/refresh_places.py: the pure rules, on small fixed payloads, no network.

Run with: make check-design (it runs every tools/test_*.py).
"""

from __future__ import annotations

import contextlib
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
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import refresh_places as r  # noqa: E402


def b(item: str, label: str, country: str, country_label: str, aliases: str = "", population: str | None = None) -> dict:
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

    def test_uk_places_are_dropped(self) -> None:
        found = r.parse_results(
            payloads(
                countries=[PORTUGAL, b("Q145", "United Kingdom", "Q145", "United Kingdom")],
                regions=[b("Q21", "England", "Q145", "United Kingdom")],
                settlements=[b("Q84", "London", "Q145", "United Kingdom", population="8799800")],
            )
        )
        self.assertEqual([p["name"] for p in found], ["Portugal"])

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


    def test_every_query_declares_the_prefixes_it_uses(self) -> None:
        # QLever (query-next.wikidata.org) does not add PREFIX lines the way the old service did.
        for name, text in r.build_queries().items():
            declared = set(re.findall(r"^PREFIX (\w+):", text, flags=re.MULTILINE))
            used = set(re.findall(r"(?<![\w?])(wd|wdt|rdfs|skos):", text))
            self.assertTrue(used, name)
            self.assertLessEqual(used, declared, f"{name} uses a prefix it does not declare")

    def test_the_endpoint_is_wikidatas_qlever_service(self) -> None:
        self.assertEqual(r.SPARQL_URL, "https://query-next.wikidata.org/sparql")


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
            self.assertEqual(doc["places"][0]["name"], "Portugal")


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
            rows = r._run_for_countries("?item wdt:P17 ?country .", ["Q1", "Q2", "Q3"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(asked[0], ["Q1", "Q2", "Q3"])
        self.assertIn(["Q1"], asked)
        self.assertIn(["Q3"], asked)

    def test_a_single_country_that_keeps_timing_out_fails_the_run_and_writes_nothing(self) -> None:
        def fake(query: str) -> dict:
            if "VALUES" in query:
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
            if "VALUES" not in query:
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


if __name__ == "__main__":
    unittest.main()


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
    def test_every_retry_asks_the_proxy_for_port_443(self) -> None:
        """urllib changes a Request when it first goes through a proxy; reusing it made retries CONNECT to port 80."""
        proxy = _FakeProxy([200, 403, 403, 403, 403, 403])
        thread = threading.Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        env = {"https_proxy": f"http://127.0.0.1:{proxy.server_address[1]}", "HTTPS_PROXY": f"http://127.0.0.1:{proxy.server_address[1]}",
               "http_proxy": f"http://127.0.0.1:{proxy.server_address[1]}", "HTTP_PROXY": f"http://127.0.0.1:{proxy.server_address[1]}",
               "no_proxy": "", "NO_PROXY": ""}  # the sandbox lists 127.0.0.1 in no_proxy, which would skip the fake proxy
        try:
            with mock.patch.dict("os.environ", env), mock.patch.object(r.time, "sleep"):
                with self.assertRaises(urllib.error.URLError):
                    r._fetch_one("SELECT * WHERE {}")
        finally:
            proxy.shutdown()
            proxy.server_close()
        self.assertGreaterEqual(len(proxy.connects), 2)
        for line in proxy.connects:
            self.assertRegex(line, r"^CONNECT [\w.-]+:443 ", line)
