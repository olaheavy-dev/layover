// The wording of the "How Layover works" page: the approved v7 review
// (docs/design/reviews/how-it-works/review.md). The data sources list
// (docs/references/data-sources.md) is the record of the sources and their terms.

// When the terms of every source below were checked (docs/references/data-sources.md).
export const SOURCES_CHECKED = "19 Nov 2026";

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
    gives: "Destination guides.",
    terms: "Free, no key. The text is CC BY-SA 4.0: Layover credits it and links back.",
  },
  {
    name: "Open-Meteo",
    href: "https://open-meteo.com/en/docs",
    gives: "Weather forecasts and history.",
    terms:
      "Free for non-commercial use, no key. The data is CC BY 4.0, with a credit link next to it.",
  },
  {
    name: "Frankfurter",
    href: "https://frankfurter.dev/",
    gives:
      "European Central Bank exchange rates, or an average of several providers, labelled as not official.",
    terms: "Free, no key. Daily reference rates.",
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
    gives:
      "Sea surface temperature, waves and swell. The page says accuracy at coastal areas is limited.",
    terms: "Free for non-commercial use, no key. CC BY 4.0: Layover credits the model providers.",
  },
  {
    name: "sunrise-sunset.org",
    href: "https://sunrise-sunset.org/api",
    gives:
      "Sunrise and sunset in the sample trip. A trip you plan works them out with astral instead.",
    terms:
      "No sign-up or key. Layover shows a visible link to sunrise-sunset.org where the data is shown.",
  },
  {
    name: "astral",
    href: "https://astral.readthedocs.io/",
    gives: "Sunrise and sunset for any date and place, calculated on Layover's own server.",
    terms: "Offline library, Apache-2.0 licence. No call is made.",
  },
  {
    name: "timezonefinder",
    href: "https://timezonefinder.readthedocs.io/",
    gives: "The time zone at a place, so Layover can work out the time difference and daylight.",
    terms:
      "Offline library, MIT licence. Its zone map is ODbL: © OpenStreetMap contributors. No call is made.",
  },
  {
    name: "IANA time zone database",
    href: "https://data.iana.org/time-zones/tz-link.html",
    gives:
      "The history of local time for places worldwide, so Layover can work out the time difference from the UK.",
    terms: "Offline, public domain.",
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
    gives: "Article summaries, and structured facts such as population and languages.",
    terms:
      "No key. Wikipedia text is CC BY-SA, with a credit and a link to the page. Wikidata is CC0.",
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
