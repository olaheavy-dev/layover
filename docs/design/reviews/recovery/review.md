# Page 5 Design Review: Recovery, Edge & Loading States

- **Version:** v1 (Approved)
- **Status:** **Approved by owner** (13 Dec 2026 — *"approved"*)
- **Scope:** `404` (`frontend/src/app/not-found.tsx`), `error` / `global-error` (`error.tsx`, `global-error.tsx`, `error-message.tsx`), `LimitReached` (`frontend/src/components/LimitReached.tsx`), unified zero-CLS loading skeletons (`WidgetParts.tsx`), and two bespoke transparent editorial illustrations
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/this-link-does-not-exist` (`404`) and inspection of `error-message.tsx` and `LimitReached.tsx` on `main` (`0f595c3`) surfaced four clear gaps:

1. **Stark text blocks in empty voids:** `404` and `Error` strand small left-aligned text in a large flat navy/grey canvas with zero visual warmth or brand identity.
2. **Sub-44 px touch target on `ErrorMessage`:** The `Try again` button in `frontend/src/app/error-message.tsx` uses `py-2` (~40 px height), falling short of the `44 × 44 px` target minimum.
3. **Boxy blue CTAs and bordered header chrome:** Legacy rectangular blue buttons clash with the monochrome Studio & Map pill grammar.
4. **No unified zero-CLS loading grammar:** Streaming trip rows, comparison cards, and tool-trace steps need exact-height skeletons that switch to static tones under `prefers-reduced-motion: reduce`.

## 2. Proposed direction (v1)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), primary navigation (`Plan | Explore`), and brand-mark rules from [Design Direction](../../design-direction.md):

- **Two bespoke transparent editorial illustrations (true-alpha WebP, halo-free on both `#F5F4F0` Light and `#111113` Dark):**
  - [lost-link.webp](assets/lost-link.webp): vintage brass compass, luggage tag cord, and folded paper map corner, floated directly on the `404` canvas with zero inner box.
  - [paused-journey.webp](assets/paused-journey.webp): resting vintage amber suitcase beside a steaming ceramic coffee cup, floated on `error.tsx`, `global-error.tsx`, and `LimitReached.tsx`.
- **`404 / Link not found` (`not-found.tsx`):**
  - Frameless Studio header (S3 suitcase logo, `Plan | Explore` switcher at `>= 640 px`, quiet `How it works` pill).
  - Centered editorial composition: `lost-link.webp` illustration, amber kicker `LINK NOT FOUND`, `Source Serif 4` heading **"This link does not work"**, exact privacy-preserving copy (*"The address may be wrong, or the link may no longer work. Check that you copied all of it."* — never states whether a trip existed or any expiry time), monochrome **`+ Plan a new trip`** pill (`>= 44 px`), and outline **`How Layover works`** pill.
- **`Error / Global Error` (`error.tsx`, `global-error.tsx`, `error-message.tsx`):**
  - Floating `paused-journey.webp` illustration, **"Something went wrong"**, exact copy hiding raw error details, optional monospace `Reference: {digest}` pill, monochrome **`Try again`** pill (`>= 44 px`), and **`Back to Layover`** outline pill.
- **`LimitReached` (`LimitReached.tsx`):**
  - Calm inline status card on `/` and `/trip/[tripId]` pairing `paused-journey.webp` spot art with exact approved copy (*"You have reached the limit for planning. Layover limits how much each visitor can plan. You can plan again when the limit resets, later on. Your trip is still here. You can read it and share it."*), never blocking read/share actions and never stating an unset quota number.
- **Unified zero-CLS loading skeletons:**
  - Exact-height shimmer placeholders for trip fact rows, comparison place cards, and chat tool-trace pills (`Checking fares and weather...`), switching to calm static tones under `prefers-reduced-motion: reduce`.
  - Build note: the chat pill says "Layover is answering…", not "Checking fares and weather...", per the owner's answer to Q2 on 14 Dec 2026 (pages 4 to 6 plan, "Questions for the owner").

## 3. Matched Before vs. Proposed (v1) renders

### `404 / Link not found`

| Viewport & Theme | Before (live `main`) | Proposed (v1) |
| --- | --- | --- |
| **1440 px — Dark** | ![Before 1440 Dark](assets/before-1440-dark.webp) | ![After 1440 Dark](assets/after-1440-dark.webp) |
| **1440 px — Light** | ![Before 1440 Light](assets/before-1440-light.webp) | ![After 1440 Light](assets/after-1440-light.webp) |
| **768 px — Dark** | ![Before 768 Dark](assets/before-768-dark.webp) | ![After 768 Dark](assets/after-768-dark.webp) |
| **768 px — Light** | ![Before 768 Light](assets/before-768-light.webp) | ![After 768 Light](assets/after-768-light.webp) |
| **390 px — Dark** | ![Before 390 Dark](assets/before-390-dark.webp) | ![After 390 Dark](assets/after-390-dark.webp) |
| **390 px — Light** | ![Before 390 Light](assets/before-390-light.webp) | ![After 390 Light](assets/after-390-light.webp) |

### `Error`, `LimitReached`, and Zero-CLS Skeletons (`1440 px`)

| Theme | Proposed System Sheet (v1) |
| --- | --- |
| **Dark (`1440 px`)** | ![Recovery States Dark](assets/after-states-1440-dark.webp) |
| **Light (`1440 px`)** | ![Recovery States Light](assets/after-states-1440-light.webp) |

## 4. Verification & guardrails

- **Playwright geometry assertions (all 8 After renders):**
  - `scrollWidth <= innerWidth` (zero horizontal overflow on `390`, `768`, `1440 px`).
  - Exact container left gutters: `16 px` (`390 px`), `24 px` (`768 px`), `152 px` (`1440 px` `404` shell) / `92 px` (`1440 px` states sheet) using `padding-inline`.
  - Every interactive button and link meets `>= 44 × 44 px` target size.
  - Self-hosted `Source Serif 4` and `Source Sans 3` WOFF2 fonts loaded and verified.
- **Direct visual inspection:** Inspected both transparent WebP cutouts (`lost-link.webp` and `paused-journey.webp`) directly on `#F5F4F0` Light and `#111113` Dark surfaces to confirm zero white halos and crisp interior gap transparency.
- **Implementation guardrails:**
  - Preserve the exact production S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` untouched.
  - Bundle `lost-link.webp` and `paused-journey.webp` cleanly (e.g. `frontend/public/illustrations/`), keeping alt text descriptive and clear, and floating illustrations directly on surfaces without inner boxes.
  - Keep `404` privacy wording, `ErrorMessage` digest-only wording (never raw error messages), `LimitReached` no-quota wording, and zero em-dashes in traveller copy.
  - Shimmer animations must switch to static tones under `prefers-reduced-motion: reduce`.
