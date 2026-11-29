// ESLint config for the plain Node scripts in tools/ (run by `make check-numeric`, through the website's ESLint).
// It imports nothing (a config in tools/ cannot resolve the website's packages), so it needs no package beyond ESLint itself. The website's own config
// (frontend/eslint.config.mjs) is for Next.js and TypeScript and does not apply here.
const nodeGlobals = {
  console: "readonly",
  process: "readonly",
  URL: "readonly",
  Buffer: "readonly",
  setTimeout: "readonly",
  clearTimeout: "readonly",
};

export default [
  {
    files: ["**/*.mjs"],
    languageOptions: { ecmaVersion: "latest", sourceType: "module", globals: nodeGlobals },
    rules: {
      "no-unused-vars": "error",
      "no-undef": "error",
      "prefer-const": "error",
      eqeqeq: "error",
    },
  },
];
