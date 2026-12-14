import { defineConfig, devices } from "@playwright/test";

const CI = Boolean(process.env.CI);
const PORT = 3100;
// The backend: the sample pages read their samples from it (GET /v1/sample/*), and the chat
// journeys create working trips through it.
const API_PORT = 8100;
// Set by scripts/e2e-docker.sh (CI, make screenshots-frontend): Chromium in Playwright's Linux
// image, the one place screenshots are compared, because fonts and rendering differ by machine.
const BROWSER_SERVER = process.env.PLAYWRIGHT_BROWSER_SERVER;
// A run starts its own servers and never tests one that is already running (#97): another
// worktree's servers, or an old build, would pass or fail for the wrong code. A busy port makes
// the run fail instead. Set PW_REUSE_SERVER=1 to reuse servers you
// started on purpose; CI never reuses, even then.
const REUSE = !CI && process.env.PW_REUSE_SERVER === "1";
// Tests tagged @live call a real outside service (OpenFreeMap's real style); they are left out of
// `make check` and CI. Run them by hand with PW_LIVE=1 (AGENTS.md, "Live services stay out of the merge check").
const LIVE = process.env.PW_LIVE === "1";
// The welcome page's map needs WebGL, and headless Chromium has no graphics card: this switches on its
// software renderer (SwiftShader). Whether the argument reaches the browser in Playwright's Linux
// image (a connection, where the server starts the browser) is proved by the "map draws" test in
// e2e/welcome.spec.ts.
const WEBGL_ARGS = ["--enable-unsafe-swiftshader"];

// End-to-end tests against the production build, served as the container serves it: the
// standalone server. `make check` builds first; run them alone with `make e2e-frontend`, or with
// the screenshots via `make e2e-frontend E2E_DOCKER=1`.
export default defineConfig({
  testDir: "./e2e",
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: CI ? [["github"], ["list"]] : "list",
  ignoreSnapshots: !BROWSER_SERVER,
  // CI never writes a screenshot: a page without one fails until it is made and committed.
  updateSnapshots: CI ? "none" : "missing",
  grepInvert: LIVE ? undefined : /@live/,
  snapshotPathTemplate: "{testDir}/screenshots/{testFilePath}/{arg}-{projectName}{ext}",
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: "retain-on-failure",
    launchOptions: { args: WEBGL_ARGS },
    // The browser in the container reaches this machine's 127.0.0.1 (the server) through the connection.
    connectOptions: BROWSER_SERVER
      ? { wsEndpoint: BROWSER_SERVER, exposeNetwork: "<loopback>" }
      : undefined,
  },
  // Each page is checked in light and dark, and at a phone's width.
  projects: [
    { name: "light", use: { ...devices["Desktop Chrome"], colorScheme: "light" } },
    { name: "dark", use: { ...devices["Desktop Chrome"], colorScheme: "dark" } },
    // 390 px is the narrowest width the product supports (WCAG 1.4.10 reflow starts at 320 CSS px).
    { name: "mobile", use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } } },
  ],
  webServer: [
    {
      // The backend, from source, as `make dev` runs it (uv is installed in CI), with a throwaway
      // PostgreSQL in Docker (scripts/e2e-backend.sh): the chat routes save working trips. An
      // empty ENV_FILE keeps a developer's own backend settings file (and its keys) out. SIGTERM
      // lets the script stop its database container. CHAT_REPLIES=scripted: the agents answer
      // from a script, so no test ever calls (and pays for) a model, even with a key set.
      command: `scripts/e2e-backend.sh ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/health/live`,
      env: { APP_ENV: "local", ENV_FILE: "", CHAT_REPLIES: "scripted" },
      reuseExistingServer: REUSE,
      timeout: 180_000,
      gracefulShutdown: { signal: "SIGTERM", timeout: 10_000 },
    },
    {
      // The standalone server serves .next/static and public/ (the sample trip's photo) only once
      // they are copied in (the image does the same).
      command:
        "cp -R .next/static .next/standalone/.next/ && cp -R public .next/standalone/ && node .next/standalone/server.js",
      url: `http://127.0.0.1:${PORT}`,
      env: {
        PORT: String(PORT),
        HOSTNAME: "127.0.0.1",
        NEXT_TELEMETRY_DISABLED: "1",
        ENABLE_WIDGET_GALLERY: "1",
        // The sample pages read the samples through the API, on every request.
        API_BASE_URL: `http://127.0.0.1:${API_PORT}`,
      },
      reuseExistingServer: REUSE,
      timeout: 30_000,
    },
  ],
});
