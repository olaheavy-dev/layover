# Page 2 Design Review — Working Trip (`/trip/[tripId]`)

- **Version:** v1 (Approved — open, desktop panel-closed, and mobile/tablet Peek states)
- **Status:** **Approved by owner** (13 Dec 2026 — *"approved"*)
- **Route:** `/trip/[tripId]` (live baseline captured on `/trip/sample-lisbon`)
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/trip/sample-lisbon` on `main` (`5a4a6a6`) at `390`, `768`, and `1440 px` in light and dark mode surfaced six major gaps:

1. **No map above the fold:** The right column is a tall stack of grey/navy cards (`Brief`, `Compare places`) pushing the chosen destination (`Lisbon`) and the map completely off-screen.
2. **Stale welcome chrome on an active trip:** On desktop, the left chat column still displays `"Where to next?"`, the four welcome prompts, and a redundant `"Lisbon, May · 8 facts ready · View trip"` mobile strip even though the trip is already open beside it.
3. **Double headings & heavy nested boxes:** `"Brief"` sits above a card titled `"Your brief"`; `"Compare"` sits above `"Compare places"` — adding vertical bloat and visual noise.
4. **No Explore or discovery bridge:** No `Plan | Explore` switcher and no direct hand-off to Explore events and dining for the chosen place and dates ([#296](https://github.com/olaheavy-dev/layover/issues/296)).
5. **Cramped mobile header (`390 px`):** Six items (`Logo`, 2-line `"Lisbon, May"`, `"Sample trip"`, `?`, Share, `+`) crowd a single narrow row.
6. **Zero editorial warmth above the fold:** No destination photography, no sunlit map with the flight arc, and no scannable fact rows.

## 2. Proposed direction (v1)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), primary navigation (`Plan | Explore`), and brand-mark rules from [Design Direction](../../design-direction.md), and unites them with the approved map-first specification (`2026-11-29-map-first-trip-design.md`) and [#296](https://github.com/olaheavy-dev/layover/issues/296):

- **Desktop (`>= 1280 px`, 3-Column Studio + Inset Floating Trip Panel + Sunlit Map):**
  - **Left chat column (`416 px`, matte `#111113` dark / `#F5F4F0` light):** Integrated header with the S3 suitcase logo, `Plan | Explore` segmented switcher (`Explore` links to `/explore/{place}`), and `+` New trip button. Active conversation shows crisp user bubbles, sleek collapsible AI tool-trace rows (`"4 checks · Fares, weather, FCDO, Wikivoyage · Show ⌄"`), concise replies with visible source/age labels, 1-tap follow-up suggestion pills (`Where to eat in Alfama`, `Events in Lisbon in May`, `Try sandbox booking`), and a sticky bottom follow-up composer with monochrome circular `↑` Send button.
  - **Right inset sunlit OpenFreeMap Liberty map (`18 px` radius, `12 px` outer studio frame):** Shows the Manchester → Lisbon solid flight arc with plane marker, faint arcs to Valencia and Valletta, and photo pins for compared/chosen places only. Top-right frosted controls hold `Sample data, not real`, `Share trip`, and `?` (`How it works`). Bottom-right keeps `"Arc is a symbol, not the flight path · © OpenMapTiles · © OpenStreetMap contributors"` unobstructed.
  - **Inset floating 3rd-column trip panel (`416 px` / `26rem` wide, inset `14 px` inside the map frame):** Holds the trip title (`Lisbon, May`), `×` close button (focus returns to `"Open your trip"`), sticky section index (`Brief · Compare · Lisbon · Stay · Days · Booking`), slim folded `Brief` and `Compare` rows, the Lisbon Alfama Unsplash hero photo with credit, scannable one-figure **fact rows** (Flights `£96`, Known costs `about £780`, FCDO travel advice `Updated 12 Nov 2026`, Weather `22°C / 14°C`, Money `£1 = €1.15` — every figure from `docs/design/boards/sample-data.md` with its visible source & age label), and a clean **Dining & events** bridge card linking directly to `Explore →`.
- **Tablet (`768 px`) & Mobile (`390 px`, `< 1280 px`) — True Map-First Bottom Sheet:**
  - Clean two-item top bar (`Logo` + `Lisbon, May` on left; `Share` + `+` on right) above a sleek `Chat | Trip` segmented switcher (with `"8 ready"` badge).
  - The **Trip** tab keeps the sunlit Liberty map visible in the upper ~36–42% of the screen (with `Explore Lisbon ↗`, `Sample data, not real`, and `© OpenMapTiles · © OpenStreetMap` pinned cleanly above the sheet edge) above a rounded draggable **half-height sheet** (peek / half / full) holding the sticky section index, Lisbon hero photo, and fact rows. In live MapLibre implementation, camera `padding: { bottom: sheetHeight }` frames the arc and chosen pin inside the visible map area above the sheet.

