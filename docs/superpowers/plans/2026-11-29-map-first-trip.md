# Map-first trip (design and boards) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Change the approved design and boards so the trip screen opens on a big map, with the trip in a panel over it, as the owner chose in #165.

**Architecture:** Documents and boards only, with no product code.
- **The shared layout** in `docs/design/boards/boards.css` turns every trip screen map-first in one place.
- **Each trip screen** gets one `.trip-map` block holding a committed image of the real Liberty map.
- **The map images** are captured by a hand-run tool in `tools/board_maps/`, and `make check` never runs it.
- **New states** get their own screens and one new board page.
- **The brief, the information architecture and the register** record the owner's choices.

**Tech Stack:** Static HTML and CSS (boards), Python 3 board checks (`tools/check_boards.py`, unittest), Node with the frontend's Playwright (capture tool only), and MapLibre GL JS with OpenFreeMap Liberty (capture tool only).

**Spec:** `docs/superpowers/specs/2026-11-29-map-first-trip-design.md`. The issue and its comments are the record of the owner's answers: #165.

## Global Constraints

- **Breakpoint:** the map-first desktop layout from `80rem` (1280 px). Below it, the Chat and Trip tabs, with the trip in a sheet over the map at half height.
- **The panel** is `26rem` wide, floats over the left of the map, is open at first, and is closed with × ("Close the trip panel"). "Open your trip" opens it again.
- **Map style:** OpenFreeMap Liberty (`https://tiles.openfreemap.org/styles/liberty`), not recoloured, with the layers `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` hidden. The same map is used in both themes.
- **Arc colour:** brand blue `#12436E` (`--color-accent-primary`, light value), in the captures only. The boards never write a colour literal (`check_boards.py`).
- **Every map image shows the credit "© OpenMapTiles © OpenStreetMap contributors"** as text in the page, not only inside the image.
- **The arc's note:** "The line is not the flight path". **The route's caption:** "The line shows the order of the stops, not a walking route". Both are proposed copy for the owner's copy review.
- **Figures** come only from `docs/design/boards/sample-data.md`. A new figure is added there first, with its working. Hotel names start with "Sample", and a hotel's position is marked as not real.
- **Media is registered** in `docs/assets/README.md` before it is committed. Nothing is loaded from outside the repository on a board page.
- **British spelling** and the `simple-english` rules for new docs text. Quoted owner answers are kept exactly as written.
- **No agent attribution** in commits or the PR. Conventional Commits, `docs:` for this branch.

## Review Focus

