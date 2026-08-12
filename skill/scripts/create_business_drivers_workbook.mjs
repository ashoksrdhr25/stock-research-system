import fs from "node:fs/promises";
import path from "node:path";
import crypto from "node:crypto";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const packageRoot = path.resolve(__dirname, "..");
const SHEET_ORDER = [
  "Cover",
  "Modules",
  "Driver Inputs",
  "KPI Schedule",
  "Forecast Model",
  "Operating Scenarios",
  "Monitoring",
  "Sources & Audit",
  "Checks",
];

function parseArgs(argv) {
  const args = { render: "true" };
  for (let index = 2; index < argv.length; index += 1) {
    if (!argv[index].startsWith("--")) continue;
    const key = argv[index].slice(2);
    args[key] = argv[index + 1] && !argv[index + 1].startsWith("--") ? argv[++index] : true;
  }
  for (const key of ["ticker", "runId", "model", "sources", "output", "audit", "previewDir"]) {
    if (!args[key] || args[key] === true) throw new Error(`--${key} is required`);
  }
  args.ticker = String(args.ticker).toUpperCase();
  if (!/^[A-Z][A-Z0-9.-]{0,11}$/.test(args.ticker)) throw new Error("--ticker is invalid");
  if (path.extname(String(args.output)).toLowerCase() !== ".xlsx") throw new Error("--output must end in .xlsx");
  return args;
}

function absolute(value) {
  return path.isAbsolute(String(value)) ? String(value) : path.resolve(packageRoot, String(value));
}

function compileWorkbookModel(model) {
  const graph = model.workbookModel;
  if (!graph || graph.schemaVersion !== "business-drivers-workbook-model-v1") {
    throw new Error("businessDrivers.workbookModel v1 is required for an executable Driver model");
  }
  const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
  const rows = new Map(nodes.map((node, index) => [node.nodeId, index + 5]));
  if (!nodes.length || rows.size !== nodes.length) throw new Error("workbookModel nodes must be nonempty and unique");
  const excelFormula = (formula) => `=${String(formula).replace(/@\{([A-Za-z][A-Za-z0-9_.:-]{0,95})\}/g, (_match, nodeId) => {
    const row = rows.get(nodeId);
    if (!row) throw new Error(`workbookModel formula references unknown node ${nodeId}`);
    return `E${row}`;
  })}`;
  return { graph, nodes, rows, excelFormula };
}

function scenarioCompletenessFormula(bindings) {
  const items = Array.isArray(bindings) ? bindings : [];
  if (!items.length) throw new Error("scenarioOutputBindings must be nonempty");
  const scenarioRange = "'Operating Scenarios'!$A$5:$A$1000";
  const metricRange = "'Operating Scenarios'!$C$5:$C$1000";
  const periodRange = "'Operating Scenarios'!$D$5:$D$1000";
  const helperEndRow = 12 + items.length;
  const clauses = [
    `COUNTA(${scenarioRange})=${items.length}`,
    `COUNTA(${metricRange})=${items.length}`,
    `COUNTA(${periodRange})=${items.length}`,
    `COUNTIF($D$13:$D$${helperEndRow},"OK")=${items.length}`,
  ];
  return `=IF(AND(${clauses.join(",")}),"OK","FAIL")`;
}

function scenarioCoordinateCheckFormula(row) {
  return `=IF(COUNTIFS('Operating Scenarios'!$A$5:$A$1000,A${row},'Operating Scenarios'!$C$5:$C$1000,B${row},'Operating Scenarios'!$D$5:$D$1000,C${row})=1,"OK","FAIL")`;
}

function cell(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "number" || typeof value === "boolean") return value;
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

function ids(value) {
  return Array.isArray(value) ? value.map(String).filter(Boolean).join(", ") : "";
}

function getSheet(workbook, name) {
  try { return workbook.worksheets.getItem(name); } catch { return workbook.worksheets.add(name); }
}