## 3. New #296 card & UK-trip rules (for implementation)

- **Dining card (OSM + UK FSA):** Lists OpenStreetMap venues with cuisine and diet tags only where present, plus Food Standards Agency text hygiene ratings (and update date) on UK trips. Missing opening hours (~75% of OSM restaurants) or diet tags show `Not known`, never "closed" or "none".
- **Events card (Ticketmaster Discovery):** Lists events matching the trip's place and dates with venue, date, and Ticketmaster link; shows a price range only when present, otherwise `Not known` (never `£0`).
- **Trips within the UK (decision 0022):**
  - **FCDO advice row:** Omitted on UK trips (FCDO publishes foreign travel advice only; never show "safe" or an empty error row).
  - **UK regional bank holidays (#245):** Shown in `public_holidays` with a clear regional note (England & Wales, Scotland, or Northern Ireland) alongside the library's `Cached` release date.

## 4. Matched Before vs. Proposed (v1) renders

| Viewport & Theme | Before (live `main`) | Proposed (v1) |
| --- | --- | --- |
| **1440 px — Light** | ![Before 1440 Light](assets/before-1440-light.webp) | ![After 1440 Light](assets/after-1440-light.webp) |
| **1440 px — Dark** | ![Before 1440 Dark](assets/before-1440-dark.webp) | ![After 1440 Dark](assets/after-1440-dark.webp) |
| **1440 px — Panel closed (full map)** | *(no collapsible panel in baseline)* | ![After 1440 Closed Light](assets/after-1440-closed-light.webp) ![After 1440 Closed Dark](assets/after-1440-closed-dark.webp) |
| **768 px — Light** | ![Before 768 Light](assets/before-768-light.webp) | ![After 768 Light](assets/after-768-light.webp) |
| **768 px — Dark** | ![Before 768 Dark](assets/before-768-dark.webp) | ![After 768 Dark](assets/after-768-dark.webp) |
| **768 px — Sheet collapsed (Peek / full map)** | *(no collapsible sheet in baseline)* | ![After 768 Peek Light](assets/after-768-peek-light.webp) ![After 768 Peek Dark](assets/after-768-peek-dark.webp) |
| **390 px — Light** | ![Before 390 Light](assets/before-390-light.webp) | ![After 390 Light](assets/after-390-light.webp) |
| **390 px — Dark** | ![Before 390 Dark](assets/before-390-dark.webp) | ![After 390 Dark](assets/after-390-dark.webp) |
| **390 px — Sheet collapsed (Peek / full map)** | *(no collapsible sheet in baseline)* | ![After 390 Peek Light](assets/after-390-peek-light.webp) ![After 390 Peek Dark](assets/after-390-peek-dark.webp) |

## 5. Verification, motion & guardrails

- **Playwright geometry assertions (all 6 renders):**
  - `scrollWidth <= innerWidth` (zero horizontal overflow on `390`, `768`, `1440 px`).
  - Exact container left gutters: `16 px` (`390 px`), `24 px` (`768 px`), `20 px` (`1440 px` chat column) using `padding-inline`.
  - Every visible button, tab, pill, and drawer action meets `>= 44 × 44 px` target size.
  - Self-hosted `Source Serif 4` and `Source Sans 3` WOFF2 fonts loaded and verified.
- **Direct visual inspection:** Inspected all 6 exported WebP files across light and dark themes.
- **Purposeful motion (all disabled / instant under `prefers-reduced-motion: reduce`):**
  - MapLibre `flyTo` camera glides on section/pin selection (without `essential: true` so reduced motion jumps).
  - Plane flies once along the chosen arc in `< 5 s`, then rests at the destination (WCAG 2.2.2); starts at the end under reduced motion.
  - Floating drawer open/close and mobile sheet snap (`peek` / `half` / `full`) use `200 ms`–`250 ms` calm easing (`cubic-bezier(0.2, 0.8, 0.2, 1)`).
  - Zero-CLS shimmer skeletons matching row/card shapes while research agents stream.
- **Brand mark & integrity guardrails:**
  - Preserve the exact production S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` untouched.
  - Every figure in the renders comes from `docs/design/boards/sample-data.md` with its exact source and age label; never use the word "safe" or crossed-out prices.
