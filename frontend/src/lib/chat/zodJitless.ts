// Imported before @ag-ui/client, which checks every event with zod 4 (its peer dependency). Zod
// probes once whether `new Function` is allowed, to speed up its checks; under Layover's Content
// Security Policy (no 'unsafe-eval', src/lib/csp.ts) that probe is refused and reported as a CSP
// violation, even though zod catches it. Zod's `jitless` setting skips the probe ("Skip the probe
// under `jitless`: strict CSPs report the caught `new Function`", zod 4.6.7 `v4/core/util.js`,
// `allowsEval`). Zod keeps its settings on `globalThis.__zod_globalConfig` (`v4/core/core.js`) and
// keeps an object that is already there, so it is set here, before zod first loads, without
// importing zod itself (it is not one of the website's own dependencies). The end-to-end CSP
// checks (e2e/pages.spec.ts) fail if the probe comes back.
type ZodGlobal = typeof globalThis & { __zod_globalConfig?: Record<string, unknown> };

const scope = globalThis as ZodGlobal;
scope.__zod_globalConfig = { ...scope.__zod_globalConfig, jitless: true };

export {};