function initialize(workbook) {
  for (const name of SHEET_ORDER) getSheet(workbook, name);
}

function title(sheet, headline, subtitle, columns) {
  sheet.showGridLines = false;
  const first = sheet.getRangeByIndexes(0, 0, 1, columns);
  first.merge();
  first.values = [[headline]];
  first.format = { fill: "#1F4E78", font: { bold: true, color: "#FFFFFF", size: 15 } };
  const second = sheet.getRangeByIndexes(1, 0, 1, columns);
  second.merge();
  second.values = [[subtitle]];
  second.format = { font: { italic: true, color: "#4F5B66" }, wrapText: true };
}

function table(sheet, row, headers, rows) {
  const values = [headers, ...rows];
  const range = sheet.getRangeByIndexes(row - 1, 0, values.length, headers.length);
  range.values = values;
  range.format.wrapText = true;
  const header = sheet.getRangeByIndexes(row - 1, 0, 1, headers.length);
  header.format = { fill: "#D9EAF7", font: { bold: true }, wrapText: true };
  if (rows.length) sheet.getRangeByIndexes(row, 0, rows.length, headers.length).format.rowHeightPx = 48;
}

function widths(sheet, values) {
  values.forEach((width, index) => { sheet.getRangeByIndexes(0, index, 1, 1).format.columnWidthPx = width; });
}

function sourceRows(sourceDoc) {
  const values = Array.isArray(sourceDoc) ? sourceDoc : Array.isArray(sourceDoc?.sources) ? sourceDoc.sources : [];
  return values.map((source) => [
    cell(source.id), cell(source.title || source.name), cell(source.publishedAt || source.asOfDate),
    cell(source.type), source.primary === true ? "primary" : cell(source.authority || source.confidence),
    cell(source.url || source.path), ids(source.itemsSupported), cell(source.notes),
  ]);
}

function addCover(workbook, args, model, calculatedHash) {
  const sheet = getSheet(workbook, "Cover");
  title(sheet, `${args.ticker} Business Drivers Model`, "Executable local input/formula model; not a second recommendation, a substitute for the main 14-tab Sheet, or proof of native Google delivery.", 8);
  const bindings = [
    ["Ticker", args.ticker], ["Run ID", args.runId], ["Model version", model.modelVersion],
    ["Economic model SHA-256", calculatedHash], ["Model as-of date", model.modelAsOfDate],
    ["Decision as-of date", model.decisionAsOfDate], ["Model status", model.modelStatus],
    ["Data quality", model.dataQuality], ["Decision integration", model.decisionIntegration?.status],
    ["Valuation input bindings", (model.decisionIntegration?.inputBindings || []).length],
    ["Local artifact identity", "HASHED_AFTER_EXPORT_BY_DIRECT_XLSX_AUDIT"],
    ["Native Google Sheet", "NOT_CREATED_BY_LOCAL_BUILDER"],
  ].map((row) => row.map(cell));
  table(sheet, 4, ["Binding", "Value"], bindings);
  sheet.getRange("A4:A16").format.font = { bold: true };
  sheet.getRange("B15:B16").format = { fill: "#FFF2CC", wrapText: true };
  sheet.getRange("A19:H19").merge();
  sheet.getRange("A19").values = [[cell(model.headline)]];
  sheet.getRange("A19:H19").format = { font: { bold: true }, wrapText: true };
  sheet.getRange("A21:H23").merge();
  sheet.getRange("A21").values = [[cell(model.evidenceBoundary)]];
  sheet.getRange("A21:H23").format.wrapText = true;
  widths(sheet, [210, 460, 110, 110, 110, 110, 110, 110]);
  sheet.freezePanes.freezeRows(4);
}

