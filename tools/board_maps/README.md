# Board map images

A hand-run tool that draws the sample trip on the real [OpenFreeMap](https://openfreemap.org/) Liberty map and saves still JPEG images. The map-first boards in `docs/design/boards/` show these images. It is not part of `make check` or CI, and it is not the production map.

## Files

- `scenes.json`: every scene (camera, pins, arcs and routes). Its `_about` note points to `docs/design/boards/sample-data.md`, "Map positions", where every position comes from. Change them there first.
- `scene.html`: draws one scene with MapLibre GL JS, then signals that it is ready.
- `capture.mjs`: opens each scene at two sizes with Playwright and saves `docs/design/boards/maps/<scene>-1440.jpg` (1056 × 836 px) and `<scene>-390.jpg` (390 × 740 px), JPEG quality 82. It fails if a file is over 450 KB.

## Run it

From the repository root, with the frontend's dependencies installed (`pnpm install` in `frontend/`, which gives the tool Playwright):

```sh
node tools/board_maps/capture.mjs            # every scene
node tools/board_maps/capture.mjs day1       # only some scenes
```

It needs the internet: the map tiles come from OpenFreeMap. Look at every image after a run, then check `docs/assets/README.md`, "Map images", is still right.

## Loads from outside

`scene.html` loads one pinned script and one pinned stylesheet from the unpkg CDN: `maplibre-gl@5.24.1`, each with a Subresource Integrity (`integrity`) hash, so the browser refuses a changed file. The map style and tiles come from `tiles.openfreemap.org`. Nothing else is fetched. The boards themselves stay self-contained: they only link to the finished images.

To change the MapLibre version, edit both URLs and both hashes in `scene.html`, work the hashes out with `curl -sL <url> | openssl dgst -sha384 -binary | openssl base64 -A`, and update the row in `docs/references/third-party.md`.

## What the pictures hide, and what they add

- The map's own credit and controls are hidden, because each board page shows the credit as text: "© OpenMapTiles © OpenStreetMap contributors".
- The Liberty layers `poi_r1`, `poi_r7`, `poi_r20`, `building-3d` and `poi_transit`, and every `aerodrome_label` layer, are hidden, so no shop, sight, bus stop or airport icons or labels show.
- The camera keeps everything in the part of the image the board leaves visible. The board puts the chat panel over the left 432 px of the wide image, so its padding on the left is 470 px (510 px for `shared`). It puts a sheet over the bottom half of the narrow image, so its padding at the bottom is 430 px. Keep new pins and labels out of the covered parts.
- Liberty's own label for a city is hidden when a pin names that city (`hideLabels` in `scenes.json`).
- The `shared` scene moves its two pairs of stop pins a few pixels apart (`offset`), because stops 300 m apart would cover each other at that zoom. It is a picture, not a measurement.
- Arcs end at the city centres in `sample-data.md`, not at the airports (only the home airport MAN is a pin). The plane is placed at 0.92 of its arc and turned along it.

A `day2` scene (the second day's route) was drawn and removed: no board uses it. Add it back to `scenes.json` when a screen needs it.

## When to recapture

Recapture all scenes when a position changes in `sample-data.md`, when a scene is added or edited in `scenes.json`, or when OpenFreeMap changes the Liberty style so the images look different. Change the date in the register rows when you do. Recapturing needs a pull request of its own when only the images change.
