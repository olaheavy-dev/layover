# Page 6: Explore a destination (`/explore` and `/explore/[place]`)

Status: **Approved (v1, 13 Dec 2026)** · Epic: [#296](https://github.com/olaheavy-dev/layover/issues/296) · Implementation issue: [#326](https://github.com/olaheavy-dev/layover/issues/326)

> **New page:** `/explore` does not exist on `main` yet (it replaces the short `/explore` coming-soon placeholder from Page 1 PR 1, [#297](https://github.com/olaheavy-dev/layover/issues/297)). No live baseline capture exists for this route; all renders below show the approved v1 **Studio & Map** design with explicitly labelled sample data (`Sample data, not real`).

## 1. Visual and structural design

Explore extends the **Studio & Map** frame locked in across Pages 1 to 5 to a map-first discovery workspace where travellers browse events, dining, and sights before (or alongside) planning a trip.

- **Desktop (`>= 1280 px`, reference `1440 px`):**
  - Left studio browse rail (`472 px` wide on `--color-bg-primary`) with a frameless top header carrying the production S3 suitcase logo, the `Plan | Explore` segmented switcher (`Explore` active), and a `44 × 44 px` `?` link to `/how-it-works`.
  - Destination banner with a compact rounded place thumbnail (carrying photographer/source credit), `Source Serif 4` place title, and a primary monochrome **`Plan a trip →`** pill that bridges into `/` with the place prefilled.
  - Search input (`Search any city or UK town`) paired with an on-tap **`Near me`** pill (`LocateFixed` icon, `>= 44 px` target) and a plain-language privacy note beneath it (`Near me checks your device location only when tapped and sends the nearest town name.`).
  - Category filter pills (`All`, `Events`, `Dining`, `Sights`), date range control (`May 2027 · Change dates`), and a scrollable list of source-labelled place cards.
  - Right inset rounded (`16 px` radius, `12 px` outer studio margin) sunlit **OpenFreeMap Liberty** map with category pins, active `--color-highlight` amber/gold ring, frosted floating selected-pin preview card (`×` close, `Add to a new trip`, external source link), zoom controls (`44 × 44 px`), and unobstructed `© OpenMapTiles · © OpenStreetMap contributors` attribution.
- **Tablet (`768 px`) and Mobile (`390 px`, `< 1280 px`):**
  - Frameless top bar (`Plan | Explore` switcher + `How it works` pill on `768 px` / `?` pill on `390 px`), compact search + `Near me` row (`16 px` gutters on `390 px`, `24 px` on `768 px`).
  - **Owner, 20 Dec 2026:** the Plan | Explore switcher is hidden below 640 px on every page, so it is not drawn at 390 px as this note shows; a phone reaches Explore from a link in the page (#389).
  - Map-first canvas above a draggable **Peek / Half / Full** bottom sheet (reusing Page 2's sheet gesture grammar) with `© OpenMapTiles · © OpenStreetMap` always unobstructed above the sheet rim.
  - `768 px` uses a two-column card grid inside the sheet; `390 px` uses a single-column stack.
- **Explore landing route (`/explore`):**
  - Before a place is selected, shows a calm search bar, on-tap `Near me` pill, privacy note, and four quick destination chips (`Lisbon`, `Edinburgh`, `Valencia`, `Valletta`).

## 2. Product integrity and source contracts

Every card follows decision 0011 and [discovery sources](../../../references/discovery-sources.md):

1. **Events (Ticketmaster Discovery API):**
   - Displays event name, date and time, venue, external Ticketmaster link, and price range **only when present**. Missing price ranges show italic `Price: Not known` (never `£0` or `"Free"`).
   - Carries visible `Live · Ticketmaster Discovery` (or `Cached, X old · Ticketmaster Discovery`) provenance and notes that smaller local events may be missing.
2. **Dining (OpenStreetMap + UK Food Standards Agency ratings):**
   - Worldwide: OpenStreetMap venue name, area, cuisine, and `opening_hours` / `diet:*` **only when tagged**. Missing tags show `Opening hours: Not known` or `Vegetarian options: Not known` (never `"Closed"` or `"No vegetarian options"`). **No star ratings** are shown.
   - **UK places only (owner decision, 13 Dec 2026):** Show Food Standards Agency **text** hygiene ratings (`FHRS 5 (Very Good)` in England, Wales, and Northern Ireland; `FHIS Pass` in Scotland) **only when the OpenStreetMap record carries an `fhrs:id` link**, with a separate provenance line stating the inspection or check date and an Open Government Licence v3.0 attribution note. Unlinked UK venues show `Hygiene rating: Not known`; venues outside the UK omit FSA ratings entirely.
3. **Sights / things to do:**
   - OpenStreetMap + Wikivoyage with separate provenance lines (`Live · OpenStreetMap`, `Cached, X days old · Wikivoyage`).
4. **Partial-source resilience:**
   - If one provider fails or times out (for example Ticketmaster Discovery), display a calm warning banner (`Events unavailable right now` with a `>= 44 px` `Try again` pill) while continuing to show results from working sources.
5. **Copy hygiene and accessibility:**
   - WCAG 2.2 AA contrast in both themes, `>= 44 × 44 px` interactive targets, `0 px` horizontal overflow at `390`, `768`, and `1440 px`, British spelling, zero em-dashes in traveller copy, and no use of the word `"safe"`.

## 3. Approved renders (`/explore/lisbon`)

### Desktop (`1440 × 900`)

| Light ("Warm Gallery Paper") | Dark ("Matte Studio") |
| --- | --- |
| ![Explore 1440 Light](assets/after-1440-light.webp) | ![Explore 1440 Dark](assets/after-1440-dark.webp) |

### Tablet (`768 × 1024`)

| Light ("Warm Gallery Paper") | Dark ("Matte Studio") |
| --- | --- |
| ![Explore 768 Light](assets/after-768-light.webp) | ![Explore 768 Dark](assets/after-768-dark.webp) |

### Mobile (`390 × 844`)

| Light ("Warm Gallery Paper") | Dark ("Matte Studio") |
| --- | --- |
| ![Explore 390 Light](assets/after-390-light.webp) | ![Explore 390 Dark](assets/after-390-dark.webp) |

## 4. Approved companion sheet (UK FSA dining, `/explore` landing, and partial-source state)

| Light ("Warm Gallery Paper") | Dark ("Matte Studio") |
| --- | --- |
| ![Explore UK Dining and States Light](assets/after-uk-dining-1440-light.webp) | ![Explore UK Dining and States Dark](assets/after-uk-dining-1440-dark.webp) |
