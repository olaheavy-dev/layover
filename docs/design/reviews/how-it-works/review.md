# Page 4 Design Review: How Layover works (`/how-it-works`)

- **Version:** v7 (Approved)
- **Status:** **Approved by owner** (13 Dec 2026 — *"approved"*)
- **Route:** `/how-it-works` (live baseline captured on `/how-it-works`)
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/how-it-works` on `main` (`b9c3128`) at `390`, `768`, and `1440 px` in light and dark mode surfaced four gaps:

1. **Developer README tone instead of a consumer travel product:** A narrow single-column specification doc with GitHub links, internal decision references, and technical agent diagrams rather than a warm consumer trust page.
2. **Double sticky header chrome:** A full-width bordered top bar plus a second bordered sticky section bar eats ~110 px above the headline and clips `"Evaluat"` on `390 px` mobile.
3. **Wall of stacked boxes:** 17 vertical data-source boxes and 6 stacked rule boxes create long, repetitive scrolling with no visual product craft or destination warmth.
4. **No product preview:** Travellers cannot see how Layover actually labels fares, weather, and comparisons before starting a trip.

## 2. Proposed direction (v7)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), primary navigation (`Plan | Explore`), and brand-mark rules from [Design Direction](../../design-direction.md), shaped through seven iterations with the owner into a crisp, visual consumer product page:

- **Frameless Consumer Header (`390`, `768`, `1440 px`):**
  - Production S3 suitcase logo (full lockup at `>= 640 px`, compact mark at `390 px`), `Plan | Explore` segmented switcher (`>= 640 px`), and one monochrome primary **`+ Plan a trip`** pill. Zero GitHub links anywhere on the page.
- **Row 1 — Asymmetric Hero Split (`>= 1024 px`; stacked below):**
  - Left: `Source Serif 4` headline (`52 px` desktop / `34 px` mobile) **"Plan a trip with figures you can actually check."**, concise plain-English lead, and 3 inline metadata dots (`UK breaks & abroad`, `17 licensed sources`, `Sandbox booking only`).
  - Right: Rounded (`22 px`) sunlit OpenFreeMap Liberty map (`shared-1440.jpg`) with `Sample data, not real` badge, unobstructed `© OpenMapTiles · © OpenStreetMap` credit, and a frosted floating Layover fact ledger (`Flights (MAN → LIS) £96 · Cached, 3 days old · Travelpayouts` and `Weather in May 22°C / 14°C · Live · Open-Meteo`).
- **Row 2 — Visual Comparison Showcase (`>= 1024 px` side-by-side; stacked below):**
  - Left: Warm sunlit Lisbon Alfama photo (`lisbon.jpg`, `Photo: João Reguengos / Unsplash`, `Sample data, not real`) with a frosted floating 3-place comparison strip (`Lisbon about £780 · Cached, 3 to 4 days old · Travelpayouts & Wikivoyage`, `Valencia about £390 · Stay Not known · Cached, 1 to 2 days old · Travelpayouts & Wikivoyage`, `Valletta about £900 · Cached, 6 to 9 days old · Travelpayouts & Wikivoyage`).
  - Right: Plain-language explanation of confirming the brief before searching, tested-code maths, and `"Not known"` instead of `£0`, with 3 tactile status pills (`Live`, `Cached, with age`, `Not known (never £0)`).
- **Closing Trust, Data Sources & CTA Band:**
  - **Six promises** as scannable pills (`No invented facts`, `Freshness on every figure`, `Maths done in code`, `Missing is never £0`, `No scraping`, `Official FCDO links`) beside an on-page expandable **`See all 17 data sources & licences ⌄`** (`<details>`) drawer (keeping all 17 sources, what each gives, and their terms checked 19 Nov 2026 accessible inside Layover without sending travellers to GitHub).
  - Open closing bar: **"Ready for your next break?"** with `Explore places` and **`+ Start planning`** pills, above the honest footer line: *"No evaluation results yet. Booking runs in sandbox mode only (no real booking or payment)."* *(Changed 26 Dec 2026: the footer now reads "Layover's evaluation results are not shown here yet.", because an evaluation has run; and the page now says "confirm your brief before Layover plans your trip", because questions and a chosen place are looked up at once.)*
- **Copy rule (owner 13 Dec 2026):** No em-dashes (`—`) in traveller-facing copy; use clean full stops, commas, or colons.

## 3. Matched Before vs. Proposed (v7) renders

| Viewport & Theme | Before (live `/how-it-works` on `main`) | Proposed (v7) |
| --- | --- | --- |
| **1440 px — Dark** | ![Before 1440 Dark](assets/before-1440-dark.webp) | ![After 1440 Dark](assets/after-1440-dark.webp) |
| **1440 px — Light** | ![Before 1440 Light](assets/before-1440-light.webp) | ![After 1440 Light](assets/after-1440-light.webp) |
| **768 px — Dark** | ![Before 768 Dark](assets/before-768-dark.webp) | ![After 768 Dark](assets/after-768-dark.webp) |
| **768 px — Light** | ![Before 768 Light](assets/before-768-light.webp) | ![After 768 Light](assets/after-768-light.webp) |
| **390 px — Dark** | ![Before 390 Dark](assets/before-390-dark.webp) | ![After 390 Dark](assets/after-390-dark.webp) |
| **390 px — Light** | ![Before 390 Light](assets/before-390-light.webp) | ![After 390 Light](assets/after-390-light.webp) |

## 4. Verification & guardrails

- **Playwright geometry assertions (all 6 After renders):**
  - `scrollWidth <= innerWidth` (zero horizontal overflow on `390`, `768`, `1440 px`).
  - Exact container left gutters: `16 px` (`390 px`), `24 px` (`768 px`), centered `1200 px` container with `32 px` padding (`152 px` left edge at `1440 px`) using `padding-inline`.
  - Every interactive link, pill, and `<summary>` control meets `>= 44 × 44 px` target size.
  - Self-hosted `Source Serif 4` and `Source Sans 3` WOFF2 fonts loaded and verified.
- **Direct visual inspection:** Inspected exported WebPs across desktop, tablet, and mobile in both themes; fixed `.photo-scrim` stacking so `Sample data, not real` anchors cleanly at top-left, added a dark translucent pill behind `Photo: João Reguengos / Unsplash` for legibility, and stripped every em-dash from visible copy.
- **Implementation guardrails:**
  - Preserve the exact production S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` untouched.
  - Keep all 17 data sources (`frontend/src/app/how-it-works/content.ts`) rendered inside the on-page `<details>` drawer with exact provider links, `Gives`, and `Terms` (checked 19 Nov 2026), and keep `"No evaluation results yet"` honest until real evaluations exist. *(Changed 26 Dec 2026: the footer now reads "Layover's evaluation results are not shown here yet.", because an evaluation has run; and the page now says "confirm your brief before Layover plans your trip", because questions and a chosen place are looked up at once.)*
  - No GitHub links on `/how-it-works`, and no em-dashes (`—`) in traveller copy.
  - Calm CSS hover/focus transitions (`150 ms`–`200 ms`), disabled under `prefers-reduced-motion: reduce`.
