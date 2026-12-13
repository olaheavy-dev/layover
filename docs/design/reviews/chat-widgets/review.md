# Inline Chat Widgets Design Review — Studio & Map v1

- **Version:** v1 (Approved)
- **Status:** **Approved by owner** (13 Dec 2026 — *"APPROVED"*)
- **Scope:** Interactive widgets rendered inside the `416 px` desktop chat column and mobile **Chat** tab on `/trip/[tripId]` (supports [#302](https://github.com/olaheavy-dev/layover/issues/302); live baseline captured from `/dev/widgets`)
- **Shared direction:** [Design Direction](../../design-direction.md) ("Studio & Map", Round-inspired full palette rethink across both themes)

## 1. Baseline diagnosis (Before)

Live captures of `/dev/widgets` on `main` (`b9c3128`) at `390`, `768`, and `1440 px` in light and dark mode surfaced five visual gaps across the inline chat widgets:

1. **Cold slate/navy surfaces and boxy CTAs:** Cards sit on flat navy/grey panels with heavy rectangular blue `Confirm brief` and `Approve` buttons that clash with the Studio & Map direction.
2. **Flat visual weight in `Choices`:** Every option row looks identical with sharp `rounded-md` borders and low tactile separation.
3. **Awkward notice ordering in `BookingApproval`:** The `"Sandbox: no real booking or payment"` banner sits above the eyebrow, competing with the card title and summary rows.
4. **Tight quote hierarchy in `WebResults`:** Little breathing room between the unverified-search notice, links, and blockquotes.
5. **Understated side-answer and `Not known` states:** Side-answer metrics (`TimeDifference`) lack serif emphasis, and `Not known` / `Unavailable` states blend into regular text blocks.

## 2. Proposed direction (v1)

Inherits all tokens, typography (`Source Serif 4` + `Source Sans 3`), and guardrails from [Design Direction](../../design-direction.md), giving the coding agent exact visual targets for each inline chat widget:

- **Shared widget frame:** `16 px` rounded surfaces (`#FFFFFF` light / `#1A1A1E` dark), `1 px` hairline borders, subtle elevation, uppercase kickers, `Source Serif 4` titles, and hairline source footers (`Live`/`Cached` dot aligned with the first line of wrapped text).
- **`Choices` ("Choose one"):** Tactile `11 px` rounded full-width buttons (`>= 44 px`), subtle elevated border on the primary group option (`Any London airport`), right chevrons, and `"Nothing is searched until you pick one. Or type your own answer."` (no `"Somewhere else"` button per owner 29 Nov 2026). Source footer: `Cached, 3 days old · Source: OurAirports`.
- **`BriefSummary` ("Your brief"):** Pill-shaped editable chips (`>= 44 px`, subtle pencil icon), monochrome high-contrast **`Confirm brief`** primary pill + outline **`Edit brief`** pill (`>= 44 px`).
- **`BookingApproval` ("Try booking — Sandbox"):** Eyebrow (`WAITING FOR YOUR APPROVAL`) → title (`Try booking`) → calm tinted `Sandbox: no real booking or payment` pill → tabular-numeral key/value summary (`£192 for 2 (Sandbox price, not the real fare)`) → monochrome **`Approve`** + outline **`Decline`** pills → `Live · Source: Duffel sandbox` footer.
- **`WebResults` ("Web results"):** Calm `From a web search, not checked by Layover` pill, generous spacing between left-accented blockquotes, high-contrast underlined links (`#164E8A` light / `#7CC0FF` dark), and `Retrieved 18 Nov 2026 · Source: Tavily web search` footer (no `Live`/`Cached` dot and no `"Add to trip"`, per decision 0011 and 0017).
- **Side-answer card (`TimeDifference` + `"Add to trip"`):** `Source Serif 4` hero value (`Same time as the UK`), concise context line, outline **`+ Add to trip`** pill (`>= 44 px`), helper note (`Adds this card to Lisbon, under “Added from the chat”.`), and `Cached, release of 1 Nov 2026 (sample date) · Source: IANA time zone database` footer.
- **`NotKnownWidget` & `Unavailable` error state:** Calm `Not known` pill with `Why` / `Instead` rows (reinforcing `"never counted as £0"`); WCAG AA amber `Unavailable` status (`#9A3412` light / `#FDBA74` dark) with direct GOV.UK fallback link and `Unavailable · Source: FCDO, gov.uk` footer.

## 3. Matched Before vs. Proposed (v1) renders

| Viewport & Theme | Before (live `/dev/widgets` on `main`) | Proposed (v1) |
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
  - Exact container left gutters: `16 px` (`390 px`), `24 px` (`768 px`), centered `1360 px` container (`72 px` left edge at `1440 px`) using `padding-inline`.
  - Every interactive button and chip control meets `>= 44 × 44 px` target size.
  - Self-hosted `Source Serif 4` and `Source Sans 3` WOFF2 fonts loaded and verified.
- **Direct visual inspection:** Inspected exported WebPs across desktop, tablet, and mobile in both themes; fixed multi-line source-footer dot wrapping (`align-items: flex-start` with `flex-wrap: nowrap`) so status dots stay aligned with the first line of wrapped provenance text.
- **Implementation guardrails:**
  - Preserve the exact production S3 suitcase SVG in `frontend/src/components/layout/Logo.tsx` untouched.
  - Keep every existing widget contract and state invariant intact (`Choices` locking after selection, `BriefSummary` superseded "Earlier version" state, `WebResults` no `"Add to trip"` button, `BookingApproval` sandbox notices and price-changed re-approval).
  - Calm CSS hover/focus transitions (`150 ms`–`200 ms`), disabled under `prefers-reduced-motion: reduce`.
