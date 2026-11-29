// Tests for tools/check-numeric-tests.mjs. Each case writes a small test file into a temporary
// folder and runs the check on it. Run with: node --test tools/
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, describe, it } from "node:test";

import { check } from "./check-numeric-tests.mjs";

const roots = [];

function run(source) {
  const root = mkdtempSync(path.join(tmpdir(), "numeric-check-"));
  roots.push(root);
  mkdirSync(path.join(root, "t"));
  writeFileSync(path.join(root, "t", "money.test.ts"), source);
  return check(root, ["t/money.test.ts"]);
}

after(() => {
  for (const root of roots) rmSync(root, { recursive: true, force: true });
});

describe("check-numeric-tests", () => {
  it("passes a test with both labels", () => {
    const problems = run(`
it("adds", () => {
  // Working: 1 + 1 = 2.
  // Source: arithmetic.
  expect(1 + 1).toBe(2);
});
`);
    assert.deepEqual(problems, []);
  });

  it("reports a test with no Working", () => {
    const problems = run(`
it("adds", () => {
  // Source: arithmetic.
  expect(1 + 1).toBe(2);
});
`);
    assert.deepEqual(problems, ["t/money.test.ts:2: adds has no 'Working:'"]);
  });

  it("reports a test with no Source", () => {
    const problems = run(`
it("adds", () => {
  // Working: 1 + 1 = 2.
  expect(1 + 1).toBe(2);
});
`);
    assert.deepEqual(problems, ["t/money.test.ts:2: adds has no 'Source:'"]);
  });

  it("checks each and test calls", () => {
    const problems = run(`
test("plain test", () => {
  expect(1).toBe(1);
});
it.each([[1]])("each it %s", (n) => {
  expect(n).toBe(1);
});
test.each([[1]])("each test %s", (n) => {
  expect(n).toBe(1);
});
`);
    assert.equal(problems.length, 6);
    assert.ok(problems.some((p) => p.includes("plain test has no 'Working:'")));
    assert.ok(problems.some((p) => p.includes("each it %s has no 'Source:'")));
    assert.ok(problems.some((p) => p.includes("each test %s has no 'Working:'")));
  });

  it("ignores labels outside the test", () => {
    const problems = run(`
// Working: 1 + 1 = 2.
// Source: arithmetic.
describe("group", () => {
  it("adds", () => {
    expect(1 + 1).toBe(2);
  });
});
`);
    assert.equal(problems.length, 2);
  });

  it("fails when a listed file is missing", () => {
    const root = mkdtempSync(path.join(tmpdir(), "numeric-check-"));
    roots.push(root);
    const problems = check(root, ["t/none.test.ts"]);
    assert.deepEqual(problems, ["t/none.test.ts: missing (numeric tests must exist)"]);
  });

  it("checks modifier forms of it and test", () => {
    const problems = run(`
it.concurrent("c", () => {});
it.only("o", () => {});
it.skip("s", () => {});
test.fails("f", () => {});
it.skipIf(true)("k", () => {});
test.for([1])("for %s", () => {});
it.each\`
  a
  \${1}
\`("tagged %s", () => {});
`);
    assert.equal(problems.length, 14);
    for (const name of ["c", "o", "s", "f", "k", "for %s", "tagged %s"]) {
      assert.ok(
        problems.some((p) => p.includes(` ${name} has no 'Working:'`)),
        name,
      );
    }
  });

  it("ignores labels in a string literal or the test name", () => {
    const problems = run(`
it("Working: Source: in the name", () => {
  const s = "Working: Source: in a string";
  expect(s).toBe(s);
});
`);
    assert.equal(problems.length, 2);
  });

  it("accepts labels in a block comment", () => {
    const problems = run(`
it("adds", () => {
  /* Working: 1 + 1 = 2. Source: arithmetic. */
  expect(1 + 1).toBe(2);
});
`);
    assert.deepEqual(problems, []);
  });

  it("fails when a listed file has no tests", () => {
    const problems = run(`// Working: Source: nothing here\n`);
    assert.deepEqual(problems, ["t/money.test.ts: no tests found"]);
  });

  it("reports a test whose function is passed by name", () => {
    const problems = run(`
it("converts EUR", checkEur);
`);
    assert.deepEqual(problems, [
      "t/money.test.ts:2: converts EUR has no 'Working:'",
      "t/money.test.ts:2: converts EUR has no 'Source:'",
    ]);
  });
});
