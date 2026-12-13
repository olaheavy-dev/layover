# Page 3 Design Review — Shared Trip (`/s/[shareId]`)

- **Version:** v1 (Approved)
- **Status:** **Approved by owner** (13 Dec 2026 — *"Approve Page 3 (Shared trip v1)"*)
- **Route:** `/s/[shareId]` (live baseline captured on `/s/sample-lisbon`)
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/s/sample-lisbon` on `main` (`1b478ae`) at `390`, `768`, and `1440 px` in light and dark mode surfaced four clear gaps:

1. **Duplicate primary CTA:** Both the top bar and the frozen-notice block immediately below it display `"Plan your own trip"` within 120 px of each other, and on `390 px` mobile the top bar wraps onto two cramped rows.
2. **No map and no destination warmth:** A friend opening a shared Lisbon link sees plain chips and text lists with no sunlit map showing the hotel and Day 1 stops and no destination photography.
3. **Underused desktop canvas (`1440 px`):** A narrow single column sits in a wide flat expanse instead of an editorial travel dossier.
4. **No Explore hand-off:** Recipients cannot jump straight into **Explore Lisbon** (`/explore/lisbon`) for events and dining.

## 2. Proposed direction (v1)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), and guardrails from [Design Direction](../../design-direction.md), shaped specifically for a **frozen, read-only shareable travel dossier**:

- **Frameless Studio Header (`390`, `768`, `1440 px`):**
  - Production S3 suitcase logo (full lockup at `>= 640 px`, compact mark at `390 px`) + `Shared trip · as of 18 Nov 2026` badge on the left.
  - Quiet `How it works` pill (`?` circular pill on `390 px`) + **one** monochrome primary CTA pill **`+ Plan your own trip`** on the right — zero duplicate buttons.
- **Editorial Split Hero Masthead (`1440` & `768 px` side-by-side; stacked on `390 px`):**
  - **Lisbon Alfama hero photo** (`lisbon.jpg`, `18 px` radius) with `Sample data, not real` badge, `Lisbon, May` (`Source Serif 4`), `"Portugal's capital, on the river Tagus."`, and full frozen provenance (`Place line: Wikivoyage, Cached, 4 days old, as of 18 Nov 2026 · Photo: João Reguengos / Unsplash`).
  - **Sunlit OpenFreeMap Liberty map card** (`shared-1440.jpg`, `18 px` radius) showing `Sample Hotel Alfama` and Day 1 stops 1 & 2 with route line, top-right **`Explore Lisbon ↗`** pill, and unobstructed bottom attribution (`Order of stops, not a walking route · © OpenMapTiles · © OpenStreetMap`).
- **Frozen Notice & Privacy-Clean Brief Strip:**
  - Plain warning that fares and advice can change after `18 Nov 2026`, paired with confirmed brief chips (`From Manchester (MAN)`, `May 2027 · 5 nights`, `Warm, relaxed, good food`).
  - **Privacy invariant (`include_budget_and_travellers: false` by default):** Budget (`£800`), traveller count (`2 adults`), and every `"under/over your budget"` line are strictly omitted unless the sharer ticked the opt-in box. Home airport (`MAN`) and chosen hotel (`Sample Hotel Alfama`) stay visible on map and in text per the owner's 29 Nov 2026 decision.
- **Two-Column Editorial Dossier Grid (`>= 1024 px`; single column on `< 1024 px`):**
  - **Left column — Key facts snapshot:** Clean fact rows (`Flights £96`, `Estimated known costs about £780`, `FCDO travel advice Updated 12 Nov 2026`, `Weather in May 22°C / 14°C`, `Money £1 = €1.15`), every single figure carrying its source, status dot, and `"as of 18 Nov 2026"` frozen date (stacked vertically on `390 px` mobile for crisp readability). On UK shared trips (decision 0022), omit the FCDO row and show UK regional bank holidays (#245).
  - **Right column — Stay, Day 1 & Compared places:** `Sample Hotel Alfama, Alfama` (`Website Not known`, with frozen source label `Live, as of 18 Nov 2026 · OpenStreetMap, through Overpass`), numbered Day 1 timeline (`Castelo de São Jorge` and `Miradouro de Santa Luzia` with `Live, as of 18 Nov 2026 · OpenStreetMap` and `Opening times Not known`; `A walk through Alfama` with `Cached, 4 days old, as of 18 Nov 2026 · Wikivoyage, Lisbon`), and compact 3-place comparison summary (`Lisbon · Chosen`, `Valencia`, `Valletta`). Zero chat, input, Edit, Choose, or Booking actions.

## 3. Matched Before vs. Proposed (v1) renders

| Viewport & Theme | Before (live `main`) | Proposed (v1) |
| --- | --- | --- |
| **1440 px — Light** | ![Before 1440 Light](assets/before-1440-light.webp) | ![After 1440 Light](assets/after-1440-light.webp) |
| **1440 px — Dark** | ![Before 1440 Dark](assets/before-1440-dark.webp) | ![After 1440 Dark](assets/after-1440-dark.webp) |
| **768 px — Light** | ![Before 768 Light](assets/before-768-light.webp) | ![After 768 Light](assets/after-768-light.webp) |
| **768 px — Dark** | ![Before 768 Dark](assets/before-768-dark.webp) | ![After 768 Dark](assets/after-768-dark.webp) |
| **390 px — Light** | ![Before 390 Light](assets/before-390-light.webp) | ![After 390 Light](assets/after-390-light.webp) |
| **390 px — Dark** | ![Before 390 Dark](assets/before-390-dark.webp) | ![After 390 Dark](assets/after-390-dark.webp) |

## 4. Verification & guardrails

- **Playwright geometry assertions (all 6 renders):**
  - `scrollWidth <= innerWidth` (zero horizontal overflow on `390`, `768`, `1440 px`).
  - Exact container left gutters: `16 px` (`390 px`), `24 px` (`768 px`), centered `1200 px` container with `32 px` padding (`152 px` left edge at `1440 px`) using `padding-inline`.
  - Every visible button, link pill, and section-index link meets `>= 44 × 44 px` target size.
  - Self-hosted `Source Serif 4` and `Source Sans 3` WOFF2 fonts loaded and verified.
- **Direct visual inspection:** Inspected all 6 exported WebP files; updated `390 px` mobile fact rows to stack cleanly and adjusted the mobile map crop after first pass so pins and text stay crisp and unobstructed.
- **Implementation guardrails:**
  - Preserve the exact production S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` untouched.
  - Keep strict read-only semantics (no Edit, Choose, Add, Booking, or chat input) and strict `include_budget_and_travellers` privacy gating.
  - Every displayed value — across Key facts, Stay (`HotelList` sources), and each Day stop (`ItineraryDay` per-stop and card sources, distinguishing Live OpenStreetMap from Cached Wikivoyage) — carries its source, Live/Cached status label, cache age where applicable, and `"as of {date}"` (or omits the date cleanly when `asOf` is null — never inventing one).
  - Calm CSS hover/focus transitions (`150 ms`–`200 ms`), disabled under `prefers-reduced-motion: reduce`.