1. **A trip screen with no map or no credit.** Every screen with `class="workspace"` must have exactly one `.trip-map` with an image, alt text and the credit (Task 2's test).
2. **A width between 1024 and 1279 px.** It must show the tabs and the sheet, not three squeezed columns (Task 4, a visual check at 1024 px).
3. **The panel closed with the keyboard.** Focus must land on "Open your trip", and back on × (Task 4, `screen.js`, checked by hand at 1440 px).
4. **The dark theme.** The Liberty image stays the same, the panel and sheet take the dark tokens, and the credit stays readable (Task 4, the `visual-reviewer` in both themes).
5. **The cheapest-day strip on a phone.** Seven cells at 390 px must fit with no sideways page scroll (Task 6, a visual check at 390 px).

---

### Task 1: Sample data for the map

**Files:**
- Modify: `docs/design/boards/sample-data.md` (new section "Map", after "Days")

**Interfaces:**
- Produces: the section "Map" with these tables. Tasks 3 and 6 read them.
  - "Map positions": name, longitude, latitude, source.
  - "Cheapest each day": date, fare, age.
  - "Map scenes": scene ID, what it shows.

- [ ] **Step 1: Add "Map positions".** Real places come from their Wikidata item's coordinate (P625): give the QID and the date checked.
  - **Airports:** Manchester Airport (MAN), Lisbon Airport, Valencia Airport and Malta International Airport.
  - **Cities:** Lisbon, Valencia, Valletta and Porto (the centre point is the city's item).
  - **Stops:** Castelo de São Jorge, Miradouro de Santa Luzia, Torre de Belém and Mosteiro dos Jerónimos.
  - **Made up:** Sample Hotel Alfama and Sample Hotel Belém each get a made-up position in their area, marked "made up, not a real position".
  - **Not pinned:** "A walk through Alfama" has no single position. It is the "listed but not pinned" example.
- [ ] **Step 2: Add "Cheapest each day".** It is for the dates-given state, with outbound Wed 12 May 2027, MAN to Lisbon, return, per person. The working: 1 May 2027 is a Saturday, so 12 May 2027 is a Wednesday.

  | Date | Fare | Age |
  |---|---|---|
  | Sun 9 May 2027 | £104 | Cached, 2 days old |
  | Mon 10 May 2027 | £112 | Cached, 3 days old |
  | Tue 11 May 2027 | £99 | Cached, 3 days old |
  | Wed 12 May 2027 (chosen) | £96 | Cached, 3 days old (the existing Lisbon fare) |
  | Thu 13 May 2027 | £88 | Cached, 4 days old |
  | Fri 14 May 2027 | Not known (no cached fare) | — |
  | Sat 15 May 2027 | £131 | Cached, 2 days old |

  - The lowest known fare is £88 on Thu 13 May. It is marked "Lowest" because six dates are known (at least two are needed).
  - The ages run from 2 to 4 days.
  - The chosen date stays Wed 12 May: picking a cell never changes the trip dates.
- [ ] **Step 3: Add "Map scenes".** Each ID is the stem of an image file in Task 3. Every scene except `europe` has the home airport MAN.

  | Scene ID | What it shows |
  |---|---|
  | `europe` | The UK and southern Europe, no pins (before any place) |
  | `compare` | Three equal arcs MAN → Lisbon, Valencia, Valletta, with photo pins |
  | `compare-swapped` | Arcs to Lisbon and Valencia, plus Porto with a plain pin (no photo yet) |
  | `lisbon-chosen` | Lisbon solid arc with the plane resting near Lisbon, faint arcs to the other two |
  | `lisbon-city` | Lisbon at city zoom, Lisbon photo pin, no arc |
  | `stay-alfama` | Sample Hotel Alfama icon pin at street zoom |
  | `stay-belem` | Sample Hotel Belém icon pin |
  | `stay-skipped` | Centre pin "Centre of Lisbon" |
  | `day1` | Hotel Alfama → 1 Castelo de São Jorge → 2 Miradouro de Santa Luzia, numbered pins and a route line |
  | `day2` | Hotel Alfama → 1 Torre de Belém → 2 Mosteiro dos Jerónimos |
  | `shared` | `lisbon-city` with the day 1 and day 2 stops, with no hotel pin and no arc |

- [ ] **Step 4: Run `make check`.** Expected: PASS.
- [ ] **Step 5: Commit** `docs: sample positions, fares and scenes for the map-first boards`.

### Task 2: Board check: every trip screen has its map and credit

**Files:**
- Modify: `tools/check_boards.py` (a new function, called from `problems()`)
- Test: `tools/test_check_boards.py`

**Interfaces:**
- Produces: `_trip_map_problems(rel: Path, text: str) -> list[str]`. It is called from `_board_problems` for files under `docs/design/boards/screens/`.

- [ ] **Step 1: Write the failing tests** in the existing test class. Each one builds a temporary screen as the other tests do.

```python
def test_trip_screen_without_trip_map_fails(self) -> None:
    # a screen with class="workspace" and no class="trip-map"
    self.assertIn("has no trip map", self.run_on(SCREEN_NO_MAP))

def test_trip_map_image_without_alt_fails(self) -> None:
    self.assertIn("trip map image has no alt text", self.run_on(SCREEN_MAP_NO_ALT))

def test_trip_map_without_credit_fails(self) -> None:
    # the .trip-map block has no text containing "OpenStreetMap"
    self.assertIn("trip map has no OpenStreetMap credit", self.run_on(SCREEN_MAP_NO_CREDIT))

def test_two_trip_maps_fail(self) -> None:
    self.assertIn("has 2 trip maps", self.run_on(SCREEN_TWO_MAPS))

def test_trip_screen_with_map_alt_and_credit_passes(self) -> None:
    self.assertEqual([], self.run_on(SCREEN_GOOD_MAP))

def test_screen_without_workspace_needs_no_map(self) -> None:
    self.assertEqual([], self.run_on(SCREEN_WELCOME))
```

  `run_on` stands for the helper pattern the file already uses, and the `SCREEN_*` constants are small HTML strings in the test file. The image `src` is `../maps/<scene>-1440.jpg`, and it is registered in the test's temporary register.
- [ ] **Step 2: Run** `python3 -m unittest tools.test_check_boards -v`. Expected: the five new failing-case tests FAIL, and the pass cases may pass already.
- [ ] **Step 3: Implement `_trip_map_problems`.**
  - Use the existing `_parse` page model.
  - Inside an element with class `trip-map`, the only `img` needs a non-empty `alt`, and the text of the block must contain "OpenStreetMap".
  - A screen counts as a trip screen when it contains `class="workspace"` (any class list holding `workspace`).
  - Message formats: `"{rel}: has no trip map"`, `"{rel}: has {n} trip maps"`, `"{rel}: trip map image has no alt text"`, `"{rel}: trip map has no OpenStreetMap credit"`.
- [ ] **Step 4: Run** the tests again. Expected: PASS. `make check` will now FAIL on the 48 current trip screens. That is expected until Task 5. Do not commit a red `main`: this task's commit stays on the branch, and the branch is pushed only after Task 5.
- [ ] **Step 5: Commit** `test: board check requires a map with alt text and credit on trip screens`.

### Task 3: Capture tool and map images

**Files:**
- Create: `tools/board_maps/scene.html` (a page that draws one scene)
- Create: `tools/board_maps/scenes.json` (each scene's camera, pins, arcs and routes, using the positions from Task 1)
- Create: `tools/board_maps/capture.mjs` (Playwright: opens each scene at two sizes and saves a JPEG)
- Create: `tools/board_maps/README.md` (how to run it, and when to recapture)
- Create: `docs/design/boards/maps/<scene>-1440.jpg` and `<scene>-390.jpg` for each scene in Task 1 Step 3
- Modify: `docs/assets/README.md` (a new section "Map images")
- Modify: `docs/references/data-sources.md` (the OpenFreeMap row)
- Modify: `docs/references/third-party.md` (MapLibre GL JS, used by the capture tool, at the version pinned in `scene.html`)

**Interfaces:**
- Consumes: Task 1's positions and scene IDs.
- Produces: the image paths `docs/design/boards/maps/{scene}-{1440|390}.jpg`.
  - **1440 images** are 1056 × 836 px: the map area beside the 24rem chat at 1440 × 900, under the 64 px top bar.
  - **390 images** are 390 × 740 px.

- [ ] **Step 1: Read and record the terms for still images** before committing any image.
  - **OpenStreetMap data:** ODbL. A map image is a "Produced Work", with the credit "© OpenStreetMap contributors" ([copyright](https://www.openstreetmap.org/copyright), [attribution guidelines](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines)).
  - **OpenMapTiles:** the schema's licence and credit ([openmaptiles.org](https://openmaptiles.org/)).
  - **The Liberty style's own licence:** from OpenFreeMap's styles repository, linked from https://openfreemap.org/quick_start/.

  Write the result in the "Map images" section intro, with the date checked. **Stop and ask the owner** if any of these forbids committed still images or needs a credit beyond the one in Global Constraints.
- [ ] **Step 2: Update the OpenFreeMap row** in `data-sources.md`:
  - **The credit:** "© OpenMapTiles", "Data from OpenStreetMap".
  - **Privacy**, from https://openfreemap.org/privacy/ (checked 29 Nov 2026): no IP addresses in the access logs, error and incident logs may hold IP addresses, logs are deleted after 7 days (30 days during an incident), no cookies, and Cloudflare may be used as a CDN.

  Replace "The exact credit names are not confirmed".
- [ ] **Step 3: Write `scene.html`.**
  - It loads `maplibre-gl` from unpkg at one exact version, with a Subresource Integrity `integrity` hash, plus Liberty.
  - On `style.load` it hides the four layers in Global Constraints.
  - It draws, from `scenes.json?scene=<id>&w=<width>`:
    - arcs as quadratic curves in longitude and latitude;
    - the plane at 92% along the chosen arc, pointing along it;
    - photo pins (the existing `docs/design/boards/photos/*.jpg`);
    - numbered stop pins, the hotel icon pin (Lucide `bed`, already registered) and the centre pin;
    - route lines.

  It hides MapLibre's own controls and credit, because the board page shows the credit as text. This file is outside `docs/`, so `check_boards.py` does not scan it. Record that the tool loads one pinned script from a CDN, in its README.
- [ ] **Step 4: Write `capture.mjs`.** It imports Playwright from the frontend's installed `@playwright/test`. For each scene it captures both sizes after the map's `idle` event, as JPEG at quality 82, and fails if any file is over 450 KB. Run it: `node tools/board_maps/capture.mjs`. Expected: 22 files in `docs/design/boards/maps/`.
- [ ] **Step 5: Look at every image.** Check each one for:
  - pins and labels that are readable;
  - arcs that are visible on water and land;
  - no Liberty shop or sight icons;
  - Porto's pin with no photo.

  Fix `scenes.json` and recapture until all 22 pass.
- [ ] **Step 6: Register every image** in "Map images": the file, what it shows, source (OpenFreeMap Liberty, OpenStreetMap data, made with `tools/board_maps`), owner, licence and credit, and date. Add the MapLibre row to `third-party.md` (BSD-3-Clause, docs link for the pinned version).
- [ ] **Step 7: Run** `python3 tools/check_boards.py`. Expected: only Task 2's "has no trip map" messages remain, with no unregistered-media messages.
- [ ] **Step 8: Commit** `docs: map images of the sample trip, with their capture tool and terms`.

### Task 4: Map-first layout in the shared board styles

**Files:**
- Modify: `docs/design/boards/boards.css` (the app frame, the workspace, the canvas as a panel or sheet, `.trip-map`, `.fact-row`)
- Modify: `docs/design/boards/screen.js` (closing and opening the panel, and moving focus)

**Interfaces:**
- Produces the markup contract that Task 5 inserts into every trip screen, as the first child of `.workspace`'s canvas side:

```html
<div class="trip-map" aria-label="Map of your trip">
  <img src="../maps/{scene}-1440.jpg" srcset="../maps/{scene}-390.jpg 390w, ../maps/{scene}-1440.jpg 1056w"
       sizes="(min-width: 80rem) 1056px, 100vw" alt="{what the map shows, from Task 1's scene table}">
  <p class="trip-map__note">{arc note or route caption, when the scene has one}</p>
  <p class="trip-map__credit">© OpenMapTiles © OpenStreetMap contributors</p>
  <button class="btn btn--secondary trip-map__open" type="button" hidden>Open your trip</button>
</div>
```

  The canvas (`main.canvas`) gets `<button class="panel__close" type="button" aria-label="Close the trip panel">×</button>` as its first child.
- Produces `.fact-row`: a one-figure fact as a row, with `.fact-row__label` on the left and `.fact-row__value` (the figure and the source label below it) on the right.

- [ ] **Step 1: Change the app frame breakpoint** from `64rem` to `80rem`.
  - **From `80rem`:** `.workspace` is the chat column plus `minmax(0, 1fr)`. The map side is `position: relative`. `.trip-map` fills it (`object-fit: cover`). `main.canvas` floats over it: absolute, top, left and bottom `var(--space-4)`, `width: 26rem`, `--shadow-lg`, `--border-radius-lg`, scrolling inside.
  - **Below `80rem`:** the tabs stay as now. On the Trip tab, `.trip-map` fills the view, and `main.canvas` is a sheet: absolute at the bottom, `height: 50%`, top corners `--border-radius-lg`, with a 40 × 5 px grab bar from `--color-border-control`.
  - The credit sits above the sheet or panel edge, never under it.
- [ ] **Step 2: Add `[data-panel="closed"]` on `.workspace`.** It hides `main.canvas` and shows `.trip-map__open`. Write `screen.js`:
  - × sets `data-panel="closed"` and focuses `.trip-map__open`.
  - "Open your trip" removes it and focuses `.panel__close`.
  - The panel's open and closed motion uses `--duration-slow` only under `prefers-reduced-motion: no-preference`.
- [ ] **Step 3: Add `.fact-row` styles** with tokens only. The label is `--font-size-sm` in `--color-text-secondary`. The value is right-aligned with the figure in `--font-weight-bold`. There is a hairline between rows (`--color-border-primary`). Inside the canvas, the widget card frame (border, shadow, padding box) is dropped for widgets in the panel: one rule on the panel, not per widget.
- [ ] **Step 4: Run** `make check-design`. Expected: only Task 2's "has no trip map" messages, with no colour, contrast or outside-file problems.
- [ ] **Step 5: Commit** `docs: map-first layout for the trip screens in the shared board styles`.

### Task 5: Every trip screen gets its map

**Files:**
- Modify: every file in `docs/design/boards/screens/` that contains `class="workspace"` (48 today; list them with `grep -l 'class="workspace' docs/design/boards/screens/*.html`)

**Interfaces:**
- Consumes: Task 4's markup contract and Task 3's images.

- [ ] **Step 1: Pick the scene for each screen** by the first section the panel shows on that screen. Write the list in the PR description. Use the first rule that matches:

  | Screens | Scene |
  |---|---|
  | `start-*`, `vague-*`, `compare-none` | `europe` |
  | `compare-loading`, `compare-filled`, `compare-failed` | `compare` |
  | `compare-swapped` | `compare-swapped` |
  | `itinerary-only` | `lisbon-city` (no airport, no arc) |
  | `stay-chosen` | `stay-alfama` |
  | `stay-changed` | `stay-belem` |
  | `stay-skipped` | `stay-skipped` |
  | `nav-desktop-days` | `day1` |
  | `place-below` | `lisbon-city` |
  | `shared-trip` | `shared` |
  | every other trip screen (`trip-lisbon*`, `place-*`, `nav-*`, `booking-*`, `chat-*`, `edge-*`) | `lisbon-chosen` |

- [ ] **Step 2: Insert the markup.** A small one-off script in the scratchpad, not committed, inserts Task 4's markup with each screen's scene, alt text and note. Read three changed screens in full to check the result.
- [ ] **Step 3: Convert the one-figure facts to rows** on the screens that show them: `cost_estimate`, `advice_card`, `money`, `daylight`, and the weather headline above `climate_chart`. Keep each widget's source label and states. If a widget's markup can't take `.fact-row` without changing what it says, **stop and report**.
- [ ] **Step 4: Run** `make check`. Expected: PASS.
- [ ] **Step 5: Look at the boards** at 390, 1024, 1280 and 1440 px in both themes: `trip-lisbon.html`, `stay-days.html`, `compare.html`, `pages.html` (shared trip). Expected:
  - the map fills the space beside the chat from 1280 px;
  - tabs and a half sheet below 1280 px;
  - the panel scrolls;
  - × and "Open your trip" work by keyboard.
- [ ] **Step 6: Commit** `docs: every trip board opens on the map`.

### Task 6: New states and the cheapest-day strip

**Files:**
- Create: `docs/design/boards/map-first.html` (board page, in the same pattern as `place.html`)
- Create in `docs/design/boards/screens/`:
  - `map-panel-closed.html`: `lisbon-chosen`, panel closed
  - `map-failed.html`: no image (the map's error state), the list of places with links, the arc and routes as text, and the trip-map block keeping its credit line, replaced by "The map could not load"
  - `map-no-airport.html`: `lisbon-city`, the itinerary-only trip, no arc, no strip
  - `map-dates-strip.html`: `lisbon-chosen`, with the strip from Task 1 Step 2
  - `map-month-only.html`: the month fare and the chat offer "Tell me your dates to see the cheapest day", with no strip
  - `map-day-route.html`: `day1`, with "A walk through Alfama" listed and the line "Not on the map: this stop has no single position"
  - `map-reduced-motion.html`: `lisbon-chosen`, with a board note that the plane starts at the end and the camera jumps
- Modify: `docs/design/boards/widgets-place.html` and `screens/widgets-place.html` (the `fare_card` with the strip: filled, one date Not known, fewer than two known so no "Lowest", month only so no strip)
- Modify: `docs/design/boards/index.html` (link `map-first.html`; add the new states to the screen and `kind` tables)

**Interfaces:**
- Consumes: Tasks 1 and 3 to 5.
- `map-failed.html` must still pass Task 2's check: keep the `.trip-map` block with an image-free fallback. Change the check to accept `<p class="trip-map__failed">` in place of `img` only if this case needs it, adding a test for it first (`test_failed_trip_map_without_image_passes`).

- [ ] **Step 1: The strip markup.**
  - One cell per date: weekday, day, fare or "Not known", and its age.
  - The lowest cell carries the word "Lowest". The chosen date carries "Your date" and a border.
  - At 390 px, the seven cells sit in a row that scrolls sideways inside the widget only.
  - The strip's source label is "Cached, 2 to 4 days old · Travelpayouts".
- [ ] **Step 2: Build the seven screens and the board page.** Then run `make check`. Expected: PASS.
- [ ] **Step 3: Look at each new state** at 390 and 1440 px in both themes.
- [ ] **Step 4: Commit** `docs: map-first states and the cheapest-day strip on the boards`.

### Task 7: The brief, the information architecture and the records

**Files:**
- Modify: `docs/design/brief.md`
- Modify: `docs/design/information-architecture.md`
- Modify: `docs/decisions/README.md` (the register)
- Modify: `docs/design/boards/TASKS.md`
- Modify: `docs/planning/backlog.md`
- Modify: `docs/planning/status.md`

- [ ] **Step 1: The brief.**
  - Add a dated amendment line at the top: 29 Nov 2026, #165.
  - **Experience principle 1:** "Figures sit in calm, structured cards" becomes rows for one-figure facts.
  - **Benchmark rule 6:** rewrite it for the map-first panel (fares, stay, money and advice in one panel beside the map, with no switching).
  - **Rule 10:** the key facts are in the open panel on the first screen.
  - **Rule 12:** add the plane and glide rules (spec, Rules 5 and 6).
  - **Colour section:** add the base-map exception, quoting "Liberty, as is" and "Liberty in both themes (Recommended)".
  - **Layout and Responsive behaviour:** the 1280 px breakpoint and the sheet.
  - **The `map` row in the widget and state tables:** the base map, not a card, with the list fallback.
  - **Images:** the "Sample map" row becomes committed screenshots of real tiles.
  - **The `fare_card` row:** the strip and its states.
  - **Integrity rules:** the arc and route captions, and photo pins only for places.

  Quote the owner's answers exactly, and give the reason "this design is much better".
- [ ] **Step 2: The information architecture.**
  - **Section index:** add "Getting there". Say what the map shows for each section (spec, Rules 9 and "Map scenes").
  - **Component reuse map:** rows in the panel; compact cards and the shared trip unchanged.
  - **The phone sheet.**
  - **The shared trip:** no airport arc and no hotel pin unless the share tick box includes them. The tick box's line now names them too. Its wording goes to the owner's copy review.
- [ ] **Step 3: The register.** One line for each owner choice in the spec's table, with its default, the owner's answer and the reason.
- [ ] **Step 4: Tasks, backlog and status.**
  - `TASKS.md`: a "Map-first trip (#165)" section, ticked.
  - `backlog.md`: add `[91]` #165 under Build 3 with the note "Design; before #93".
  - `status.md`: move #165 to "In review" once the PR opens, and list next steps (#93 builds the map).
- [ ] **Step 5: Pre-flight search.** Search `docs/` and `.claude/rules/` for "no tabs", "Sample map", "drawn sample map", "64rem", "1024", "OpenFreeMap", "cards" (in the principle) and "map" in widget tables. Fix each stale line.
- [ ] **Step 6: Run** `make check`. Expected: PASS.
- [ ] **Step 7: Commit** `docs: record the map-first trip in the brief, IA and register`.

### Task 8: Review and pull request

- [ ] **Step 1: Run** `make check`. Expected: PASS.
- [ ] **Step 2: Pre-push review** in a fresh context (Opus) under "Code Review Rules", plus `visual-reviewer` at 390, 768, 1024 and 1440 px in both themes. Fix every finding.
- [ ] **Step 3: Push** the branch `docs/map-first-trip`. Open the PR with the `pr` skill.
  - **Title:** `docs: map-first trip, with the trip in a panel over the map (#165)`.
  - **Description:**
    - the screen-to-scene list from Task 5;
    - before-and-after screenshots;
    - the criteria-to-check map;
    - "Noticed, not changed".
  - Move the board card to In review.
- [ ] **Step 4: Request** `@codex review`, and handle its findings under "Review rounds".