function addModules(workbook, model) {
  const sheet = getSheet(workbook, "Modules");
  title(sheet, "Operating-module dispositions", "All five controlled lenses are visible, including explicit disclosure gaps.", 8);
  table(sheet, 4, ["Module ID", "Lens", "Label", "Status", "Rationale", "Driver IDs", "KPI IDs", "Source IDs"],
    (model.modules || []).map((item) => [cell(item.moduleId), cell(item.lens), cell(item.label), cell(item.status), cell(item.rationale), ids(item.driverIds), ids(item.kpiIds), ids(item.sourceIds)]));
  widths(sheet, [180, 150, 220, 155, 420, 250, 250, 220]);
  sheet.freezePanes.freezeRows(4);
}

function addDrivers(workbook, model) {
  const sheet = getSheet(workbook, "Driver Inputs");
  title(sheet, "Driver evidence map", "Narrative base-assumption and sensitivity evidence only. Editable numeric inputs are the yellow cells on Forecast Model.", 10);
  table(sheet, 4, ["Driver ID", "Module", "Label", "Evidence class", "Base assumption", "Sensitivity", "Investment implication", "Sources", "Context claims", "Memo bridges"],
    (model.drivers || []).map((item) => [cell(item.driverId), cell(item.moduleId), cell(item.label), cell(item.evidenceClass), cell(item.baseAssumption), cell(item.sensitivity), cell(item.investmentImplication), ids(item.sourceIds), ids(item.contextClaimIds), ids(item.decisionBridgeIds)]));
  widths(sheet, [180, 160, 220, 120, 340, 300, 350, 220, 220, 220]);
  sheet.freezePanes.freezeRows(4);
}

function addKpis(workbook, model) {
  const sheet = getSheet(workbook, "KPI Schedule");
  title(sheet, "KPI schedule", "Reported, derived, assumed, allocated, backsolved, proxy, and scenario values remain labeled.", 10);
  table(sheet, 4, ["KPI ID", "Module", "Label", "Period", "Value", "Unit", "Evidence class", "Formula", "Interpretation", "Sources"],
    (model.kpis || []).map((item) => [cell(item.kpiId), cell(item.moduleId), cell(item.label), cell(item.period), cell(item.value), cell(item.unit), cell(item.evidenceClass), cell(item.formula), cell(item.interpretation), ids(item.sourceIds)]));
  widths(sheet, [180, 150, 250, 120, 115, 100, 120, 300, 390, 220]);
  sheet.freezePanes.freezeRows(4);
}

function addForecast(workbook, model, compiled) {
  const sheet = getSheet(workbook, "Forecast Model");
  title(sheet, "Executable forecast model", "Yellow cells are editable typed inputs; blue cells are constrained formulas compiled from the canonical workbook-model DAG.", 10);
  table(sheet, 4, ["Node ID", "Label", "Period", "Unit", "Value / Formula", "Kind", "Evidence class", "Source IDs", "Canonical formula", "Editable"],
    compiled.nodes.map((node) => [cell(node.nodeId), cell(node.label), cell(node.period), cell(node.unit), node.kind === "input" ? cell(node.value) : "", cell(node.kind), cell(node.evidenceClass), ids(node.sourceIds), cell(node.formula), node.kind === "input" ? "YES" : "NO"]));
  compiled.nodes.forEach((node) => {
    const row = compiled.rows.get(node.nodeId);
    const range = sheet.getRange(`E${row}`);
    if (node.kind === "formula") {
      range.formulas = [[compiled.excelFormula(node.formula)]];
      range.format = { fill: "#D9EAF7", font: { color: "#1F4E78" } };
    } else {
      range.format = { fill: "#FFF2CC", font: { color: "#0000FF" } };
    }
  });
  const bindingsRow = 7 + compiled.nodes.length;
  table(sheet, bindingsRow, ["Metric ID", "Period", "Node ID", "Node cell"],
    (compiled.graph.outputBindings || []).map((item) => [cell(item.metricId), cell(item.period), cell(item.nodeId), `E${compiled.rows.get(item.nodeId)}`]));
  widths(sheet, [190, 250, 120, 100, 130, 90, 120, 220, 330, 80]);
  sheet.freezePanes.freezeRows(4);
}

