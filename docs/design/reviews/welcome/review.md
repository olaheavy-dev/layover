# Page 1 Design Review — Welcome & New Trip (`/`)

- **Version:** v1 (Approved)
- **Status:** **Approved by owner** (13 Dec 2026 — *"Approve Page 1 (Welcome v1) and Studio & Map direction"*)
- **Route:** `/` (`frontend/src/app/page.tsx`)
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/` on `main` (`2c9d352`+) at `390`, `768`, and `1440 px` in light and dark mode surfaced five clear gaps:

1. **Empty 60% desktop void:** The right-hand canvas (`Your trip`) is a blank beige/navy expanse with three lines of small text pinned to the top-left corner — nothing communicates that Layover is a map-first travel planner.
2. **Disconnected composer & entry hierarchy:** The heading `"Where to next?"` and four stacked outline buttons sit cramped at the top-left while the input bar sits isolated at the bottom edge of the viewport, leaving a large dead gap in between on all three viewports.
3. **Unnecessary empty "Trip" tab on `/` (`< 1280 px`):** Before a trip exists, showing a full-width `Chat | Trip` tab bar where `Trip` contains only empty placeholder copy adds chrome without value.
4. **Utilitarian wireframe styling:** Thin grey/blue borders, underlined default link text (`How it works`), and flat navy dark mode feel like a wireframe rather than an editorial travel product.
5. **Interchangeable first screen:** Covering the logo makes it hard to tell Layover apart from a generic chatbot.

## 2. Proposed direction (v1)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), and guardrails from [Design Direction](../../design-direction.md):

- **Desktop (`>= 1280 px`, 40 / 60 Studio + Sunlit Map):**
  - Left studio column (`552 px`, matte `#111113` dark / warm gallery paper `#F5F4F0` light) integrates the top bar seamlessly (exact S3 suitcase logo with sunlit ochre/gold sticker + pill `How it works` link).
  - Vertically centered editorial focal stack: `Where to next?` (`Source Serif 4`, `42 px`), concise plain-English subline, elevated multi-line prompt composer with inline honesty cue (`Every figure shows its source and age`) and high-contrast monochrome circular `↑` Send CTA (`#141416` light / `#FFFFFF` dark), followed by the four real example prompts in a 2×2 tactile pill grid with intent icons.
  - Right inset sunlit **OpenFreeMap Liberty** map viewport (`18 px` rounded corners, `12 px` studio surround) showing the UK and Europe, with a frosted floating summary card at bottom-left (`Your trip builds on the map`, the `Live` / `Cached` / `Not known` dot legend, and `How Layover works →`) and a crisp attribution pill (`© OpenMapTiles · © OpenStreetMap contributors`) at bottom-right.
- **Tablet (`768 px`) & Mobile (`390 px`, `< 1280 px`):**
  - Clean frameless header (full lockup at `768 px`, compact suitcase mark at `390 px`, both `>= 44 × 44 px` tap targets) and `How it works` pill.
  - Drops the empty `Trip` tab on `/` (the `Chat | Trip` switcher + peek/half/full map sheet belongs on `/trip/[tripId]` once a trip exists).
  - Centers the editorial prompt, multi-line composer, and 4 tactile quick-prompt pills (2×2 grid on tablet, single stack on phone), anchored by a compact rounded Liberty map preview card with a WCAG-safe dark bottom scrim so the map-first promise is immediately visible on smaller screens too.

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
