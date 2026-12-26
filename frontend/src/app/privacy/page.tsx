import type { Metadata } from "next";

import { SiteFooter } from "@/components/layout/SiteFooter";
import { SiteHeader } from "@/components/layout/SiteHeader";

export const metadata: Metadata = { title: "Privacy" };

// The first version of Layover's privacy notice (#48, #297). Every sentence is a claim the code or a
// decision makes true; the table is checked again on the day the page changes, and a claim that no
// longer holds is dropped. The words are a draft for the owner's copy review.
//
// Claim -> what makes it true
// 1. No accounts: frontend/src/lib/auth.ts signs nobody in in production; there is no sign-in page in
//    frontend/src/app/; backend/src/app/api/chat.py ("Layover has no accounts").
// 2. A trip is kept by its link: backend/src/app/trips/models.py (trips, trip_messages, trip_briefs and
//    trip_pins); GET /v1/trips/{id} and POST /v1/trips/{id}/pinned in backend/src/app/api/trips.py check
//    the trip's ID and nothing else ("Only the holder of the working trip's ID may pin").
// 3. How long a trip is kept is not decided: no expiry or retention code in backend/src/app/trips/; #48.
// 4. No cookies: nothing in frontend/src or backend/src sets one (searched 15 Dec 2026), and
//    frontend/src/lib/api/proxy.ts drops the backend's `set-cookie`.
// 5. Near me asks only on a tap; the position becomes the nearest town on the device and is never sent
//    or kept; only the town name goes in the box: frontend/src/lib/nearMe/useNearMe.ts, nearestTown.ts,
//    and the tests useNearMe.test.ts ("keeps no position in its state"), NearMeChip.test.tsx ("puts only
//    the town name in the composer", "makes no network request while resolving") and e2e/near-me.spec.ts
//    ("no request carries the position"). The browser's own location service is the browser's: MDN,
//    https://developer.mozilla.org/en-US/docs/Web/API/Geolocation_API.
// 6. A sent message holds the town like any typed text, and is saved with the trip (claim 2) and sent to
//    the model provider (claim 7).
// 7. Messages go to Anthropic after common contact, bank and ID formats are replaced: backend/src/app/
//    settings.py (`llm_model` "anthropic:...", `llm_redaction` "on", `llm_redact_kinds`),
//    backend/src/app/llm/redaction_rules.py, backend/src/app/llm/maf/redaction.py; the owner's choice to
//    name Anthropic (register, 14 Dec 2026, Question 9b). Not complete: its own docstrings say so.
//    What the model does with them: it reads the message (backend/src/app/agents/classifier.py,
//    `classify`), picks what to look up (agents/research.py, its tools) and picks the guide
//    passages to quote by their IDs (agents/guides.py, `quoted`). Layover's code, not the model,
//    picks the parts of GOV.UK's advice (agents/advice.py).
// 8. Web search holds only a place from the fixed list and a topic: decision 0019, decision 0023 (the
//    owner's "Allow it", 13 Dec 2026), backend/src/app/tools/search_query.py; Tavily keeps queries:
//    docs/references/data-sources.md, Tavily row (its terms).
// 9. Maps send the IP address and the map area to OpenFreeMap: register 9 Dec 2026 ("Accept, name it
//    in notice"); frontend/src/lib/csp.ts (OPENFREEMAP_ORIGIN); the welcome map, the trip map and the
//    shared-trip map all use it (WelcomeMap.tsx, TripMap.tsx).
// 10. Fonts come from Layover's own site: frontend/src/app/fonts.ts; CSP `font-src 'self'`.
// 11. Explore: the browser asks Layover only (src/lib/explore.ts calls /api/v1/places and
//    /api/v1/explore/{slug}); Layover's backend then asks Overpass, the FSA ratings service and
//    Wikivoyage, with the place's name or position from Layover's own list and never the visitor's
//    position or IP address: backend/src/app/explore/service.py, backend/src/app/sources/ (osm_dining,
//    osm_sights, fsa_ratings, wikivoyage_see), data-sources.md rows for each. No dates are sent:
//    `fetch_dining` and `fetch_sights` in explore/service.py take none. Each answer is reused for 24
//    hours and stays in `source_cache` until a newer one replaces it
//    (backend/src/app/explore/cache.py, `_stored` and `_keep`). The search text is matched against
//    the place list in the backend (backend/src/app/explore/places.py) and goes to no outside service.
// 12. A place's facts are fetched for the trip's place (backend/src/app/api/facts.py) and for a
//    place asked about (backend/src/app/facts/asking.py). The outside calls carry a position, dates, a currency code or a page title only
//    (build step 3 plan, "Global Constraints"; backend/src/app/sources/); daylight, time difference
//    and holidays are offline libraries (astral, timezonefinder, holidays). The place and its facts
//    are saved with the trip: backend/src/app/trips/models.py (trips.place, trip_facts). Travel
//    advice asks GOV.UK for one page by its address, chosen from Layover's reviewed table:
//    backend/src/app/sources/fcdo.py and fcdo_pages.py.
// 13. Travel guides: backend/src/app/guides/fetch.py sends Wikidata the place's ID and
//    Wikivoyage a page title; guides/search.py searches the stored copy; agents/guides.py sends the
//    question and the passages to the model (test_guides.py, "the question is not sent to the
//    guide's hosts").

