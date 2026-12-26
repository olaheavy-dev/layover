// The wording of the "How Layover works" page: the approved v7 review
// (docs/design/reviews/how-it-works/review.md). The data sources list
// (docs/references/data-sources.md) is the record of the sources and their terms.

import currencies from "@/components/widgets/currencyExponents.json";

// The first and the latest date on which a source below was checked: the dates in its row of
// docs/references/data-sources.md and docs/references/third-party.md.
export const SOURCES_CHECKED = "between 19 Nov and 25 Dec 2026";

// The six promises, as the approved Page 4 pills (docs/design/reviews/how-it-works/review.md, v7).
// They have no explanation lines (owner's answer to Q1, 14 Dec 2026: "Drop them"); decision 0011 and
// .claude/rules/product-integrity.md keep the full wording of the rules.
export const PROMISES = [
  "No invented facts",
  "Freshness on every figure",
  "Maths done in code",
  "Missing is never £0",
  "No scraping",
  "Official FCDO links",
] as const;

export const SOURCES = [
  {
    name: "Travelpayouts: Aviasales Data API",
    href: "https://support.travelpayouts.com/hc/en-us/articles/203956163",
    gives: "Lowest cached fares and price calendars.",
    terms:
      "Free with a token. The fares come from other people’s searches and are kept for 2 to 7 days, so Layover shows them as Cached.",
  },
  {
    name: "Duffel (test mode)",
    href: "https://duffel.com/docs/api/overview/test-mode",
    gives: "Search, offers and orders for the booking demo.",
    terms: "Free sandbox. Prices are fake and the test airline is fictional, so nothing is real.",
  },
  {
    name: "GOV.UK Content API: FCDO travel advice",
    href: "https://content-api.publishing.service.gov.uk/",
    gives: "Entry requirements and travel advice for each country, with update dates.",
    terms: "Free, no key. Open Government Licence.",
  },
  {
    name: "Wikivoyage",
    href: "https://en.wikivoyage.org/",
    gives:
      "Destination guides, and a short introduction to a place, quoted, without its footnote marks.",
    terms: "Free, no key. The text is CC BY-SA 4.0: Layover credits it and links back.",
    links: [{ label: "CC BY-SA 4.0", href: "https://creativecommons.org/licenses/by-sa/4.0/" }],
  },
  {
    name: "Open-Meteo",
    href: "https://open-meteo.com/en/docs",
    gives: "Past weather, for the monthly averages of a place.",
    terms:
      "Free for non-commercial use, no key. The data is CC BY 4.0. Generated using Copernicus Climate Change Service information 2022. Layover works out the monthly averages from daily values.",
    links: [
      { label: "Weather data by Open-Meteo.com", href: "https://open-meteo.com/" },
      { label: "CC BY 4.0", href: "https://creativecommons.org/licenses/by/4.0/" },
      { label: "ERA5", href: "https://doi.org/10.24381/cds.adbb2d47" },
      { label: "ERA5-Land", href: "https://doi.org/10.24381/CDS.E2161BAC" },
    ],
  },
  {
    name: "Frankfurter",
    href: "https://frankfurter.dev/",
    gives: "Exchange rates: the European Central Bank's first, then Frankfurter's own rate.",
    terms:
      "Free, no key. The Bank publishes euro rates, so a pound rate is worked out from European Central Bank rates. Any other Frankfurter rate is shown as “Worked out by Frankfurter, not an official rate”.",
    links: [
      {
        label: "European Central Bank terms",
        href: "https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html",
      },
    ],
  },
  {
    name: "Gibraltar and Falkland Islands governments",
    href: "https://www.gibraltarlaws.gov.gi/legislations/currency-notes-act-2011-2665/download",
    gives: "That a Gibraltar pound and a Falkland Islands pound are each worth one pound sterling.",
    terms: "Official pages, read by hand; one fact from each.",
    links: [
      {
        label: "Gibraltar, Currency Notes Act 2011",
        href: "https://www.gibraltarlaws.gov.gi/legislations/currency-notes-act-2011-2665/download",
      },
      { label: "Falkland Islands Government", href: "https://www.gov.fk/finance/currency/" },
    ],
  },
  {
    name: "OurAirports",
    href: "https://ourairports.com/data/",
    gives: "Airports, countries and regions.",
    terms: "Public domain download.",
  },
  {
    name: "Open-Meteo Marine",
    href: "https://open-meteo.com/en/docs/marine-weather-api",
    gives: "Sea surface temperature. The page says accuracy at coastal areas is limited.",
    terms:
      "Free for non-commercial use, no key. CC BY 4.0: generated using E.U. Copernicus Marine Service Information. Layover works out the monthly averages from hourly values.",
    links: [
      { label: "Weather data by Open-Meteo.com", href: "https://open-meteo.com/" },
      { label: "CC BY 4.0", href: "https://creativecommons.org/licenses/by/4.0/" },
      { label: "Copernicus Marine product 00017", href: "https://doi.org/10.48670/moi-00017" },
      { label: "Copernicus Marine product 00016", href: "https://doi.org/10.48670/moi-00016" },
    ],
  },
  {
    name: "astral",
    href: "https://sffjunkie.github.io/astral/",
    gives:
      "Sunrise, sunset and day length. Layover calculates them on its own server, using the US Naval Observatory's definition.",
    terms: "Nothing is sent. Apache-2.0.",
  },
  {
    name: "timezonefinder",
    href: "https://timezonefinder.readthedocs.io/",
    gives: "The time zone of a place, for the time difference.",
    terms:
      "The zone map is © OpenStreetMap contributors, under the Open Database License, built by timezone-boundary-builder. Nothing is sent.",
    links: [
      {
        label: "OpenStreetMap copyright and licence",
        href: "https://www.openstreetmap.org/copyright",
      },
    ],
  },
  {
    name: "IANA time zone database",
    href: "https://data.iana.org/time-zones/tz-link.html",
    gives:
      "The clock rules for places worldwide, through the tzdata package, so Layover can work out the time difference from the UK.",
    terms:
      "The time zone data is public domain. The tzdata package is Apache-2.0. Nothing is sent.",
  },
  {
    name: "OpenFreeMap",
    href: "https://openfreemap.org/",
    gives: "Vector map tiles and styles for the base map.",
    terms: "No key and no registration. Attribution is required.",
  },
  {
    name: "Wikipedia and Wikidata",
    href: "https://www.mediawiki.org/wiki/Wikimedia_APIs",
    gives:
      "Article summaries, an introduction where no Wikivoyage guide can be quoted, and structured facts such as population and languages. Wikidata also says which Wikivoyage guide is about a place.",
    terms:
      "No key. Wikipedia text is CC BY-SA 4.0, with a credit and a link to the page. Wikidata is CC0.",
    links: [{ label: "CC BY-SA 4.0", href: "https://creativecommons.org/licenses/by-sa/4.0/" }],
  },
  {
    name: "Unicode CLDR",
    href: "https://cldr.unicode.org/",
    gives: "How many decimal places each currency uses.",
    terms: "Unicode License V3. Unicode’s notice is below.",
    links: [{ label: "Unicode License V3", href: currencies.licence_url }],
    notice: { label: "Unicode’s notice", text: currencies.licence_notice },
  },
  {
    name: "OpenStreetMap, through Overpass",
    href: "https://wiki.openstreetmap.org/wiki/Overpass_API",
    gives:
      "Points of interest near a place (restaurants, cafes, pubs and sights), and hotel names and locations, with no prices.",
    terms:
      "No key. ODbL: Layover credits OpenStreetMap and its contributors. Its wiki says commercial use should use a self-hosted or paid server.",
  },
  {
    name: "Food Standards Agency food hygiene ratings",
    href: "https://api.ratings.food.gov.uk/help",
    gives:
      "The hygiene rating of a UK restaurant, cafe or pub, with the date it was given. Shown as words, never stars.",
    terms:
      "No key. Open Government Licence: Layover shows the current rating and its date, and does not change the FSA's rating images.",
  },
  {
    name: "Unsplash API",
    href: "https://unsplash.com/documentation",
    gives: "Destination photos.",
    terms:
      "Key and app registration. Layover credits Unsplash and the photographer, with a link to their profile.",
  },
  {
    name: "TfL Unified API",
    href: "https://api-portal.tfl.gov.uk/",
    gives: "London transport data, for getting to a London airport.",
    terms:
      "Free key. Credit “Powered by TfL Open Data” and “Contains OS data © Crown copyright and database rights 2016”.",
  },
  {
    name: "Tavily search API",
    href: "https://docs.tavily.com/documentation/api-reference/endpoint/search",
    gives: "Web search results, for travel questions Layover does not otherwise support.",
    terms:
      "API key, free plan of 1,000 credits a month. Its terms say queries may be used for AI training and outputs may be inaccurate.",
  },
  {
    name: "Python holidays library",
    href: "https://holidays.readthedocs.io",
    gives: "Public holidays for 250 country codes.",
    terms: "Offline library, MIT licence.",
  },
];
