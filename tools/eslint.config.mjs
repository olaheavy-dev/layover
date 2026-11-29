// ESLint config for the plain Node scripts in tools/, run by `make check-tools-js` with the
// website's ESLint. The website's own config (frontend/eslint.config.mjs) is for Next.js and
// TypeScript, so it does not apply here.
//
// tools/ has no node_modules, so a bare `import` can't find packages. The config loads ESLint's
// recommended rules (`@eslint/js`) and the Node globals list (`globals`) from ESLint's own
// install instead. Both are packages ESLint itself depends on, so no new dependency is added.
import { createRequire } from "node:module";

const fromFrontend = createRequire(new URL("../frontend/package.json", import.meta.url));
const fromEslint = createRequire(fromFrontend.resolve("eslint"));
const js = fromEslint("@eslint/js");
const globals = fromEslint("globals");

export default [
  {
    files: ["**/*.mjs"],
    ...js.configs.recommended,
    languageOptions: { ecmaVersion: "latest", sourceType: "module", globals: globals.node },
    rules: {
      ...js.configs.recommended.rules,
      "prefer-const": "error",
      eqeqeq: "error",
    },
  },
];
