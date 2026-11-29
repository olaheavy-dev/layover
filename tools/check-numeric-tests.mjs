#!/usr/bin/env node
// Checks the website's money tests against the test-first skill (.claude/skills/test-first/).
//
// Fails when a test (an `it`, `test`, `it.each(...)` or `test.each(...)` call) in a file listed in
// NUMERIC_TEST_FILES has no "Working:" or no "Source:" inside the call (a hand-worked expected value
// with its source, AGENTS.md). A listed file that is missing is a failure too.
//
// It mirrors tools/check_numeric_tests.py for the backend. Limit: it reads the syntax only, so it
// can't tell that a working is right. It loads the TypeScript compiler from frontend/node_modules, so
// run `pnpm --dir frontend install` first (make install does).
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, "..");
const require = createRequire(path.join(repoRoot, "frontend", "package.json"));
const ts = require("typescript");

export const NUMERIC_TEST_FILES = ["frontend/src/components/widgets/formatMoney.test.ts"];
const LABELS = ["Working:", "Source:"];
const TEST_NAMES = new Set(["it", "test"]);

// True for `it(...)`, `test(...)`, `it.each(...)(...)` and `test.each(...)(...)`.
function isTestCall(node) {
  if (!ts.isCallExpression(node)) return false;
  let callee = node.expression;
  if (ts.isIdentifier(callee)) return TEST_NAMES.has(callee.text);
  // `it.each(table)(name, fn)`: the callee is itself the call `it.each(table)`.
  if (ts.isCallExpression(callee)) callee = callee.expression;
  return (
    ts.isPropertyAccessExpression(callee) &&
    callee.name.text === "each" &&
    ts.isIdentifier(callee.expression) &&
    TEST_NAMES.has(callee.expression.text)
  );
}

function checkFile(root, name, problems) {
  const file = path.join(root, name);
  if (!existsSync(file)) {
    problems.push(`${name}: missing (numeric tests must exist)`);
    return;
  }
  const source = readFileSync(file, "utf8");
  const sf = ts.createSourceFile(name, source, ts.ScriptTarget.Latest, true);
  const visit = (node) => {
    // `it.each(table)` alone is a call too, but only the outer call (with the name) is a test.
    if (isTestCall(node) && !(ts.isPropertyAccessExpression(node.expression) && node.expression.name.text === "each")) {
      const first = node.arguments[0];
      const label = first && ts.isStringLiteralLike(first) ? first.text : "(unnamed test)";
      const line = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
      const text = node.getText(sf);
      for (const wanted of LABELS) {
        if (!text.includes(wanted)) problems.push(`${name}:${line}: ${label} has no '${wanted}'`);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
}

// Returns the list of problems (empty when all is well).
export function check(root, files = NUMERIC_TEST_FILES) {
  const problems = [];
  for (const name of files) checkFile(root, name, problems);
  return problems;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const problems = check(repoRoot);
  for (const line of problems) console.log(line);
  if (problems.length > 0) {
    console.log(`check-numeric-tests: ${problems.length} problem(s)`);
    process.exit(1);
  }
  console.log("check-numeric-tests: ok");
}
