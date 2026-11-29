#!/usr/bin/env node
// Checks the website's money tests against the test-first skill (.claude/skills/test-first/).
//
// Fails when a test (an `it` or `test` call, with any modifier such as `.each`, `.skip` or `.for`) in a file listed in
// NUMERIC_TEST_FILES has no "Working:" or no "Source:" in a comment inside the call (a hand-worked expected value
// with its source, AGENTS.md). A listed file that is missing, or has no tests, is a failure too.
//
// It mirrors tools/check_numeric_tests.py for the backend. Limit: it reads the syntax only, so it
// can't tell that a working is right, and it does not see a renamed copy of `test` (`const myTest =
// test.extend({...})`). It loads the TypeScript compiler from frontend/node_modules, so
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

// The root identifier of a call chain: `it.each(t)(...)`, `it.skipIf(c)(...)`, ``it.each`t`(...)``
// and `test.for(t)(...)` all reduce to `it` or `test`.
function rootName(expr) {
  let node = expr;
  for (;;) {
    if (ts.isCallExpression(node) || ts.isPropertyAccessExpression(node)) node = node.expression;
    else if (ts.isTaggedTemplateExpression(node)) node = node.tag;
    else break;
  }
  return ts.isIdentifier(node) ? node.text : null;
}

// True for the call that holds a test's name and function: `it("n", fn)`, `it.skip("n", fn)`,
// `it.each(table)("n", fn)` and so on. A call that is itself the callee of another call (the inner
// `it.each(table)` or `it.skipIf(c)`) is not counted a second time. A function passed by name
// (`it("n", checkEur)`) counts too, and fails because it has no comments inside.
function isTestCall(node) {
  if (!ts.isCallExpression(node) || !TEST_NAMES.has(rootName(node.expression))) return false;
  return !(ts.isCallExpression(node.parent) && node.parent.expression === node);
}

// The text of the comments inside a node (not strings, not names).
function commentText(node, sf) {
  const ranges = [];
  const start = node.getStart(sf);
  const visit = (n) => {
    if (n.getChildCount(sf) === 0) {
      for (const r of ts.getLeadingCommentRanges(sf.text, n.pos) ?? []) ranges.push(r);
      for (const r of ts.getTrailingCommentRanges(sf.text, n.end) ?? []) ranges.push(r);
      return;
    }
    n.getChildren(sf).forEach(visit);
  };
  visit(node);
  return ranges
    .filter((r) => r.pos >= start && r.end <= node.end)
    .map((r) => sf.text.slice(r.pos, r.end))
    .join("\n");
}

function checkFile(root, name, problems) {
  const file = path.join(root, name);
  if (!existsSync(file)) {
    problems.push(`${name}: missing (numeric tests must exist)`);
    return;
  }
  const source = readFileSync(file, "utf8");
  const sf = ts.createSourceFile(name, source, ts.ScriptTarget.Latest, true);
  let found = 0;
  const visit = (node) => {
    if (isTestCall(node)) {
      found += 1;
      const first = node.arguments[0];
      const label = first && ts.isStringLiteralLike(first) ? first.text : "(unnamed test)";
      const line = sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;
      const comments = commentText(node, sf);
      for (const wanted of LABELS) {
        if (!comments.includes(wanted))
          problems.push(`${name}:${line}: ${label} has no '${wanted}'`);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  if (found === 0) problems.push(`${name}: no tests found`);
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
