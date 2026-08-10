import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import test from "node:test";

async function render(pathname) {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}-${Math.random()}`);
  const { default: worker } = await import(workerUrl.href);
  return worker.fetch(
    new Request(`http://localhost${pathname}`, { headers: { accept: "text/html", host: "localhost" } }),
    { ASSETS: { fetch: async () => new Response("Not found", { status: 404 }) } },
    { waitUntil() {}, passThroughOnException() {} },
  );
}

test("the public template renders a useful zero-data library", async () => {
  const response = await render("/");
  assert.equal(response.status, 200);
  const html = await response.text();
  assert.match(html, /Your research library is ready/);
  assert.match(html, /No reports have been published/);
  assert.match(html, /0 decision-format \/ 0 research-only \/ 0 legacy/);
  assert.match(html, /Research[\s\S]*Verify[\s\S]*Publish/);
  assert.doesNotMatch(html, /href="\/research\//);
  assert.doesNotMatch(html, /NEXT_REDIRECT/);
});

test("an unpublished ticker remains unavailable", async () => {
  const response = await render("/research/SAMPLE");
  assert.equal(response.status, 404);
});

test("the checked-in report registry contains no company snapshots", async () => {
  const directory = new URL("../data/reports/", import.meta.url);
  const files = (await readdir(directory)).sort();
  assert.deepEqual(files, ["index.ts", "publication-modes.json"]);
  assert.deepEqual(JSON.parse(await readFile(new URL("publication-modes.json", directory), "utf8")), {});
});

test("the dormant V15 report surface remains wired into the template", async () => {
  const [page, component, validator] = await Promise.all([
    readFile(new URL("../app/page.tsx", import.meta.url), "utf8"),
    readFile(new URL("../components/research-report.tsx", import.meta.url), "utf8"),
    readFile(new URL("../lib/report-validation.mjs", import.meta.url), "utf8"),
  ]);
  assert.match(page, /preprofit_capital_intensive_v2_qualified/);
  assert.match(component, /capitalClaimSettlements/);
  assert.match(validator, /scenario-policy-v5/);
  assert.match(validator, /controlled-capital-claims-v1/);
});

test("generic report components contain no deployment or spreadsheet identity", async () => {
  const files = [
    "business-drivers-report.tsx",
    "business-drivers-report-v2.tsx",
    "context-report.tsx",
    "executive-summary-report.tsx",
    "gtm-market-report.tsx",
    "leadership-execution-report.tsx",
    "research-report.tsx",
    "research-only-report.tsx",
  ];
  for (const file of files) {
    const source = await readFile(new URL(`../components/${file}`, import.meta.url), "utf8");
    const forbidden = ["appg" + "prj_", "helloyyc." + "chatgpt.site"];
    for (const token of forbidden) assert.equal(source.includes(token), false, file);
  }
});
