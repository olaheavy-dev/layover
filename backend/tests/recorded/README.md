# Recorded responses

The merge check (`make check`, CI) never calls a real outside service. It reads the recordings in
this folder instead. A test that does call a real service (Travelpayouts, Duffel, Open-Meteo,
exchange rates, FCDO, Tavily, Overpass, the Food Standards Agency) is marked `live` and is left out of the merge check.

The `sample/example.json` file is only a sample. It shows the format and is not real provider data.

## Format

One JSON file per exchange, at `tests/recorded/<provider>/<name>.json`:

| Field | Meaning |
| --- | --- |
| `provider` | The provider's name, the same as its folder |
| `captured_at` | The date the response was captured (`YYYY-MM-DD`) |
| `source` | The URL of the provider's API or documentation |
| `request` | What was asked (method, path, parameters) |
| `response` | What came back |

Load one with `load_recording(provider, name)` from `tests/recorded_check.py`. It fails if the
date or source is missing.

## Rules

- A recording never holds a key, a token or personal data. `test_no_secrets_in_recordings` fails
  on:
  - a key (or the first item of a `[name, value]` pair, such as a header) whose name ends with
    `token`, `api_key`, `apikey`, `client_key`, `private_key`, `secret`, `client_secret`,
    `password`, `passwd`, `pwd`, `credential`, `credentials`, `authorization`, `cookie`,
    `session_id` or `signature`, alone or after `-` or `_`, in any case and at any depth, or a key
    named only `key` (`tokens_used`, `session_count` and `signature_dish` are fine);
  - a key or value that contains `duffel_test_`, `duffel_live_` or a Tavily key (`tvly-`), an email address, a JWT (starts
    `eyJ`), or a query parameter named `token`, `api_key`, `access_token`, `key` or `signature` in
    a URL; or a value that is only `Bearer` or `Basic` followed by a credential (prose such as
    "Basic information about baggage" is fine) (#83).

  Remove or replace the value before committing. The provider name in the file must match its
  folder, and a file with a field that is not in the format table is rejected.
- Refresh a recording by running the `live` test that wrote it. The run rewrites the file and its
  `captured_at`. Do this when the provider's API version changes or a `live` run shows its response
  has changed, in a pull request of its own.
- The Overpass recordings (`overpass/`) come from Overpass.ch's free plan (development use). The owner refreshes them with `make record-overpass`, which reads `OVERPASS_CH_KEY` from the git-ignored `backend/.env` and runs the `live` tests for York and Lisbon. Agents never read that key. A recording keeps each venue's `website` only as scheme, host and path.
- The Wikivoyage recordings (`wikivoyage/`, #326) keep only each `{{see}}` listing's name, Wikidata ID and text, so no phone, email or address is written. `live` tests rewrite them (`-k wikivoyage`); they are not part of `make record-overpass`. Licence: CC BY-SA 4.0, en.wikivoyage.org, pages York and Lisbon, captured 14 Dec 2026.
- The GOV.UK recordings (`govuk/`, #435) are the Content API's answers for the Portugal, India, Hong Kong, Afghanistan, Saudi Arabia and United Arab Emirates travel advice pages and the index of pages, captured 25 Dec 2026. Licence: [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/), GOV.UK. The `live` test in `tests/sources/test_fcdo.py` rewrites the pages, with any email address in a page replaced by "[address removed]"; `tools/refresh_fcdo_pages.py` writes the index.
- The introduction recordings (`wikivoyage/intro-lisbon.json`, `wikipedia/intro-lisbon.json`, #433) hold the opening text of each Lisbon page. Licence: CC BY-SA 4.0, en.wikivoyage.org and en.wikipedia.org, page Lisbon, captured 22 Dec 2026.
- The guide recordings (`wikivoyage/guide-lisbon.json`, `wikidata/sitelink-lisbon.json` and `sitelink-andkhoy.json`, #436) hold Lisbon's guide cut to its opening text, "Get around" and "Eat", with every phone, fax and email value emptied, and the two places' Wikivoyage sitelinks (Andkhoy has none). The `live` test writes them that way (`-k live_guide`). Licence: CC BY-SA 4.0, en.wikivoyage.org, page Lisbon (the revision number is in the file), captured 25 Dec 2026; Wikidata CC0.
- The Frankfurter recordings (`frankfurter/`, #433) keep the response body as the text it arrived as, because the rate is read from the text, with one exception, made on 23 Dec 2026: the `average-*` ones keep only the provider rows the tests need (BCC, BAM and CBM, which were found to publish no terms) and every other provider's row is removed. A provider's figures stay under its own terms ([frankfurter.dev](https://frankfurter.dev/)), and some forbid republishing them, for example the [Central Bank of Kuwait](https://www.cbk.gov.kw/en/footer/disclaimer) (written approval needed) and the [Central Bank of Argentina](https://www.bcra.gob.ar/aviso-legal/) (no commercial use without authorisation), both read 23 Dec 2026. Frankfurter's own rate stays as sent. The `live` test writes the trimmed form itself, and a test refuses a recording that holds another provider. A refreshed rate changes the figures the tests work from.

## Recorded model replies

Replies from a language model are not kept here. They are VCR cassettes, replayed by tests marked `vcr` with the network blocked, and never recorded by `make check`:

- the template's gateway tests: `tests/cassettes/`, recorded by `make record-llm` (its run leaves `tests/agents/` out);
- Layover's agents (the intent classifier and the brief agent, build step 2): `tests/agents/cassettes/<test module>/`, recorded by `make record-agents` with `ANTHROPIC_API_KEY` set. It records only the answers that are missing (`mode=rewrite` records them all again). Once the calls it records have cost `budget=` ($0.50 by default; replayed cassettes are not counted), the run stops before its next test, so it can go past the cap by up to one test's calls (`cassette_needed` in `tests/agents/conftest.py`). Each test's budget rows are rolled back with its test database, so Layover's monthly check does not see a recording run's spend: count it from the cassettes' usage, say it in the PR, and check the month in Anthropic's console. A changed prompt changes the request, so its tests fail until their cassettes are recorded again. A missing cassette fails its test.

The request and response bodies are kept; the key header and every response header except the content type are removed before a cassette is written. Check each new cassette for keys and personal data before committing it. A cassette has no capture date or source field of its own (VCR.py's format, as the template uses it): its source is the request's URL inside it (Anthropic's Messages API), and its capture date is the date of the commit that adds or changes it, which the PR also states.
