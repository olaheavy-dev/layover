# Page 1 Design Review — Welcome & New Trip (`/`)

- **Version:** v2 (Approved — evolves v1 for Explore, Near me, and UK trips)
- **Status:** **Approved by owner** (13 Dec 2026 — *"approved"*; v1 merged in #299)
- **Route:** `/` (`frontend/src/app/page.tsx`)
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/` on `main` (`2c9d352`+) at `390`, `768`, and `1440 px` in light and dark mode surfaced five clear gaps:

1. **Empty 60% desktop void:** The right-hand canvas (`Your trip`) is a blank beige/navy expanse with three lines of small text pinned to the top-left corner — nothing communicates that Layover is a map-first travel planner.
2. **Disconnected composer & entry hierarchy:** The heading `"Where to next?"` and four stacked outline buttons sit cramped at the top-left while the input bar sits isolated at the bottom edge of the viewport, leaving a large dead gap in between on all three viewports.
3. **Unnecessary empty "Trip" tab on `/` (`< 1280 px`):** Before a trip exists, showing a full-width `Chat | Trip` tab bar where `Trip` contains only empty placeholder copy adds chrome without value.
4. **Utilitarian wireframe styling:** Thin grey/blue borders, underlined default link text (`How it works`), and flat navy dark mode feel like a wireframe rather than an editorial travel product.
5. **Interchangeable first screen:** Covering the logo makes it hard to tell Layover apart from a generic chatbot.

## 2. Proposed direction (v2)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), and guardrails from [Design Direction](../../design-direction.md), and evolves approved v1 for the three new Page 1 requirements in [#296](https://github.com/olaheavy-dev/layover/issues/296) (with [#294](https://github.com/olaheavy-dev/layover/issues/294) folded in):

- **What changed from v1 → v2:**
  1. **Primary navigation (`Plan | Explore`):** Adds a calm 2-item segmented pill switcher (`Plan` active | `Explore` → `/explore`) in the top header across `390`, `768`, and `1440 px` (`>= 44 px` targets, zero overlapping bottom dock). On `390 px`, `How it works` compacts to a `44 × 44 px` circular `?` pill so the header stays balanced.
  - **Owner, 20 Dec 2026:** the Plan | Explore switcher is hidden below 640 px on every page, so it is not drawn at 390 px as this note shows; a phone reaches Explore from a link in the page (#389).
  2. **On-tap `Near me` composer chip:** Adds a tactile `Near me` pill (`LocateFixed` icon, `>= 44 px` target) inside the composer's bottom bar with `"Nearest town only, on tap"` helper text on tablet/desktop (asks for location only on tap, resolves nearest town on-device, sends only the town name; requires allowing geolocation in `Permissions-Policy` in `frontend/next.config.ts` and a privacy notice line per #48). Moves the honesty caption (`Every figure shows its source and age · No account needed`) directly beneath the composer.
  3. **UK-inclusive copy & prompt (decision 0022):** Updates the subline and placeholder to `"Describe a trip in the UK or abroad…"` (making no promise of UK trains or coaches), swaps `"Three days in Porto"` for `"A weekend in Edinburgh, food and sights"`, and updates the map card copy to mention UK and abroad trips plus events and Explore.

- **Desktop (`>= 1280 px`, 40 / 60 Studio + Sunlit Map):**
  - Left studio column (`552 px`, matte `#111113` dark / warm gallery paper `#F5F4F0` light) integrates the top bar seamlessly (exact S3 suitcase logo with sunlit ochre/gold sticker, `Plan | Explore` switcher, and `How it works` pill).
  - Vertically centered editorial focal stack: `Where to next?` (`Source Serif 4`, `42 px`), UK + abroad subline, elevated multi-line prompt composer with `Near me` chip and monochrome circular `↑` Send CTA (`#141416` light / `#FFFFFF` dark), inline honesty caption underneath, and the four example prompts in a 2×2 tactile pill grid with Lucide icons.
  - Right inset sunlit **OpenFreeMap Liberty** map viewport (`18 px` rounded corners, `12 px` studio surround) showing the UK and Europe, with a frosted floating summary card at bottom-left (`Your trip builds on the map`, the `Live` / `Cached` / `Not known` dot legend, and `How Layover works →`) and a crisp attribution pill (`© OpenMapTiles · © OpenStreetMap contributors`) at bottom-right.
- **Tablet (`768 px`) & Mobile (`390 px`, `< 1280 px`):**
  - Clean frameless header (full lockup at `768 px`, compact suitcase mark at `390 px`, `Plan | Explore` switcher centered, `How it works` pill/icon on right — all `>= 44 × 44 px`).
  - Drops the empty `Trip` tab on `/` (the `Chat | Trip` switcher + peek/half/full map sheet belongs on `/trip/[tripId]` once a trip exists).
  - Centers the editorial prompt, multi-line composer with `Near me` chip, honesty caption, and 4 tactile quick-prompt pills (2×2 grid on tablet, single stack on phone), anchored by a compact rounded Liberty map preview card on a WCAG-safe dark bottom scrim.

## 3. Matched Before vs. Proposed (v2) renders

| Viewport & Theme | Before (live `main`) | Proposed (v2) |
| --- | --- | --- |
| **1440 px — Light** | ![Before 1440 Light](assets/before-1440-light.webp) | ![After 1440 Light](assets/after-1440-light.webp) |
| **1440 px — Dark** | ![Before 1440 Dark](assets/before-1440-dark.webp) | ![After 1440 Dark](assets/after-1440-dark.webp) |
| **768 px — Light** | ![Before 768 Light](assets/before-768-light.webp) | ![After 768 Light](assets/after-768-light.webp) |
| **768 px — Dark** | ![Before 768 Dark](assets/before-768-dark.webp) | ![After 768 Dark](assets/after-768-dark.webp) |
| **390 px — Light** | ![Before 390 Light](assets/before-390-light.webp) | ![After 390 Light](assets/after-390-light.webp) |
| **390 px — Dark** | ![Before 390 Dark](assets/before-390-dark.webp) | ![After 390 Dark](assets/after-390-dark.webp) |

## 4. Verification & guardrails

- **Contrast (WCAG 2.2 AA):** All Studio & Map light and dark colour tokens verified at `>= 4.5:1` (text/status) and `>= 3.0:1` (control borders, focus ring, chart series) across all three surface backgrounds.
- **Playwright geometry assertions (all 6 renders):**
  - `scrollWidth <= innerWidth` (zero horizontal overflow on `390`, `768`, `1440 px`).
  - Exact container left gutters: `16 px` (`390 px`), `24 px` (`768 px`), `28 px` (`1440 px`) using `padding-inline`.
  - Every visible link and button meets `>= 44 × 44 px` target size.
  - Self-hosted `Source Serif 4` and `Source Sans 3` WOFF2 fonts loaded and verified.
- **Direct visual inspection:** Inspected all 6 exported WebP files; strengthened the mobile/tablet map preview scrim and adjusted map crop after first pass so white text stays high-contrast over bright map tiles.
- **Icons, illustrations & motion (locked in on 13 Dec 2026):**
  - **Icons:** Lucide only (`Sun`, `ShieldAlert`, `MapPin`, `Plane` for the 4 prompt pills; `CircleHelp` for `How it works`; `ArrowUp` for the circular Send button).
  - **Illustrations:** None on `/` so the sunlit Liberty map remains the unambiguous visual hero; bespoke editorial illustrations are reserved for Page 5 recovery/edge states.
  - **Subtle CSS micro-motion (all disabled under `prefers-reduced-motion: reduce`):**
    - Composer focus: `200 ms` gentle border and shadow lift.
    - Prompt pills & circular Send button: `150 ms` surface shift on hover and `scale(0.97)` on press.
    - Floating map card: `250 ms` soft fade and `6 px` rise on initial load.
- **Implementation guardrails (for the follow-up coding ticket):**
  - Preserve the exact production S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` (update only `--logo-ink` and `--logo-sun` tokens).
  - Keep all four real example prompts from `ChatColumn.tsx`, keyboard navigation, polite `aria-live` log region, and reduced-motion compliance (`prefers-reduced-motion: reduce`).
  - Keep OpenFreeMap attribution visible and unobstructed (`© OpenMapTiles · © OpenStreetMap contributors`).