function addScenarios(workbook, model, compiled) {
  const sheet = getSheet(workbook, "Operating Scenarios");
  title(sheet, "Operating scenarios", "Every scenario coordinate is formula-linked to the same canonical workbook-model DAG; these are not valuation scenarios.", 8);
  const scenarios = new Map((model.scenarios || []).map((scenario) => [scenario.id, scenario]));
  const rows = (compiled.graph.scenarioOutputBindings || []).map((binding) => {
    const scenario = scenarios.get(binding.scenarioId) || {};
    return [cell(binding.scenarioId), cell(scenario.probability), cell(binding.metricId), cell(binding.period), "", cell(binding.nodeId), cell(scenario.interpretation), ids(scenario.sourceIds)];
  });
  table(sheet, 4, ["Scenario", "Probability", "Metric", "Period", "Formula value", "Node ID", "Interpretation", "Sources"], rows);
  (compiled.graph.scenarioOutputBindings || []).forEach((binding, index) => {
    sheet.getRange(`E${index + 5}`).formulas = [[`='Forecast Model'!E${compiled.rows.get(binding.nodeId)}`]];
  });
  widths(sheet, [110, 100, 220, 125, 115, 480, 220]);
  sheet.freezePanes.freezeRows(4);
}

function addMonitoring(workbook, model) {
  const sheet = getSheet(workbook, "Monitoring");
  title(sheet, "Monitoring and sensitivities", "Every modeled driver should map to an observable threshold and an explicit sensitivity.", 7);
  const monitors = (model.monitoring || []).map((item) => [cell(item.itemId), cell(item.observable), cell(item.threshold), cell(item.investmentImpact), ids(item.driverIds), ids(item.sourceIds)]);
  table(sheet, 4, ["Monitor ID", "Observable", "Threshold", "Investment impact", "Driver IDs", "Sources"], monitors);
  const row = monitors.length + 7;
  table(sheet, row, ["Sensitivity ID", "Label", "Change", "Impact", "Driver IDs", "Sources"],
    (model.sensitivities || []).map((item) => [cell(item.sensitivityId), cell(item.label), cell(item.change), cell(item.impact), ids(item.driverIds), ids(item.sourceIds)]));
  widths(sheet, [180, 350, 380, 400, 240, 220]);
  sheet.freezePanes.freezeRows(4);
}

function referencedSourceIds(value) {
  const found = new Set();
  const visit = (current, key = "") => {
    if (Array.isArray(current)) {
      if (["sourceIds", "forecastSourceIds", "actualSourceIds", "primarySourceIds"].includes(key)) current.forEach((item) => found.add(String(item)));
      current.forEach((item) => visit(item, key));
    } else if (current && typeof current === "object") {
      for (const [childKey, child] of Object.entries(current)) visit(child, childKey);
    }
  };
  visit(value);
  return found;
}

function addSources(workbook, model, sourceDoc) {
  const sheet = getSheet(workbook, "Sources & Audit");
  title(sheet, "Sources and audit", "The model source-ID set must resolve to the canonical source ledger.", 8);
  const rows = sourceRows(sourceDoc);
  table(sheet, 4, ["Source ID", "Title", "Published", "Type", "Authority", "URL / path", "Items supported", "Notes"], rows);
  const known = new Set(rows.map((row) => row[0]));
  const used = referencedSourceIds(model);
  const missing = [...used].filter((sourceId) => !known.has(sourceId)).sort();
  sheet.getRange("J4:K6").values = [["Ledger source count", rows.length], ["Referenced source IDs", used.size], ["Missing source IDs", missing.join(", ")]];
  sheet.getRange("J4:J6").format = { fill: "#D9EAF7", font: { bold: true } };
  widths(sheet, [190, 330, 105, 110, 110, 430, 280, 280, 30, 180, 280]);
  sheet.freezePanes.freezeRows(4);
  return { known, used, missing };
}

