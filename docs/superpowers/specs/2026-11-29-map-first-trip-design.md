# Design: the map-first trip

Issue: [#165](https://github.com/olaheavy-dev/layover/issues/165). Status: the owner's choices were made in prompt windows on 29 Nov 2026. This spec collects them for the plan. The design review (`design-reviewer`, report only) ran on 29 Nov 2026, and its points are weighed in the issue's comments.

**The owner's reason for the whole change:** "this design is much better".

## What changes

Today the trip screen is the chat on the left and the trip canvas on the right, with the map as one widget low on the place. After this change, the trip screen opens on a big map, as on [Round](https://roundplaces.com/). The trip sits in a panel over the map, and the chat stays on the left.

## The owner's choices

All of these were made on 29 Nov 2026 in prompt windows, after whole-screen samples.

| Topic | Owner's answer | What it means |
|---|---|---|
| Ideas from Round | "Flight arc, Photo pins, Harbour-styled map, Cheapest-day strip" | The map's colours were changed later; see the map row |
| Layout | "Trip or Map switch with the Map the default", then "Map first, no facts panel", then "All three combined (Recommended)" | The map is the base of the trip screen. The trip sits in a panel over the map, the map follows the panel, and the days are drawn as routes |
| Panel at first | "Open, can be closed (Recommended)" | × closes the panel and leaves the map; "Open your trip" opens it again |
| Facts | "Rows (Recommended)" | A one-figure fact is a row: the label on the left, the figure and its source label on the right |
| Map | "Liberty, as is" | OpenFreeMap's Liberty style, not recoloured. The agent recommended Harbour |
| Map extras | "Hide them (Recommended)" | Liberty's `poi_r1`, `poi_r7`, `poi_r20` and `building-3d` layers are turned off |
| Dark theme | "Liberty in both themes (Recommended)" | The owner asked first: "does the map need to chnage between dark and light, can we not use the same color" |
| Motion | "Zoom and moving plane (Recommended)", then "Fly once, then stop (Recommended)" | The map glides to each selection. The plane flies once, in under 5 seconds, then rests at the destination |
| Phone | "A. Sheet over the map (Recommended)" | The trip slides up over the map: peek, half and full |
| Breakpoint | "1280 px (Recommended)" | From 1280 px, the chat, panel and map sit side by side. Below that, the Chat and Trip tabs, with the sheet over the map |
| Strip dates | "Only once dates are given (Recommended)" | With exact dates, the strip shows those days and up to 3 days either side. With only a month, there is no strip |
| Shared trip | "Show on map and in text (Recommended)", after first choosing "Hide them by default (Recommended)" | Superseded by the owner's reversal on 29 Nov 2026: "we should not be hiding this they are sharing for a purpose". The shared trip shows the home airport and the hotel on the map and in the text, like the traveller's own view. The tick box covers only the budget and who is travelling |
| Board maps | "Screenshots of real tiles (Recommended)" | Committed images of the Liberty map, each one registered |

## Rules

These come from the design review and the existing rules (decision 0011, the brief). The owner did not need to choose them.

1. **The arc is a symbol.** The map says the line is not the flight path. It shows no distance or flight time unless tested code works them out.
2. **Day routes show order only.** Each route line has the caption "the order of the stops, not a walking route". A stop with no coordinates is listed but not pinned, with a line saying so. A day with one stop or none has no line.
3. **Photo pins only for places.** Only the compared places and the chosen place get photo pins, because the photos are Unsplash photos of the named place. Stops get numbered pins. The hotel gets an icon pin, and the centre gets a centre pin when the hotel is skipped.
4. **"Lowest" on the strip.** Tested code picks it, never the model. There is no "Lowest" when fewer than two dates are known. Each cell shows its age, or the strip shows the range of ages. A date with no fare says "Not known", never £0. Picking a date never sets the trip dates (information architecture, flow step 7). The wording goes to the owner's copy review.
5. **When the map moves.** The map moves only when the traveller scrolls the panel or selects something (a section, a pin, a stop). New content arriving never moves it. Panning by hand pauses the following until the next selection.
6. **Motion.**
   - The camera glides with MapLibre `flyTo`, without `essential: true`. With reduced motion, MapLibre makes the move a jump ([Map API](https://maplibre.org/maplibre-gl-js/docs/API/classes/Map/), checked 29 Nov 2026).
   - The plane's motion is our own animation, so it reads `prefers-reduced-motion` itself and, with reduced motion, starts at the end.
   - The plane flies once, in under 5 seconds, when an arc appears (WCAG 2.2.2).
7. **Focus and layout.**
   - The camera `padding` keeps the view in the visible part of the map beside the panel.
   - Pins are not tab stops; the panel rows are the keyboard path.
   - "Open your trip" and × return focus to each other.
   - The sheet never covers the map credit.
8. **The arc follows the map's colours.** On Liberty the arc is the brand blue (`--color-accent-primary`). Check its contrast and the pins' contrast against Liberty's water, land and roads: 3:1 for markers and 4.5:1 for labels.
9. **Which arc is drawn.**
   - No airport given: no arc, and the map opens on the place.
   - Compare with no place chosen: three arcs of equal weight.
   - After the choice: the chosen arc is solid and the others are faint.
   - Several airports ("Any London airport"): one arc from the airport of the cheapest cached fare shown, labelled with its code. The other airports are listed in the panel.
10. **The map fails.** The list of places with links stays as the fallback and as the accessible alternative (the existing `map` error state). The arc and routes are also given as text in the panel.

## Layout

- **1280 px and wider.** Chat column (`--width-chat-column`) | map. The panel floats over the left of the map, 26rem wide, and the section index sits at the top of the panel.
- **Below 1280 px.** The Chat and Trip tabs, as on a phone today. The Trip tab is the map, with the trip in a sheet over it, starting at half height.
- **Panel content.**
  - One-figure facts (`cost_estimate`, `advice_card`, `money`, `daylight`, the weather headline) are rows.
  - Rich widgets (`climate_chart`, `fare_card` with its strip, `hotel_list`, `itinerary_day`, `booking_approval`) keep their structure, without the card frame **(agent's call)**.
  - The chat's compact cards and the shared trip page keep their current look **(agent's call)**.

## New states for the boards

- the panel open and the panel closed;
- the map can't load (list fallback);
- no airport given (no arc);
- Compare with no place chosen (three arcs);
- dates given (the strip, with a "Not known" date);
- a month only (no strip, with the chat offer);
- a day route with a stop that has no coordinates;
- the hotel skipped (centre pin);
- reduced motion (the plane at the end);
- the shared trip with the airport and the hotel, as in the traveller's own view.

## Out of scope

Building the map in the website (#93), the contract fields (#115, #116), and how the trip panel and sheet are coded in React. This change is design documents and boards only.
