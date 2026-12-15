# Design direction: Layover (Round-inspired visual elevation)

Status: **Approved (Pages 1–6 & 3b locked in, 13 Dec 2026)**. This shared document accumulates every locked-in visual rule as each page is approved in the page-by-page design review.

> **Decision note:** Replacing the approved Harbour colour tokens (`docs/design/tokens.css`, `docs/design/brief.md`) with this full palette rethink is recorded in the decision register ([docs/decisions/README.md](../decisions/README.md#register), 13 Dec 2026, superseding the 19 Nov 2026 Harbour palette choice). Updating `tokens.css` and application code is tracked in [#297](https://github.com/olaheavy-dev/layover/issues/297).

## 1. Visual philosophy

**Editorial studio framing a sunlit map.**

Inspired by [Round](https://roundplaces.com/) while keeping Layover's stricter product integrity rules (decision 0011: visible source and age labels, no discount badges or crossed-out prices, honest `Not known` states, WCAG 2.2 AA across both themes, and full mobile map access):

- **Calm, matte utility chrome** holds the conversation and trip controls, letting **OpenFreeMap Liberty** (bright, sunlit daylight cartography in both themes) and **real place photography** carry the warmth and colour.
- **High-contrast monochrome primary actions:** crisp obsidian ink (`#141416`) pills in light mode and crisp studio white (`#FFFFFF`) pills in dark mode — unmistakable primary hierarchy without noisy multi-colour buttons.
- **Warm sunlit ochre/gold marker (`--color-highlight`):** reserved for small visual markers (the suitcase sun sticker, active map pin ring, current-section indicator) — never for text and never as the sole cue.
- **Tactile framed viewport:** on desktop (`>= 1280 px`), the map sits inside an inset rounded frame (`18 px` radius, `12 px` outer studio margin) beside the chat column, with the floating trip panel (`26rem` wide) inset cleanly inside the map's left edge.

## 2. Colour tokens ("Studio & Map")

Every text and status token is verified at `>= 4.5:1` on all three surface backgrounds (`primary`, `secondary`, `tertiary`), and every control border, focus ring, and chart mark at `>= 3.0:1` (WCAG 2.2 AA, matching `tools/check_contrast.py`).

| Token | Light ("Warm Gallery Paper") | Dark ("Matte Studio") | Role |
| --- | --- | --- | --- |
| `--color-bg-primary` | `#F5F4F0` | `#111113` | Studio frame, page canvas, map surround |
| `--color-bg-secondary` | `#FFFFFF` | `#1A1A1E` | Composer card, floating trip drawer, elevated cards |
| `--color-bg-tertiary` | `#ECEAE4` | `#25252B` | Tactile prompt pills, chips, subtle inset fills |
| `--color-bg-inverse` | `#141416` | `#F5F5F7` | Inverse surfaces and tooltips |
| `--color-text-primary` | `#141416` | `#F5F5F7` | Headings, primary copy, figures |
| `--color-text-secondary` | `#57565C` | `#A1A1AA` | Supporting copy, metadata, `Cached` / `Not known` labels |
| `--color-text-disabled` | `#8E8D94` | `#63636B` | Disabled controls only |
| `--color-text-inverse` | `#FFFFFF` | `#111113` | Text on inverse surfaces |
| `--color-text-link` | `#164E8A` | `#7CC0FF` | Inline links and source links |
| `--color-border-primary` | `#E4E2DC` | `#2C2C33` | Hairline dividers and card rims |
| `--color-border-control` | `#76757C` | `#7D7D87` | Input and secondary control borders (`>= 3:1`) |
| `--color-border-focus` | `#141416` | `#F5F5F7` | Keyboard focus ring (`>= 3:1`) |
| `--color-accent-primary` | `#141416` | `#FFFFFF` | Primary CTA pills (Send, Choose, Approve) |
| `--color-accent-primary-hover` | `#2A2A2F` | `#E4E4E7` | Primary CTA hover |
| `--color-accent-primary-active` | `#3A3A40` | `#D4D4D8` | Primary CTA pressed |
| `--color-text-on-accent` | `#FFFFFF` | `#111113` | Text/icon inside primary CTA |
| `--color-highlight` | `#D97706` | `#EAB308` | Small markers only (sun sticker, active pin ring) |
| `--color-status-warning` | `#9A4310` | `#F5A665` | `Fallback`, `Unavailable`, widget errors |
| `--color-status-live` | `#141416` | `#F5F5F7` | `Live` source label (with filled dot) |
| `--color-status-cached` | `#57565C` | `#A1A1AA` | `Cached` source label (with half-filled dot) |
| `--color-status-not-known` | `#57565C` | `#A1A1AA` | `Not known` italic label (with empty dot) |
| `--color-status-info` | `#164E8A` | `#7CC0FF` | Informational accents |
| `--color-chart-1` | `#141416` | `#F5F5F7` | Climate chart primary series (line) |
| `--color-chart-2` | `#3B82C4` | `#7CC0FF` | Climate chart secondary series (bars) |
| `--logo-ink` | `#141416` | `#F5F5F7` | Suitcase character body and "Layover" wordmark |
| `--logo-sun` | `#D97706` | `#EAB308` | Suitcase sun sticker |

## 3. Typography

Self-hosted variable WOFF2 files (zero external font requests; committed in `frontend/src/fonts/`):

- **Display & editorial headlines:** `Source Serif 4` (`--font-family-display`), weight `500`–`600`, tight tracking (`-0.02em`), line-height `1.12`. Used for the welcome prompt headline (`42 px` desktop / `32 px` mobile), page titles, place names, and key editorial figures.
- **UI, prose & tabular figures:** `Source Sans 3` (`--font-family-body`), weights `400`, `500`, `600`, with `font-variant-numeric: tabular-nums` on every price, date, and count.

## 4. Layout, gutters, and targets

- **Desktop split (`>= 1280 px`, reference `1440 px`):** Left studio chat column (`552 px` on `/`; each page's review sets its own width, for example `416 px` on the working trip) + right inset rounded map viewport (`18 px` border-radius, `12 px` padding on top/right/bottom inside the `bg-primary` studio shell). No heavy full-bleed hairline box separating top bar from workspace — the top bar blends seamlessly into the studio frame.
- **Tablet (`768 px`) & Mobile (`390 px`) (`< 1280 px`):**
  - Clean `16 px` horizontal outer gutters on `390 px` and `24 px` on `768 px` (always using `padding-inline`, never overriding with `padding: top 0 bottom`).
  - Welcome (`/`) focuses cleanly on the centered editorial prompt, multi-line composer, 4 quick-prompt pills, and a compact framed map preview/honesty strip at the bottom (no dead empty "Trip" tab before a trip exists).
  - Working trip (`/trip/[tripId]`) keeps the approved **Chat / Trip segmented switcher + peek/half/full map sheet** so mobile stays genuinely map-first.
- **Interactive targets:** every button, pill, link, and input control is at least `44 × 44 px` (`--target-min: 2.75rem`).
- **Primary navigation (locked in with Page 1 v2):**
  - Clean 2-item segmented pill switcher (`Plan` | `Explore`) in the top header across `390`, `768`, and `1440 px` (`>= 44 px` targets, zero overlapping bottom dock). On `390 px`, `How it works` compacts to a `44 × 44 px` circular `?` pill.
- **On-tap `Near me` (locked in with Page 1 v2):**
  - Tactile `Near me` pill (`LocateFixed` icon, `>= 44 px` target) inside the composer footer; requests location only on tap, resolves nearest town on-device, and sends only the town name (requires updating `Permissions-Policy` in `frontend/next.config.ts` and a privacy notice line per #48).
- **Working trip shell (locked in with Page 2 v1):**
  - Desktop (`>= 1280 px`): 3-column composition — `416 px` left studio chat column (integrated header with `Plan | Explore` + `+`, collapsible AI tool-trace rows, source-labelled replies, 1-tap follow-up pills, sticky composer) + inset rounded OpenFreeMap Liberty map viewport + inset floating `416 px` (`26rem`) trip drawer (`×` hides details to show full map + floating `Open your trip` pill).
  - Mobile & tablet (`< 1280 px`): clean two-item top bar + `Chat | Trip` segmented switcher; Trip tab opens at **Half** height over the sunlit map with draggable **Peek** (`Lisbon, May · Open your trip ^` bar) and **Full** heights; map credit always sits unobstructed above the sheet edge.
  - Inside the trip panel/sheet: slim folded `Brief` and `Compare` strips, destination hero photo with credit, scannable one-figure **fact rows** with visible source/age labels, and a **Dining & events → Explore** bridge card. On UK trips (decision 0022), omit the FCDO foreign travel advice row and show UK regional bank holidays (#245).
- **Shared trip dossier (locked in with Page 3 v1):**
  - Frameless studio header with production S3 logo, `Shared trip · as of {date}` badge, quiet `How it works` pill (`?` on `390 px`), and one monochrome primary **`+ Plan your own trip`** CTA (no duplicate CTA).
  - Editorial split hero masthead (`>= 640 px` side-by-side; stacked on `390 px`): destination hero photo with full frozen provenance + sunlit OpenFreeMap Liberty map showing hotel and Day 1 route with `Explore {Place} ↗` and unobstructed map attribution.
  - Frozen notice + privacy-clean brief strip (strictly omitting budget, traveller count, and `"under/over budget"` lines unless `include_budget_and_travellers` is true).
  - Sticky section-jump index (`{Place} · Stay · Days · Compare`) over a two-column desktop dossier (`>= 1024 px`; single column below) with every figure carrying `"as of {date}"` and mobile fact rows stacked vertically for readability.
- **Inline chat widgets (locked in with Chat Widgets v1):**
  - Shared `16 px` rounded cards (`#FFFFFF` light / `#1A1A1E` dark), `1 px` hairline borders, uppercase kickers, `Source Serif 4` titles, monochrome pill primary CTAs (`Confirm brief`, `Approve`) + outline secondary pills (`Edit brief`, `Decline`, `+ Add to trip`), tactile `11 px` rounded `Choices` rows (`>= 44 px`), calm tinted notice pills (`Sandbox`, `Web search`, `Not known`), and flex-start aligned source footers.
- **How Layover works consumer explainer (locked in with Page 4 v7):**
  - Pure consumer product tone: zero GitHub links, zero engineering/agent jargon on-page, and no em-dashes (`—`) in traveller copy.
  - Asymmetric Hero Split (headline + sunlit map with frosted floating fact ledger) + visual comparison showcase (Lisbon photo + floating 3-place comparison strip) above a tight closing band (6 promise pills + on-page expandable `See all 17 data sources & licences` `<details>` drawer + `Explore places` / `+ Start planning` CTAs + honest `"No evaluation results yet"` line).
- **Recovery, edge & loading states (locked in with Page 5 v1):**
  - Bespoke true-alpha transparent editorial illustrations (`lost-link.webp` for `404`, `paused-journey.webp` for `Error` / `GlobalError` / `LimitReached`) floated directly on surfaces with zero inner boxes and verified halo-free on both themes.
  - `44 × 44 px` minimum pill CTAs across all recovery screens (fixing `ErrorMessage`'s `Try again` target), and unified exact-height zero-CLS shimmer skeletons that switch to static tones under `prefers-reduced-motion: reduce`.
- **Explore a destination (locked in with Page 6 v1):**
  - Reuses the Studio & Map frame (`472 px` left browse rail + inset rounded OpenFreeMap Liberty map on `>= 1280 px`; map + Peek/Half/Full bottom sheet on `< 1280 px`) with the `Plan | Explore` switcher (`Explore` active), search + on-tap `Near me` pill, `All / Events / Dining / Sights` filters, date picker, and `Plan a trip →` bridge CTA.
  - Ticketmaster Discovery events show price range only when present (otherwise `Price: Not known`), OpenStreetMap dining/sights show `Not known` for untagged hours or diet with zero star ratings, UK venues show text-only Food Standards Agency ratings (`FHRS` / `FHIS`) strictly via `fhrs:id` with separate provenance lines and Open Government Licence attribution, and partial-source failures show a calm warning banner while keeping working sources visible.
- **Icons & illustrations (locked in with Page 1):**
  - Keep **Lucide** (`lucide-react` 1.77.0) as the sole icon set (`Sun`, `ShieldAlert`, `MapPin`, `Plane`, `LocateFixed`, `CircleHelp`, `ArrowUp`).
  - Do not place competing illustrations on map-hero screens (`/` and `/trip/[tripId]`); reserve bespoke transparent editorial illustrations for map-free recovery and edge states (Page 5: `404`, `error`, `global-error`, `LimitReached`). The one exception is the limit-reached notice: once build step 7 wires it in, it shows its small spot art on `/` and `/trip/[tripId]` (owner's approval of Page 5, 13 Dec 2026).
- **Motion (locked in with Page 1):**
  - Calm, CSS-only micro-motion (`150 ms`–`250 ms`, `cubic-bezier(0.2, 0.8, 0.2, 1)`): composer focus elevation (`200 ms`), prompt pill hover and circular send-button press (`scale(0.97)`, `150 ms`), and floating map card settle (`250 ms` fade + `6 px` rise).
  - Strictly disabled under `prefers-reduced-motion: reduce`.

## 5. Brand mark guardrail

- **Preserve the production S3 suitcase character SVG untouched** (`frontend/src/components/layout/Logo.tsx`).
- The redesign updates only its CSS variables (`--logo-ink` and `--logo-sun`) so the friendly tilted suitcase and hand-drawn "Layover" wordmark sit crisply on both Warm Gallery Paper and Matte Studio surfaces.

## 6. Product integrity invariants (non-negotiable)

- Every outside figure shows its visible source and age (`Live`, `Cached, X days old`, `Fallback`, `Unavailable`, or `Not known`).
- Never show crossed-out prices, `"% off"` discount badges, countdown timers, or `0` for missing data.
- Map images and live tiles always carry the `© OpenMapTiles © OpenStreetMap contributors` credit, never obscured by panels or sheets.

## 7. Page review log

| # | Page / Scope | Route | Status | Review doc |
| --- | --- | --- | --- | --- |
| 1 | Welcome & new trip | `/` | **Approved (v2, 13 Dec 2026)** | [welcome/review.md](reviews/welcome/review.md) |
| 2 | Working trip (chat + map-first panel & sheet) | `/trip/[tripId]` | **Approved (v1, 13 Dec 2026)** | [working-trip/review.md](reviews/working-trip/review.md) |
| 3 | Shared trip (frozen read-only canvas) | `/s/[shareId]` | **Approved (v1, 13 Dec 2026)** | [shared-trip/review.md](reviews/shared-trip/review.md) |
| 3b | Inline chat widgets (`Choices`, `BriefSummary`, `BookingApproval`, `WebResults`, side answers, `NotKnown`, `Unavailable`) | `/trip/[tripId]` chat stream | **Approved (v1, 13 Dec 2026)** | [chat-widgets/review.md](reviews/chat-widgets/review.md) |
| 4 | How Layover works | `/how-it-works` | **Approved (v7, 13 Dec 2026)** | [how-it-works/review.md](reviews/how-it-works/review.md) |
| 5 | Recovery, edge & loading states | `404`, `error`, `global-error`, `LimitReached`, skeletons | **Approved (v1, 13 Dec 2026)** | [recovery/review.md](reviews/recovery/review.md) |
| 6 | Explore a destination (events, dining, sights on the map) | `/explore`, `/explore/[place]` | **Approved (v1, 13 Dec 2026)** | [explore/review.md](reviews/explore/review.md) |