function addChecks(workbook, compiled) {
  const sheet = getSheet(workbook, "Checks");
  title(sheet, "Driver workbook checks", "Local checks do not constitute native Google Sheet verification.", 6);
  const scenarioBindings = compiled.graph.scenarioOutputBindings || [];
  const rows = [
    ["DRV-001", "model_version", "", "Cover!B7", "business-drivers-v2"],
    ["DRV-002", "model_hash", "", "Cover!B8", "64 lowercase hex"],
    ["DRV-003", "source_coverage", "", "Sources & Audit!K6", "blank"],
    ["DRV-004", "scenario_set", "", "Operating Scenarios!A5:D1000", `${scenarioBindings.length} exact bear/base/bull output coordinates`],
    ["DRV-005", "external_delivery_boundary", "", "Cover!B16", "NOT_CREATED_BY_LOCAL_BUILDER"],
  ];
  table(sheet, 4, ["Check ID", "Semantic key", "Status", "Evidence", "Expected"], rows);
  sheet.getRange("C5:C9").formulas = [
    ['=IF(\'Cover\'!B7="business-drivers-v2","OK","FAIL")'],
    ['=IF(LEN(\'Cover\'!B8)=64,"OK","FAIL")'],
    ['=IF(LEN(\'Sources & Audit\'!K6)=0,"OK","FAIL")'],
    [scenarioCompletenessFormula(scenarioBindings)],
    ['=IF(\'Cover\'!B16="NOT_CREATED_BY_LOCAL_BUILDER","OK","FAIL")'],
  ];
  table(
    sheet,
    12,
    ["Expected scenario", "Expected metric", "Expected period", "Observed exactly once"],
    scenarioBindings.map((binding) => [
      cell(binding.scenarioId), cell(binding.metricId), cell(binding.period), "",
    ]),
  );
  scenarioBindings.forEach((_binding, index) => {
    const row = index + 13;
    sheet.getRange(`D${row}`).formulas = [[scenarioCoordinateCheckFormula(row)]];
  });
  widths(sheet, [110, 220, 90, 300, 260, 120]);
  sheet.freezePanes.freezeRows(4);
}

function semanticAudit(args, model, calculatedHash, sourceAudit, compiled) {
  const lenses = new Set((model.modules || []).map((item) => item.lens));
  const expectedLenses = ["demand", "capacity", "product", "deployment_margin", "unit_economics"];
  const scenarioIds = new Set((model.scenarios || []).map((item) => String(item.id || "").toLowerCase()));
  const checks = [
    ["DRV-001", model.modelVersion === "business-drivers-v2"],
    ["DRV-002", model.modelSha256 === calculatedHash && (model.economicModelSha256 || model.modelSha256) === calculatedHash],
    ["DRV-003", expectedLenses.every((lens) => lenses.has(lens)) && lenses.size === expectedLenses.length],
    ["DRV-004", sourceAudit.missing.length === 0],
    ["DRV-005", ["bear", "base", "bull"].every((id) => scenarioIds.has(id)) && scenarioIds.size === 3],
    ["DRV-006", args.ticker === String(model.ticker || args.ticker).toUpperCase()],
    ["DRV-007", compiled.nodes.some((node) => node.kind === "input") && compiled.nodes.some((node) => node.kind === "formula")],
    ["DRV-008", (compiled.graph.outputBindings || []).length === (model.forecastSeries || []).length * (model.forecastPeriods || []).length],
    ["DRV-009", (compiled.graph.scenarioOutputBindings || []).length === (model.scenarios || []).reduce((count, scenario) => count + (scenario.outputs || []).length, 0)],
  ].map(([id, ok]) => ({ id, status: ok ? "OK" : "FAIL" }));
  return { pass: checks.every((item) => item.status === "OK"), checks };
}

