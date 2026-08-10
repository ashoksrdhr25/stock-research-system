import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { validateReportRegistry } from "../lib/report-validation.mjs";

const siteRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const reportsDirectory = path.join(siteRoot, "data", "reports");
const files = (await fs.readdir(reportsDirectory)).filter((file) => /^[A-Z0-9.-]+\.json$/.test(file)).sort();
const registry = Object.fromEntries(await Promise.all(files.map(async (file) => [
  file.slice(0, -5),
  JSON.parse(await fs.readFile(path.join(reportsDirectory, file), "utf8")),
])));
const publicationModes = JSON.parse(await fs.readFile(path.join(reportsDirectory, "publication-modes.json"), "utf8"));

validateReportRegistry(registry, publicationModes);
console.log(JSON.stringify({
  reports: Object.keys(registry).length,
  full: Object.values(publicationModes).filter((mode) => mode === "full").length,
  researchOnly: Object.values(publicationModes).filter((mode) => mode === "research_only").length,
  legacy: Object.values(publicationModes).filter((mode) => mode === "legacy").length,
  status: "OK",
}, null, 2));