const LINK = "text-text-link underline";

function Part({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex scroll-mt-6 flex-col gap-3">
      <h2 id={`${id}-title`} className="font-display text-2xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function Privacy() {
  return (
    <div className="trip:px-7 flex min-h-dvh flex-col px-4 sm:px-6">
      <SiteHeader current={null} />
      <main className="mx-auto flex w-full max-w-prose flex-1 flex-col gap-8 py-10 text-base">
        <div className="flex flex-col gap-3">
          <h1 className="font-display text-3xl font-semibold">Privacy</h1>
          <p className="text-text-secondary">
            This is the first version of this page. It says what Layover keeps and what it sends to
            other services, as the code does today. It will change as Layover is built.
          </p>
        </div>

        <Part id="kept" title="What Layover keeps">
          <p>Layover has no accounts and no sign-in. It does not set cookies.</p>
          <p>
            Each trip is saved under its own link: your messages, Layover&apos;s answers, a summary
            of what you asked for, the place you choose and the facts shown about it, and any cards
            you add to the trip. Anyone who has the link can open the trip.
          </p>
          <p>Layover has not decided yet how long a saved trip is kept.</p>
        </Part>

        <Part id="near-me" title="Near me">
          <p>
            Near me asks your device for your location only when you tap it. Your device works out
            the nearest town on Layover&apos;s list. Layover does not send your position to anyone
            and does not save it.
          </p>
          <p>
            Only the town&apos;s name goes into your message box, as if you had typed it. Nothing is
            sent until you press Send. After that, the town is part of your message like anything
            else you type: it is saved with the trip and sent as described below.
          </p>
          <p>
            Your browser or device may use its own location service to find your position. That
            service is outside Layover&apos;s control.
          </p>
        </Part>

        <Part id="services" title="Other services">
          <p>
            <strong>AI model.</strong> Your messages go to Anthropic, which runs the AI model that
            reads your messages and chooses what Layover looks up and quotes. Before they are sent,
            Layover replaces email addresses, phone numbers, bank and card numbers, National
            Insurance and NHS numbers and dates of birth with placeholders. This does not find
            everything, so please leave personal details out of your messages.
          </p>
          <p>
            <strong>Web search.</strong> For some travel questions Layover searches the web through
            Tavily. The search holds only a place from Layover&apos;s own list and a topic, for
            example &ldquo;Lisbon, Portugal mobile data and eSIMs for visitors&rdquo;, never your
            words. The place is the one you ask about, which may be your home or departure city.
            Tavily keeps the searches it receives.
          </p>
          <p id="facts">
            <strong>Place facts.</strong> When your trip has a place, or you ask about a place,
            Layover&apos;s own servers fetch facts about it: the introduction from Wikivoyage or
            Wikipedia, weather and sea averages from Open-Meteo, and the exchange rate from
            Frankfurter. These services receive only the place&apos;s map position, dates, a
            currency code or the title of its page, never your words or your trip. Layover also
            reads travel advice from GOV.UK, for your trip&apos;s place or for a place you ask about
            entry or safety. GOV.UK receives only which country&apos;s or territory&apos;s page is
            asked for. Daylight, the time difference and public holidays are worked out on
            Layover&apos;s own servers.
          </p>
          <p id="guides">
            <strong>Travel guides.</strong> When you ask about a place, Layover&apos;s own servers
            may ask Wikidata which Wikivoyage guide is about it, and then ask Wikivoyage for that
            guide. Wikidata receives only the place&apos;s ID in Wikidata, and Wikivoyage only the
            guide&apos;s title. Your question is not sent to either: Layover searches its own copy
            of the guide. To choose what to quote, the AI model reads your question and some
            passages from the guide.
          </p>
          <p>
            <strong>Maps.</strong> The maps come from OpenFreeMap. When a map shows, your browser
            asks OpenFreeMap for it, so OpenFreeMap receives your IP address and the area of the map
            you are looking at. It may use Cloudflare to deliver the map. Read{" "}
            <a href="https://openfreemap.org/privacy/" className={LINK}>
              OpenFreeMap&apos;s privacy page
            </a>{" "}
            for what it does with that.
          </p>
          <p id="explore">
            <strong>Explore.</strong> When you open a place in Explore, Layover&apos;s own servers
            ask OpenStreetMap (through the Overpass service), the Food Standards Agency and
            Wikivoyage what they hold about it. They receive the place&apos;s name or map position
            from Layover&apos;s list. They do not receive your IP address or your position. What you
            type in the search box is matched against Layover&apos;s own list of places and goes to
            no outside service. Layover reuses each answer for 24 hours so that a second visit is
            quick, and labels it Cached with its age.
          </p>
          <p>
            <strong>Fonts.</strong> Layover&apos;s fonts are served from its own site, not from a
            font service.
          </p>
        </Part>
      </main>
      <SiteFooter className="mx-auto w-full max-w-prose justify-start" flush explore />
    </div>
  );
}