async function main() {
  const args = parseArgs(process.argv);
  const model = JSON.parse(await fs.readFile(absolute(args.model), "utf8"));
  const sourceDoc = JSON.parse(await fs.readFile(absolute(args.sources), "utf8"));
  if (model.modelVersion !== "business-drivers-v2") throw new Error("--model must contain business-drivers-v2");
  const modelValidation = spawnSync("python3", [path.join(__dirname, "business_drivers_workbook_contract.py"), absolute(args.model)], {
    cwd: packageRoot,
    encoding: "utf8",
  });
  if (modelValidation.status !== 0) {
    if (modelValidation.stdout) process.stderr.write(modelValidation.stdout);
    if (modelValidation.stderr) process.stderr.write(modelValidation.stderr);
    throw new Error("canonical workbookModel validation failed");
  }
  const modelPreflight = JSON.parse(modelValidation.stdout);
  const calculatedHash = modelPreflight.economicModelSha256;
  const compiled = compileWorkbookModel(model);

  const workbook = Workbook.create();
  initialize(workbook);
  addCover(workbook, args, model, calculatedHash);
  addModules(workbook, model);
  addDrivers(workbook, model);
  addKpis(workbook, model);
  addForecast(workbook, model, compiled);
  addScenarios(workbook, model, compiled);
  addMonitoring(workbook, model);
  const sourceAudit = addSources(workbook, model, sourceDoc);
  addChecks(workbook, compiled);

  const inspect = await workbook.inspect({ kind: "sheet,formula", maxChars: 9000, tableMaxRows: 8, tableMaxCols: 12 });
  const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 200 }, summary: "driver formula error scan" });
  const outputPath = absolute(args.output);
  const previewDir = absolute(args.previewDir);
  await fs.mkdir(path.dirname(outputPath), { recursive: true });
  await fs.mkdir(previewDir, { recursive: true });
  if (args.render !== "false") {
    for (let index = 0; index < SHEET_ORDER.length; index += 1) {
      const name = SHEET_ORDER[index];
      const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      const blob = await workbook.render({ sheetName: name, autoCrop: "all", scale: 1, format: "png" });
      await fs.writeFile(path.join(previewDir, `${String(index + 1).padStart(2, "0")}-${slug}.png`), new Uint8Array(await blob.arrayBuffer()));
    }
  }
  const exported = await SpreadsheetFile.exportXlsx(workbook);
  await exported.save(outputPath);
  const workbookSha256 = crypto.createHash("sha256").update(await fs.readFile(outputPath)).digest("hex");
  const semantic = semanticAudit(args, model, calculatedHash, sourceAudit, compiled);
  const auditPath = absolute(args.audit);
  await fs.mkdir(path.dirname(auditPath), { recursive: true });
  if (!semantic.pass) throw new Error(`semantic driver-evidence checks failed: ${JSON.stringify(semantic.checks)}`);
  const auditTool = path.join(__dirname, "audit_business_drivers_workbook.py");
  const auditRun = spawnSync("python3", [auditTool, outputPath, absolute(args.model), "--ticker", args.ticker, "--run-id", args.runId, "--output", auditPath], {
    cwd: packageRoot,
    encoding: "utf8",
  });
  if (auditRun.stdout) process.stdout.write(auditRun.stdout);
  if (auditRun.stderr) process.stderr.write(auditRun.stderr);
  if (auditRun.status !== 0) throw new Error("direct exported Driver workbook audit failed");
  console.log(JSON.stringify({
    ok: true,
    output: outputPath,
    audit: auditPath,
    previewDir,
    workbookSha256,
    sourceWorkbookSha256: workbookSha256,
    sourceWorkbookSha256Meaning: "compatibility alias for the exported 9-tab Driver XLSX byte SHA-256",
    artifactType: "audited_executable_driver_workbook",
    executableLocalDriverModelDelivered: true,
    nativeGoogleDriverSheetCreated: false,
    providerReadbackVerified: false,
    externalNextAction: "Create the native Driver Sheet with an authenticated Google adapter and verify its separately captured provider envelope; the local executable workbook cannot substitute for that delivery gate.",
  }, null, 2));
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
