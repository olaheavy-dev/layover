// Draws each sample-trip map scene on the OpenFreeMap Liberty map and saves still JPEGs.
// Run from the repository root: node tools/board_maps/capture.mjs [scene-id ...]
// Needs the frontend's dependencies installed (pnpm install in frontend/), for Playwright.
import { createRequire } from "node:module";
import { readFileSync, mkdirSync, writeFileSync, statSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "../../docs/design/boards/maps");
const require = createRequire(new URL("../../frontend/package.json", import.meta.url));
const pw = await import(pathToFileURL(require.resolve("@playwright/test")).href);
const { chromium } = pw.default ?? pw;

const SIZES = [{ w: 1440, width: 1056, height: 836 }, { w: 390, width: 390, height: 740 }];
const QUALITY = 82;
const MAX_BYTES = 450 * 1024;

const scenes = JSON.parse(readFileSync(path.join(here, "scenes.json"), "utf8")).scenes;
const wanted = process.argv.slice(2);
const ids = wanted.length ? wanted : Object.keys(scenes);
mkdirSync(outDir, { recursive: true });

// Software WebGL, so the capture works without a GPU. file:// access lets scene.html read scenes.json.
const browser = await chromium.launch({
  args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--allow-file-access-from-files"],
});
let failed = false;
try {
  for (const id of ids) {
    if (!scenes[id]) throw new Error(`Unknown scene: ${id}`);
    for (const size of SIZES) {
      const page = await browser.newPage({ viewport: { width: size.width, height: size.height }, deviceScaleFactor: 1 });
      await page.goto(`${pathToFileURL(path.join(here, "scene.html")).href}?scene=${id}&w=${size.w}`);
      await page.waitForFunction(() => window.__sceneReady || window.__sceneError, null, { timeout: 60000 });
      const error = await page.evaluate(() => window.__sceneError);
      if (error) throw new Error(`${id} at ${size.w}: ${error}`);
      const file = path.join(outDir, `${id}-${size.w}.jpg`);
      writeFileSync(file, await page.screenshot({ type: "jpeg", quality: QUALITY }));
      const kb = statSync(file).size / 1024;
      if (statSync(file).size > MAX_BYTES) { failed = true; console.error(`TOO BIG ${file}: ${kb.toFixed(0)} KB`); }
      else console.log(`${path.relative(process.cwd(), file)}  ${kb.toFixed(0)} KB`);
      await page.close();
    }
  }
} finally {
  await browser.close();
}
if (failed) process.exit(1);
