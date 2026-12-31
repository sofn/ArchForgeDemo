import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const workflow = readFileSync(new URL("../.github/workflows/monitor-site.yml", import.meta.url), "utf8");
const lines = workflow.split("\n");
const start = lines.findIndex((line) => /^\s+script: \|$/.test(line));
assert.ok(start >= 0, "monitor workflow must provide its issue script");
const indentation = lines[start].match(/^\s*/)[0].length;
const bodyLines = [];
for (const line of lines.slice(start + 1)) {
  if (line.trim() && line.match(/^\s*/)[0].length <= indentation) break;
  bodyLines.push(line.slice(indentation + 2));
}
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
const run = new AsyncFunction("github", "context", "require", "core", bodyLines.join("\n"));
const marker = "<!-- archforge-demo-site-monitor -->";
const botIssue = (number) => ({ number, user: { login: "github-actions[bot]" }, body: marker });

async function simulate(report, existing = []) {
  const created = [], updated = [];
  const github = {
    paginate: async () => existing,
    rest: { issues: {
      listForRepo: () => {},
      create: async (value) => { created.push(value); },
      update: async (value) => { updated.push(value); },
    } },
  };
  const require = () => ({ existsSync: () => report !== null, readFileSync: () => JSON.stringify(report) });
  await run(github, { repo: { owner: "fixture", repo: "demo" },
    serverUrl: "https://github.com", runId: 1 }, require, { info() {} });
  return { created, updated };
}

test("outage creates one report; repeated failures update its existing issue", async () => {
  const report = { ok: false, checked_at: "fixture", checks: [{ name: "web", error: "HTTP 503" }] };
  const first = await simulate(report);
  assert.equal(first.created.length, 1);
  assert.ok(first.created[0].body.includes(marker));
  const second = await simulate(report, [botIssue(7)]);
  assert.equal(second.created.length, 0);
  assert.equal(second.updated[0].issue_number, 7);
  assert.ok(second.updated[0].body.includes("HTTP 503"));
});

test("recovery closes only this monitor's bot issues", async () => {
  const human = { number: 9, user: { login: "maintainer" }, body: marker };
  const unrelated = { number: 10, user: { login: "github-actions[bot]" }, body: "another workflow" };
  const result = await simulate({ ok: true }, [botIssue(7), botIssue(8), human, unrelated]);
  assert.deepEqual(result.updated.map((item) => item.issue_number), [7, 8]);
  assert.ok(result.updated.every((item) => item.state === "closed"));
  assert.equal(result.created.length, 0);
});

test("a human issue or pull request cannot be mistaken for the outage report", async () => {
  const human = { number: 9, user: { login: "maintainer" }, body: marker };
  const pr = { ...botIssue(10), pull_request: {} };
  const result = await simulate({ ok: false, checks: [{ name: "api", error: "timeout" }] }, [human, pr]);
  assert.equal(result.created.length, 1);
  assert.equal(result.updated.length, 0);
});

test("missing probe output reports failure without touching unrelated issues", async () => {
  const result = await simulate(null);
  assert.equal(result.created.length, 1);
  assert.ok(result.created[0].body.includes("No probe report"));
});
