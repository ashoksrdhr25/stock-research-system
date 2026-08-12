import { createHash } from "node:crypto";

const PUBLICATION_MODES = new Set(["full", "research_only", "legacy"]);
const DATA_QUALITY_VALUES = new Set(["complete", "partial", "blocked"]);
const RECOMMENDATION_CLASSES = new Set(["buy", "watch", "avoid"]);
const EVIDENCE_CONFIDENCE_VALUES = new Set(["high", "medium", "low"]);
const TECHNICAL_POSTURES = new Set(["entry_supported", "wait_for_retest", "wait_for_reclaim", "no_technical_entry"]);
const TWO_X_VERDICTS = new Set(["credible", "bull_case_only", "not_credible"]);
const ANALYSIS_COVERAGE_KEYS = [
  "financials", "earnings_catalysts", "balance_sheet", "market_landscape", "competition",
  "game_theory", "social_customer_evidence", "business_drivers", "gtm", "leadership",
];
const ANALYSIS_COVERAGE_STATUSES = new Set(["complete", "partial_with_explicit_gaps", "insufficient_disclosure", "not_applicable"]);
const ANALYSIS_COVERAGE_MATERIALITY = new Set(["material", "supporting", "not_material"]);
const SCENARIO_IDS = new Set(["bear", "base", "bull"]);
const BUSINESS_ARCHETYPES = new Set([
  "subscription_saas", "usage_based", "transactional", "marketplace", "hardware_systems", "semiconductor",
  "biopharma", "financials", "consumer", "industrial", "energy_resources", "mixed", "other",
]);
const BRIDGE_STATUSES = new Set(["supporting_only", "proposed", "applied", "rejected"]);
const DECISION_BRIDGE_TARGETS = new Set(["thesis", "catalyst", "risk", "invalidation", "way_to_be_wrong"]);
const MODEL_BRIDGE_TARGETS = new Set([
  "scenario_probability",
  "revenue_growth",
  "ebitda_margin",
  "ev_ebitda_multiple",
  "diluted_shares",
  "scenario_note",
]);
const FORBIDDEN_TECHNICAL_TARGET = /(technical|support|resistance|trend|wave|ohlcv|volume|momentum|rsi|dma|moving[_ -]?average|atr|stop|buy[_ -]?zone|price[_ -]?level|breakout|retest)/i;
const GOOGLE_SHEET_URL = /^https:\/\/docs\.google\.com\/spreadsheets\/d\/[A-Za-z0-9_-]+(?:\/|$)/;
const ISO_DATE = /^(\d{4}-\d{2}-\d{2})/;
const SOURCE_ID = /^[A-Za-z0-9][A-Za-z0-9._:-]*$/;
const IGNORED_SOURCE_MARKERS = new Set(["", "n/a", "na", "none", "inference", "internal calculation", "not applicable"]);
const PREPROFIT_V4_SCHEMA = "scenario-policy-v4";
const PREPROFIT_V4_POLICY_ID = "preprofit_capital_intensive_peer_forward_gp";
const PREPROFIT_V4_METHOD = "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1";
const PREPROFIT_V4_STATUS = "preprofit_capital_intensive_v1_qualified";
const PREPROFIT_V5_SCHEMA = "scenario-policy-v5";
const PREPROFIT_V5_INPUT_SCHEMA = "scenario-policy-input-v5";
const PREPROFIT_V5_TARGET_SCHEMA = "preprofit-capital-intensive-target-block-v2";
const PREPROFIT_V5_PEER_SCHEMA = "predeclared-peer-set-v2";
const PREPROFIT_V5_CLAIM_SCHEMA = "controlled-capital-claims-v1";
const PREPROFIT_V5_METHOD = "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2";
const PREPROFIT_V5_STATUS = "preprofit_capital_intensive_v2_qualified";
const PREPROFIT_V5_POLICY_SET = "valuation-policy-set-v3";
const PREPROFIT_V5_TARGET_FIELDS = new Set([
  "id", "probability", "revenueMultiplier", "grossMarginDelta", "peerYieldQuantile", "forwardGrossProfitYield",
  "revenue", "grossMargin", "grossProfit", "enterpriseValue", "commonValuePoolAdjustmentBeforeConvertibleClaims",
  "commonValuePoolBeforeConvertibleClaims", "baseDilutedShares", "incrementalConvertibleShares", "postConversionShares",
  "convertibleDilutionFactor", "capitalClaimSettlements", "preContingentTargetPrice",
  "applicableContingentDilutionEffectIds", "applicableContingentDilutionEffects", "incrementalContingentShares",
  "dilutedShares", "contingentDilutionFactor", "dilutionFactor", "targetPrice",
]);
const PREPROFIT_V5_CAPITAL_CLAIM_TYPES = new Set(["convertible_debt", "convertible_preferred", "nonconvertible_preferred"]);
const PREPROFIT_V5_CONVERTIBLE_TYPES = new Set(["convertible_debt", "convertible_preferred"]);
const PREPROFIT_PRIMARY_SOURCE_AUTHORITIES = new Set([
  "primary",
  "company_primary",
  "regulator_primary",
  "primary_research",
  "market_data",
]);
const PREPROFIT_V4_PROBABILITIES = { bear: 0.25, base: 0.5, bull: 0.25 };
const PREPROFIT_V4_SENSITIVITIES = {
  bear: { revenueMultiplier: 0.9, grossMarginDelta: -0.02, peerYieldQuantile: "q75" },
  base: { revenueMultiplier: 1, grossMarginDelta: 0, peerYieldQuantile: "q50" },
  bull: { revenueMultiplier: 1.1, grossMarginDelta: 0.02, peerYieldQuantile: "q25" },
};
const PREPROFIT_V4_TARGET_FIELDS = new Set([
  "id", "probability", "revenueMultiplier", "grossMarginDelta", "peerYieldQuantile", "forwardGrossProfitYield",
  "revenue", "grossMargin", "grossProfit", "enterpriseValue", "netFundingAdjustment", "equityValue",
  "baseDilutedShares", "applicableContingentDilutionEffectIds", "applicableContingentDilutionEffects",
  "incrementalContingentShares", "dilutedShares", "dilutionFactor", "preContingentTargetPrice", "targetPrice",
]);
const PREPROFIT_V4_ORDINARY_CLAIM_TYPES = new Set([
  "restricted_stock_units",
  "performance_share_units_maximum",
  "employee_options_gross",
  "noncontingent_warrants_gross",
  "other_equity_settled_gross",
]);
const PREPROFIT_V4_SCENARIO_ORDER = ["bear", "base", "bull"];

function fail(message) {
  throw new Error(`Publication gate failed: ${message}`);
}

function isRecord(value) {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function canonicalJsonValue(value) {
  if (Array.isArray(value)) return value.map(canonicalJsonValue);
  if (isRecord(value)) return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonicalJsonValue(value[key])]));
  return value;
}

function canonicalPythonFloat(value) {
  if (!Number.isFinite(value)) fail("V4 canonical hashes cannot contain non-finite numbers");
  if (Object.is(value, -0)) return "-0.0";
  if (value === 0) return "0.0";

  const sign = value < 0 ? "-" : "";
  const shortest = String(Math.abs(value)).toLowerCase();
  const exponentIndex = shortest.indexOf("e");
  let exponent;
  let digits;

  if (exponentIndex >= 0) {
    const significand = shortest.slice(0, exponentIndex);
    exponent = Number(shortest.slice(exponentIndex + 1));
    digits = significand.replace(".", "");
  } else {
    const [integerPart, fractionPart = ""] = shortest.split(".");
    if (integerPart !== "0") {
      exponent = integerPart.length - 1;
      digits = `${integerPart}${fractionPart}`;
    } else {
      const firstNonZero = fractionPart.search(/[1-9]/);
      exponent = -(firstNonZero + 1);
      digits = fractionPart.slice(firstNonZero);
    }
  }

  // Python float repr switches to scientific notation outside [-4, 15],
  // while ECMAScript Number#toString uses the wider [-6, 20] window. Both
  // start from the same shortest round-trippable decimal digits, so only the
  // notation boundary and exponent spelling need to be normalized here.
  if (exponent < -4 || exponent >= 16) {
    digits = digits.replace(/0+$/, "");
    const significand = digits.length === 1 ? digits : `${digits[0]}.${digits.slice(1)}`;
    const exponentSign = exponent < 0 ? "-" : "+";
    const exponentDigits = String(Math.abs(exponent)).padStart(2, "0");
    return `${sign}${significand}e${exponentSign}${exponentDigits}`;
  }

  return `${sign}${shortest}${shortest.includes(".") ? "" : ".0"}`;
}

function canonicalPythonJson(value, key = "") {
  if (value === null) return "null";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "string") return JSON.stringify(value);
  if (typeof value === "number") {
    return key === "horizonMonths" || key === "peerCount"
      || ([
        "additionalCapitalClaimDistributionsUsdMillions",
        "convertibleCapitalClaimValueLocalCurrencyMillions",
        "fixedPreferredClaimsLocalCurrencyMillions",
        "fixedPreferredClaimsUsdMillions",
        "incrementalContingentShares",
        "ordinaryDilutiveShares",
      ].includes(key) && value === 0)
      ? String(value)
      : canonicalPythonFloat(value);
  }
  if (Array.isArray(value)) return `[${value.map((item) => canonicalPythonJson(item, key)).join(",")}]`;
  if (isRecord(value)) {
    return `{${Object.keys(value).sort().map((childKey) => `${JSON.stringify(childKey)}:${canonicalPythonJson(value[childKey], childKey)}`).join(",")}}`;
  }
  fail("V4 canonical hashes require JSON-only values");
}

export function canonicalPolicySha256(value) {
  return createHash("sha256").update(canonicalPythonJson(value), "utf8").digest("hex");
}

function canonicalEqual(left, right) {
  return JSON.stringify(canonicalJsonValue(left)) === JSON.stringify(canonicalJsonValue(right));
}

function exactKeys(value, expected, label) {
  if (!isRecord(value)) fail(`${label} must be an object`);
  const actual = Object.keys(value);
  const missing = [...expected].filter((key) => !actual.includes(key));
  const extras = actual.filter((key) => !expected.has(key));
  if (missing.length || extras.length) fail(`${label} requires exact fields; missing=${missing.join(",") || "none"}, extras=${extras.join(",") || "none"}`);
  return value;
}

function requireSha256(value, label) {
  const text = requireText(value, label);
  if (!/^[a-f0-9]{64}$/.test(text)) fail(`${label} must be a lowercase SHA-256`);
  return text;
}

function isPreprofitV5Snapshot(snapshot) {
  const policy = snapshot?.valuation?.scenarioPolicy;
  return policy?.schemaVersion === PREPROFIT_V5_SCHEMA
    || policy?.methodVersion === PREPROFIT_V5_METHOD
    || snapshot?.publication?.valuationPolicyStatus === PREPROFIT_V5_STATUS
    || snapshot?.audit?.valuationPolicy?.schemaVersion === PREPROFIT_V5_SCHEMA
    || snapshot?.audit?.valuationPolicy?.methodVersion === PREPROFIT_V5_METHOD;
}

function isPreprofitV4Snapshot(snapshot) {
  if (isPreprofitV5Snapshot(snapshot)) return false;
  const policy = snapshot?.valuation?.scenarioPolicy;
  return policy?.schemaVersion === PREPROFIT_V4_SCHEMA
    || policy?.methodVersion === PREPROFIT_V4_METHOD
    || snapshot?.publication?.valuationPolicyStatus === PREPROFIT_V4_STATUS
    || snapshot?.audit?.valuationPolicy?.schemaVersion === PREPROFIT_V4_SCHEMA
    || snapshot?.audit?.valuationPolicy?.methodVersion === PREPROFIT_V4_METHOD;
}

function requireText(value, label) {
  if (typeof value !== "string" || !value.trim()) fail(`${label} is required`);
  return value.trim();
}

function requireArray(value, label, { nonEmpty = false } = {}) {
  if (!Array.isArray(value)) fail(`${label} must be an array`);
  if (nonEmpty && value.length === 0) fail(`${label} must not be empty`);
  return value;
}

function requireFinite(value, label) {
  if (typeof value !== "number" || !Number.isFinite(value)) fail(`${label} must be a finite number`);
  return value;
}

function requireNull(value, label) {
  if (value !== null) fail(`${label} must be null when no investment decision is issued`);
  return null;
}

function nearlyEqual(left, right, tolerance = 1e-6) {
  return Math.abs(left - right) <= tolerance;
}

function requireEnum(value, allowed, label) {
  const text = requireText(value, label);
  if (!allowed.has(text)) fail(`${label} has unsupported value ${text}`);
  return text;
}

function requirePriceRange(value, label, { nullable = false } = {}) {
  if (value === null && nullable) return null;
  if (!Array.isArray(value) || value.length !== 2) fail(`${label} must be a two-price array${nullable ? " or null" : ""}`);
  const low = requireFinite(value[0], `${label}.0`);
  const high = requireFinite(value[1], `${label}.1`);
  if (low <= 0 || high <= 0 || low > high) fail(`${label} must be a positive ascending price range`);
  return [low, high];
}

function rangesEqual(left, right, tolerance = 1e-6) {
  if (left === null || right === null) return left === right;
  return nearlyEqual(left[0], right[0], tolerance) && nearlyEqual(left[1], right[1], tolerance);
}

function assertPublicationMetadata(snapshot, mode) {
  if (!isRecord(snapshot.publication)) fail("publication metadata is required");
  if (snapshot.publication.mode !== mode) fail(`publication mode ${snapshot.publication.mode} does not match registry mode ${mode}`);
  const expectedPolicy = mode === "full"
    ? "deterministic-decision-v1"
    : mode === "research_only"
      ? "research-only-v1"
      : "legacy-unqualified";
  if (snapshot.publication.policyVersion !== expectedPolicy) {
    fail(`${mode} reports require publication policy ${expectedPolicy}`);
  }
  const expectedValuationStatus = mode === "full"
    ? isPreprofitV5Snapshot(snapshot)
      ? PREPROFIT_V5_STATUS
      : isPreprofitV4Snapshot(snapshot)
        ? PREPROFIT_V4_STATUS
        : "legacy_relative_unqualified"
    : mode === "research_only"
      ? "policy_ineligible"
      : "legacy_unqualified";
  if (snapshot.publication.valuationPolicyStatus !== expectedValuationStatus) {
    fail(`${mode} reports require valuation policy status ${expectedValuationStatus}`);
  }
  if (snapshot.publication.strongBuyAuthorized !== false) {
    fail("Strong Buy must remain disabled until outcome calibration authorizes it");
  }
}

function datePrefix(value, label, { required = true } = {}) {
  if (typeof value !== "string") {
    if (!required) return null;
    fail(`${label} must contain an ISO date`);
  }
  const match = value.match(ISO_DATE);
  if (!match || Number.isNaN(Date.parse(`${match[1]}T00:00:00Z`))) {
    if (!required) return null;
    fail(`${label} must contain an ISO date`);
  }
  return match[1];
}

function businessDaysBetween(earlier, later) {
  const start = new Date(`${earlier}T00:00:00Z`);
  const end = new Date(`${later}T00:00:00Z`);
  let days = 0;
  for (const cursor = new Date(start); cursor < end; cursor.setUTCDate(cursor.getUTCDate() + 1)) {
    const next = new Date(cursor);
    next.setUTCDate(next.getUTCDate() + 1);
    const day = next.getUTCDay();
    if (day !== 0 && day !== 6) days += 1;
  }
  return days;
}

function walk(value, visitor, path = []) {
  visitor(value, path);
  if (Array.isArray(value)) {
    value.forEach((item, index) => walk(item, visitor, [...path, String(index)]));
  } else if (isRecord(value)) {
    Object.entries(value).forEach(([key, child]) => walk(child, visitor, [...path, key]));
  }
}

function assertBasicPrivacy(snapshot) {
  const serialized = JSON.stringify(snapshot);
  const forbidden = [
    /(?:file:\/\/)?\/Users\//i,
    /(?:^|["'\s(=])(?:file:\/\/)?\/home\/[A-Za-z0-9._-]+\//i,
    /[A-Z]:\\Users\\/i,
    /Account\s*_?\s*Robinhood/i,
    /Portfolio_Positions/i,
    /Robinhood all transactions/i,
    /\b\d{3}-\d{2}-\d{4}\b/,
    /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i,
    /(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[=:]\s*["']?[^\s,"']+/i,
  ];
  const match = forbidden.find((pattern) => pattern.test(serialized));
  if (match) fail(`privacy scan matched ${match}`);
}

function assertPublicationSafeContent(snapshot) {
  assertBasicPrivacy(snapshot);
  const forbiddenValues = [
    { pattern: /\[object (?:Object|Array)\]/i, label: "serialized object text" },
    { pattern: /\b(?:sub-?agent|producer workspace|leakage canar(?:y|ies)|gold answer sheet|chain[- ]of[- ]thought)\b/i, label: "internal evaluation language" },
    { pattern: /\b(?:evaluator language|evaluation rubric|system prompt|model prompt)\b/i, label: "internal evaluation language" },
    { pattern: /\b(?:no production context packet|downstream publication artifact|workbook, site, writeback|internal process note)\b/i, label: "internal publication-process language" },
    { pattern: /\b(?:workflow discussion|used as workflow inspiration|research protocol adapted)\b/i, label: "internal workflow language" },
    { pattern: /\b(?:deterministic validator|skill validator|agent review|release gate|publication gate|workbook inspection|writeback manifest)\b/i, label: "internal validation language" },
    { pattern: /\b(?:local portfolio tracker|local portfolio context|account alias)\b/i, label: "private portfolio context" },
    { pattern: /#(?:REF!|DIV\/0!|VALUE!|NAME\?|NUM!|NULL!)/i, label: "spreadsheet formula error" },
  ];
  const forbiddenKeys = /^(?:rawTranscript|transcriptBody|transcriptText|fullTranscript|verbatimTranscript)$/i;
  walk(snapshot, (value, path) => {
    if (path[0] === "audit") return;
    const key = path.at(-1) || "";
    if (forbiddenKeys.test(key)) fail(`transcript body field ${path.join(".")} is forbidden`);
    if (typeof value !== "string") return;
    const match = forbiddenValues.find(({ pattern }) => pattern.test(value));
    if (match) fail(`${match.label} found at ${path.join(".") || "snapshot"}`);
  });
}

function parseSourceReferences(value) {
  const raw = Array.isArray(value) ? value : [value];
  return raw.flatMap((item) => {
    if (item === null || item === undefined) return [];
    if (typeof item !== "string") fail("sourceIds and primarySourceIds must contain text IDs");
    return item.split(/[;,|]/).map((part) => part.trim()).filter((part) => !IGNORED_SOURCE_MARKERS.has(part.toLowerCase()));
  });
}

export function collectReferencedSourceIds(snapshot) {
  const references = [];
  walk(snapshot, (value, path) => {
    const key = path.at(-1);
    if (key !== "sourceIds" && key !== "primarySourceIds") return;
    for (const id of parseSourceReferences(value)) references.push({ id, path: path.join(".") });
  });
  return references;
}

function assertSources(snapshot, analysisDate) {
  const sources = requireArray(snapshot.sources, "sources", { nonEmpty: true });
  const ids = new Set();
  for (const [index, source] of sources.entries()) {
    if (!isRecord(source)) fail(`sources.${index} must be an object`);
    const id = requireText(source.id, `sources.${index}.id`);
    if (!SOURCE_ID.test(id)) fail(`source ID ${id} is malformed`);
    if (ids.has(id)) fail(`source ID ${id} is duplicated`);
    ids.add(id);
    const sourceDate = datePrefix(source.date, `source ${id} date`);
    if (sourceDate > analysisDate) fail(`source ${id} is dated after the analysis as-of date`);
    requireText(source.type, `source ${id} type`);
    requireText(source.name, `source ${id} name`);
    requireText(source.use, `source ${id} use`);
    if (source.url !== null && source.url !== undefined && source.url !== "" && !/^https:\/\//i.test(source.url)) {
      fail(`source ${id} does not have a public HTTPS URL`);
    }
  }
  for (const reference of collectReferencedSourceIds(snapshot)) {
    if (!SOURCE_ID.test(reference.id)) fail(`source reference ${reference.id} at ${reference.path} is malformed`);
    if (!ids.has(reference.id)) fail(`source reference ${reference.id} at ${reference.path} does not resolve`);
  }
  return new Map(sources.map((source) => [source.id, source]));
}

function assertDataQuality(snapshot) {
  let count = 0;
  walk(snapshot, (value, path) => {
    if (path.at(-1) !== "dataQuality") return;
    count += 1;
    if (typeof value !== "string" || !DATA_QUALITY_VALUES.has(value)) {
      fail(`${path.join(".")} must be complete, partial, or blocked`);
    }
  });
  if (count === 0) fail("at least one dataQuality field is required");
}

function assertAnalysisCoverage(snapshot, schemaMatch, sourcesById) {
  const requiresCoverage = Number(schemaMatch?.[1]) > 1 || (Number(schemaMatch?.[1]) === 1 && Number(schemaMatch?.[2]) >= 9);
  if (snapshot.analysisCoverage === undefined) {
    if (requiresCoverage) fail("site snapshot schema 1.9+ requires analysisCoverage");
    return;
  }
  const coverage = exactKeys(snapshot.analysisCoverage, new Set(ANALYSIS_COVERAGE_KEYS), "analysisCoverage");
  const evidencePresent = {
    financials: snapshot.financials?.rows?.length > 0,
    earnings_catalysts: snapshot.earnings?.rows?.length > 0 || snapshot.earnings?.catalysts?.length > 0,
    balance_sheet: snapshot.balanceSheet?.history?.length > 0 || snapshot.balanceSheet?.debtSchedule?.length > 0 || snapshot.balanceSheet?.liquidity?.length > 0,
    market_landscape: snapshot.marketLandscape?.lanes?.length > 0 || snapshot.marketLandscape?.historicalWinners?.length > 0,
    competition: snapshot.competition?.powers?.length > 0 || snapshot.competition?.landscape?.length > 0,
    game_theory: snapshot.gameTheory?.players?.length > 0 || snapshot.gameTheory?.games?.length > 0,
    social_customer_evidence: snapshot.social?.length > 0 || snapshot.gtmMarket?.sentiment?.observations?.length > 0,
    business_drivers: Boolean(snapshot.businessDrivers),
    gtm: Boolean(snapshot.gtmMarket),
    leadership: Boolean(snapshot.leadershipExecution),
  };
  const itemFields = new Set(["status", "materiality", "rationale", "sourceIds", "knownOmissions", "readerImplication"]);
  for (const key of ANALYSIS_COVERAGE_KEYS) {
    const item = exactKeys(coverage[key], itemFields, `analysisCoverage.${key}`);
    const status = requireEnum(item.status, ANALYSIS_COVERAGE_STATUSES, `analysisCoverage.${key}.status`);
    const materiality = requireEnum(item.materiality, ANALYSIS_COVERAGE_MATERIALITY, `analysisCoverage.${key}.materiality`);
    requireText(item.rationale, `analysisCoverage.${key}.rationale`);
    requireText(item.readerImplication, `analysisCoverage.${key}.readerImplication`);
    const sourceIds = requireArray(item.sourceIds, `analysisCoverage.${key}.sourceIds`);
    for (const sourceId of sourceIds) if (!sourcesById.has(requireText(sourceId, `analysisCoverage.${key}.sourceId`))) fail(`analysisCoverage.${key} references unknown source ${sourceId}`);
    const omissions = requireArray(item.knownOmissions, `analysisCoverage.${key}.knownOmissions`);
    omissions.forEach((omission, index) => requireText(omission, `analysisCoverage.${key}.knownOmissions.${index}`));
    if (["complete", "partial_with_explicit_gaps", "insufficient_disclosure"].includes(status)) {
      if (!["material", "supporting"].includes(materiality)) {
        fail(`analysisCoverage.${key} ${status} requires material or supporting materiality`);
      }
      if (!sourceIds.length) fail(`analysisCoverage.${key} ${status} requires source IDs`);
    }
    if (status === "complete") {
      if (omissions.length) fail(`analysisCoverage.${key} cannot be complete with known omissions`);
      if (!evidencePresent[key]) fail(`analysisCoverage.${key} cannot be complete when its published surface is empty`);
    }
    if (status === "partial_with_explicit_gaps") {
      if (!omissions.length) fail(`analysisCoverage.${key} must name its known omissions`);
      if (!evidencePresent[key]) fail(`analysisCoverage.${key} cannot be partial when its published surface is empty`);
    }
    if (status === "insufficient_disclosure" && !omissions.length) {
      fail(`analysisCoverage.${key} must name its known omissions`);
    }
    if (status === "not_applicable") {
      if (materiality !== "not_material") fail(`analysisCoverage.${key} not_applicable requires not_material materiality`);
      if (omissions.length) fail(`analysisCoverage.${key} not_applicable cannot carry known omissions`);
      if (evidencePresent[key]) fail(`analysisCoverage.${key} cannot be not_applicable when its published surface is populated`);
    }
  }
}

function assertSitePresentation(snapshot) {
  const presentation = snapshot.sitePresentation;
  if (presentation === undefined) return;
  if (!isRecord(presentation)) fail("sitePresentation must be an object");
  const allowed = new Set(["profile", "title", "subtitle", "downloads"]);
  const extras = Object.keys(presentation).filter((key) => !allowed.has(key));
  if (extras.length) fail(`sitePresentation has unsupported fields: ${extras.join(", ")}`);
  const profile = requireEnum(presentation.profile, new Set(["library", "single_ticker_distribution"]), "sitePresentation.profile");
  if (presentation.title !== undefined) requireText(presentation.title, "sitePresentation.title");
  if (presentation.subtitle !== undefined) requireText(presentation.subtitle, "sitePresentation.subtitle");
  const downloads = requireArray(presentation.downloads || [], "sitePresentation.downloads");
  if (profile === "library" && downloads.length) fail("library sitePresentation cannot publish distribution downloads");
  const ids = new Set();
  for (const [index, resource] of downloads.entries()) {
    exactKeys(resource, new Set(["id", "label", "url", "kind", "sha256"]), `sitePresentation.downloads.${index}`);
    const id = requireText(resource.id, `sitePresentation.downloads.${index}.id`);
    if (ids.has(id)) fail(`sitePresentation download ${id} is duplicated`);
    ids.add(id);
    requireText(resource.label, `sitePresentation download ${id} label`);
    if (!/^\/downloads\/[A-Za-z0-9][A-Za-z0-9._-]*$/.test(requireText(resource.url, `sitePresentation download ${id} url`))) fail(`sitePresentation download ${id} must use a safe /downloads/ URL`);
    requireEnum(resource.kind, new Set(["audit_workbook", "driver_workbook", "management_brief", "other"]), `sitePresentation download ${id} kind`);
    requireSha256(resource.sha256, `sitePresentation download ${id} sha256`);
  }
}

function assertChecks(snapshot) {
  const checks = requireArray(snapshot.checks, "checks", { nonEmpty: true });
  const names = new Set();
  for (const [index, check] of checks.entries()) {
    const name = requireText(check?.check, `checks.${index}.check`);
    if (names.has(name)) fail(`readiness check ${name} is duplicated`);
    names.add(name);
    if (typeof check?.status !== "string" || check.status.trim().toUpperCase() !== "OK") {
      fail(`readiness check ${name} is not OK`);
    }
  }
}

function assertFinance(snapshot) {
  const scenarios = requireArray(snapshot.valuation?.scenarios, "valuation.scenarios", { nonEmpty: true });
  if (scenarios.length !== 3) fail("full reports require exactly three valuation scenarios");
  const currentPrice = requireFinite(snapshot.headlineMetrics?.valuationPrice, "headlineMetrics.valuationPrice");
  if (currentPrice <= 0) fail("headlineMetrics.valuationPrice must be positive");
  let probability = 0;
  let expectedReturn = 0;
  let probabilityOfLoss = 0;
  let maximumTarget = -Infinity;
  const ids = new Set();
  const scenariosById = new Map();
  for (const [index, scenario] of scenarios.entries()) {
    const name = requireText(scenario.name, `valuation.scenarios.${index}.name`);
    const id = requireEnum(scenario.id, SCENARIO_IDS, `valuation.scenarios.${index}.id`);
    if (name.toLowerCase() !== id) fail(`scenario ${name} does not match canonical ID ${id}`);
    if (ids.has(id)) fail(`scenario ID ${id} is duplicated`);
    ids.add(id);
    scenariosById.set(id, scenario);
    const rowProbability = requireFinite(scenario.probability, `scenario ${name} probability`);
    const target = requireFinite(scenario.targetPrice, `scenario ${name} targetPrice`);
    const rowReturn = requireFinite(scenario.return, `scenario ${name} return`);
    const contribution = requireFinite(scenario.contribution, `scenario ${name} contribution`);
    if (rowProbability < 0 || rowProbability > 1) fail(`scenario ${name} probability is outside 0..1`);
    if (!nearlyEqual(target / currentPrice - 1, rowReturn, 1e-4)) fail(`scenario ${name} return does not recalculate from the valuation price`);
    if (!nearlyEqual(rowProbability * rowReturn, contribution, 1e-4)) fail(`scenario ${name} contribution does not recalculate`);
    probability += rowProbability;
    expectedReturn += contribution;
    if (rowReturn < 0) probabilityOfLoss += rowProbability;
    maximumTarget = Math.max(maximumTarget, target);
  }
  if ([...SCENARIO_IDS].some((id) => !ids.has(id))) fail("valuation scenario IDs must be exactly bear, base, and bull");
  if (!nearlyEqual(probability, 1, 1e-6)) fail("scenario probabilities do not sum to 1");
  if (!nearlyEqual(expectedReturn, requireFinite(snapshot.headlineMetrics.expectedReturn, "headlineMetrics.expectedReturn"), 1e-6)) {
    fail("headline expected return does not reconcile to scenario contributions");
  }
  if (!nearlyEqual(probabilityOfLoss, requireFinite(snapshot.headlineMetrics.probabilityOfLoss, "headlineMetrics.probabilityOfLoss"), 1e-6)) {
    fail("headline probability of loss does not reconcile to downside scenarios");
  }
  const required2x = requireFinite(snapshot.headlineMetrics.twoXRequired, "headlineMetrics.twoXRequired");
  if (!nearlyEqual(required2x, currentPrice * 2, 1e-6)) fail("2x required price does not equal twice the valuation price");
  if (snapshot.headlineMetrics.twoXGatePasses !== (maximumTarget >= required2x)) fail("2x gate does not reconcile to scenario targets");
  const base = scenariosById.get("base");
  const bull = scenariosById.get("bull");
  if (!nearlyEqual(base.targetPrice, requireFinite(snapshot.headlineMetrics.baseTarget, "headlineMetrics.baseTarget"), 1e-6)) fail("base target does not reconcile");
  if (!nearlyEqual(bull.targetPrice, requireFinite(snapshot.headlineMetrics.bullTarget, "headlineMetrics.bullTarget"), 1e-6)) fail("bull target does not reconcile");
  return { scenariosById, currentPrice, expectedReturn, probabilityOfLoss, required2x, base, bull };
}

const SUBJECT_ANCHOR_FIELDS = new Set([
  "ltmRevenue", "ltmGrossProfit", "ltmOperatingIncome", "ltmOperatingCashFlow", "ltmCashCapex",
  "cashAndEquivalents", "totalDebt", "convertibleDebt", "leaseLiabilities", "preferredEquity", "nonControllingInterests",
  "forwardRevenue", "forwardGrossMargin",
  "forwardCumulativeOperatingCashFlow", "forwardCumulativeCashCapex",
]);
const PEER_ANCHOR_FIELDS = new Set([
  "currentPrice", "basicSharesOutstanding", "cashAndEquivalents", "totalDebt", "leaseLiabilities",
  "preferredEquity", "nonControllingInterests", "ltmRevenue", "ltmCashCapex",
  "forwardRevenue", "forwardGrossMargin",
]);
const PERIOD_ANCHORS = new Set(["ltmRevenue", "ltmGrossProfit", "ltmOperatingIncome", "ltmOperatingCashFlow", "ltmCashCapex"]);
const BALANCE_ANCHORS = new Set(["cashAndEquivalents", "totalDebt", "convertibleDebt", "leaseLiabilities", "preferredEquity", "nonControllingInterests", "basicSharesOutstanding"]);
const FORWARD_ANCHORS = new Set(["forwardRevenue", "forwardGrossMargin", "forwardCumulativeOperatingCashFlow", "forwardCumulativeCashCapex"]);

function assertV4Evidence(value, name, label, { peer = false, market = false } = {}) {
  const expected = new Set(["value", "basis", "unit", "sourceIds", "primarySourceIds"]);
  if (PERIOD_ANCHORS.has(name)) expected.add("periodStartDate").add("periodEndDate");
  if (BALANCE_ANCHORS.has(name)) expected.add("balanceSheetDate");
  if (FORWARD_ANCHORS.has(name)) expected.add("horizonEndDate").add("observedAt").add("consensusSnapshotId");
  if (market) expected.add("observedAt");
  exactKeys(value, expected, label);
  requireFinite(value.value, `${label}.value`);
  const expectedBasis = market
    ? "frozen_market_close"
    : PERIOD_ANCHORS.has(name)
      ? name === "ltmCashCapex" ? "latest_twelve_months_reported_cash_capex" : "latest_twelve_months_reported"
      : BALANCE_ANCHORS.has(name)
        ? name === "basicSharesOutstanding" ? "latest_reported_basic_shares_outstanding"
          : name === "convertibleDebt" ? "latest_reported_convertible_debt"
            : "latest_reported"
        : name.startsWith("forwardCumulative") ? "consensus_median_cumulative" : "consensus_median";
  const expectedUnit = market
    ? peer ? "peer_currency_per_listed_security" : "usd_per_listed_security"
    : name === "forwardGrossMargin" ? "ratio"
      : name === "basicSharesOutstanding" ? "listed_security_equivalent_millions"
        : peer ? "peer_currency_millions" : "usd_millions";
  if (value.basis !== expectedBasis || value.unit !== expectedUnit) fail(`${label} basis/unit conflicts with the V4 evidence contract`);
  const sourceIds = requireArray(value.sourceIds, `${label}.sourceIds`, { nonEmpty: true });
  const primaryIds = requireArray(value.primarySourceIds, `${label}.primarySourceIds`);
  for (const id of [...sourceIds, ...primaryIds]) requireText(id, `${label} source ID`);
  if (new Set(sourceIds).size !== sourceIds.length || new Set(primaryIds).size !== primaryIds.length) fail(`${label} contains duplicate source IDs`);
  if (primaryIds.some((id) => !sourceIds.includes(id))) fail(`${label}.primarySourceIds must be a subset of sourceIds`);
  for (const field of ["periodStartDate", "periodEndDate", "balanceSheetDate", "horizonEndDate", "observedAt", "consensusSnapshotId"]) {
    if (expected.has(field)) requireText(value[field], `${label}.${field}`);
  }
  return value.value;
}

function requireCanonicalTextIds(value, label, { nonEmpty = true } = {}) {
  const rows = requireArray(value, label, { nonEmpty }).map((item, index) => requireText(item, `${label}.${index}`));
  if (!canonicalEqual(value, rows)) fail(`${label} must use normalized text IDs`);
  if (new Set(rows).size !== rows.length) fail(`${label} contains duplicate IDs`);
  if (!canonicalEqual(rows, [...rows].sort())) fail(`${label} must use canonical sorted order`);
  return rows;
}

function exactIsoDate(value, label) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) fail(`${label} must be an ISO date`);
  const parsed = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) fail(`${label} must be an ISO date`);
  return value;
}

function elapsedDays(later, earlier) {
  return (Date.parse(`${later}T00:00:00Z`) - Date.parse(`${earlier}T00:00:00Z`)) / 86_400_000;
}

function assertPreprofitV4ShareCountBasis(value, asOfDate) {
  const shareCount = exactKeys(value, new Set([
    "schemaVersion", "shareCountDate", "unit", "ordinaryDilutionDisposition",
    "basicSharesOutstanding", "ordinaryDilutiveClaims", "coverage",
  ]), "V4 point-in-time share-count basis");
  if (shareCount.schemaVersion !== "point-in-time-share-count-v1") fail("V4 share-count schemaVersion is invalid");
  if (shareCount.unit !== "listed_security_equivalent_millions") fail("V4 share-count unit is invalid");
  const shareCountDate = exactIsoDate(shareCount.shareCountDate, "V4 shareCountDate");
  const staleness = elapsedDays(exactIsoDate(asOfDate, "V4 asOfDate"), shareCountDate);
  if (staleness < 0 || staleness > 120) fail("V4 shareCountDate is post-as-of or stale");

  const basic = exactKeys(
    shareCount.basicSharesOutstanding,
    new Set(["value", "basis", "sourceIds", "primarySourceIds"]),
    "V4 point-in-time basic shares",
  );
  if (basic.basis !== "point_in_time_basic_shares_outstanding") fail("V4 point-in-time basic-share basis is invalid");
  const basicShares = requireFinite(basic.value, "V4 point-in-time basic shares value");
  if (basicShares <= 0) fail("V4 point-in-time basic shares must be positive");
  const basicSourceIds = requireCanonicalTextIds(basic.sourceIds, "V4 point-in-time basic shares sourceIds");
  const basicPrimaryIds = requireCanonicalTextIds(basic.primarySourceIds, "V4 point-in-time basic shares primarySourceIds");
  if (basicPrimaryIds.some((id) => !basicSourceIds.includes(id))) fail("V4 point-in-time basic shares primarySourceIds must be a subset of sourceIds");

  const claims = requireArray(shareCount.ordinaryDilutiveClaims, "V4 ordinary dilutive claims");
  const claimIds = new Set();
  let ordinaryDilutiveShares = 0;
  for (const [index, claim] of claims.entries()) {
    exactKeys(claim, new Set([
      "claimId", "claimType", "incrementalShares", "basis", "sourceIds", "primarySourceIds",
    ]), `V4 ordinary dilutive claim ${index}`);
    const claimId = requireText(claim.claimId, `V4 ordinary dilutive claim ${index}.claimId`);
    if (claim.claimId !== claimId) fail(`V4 ordinary dilutive claim ${index}.claimId must be normalized`);
    if (claimIds.has(claimId)) fail(`V4 ordinary dilutive claim ${claimId} is duplicated`);
    claimIds.add(claimId);
    if (!PREPROFIT_V4_ORDINARY_CLAIM_TYPES.has(claim.claimType)) fail(`V4 ordinary dilutive claim ${claimId} has an unsupported claimType`);
    if (claim.basis !== "gross_point_in_time_listed_security_equivalent_claim") fail(`V4 ordinary dilutive claim ${claimId} has an unsupported basis`);
    const shares = requireFinite(claim.incrementalShares, `V4 ordinary dilutive claim ${claimId}.incrementalShares`);
    if (shares <= 0) fail(`V4 ordinary dilutive claim ${claimId} shares must be positive`);
    ordinaryDilutiveShares += shares;
    const sourceIds = requireCanonicalTextIds(claim.sourceIds, `V4 ordinary dilutive claim ${claimId}.sourceIds`);
    const primaryIds = requireCanonicalTextIds(claim.primarySourceIds, `V4 ordinary dilutive claim ${claimId}.primarySourceIds`);
    if (primaryIds.some((id) => !sourceIds.includes(id))) fail(`V4 ordinary dilutive claim ${claimId} primarySourceIds must be a subset of sourceIds`);
  }
  if (!canonicalEqual([...claimIds], [...claimIds].sort())) fail("V4 ordinary dilutive claims must use canonical claimId order");

  const disposition = requireEnum(
    shareCount.ordinaryDilutionDisposition,
    new Set(["complete_with_claims", "complete_no_claims"]),
    "V4 ordinary dilution disposition",
  );
  if (disposition === "complete_with_claims" && claims.length === 0) fail("V4 complete_with_claims disposition requires ordinary dilutive claims");
  if (disposition === "complete_no_claims" && claims.length !== 0) fail("V4 complete_no_claims disposition conflicts with ordinary dilutive claims");

  const coverage = exactKeys(
    shareCount.coverage,
    new Set(["status", "basis", "sourceIds", "primarySourceIds"]),
    "V4 ordinary dilution coverage",
  );
  if (coverage.status !== "complete") fail("V4 ordinary dilution coverage must be complete");
  if (coverage.basis !== "issuer_disclosed_equity_claim_universe") fail("V4 ordinary dilution coverage basis is invalid");
  const coverageSourceIds = requireCanonicalTextIds(coverage.sourceIds, "V4 ordinary dilution coverage sourceIds");
  const coveragePrimaryIds = requireCanonicalTextIds(coverage.primarySourceIds, "V4 ordinary dilution coverage primarySourceIds");
  if (coveragePrimaryIds.some((id) => !coverageSourceIds.includes(id))) fail("V4 ordinary dilution coverage primarySourceIds must be a subset of sourceIds");

  const baseDilutedShares = basicShares + ordinaryDilutiveShares;
  if (baseDilutedShares <= 0) fail("V4 base diluted shares must be positive");
  return { shareCount, claimIds, basicShares, ordinaryDilutiveShares, baseDilutedShares };
}

function assertPreprofitV4ShareSources(shareCount, sourcesById) {
  const records = [
    shareCount.basicSharesOutstanding,
    ...shareCount.ordinaryDilutiveClaims,
    shareCount.coverage,
  ];
  for (const record of records) {
    for (const sourceId of record.sourceIds) {
      const source = sourcesById.get(sourceId);
      if (!source) fail(`V4 share-count source ${sourceId} does not resolve`);
      if (datePrefix(source.date, `V4 share-count source ${sourceId} date`) < shareCount.shareCountDate) {
        fail(`V4 share-count source ${sourceId} predates shareCountDate`);
      }
    }
    for (const sourceId of record.primarySourceIds) if (!sourcesById.has(sourceId)) fail(`V4 share-count primary source ${sourceId} does not resolve`);
  }
}

function nearestRank(values, quantile) {
  const ordered = [...values].sort((left, right) => left - right);
  return ordered[Math.max(0, Math.ceil(quantile * ordered.length) - 1)];
}

function rebuildPreprofitV4TargetBlock(targetInputs) {
  exactKeys(targetInputs, new Set([
    "ticker", "instrumentId", "issuerIdentity", "asOfDate", "horizonMonths", "valuationCurrency", "predecessorPolicyAttempts",
    "anchors", "shareCountBasis", "peerSet", "contingentDilutionEffects",
  ]), "V4 target inputs");
  if (targetInputs.horizonMonths !== 18 || targetInputs.valuationCurrency !== "USD") fail("V4 target inputs require an 18-month USD valuation");
  const issuerIdentity = exactKeys(
    targetInputs.issuerIdentity,
    new Set(["ultimateParentId", "sourceIds", "primarySourceIds"]),
    "V4 issuer identity",
  );
  const issuerUltimateParentId = requireText(issuerIdentity.ultimateParentId, "V4 issuer identity ultimateParentId");
  if (issuerUltimateParentId !== issuerUltimateParentId.toUpperCase()) fail("V4 issuer ultimateParentId must be normalized uppercase");
  const issuerIdentitySourceIds = requireArray(issuerIdentity.sourceIds, "V4 issuer identity sourceIds", { nonEmpty: true });
  const issuerIdentityPrimaryIds = requireArray(issuerIdentity.primarySourceIds, "V4 issuer identity primarySourceIds", { nonEmpty: true });
  if (issuerIdentityPrimaryIds.some((id) => !issuerIdentitySourceIds.includes(id))) fail("V4 issuer identity primarySourceIds must be a subset of sourceIds");
  exactKeys(targetInputs.anchors, SUBJECT_ANCHOR_FIELDS, "V4 issuer anchors");
  for (const name of SUBJECT_ANCHOR_FIELDS) assertV4Evidence(targetInputs.anchors[name], name, `V4 issuer anchor ${name}`);
  const issuerAnchors = targetInputs.anchors;
  if (issuerAnchors.ltmRevenue.value <= 0 || issuerAnchors.ltmGrossProfit.value <= 0 || issuerAnchors.ltmGrossProfit.value > issuerAnchors.ltmRevenue.value) fail("V4 issuer reported revenue/gross profit anchors are invalid");
  if (issuerAnchors.ltmOperatingIncome.value > 0) fail("V4 issuer must be pre-profit on reported LTM operating income");
  if (issuerAnchors.ltmCashCapex.value <= 0 || issuerAnchors.ltmCashCapex.value / issuerAnchors.ltmRevenue.value < 0.2) fail("V4 issuer does not meet the capital-intensity gate");
  for (const name of ["cashAndEquivalents", "totalDebt", "convertibleDebt", "leaseLiabilities", "preferredEquity", "nonControllingInterests"]) if (issuerAnchors[name].value < 0) fail(`V4 issuer ${name} cannot be negative`);
  if (issuerAnchors.convertibleDebt.value > issuerAnchors.totalDebt.value) fail("V4 issuer convertible debt cannot exceed total debt");
  if (issuerAnchors.convertibleDebt.value > 0 || issuerAnchors.preferredEquity.value > 0) {
    fail("V4 unsupported_convertible_claim_interaction: convertible debt or preferred equity requires a controlled conversion policy");
  }
  if (issuerAnchors.forwardRevenue.value <= 0 || issuerAnchors.forwardRevenue.value / issuerAnchors.ltmRevenue.value < 0.5 || issuerAnchors.forwardRevenue.value / issuerAnchors.ltmRevenue.value > 5) fail("V4 issuer forward revenue is not comparable to LTM revenue");
  if (issuerAnchors.forwardGrossMargin.value < 0.05 || issuerAnchors.forwardGrossMargin.value > 0.8) fail("V4 issuer forward GAAP gross margin is outside the qualified range");
  if (issuerAnchors.forwardCumulativeCashCapex.value <= 0) fail("V4 issuer forward cumulative cash capex must be positive");
  const shareCount = assertPreprofitV4ShareCountBasis(targetInputs.shareCountBasis, targetInputs.asOfDate);

  const predecessorIds = new Set(["ordinary_reported_trend", "ordinary_source_forward", "issuer_adjusted_reported_trend"]);
  const predecessorRows = requireArray(targetInputs.predecessorPolicyAttempts, "V4 predecessor policy attempts", { nonEmpty: true });
  const predecessorMethods = {
    ordinary_reported_trend: "source-anchored-relative-equity-operating-income-18m-v3",
    ordinary_source_forward: "source-anchored-relative-equity-operating-income-18m-v3",
    issuer_adjusted_reported_trend: "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
  };
  for (const [index, row] of predecessorRows.entries()) {
    exactKeys(row, new Set(["policyId", "methodVersion", "status", "reasonCodes", "sourceIds"]), `V4 predecessor attempt ${index}`);
    if (!predecessorIds.delete(row.policyId) || row.status !== "ineligible") fail(`V4 predecessor attempt ${index} is not an exact ineligible predecessor`);
    if (row.methodVersion !== predecessorMethods[row.policyId]) fail(`V4 predecessor attempt ${index} method has drifted`);
    const reasonCodes = requireArray(row.reasonCodes, `V4 predecessor attempt ${index}.reasonCodes`, { nonEmpty: true });
    const eligibleReason = row.policyId === "issuer_adjusted_reported_trend"
      ? reasonCodes.some((reason) => ["incomplete_issuer_adjusted_reconciliation", "nonpositive_issuer_adjusted_operating_income"].includes(reason))
      : reasonCodes.includes("nonpositive_reported_operating_income");
    if (!eligibleReason) fail(`V4 predecessor attempt ${index} lacks the required ineligibility reason`);
    requireArray(row.sourceIds, `V4 predecessor attempt ${index}.sourceIds`, { nonEmpty: true });
  }
  if (predecessorIds.size) fail("V4 predecessor policy attempts are incomplete");

  const peerSet = exactKeys(targetInputs.peerSet, new Set(["schemaVersion", "selection", "selectionSha256", "observationsFrozenAt", "observations"]), "V4 peer set");
  if (peerSet.schemaVersion !== "predeclared-peer-set-v1") fail("V4 peer set schemaVersion is invalid");
  const selection = exactKeys(peerSet.selection, new Set(["peerSetId", "archetypeCode", "selectionRuleVersion", "frozenAt", "selectedPeerIds", "sourceIds"]), "V4 peer selection");
  if (selection.selectionRuleVersion !== "capital-intensive-pure-play-peer-selection-v1") fail("V4 peer selection rule is invalid");
  if (peerSet.selectionSha256 !== canonicalPolicySha256(selection)) fail("V4 peer selection hash does not recalculate");
  for (const [value, label] of [[selection.frozenAt, "selection.frozenAt"], [peerSet.observationsFrozenAt, "observationsFrozenAt"], [targetInputs.asOfDate, "asOfDate"]]) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value || "")) fail(`V4 peer ${label} must be an ISO date`);
  }
  if (!(selection.frozenAt < peerSet.observationsFrozenAt && peerSet.observationsFrozenAt <= targetInputs.asOfDate)) fail("V4 peer selection must be frozen before observations and no later than as-of");
  const selectedPeerIds = requireArray(selection.selectedPeerIds, "V4 selected peer IDs", { nonEmpty: true });
  const rawPeers = requireArray(peerSet.observations, "V4 peer observations", { nonEmpty: true });
  if (rawPeers.length < 5 || rawPeers.length > 12 || rawPeers.length !== selectedPeerIds.length) fail("V4 peer set must contain exactly its 5-12 predeclared peers");
  const peerObservations = rawPeers.map((peer, index) => {
    exactKeys(peer, new Set(["peerId", "ultimateParentId", "ticker", "currency", "purePlay", "archetypeCode", "sourceIds", ...PEER_ANCHOR_FIELDS]), `V4 peer observation ${index}`);
    if (peer.purePlay !== true || peer.archetypeCode !== selection.archetypeCode) fail(`V4 peer observation ${index} conflicts with the predeclared selection`);
    for (const field of ["peerId", "ultimateParentId", "ticker", "currency", "archetypeCode"]) requireText(peer[field], `V4 peer observation ${index}.${field}`);
    if (peer.ticker === targetInputs.ticker) fail(`V4 peer observation ${index} cannot be the issuer`);
    if (peer.ultimateParentId !== peer.ultimateParentId.toUpperCase()) fail(`V4 peer observation ${index} ultimateParentId must be normalized uppercase`);
    if (peer.ultimateParentId === issuerUltimateParentId) fail(`V4 peer observation ${index} cannot be another listing of the issuer's ultimate parent`);
    requireArray(peer.sourceIds, `V4 peer observation ${index}.sourceIds`, { nonEmpty: true });
    for (const name of PEER_ANCHOR_FIELDS) assertV4Evidence(peer[name], name, `V4 peer ${peer.peerId}.${name}`, { peer: true, market: name === "currentPrice" });
    const equityValue = peer.currentPrice.value * peer.basicSharesOutstanding.value;
    const debtLikeClaims = peer.totalDebt.value + peer.leaseLiabilities.value + peer.preferredEquity.value + peer.nonControllingInterests.value;
    const enterpriseValue = equityValue + debtLikeClaims - peer.cashAndEquivalents.value;
    const forwardGrossProfit = peer.forwardRevenue.value * peer.forwardGrossMargin.value;
    const forwardGrossProfitYield = forwardGrossProfit / enterpriseValue;
    for (const name of ["currentPrice", "forwardRevenue", "forwardGrossMargin"]) {
      const observedAt = peer[name].observedAt;
      if (!(selection.frozenAt < observedAt && observedAt <= peerSet.observationsFrozenAt)) fail(`V4 peer ${peer.peerId} ${name} must be observed after selection and by observationsFrozenAt`);
    }
    if (peer.ltmRevenue.value <= 0 || peer.ltmCashCapex.value <= 0 || peer.ltmCashCapex.value / peer.ltmRevenue.value < 0.2) fail(`V4 peer ${peer.peerId} fails reported capital-intensive economics`);
    if (peer.forwardRevenue.value <= 0 || peer.forwardRevenue.value / peer.ltmRevenue.value < 0.5 || peer.forwardRevenue.value / peer.ltmRevenue.value > 5 || peer.forwardGrossMargin.value < 0.05 || peer.forwardGrossMargin.value > 0.8) fail(`V4 peer ${peer.peerId} has invalid forward economics`);
    if (enterpriseValue <= 0 || forwardGrossProfit <= 0 || forwardGrossProfitYield < 0.01 || forwardGrossProfitYield > 2) fail(`V4 peer ${peer.peerId} has invalid valuation economics`);
    return {
      peerId: peer.peerId,
      ticker: peer.ticker,
      ultimateParentId: peer.ultimateParentId,
      equityValueLocalCurrencyMillions: equityValue,
      enterpriseValueLocalCurrencyMillions: enterpriseValue,
      forwardRevenueLocalCurrencyMillions: peer.forwardRevenue.value,
      forwardGrossMargin: peer.forwardGrossMargin.value,
      forwardGrossProfitLocalCurrencyMillions: forwardGrossProfit,
      forwardGrossProfitYield,
    };
  });
  const observedIds = peerObservations.map((row) => row.peerId);
  if (new Set(observedIds).size !== observedIds.length || !canonicalEqual(observedIds, selectedPeerIds)) fail("V4 peer observations do not exactly match the frozen peer selection order");
  const peerYields = peerObservations.map((row) => row.forwardGrossProfitYield);
  const q25 = nearestRank(peerYields, 0.25);
  const q50 = nearestRank(peerYields, 0.5);
  const q75 = nearestRank(peerYields, 0.75);
  if (q75 / q25 > 3) fail("V4 peer gross-profit-yield distribution is too dispersed");
  const peerYieldDistribution = {
    quantileMethod: "nearest-rank",
    peerCount: peerObservations.length,
    observations: peerObservations,
    q25,
    q50,
    q75,
    scenarioYield: { bear: q75, base: q50, bull: q25 },
  };

  const effects = requireArray(targetInputs.contingentDilutionEffects, "V4 contingent dilution effects");
  const effectIds = new Set();
  const linkedEconomicEffectIds = new Set();
  const contingentClaimIds = new Set();
  for (const [index, effect] of effects.entries()) {
    exactKeys(effect, new Set(["effectId", "claimId", "linkedEconomicEffectId", "scenarioIds", "incrementalShares", "milestoneDescription", "sourceIds", "primarySourceIds"]), `V4 contingent dilution effect ${index}`);
    if (effectIds.has(effect.effectId)) fail(`V4 contingent dilution effect ${effect.effectId} is duplicated`);
    const effectId = requireText(effect.effectId, `V4 contingent dilution effect ${index}.effectId`);
    if (effect.effectId !== effectId) fail(`V4 contingent dilution effect ${index}.effectId must be normalized`);
    effectIds.add(effectId);
    const claimId = requireText(effect.claimId, `V4 contingent dilution effect ${index}.claimId`);
    if (effect.claimId !== claimId) fail(`V4 contingent dilution effect ${index}.claimId must be normalized`);
    if (contingentClaimIds.has(claimId)) fail(`V4 contingent dilution claim ${claimId} is duplicated`);
    if (shareCount.claimIds.has(claimId)) fail(`V4 ordinary and contingent dilution ledgers reuse claim ID ${claimId}`);
    contingentClaimIds.add(claimId);
    const linkedEconomicEffectId = requireText(effect.linkedEconomicEffectId, `V4 contingent dilution effect ${index}.linkedEconomicEffectId`);
    if (effect.linkedEconomicEffectId !== linkedEconomicEffectId) fail(`V4 contingent dilution effect ${index}.linkedEconomicEffectId must be normalized`);
    if (linkedEconomicEffectIds.has(linkedEconomicEffectId)) fail(`V4 contingent dilution economic effect ${linkedEconomicEffectId} is duplicated`);
    linkedEconomicEffectIds.add(linkedEconomicEffectId);
    const scenarioIds = requireArray(effect.scenarioIds, `V4 contingent dilution effect ${index}.scenarioIds`, { nonEmpty: true });
    if (scenarioIds.some((id) => !SCENARIO_IDS.has(id)) || new Set(scenarioIds).size !== scenarioIds.length) fail(`V4 contingent dilution effect ${effect.effectId} has an invalid or duplicated scenario`);
    if (!canonicalEqual(scenarioIds, PREPROFIT_V4_SCENARIO_ORDER.filter((id) => scenarioIds.includes(id)))) fail(`V4 contingent dilution effect ${effect.effectId} scenarios must use canonical order`);
    if (requireFinite(effect.incrementalShares, `V4 contingent dilution effect ${effect.effectId}.incrementalShares`) <= 0) fail(`V4 contingent dilution effect ${effect.effectId} shares must be positive`);
    const milestoneDescription = requireText(effect.milestoneDescription, `V4 contingent dilution effect ${effect.effectId}.milestoneDescription`);
    if (effect.milestoneDescription !== milestoneDescription) fail(`V4 contingent dilution effect ${effect.effectId}.milestoneDescription must be normalized`);
    const effectSourceIds = requireCanonicalTextIds(effect.sourceIds, `V4 contingent dilution effect ${effect.effectId}.sourceIds`);
    const effectPrimaryIds = requireCanonicalTextIds(effect.primarySourceIds, `V4 contingent dilution effect ${effect.effectId}.primarySourceIds`);
    if (effectPrimaryIds.some((id) => !effectSourceIds.includes(id))) fail(`V4 contingent dilution effect ${effect.effectId} primary evidence is unresolved`);
  }
  if (!canonicalEqual([...effectIds], [...effectIds].sort())) fail("V4 contingent dilution effects must use canonical effectId order");

  const anchors = targetInputs.anchors;
  const debtLikeClaims = anchors.totalDebt.value + anchors.leaseLiabilities.value + anchors.preferredEquity.value + anchors.nonControllingInterests.value;
  const annualizedLtmOperatingCashFlow = anchors.ltmOperatingCashFlow.value * 1.5;
  const selectedOperatingCashFlow = Math.min(0, annualizedLtmOperatingCashFlow, anchors.forwardCumulativeOperatingCashFlow.value);
  const annualizedLtmCashCapex = anchors.ltmCashCapex.value * 1.5;
  const selectedCashCapex = Math.max(annualizedLtmCashCapex, anchors.forwardCumulativeCashCapex.value);
  const netFundingAdjustment = anchors.cashAndEquivalents.value - debtLikeClaims + selectedOperatingCashFlow - selectedCashCapex;
  const fundingBridge = {
    cashAndEquivalentsUsdMillions: anchors.cashAndEquivalents.value,
    totalDebtUsdMillions: anchors.totalDebt.value,
    convertibleDebtIncludedInTotalDebtUsdMillions: anchors.convertibleDebt.value,
    leaseLiabilitiesUsdMillions: anchors.leaseLiabilities.value,
    preferredEquityUsdMillions: anchors.preferredEquity.value,
    nonControllingInterestsUsdMillions: anchors.nonControllingInterests.value,
    debtLikeClaimsUsdMillions: debtLikeClaims,
    ltmOperatingCashFlowUsdMillions: anchors.ltmOperatingCashFlow.value,
    annualizedLtmOperatingCashFlowUsdMillions: annualizedLtmOperatingCashFlow,
    forwardCumulativeOperatingCashFlowUsdMillions: anchors.forwardCumulativeOperatingCashFlow.value,
    selectedOperatingCashFlowUsdMillions: selectedOperatingCashFlow,
    ltmCashCapexUsdMillions: anchors.ltmCashCapex.value,
    annualizedLtmCashCapexUsdMillions: annualizedLtmCashCapex,
    forwardCumulativeCashCapexUsdMillions: anchors.forwardCumulativeCashCapex.value,
    selectedCashCapexUsdMillions: selectedCashCapex,
    netFundingAdjustmentUsdMillions: netFundingAdjustment,
  };
  const scenarios = ["bear", "base", "bull"].map((id) => {
    const sensitivity = PREPROFIT_V4_SENSITIVITIES[id];
    const revenue = anchors.forwardRevenue.value * sensitivity.revenueMultiplier;
    const grossMargin = anchors.forwardGrossMargin.value + sensitivity.grossMarginDelta;
    if (grossMargin < 0.01 || grossMargin > 0.85) fail(`V4 ${id} gross margin falls outside 1%-85%`);
    const grossProfit = revenue * grossMargin;
    const forwardGrossProfitYield = peerYieldDistribution[sensitivity.peerYieldQuantile];
    const enterpriseValue = grossProfit / forwardGrossProfitYield;
    const equityValue = enterpriseValue + netFundingAdjustment;
    if (equityValue <= 0) fail(`V4 ${id} equity value is non-positive after the conservative funding bridge`);
    const applicableEffects = effects.filter((effect) => effect.scenarioIds.includes(id)).map((effect) => structuredClone(effect));
    const applicableEffectIds = applicableEffects.map((effect) => effect.effectId);
    const incrementalShares = applicableEffects.reduce((sum, effect) => sum + effect.incrementalShares, 0);
    const dilutedShares = shareCount.baseDilutedShares + incrementalShares;
    if (dilutedShares <= 0) fail(`V4 ${id} diluted shares must be positive`);
    const dilutionFactor = shareCount.baseDilutedShares / dilutedShares;
    const preContingentTargetPrice = equityValue / shareCount.baseDilutedShares;
    return {
      id,
      probability: PREPROFIT_V4_PROBABILITIES[id],
      ...sensitivity,
      forwardGrossProfitYield,
      revenue,
      grossMargin,
      grossProfit,
      enterpriseValue,
      netFundingAdjustment,
      equityValue,
      baseDilutedShares: shareCount.baseDilutedShares,
      applicableContingentDilutionEffectIds: applicableEffectIds,
      applicableContingentDilutionEffects: applicableEffects,
      incrementalContingentShares: incrementalShares,
      dilutedShares,
      dilutionFactor,
      preContingentTargetPrice,
      targetPrice: preContingentTargetPrice * dilutionFactor,
    };
  });
  const derived = {
    ltmGrossMargin: anchors.ltmGrossProfit.value / anchors.ltmRevenue.value,
    capitalIntensity: anchors.ltmCashCapex.value / anchors.ltmRevenue.value,
    forwardRevenueToLtm: anchors.forwardRevenue.value / anchors.ltmRevenue.value,
    peerCount: peerObservations.length,
    basicSharesOutstanding: shareCount.basicShares,
    ordinaryDilutiveShares: shareCount.ordinaryDilutiveShares,
    baseDilutedShares: shareCount.baseDilutedShares,
    absoluteValuationIdentity: "target = (scenario-forward-gross-profit / frozen-peer-forward-gross-profit-yield + conservative-net-funding-adjustment) / scenario-diluted-shares; any non-positive scenario equity value blocks valuation",
  };
  return {
    schemaVersion: "preprofit-capital-intensive-target-block-v1",
    policyId: PREPROFIT_V4_POLICY_ID,
    ticker: targetInputs.ticker,
    instrumentId: targetInputs.instrumentId,
    asOfDate: targetInputs.asOfDate,
    horizonMonths: 18,
    targetInputSha256: canonicalPolicySha256(targetInputs),
    probabilityPolicy: structuredClone(PREPROFIT_V4_PROBABILITIES),
    sensitivityPolicy: structuredClone(PREPROFIT_V4_SENSITIVITIES),
    derived,
    fundingBridge,
    peerYieldDistribution,
    scenarios,
  };
}

export function reconstructPreprofitV4ScenarioPolicy(inputs) {
  exactKeys(inputs, new Set(["schemaVersion", "policyId", "forecastMode", "targetInputs", "marketComparison"]), "V4 scenario policy inputs");
  if (inputs.schemaVersion !== "scenario-policy-input-v4" || inputs.policyId !== PREPROFIT_V4_POLICY_ID || inputs.forecastMode !== PREPROFIT_V4_POLICY_ID) {
    fail("V4 input policy identity has drifted");
  }
  exactKeys(inputs.marketComparison, new Set(["currentPrice"]), "V4 market comparison");
  const comparisonPrice = assertV4Evidence(inputs.marketComparison.currentPrice, "currentPrice", "V4 market comparison current price", { market: true });
  const targetBlock = rebuildPreprofitV4TargetBlock(inputs.targetInputs);
  const output = {
    schemaVersion: PREPROFIT_V4_SCHEMA,
    policyId: PREPROFIT_V4_POLICY_ID,
    methodVersion: PREPROFIT_V4_METHOD,
    ticker: inputs.targetInputs.ticker,
    instrumentId: inputs.targetInputs.instrumentId,
    asOfDate: inputs.targetInputs.asOfDate,
    horizonMonths: 18,
    forecastMode: PREPROFIT_V4_POLICY_ID,
    valuationDataQuality: "complete",
    inputSha256: canonicalPolicySha256(inputs),
    targetInputSha256: targetBlock.targetInputSha256,
    targetBlockSha256: canonicalPolicySha256(targetBlock),
    inputs: structuredClone(inputs),
    probabilityPolicy: structuredClone(targetBlock.probabilityPolicy),
    sensitivityPolicy: structuredClone(targetBlock.sensitivityPolicy),
    derived: structuredClone(targetBlock.derived),
    targetBlock,
    scenarios: targetBlock.scenarios.map((scenario) => ({ ...structuredClone(scenario), return: scenario.targetPrice / comparisonPrice - 1 })),
  };
  return { ...output, scenarioPolicySha256: canonicalPolicySha256(output) };
}

function assertPreprofitV4Policy(snapshot, finance, sourcesById) {
  const schemaMatch = String(snapshot.schemaVersion || "").match(/^(\d+)\.(\d+)$/);
  if (!schemaMatch || Number(schemaMatch[1]) < 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) < 7)) fail("qualified V4 reports require site schema version 1.7 or newer");
  if (snapshot.publication?.mode !== "full" || snapshot.audit?.publicationMode !== "full") fail("qualified V4 reports and their audit binding must remain in full publication mode");
  if (snapshot.valuation?.eligibility !== undefined || snapshot.audit?.valuationEligibilitySha256 !== undefined || snapshot.decision?.investmentDecisionStatus !== undefined) {
    fail("qualified V4 reports must not retain research-only eligibility or closed-decision fields");
  }
  const policy = exactKeys(snapshot.valuation?.scenarioPolicy, new Set([
    "schemaVersion", "policyId", "methodVersion", "ticker", "instrumentId", "asOfDate", "horizonMonths", "forecastMode",
    "valuationDataQuality", "inputSha256", "targetInputSha256", "targetBlockSha256", "inputs", "probabilityPolicy",
    "sensitivityPolicy", "derived", "targetBlock", "scenarios", "scenarioPolicySha256",
  ]), "V4 scenario policy");
  if (policy.schemaVersion !== PREPROFIT_V4_SCHEMA || policy.policyId !== PREPROFIT_V4_POLICY_ID || policy.methodVersion !== PREPROFIT_V4_METHOD) fail("V4 scenario policy identity has drifted");
  if (policy.forecastMode !== PREPROFIT_V4_POLICY_ID || policy.horizonMonths !== 18 || policy.valuationDataQuality !== "complete") fail("V4 scenario policy qualification metadata is invalid");
  if (policy.ticker !== snapshot.identity.ticker || policy.instrumentId !== snapshot.listedInstrument?.instrumentId) fail("V4 scenario policy report identity has drifted");
  const policyAsOfDate = datePrefix(policy.asOfDate, "V4 scenario policy asOfDate");
  const reportAnalysisDate = datePrefix(snapshot.identity.analysisDate, "identity.analysisDate");
  if (policyAsOfDate > reportAnalysisDate || businessDaysBetween(policyAsOfDate, reportAnalysisDate) > 1) {
    fail("V4 scenario policy market date must be no later than and at most one trading day before the report analysis date");
  }
  exactKeys(policy.inputs, new Set(["schemaVersion", "policyId", "forecastMode", "targetInputs", "marketComparison"]), "V4 scenario policy inputs");
  if (policy.inputs.schemaVersion !== "scenario-policy-input-v4" || policy.inputs.policyId !== PREPROFIT_V4_POLICY_ID || policy.inputs.forecastMode !== PREPROFIT_V4_POLICY_ID) fail("V4 input policy identity has drifted");
  exactKeys(policy.inputs.marketComparison, new Set(["currentPrice"]), "V4 market comparison");
  const comparisonPrice = assertV4Evidence(policy.inputs.marketComparison.currentPrice, "currentPrice", "V4 market comparison current price", { market: true });
  if (!nearlyEqual(comparisonPrice, finance.currentPrice)) fail("V4 comparison price does not match the report valuation price");
  const forbiddenTargetKey = [];
  walk(policy.inputs.targetInputs, (_value, path) => {
    const key = path.at(-1) || "";
    if (/(?:subject|issuer).*current.*(?:multiple|yield)|subjectCurrentMultiple|subjectCurrentGrossProfitYield/i.test(key)) forbiddenTargetKey.push(path.join("."));
  });
  if (forbiddenTargetKey.length) fail(`V4 price-independent target inputs contain a subject-current-multiple field at ${forbiddenTargetKey[0]}`);

  const expectedTargetBlock = rebuildPreprofitV4TargetBlock(policy.inputs.targetInputs);
  assertPreprofitV4ShareSources(policy.inputs.targetInputs.shareCountBasis, sourcesById);
  exactKeys(policy.targetBlock, new Set(["schemaVersion", "policyId", "ticker", "instrumentId", "asOfDate", "horizonMonths", "targetInputSha256", "probabilityPolicy", "sensitivityPolicy", "derived", "fundingBridge", "peerYieldDistribution", "scenarios"]), "V4 target block");
  if (!canonicalEqual(policy.targetBlock, expectedTargetBlock)) fail("V4 target block conflicts with deterministic price-independent reconstruction");
  if (!canonicalEqual(policy.probabilityPolicy, expectedTargetBlock.probabilityPolicy) || !canonicalEqual(policy.sensitivityPolicy, expectedTargetBlock.sensitivityPolicy) || !canonicalEqual(policy.derived, expectedTargetBlock.derived)) fail("V4 top-level policy economics drift from the target block");
  const expectedScenarios = expectedTargetBlock.scenarios.map((scenario) => ({ ...structuredClone(scenario), return: scenario.targetPrice / comparisonPrice - 1 }));
  if (!canonicalEqual(policy.scenarios, expectedScenarios)) fail("V4 top-level scenarios conflict with target economics or comparison-only returns");
  for (const [index, scenario] of policy.targetBlock.scenarios.entries()) exactKeys(scenario, PREPROFIT_V4_TARGET_FIELDS, `V4 target scenario ${index}`);
  for (const policyScenario of expectedScenarios) {
    const published = finance.scenariosById.get(policyScenario.id);
    if (!published) fail(`V4 published scenario ${policyScenario.id} is missing`);
    if (published.ebitdaMargin !== null || published.multiple !== null) fail(`V4 published scenario ${policyScenario.id} must not leak the legacy EBITDA/multiple method`);
    const numericBindings = [
      [published.probability, policyScenario.probability, "probability"],
      [published.revenueGrowth, policyScenario.revenueMultiplier - 1, "revenue growth alias"],
      [published.revenueMultiplier, policyScenario.revenueMultiplier, "revenue multiplier"],
      [published.revenue, policyScenario.revenue, "revenue"],
      [published.grossMarginDelta, policyScenario.grossMarginDelta, "gross-margin delta"],
      [published.forwardGrossProfitYield, policyScenario.forwardGrossProfitYield, "peer gross-profit yield"],
      [published.grossMargin, policyScenario.grossMargin, "GAAP gross margin"],
      [published.grossProfit, policyScenario.grossProfit, "gross profit"],
      [published.enterpriseValue, policyScenario.enterpriseValue, "enterprise value"],
      [published.netFundingAdjustment, policyScenario.netFundingAdjustment, "net funding adjustment"],
      [published.equityValue, policyScenario.equityValue, "equity value"],
      [published.baseDilutedShares, policyScenario.baseDilutedShares, "base diluted shares"],
      [published.incrementalContingentShares, policyScenario.incrementalContingentShares, "incremental contingent shares"],
      [published.dilutedShares, policyScenario.dilutedShares, "diluted shares"],
      [published.dilutionFactor, policyScenario.dilutionFactor, "dilution factor"],
      [published.preContingentTargetPrice, policyScenario.preContingentTargetPrice, "pre-contingent target"],
      [published.targetPrice, policyScenario.targetPrice, "target"],
      [published.return, policyScenario.return, "return"],
    ];
    for (const [actual, expected, label] of numericBindings) {
      if (!nearlyEqual(requireFinite(actual, `V4 published ${policyScenario.id} ${label}`), expected, 1e-9)) fail(`V4 published ${policyScenario.id} ${label} drifts from the bound policy`);
    }
    if (published.peerYieldQuantile !== policyScenario.peerYieldQuantile) fail(`V4 published ${policyScenario.id} peer-yield quantile drifts from the bound policy`);
    if (!canonicalEqual(published.applicableContingentDilutionEffectIds, policyScenario.applicableContingentDilutionEffectIds)
      || !canonicalEqual(published.applicableContingentDilutionEffects, policyScenario.applicableContingentDilutionEffects)) {
      fail(`V4 published ${policyScenario.id} contingent dilution drifts from the bound policy`);
    }
  }

  const hashes = {
    inputSha256: canonicalPolicySha256(policy.inputs),
    targetInputSha256: canonicalPolicySha256(policy.inputs.targetInputs),
    targetBlockSha256: canonicalPolicySha256(policy.targetBlock),
  };
  const policyWithoutFinalHash = Object.fromEntries(Object.entries(policy).filter(([key]) => key !== "scenarioPolicySha256"));
  hashes.scenarioPolicySha256 = canonicalPolicySha256(policyWithoutFinalHash);
  for (const [field, expected] of Object.entries(hashes)) {
    requireSha256(policy[field], `V4 scenario policy ${field}`);
    if (policy[field] !== expected) fail(`V4 scenario policy ${field} does not recalculate`);
  }
  if (policy.targetBlock.targetInputSha256 !== policy.targetInputSha256) fail("V4 target-block input hash does not match the scenario policy");

  const expectedIdentity = {
    policySetVersion: "valuation-policy-set-v2",
    policyId: PREPROFIT_V4_POLICY_ID,
    schemaVersion: PREPROFIT_V4_SCHEMA,
    methodVersion: PREPROFIT_V4_METHOD,
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
    status: "selected",
  };
  if (!canonicalEqual(snapshot.audit?.valuationPolicy, expectedIdentity)) fail("V4 audit valuation policy identity/hashes do not exactly bind the selected policy");
  return policy;
}

function assertPreprofitV5CapitalClaimBasis(value, anchors, asOfDate, currency, label) {
  const basis = exactKeys(value, new Set(["schemaVersion", "claimDate", "currency", "coverage", "claims"]), label);
  if (basis.schemaVersion !== PREPROFIT_V5_CLAIM_SCHEMA || basis.currency !== currency) fail(`${label} identity/currency is invalid`);
  const claimDate = exactIsoDate(basis.claimDate, `${label}.claimDate`);
  const staleness = elapsedDays(exactIsoDate(asOfDate, `${label}.asOfDate`), claimDate);
  if (staleness < 0 || staleness > 150) fail(`${label}.claimDate is post-as-of or stale`);
  const coverage = exactKeys(basis.coverage, new Set(["status", "basis", "sourceIds", "primarySourceIds"]), `${label}.coverage`);
  if (coverage.status !== "complete" || coverage.basis !== "issuer_disclosed_convertible_and_preferred_claim_universe") fail(`${label}.coverage is incomplete or unsupported`);
  const coverageSourceIds = requireCanonicalTextIds(coverage.sourceIds, `${label}.coverage.sourceIds`);
  const coveragePrimaryIds = requireCanonicalTextIds(coverage.primarySourceIds, `${label}.coverage.primarySourceIds`);
  if (coveragePrimaryIds.some((id) => !coverageSourceIds.includes(id))) fail(`${label}.coverage.primarySourceIds must be a subset of sourceIds`);

  const claims = requireArray(basis.claims, `${label}.claims`);
  const claimIds = new Set();
  let convertibleDebt = 0;
  let preferredEquity = 0;
  for (const [index, claim] of claims.entries()) {
    exactKeys(claim, new Set([
      "claimId", "claimType", "includedInAnchor", "anchorValue", "seniorClaimValue", "maximumConversionShares",
      "payoffModel", "conversionShareBasis", "offsetDisposition", "horizonCashDistributions", "distributionTreatment",
      "sourceIds", "primarySourceIds",
    ]), `${label}.claims.${index}`);
    const claimId = requireText(claim.claimId, `${label}.claims.${index}.claimId`);
    if (claim.claimId !== claimId || claimIds.has(claimId)) fail(`${label} has a duplicated or non-normalized claimId ${claimId}`);
    claimIds.add(claimId);
    if (!PREPROFIT_V5_CAPITAL_CLAIM_TYPES.has(claim.claimType)) fail(`${label}.${claimId} has an unsupported claimType`);
    const convertible = PREPROFIT_V5_CONVERTIBLE_TYPES.has(claim.claimType);
    const expectedAnchor = claim.claimType === "convertible_debt" ? "totalDebt" : "preferredEquity";
    if (claim.includedInAnchor !== expectedAnchor) fail(`${label}.${claimId}.includedInAnchor must be ${expectedAnchor}`);
    const anchorValue = requireFinite(claim.anchorValue, `${label}.${claimId}.anchorValue`);
    const seniorValue = requireFinite(claim.seniorClaimValue, `${label}.${claimId}.seniorClaimValue`);
    const maximumShares = requireFinite(claim.maximumConversionShares, `${label}.${claimId}.maximumConversionShares`);
    const distributions = requireFinite(claim.horizonCashDistributions, `${label}.${claimId}.horizonCashDistributions`);
    if (anchorValue <= 0 || seniorValue <= 0 || distributions < 0) fail(`${label}.${claimId} has invalid claim economics`);
    const distributionTreatment = requireEnum(
      claim.distributionTreatment,
      new Set(["none", "included_in_forward_operating_cash_flow", "additional_funding_outflow"]),
      `${label}.${claimId}.distributionTreatment`,
    );
    if ((distributions === 0) !== (distributionTreatment === "none")) fail(`${label}.${claimId} distribution treatment conflicts with its cash amount`);
    if (convertible) {
      if (maximumShares <= 0 || claim.payoffModel !== "holder_max_senior_or_conversion"
        || claim.conversionShareBasis !== "maximum_contractual_listed_security_equivalent_shares"
        || !new Set(["none", "excluded_conservative"]).has(claim.offsetDisposition)) {
        fail(`${label}.${claimId} does not use the controlled holder-max conversion contract`);
      }
    } else if (maximumShares !== 0 || claim.payoffModel !== "fixed_senior_claim"
      || claim.conversionShareBasis !== "not_applicable" || claim.offsetDisposition !== "not_applicable") {
      fail(`${label}.${claimId} does not use the fixed nonconvertible preferred contract`);
    }
    const sourceIds = requireCanonicalTextIds(claim.sourceIds, `${label}.${claimId}.sourceIds`);
    const primaryIds = requireCanonicalTextIds(claim.primarySourceIds, `${label}.${claimId}.primarySourceIds`);
    if (primaryIds.some((id) => !sourceIds.includes(id))) fail(`${label}.${claimId}.primarySourceIds must be a subset of sourceIds`);
    const anchorPrimary = anchors[expectedAnchor]?.primarySourceIds || [];
    if (!primaryIds.some((id) => anchorPrimary.includes(id))) fail(`${label}.${claimId} loses the primary evidence for its reported anchor`);
    if (claim.claimType === "convertible_debt") convertibleDebt += anchorValue;
    if (claim.claimType !== "convertible_debt") preferredEquity += anchorValue;
  }
  if (!canonicalEqual([...claimIds], [...claimIds].sort())) fail(`${label}.claims must use canonical claimId order`);
  if (!nearlyEqual(convertibleDebt, anchors.convertibleDebt.value, 1e-9)) fail(`${label} convertible-debt claims do not reconcile to convertibleDebt`);
  if (!nearlyEqual(preferredEquity, anchors.preferredEquity.value, 1e-9)) fail(`${label} preferred claims do not reconcile to preferredEquity`);
  return { basis, claimIds, claims };
}

function assertPreprofitV5CapitalClaimSources(basis, shareCount, sourcesById, asOfDate, label) {
  const records = [basis.coverage, ...basis.claims, shareCount.basicSharesOutstanding, ...shareCount.ordinaryDilutiveClaims, shareCount.coverage];
  for (const record of records) {
    for (const sourceId of record.sourceIds) {
      const source = sourcesById.get(sourceId);
      if (!source) fail(`${label} source ${sourceId} does not resolve`);
      const sourceDate = datePrefix(source.date, `${label} source ${sourceId} date`);
      if (sourceDate > asOfDate) fail(`${label} source ${sourceId} is post-as-of`);
    }
    for (const sourceId of record.primarySourceIds) {
      const source = sourcesById.get(sourceId);
      if (!source) fail(`${label} primary source ${sourceId} does not resolve`);
      if (!PREPROFIT_PRIMARY_SOURCE_AUTHORITIES.has(source.type) && !PREPROFIT_PRIMARY_SOURCE_AUTHORITIES.has(source.confidence)) {
        fail(`${label} primary source ${sourceId} is not labeled as primary authority`);
      }
    }
  }
  for (const sourceId of basis.coverage.sourceIds) {
    if (datePrefix(sourcesById.get(sourceId)?.date, `${label} coverage source ${sourceId} date`) < basis.claimDate) fail(`${label} coverage source ${sourceId} predates claimDate`);
  }
  for (const record of [shareCount.basicSharesOutstanding, ...shareCount.ordinaryDilutiveClaims, shareCount.coverage]) {
    for (const sourceId of record.sourceIds) {
      if (datePrefix(sourcesById.get(sourceId)?.date, `${label} share source ${sourceId} date`) < shareCount.shareCountDate) fail(`${label} share-count source ${sourceId} predates shareCountDate`);
    }
  }
}

function solvePreprofitV5CommonEquity(commonValuePool, baseDilutedShares, capitalClaimBasis) {
  const claims = capitalClaimBasis.claims
    .filter((claim) => PREPROFIT_V5_CONVERTIBLE_TYPES.has(claim.claimType))
    .sort((left, right) => (left.seniorClaimValue / left.maximumConversionShares) - (right.seniorClaimValue / right.maximumConversionShares)
      || left.claimId.localeCompare(right.claimId));
  const thresholds = [...new Set(claims.map((claim) => claim.seniorClaimValue / claim.maximumConversionShares))].sort((a, b) => a - b);
  const candidates = [];
  for (let count = 0; count <= thresholds.length; count += 1) {
    const convertedThresholds = new Set(thresholds.slice(0, count));
    const converted = claims.filter((claim) => convertedThresholds.has(claim.seniorClaimValue / claim.maximumConversionShares));
    const unconverted = claims.filter((claim) => !converted.includes(claim));
    const numerator = commonValuePool - unconverted.reduce((sum, claim) => sum + claim.seniorClaimValue, 0);
    const denominator = baseDilutedShares + converted.reduce((sum, claim) => sum + claim.maximumConversionShares, 0);
    const price = numerator / denominator;
    if (price <= 0) continue;
    const lower = count ? thresholds[count - 1] : null;
    const upper = count < thresholds.length ? thresholds[count] : null;
    if ((lower === null || price >= lower - 1e-12) && (upper === null || price < upper - 1e-12)) candidates.push(price);
  }
  if (candidates.length !== 1) fail("V5 common-equity capital-claim equation has no unique consistent positive solution");
  const price = candidates[0];
  let incrementalConvertibleShares = 0;
  const settlements = [...claims].sort((a, b) => a.claimId.localeCompare(b.claimId)).map((claim) => {
    const conversionThreshold = claim.seniorClaimValue / claim.maximumConversionShares;
    const asConverted = price >= conversionThreshold - 1e-12;
    if (asConverted) incrementalConvertibleShares += claim.maximumConversionShares;
    return {
      claimId: claim.claimId,
      claimType: claim.claimType,
      settlement: asConverted ? "as_converted" : "senior_claim",
      conversionThreshold,
      seniorClaimValue: claim.seniorClaimValue,
      maximumConversionShares: claim.maximumConversionShares,
      economicClaimValue: Math.max(claim.seniorClaimValue, claim.maximumConversionShares * price),
    };
  });
  const reconstructed = baseDilutedShares * price + settlements.reduce((sum, row) => sum + row.economicClaimValue, 0);
  if (Math.abs(reconstructed - commonValuePool) > Math.max(1e-8, Math.abs(commonValuePool) * 1e-10)) fail("V5 common-equity capital-claim solution does not reconstruct");
  return { price, settlements, incrementalConvertibleShares };
}

function rebuildPreprofitV5TargetBlock(targetInputs) {
  exactKeys(targetInputs, new Set([
    "ticker", "instrumentId", "issuerIdentity", "asOfDate", "horizonMonths", "valuationCurrency", "predecessorPolicyAttempts",
    "anchors", "shareCountBasis", "capitalClaimBasis", "peerSet", "contingentDilutionEffects",
  ]), "V5 target inputs");
  if (targetInputs.horizonMonths !== 18 || targetInputs.valuationCurrency !== "USD") fail("V5 target inputs require an 18-month USD valuation");
  const ticker = requireText(targetInputs.ticker, "V5 target ticker");
  if (ticker !== ticker.toUpperCase() || ticker.length > 12) fail("V5 target ticker is invalid");
  requireText(targetInputs.instrumentId, "V5 target instrumentId");
  exactIsoDate(targetInputs.asOfDate, "V5 target inputs asOfDate");
  const issuerIdentity = exactKeys(targetInputs.issuerIdentity, new Set(["ultimateParentId", "sourceIds", "primarySourceIds"]), "V5 issuer identity");
  const issuerUltimateParentId = requireText(issuerIdentity.ultimateParentId, "V5 issuer ultimateParentId");
  if (issuerUltimateParentId !== issuerUltimateParentId.toUpperCase()) fail("V5 issuer ultimateParentId must be normalized uppercase");
  const issuerSourceIds = requireCanonicalTextIds(issuerIdentity.sourceIds, "V5 issuer identity sourceIds");
  const issuerPrimaryIds = requireCanonicalTextIds(issuerIdentity.primarySourceIds, "V5 issuer identity primarySourceIds");
  if (issuerPrimaryIds.some((id) => !issuerSourceIds.includes(id))) fail("V5 issuer identity primarySourceIds must be a subset of sourceIds");

  exactKeys(targetInputs.anchors, SUBJECT_ANCHOR_FIELDS, "V5 issuer anchors");
  for (const name of SUBJECT_ANCHOR_FIELDS) assertV4Evidence(targetInputs.anchors[name], name, `V5 issuer anchor ${name}`);
  const anchors = targetInputs.anchors;
  if (anchors.ltmRevenue.value <= 0 || anchors.ltmGrossProfit.value <= 0 || anchors.ltmGrossProfit.value > anchors.ltmRevenue.value) fail("V5 issuer reported revenue/gross-profit anchors are invalid");
  if (anchors.ltmOperatingIncome.value > 0) fail("V5 issuer must be pre-profit on reported LTM operating income");
  if (anchors.ltmCashCapex.value <= 0 || anchors.ltmCashCapex.value / anchors.ltmRevenue.value < 0.2) fail("V5 issuer does not meet the capital-intensity gate");
  for (const name of ["cashAndEquivalents", "totalDebt", "convertibleDebt", "leaseLiabilities", "preferredEquity", "nonControllingInterests"]) if (anchors[name].value < 0) fail(`V5 issuer ${name} cannot be negative`);
  if (anchors.convertibleDebt.value > anchors.totalDebt.value) fail("V5 issuer convertible debt cannot exceed total debt");
  if (anchors.forwardRevenue.value <= 0 || anchors.forwardRevenue.value / anchors.ltmRevenue.value < 0.5 || anchors.forwardRevenue.value / anchors.ltmRevenue.value > 5) fail("V5 issuer forward revenue is not comparable to LTM revenue");
  if (anchors.forwardGrossMargin.value < 0.05 || anchors.forwardGrossMargin.value > 0.8 || anchors.forwardCumulativeCashCapex.value <= 0) fail("V5 issuer forward economics are outside the qualified range");
  const share = assertPreprofitV4ShareCountBasis(targetInputs.shareCountBasis, targetInputs.asOfDate);
  const capital = assertPreprofitV5CapitalClaimBasis(targetInputs.capitalClaimBasis, anchors, targetInputs.asOfDate, "USD", "V5 issuer capital-claim basis");
  for (const id of share.claimIds) if (capital.claimIds.has(id)) fail(`V5 issuer reuses claim ID ${id} across ordinary and capital ledgers`);

  const predecessorIds = new Set(["ordinary_source_forward", "ordinary_reported_trend", "issuer_adjusted_reported_trend"]);
  const predecessorMethods = {
    ordinary_source_forward: "source-anchored-relative-equity-operating-income-18m-v3",
    ordinary_reported_trend: "source-anchored-relative-equity-operating-income-18m-v3",
    issuer_adjusted_reported_trend: "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
  };
  const predecessorRows = requireArray(targetInputs.predecessorPolicyAttempts, "V5 predecessor policy attempts", { nonEmpty: true });
  const expectedPredecessorOrder = ["issuer_adjusted_reported_trend", "ordinary_reported_trend", "ordinary_source_forward"];
  if (!canonicalEqual(predecessorRows.map((row) => row.policyId), expectedPredecessorOrder)) fail("V5 predecessor attempts must use canonical policyId order");
  for (const [index, row] of predecessorRows.entries()) {
    exactKeys(row, new Set(["policyId", "methodVersion", "status", "reasonCodes", "sourceIds"]), `V5 predecessor attempt ${index}`);
    if (!predecessorIds.delete(row.policyId) || row.status !== "ineligible" || row.methodVersion !== predecessorMethods[row.policyId]) fail(`V5 predecessor attempt ${index} is not an exact ineligible predecessor`);
    const reasonCodes = requireCanonicalTextIds(row.reasonCodes, `V5 predecessor attempt ${index}.reasonCodes`);
    const requiredReason = row.policyId === "issuer_adjusted_reported_trend"
      ? reasonCodes.some((reason) => ["incomplete_issuer_adjusted_reconciliation", "nonpositive_issuer_adjusted_operating_income"].includes(reason))
      : reasonCodes.includes("nonpositive_reported_operating_income");
    if (!requiredReason) fail(`V5 predecessor attempt ${index} lacks the required ineligibility reason`);
    requireCanonicalTextIds(row.sourceIds, `V5 predecessor attempt ${index}.sourceIds`);
  }
  if (predecessorIds.size) fail("V5 predecessor policy attempts are incomplete");

  const peerSet = exactKeys(targetInputs.peerSet, new Set(["schemaVersion", "selection", "selectionSha256", "observationsFrozenAt", "observations"]), "V5 peer set");
  if (peerSet.schemaVersion !== PREPROFIT_V5_PEER_SCHEMA) fail("V5 peer set schemaVersion is invalid");
  const selection = exactKeys(peerSet.selection, new Set(["peerSetId", "archetypeCode", "selectionRuleVersion", "frozenAt", "selectedPeerIds", "sourceIds"]), "V5 peer selection");
  if (selection.selectionRuleVersion !== "capital-intensive-pure-play-peer-selection-v1") fail("V5 peer selection rule is invalid");
  if (peerSet.selectionSha256 !== canonicalPolicySha256(selection)) fail("V5 peer selection hash does not recalculate");
  const frozenAt = exactIsoDate(selection.frozenAt, "V5 peer selection frozenAt");
  const observationsFrozenAt = exactIsoDate(peerSet.observationsFrozenAt, "V5 peer observationsFrozenAt");
  if (!(frozenAt < observationsFrozenAt && observationsFrozenAt <= targetInputs.asOfDate)) fail("V5 peer selection and observation chronology is invalid");
  const selectedIds = requireCanonicalTextIds(selection.selectedPeerIds, "V5 selected peer IDs");
  const rawPeers = requireArray(peerSet.observations, "V5 peer observations", { nonEmpty: true });
  if (rawPeers.length < 5 || rawPeers.length > 12 || rawPeers.length !== selectedIds.length) fail("V5 peer set must contain exactly its 5-12 predeclared peers");
  const peerAnchorFields = new Set([...PEER_ANCHOR_FIELDS, "convertibleDebt"]);
  const peerObservations = [];
  const peerParents = new Set();
  const peerTickers = new Set();
  for (const [index, peer] of rawPeers.entries()) {
    exactKeys(peer, new Set(["peerId", "ultimateParentId", "ticker", "currency", "purePlay", "archetypeCode", "shareCountBasis", "capitalClaimBasis", "sourceIds", ...peerAnchorFields]), `V5 peer observation ${index}`);
    const peerId = requireText(peer.peerId, `V5 peer ${index}.peerId`);
    const ticker = requireText(peer.ticker, `V5 peer ${peerId}.ticker`);
    const parent = requireText(peer.ultimateParentId, `V5 peer ${peerId}.ultimateParentId`);
    const currency = requireText(peer.currency, `V5 peer ${peerId}.currency`);
    if (ticker !== ticker.toUpperCase() || parent !== parent.toUpperCase() || currency !== currency.toUpperCase() || currency.length !== 3) fail(`V5 peer ${peerId} identity is not normalized`);
    if (ticker === targetInputs.ticker || parent === issuerUltimateParentId || peerTickers.has(ticker) || peerParents.has(parent)) fail(`V5 peer ${peerId} duplicates the issuer, ticker, or ultimate parent`);
    peerTickers.add(ticker); peerParents.add(parent);
    if (peer.purePlay !== true || peer.archetypeCode !== selection.archetypeCode) fail(`V5 peer ${peerId} conflicts with the frozen pure-play archetype`);
    requireCanonicalTextIds(peer.sourceIds, `V5 peer ${peerId}.sourceIds`);
    for (const name of peerAnchorFields) assertV4Evidence(peer[name], name, `V5 peer ${peerId}.${name}`, { peer: true, market: name === "currentPrice" });
    if (!(frozenAt < peer.currentPrice.observedAt && peer.currentPrice.observedAt <= observationsFrozenAt)
      || !(frozenAt < peer.forwardRevenue.observedAt && peer.forwardRevenue.observedAt <= observationsFrozenAt)
      || !(frozenAt < peer.forwardGrossMargin.observedAt && peer.forwardGrossMargin.observedAt <= observationsFrozenAt)) fail(`V5 peer ${peerId} market/forward evidence violates the frozen chronology`);
    if (peer.currentPrice.value <= 0 || peer.ltmRevenue.value <= 0 || peer.ltmCashCapex.value <= 0 || peer.ltmCashCapex.value / peer.ltmRevenue.value < 0.2) fail(`V5 peer ${peerId} fails reported capital-intensive economics`);
    if (peer.forwardRevenue.value <= 0 || peer.forwardRevenue.value / peer.ltmRevenue.value < 0.5 || peer.forwardRevenue.value / peer.ltmRevenue.value > 5 || peer.forwardGrossMargin.value < 0.05 || peer.forwardGrossMargin.value > 0.8) fail(`V5 peer ${peerId} has invalid forward economics`);
    for (const name of ["cashAndEquivalents", "totalDebt", "convertibleDebt", "leaseLiabilities", "preferredEquity", "nonControllingInterests"]) if (peer[name].value < 0) fail(`V5 peer ${peerId} ${name} cannot be negative`);
    if (peer.convertibleDebt.value > peer.totalDebt.value) fail(`V5 peer ${peerId} convertible debt exceeds total debt`);
    const peerShare = assertPreprofitV4ShareCountBasis(peer.shareCountBasis, targetInputs.asOfDate);
    if (!nearlyEqual(peer.basicSharesOutstanding.value, peerShare.basicShares, 1e-9)
      || peer.basicSharesOutstanding.balanceSheetDate !== peer.shareCountBasis.shareCountDate
      || !canonicalEqual(peer.basicSharesOutstanding.sourceIds, peer.shareCountBasis.basicSharesOutstanding.sourceIds)
      || !canonicalEqual(peer.basicSharesOutstanding.primarySourceIds, peer.shareCountBasis.basicSharesOutstanding.primarySourceIds)) fail(`V5 peer ${peerId} point-in-time basic-share evidence does not reconcile`);
    const peerCapital = assertPreprofitV5CapitalClaimBasis(peer.capitalClaimBasis, peer, targetInputs.asOfDate, currency, `V5 peer ${peerId} capital-claim basis`);
    for (const id of peerShare.claimIds) if (peerCapital.claimIds.has(id)) fail(`V5 peer ${peerId} reuses claim ID ${id} across ledgers`);
    const equityValue = peer.currentPrice.value * peerShare.baseDilutedShares;
    const straightDebt = peer.totalDebt.value - peer.convertibleDebt.value;
    const fixedPreferred = peerCapital.claims.filter((claim) => claim.claimType === "nonconvertible_preferred").reduce((sum, claim) => sum + claim.seniorClaimValue, 0);
    const convertibleValues = peerCapital.claims.filter((claim) => PREPROFIT_V5_CONVERTIBLE_TYPES.has(claim.claimType)).sort((a, b) => a.claimId.localeCompare(b.claimId)).map((claim) => {
      const asConvertedValue = claim.maximumConversionShares * peer.currentPrice.value;
      return {
        claimId: claim.claimId,
        claimType: claim.claimType,
        settlement: asConvertedValue >= claim.seniorClaimValue ? "as_converted" : "senior_claim",
        conversionThreshold: claim.seniorClaimValue / claim.maximumConversionShares,
        seniorClaimValue: claim.seniorClaimValue,
        maximumConversionShares: claim.maximumConversionShares,
        economicClaimValue: Math.max(claim.seniorClaimValue, asConvertedValue),
      };
    });
    const convertibleTotal = convertibleValues.reduce((sum, row) => sum + row.economicClaimValue, 0);
    const enterpriseValue = equityValue + straightDebt + peer.leaseLiabilities.value + peer.nonControllingInterests.value + fixedPreferred + convertibleTotal - peer.cashAndEquivalents.value;
    const forwardGrossProfit = peer.forwardRevenue.value * peer.forwardGrossMargin.value;
    const forwardGrossProfitYield = forwardGrossProfit / enterpriseValue;
    if (enterpriseValue <= 0 || forwardGrossProfit <= 0 || forwardGrossProfitYield < 0.01 || forwardGrossProfitYield > 2) fail(`V5 peer ${peerId} has invalid valuation economics`);
    peerObservations.push({
      peerId, ticker, ultimateParentId: parent,
      basicSharesOutstanding: peerShare.basicShares,
      ordinaryDilutiveShares: peerShare.ordinaryDilutiveShares,
      baseDilutedShares: peerShare.baseDilutedShares,
      equityValueLocalCurrencyMillions: equityValue,
      straightDebtLocalCurrencyMillions: straightDebt,
      leaseLiabilitiesLocalCurrencyMillions: peer.leaseLiabilities.value,
      nonControllingInterestsLocalCurrencyMillions: peer.nonControllingInterests.value,
      fixedPreferredClaimsLocalCurrencyMillions: fixedPreferred,
      convertibleCapitalClaimValues: convertibleValues,
      convertibleCapitalClaimValueLocalCurrencyMillions: convertibleTotal,
      cashAndEquivalentsLocalCurrencyMillions: peer.cashAndEquivalents.value,
      enterpriseValueLocalCurrencyMillions: enterpriseValue,
      forwardRevenueLocalCurrencyMillions: peer.forwardRevenue.value,
      forwardGrossMargin: peer.forwardGrossMargin.value,
      forwardGrossProfitLocalCurrencyMillions: forwardGrossProfit,
      forwardGrossProfitYield,
    });
  }
  peerObservations.sort((a, b) => a.peerId.localeCompare(b.peerId));
  if (!canonicalEqual(peerObservations.map((row) => row.peerId), selectedIds)) fail("V5 peer observations do not exactly match the frozen peer selection");
  const yields = peerObservations.map((row) => row.forwardGrossProfitYield);
  const q25 = nearestRank(yields, 0.25); const q50 = nearestRank(yields, 0.5); const q75 = nearestRank(yields, 0.75);
  if (q25 <= 0 || q75 / q25 > 3) fail("V5 peer gross-profit-yield distribution is too dispersed");
  const peerYieldDistribution = { quantileMethod: "nearest-rank", peerCount: peerObservations.length, observations: peerObservations, q25, q50, q75, scenarioYield: { bear: q75, base: q50, bull: q25 } };

  const effects = requireArray(targetInputs.contingentDilutionEffects, "V5 contingent dilution effects");
  const effectIds = new Set(); const contingentClaimIds = new Set(); const linkedIds = new Set();
  for (const [index, effect] of effects.entries()) {
    exactKeys(effect, new Set(["effectId", "claimId", "linkedEconomicEffectId", "scenarioIds", "incrementalShares", "milestoneDescription", "sourceIds", "primarySourceIds"]), `V5 contingent dilution effect ${index}`);
    const effectId = requireText(effect.effectId, `V5 contingent effect ${index}.effectId`);
    const claimId = requireText(effect.claimId, `V5 contingent effect ${index}.claimId`);
    const linkedId = requireText(effect.linkedEconomicEffectId, `V5 contingent effect ${index}.linkedEconomicEffectId`);
    if (effectIds.has(effectId) || contingentClaimIds.has(claimId) || linkedIds.has(linkedId) || share.claimIds.has(claimId) || capital.claimIds.has(claimId)) fail(`V5 contingent effect ${effectId} duplicates an ID across ledgers`);
    effectIds.add(effectId); contingentClaimIds.add(claimId); linkedIds.add(linkedId);
    const scenarioIds = requireArray(effect.scenarioIds, `V5 contingent effect ${effectId}.scenarioIds`, { nonEmpty: true });
    if (scenarioIds.some((id) => !SCENARIO_IDS.has(id)) || !canonicalEqual(scenarioIds, PREPROFIT_V4_SCENARIO_ORDER.filter((id) => scenarioIds.includes(id)))) fail(`V5 contingent effect ${effectId} has invalid scenario order`);
    if (requireFinite(effect.incrementalShares, `V5 contingent effect ${effectId}.incrementalShares`) <= 0) fail(`V5 contingent effect ${effectId} shares must be positive`);
    requireText(effect.milestoneDescription, `V5 contingent effect ${effectId}.milestoneDescription`);
    const sourceIds = requireCanonicalTextIds(effect.sourceIds, `V5 contingent effect ${effectId}.sourceIds`);
    const primaryIds = requireCanonicalTextIds(effect.primarySourceIds, `V5 contingent effect ${effectId}.primarySourceIds`);
    if (primaryIds.some((id) => !sourceIds.includes(id))) fail(`V5 contingent effect ${effectId} primary evidence is unresolved`);
  }
  if (!canonicalEqual([...effectIds], [...effectIds].sort())) fail("V5 contingent dilution effects must use canonical effectId order");

  const straightDebt = anchors.totalDebt.value - anchors.convertibleDebt.value;
  const fixedPreferred = capital.claims.filter((claim) => claim.claimType === "nonconvertible_preferred").reduce((sum, claim) => sum + claim.seniorClaimValue, 0);
  const additionalDistributions = capital.claims.filter((claim) => claim.distributionTreatment === "additional_funding_outflow").reduce((sum, claim) => sum + claim.horizonCashDistributions, 0);
  const annualizedOcf = anchors.ltmOperatingCashFlow.value * 1.5;
  const selectedOcf = Math.min(0, annualizedOcf, anchors.forwardCumulativeOperatingCashFlow.value);
  const annualizedCapex = anchors.ltmCashCapex.value * 1.5;
  const selectedCapex = Math.max(annualizedCapex, anchors.forwardCumulativeCashCapex.value);
  const claimsBeforeConvertibles = straightDebt + anchors.leaseLiabilities.value + anchors.nonControllingInterests.value + fixedPreferred;
  const commonAdjustment = anchors.cashAndEquivalents.value + selectedOcf - selectedCapex - claimsBeforeConvertibles - additionalDistributions;
  const fundingBridge = {
    cashAndEquivalentsUsdMillions: anchors.cashAndEquivalents.value,
    totalDebtUsdMillions: anchors.totalDebt.value,
    convertibleDebtIncludedInTotalDebtUsdMillions: anchors.convertibleDebt.value,
    straightDebtUsdMillions: straightDebt,
    leaseLiabilitiesUsdMillions: anchors.leaseLiabilities.value,
    preferredEquityAnchorUsdMillions: anchors.preferredEquity.value,
    fixedPreferredClaimsUsdMillions: fixedPreferred,
    nonControllingInterestsUsdMillions: anchors.nonControllingInterests.value,
    claimsBeforeConvertibleSettlementUsdMillions: claimsBeforeConvertibles,
    additionalCapitalClaimDistributionsUsdMillions: additionalDistributions,
    ltmOperatingCashFlowUsdMillions: anchors.ltmOperatingCashFlow.value,
    annualizedLtmOperatingCashFlowUsdMillions: annualizedOcf,
    forwardCumulativeOperatingCashFlowUsdMillions: anchors.forwardCumulativeOperatingCashFlow.value,
    selectedOperatingCashFlowUsdMillions: selectedOcf,
    ltmCashCapexUsdMillions: anchors.ltmCashCapex.value,
    annualizedLtmCashCapexUsdMillions: annualizedCapex,
    forwardCumulativeCashCapexUsdMillions: anchors.forwardCumulativeCashCapex.value,
    selectedCashCapexUsdMillions: selectedCapex,
    commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions: commonAdjustment,
  };
  const scenarios = PREPROFIT_V4_SCENARIO_ORDER.map((id) => {
    const sensitivity = PREPROFIT_V4_SENSITIVITIES[id];
    const revenue = anchors.forwardRevenue.value * sensitivity.revenueMultiplier;
    const grossMargin = anchors.forwardGrossMargin.value + sensitivity.grossMarginDelta;
    if (grossMargin < 0.01 || grossMargin > 0.85) fail(`V5 ${id} gross margin falls outside 1%-85%`);
    const grossProfit = revenue * grossMargin;
    const forwardGrossProfitYield = peerYieldDistribution[sensitivity.peerYieldQuantile];
    const enterpriseValue = grossProfit / forwardGrossProfitYield;
    const commonValuePool = enterpriseValue + commonAdjustment;
    if (commonValuePool <= 0) fail(`V5 ${id} common-value pool is non-positive after the conservative funding bridge`);
    const solved = solvePreprofitV5CommonEquity(commonValuePool, share.baseDilutedShares, targetInputs.capitalClaimBasis);
    const postConversionShares = share.baseDilutedShares + solved.incrementalConvertibleShares;
    const applicableEffects = effects.filter((effect) => effect.scenarioIds.includes(id)).map((effect) => structuredClone(effect));
    const incrementalContingentShares = applicableEffects.reduce((sum, effect) => sum + effect.incrementalShares, 0);
    const dilutedShares = postConversionShares + incrementalContingentShares;
    if (dilutedShares <= 0) fail(`V5 ${id} diluted shares must be positive`);
    const contingentDilutionFactor = postConversionShares / dilutedShares;
    const targetPrice = solved.price * contingentDilutionFactor;
    if (targetPrice <= 0) fail(`V5 ${id} target price must be positive`);
    return {
      id, probability: PREPROFIT_V4_PROBABILITIES[id], ...sensitivity, forwardGrossProfitYield,
      revenue, grossMargin, grossProfit, enterpriseValue,
      commonValuePoolAdjustmentBeforeConvertibleClaims: commonAdjustment,
      commonValuePoolBeforeConvertibleClaims: commonValuePool,
      baseDilutedShares: share.baseDilutedShares,
      incrementalConvertibleShares: solved.incrementalConvertibleShares,
      postConversionShares,
      convertibleDilutionFactor: share.baseDilutedShares / postConversionShares,
      capitalClaimSettlements: solved.settlements,
      preContingentTargetPrice: solved.price,
      applicableContingentDilutionEffectIds: applicableEffects.map((effect) => effect.effectId),
      applicableContingentDilutionEffects: applicableEffects,
      incrementalContingentShares,
      dilutedShares,
      contingentDilutionFactor,
      dilutionFactor: share.baseDilutedShares / dilutedShares,
      targetPrice,
    };
  });
  const derived = {
    ltmGrossMargin: anchors.ltmGrossProfit.value / anchors.ltmRevenue.value,
    capitalIntensity: anchors.ltmCashCapex.value / anchors.ltmRevenue.value,
    forwardRevenueToLtm: anchors.forwardRevenue.value / anchors.ltmRevenue.value,
    peerCount: peerObservations.length,
    basicSharesOutstanding: share.basicShares,
    ordinaryDilutiveShares: share.ordinaryDilutiveShares,
    baseDilutedShares: share.baseDilutedShares,
    absoluteValuationIdentity: "enterprise value = scenario forward gross profit / frozen peer forward gross-profit yield; common-value pool subtracts straight debt, leases, NCI, fixed preferred, cash capex, selected operating cash outflow, and additional claim distributions before solving base shares times price plus holder-max convertible claims; contingent dilution applies once afterward",
  };
  return {
    schemaVersion: PREPROFIT_V5_TARGET_SCHEMA,
    policyId: PREPROFIT_V4_POLICY_ID,
    ticker: targetInputs.ticker,
    instrumentId: targetInputs.instrumentId,
    asOfDate: targetInputs.asOfDate,
    horizonMonths: 18,
    targetInputSha256: canonicalPolicySha256(targetInputs),
    probabilityPolicy: structuredClone(PREPROFIT_V4_PROBABILITIES),
    sensitivityPolicy: structuredClone(PREPROFIT_V4_SENSITIVITIES),
    derived, fundingBridge, peerYieldDistribution, scenarios,
  };
}

export function reconstructPreprofitV5ScenarioPolicy(inputs) {
  exactKeys(inputs, new Set(["schemaVersion", "policyId", "forecastMode", "targetInputs", "marketComparison"]), "V5 scenario policy inputs");
  if (inputs.schemaVersion !== PREPROFIT_V5_INPUT_SCHEMA || inputs.policyId !== PREPROFIT_V4_POLICY_ID || inputs.forecastMode !== PREPROFIT_V4_POLICY_ID) fail("V5 input policy identity has drifted");
  exactKeys(inputs.marketComparison, new Set(["currentPrice"]), "V5 market comparison");
  const comparisonPrice = assertV4Evidence(inputs.marketComparison.currentPrice, "currentPrice", "V5 market comparison current price", { market: true });
  if (comparisonPrice <= 0) fail("V5 comparison price must be positive");
  const targetBlock = rebuildPreprofitV5TargetBlock(inputs.targetInputs);
  const output = {
    schemaVersion: PREPROFIT_V5_SCHEMA,
    policyId: PREPROFIT_V4_POLICY_ID,
    methodVersion: PREPROFIT_V5_METHOD,
    ticker: inputs.targetInputs.ticker,
    instrumentId: inputs.targetInputs.instrumentId,
    asOfDate: inputs.targetInputs.asOfDate,
    horizonMonths: 18,
    forecastMode: PREPROFIT_V4_POLICY_ID,
    valuationDataQuality: "complete",
    inputSha256: canonicalPolicySha256(inputs),
    targetInputSha256: targetBlock.targetInputSha256,
    targetBlockSha256: canonicalPolicySha256(targetBlock),
    inputs: structuredClone(inputs),
    probabilityPolicy: structuredClone(targetBlock.probabilityPolicy),
    sensitivityPolicy: structuredClone(targetBlock.sensitivityPolicy),
    derived: structuredClone(targetBlock.derived),
    targetBlock,
    scenarios: targetBlock.scenarios.map((scenario) => ({ ...structuredClone(scenario), return: scenario.targetPrice / comparisonPrice - 1 })),
  };
  return { ...output, scenarioPolicySha256: canonicalPolicySha256(output) };
}

function assertPreprofitV5Policy(snapshot, finance, sourcesById) {
  const schemaMatch = String(snapshot.schemaVersion || "").match(/^(\d+)\.(\d+)$/);
  if (!schemaMatch || Number(schemaMatch[1]) < 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) < 8)) fail("qualified V5 reports require site schema version 1.8 or newer");
  if (snapshot.publication?.mode !== "full" || snapshot.audit?.publicationMode !== "full") fail("qualified V5 reports and their audit binding must remain in full publication mode");
  if (snapshot.valuation?.eligibility !== undefined || snapshot.audit?.valuationEligibilitySha256 !== undefined || snapshot.decision?.investmentDecisionStatus !== undefined) fail("qualified V5 reports must not retain research-only fields");
  const policy = exactKeys(snapshot.valuation?.scenarioPolicy, new Set([
    "schemaVersion", "policyId", "methodVersion", "ticker", "instrumentId", "asOfDate", "horizonMonths", "forecastMode",
    "valuationDataQuality", "inputSha256", "targetInputSha256", "targetBlockSha256", "inputs", "probabilityPolicy",
    "sensitivityPolicy", "derived", "targetBlock", "scenarios", "scenarioPolicySha256",
  ]), "V5 scenario policy");
  if (policy.schemaVersion !== PREPROFIT_V5_SCHEMA || policy.policyId !== PREPROFIT_V4_POLICY_ID || policy.methodVersion !== PREPROFIT_V5_METHOD) fail("V5 scenario policy identity has drifted");
  if (policy.forecastMode !== PREPROFIT_V4_POLICY_ID || policy.horizonMonths !== 18 || policy.valuationDataQuality !== "complete") fail("V5 scenario policy qualification metadata is invalid");
  if (policy.ticker !== snapshot.identity.ticker || policy.instrumentId !== snapshot.listedInstrument?.instrumentId) fail("V5 scenario policy report identity has drifted");
  const policyAsOfDate = datePrefix(policy.asOfDate, "V5 scenario policy asOfDate");
  const analysisDate = datePrefix(snapshot.identity.analysisDate, "V5 report analysisDate");
  if (policyAsOfDate > analysisDate || businessDaysBetween(policyAsOfDate, analysisDate) > 1) fail("V5 market date must be no later than and at most one trading day before analysisDate");
  const comparisonPrice = assertV4Evidence(policy.inputs?.marketComparison?.currentPrice, "currentPrice", "V5 market comparison current price", { market: true });
  if (!nearlyEqual(comparisonPrice, finance.currentPrice)) fail("V5 comparison price does not match the report valuation price");
  const forbiddenTargetKeys = [];
  walk(policy.inputs?.targetInputs, (_value, path) => {
    const key = path.at(-1) || "";
    if (/(?:subject|issuer).*current.*(?:price|multiple|yield)|subjectCurrentMultiple|subjectCurrentGrossProfitYield/i.test(key)) forbiddenTargetKeys.push(path.join("."));
  });
  if (forbiddenTargetKeys.length) fail(`V5 price-independent target inputs contain a subject-current field at ${forbiddenTargetKeys[0]}`);
  const expected = reconstructPreprofitV5ScenarioPolicy(policy.inputs);
  if (!canonicalEqual(policy, expected)) fail("V5 scenario policy conflicts with deterministic claim-aware reconstruction");
  for (const sourceId of policy.inputs.targetInputs.peerSet.selection.sourceIds) {
    const source = sourcesById.get(sourceId);
    if (!source) fail(`V5 peer-selection source ${sourceId} does not resolve`);
    if (datePrefix(source.date, `V5 peer-selection source ${sourceId} date`) > policy.inputs.targetInputs.peerSet.selection.frozenAt) {
      fail(`V5 peer-selection source ${sourceId} is dated after the selection freeze`);
    }
  }
  assertPreprofitV4ShareSources(policy.inputs.targetInputs.shareCountBasis, sourcesById);
  assertPreprofitV5CapitalClaimSources(policy.inputs.targetInputs.capitalClaimBasis, policy.inputs.targetInputs.shareCountBasis, sourcesById, policy.asOfDate, "V5 issuer");
  for (const peer of policy.inputs.targetInputs.peerSet.observations) {
    assertPreprofitV5CapitalClaimSources(peer.capitalClaimBasis, peer.shareCountBasis, sourcesById, policy.asOfDate, `V5 peer ${peer.peerId}`);
  }
  for (const [index, scenario] of policy.targetBlock.scenarios.entries()) exactKeys(scenario, PREPROFIT_V5_TARGET_FIELDS, `V5 target scenario ${index}`);
  for (const policyScenario of expected.scenarios) {
    const published = finance.scenariosById.get(policyScenario.id);
    if (!published) fail(`V5 published scenario ${policyScenario.id} is missing`);
    if (published.ebitdaMargin !== null || published.multiple !== null) fail(`V5 published scenario ${policyScenario.id} must not leak the legacy EBITDA/multiple method`);
    const bindings = [
      [published.probability, policyScenario.probability, "probability"],
      [published.revenueGrowth, policyScenario.revenueMultiplier - 1, "revenue growth alias"],
      [published.revenueMultiplier, policyScenario.revenueMultiplier, "revenue multiplier"],
      [published.revenue, policyScenario.revenue, "revenue"],
      [published.grossMarginDelta, policyScenario.grossMarginDelta, "gross-margin delta"],
      [published.forwardGrossProfitYield, policyScenario.forwardGrossProfitYield, "peer gross-profit yield"],
      [published.grossMargin, policyScenario.grossMargin, "gross margin"],
      [published.grossProfit, policyScenario.grossProfit, "gross profit"],
      [published.enterpriseValue, policyScenario.enterpriseValue, "enterprise value"],
      [published.commonValuePoolAdjustmentBeforeConvertibleClaims, policyScenario.commonValuePoolAdjustmentBeforeConvertibleClaims, "common-value adjustment"],
      [published.commonValuePoolBeforeConvertibleClaims, policyScenario.commonValuePoolBeforeConvertibleClaims, "common-value pool"],
      [published.baseDilutedShares, policyScenario.baseDilutedShares, "base diluted shares"],
      [published.incrementalConvertibleShares, policyScenario.incrementalConvertibleShares, "incremental convertible shares"],
      [published.postConversionShares, policyScenario.postConversionShares, "post-conversion shares"],
      [published.convertibleDilutionFactor, policyScenario.convertibleDilutionFactor, "convertible dilution factor"],
      [published.preContingentTargetPrice, policyScenario.preContingentTargetPrice, "pre-contingent target"],
      [published.incrementalContingentShares, policyScenario.incrementalContingentShares, "incremental contingent shares"],
      [published.dilutedShares, policyScenario.dilutedShares, "diluted shares"],
      [published.contingentDilutionFactor, policyScenario.contingentDilutionFactor, "contingent dilution factor"],
      [published.dilutionFactor, policyScenario.dilutionFactor, "total dilution factor"],
      [published.targetPrice, policyScenario.targetPrice, "target"],
      [published.return, policyScenario.return, "return"],
    ];
    for (const [actual, wanted, label] of bindings) if (!nearlyEqual(requireFinite(actual, `V5 published ${policyScenario.id} ${label}`), wanted, 1e-9)) fail(`V5 published ${policyScenario.id} ${label} drifts from the bound policy`);
    if (published.peerYieldQuantile !== policyScenario.peerYieldQuantile
      || !canonicalEqual(published.capitalClaimSettlements, policyScenario.capitalClaimSettlements)
      || !canonicalEqual(published.applicableContingentDilutionEffectIds, policyScenario.applicableContingentDilutionEffectIds)
      || !canonicalEqual(published.applicableContingentDilutionEffects, policyScenario.applicableContingentDilutionEffects)) fail(`V5 published ${policyScenario.id} claim/dilution details drift from the bound policy`);
  }
  const expectedIdentity = {
    policySetVersion: PREPROFIT_V5_POLICY_SET,
    policyId: PREPROFIT_V4_POLICY_ID,
    schemaVersion: PREPROFIT_V5_SCHEMA,
    methodVersion: PREPROFIT_V5_METHOD,
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
    status: "selected",
  };
  if (!canonicalEqual(snapshot.audit?.valuationPolicy, expectedIdentity)) fail("V5 audit valuation policy identity/hashes do not exactly bind the selected policy");
  return policy;
}

function expectedLossProbabilityAtPrice(scenarios, entryPrice) {
  return scenarios.filter((scenario) => scenario.targetPrice < entryPrice).reduce((sum, scenario) => sum + scenario.probability, 0);
}

function assertDecisionContract(snapshot, finance) {
  const decision = snapshot.decision;
  if (!isRecord(decision)) fail("decision is required");
  const instrument = snapshot.listedInstrument;
  if (!isRecord(instrument)) fail("full reports require listedInstrument");
  const instrumentId = requireText(instrument.instrumentId, "listedInstrument.instrumentId");
  if (instrument.ticker !== snapshot.identity.ticker) fail("listed instrument ticker does not match report identity");
  requireText(instrument.exchange, "listedInstrument.exchange");
  requireText(instrument.instrumentType, "listedInstrument.instrumentType");
  requireText(instrument.tradingCurrency, "listedInstrument.tradingCurrency");
  requireText(instrument.underlyingSecurity, "listedInstrument.underlyingSecurity");
  if (requireText(decision.instrumentId, "decision.instrumentId") !== instrumentId) fail("decision instrument ID does not match listed instrument");
  if (Object.hasOwn(decision, "recommendation")) fail("full reports must not publish free-text decision.recommendation");
  if (Object.hasOwn(decision, "conviction")) fail("full reports must use controlled decision.evidenceConfidence instead of conviction");
  requireText(decision.recommendationExplanation, "decision.recommendationExplanation");
  requireText(decision.primaryDownside, "decision.primaryDownside");
  requireText(decision.falsifier, "decision.falsifier");
  const recommendation = requireEnum(decision.recommendationClass, RECOMMENDATION_CLASSES, "decision.recommendationClass");
  requireEnum(decision.evidenceConfidence, EVIDENCE_CONFIDENCE_VALUES, "decision.evidenceConfidence");
  const valuationDataQuality = requireEnum(decision.valuationDataQuality, DATA_QUALITY_VALUES, "decision.valuationDataQuality");
  const technicalPosture = requireEnum(decision.technicalPosture, TECHNICAL_POSTURES, "decision.technicalPosture");
  const twoXVerdict = requireEnum(decision.twoXVerdict, TWO_X_VERDICTS, "decision.twoXVerdict");

  if (!nearlyEqual(requireFinite(decision.currentPrice, "decision.currentPrice"), finance.currentPrice)) fail("decision current price does not match valuation price");
  if (!nearlyEqual(requireFinite(decision.expectedReturn, "decision.expectedReturn"), finance.expectedReturn)) fail("decision expected return does not match scenario math");
  if (!nearlyEqual(requireFinite(decision.lossProbability, "decision.lossProbability"), finance.probabilityOfLoss)) fail("decision loss probability does not match scenario math");
  if (!nearlyEqual(requireFinite(decision.twoXRequiredPrice, "decision.twoXRequiredPrice"), finance.required2x)) fail("decision 2x required price does not match valuation price");

  const isQualifiedPreprofit = isPreprofitV4Snapshot(snapshot) || isPreprofitV5Snapshot(snapshot);
  const requiredExpectedReturn = isQualifiedPreprofit ? 0.25 : 0.15;
  const derivedRecommendation = valuationDataQuality === "complete"
    && finance.expectedReturn >= requiredExpectedReturn
    && finance.base.targetPrice >= finance.currentPrice
    && finance.probabilityOfLoss <= 0.35
    ? "buy"
    : finance.expectedReturn > 0 && finance.base.targetPrice >= finance.currentPrice
      ? "watch"
      : "avoid";
  if (recommendation !== derivedRecommendation) fail(`controlled recommendation ${recommendation} does not match derived ${derivedRecommendation}`);

  const derivedTwoXVerdict = finance.base.targetPrice >= finance.required2x
    ? "credible"
    : finance.bull.targetPrice >= finance.required2x
      ? "bull_case_only"
      : "not_credible";
  if (twoXVerdict !== derivedTwoXVerdict) fail(`controlled 2x verdict ${twoXVerdict} does not match derived ${derivedTwoXVerdict}`);
  if (snapshot.headlineMetrics.twoXGatePasses !== (twoXVerdict !== "not_credible")) fail("headline 2x gate does not match controlled verdict");

  const decisionScenarios = requireArray(decision.scenarios, "decision.scenarios", { nonEmpty: true });
  if (decisionScenarios.length !== 3) fail("decision.scenarios must contain exactly three canonical scenarios");
  const decisionIds = new Set();
  for (const [index, scenario] of decisionScenarios.entries()) {
    const scenarioId = requireText(scenario?.scenarioId, `decision.scenarios.${index}.scenarioId`);
    if (!["BEAR", "BASE", "BULL"].includes(scenarioId)) fail(`decision scenario ID ${scenarioId} is not canonical`);
    if (decisionIds.has(scenarioId)) fail(`decision scenario ID ${scenarioId} is duplicated`);
    decisionIds.add(scenarioId);
    const valuationScenario = finance.scenariosById.get(scenarioId.toLowerCase());
    if (!valuationScenario) fail(`decision scenario ${scenarioId} has no valuation scenario`);
    if (!nearlyEqual(requireFinite(scenario.probability, `decision scenario ${scenarioId} probability`), valuationScenario.probability)) {
      fail(`decision scenario ${scenarioId} probability does not match valuation`);
    }
    if (!nearlyEqual(requireFinite(scenario.targetPrice, `decision scenario ${scenarioId} targetPrice`), valuationScenario.targetPrice)) {
      fail(`decision scenario ${scenarioId} target price does not match valuation`);
    }
  }

  const valuationPolicy = snapshot.valuation?.entryPolicy;
  if (!isRecord(valuationPolicy)) fail("full reports require valuation.entryPolicy");
  if (valuationPolicy.methodVersion !== "valuation-entry-v1") fail("valuation.entryPolicy methodVersion must be valuation-entry-v1");
  if (!/^[a-f0-9]{64}$/.test(requireText(valuationPolicy.inputSha256, "valuation.entryPolicy.inputSha256"))) fail("valuation entry input hash is invalid");
  if (!nearlyEqual(requireFinite(valuationPolicy.requiredExpectedReturn, "valuation required expected return"), requiredExpectedReturn)) {
    fail(`valuation required expected return must be ${Math.round(requiredExpectedReturn * 100)}% for this policy lane`);
  }
  if (!nearlyEqual(requireFinite(valuationPolicy.maximumLossProbability, "valuation maximum loss probability"), 0.35)) fail("valuation maximum loss probability must be 35%");
  const valuationScenarios = [...finance.scenariosById.values()];
  const expectedTarget = valuationScenarios.reduce((sum, scenario) => sum + scenario.probability * scenario.targetPrice, 0);
  const expectedReturnCeiling = expectedTarget / (1 + requiredExpectedReturn);
  const sortedTargets = [...valuationScenarios].sort((left, right) => left.targetPrice - right.targetPrice);
  const lossProbabilityCeiling = sortedTargets.reduce((ceiling, scenario) => (
    expectedLossProbabilityAtPrice(valuationScenarios, scenario.targetPrice) <= 0.35 ? scenario.targetPrice : ceiling
  ), sortedTargets[0].targetPrice);
  const valuationEntryCeiling = Math.min(expectedReturnCeiling, finance.base.targetPrice, lossProbabilityCeiling);
  const policyChecks = [
    [valuationPolicy.expectedTarget, expectedTarget, "expected target"],
    [valuationPolicy.baseTarget, finance.base.targetPrice, "base target"],
    [valuationPolicy.expectedReturnCeiling, expectedReturnCeiling, "expected-return ceiling"],
    [valuationPolicy.baseNonLossCeiling, finance.base.targetPrice, "base-non-loss ceiling"],
    [valuationPolicy.lossProbabilityCeiling, lossProbabilityCeiling, "loss-probability ceiling"],
    [valuationPolicy.valuationEntryCeiling, valuationEntryCeiling, "valuation entry ceiling"],
    [valuationPolicy.expectedReturnAtCeiling, expectedTarget / valuationEntryCeiling - 1, "expected return at ceiling"],
    [valuationPolicy.lossProbabilityAtCeiling, expectedLossProbabilityAtPrice(valuationScenarios, valuationEntryCeiling), "loss probability at ceiling"],
  ];
  for (const [actual, expected, label] of policyChecks) {
    if (!nearlyEqual(requireFinite(actual, `valuation ${label}`), expected)) fail(`valuation ${label} does not recalculate`);
  }
  const expectedBindings = [
    ["expected_return", expectedReturnCeiling],
    ["base_non_loss", finance.base.targetPrice],
    ["loss_probability", lossProbabilityCeiling],
  ].filter(([, value]) => nearlyEqual(value, valuationEntryCeiling)).map(([label]) => label).sort();
  const actualBindings = requireArray(valuationPolicy.bindingConstraints, "valuation.entryPolicy.bindingConstraints", { nonEmpty: true });
  if (JSON.stringify([...actualBindings].sort()) !== JSON.stringify(expectedBindings)) fail("valuation entry binding constraints do not recalculate");

  const decisionCeiling = requireFinite(decision.valuationEntryCeiling, "decision.valuationEntryCeiling");
  if (!nearlyEqual(decisionCeiling, valuationEntryCeiling)) fail("decision valuation entry ceiling does not match valuation policy");
  const technicalRange = requirePriceRange(decision.technicalBuyRange, "decision.technicalBuyRange");
  const storedTechnicalRange = requirePriceRange(snapshot.technical?.buyRange, "technical.buyRange");
  if (!rangesEqual(technicalRange, storedTechnicalRange)) fail("decision technical range does not match the technical setup");
  if (snapshot.technical?.posture !== technicalPosture || snapshot.technical?.action !== technicalPosture) fail("decision technical posture does not match the technical setup");

  const expectedActionable = decisionCeiling < technicalRange[0]
    ? null
    : [technicalRange[0], Math.min(technicalRange[1], decisionCeiling)];
  const actionableRange = requirePriceRange(decision.actionableBuyRange, "decision.actionableBuyRange", { nullable: true });
  const buyRange = requirePriceRange(decision.buyRange, "decision.buyRange", { nullable: true });
  if (!rangesEqual(actionableRange, expectedActionable)) fail("decision actionable range does not match the valuation/technical intersection");
  if (!rangesEqual(buyRange, actionableRange)) fail("decision buyRange compatibility alias does not match actionableBuyRange");

  const entryPolicy = decision.entryPolicy;
  if (!isRecord(entryPolicy)) fail("full reports require decision.entryPolicy");
  if (entryPolicy.methodVersion !== "valuation-technical-entry-v1" || entryPolicy.valuationMethodVersion !== "valuation-entry-v1") fail("decision entry policy method versions are invalid");
  if (entryPolicy.valuationInputSha256 !== valuationPolicy.inputSha256) fail("decision entry policy hash does not match valuation policy");
  if (!nearlyEqual(requireFinite(entryPolicy.valuationEntryCeiling, "decision.entryPolicy.valuationEntryCeiling"), decisionCeiling)) fail("decision entry policy valuation ceiling does not match");
  if (!rangesEqual(requirePriceRange(entryPolicy.technicalBuyRange, "decision.entryPolicy.technicalBuyRange"), technicalRange)) fail("decision entry policy technical range does not match");
  if (!rangesEqual(requirePriceRange(entryPolicy.actionableBuyRange, "decision.entryPolicy.actionableBuyRange", { nullable: true }), actionableRange)) fail("decision entry policy actionable range does not match");
  const expectedBinding = expectedActionable === null
    ? "no_overlap"
    : nearlyEqual(decisionCeiling, technicalRange[1])
      ? "valuation_and_technical"
      : decisionCeiling < technicalRange[1]
        ? "valuation"
        : "technical";
  if (entryPolicy.bindingConstraint !== expectedBinding) fail("decision entry binding constraint does not recalculate");

  const distance = decision.distanceToBuy;
  if (!isRecord(distance)) fail("full reports require decision.distanceToBuy");
  if (!nearlyEqual(requireFinite(distance.referencePrice, "decision.distanceToBuy.referencePrice"), finance.currentPrice)) fail("distance-to-buy reference price does not match current price");
  const expectedDollarGap = decisionCeiling - finance.currentPrice;
  if (!nearlyEqual(requireFinite(distance.dollarGap, "decision.distanceToBuy.dollarGap"), expectedDollarGap)) fail("distance-to-buy dollar gap does not recalculate");
  if (!nearlyEqual(requireFinite(distance.percentGap, "decision.distanceToBuy.percentGap"), expectedDollarGap / finance.currentPrice)) fail("distance-to-buy percentage gap does not recalculate");
}

function assertResearchOnlyContract(snapshot) {
  const decision = snapshot.decision;
  if (!isRecord(decision)) fail("decision is required");
  const instrument = snapshot.listedInstrument;
  if (!isRecord(instrument)) fail("research-only reports require listedInstrument");
  const instrumentId = requireText(instrument.instrumentId, "listedInstrument.instrumentId");
  if (instrument.ticker !== snapshot.identity.ticker) fail("listed instrument ticker does not match report identity");
  requireText(instrument.exchange, "listedInstrument.exchange");
  requireText(instrument.instrumentType, "listedInstrument.instrumentType");
  requireText(instrument.tradingCurrency, "listedInstrument.tradingCurrency");
  requireText(instrument.underlyingSecurity, "listedInstrument.underlyingSecurity");
  if (requireText(decision.instrumentId, "decision.instrumentId") !== instrumentId) fail("decision instrument ID does not match listed instrument");
  if (decision.investmentDecisionStatus !== "not_issued") fail("research-only reports require decision.investmentDecisionStatus not_issued");
  if (Object.hasOwn(decision, "recommendation")) fail("research-only reports must not publish decision.recommendation");
  if (Object.hasOwn(decision, "conviction")) fail("research-only reports must not publish decision.conviction");
  requireNull(decision.recommendationClass, "decision.recommendationClass");
  requireEnum(decision.evidenceConfidence, EVIDENCE_CONFIDENCE_VALUES, "decision.evidenceConfidence");
  if (decision.valuationDataQuality !== "blocked") fail("research-only reports require decision.valuationDataQuality blocked");
  const technicalPosture = requireEnum(decision.technicalPosture, TECHNICAL_POSTURES, "decision.technicalPosture");
  requireNull(decision.twoXVerdict, "decision.twoXVerdict");
  const currentPrice = requireFinite(decision.currentPrice, "decision.currentPrice");
  if (currentPrice <= 0) fail("decision.currentPrice must be positive");
  for (const field of ["expectedReturn", "lossProbability", "twoXRequiredPrice", "valuationEntryCeiling"]) {
    requireNull(decision[field], `decision.${field}`);
  }
  const technicalRange = requirePriceRange(decision.technicalBuyRange, "decision.technicalBuyRange");
  const storedTechnicalRange = requirePriceRange(snapshot.technical?.buyRange, "technical.buyRange");
  if (!rangesEqual(technicalRange, storedTechnicalRange)) fail("decision technical range does not match the technical setup");
  requireNull(decision.actionableBuyRange, "decision.actionableBuyRange");
  requireNull(decision.buyRange, "decision.buyRange");
  requireNull(decision.entryPolicy, "decision.entryPolicy");
  requireNull(decision.distanceToBuy, "decision.distanceToBuy");
  if (requireArray(decision.scenarios, "decision.scenarios").length !== 0) fail("research-only decision scenarios must be empty");
  requireText(decision.valuationStatusExplanation, "decision.valuationStatusExplanation");
  requireText(decision.valuationUnlockCondition, "decision.valuationUnlockCondition");
  requireText(decision.thesis, "decision.thesis");
  requireText(decision.primaryDownside, "decision.primaryDownside");
  requireText(decision.falsifier, "decision.falsifier");
  requireText(decision.nextReview, "decision.nextReview");
  if (snapshot.technical?.posture !== technicalPosture || snapshot.technical?.action !== technicalPosture) {
    fail("decision technical posture does not match the technical setup");
  }

  const scenarios = requireArray(snapshot.valuation?.scenarios, "valuation.scenarios");
  if (scenarios.length !== 0) fail("research-only valuation scenarios must be empty");
  if (snapshot.valuation?.scenarioPolicy !== undefined || snapshot.audit?.valuationPolicy !== undefined || isPreprofitV4Snapshot(snapshot) || isPreprofitV5Snapshot(snapshot)) {
    fail("research-only reports must not leak a qualified valuation policy or its hashes");
  }
  if (snapshot.valuation.entryPolicy !== undefined && snapshot.valuation.entryPolicy !== null) {
    fail("research-only reports must not publish valuation.entryPolicy");
  }
  const eligibility = snapshot.valuation?.eligibility;
  if (!isRecord(eligibility)) fail("research-only reports require valuation.eligibility");
  if (eligibility.status !== "policy_ineligible") fail("valuation.eligibility.status must be policy_ineligible");
  requireText(eligibility.blockerClass, "valuation.eligibility.blockerClass");
  if (eligibility.externalBlock !== false) fail("valuation.eligibility.externalBlock must be false");
  const reason = requireText(eligibility.reason, "valuation.eligibility.reason");
  const unlockCondition = requireText(eligibility.unlockCondition, "valuation.eligibility.unlockCondition");
  const attemptedModes = requireArray(eligibility.attemptedModes, "valuation.eligibility.attemptedModes", { nonEmpty: true });
  for (const [index, attempt] of attemptedModes.entries()) {
    if (!isRecord(attempt)) fail(`valuation.eligibility.attemptedModes.${index} must be an object`);
    requireText(attempt.mode, `valuation.eligibility.attemptedModes.${index}.mode`);
    requireText(attempt.result, `valuation.eligibility.attemptedModes.${index}.result`);
    requireText(attempt.reason, `valuation.eligibility.attemptedModes.${index}.reason`);
  }
  const attemptOrder = attemptedModes.map((attempt) => attempt.mode);
  const v1AttemptOrder = [
    "ordinary_reported_trend",
    "ordinary_source_forward",
    "issuer_adjusted_reported_trend",
  ];
  const v2AttemptOrder = [
    ...v1AttemptOrder,
    PREPROFIT_V4_POLICY_ID,
  ];
  if (
    !canonicalEqual(attemptOrder, v1AttemptOrder)
    && !canonicalEqual(attemptOrder, v2AttemptOrder)
  ) {
    fail("valuation.eligibility.attemptedModes must expose the exact installed policy order");
  }
  if (attemptedModes.some((attempt) => attempt.result !== "ineligible")) fail("valuation.eligibility attempts must all be ineligible");
  requireArray(eligibility.sourceIds, "valuation.eligibility.sourceIds", { nonEmpty: true });
  if (decision.valuationStatusExplanation !== reason) fail("decision valuation explanation must match valuation eligibility reason");
  if (decision.valuationUnlockCondition !== unlockCondition) fail("decision valuation unlock condition must match valuation eligibility");

  if (snapshot.audit?.publicationMode !== "research_only") {
    fail("research-only audit publicationMode must be research_only");
  }
  if (!/^[a-f0-9]{64}$/.test(snapshot.audit?.valuationEligibilitySha256 || "")) {
    fail("research-only audit valuationEligibilitySha256 must bind the frozen eligibility artifact");
  }

  for (const field of ["valuationPrice", "baseTarget", "bullTarget", "twoXRequired", "expectedReturn", "probabilityOfLoss", "twoXGatePasses"]) {
    requireNull(snapshot.headlineMetrics?.[field], `headlineMetrics.${field}`);
  }
  if (snapshot.headlineMetrics.valuationPriceAsOf !== "") fail("research-only headlineMetrics.valuationPriceAsOf must be blank");
}

function assertMarketAnchors(snapshot, analysisDate) {
  const valuationDate = datePrefix(snapshot.headlineMetrics?.valuationPriceAsOf, "valuation price as-of date");
  const technicalDate = datePrefix(snapshot.headlineMetrics?.technicalPriceAsOf, "technical price as-of date");
  for (const [label, date] of [["valuation", valuationDate], ["technical", technicalDate]]) {
    if (date > analysisDate) fail(`${label} price is dated after the analysis date`);
    if (businessDaysBetween(date, analysisDate) > 1) fail(`${label} price is more than one trading day stale`);
  }
  const valuationPrice = requireFinite(snapshot.headlineMetrics.valuationPrice, "valuation price");
  const technicalPrice = requireFinite(snapshot.headlineMetrics.technicalPrice, "technical price");
  if (valuationPrice <= 0 || technicalPrice <= 0) fail("market anchor prices must be positive");
  if (Math.abs(valuationPrice - technicalPrice) / valuationPrice > 0.02) {
    fail("valuation and technical prices diverge by more than 2%");
  }
  if (snapshot.technical?.currentPrice !== technicalPrice) fail("technical current price does not match the headline technical price");
  const technicalAsOf = datePrefix(snapshot.technical?.asOfDate, "technical.asOfDate");
  if (technicalAsOf !== technicalDate) fail("technical as-of dates do not match");
}

function assertResearchOnlyMarketAnchor(snapshot, analysisDate) {
  const technicalDate = datePrefix(snapshot.headlineMetrics?.technicalPriceAsOf, "technical price as-of date");
  if (technicalDate > analysisDate) fail("technical price is dated after the analysis date");
  if (businessDaysBetween(technicalDate, analysisDate) > 1) fail("technical price is more than one trading day stale");
  const technicalPrice = requireFinite(snapshot.headlineMetrics.technicalPrice, "technical price");
  if (technicalPrice <= 0) fail("technical price must be positive");
  if (snapshot.technical?.currentPrice !== technicalPrice) fail("technical current price does not match the headline technical price");
  if (!nearlyEqual(snapshot.decision.currentPrice, technicalPrice)) fail("decision current price does not match the technical price");
  const technicalAsOf = datePrefix(snapshot.technical?.asOfDate, "technical.asOfDate");
  if (technicalAsOf !== technicalDate) fail("technical as-of dates do not match");
}

function assertContextShape(snapshot, analysisDate) {
  if (!isRecord(snapshot.contextMemo)) fail("full reports require contextMemo");
  const memo = snapshot.contextMemo;
  if (memo.metadata?.ticker !== snapshot.identity.ticker) fail("context ticker does not match report identity");
  if (memo.metadata?.company !== snapshot.identity.company) fail("context company does not match report identity");
  const contextDate = datePrefix(memo.metadata?.asOfDate, "context as-of date");
  if (contextDate > analysisDate) fail("context memo is dated after the analysis date");
  requireText(memo.framing?.centralQuestion, "context central question");
  requireText(memo.framing?.oneSentenceArc, "context one-sentence arc");
  requireText(memo.framing?.whyNow, "context why-now framing");
  requireArray(memo.eras, "context eras", { nonEmpty: true });
  requireText(memo.businessMachine?.customerPromise, "context customer promise");
  requireText(memo.businessMachine?.valueChainPosition, "context value-chain position");
  requireText(memo.businessMachine?.revenueEngine, "context revenue engine");
  requireText(memo.businessMachine?.costEngine, "context cost engine");
  requireText(memo.businessMachine?.reinvestmentLoop, "context reinvestment loop");
  requireArray(memo.whatHistoryChanges, "whatHistoryChanges", { nonEmpty: true });
  requireArray(memo.whatHistoryDoesNotChange, "whatHistoryDoesNotChange", { nonEmpty: true });
  requireArray(snapshot.contextClaims, "contextClaims", { nonEmpty: true });
  const bridges = requireArray(snapshot.contextBridges, "contextBridges", { nonEmpty: true });
  if (!bridges.some((bridge) => bridge.status === "applied")) fail("at least one validated context bridge must be applied");
}

function assertUniqueIds(rows, key, label) {
  const values = rows.map((row) => row?.[key]);
  if (values.some((value) => typeof value !== "string" || !value.trim())) fail(`${label} contains a blank ${key}`);
  if (new Set(values).size !== values.length) fail(`${label} contains duplicate ${key} values`);
}

function normalizeDecisionBridgeMap(value) {
  if (!isRecord(value)) fail("decision.contextBridgeIds must be an object");
  const output = {};
  for (const [target, ids] of Object.entries(value)) {
    if (!DECISION_BRIDGE_TARGETS.has(target)) fail(`decision bridge target ${target} is invalid`);
    if (!Array.isArray(ids) || ids.some((id) => typeof id !== "string" || !id.trim())) fail(`decision bridge target ${target} must contain text IDs`);
    if (new Set(ids).size !== ids.length) fail(`decision bridge target ${target} contains duplicate IDs`);
    output[target] = [...ids];
  }
  return output;
}

export function deriveDecisionBridgeIds(bridges) {
  const result = {};
  for (const bridge of bridges || []) {
    if (bridge?.status !== "applied" || bridge.destination !== "memo" || !DECISION_BRIDGE_TARGETS.has(bridge.target)) continue;
    (result[bridge.target] ||= []).push(bridge.bridgeId);
  }
  return Object.fromEntries(Object.entries(result).map(([target, ids]) => [target, [...new Set(ids)].sort()]));
}

function assertContextIntegrity(snapshot, sourcesById, analysisDate) {
  const claims = snapshot.contextClaims;
  const bridges = snapshot.contextBridges;
  assertUniqueIds(claims, "claimId", "context claims");
  assertUniqueIds(bridges, "bridgeId", "context bridges");
  const claimsById = new Map(claims.map((claim) => [claim.claimId, claim]));
  for (const claim of claims) {
    requireText(claim.claim, `claim ${claim.claimId} text`);
    const primaryIds = parseSourceReferences(claim.primarySourceIds);
    if (claim.epistemicStatus === "observed" && primaryIds.length === 0) fail(`observed claim ${claim.claimId} requires primary evidence`);
    for (const id of primaryIds) {
      const source = sourcesById.get(id);
      if (!source || !/^https:\/\//i.test(source.url || "")) fail(`primary source ${id} for claim ${claim.claimId} requires a public HTTPS URL`);
    }
    const factualSources = parseSourceReferences(claim.sourceIds).map((id) => sourcesById.get(id)).filter(Boolean);
    if (factualSources.length && factualSources.every((source) => /transcript/i.test(source.type))) {
      fail(`claim ${claim.claimId} cannot rely only on transcript evidence`);
    }
  }

  const scenariosByName = new Map(snapshot.valuation.scenarios.map((scenario) => [scenario.name.toLowerCase(), scenario]));
  const bridgesById = new Map(bridges.map((bridge) => [bridge.bridgeId, bridge]));
  const appliedMemoTargets = new Map();
  for (const bridge of bridges) {
    if (!claimsById.has(bridge.claimId)) fail(`bridge ${bridge.bridgeId} references unknown claim ${bridge.claimId}`);
    if (!BRIDGE_STATUSES.has(bridge.status)) fail(`bridge ${bridge.bridgeId} has invalid status ${bridge.status}`);
    if (FORBIDDEN_TECHNICAL_TARGET.test(bridge.target || "")) fail(`bridge ${bridge.bridgeId} targets forbidden technical field ${bridge.target}`);
    const targets = bridge.destination === "model" ? MODEL_BRIDGE_TARGETS : bridge.destination === "memo" ? DECISION_BRIDGE_TARGETS : null;
    if (!targets || !targets.has(bridge.target)) fail(`bridge ${bridge.bridgeId} has invalid destination/target ${bridge.destination}/${bridge.target}`);
    if (["proposed", "applied"].includes(bridge.status) && parseSourceReferences(claimsById.get(bridge.claimId).primarySourceIds).length === 0) {
      fail(`bridge ${bridge.bridgeId} requires a claim with primary evidence`);
    }
    if (bridge.lastReviewed) {
      const reviewed = datePrefix(bridge.lastReviewed, `bridge ${bridge.bridgeId} lastReviewed`);
      if (reviewed > analysisDate) fail(`bridge ${bridge.bridgeId} was reviewed after the analysis date`);
    } else if (bridge.status === "applied") fail(`applied bridge ${bridge.bridgeId} requires lastReviewed`);

    if (bridge.scenario) {
      const exactScenario = scenariosByName.has(bridge.scenario.toLowerCase());
      const proposalAlias = bridge.status !== "applied" && ["all", "scenario-specific", "scenario specific"].includes(bridge.scenario.toLowerCase());
      if (!exactScenario && !proposalAlias) fail(`bridge ${bridge.bridgeId} references unknown scenario ${bridge.scenario}`);
    }
    if (bridge.status === "applied") {
      requireText(bridge.mechanism, `applied bridge ${bridge.bridgeId} mechanism`);
      requireText(bridge.rationale, `applied bridge ${bridge.bridgeId} rationale`);
      requireText(bridge.counterEvidence, `applied bridge ${bridge.bridgeId} counterevidence`);
      requireText(bridge.falsifier, `applied bridge ${bridge.bridgeId} falsifier`);
      requireText(bridge.doubleCountGroup, `applied bridge ${bridge.bridgeId} doubleCountGroup`);
      if (bridge.destination === "memo") {
        if (appliedMemoTargets.has(bridge.target)) {
          fail(`applied memo target ${bridge.target} is duplicated by ${appliedMemoTargets.get(bridge.target)} and ${bridge.bridgeId}`);
        }
        appliedMemoTargets.set(bridge.target, bridge.bridgeId);
      }
      if (bridge.destination === "model") {
        if (!bridge.scenario || !scenariosByName.has(bridge.scenario.toLowerCase())) fail(`applied model bridge ${bridge.bridgeId} requires an exact scenario`);
        const scenario = scenariosByName.get(bridge.scenario.toLowerCase());
        if (bridge.target !== "scenario_note") {
          if (typeof bridge.baselineValue !== "number" || typeof bridge.proposedValue !== "number") fail(`numeric bridge ${bridge.bridgeId} requires numeric before/after values`);
          if (nearlyEqual(bridge.baselineValue, bridge.proposedValue)) fail(`numeric bridge ${bridge.bridgeId} does not change its proposed value`);
          const field = {
            scenario_probability: "probability",
            revenue_growth: "revenueGrowth",
            ebitda_margin: "ebitdaMargin",
            ev_ebitda_multiple: "multiple",
            diluted_shares: "dilutedShares",
          }[bridge.target];
          if (!nearlyEqual(scenario[field], bridge.proposedValue, 1e-9)) fail(`numeric bridge ${bridge.bridgeId} proposed value does not match scenario ${scenario.name}`);
        }
      }
    }
  }

  for (const scenario of snapshot.valuation.scenarios) {
    for (const bridgeId of scenario.contextBridgeIds || []) {
      const bridge = bridgesById.get(bridgeId);
      if (!bridge) fail(`scenario ${scenario.name} references unknown bridge ${bridgeId}`);
      if (bridge.status !== "applied" || bridge.destination !== "model") fail(`scenario ${scenario.name} may reference only applied model bridges`);
      if (bridge.scenario?.toLowerCase() !== scenario.name.toLowerCase()) fail(`scenario ${scenario.name} references bridge ${bridgeId} assigned elsewhere`);
    }
  }
  const expectedDecisionMap = deriveDecisionBridgeIds(bridges);
  const actualDecisionMap = normalizeDecisionBridgeMap(snapshot.decision.contextBridgeIds);
  if (JSON.stringify(actualDecisionMap, Object.keys(actualDecisionMap).sort()) !== JSON.stringify(expectedDecisionMap, Object.keys(expectedDecisionMap).sort())) {
    fail("decision bridge trace does not exactly match applied memo bridges");
  }
  const destinationFields = snapshot.publication?.mode === "research_only"
    ? {
        thesis: "thesis",
        catalyst: "nextReview",
        risk: "primaryDownside",
        invalidation: "falsifier",
        way_to_be_wrong: "falsifier",
      }
    : {
        thesis: "thesis",
        catalyst: "confirmationTriggers",
        risk: "bearCase",
        invalidation: "invalidationTriggers",
        way_to_be_wrong: "primaryWayToBeWrong",
      };
  for (const target of Object.keys(expectedDecisionMap)) requireText(snapshot.decision[destinationFields[target]], `decision destination for ${target} bridges`);
  for (const bridge of bridges.filter((item) => item.status === "applied" && item.destination === "model")) {
    const scenario = scenariosByName.get(bridge.scenario.toLowerCase());
    if (!(scenario.contextBridgeIds || []).includes(bridge.bridgeId)) fail(`applied model bridge ${bridge.bridgeId} is not linked from its scenario`);
  }
}

function assertBusinessDriversV2(snapshot, analysisDate, model) {
  const evidenceClasses = new Set(["reported", "derived", "assumption", "backsolve", "allocation", "proxy", "scenario"]);
  const lenses = new Set(["demand", "capacity", "product", "deployment_margin", "unit_economics"]);
  const moduleStatuses = new Set(["modeled", "not_applicable", "insufficient_disclosure"]);
  const unitEconomicsDefinitionKeys = new Set(["cohort", "cost_pool", "gross_margin", "horizon", "retention", "numerator", "denominator"]);
  const sourceMap = new Map((snapshot.sources || []).map((source) => [source.id, source]));
  const claimIds = new Set((snapshot.contextClaims || []).map((claim) => claim.claimId));
  const bridgesById = new Map((snapshot.contextBridges || []).map((bridge) => [bridge.bridgeId, bridge]));
  const appliedDecisionBridges = new Set(Object.values(snapshot.decision.contextBridgeIds || {}).flat());
  const ids = (values, label, { nonEmpty = true } = {}) => requireArray(values, label, { nonEmpty }).map((value, index) => requireText(value, `${label}.${index}`));
  const validateSources = (values, label, options) => {
    const resolved = ids(values, label, options);
    for (const sourceId of resolved) if (!sourceMap.has(sourceId)) fail(`${label} references unknown source ${sourceId}`);
    return resolved;
  };
  const uniqueId = (set, value, label) => {
    const id = requireText(value, label);
    if (set.has(id)) fail(`${label} ${id} is duplicated`);
    set.add(id);
    return id;
  };
  const evidence = (value, label) => requireEnum(value, evidenceClasses, label);

  if (!/^[a-f0-9]{64}$/.test(requireText(model.modelSha256, "businessDrivers.modelSha256"))) {
    fail("businessDrivers.modelSha256 must be a lowercase SHA-256");
  }
  const modelAsOfDate = datePrefix(model.modelAsOfDate, "businessDrivers.modelAsOfDate");
  const decisionAsOfDate = datePrefix(model.decisionAsOfDate, "businessDrivers.decisionAsOfDate");
  if (decisionAsOfDate !== analysisDate) fail("businessDrivers decision date must match the Investment Memo analysis date");
  requireText(model.modelStatus, "businessDrivers.modelStatus");
  requireEnum(model.dataQuality, new Set(["complete", "partial", "blocked"]), "businessDrivers.dataQuality");
  requireText(model.headline, "businessDrivers.headline");
  requireText(model.summary, "businessDrivers.summary");
  requireText(model.evidenceBoundary, "businessDrivers.evidenceBoundary");
  if (!isRecord(model.archetype)) fail("businessDrivers.archetype is required");
  requireEnum(model.archetype.primary, BUSINESS_ARCHETYPES, "businessDrivers.archetype.primary");
  const secondaryArchetypes = ids(model.archetype.secondary, "businessDrivers.archetype.secondary", { nonEmpty: false });
  if (new Set(secondaryArchetypes).size !== secondaryArchetypes.length) fail("businessDrivers.archetype.secondary contains duplicates");
  for (const archetype of secondaryArchetypes) requireEnum(archetype, BUSINESS_ARCHETYPES, "businessDrivers.archetype.secondary");
  requireText(model.archetype.rationale, "businessDrivers.archetype.rationale");
  if (!GOOGLE_SHEET_URL.test(snapshot.links?.driverModel || "")) fail("businessDrivers requires a native Google Sheets driver-model URL");
  if (model.googleSheetUrl !== undefined && model.googleSheetUrl !== snapshot.links.driverModel) fail("businessDrivers.googleSheetUrl differs from the published driver-model link");
  const schemaMatch = String(snapshot.schemaVersion || "").match(/^(\d+)\.(\d+)$/);
  if (!schemaMatch || Number(schemaMatch[1]) < 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) < 4)) fail("business-drivers-v2 requires site snapshot schema version 1.4 or newer");
  const requiresV19DriverBinding = Number(schemaMatch[1]) > 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) >= 9);
  const sheetLinkId = String(snapshot.links?.googleSheet || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1];
  const sheetAudit = snapshot.audit?.sheet;
  if (!sheetAudit || !sheetLinkId || sheetAudit.spreadsheetId !== sheetLinkId || String(sheetAudit.url || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1] !== sheetLinkId) {
    fail("business-drivers-v2 requires a verified Sheet audit binding that matches the published Google Sheet link");
  }
  requireText(snapshot.audit.runId, "audit.runId");
  if (!/^[a-f0-9]{64}$/.test(requireText(snapshot.audit.canonicalResearchSha256, "audit.canonicalResearchSha256"))) fail("audit.canonicalResearchSha256 must be a lowercase SHA-256");
  datePrefix(sheetAudit.verifiedAt, "audit.sheet.verifiedAt");
  const driverSheetAudit = snapshot.audit?.driverSheet;
  const driverSheetLinkId = String(snapshot.links?.driverModel || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1];
  const driverSheetAuditId = String(driverSheetAudit?.url || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1];
  if (!isRecord(driverSheetAudit) || !driverSheetLinkId || driverSheetAudit.spreadsheetId !== driverSheetLinkId || driverSheetAuditId !== driverSheetLinkId) fail("business-drivers-v2 requires a verified driver Sheet audit binding that matches the published driver-model link");
  if (driverSheetAudit.modelSha256 !== model.modelSha256) fail("driver Sheet audit model hash differs from businessDrivers.modelSha256");
  if (driverSheetAudit.sourceWorkbookSha256 !== undefined && !/^[a-f0-9]{64}$/.test(driverSheetAudit.sourceWorkbookSha256)) fail("driver Sheet source workbook hash must be a lowercase SHA-256");
  if (requiresV19DriverBinding) {
    const economicModelSha256 = requireSha256(model.economicModelSha256, "businessDrivers.economicModelSha256");
    if (economicModelSha256 !== model.modelSha256) fail("businessDrivers.economicModelSha256 must equal its modelSha256 compatibility alias");
    const deliveryBindingSha256 = requireSha256(model.deliveryBindingSha256, "businessDrivers.deliveryBindingSha256");
    const delivery = model.deliveryBinding;
    const deliveryFields = new Set([
      "economicModelSha256", "spreadsheetId", "googleSheetUrl", "verifiedAt", "readbackSha256",
      ...(delivery?.sourceWorkbookSha256 !== undefined ? ["sourceWorkbookSha256"] : []),
    ]);
    exactKeys(delivery, deliveryFields, "businessDrivers.deliveryBinding");
    if (delivery.economicModelSha256 !== economicModelSha256) fail("businessDrivers.deliveryBinding loses the economic model hash");
    if (delivery.spreadsheetId !== driverSheetLinkId || delivery.googleSheetUrl !== snapshot.links.driverModel) fail("businessDrivers.deliveryBinding differs from the published Driver Sheet identity");
    const deliveryVerifiedAt = requireText(delivery.verifiedAt, "businessDrivers.deliveryBinding.verifiedAt");
    if (!Number.isFinite(Date.parse(deliveryVerifiedAt))) fail("businessDrivers.deliveryBinding.verifiedAt must be a valid timestamp");
    const readbackSha256 = requireSha256(delivery.readbackSha256, "businessDrivers.deliveryBinding.readbackSha256");
    if (delivery.sourceWorkbookSha256 !== undefined) requireSha256(delivery.sourceWorkbookSha256, "businessDrivers.deliveryBinding.sourceWorkbookSha256");
    if (canonicalPolicySha256(delivery) !== deliveryBindingSha256) fail("businessDrivers.deliveryBindingSha256 does not recalculate");

    const driverAuditFields = new Set([
      "spreadsheetId", "url", "verifiedAt", "modelSha256", "economicModelSha256",
      "deliveryBindingSha256", "readbackSha256",
      ...(delivery.sourceWorkbookSha256 !== undefined ? ["sourceWorkbookSha256"] : []),
    ]);
    exactKeys(driverSheetAudit, driverAuditFields, "audit.driverSheet");
    if (driverSheetAudit.verifiedAt !== deliveryVerifiedAt
      || driverSheetAudit.economicModelSha256 !== economicModelSha256
      || driverSheetAudit.deliveryBindingSha256 !== deliveryBindingSha256
      || driverSheetAudit.readbackSha256 !== readbackSha256
      || driverSheetAudit.sourceWorkbookSha256 !== delivery.sourceWorkbookSha256) {
      fail("audit.driverSheet differs from the packet 1.9 economic/delivery binding");
    }
  }
  const driverVerifiedAt = Date.parse(requireText(driverSheetAudit.verifiedAt, "audit.driverSheet.verifiedAt"));
  const snapshotGeneratedAt = Date.parse(requireText(snapshot.audit.generatedAt, "audit.generatedAt"));
  if (!Number.isFinite(driverVerifiedAt) || !Number.isFinite(snapshotGeneratedAt)) fail("driver Sheet verification and snapshot generation require valid timestamps");
  if (snapshotGeneratedAt < driverVerifiedAt) fail("the Sites snapshot cannot be generated before driver Sheet verification");

  const periods = ids(model.forecastPeriods, "businessDrivers.forecastPeriods");
  if (new Set(periods).size !== periods.length) fail("businessDrivers forecast periods must be unique");
  const periodSet = new Set(periods);

  const moduleIds = new Set();
  const observedLenses = new Set();
  const moduleById = new Map();
  for (const [index, operatingModule] of requireArray(model.modules, "businessDrivers.modules", { nonEmpty: true }).entries()) {
    if (!isRecord(operatingModule)) fail(`businessDrivers.modules.${index} must be an object`);
    const moduleId = uniqueId(moduleIds, operatingModule.moduleId, "businessDrivers module");
    const lens = requireEnum(operatingModule.lens, lenses, `businessDrivers module ${moduleId} lens`);
    if (observedLenses.has(lens)) fail(`businessDrivers lens ${lens} must have exactly one disposition`);
    observedLenses.add(lens);
    const status = requireEnum(operatingModule.status, moduleStatuses, `businessDrivers module ${moduleId} status`);
    requireText(operatingModule.label, `businessDrivers module ${moduleId} label`);
    requireText(operatingModule.rationale, `businessDrivers module ${moduleId} rationale`);
    const driverIds = ids(operatingModule.driverIds, `businessDrivers module ${moduleId} driverIds`, { nonEmpty: status === "modeled" });
    const kpiIds = ids(operatingModule.kpiIds, `businessDrivers module ${moduleId} kpiIds`, { nonEmpty: status === "modeled" });
    const sourceIds = validateSources(operatingModule.sourceIds, `businessDrivers module ${moduleId} sourceIds`, { nonEmpty: true });
    if (status !== "modeled" && (driverIds.length || kpiIds.length)) fail(`businessDrivers module ${moduleId} cannot carry modeled IDs when status is ${status}`);
    moduleById.set(moduleId, { ...operatingModule, status, lens, driverIds, kpiIds, sourceIds });
  }
  if ([...lenses].some((lens) => !observedLenses.has(lens))) fail("businessDrivers requires a disposition for all five operating lenses");

  const driverIds = new Set();
  const driversById = new Map();
  for (const [index, driver] of requireArray(model.drivers, "businessDrivers.drivers", { nonEmpty: true }).entries()) {
    if (!isRecord(driver)) fail(`businessDrivers.drivers.${index} must be an object`);
    const driverId = uniqueId(driverIds, driver.driverId, "business driver");
    const operatingModule = moduleById.get(requireText(driver.moduleId, `business driver ${driverId} moduleId`));
    if (!operatingModule || operatingModule.status !== "modeled" || !operatingModule.driverIds.includes(driverId)) fail(`business driver ${driverId} is not declared by a modeled module`);
    requireText(driver.label, `business driver ${driverId} label`);
    requireText(driver.mechanism, `business driver ${driverId} mechanism`);
    evidence(driver.evidenceClass, `business driver ${driverId} evidenceClass`);
    requireText(driver.baseAssumption, `business driver ${driverId} baseAssumption`);
    requireText(driver.sensitivity, `business driver ${driverId} sensitivity`);
    requireText(driver.investmentImplication, `business driver ${driverId} investmentImplication`);
    validateSources(driver.sourceIds, `business driver ${driverId} sourceIds`);
    for (const claimId of ids(driver.contextClaimIds, `business driver ${driverId} contextClaimIds`)) {
      if (!claimIds.has(claimId)) fail(`business driver ${driverId} references unknown Context claim ${claimId}`);
    }
    for (const bridgeId of ids(driver.decisionBridgeIds, `business driver ${driverId} decisionBridgeIds`)) {
      const bridge = bridgesById.get(bridgeId);
      if (!bridge || bridge.status !== "applied" || bridge.destination !== "memo" || !appliedDecisionBridges.has(bridgeId)) {
        fail(`business driver ${driverId} may link only to applied Investment Memo bridges`);
      }
    }
    driversById.set(driverId, driver);
  }
  for (const operatingModule of moduleById.values()) {
    for (const driverId of operatingModule.driverIds) if (!driverIds.has(driverId)) fail(`businessDrivers module ${operatingModule.moduleId} references unknown driver ${driverId}`);
  }

  const kpiIds = new Set();
  const kpisById = new Map();
  for (const [index, metric] of requireArray(model.kpis, "businessDrivers.kpis", { nonEmpty: true }).entries()) {
    if (!isRecord(metric)) fail(`businessDrivers.kpis.${index} must be an object`);
    const metricId = uniqueId(kpiIds, metric.metricId, "businessDrivers KPI");
    const operatingModule = moduleById.get(requireText(metric.moduleId, `businessDrivers KPI ${metricId} moduleId`));
    if (!operatingModule || operatingModule.status !== "modeled" || !operatingModule.kpiIds.includes(metricId)) fail(`businessDrivers KPI ${metricId} is not declared by a modeled module`);
    requireText(metric.label, `businessDrivers KPI ${metricId} label`);
    requireText(metric.period, `businessDrivers KPI ${metricId} period`);
    requireFinite(metric.value, `businessDrivers KPI ${metricId} value`);
    requireText(metric.unit, `businessDrivers KPI ${metricId} unit`);
    evidence(metric.evidenceClass, `businessDrivers KPI ${metricId} evidenceClass`);
    requireText(metric.formula, `businessDrivers KPI ${metricId} formula`);
    requireText(metric.interpretation, `businessDrivers KPI ${metricId} interpretation`);
    validateSources(metric.sourceIds, `businessDrivers KPI ${metricId} sourceIds`);
    if (/(^|[_ -])(cac|ltv|payback)([_ -]|$)/i.test(`${metricId} ${metric.label}`)) {
      const definition = requireText(metric.definition, `businessDrivers KPI ${metricId} definition`);
      const definitionFields = new Map(definition.split(";").map((field) => field.trim()).filter(Boolean).map((field) => {
        const separator = field.indexOf("=");
        if (separator <= 0 || separator === field.length - 1) fail(`businessDrivers KPI ${metricId} definition must use semicolon-separated key=value fields`);
        return [field.slice(0, separator).trim().toLowerCase(), field.slice(separator + 1).trim()];
      }));
      for (const key of unitEconomicsDefinitionKeys) if (!definitionFields.get(key)) fail(`businessDrivers KPI ${metricId} definition is missing ${key}`);
      const comparability = requireText(metric.benchmarkComparability, `businessDrivers KPI ${metricId} benchmarkComparability`);
      if (!/^(comparable|directional_only|not_comparable):/i.test(comparability)) fail(`businessDrivers KPI ${metricId} benchmarkComparability must declare comparable:, directional_only:, or not_comparable:`);
    }
    kpisById.set(metricId, metric);
  }
  for (const operatingModule of moduleById.values()) {
    for (const metricId of operatingModule.kpiIds) if (!kpiIds.has(metricId)) fail(`businessDrivers module ${operatingModule.moduleId} references unknown KPI ${metricId}`);
  }

  const seriesIds = new Set();
  const seriesById = new Map();
  const decisionRoleIds = new Map();
  for (const [index, series] of requireArray(model.forecastSeries, "businessDrivers.forecastSeries", { nonEmpty: true }).entries()) {
    if (!isRecord(series)) fail(`businessDrivers.forecastSeries.${index} must be an object`);
    const metricId = uniqueId(seriesIds, series.metricId, "businessDrivers forecast series");
    requireText(series.label, `businessDrivers forecast series ${metricId} label`);
    requireText(series.unit, `businessDrivers forecast series ${metricId} unit`);
    evidence(series.evidenceClass, `businessDrivers forecast series ${metricId} evidenceClass`);
    validateSources(series.sourceIds, `businessDrivers forecast series ${metricId} sourceIds`);
    const role = requireEnum(series.aggregationRole, new Set(["primary", "component", "allocation", "transfer"]), `businessDrivers forecast series ${metricId} aggregationRole`);
    if (series.decisionRole !== undefined) {
      const decisionRole = requireEnum(series.decisionRole, new Set(["top_line", "profitability"]), `businessDrivers forecast series ${metricId} decisionRole`);
      if (decisionRoleIds.has(decisionRole)) fail(`businessDrivers decisionRole ${decisionRole} is assigned to more than one forecast series`);
      decisionRoleIds.set(decisionRole, metricId);
      if (decisionRole === "top_line" && role !== "primary") fail(`businessDrivers top_line decision series ${metricId} must be a primary forecast series`);
    }
    const values = requireArray(series.values, `businessDrivers forecast series ${metricId} values`);
    if (values.length !== periods.length) fail(`businessDrivers forecast series ${metricId} must have one value per forecast period`);
    values.forEach((value, valueIndex) => requireFinite(value, `businessDrivers forecast series ${metricId} value ${valueIndex}`));
    if (/(migrat|runoff|channel|transfer)/i.test(`${metricId} ${series.label}`) && role !== "transfer") fail(`businessDrivers migration/channel series ${metricId} must use aggregationRole transfer`);
    if (["component", "allocation", "transfer"].includes(role)) requireText(series.reconciliationGroupId, `businessDrivers forecast series ${metricId} reconciliationGroupId`);
    if (role === "primary" && series.reconciliationGroupId !== undefined) fail(`businessDrivers primary forecast series ${metricId} cannot declare a reconciliation group`);
    seriesById.set(metricId, series);
  }

  const reconciliationIds = new Set();
  const reconciledSeriesIds = new Set();
  const primarySumParentIds = new Set();
  for (const [index, group] of requireArray(model.reconciliations, "businessDrivers.reconciliations", { nonEmpty: true }).entries()) {
    if (!isRecord(group)) fail(`businessDrivers.reconciliations.${index} must be an object`);
    const groupId = uniqueId(reconciliationIds, group.groupId, "businessDrivers reconciliation");
    const relationship = requireEnum(group.relationship, new Set(["sum_to_parent", "non_additive_allocation", "transfer"]), `businessDrivers reconciliation ${groupId} relationship`);
    const tolerance = requireFinite(group.tolerance, `businessDrivers reconciliation ${groupId} tolerance`);
    if (tolerance < 0) fail(`businessDrivers reconciliation ${groupId} tolerance cannot be negative`);
    if (relationship === "transfer") {
      if (group.parentMetricId !== undefined || group.componentMetricIds !== undefined) fail(`businessDrivers transfer reconciliation ${groupId} cannot use parent/component fields`);
      if (group.netZero !== true) fail(`businessDrivers transfer reconciliation ${groupId} must declare netZero true`);
      const transferMetricId = requireText(group.transferMetricId, `businessDrivers transfer reconciliation ${groupId} transferMetricId`);
      const sourceMetricId = requireText(group.sourceMetricId, `businessDrivers transfer reconciliation ${groupId} sourceMetricId`);
      const destinationMetricId = requireText(group.destinationMetricId, `businessDrivers transfer reconciliation ${groupId} destinationMetricId`);
      if (new Set([transferMetricId, sourceMetricId, destinationMetricId]).size !== 3) fail(`businessDrivers transfer reconciliation ${groupId} requires three distinct metrics`);
      const transferSeries = seriesById.get(transferMetricId);
      const sourceSeries = seriesById.get(sourceMetricId);
      const destinationSeries = seriesById.get(destinationMetricId);
      if (!transferSeries || !sourceSeries || !destinationSeries) fail(`businessDrivers transfer reconciliation ${groupId} references an unknown metric`);
      if (transferSeries.aggregationRole !== "transfer" || transferSeries.reconciliationGroupId !== groupId) fail(`businessDrivers transfer reconciliation ${groupId} is not declared by transfer metric ${transferMetricId}`);
      if (sourceSeries.unit !== transferSeries.unit || destinationSeries.unit !== transferSeries.unit) fail(`businessDrivers transfer reconciliation ${groupId} requires matching units`);
      periods.forEach((period, periodIndex) => {
        const transferValue = transferSeries.values[periodIndex];
        if (transferValue < -tolerance) fail(`businessDrivers transfer reconciliation ${groupId} is negative in ${period}`);
        if (transferValue > Math.abs(sourceSeries.values[periodIndex]) + tolerance) fail(`businessDrivers transfer reconciliation ${groupId} exceeds its source series in ${period}`);
        if (transferValue > Math.abs(destinationSeries.values[periodIndex]) + tolerance) fail(`businessDrivers transfer reconciliation ${groupId} exceeds its destination series in ${period}`);
      });
      reconciledSeriesIds.add(transferMetricId);
      continue;
    }
    if (group.transferMetricId !== undefined || group.sourceMetricId !== undefined || group.destinationMetricId !== undefined || group.netZero !== undefined) fail(`businessDrivers ${relationship} reconciliation ${groupId} cannot use transfer fields`);
    const parent = seriesById.get(requireText(group.parentMetricId, `businessDrivers reconciliation ${groupId} parentMetricId`));
    if (!parent) fail(`businessDrivers reconciliation ${groupId} references unknown parent metric ${group.parentMetricId}`);
    else if (relationship === "sum_to_parent" && parent.aggregationRole !== "primary") fail(`businessDrivers sum reconciliation ${groupId} parent must be a primary forecast series`);
    else if (relationship === "non_additive_allocation" && !["primary", "component"].includes(parent.aggregationRole)) fail(`businessDrivers non-additive reconciliation ${groupId} parent must be a primary or component forecast series`);
    const componentMetricIds = ids(group.componentMetricIds, `businessDrivers reconciliation ${groupId} componentMetricIds`);
    if (new Set(componentMetricIds).size !== componentMetricIds.length) fail(`businessDrivers reconciliation ${groupId} contains duplicate component metrics`);
    const components = componentMetricIds.map((metricId) => {
      const series = seriesById.get(metricId);
      if (!series) fail(`businessDrivers reconciliation ${groupId} references unknown component metric ${metricId}`);
      if (series.reconciliationGroupId !== groupId) fail(`businessDrivers reconciliation ${groupId} is not declared by component ${metricId}`);
      if (relationship === "sum_to_parent" && series.aggregationRole !== "component") fail(`businessDrivers sum reconciliation ${groupId} requires component series`);
      if (relationship === "non_additive_allocation" && series.aggregationRole !== "allocation") fail(`businessDrivers non-additive reconciliation ${groupId} requires allocation series`);
      reconciledSeriesIds.add(metricId);
      return series;
    });
    periods.forEach((period, periodIndex) => {
      const componentTotal = components.reduce((sum, series) => sum + series.values[periodIndex], 0);
      if (!nearlyEqual(parent.values[periodIndex], componentTotal, tolerance)) fail(`businessDrivers reconciliation ${groupId} does not tie in ${period}`);
    });
    if (relationship === "sum_to_parent") primarySumParentIds.add(parent.metricId);
  }
  if (!primarySumParentIds.size) fail("businessDrivers requires a sum_to_parent reconciliation for a primary forecast series");
  for (const series of seriesById.values()) {
    if (series.reconciliationGroupId && !reconciliationIds.has(series.reconciliationGroupId)) fail(`businessDrivers forecast series ${series.metricId} references unknown reconciliation group ${series.reconciliationGroupId}`);
    if (series.reconciliationGroupId && !reconciledSeriesIds.has(series.metricId)) fail(`businessDrivers forecast series ${series.metricId} is not listed in reconciliation group ${series.reconciliationGroupId}`);
  }

  const scenarios = requireArray(model.scenarios, "businessDrivers.scenarios", { nonEmpty: true });
  const scenarioIds = scenarios.map((scenario) => requireEnum(scenario.id, SCENARIO_IDS, "businessDrivers scenario id")).sort();
  if (JSON.stringify(scenarioIds) !== JSON.stringify(["base", "bear", "bull"])) fail("businessDrivers requires exactly bear, base, and bull scenarios");
  const probabilities = scenarios.map((scenario) => scenario.probability).filter((value) => value !== undefined);
  if (probabilities.length && (probabilities.length !== 3 || !nearlyEqual(probabilities.reduce((sum, value) => sum + requireFinite(value, "businessDrivers scenario probability"), 0), 1, 1e-9))) {
    fail("businessDrivers scenario probabilities must all be supplied and sum to one");
  }
  for (const scenario of scenarios) {
    requireText(scenario.interpretation, `businessDrivers ${scenario.id} interpretation`);
    for (const output of requireArray(scenario.outputs, `businessDrivers ${scenario.id} outputs`, { nonEmpty: true })) {
      const sourceSeries = seriesById.get(requireText(output.metricId, `businessDrivers ${scenario.id} output metricId`));
      if (!sourceSeries) fail(`businessDrivers ${scenario.id} output references unknown forecast metric ${output.metricId}`);
      if (!periodSet.has(requireText(output.period, `businessDrivers ${scenario.id} output period`))) fail(`businessDrivers ${scenario.id} output uses unknown period ${output.period}`);
      const value = requireFinite(output.value, `businessDrivers ${scenario.id} output ${output.metricId} value`);
      if (scenario.id === "base" && !nearlyEqual(value, sourceSeries.values[periods.indexOf(output.period)], 1e-9)) fail(`businessDrivers base scenario output ${output.metricId} does not match the published base forecast`);
    }
  }

  const monitoredDriverIds = new Set();
  const monitoringIds = new Set();
  for (const [index, item] of requireArray(model.monitoring, "businessDrivers.monitoring", { nonEmpty: true }).entries()) {
    const itemId = uniqueId(monitoringIds, item.itemId, `businessDrivers monitoring ${index}`);
    requireText(item.observable, `businessDrivers monitoring ${itemId} observable`);
    requireText(item.threshold, `businessDrivers monitoring ${itemId} threshold`);
    requireText(item.investmentImpact, `businessDrivers monitoring ${itemId} investmentImpact`);
    for (const driverId of ids(item.driverIds, `businessDrivers monitoring ${itemId} driverIds`)) {
      if (!driverIds.has(driverId)) fail(`businessDrivers monitoring ${itemId} references unknown driver ${driverId}`);
      monitoredDriverIds.add(driverId);
    }
    validateSources(item.sourceIds, `businessDrivers monitoring ${itemId} sourceIds`);
  }
  const sensitivityIds = new Set();
  for (const [index, sensitivity] of requireArray(model.sensitivities, "businessDrivers.sensitivities", { nonEmpty: true }).entries()) {
    const sensitivityId = uniqueId(sensitivityIds, sensitivity.sensitivityId, `businessDrivers sensitivity ${index}`);
    requireText(sensitivity.label, `businessDrivers sensitivity ${sensitivityId} label`);
    requireText(sensitivity.change, `businessDrivers sensitivity ${sensitivityId} change`);
    requireText(sensitivity.impact, `businessDrivers sensitivity ${sensitivityId} impact`);
    for (const driverId of ids(sensitivity.driverIds, `businessDrivers sensitivity ${sensitivityId} driverIds`)) if (!driverIds.has(driverId)) fail(`businessDrivers sensitivity ${sensitivityId} references unknown driver ${driverId}`);
    validateSources(sensitivity.sourceIds, `businessDrivers sensitivity ${sensitivityId} sourceIds`);
  }

  const takeawayDriverIds = new Set();
  const handoffBridgeIds = new Set();
  const takeawayIds = new Set();
  for (const [index, takeaway] of requireArray(model.integratedTakeaways, "businessDrivers.integratedTakeaways", { nonEmpty: true }).entries()) {
    const takeawayId = uniqueId(takeawayIds, takeaway.takeawayId, `businessDrivers takeaway ${index}`);
    requireText(takeaway.headline, `businessDrivers takeaway ${takeawayId} headline`);
    requireText(takeaway.finding, `businessDrivers takeaway ${takeawayId} finding`);
    requireText(takeaway.investmentImplication, `businessDrivers takeaway ${takeawayId} investmentImplication`);
    evidence(takeaway.evidenceClass, `businessDrivers takeaway ${takeawayId} evidenceClass`);
    for (const driverId of ids(takeaway.driverIds, `businessDrivers takeaway ${takeawayId} driverIds`)) {
      if (!driverIds.has(driverId)) fail(`businessDrivers takeaway ${takeawayId} references unknown driver ${driverId}`);
      takeawayDriverIds.add(driverId);
    }
    for (const claimId of ids(takeaway.contextClaimIds, `businessDrivers takeaway ${takeawayId} contextClaimIds`)) if (!claimIds.has(claimId)) fail(`businessDrivers takeaway ${takeawayId} references unknown Context claim ${claimId}`);
    for (const bridgeId of ids(takeaway.decisionBridgeIds, `businessDrivers takeaway ${takeawayId} decisionBridgeIds`)) {
      if (!appliedDecisionBridges.has(bridgeId)) fail(`businessDrivers takeaway ${takeawayId} references an unapplied Investment Memo bridge ${bridgeId}`);
      handoffBridgeIds.add(bridgeId);
    }
    validateSources(takeaway.sourceIds, `businessDrivers takeaway ${takeawayId} sourceIds`);
  }
  for (const driverId of driverIds) {
    if (!monitoredDriverIds.has(driverId)) fail(`business driver ${driverId} is missing from monitoring`);
    if (!takeawayDriverIds.has(driverId)) fail(`business driver ${driverId} is missing from integrated takeaways`);
  }

  if (!isRecord(model.decisionIntegration)) fail("businessDrivers.decisionIntegration is required");
  const integrationStatus = requireEnum(model.decisionIntegration.status, new Set(["supplemental_not_incorporated", "reconciled_input"]), "businessDrivers.decisionIntegration.status");
  requireText(model.decisionIntegration.explanation, "businessDrivers.decisionIntegration.explanation");
  requireText(model.decisionIntegration.nextAction, "businessDrivers.decisionIntegration.nextAction");
  ids(model.decisionIntegration.informs, "businessDrivers.decisionIntegration.informs");
  const doesNotChange = new Set(ids(model.decisionIntegration.doesNotChange, "businessDrivers.decisionIntegration.doesNotChange").map((value) => value.toLowerCase().replaceAll(" ", "_")));
  const bindings = requireArray(model.decisionIntegration.inputBindings, "businessDrivers.decisionIntegration.inputBindings");
  if (integrationStatus === "supplemental_not_incorporated") {
    if (bindings.length) fail("a supplemental business-driver model cannot carry valuation input bindings");
    for (const controlled of ["valuation", "recommendation", "technical_setup"]) if (!doesNotChange.has(controlled)) fail(`a supplemental business-driver model must state that it does not change ${controlled}`);
  } else {
    if (modelAsOfDate > analysisDate) fail("an incorporated business-driver model cannot post-date the Investment Memo");
    const roles = new Set();
    const boundMetricIds = new Set();
    for (const binding of bindings) {
      const role = requireEnum(binding.role, new Set(["top_line", "profitability"]), "businessDrivers input binding role");
      if (roles.has(role)) fail(`businessDrivers input binding role ${role} is duplicated`);
      roles.add(role);
      const series = seriesById.get(requireText(binding.driverMetricId, "businessDrivers input binding driverMetricId"));
      if (!series) fail(`businessDrivers input binding references unknown forecast metric ${binding.driverMetricId}`);
      if (boundMetricIds.has(series.metricId)) fail(`businessDrivers input binding metric ${series.metricId} is duplicated`);
      boundMetricIds.add(series.metricId);
      if (series.decisionRole !== role) fail(`businessDrivers input binding role ${role} does not match forecast series ${series.metricId}`);
      if (role === "top_line" && series.aggregationRole !== "primary") fail("businessDrivers top-line input binding must use a primary forecast series");
      const period = requireText(binding.driverPeriod, "businessDrivers input binding driverPeriod");
      const periodIndex = periods.indexOf(period);
      if (periodIndex < 0) fail(`businessDrivers input binding uses unknown period ${period}`);
      const driverValue = requireFinite(binding.driverValue, "businessDrivers input binding driverValue");
      const valuationValue = requireFinite(binding.valuationValue, "businessDrivers input binding valuationValue");
      if (!nearlyEqual(driverValue, series.values[periodIndex], 1e-9) || !nearlyEqual(driverValue, valuationValue, 1e-9)) fail("businessDrivers input binding values do not reconcile exactly");
      const valuationPath = requireText(binding.valuationPath, "businessDrivers input binding valuationPath");
      if (!valuationPath.startsWith("/valuationModel/")) fail("businessDrivers input binding valuationPath must begin /valuationModel/");
      const unit = requireText(binding.unit, "businessDrivers input binding unit");
      if (unit !== series.unit) fail(`businessDrivers input binding unit does not match forecast series ${series.metricId}`);
    }
    if (!roles.has("top_line") || !roles.has("profitability")) fail("a reconciled business-driver model requires top-line and profitability bindings");
  }

  if (!isRecord(model.holdout)) fail("businessDrivers.holdout is required");
  const disposition = requireEnum(model.holdout.disposition, new Set(["archived_ex_ante", "reconstructed_point_in_time", "prospective_pending", "not_applicable"]), "businessDrivers.holdout.disposition");
  requireText(model.holdout.vintageId, "businessDrivers.holdout.vintageId");
  const validationClaim = requireText(model.holdout.validationClaim, "businessDrivers.holdout.validationClaim");
  const holdoutRows = requireArray(model.holdout.rows, "businessDrivers.holdout.rows");
  const declaredForecastIds = new Set(validateSources(model.holdout.forecastSourceIds, "businessDrivers.holdout.forecastSourceIds", { nonEmpty: !["prospective_pending", "not_applicable"].includes(disposition) }));
  const declaredActualIds = new Set(validateSources(model.holdout.actualSourceIds, "businessDrivers.holdout.actualSourceIds", { nonEmpty: !["prospective_pending", "not_applicable"].includes(disposition) }));
  for (const sourceId of declaredForecastIds) if (declaredActualIds.has(sourceId)) fail("businessDrivers holdout forecast and actual source sets must be disjoint");
  if (["prospective_pending", "not_applicable"].includes(disposition)) {
    if (holdoutRows.length || declaredActualIds.size || model.holdout.metrics != null) fail(`businessDrivers ${disposition} holdout cannot publish actual results`);
    if (disposition === "prospective_pending") {
      const cutoffDate = datePrefix(model.holdout.cutoffDate, "businessDrivers.holdout.cutoffDate");
      if (cutoffDate > decisionAsOfDate) fail("a prospective holdout cutoff cannot follow the decision date");
      const frozenAt = datePrefix(model.holdout.frozenAt, "businessDrivers.holdout.frozenAt");
      if (frozenAt > cutoffDate) fail("a prospective holdout must be frozen on or before its cutoff date");
      if (typeof model.holdout.forecastArtifactSha256 !== "string" || !/^[a-f0-9]{64}$/.test(model.holdout.forecastArtifactSha256)) fail("a prospective holdout requires a frozen forecast artifact hash");
      for (const sourceId of declaredForecastIds) if (datePrefix(sourceMap.get(sourceId).date, `businessDrivers holdout forecast source ${sourceId} date`) > cutoffDate) fail(`businessDrivers holdout forecast source ${sourceId} is after the cutoff date`);
      if (/\bvalidated\b/i.test(validationClaim)) fail("a prospective holdout cannot claim the model is validated");
    }
  } else {
    const cutoffDate = datePrefix(model.holdout.cutoffDate, "businessDrivers.holdout.cutoffDate");
    for (const sourceId of declaredForecastIds) if (datePrefix(sourceMap.get(sourceId).date, `businessDrivers holdout forecast source ${sourceId} date`) > cutoffDate) fail(`businessDrivers holdout forecast source ${sourceId} is after the cutoff date`);
    for (const sourceId of declaredActualIds) if (datePrefix(sourceMap.get(sourceId).date, `businessDrivers holdout actual source ${sourceId} date`) <= cutoffDate) fail(`businessDrivers holdout actual source ${sourceId} must post-date the cutoff date`);
    if (disposition === "archived_ex_ante") {
      const frozenAt = datePrefix(model.holdout.frozenAt, "businessDrivers.holdout.frozenAt");
      if (frozenAt > cutoffDate) fail("an archived ex-ante holdout must be frozen on or before its cutoff date");
      if (!/^[a-f0-9]{64}$/.test(requireText(model.holdout.forecastArtifactSha256, "businessDrivers.holdout.forecastArtifactSha256"))) fail("an archived ex-ante holdout requires a frozen forecast artifact hash");
    }
    if (disposition === "reconstructed_point_in_time" && /\bvalidated\b/i.test(validationClaim)) fail("one reconstructed holdout cannot claim the model is validated");
    if (!isRecord(model.holdout.metrics)) fail("businessDrivers completed holdout metrics are required");
    let totalForecast = 0;
    let totalActual = 0;
    let absoluteError = 0;
    const holdoutMetricIds = new Set();
    for (const [index, row] of holdoutRows.entries()) {
      const metricId = uniqueId(holdoutMetricIds, row.metricId, `businessDrivers holdout row ${index}`);
      const forecast = requireFinite(row.forecast, `businessDrivers holdout ${metricId} forecast`);
      const actual = requireFinite(row.actual, `businessDrivers holdout ${metricId} actual`);
      const error = requireFinite(row.error, `businessDrivers holdout ${metricId} error`);
      const errorPct = requireFinite(row.errorPct, `businessDrivers holdout ${metricId} errorPct`);
      if (actual === 0 || !nearlyEqual(error, forecast - actual, 1e-9) || !nearlyEqual(errorPct, error / actual, 1e-9)) fail(`businessDrivers holdout row ${metricId} error does not recalculate`);
      for (const sourceId of ids(row.forecastSourceIds, `businessDrivers holdout ${metricId} forecastSourceIds`)) if (!declaredForecastIds.has(sourceId)) fail(`businessDrivers holdout row ${metricId} forecast source ${sourceId} is not in the frozen forecast set`);
      for (const sourceId of ids(row.actualSourceIds, `businessDrivers holdout ${metricId} actualSourceIds`)) if (!declaredActualIds.has(sourceId)) fail(`businessDrivers holdout row ${metricId} actual source ${sourceId} is not in the actual set`);
      totalForecast += forecast;
      totalActual += actual;
      absoluteError += Math.abs(error);
    }
    const totalErrorPct = (totalForecast - totalActual) / totalActual;
    const componentWape = absoluteError / totalActual;
    if (!nearlyEqual(model.holdout.metrics.totalForecast, totalForecast, 1e-9) || !nearlyEqual(model.holdout.metrics.totalActual, totalActual, 1e-9) || !nearlyEqual(model.holdout.metrics.totalErrorPct, totalErrorPct, 1e-9) || !nearlyEqual(model.holdout.metrics.componentWape, componentWape, 1e-9) || !nearlyEqual(model.holdout.metrics.offsettingErrorGap, componentWape - Math.abs(totalErrorPct), 1e-9)) fail("businessDrivers holdout metrics do not recalculate");
  }
  ids(model.holdout.caveats, "businessDrivers.holdout.caveats");

  if (!isRecord(model.investmentHandoff)) fail("businessDrivers.investmentHandoff is required");
  for (const [index, metric] of requireArray(model.investmentHandoff.headlineMetrics, "businessDrivers.investmentHandoff.headlineMetrics", { nonEmpty: true }).entries()) {
    const metricId = requireText(metric.metricId, `businessDrivers investment headline metric ${index} metricId`);
    const sourceSeries = seriesById.get(metricId);
    const sourceKpi = kpisById.get(metricId);
    if (!sourceSeries && !sourceKpi) fail(`businessDrivers investment headline metric ${metricId} does not resolve`);
    requireText(metric.label, `businessDrivers investment headline metric ${metricId} label`);
    const value = requireFinite(metric.value, `businessDrivers investment headline metric ${metricId} value`);
    const unit = requireText(metric.unit, `businessDrivers investment headline metric ${metricId} unit`);
    const period = requireText(metric.period, `businessDrivers investment headline metric ${metricId} period`);
    requireText(metric.interpretation, `businessDrivers investment headline metric ${metricId} interpretation`);
    if (sourceSeries) {
      const periodIndex = periods.indexOf(period);
      if (periodIndex < 0 || sourceSeries.unit !== unit || !nearlyEqual(sourceSeries.values[periodIndex], value, 1e-9)) fail(`businessDrivers investment headline metric ${metricId} does not match its forecast series`);
    } else if (sourceKpi.period !== period || sourceKpi.unit !== unit || !nearlyEqual(sourceKpi.value, value, 1e-9)) {
      fail(`businessDrivers investment headline metric ${metricId} does not match its KPI`);
    }
  }
  const boundary = model.investmentHandoff.boundary;
  if (!isRecord(boundary)) fail("businessDrivers.investmentHandoff.boundary is required");
  requireText(boundary.headline, "businessDrivers investment boundary headline");
  requireText(boundary.detail, "businessDrivers investment boundary detail");
  requireText(boundary.investmentImplication, "businessDrivers investment boundary investmentImplication");
  validateSources(boundary.sourceIds, "businessDrivers investment boundary sourceIds");
  for (const driverId of ids(boundary.driverIds, "businessDrivers investment boundary driverIds")) if (!driverIds.has(driverId)) fail(`businessDrivers investment boundary references unknown driver ${driverId}`);
  for (const claimId of ids(boundary.contextClaimIds, "businessDrivers investment boundary contextClaimIds")) if (!claimIds.has(claimId)) fail(`businessDrivers investment boundary references unknown Context claim ${claimId}`);
  for (const bridgeId of ids(boundary.decisionBridgeIds, "businessDrivers investment boundary decisionBridgeIds")) {
    if (!appliedDecisionBridges.has(bridgeId)) fail(`businessDrivers investment boundary references unapplied Investment Memo bridge ${bridgeId}`);
    handoffBridgeIds.add(bridgeId);
  }
  for (const bridgeId of appliedDecisionBridges) if (!handoffBridgeIds.has(bridgeId)) fail(`businessDrivers investment handoff does not cover applied Investment Memo bridge ${bridgeId}`);

  for (const [index, check] of requireArray(model.checks, "businessDrivers.checks", { nonEmpty: true }).entries()) {
    requireText(check.check, `businessDrivers check ${index} name`);
    if (requireText(check.status, `businessDrivers check ${index} status`) !== "OK") fail(`businessDrivers check ${check.check} is not OK`);
    requireText(check.detail, `businessDrivers check ${index} detail`);
  }
}

function assertSheetAuditBinding(snapshot, { required = false } = {}) {
  const audit = snapshot.audit;
  const bindingDeclared = isRecord(audit) && ("runId" in audit || "canonicalResearchSha256" in audit || "sheet" in audit);
  if (required && !bindingDeclared) fail("research-only reports require a verified native Sheet audit binding");
  if (!bindingDeclared) return;
  requireText(audit.runId, "audit.runId");
  if (!/^[a-f0-9]{64}$/.test(requireText(audit.canonicalResearchSha256, "audit.canonicalResearchSha256"))) fail("audit.canonicalResearchSha256 must be a lowercase SHA-256");
  if (!isRecord(audit.sheet)) fail("audit.sheet is required when a Sheet binding is declared");
  const linkedId = String(snapshot.links?.googleSheet || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1];
  const auditedId = String(audit.sheet.url || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1];
  if (!linkedId || audit.sheet.spreadsheetId !== linkedId || auditedId !== linkedId) fail("audit.sheet identity does not match the published Google Sheet link");
  const verifiedAt = Date.parse(requireText(audit.sheet.verifiedAt, "audit.sheet.verifiedAt"));
  const generatedAt = Date.parse(requireText(audit.generatedAt, "audit.generatedAt"));
  if (!Number.isFinite(verifiedAt) || !Number.isFinite(generatedAt)) fail("Sheet verification and snapshot generation require valid timestamps");
  if (generatedAt < verifiedAt) fail("the Sites snapshot cannot be generated before Sheet verification");
}

function assertBusinessDrivers(snapshot, analysisDate) {
  if (snapshot.businessDrivers === undefined) return;
  const model = snapshot.businessDrivers;
  if (!isRecord(model)) fail("businessDrivers must be an object");
  if (model.modelVersion === "business-drivers-v2") {
    assertBusinessDriversV2(snapshot, analysisDate, model);
    return;
  }
  if (model.modelVersion !== "business-drivers-v1") fail("businessDrivers requires modelVersion business-drivers-v1");
  if (!/^[a-f0-9]{64}$/.test(requireText(model.modelSha256, "businessDrivers.modelSha256"))) {
    fail("businessDrivers.modelSha256 must be a lowercase SHA-256");
  }
  const modelAsOfDate = datePrefix(model.modelAsOfDate, "businessDrivers.modelAsOfDate");
  const decisionAsOfDate = datePrefix(model.decisionAsOfDate, "businessDrivers.decisionAsOfDate");
  if (decisionAsOfDate > analysisDate) fail("businessDrivers decision date cannot follow the Investment Memo analysis date");
  requireText(model.modelStatus, "businessDrivers.modelStatus");
  requireText(model.headline, "businessDrivers.headline");
  requireText(model.summary, "businessDrivers.summary");
  requireText(model.evidenceBoundary, "businessDrivers.evidenceBoundary");
  if (!isRecord(model.decisionIntegration)) fail("businessDrivers.decisionIntegration is required");
  const integrationStatus = requireEnum(
    model.decisionIntegration.status,
    new Set(["supplemental_not_incorporated", "reconciled_input"]),
    "businessDrivers.decisionIntegration.status",
  );
  requireText(model.decisionIntegration.explanation, "businessDrivers.decisionIntegration.explanation");
  requireText(model.decisionIntegration.nextAction, "businessDrivers.decisionIntegration.nextAction");
  if (integrationStatus === "reconciled_input" && decisionAsOfDate !== analysisDate) {
    fail("an incorporated business-driver decision date must match the Investment Memo analysis date");
  }
  if (integrationStatus === "reconciled_input" && modelAsOfDate > analysisDate) {
    fail("an incorporated business-driver model cannot post-date the Investment Memo");
  }
  if (!GOOGLE_SHEET_URL.test(snapshot.links?.driverModel || "")) {
    fail("businessDrivers requires a native Google Sheets driver-model URL");
  }
  const schemaMatch = String(snapshot.schemaVersion || "").match(/^(\d+)\.(\d+)$/);
  if (!schemaMatch || Number(schemaMatch[1]) < 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) < 3)) {
    fail("businessDrivers requires site snapshot schema version 1.3 or newer");
  }

  const periods = requireArray(model.forecastPeriods, "businessDrivers.forecastPeriods", { nonEmpty: true });
  const periodSet = new Set();
  for (const [index, period] of periods.entries()) {
    const label = requireText(period, `businessDrivers.forecastPeriods.${index}`);
    if (periodSet.has(label)) fail(`businessDrivers forecast period ${label} is duplicated`);
    periodSet.add(label);
  }

  const drivers = requireArray(model.drivers, "businessDrivers.drivers", { nonEmpty: true });
  const driverIds = new Set();
  const claimIds = new Set((snapshot.contextClaims || []).map((claim) => claim.claimId));
  const bridgesById = new Map((snapshot.contextBridges || []).map((bridge) => [bridge.bridgeId, bridge]));
  const decisionBridgeIds = new Set(Object.values(snapshot.decision.contextBridgeIds || {}).flat());
  const sourcesById = new Map((snapshot.sources || []).map((source) => [source.id, source]));
  const validateSourceIds = (values, label) => {
    const sourceIds = requireArray(values, label, { nonEmpty: true });
    for (const sourceId of sourceIds) {
      const id = requireText(sourceId, `${label} sourceId`);
      if (!sourcesById.has(id)) fail(`${label} references unknown source ${id}`);
    }
    return sourceIds;
  };
  for (const [index, driver] of drivers.entries()) {
    if (!isRecord(driver)) fail(`businessDrivers.drivers.${index} must be an object`);
    const driverId = requireText(driver.driverId, `businessDrivers.drivers.${index}.driverId`);
    if (driverIds.has(driverId)) fail(`business driver ${driverId} is duplicated`);
    if (FORBIDDEN_TECHNICAL_TARGET.test(driverId) || FORBIDDEN_TECHNICAL_TARGET.test(driver.category || "")) {
      fail(`business driver ${driverId} cannot target technical analysis`);
    }
    driverIds.add(driverId);
    requireText(driver.category, `business driver ${driverId} category`);
    requireText(driver.label, `business driver ${driverId} label`);
    requireText(driver.mechanism, `business driver ${driverId} mechanism`);
    requireText(driver.evidenceClass, `business driver ${driverId} evidenceClass`);
    requireText(driver.baseAssumption, `business driver ${driverId} baseAssumption`);
    requireText(driver.sensitivity, `business driver ${driverId} sensitivity`);
    requireText(driver.investmentImplication, `business driver ${driverId} investmentImplication`);
    validateSourceIds(driver.sourceIds, `business driver ${driverId} sourceIds`);
    for (const claimId of requireArray(driver.contextClaimIds, `business driver ${driverId} contextClaimIds`, { nonEmpty: true })) {
      if (!claimIds.has(claimId)) fail(`business driver ${driverId} references unknown Context claim ${claimId}`);
    }
    for (const bridgeId of requireArray(driver.decisionBridgeIds, `business driver ${driverId} decisionBridgeIds`, { nonEmpty: true })) {
      const bridge = bridgesById.get(bridgeId);
      if (!bridge) fail(`business driver ${driverId} references unknown decision bridge ${bridgeId}`);
      if (bridge.status !== "applied" || bridge.destination !== "memo" || !decisionBridgeIds.has(bridgeId)) {
        fail(`business driver ${driverId} may link only to applied Investment Memo bridges`);
      }
    }
  }

  const validateSeries = (container, label) => {
    if (!isRecord(container)) fail(`${label} must be an object`);
    requireText(container.unit, `${label}.unit`);
    const rows = requireArray(container.rows, `${label}.rows`, { nonEmpty: true });
    const metricIds = new Set();
    for (const [index, row] of rows.entries()) {
      if (!isRecord(row)) fail(`${label}.rows.${index} must be an object`);
      const metricId = requireText(row.metricId, `${label}.rows.${index}.metricId`);
      if (metricIds.has(metricId)) fail(`${label} metric ${metricId} is duplicated`);
      metricIds.add(metricId);
      if (!driverIds.has(row.driverId)) fail(`${label} metric ${metricId} references unknown driver ${row.driverId}`);
      requireText(row.label, `${label} metric ${metricId} label`);
      requireText(row.evidenceClass, `${label} metric ${metricId} evidenceClass`);
      const values = requireArray(row.values, `${label} metric ${metricId} values`);
      if (values.length !== periods.length) fail(`${label} metric ${metricId} must have one value per forecast period`);
      values.forEach((value, valueIndex) => {
        const finite = requireFinite(value, `${label} metric ${metricId} value ${valueIndex}`);
        if (finite < 0) fail(`${label} metric ${metricId} cannot contain negative revenue`);
      });
    }
    return new Map(rows.map((row) => [row.metricId, row]));
  };

  const revenueRows = validateSeries(model.revenueForecast, "businessDrivers.revenueForecast");
  const verticalRows = validateSeries(model.solutionVerticals, "businessDrivers.solutionVerticals");
  for (const metricId of ["revenue_total", "revenue_cloud", "revenue_self_serve", "revenue_scale_assisted", "revenue_data_center", "revenue_marketplace_other"]) {
    if (!revenueRows.has(metricId)) fail(`businessDrivers.revenueForecast is missing ${metricId}`);
  }
  periods.forEach((_, index) => {
    const total = revenueRows.get("revenue_total").values[index];
    const cloud = revenueRows.get("revenue_cloud").values[index];
    const selfServe = revenueRows.get("revenue_self_serve").values[index];
    const assisted = revenueRows.get("revenue_scale_assisted").values[index];
    const dataCenter = revenueRows.get("revenue_data_center").values[index];
    const marketplace = revenueRows.get("revenue_marketplace_other").values[index];
    if (!nearlyEqual(cloud, selfServe + assisted, 1e-3)) fail(`businessDrivers Cloud revenue does not reconcile in ${periods[index]}`);
    if (!nearlyEqual(total, cloud + dataCenter + marketplace, 1e-3)) fail(`businessDrivers total revenue does not reconcile in ${periods[index]}`);
    const verticalTotal = [...verticalRows.values()].reduce((sum, row) => sum + row.values[index], 0);
    if (!nearlyEqual(verticalTotal, cloud, 1e-3)) fail(`businessDrivers solution verticals do not reconcile to Cloud in ${periods[index]}`);
  });

  if (!isRecord(model.unitEconomics)) fail("businessDrivers.unitEconomics is required");
  requireText(model.unitEconomics.period, "businessDrivers.unitEconomics.period");
  const metricIds = new Set();
  for (const [index, metric] of requireArray(model.unitEconomics.metrics, "businessDrivers.unitEconomics.metrics", { nonEmpty: true }).entries()) {
    const metricId = requireText(metric.metricId, `businessDrivers.unitEconomics.metrics.${index}.metricId`);
    if (metricIds.has(metricId)) fail(`businessDrivers unit-economics metric ${metricId} is duplicated`);
    metricIds.add(metricId);
    requireText(metric.label, `businessDrivers unit-economics metric ${metricId} label`);
    requireFinite(metric.value, `businessDrivers unit-economics metric ${metricId} value`);
    requireText(metric.unit, `businessDrivers unit-economics metric ${metricId} unit`);
    requireText(metric.evidenceClass, `businessDrivers unit-economics metric ${metricId} evidenceClass`);
    requireText(metric.interpretation, `businessDrivers unit-economics metric ${metricId} interpretation`);
  }
  for (const [index, benchmark] of requireArray(model.unitEconomics.benchmarks, "businessDrivers.unitEconomics.benchmarks", { nonEmpty: true }).entries()) {
    requireText(benchmark.label, `businessDrivers benchmark ${index} label`);
    requireFinite(benchmark.value, `businessDrivers benchmark ${index} value`);
    requireText(benchmark.unit, `businessDrivers benchmark ${index} unit`);
    requireText(benchmark.comparison, `businessDrivers benchmark ${index} comparison`);
  }
  for (const [index, row] of requireArray(model.unitEconomics.allocationSensitivity, "businessDrivers.unitEconomics.allocationSensitivity", { nonEmpty: true }).entries()) {
    const allocation = requireFinite(row.allocation, `businessDrivers allocation sensitivity ${index} allocation`);
    if (allocation <= 0 || allocation > 1) fail(`businessDrivers allocation sensitivity ${index} must be between zero and one`);
    requireFinite(row.ltvCac, `businessDrivers allocation sensitivity ${index} ltvCac`);
    requireFinite(row.paybackMonths, `businessDrivers allocation sensitivity ${index} paybackMonths`);
  }

  const scenarios = requireArray(model.scenarios, "businessDrivers.scenarios", { nonEmpty: true });
  const scenarioIds = scenarios.map((scenario) => requireEnum(scenario.id, SCENARIO_IDS, "businessDrivers scenario id")).sort();
  if (JSON.stringify(scenarioIds) !== JSON.stringify(["base", "bear", "bull"])) fail("businessDrivers requires exactly bear, base, and bull scenarios");
  for (const scenario of scenarios) {
    for (const key of ["revenueFY27", "revenueFY31", "cagrFY26ToFY31", "cacFY27", "ltvCacFY27", "productiveRepsFY27", "bookingsPerRepFY27"]) {
      requireFinite(scenario[key], `businessDrivers ${scenario.id} ${key}`);
    }
    requireText(scenario.interpretation, `businessDrivers ${scenario.id} interpretation`);
  }
  const baseScenario = scenarios.find((scenario) => scenario.id === "base");
  const fy27Index = periods.indexOf("FY27E");
  const fy31Index = periods.indexOf("FY31E");
  if (fy27Index < 0 || fy31Index < 0) fail("businessDrivers periods must include FY27E and FY31E");
  if (!nearlyEqual(baseScenario.revenueFY27, revenueRows.get("revenue_total").values[fy27Index], 1e-3)
    || !nearlyEqual(baseScenario.revenueFY31, revenueRows.get("revenue_total").values[fy31Index], 1e-3)) {
    fail("businessDrivers base scenario does not match the published base forecast");
  }

  const detailFields = [model.driverDetailVersion, model.driverKpiSections, model.backtest, model.integratedTakeaways];
  if (detailFields.some((field) => field !== undefined)) {
    if (model.driverDetailVersion !== "driver-detail-v2") {
      fail("businessDrivers detail extension requires driverDetailVersion driver-detail-v2");
    }

    const kpiSections = requireArray(model.driverKpiSections, "businessDrivers.driverKpiSections", { nonEmpty: true });
    const sectionIds = new Set();
    const detailMetricIds = new Set();
    for (const [sectionIndex, section] of kpiSections.entries()) {
      if (!isRecord(section)) fail(`businessDrivers.driverKpiSections.${sectionIndex} must be an object`);
      const sectionId = requireText(section.sectionId, `businessDrivers.driverKpiSections.${sectionIndex}.sectionId`);
      if (sectionIds.has(sectionId)) fail(`businessDrivers KPI section ${sectionId} is duplicated`);
      sectionIds.add(sectionId);
      requireText(section.title, `businessDrivers KPI section ${sectionId} title`);
      requireText(section.summary, `businessDrivers KPI section ${sectionId} summary`);
      for (const driverId of requireArray(section.driverIds, `businessDrivers KPI section ${sectionId} driverIds`, { nonEmpty: true })) {
        if (!driverIds.has(driverId)) fail(`businessDrivers KPI section ${sectionId} references unknown driver ${driverId}`);
      }
      for (const [metricIndex, metric] of requireArray(section.metrics, `businessDrivers KPI section ${sectionId} metrics`, { nonEmpty: true }).entries()) {
        if (!isRecord(metric)) fail(`businessDrivers KPI section ${sectionId} metric ${metricIndex} must be an object`);
        const metricId = requireText(metric.metricId, `businessDrivers KPI section ${sectionId} metric ${metricIndex} metricId`);
        if (detailMetricIds.has(metricId)) fail(`businessDrivers detail metric ${metricId} is duplicated`);
        detailMetricIds.add(metricId);
        requireText(metric.label, `businessDrivers detail metric ${metricId} label`);
        requireText(metric.period, `businessDrivers detail metric ${metricId} period`);
        requireFinite(metric.value, `businessDrivers detail metric ${metricId} value`);
        if ((metric.endPeriod === undefined) !== (metric.endValue === undefined)) {
          fail(`businessDrivers detail metric ${metricId} must provide endPeriod and endValue together`);
        }
        if (metric.endPeriod !== undefined) {
          requireText(metric.endPeriod, `businessDrivers detail metric ${metricId} endPeriod`);
          requireFinite(metric.endValue, `businessDrivers detail metric ${metricId} endValue`);
        }
        requireText(metric.unit, `businessDrivers detail metric ${metricId} unit`);
        requireText(metric.evidenceClass, `businessDrivers detail metric ${metricId} evidenceClass`);
        requireText(metric.formula, `businessDrivers detail metric ${metricId} formula`);
        requireText(metric.interpretation, `businessDrivers detail metric ${metricId} interpretation`);
        validateSourceIds(metric.sourceIds, `businessDrivers detail metric ${metricId} sourceIds`);
      }
    }

    const backtest = model.backtest;
    if (!isRecord(backtest)) fail("businessDrivers.backtest is required by driver-detail-v2");
    if (backtest.methodVersion !== "forecast-holdout-v1") fail("businessDrivers.backtest requires methodVersion forecast-holdout-v1");
    const cutoffDate = datePrefix(backtest.cutoffDate, "businessDrivers.backtest.cutoffDate");
    requireText(backtest.forecastPeriod, "businessDrivers.backtest.forecastPeriod");
    requireEnum(
      backtest.status,
      new Set(["promising_with_material_limitations", "failed", "insufficient_evidence"]),
      "businessDrivers.backtest.status",
    );
    requireText(backtest.verdict, "businessDrivers.backtest.verdict");
    requireText(backtest.reconstruction, "businessDrivers.backtest.reconstruction");
    requireText(backtest.unit, "businessDrivers.backtest.unit");
    const forecastSourceIds = validateSourceIds(backtest.forecastSourceIds, "businessDrivers.backtest.forecastSourceIds");
    const actualSourceIds = validateSourceIds(backtest.actualSourceIds, "businessDrivers.backtest.actualSourceIds");
    for (const sourceId of forecastSourceIds) {
      const sourceDate = datePrefix(sourcesById.get(sourceId).date, `businessDrivers backtest forecast source ${sourceId} date`);
      if (sourceDate > cutoffDate) fail(`businessDrivers backtest forecast source ${sourceId} is after the cutoff date`);
    }
    for (const sourceId of actualSourceIds) {
      const sourceDate = datePrefix(sourcesById.get(sourceId).date, `businessDrivers backtest actual source ${sourceId} date`);
      if (sourceDate <= cutoffDate) fail(`businessDrivers backtest actual source ${sourceId} must post-date the cutoff date`);
    }

    const backtestRows = requireArray(backtest.rows, "businessDrivers.backtest.rows", { nonEmpty: true });
    const backtestMetricIds = new Set();
    let totalForecast = 0;
    let totalActual = 0;
    let totalAbsoluteError = 0;
    for (const [rowIndex, row] of backtestRows.entries()) {
      if (!isRecord(row)) fail(`businessDrivers.backtest.rows.${rowIndex} must be an object`);
      const metricId = requireText(row.metricId, `businessDrivers.backtest.rows.${rowIndex}.metricId`);
      if (backtestMetricIds.has(metricId)) fail(`businessDrivers backtest metric ${metricId} is duplicated`);
      backtestMetricIds.add(metricId);
      requireText(row.label, `businessDrivers backtest metric ${metricId} label`);
      const forecast = requireFinite(row.forecast, `businessDrivers backtest metric ${metricId} forecast`);
      const actual = requireFinite(row.actual, `businessDrivers backtest metric ${metricId} actual`);
      if (forecast < 0 || actual <= 0) fail(`businessDrivers backtest metric ${metricId} requires nonnegative forecast and positive actual`);
      const error = requireFinite(row.error, `businessDrivers backtest metric ${metricId} error`);
      const errorPct = requireFinite(row.errorPct, `businessDrivers backtest metric ${metricId} errorPct`);
      if (!nearlyEqual(error, forecast - actual, 1e-6)) fail(`businessDrivers backtest metric ${metricId} error does not recalculate`);
      if (!nearlyEqual(errorPct, error / actual, 1e-9)) fail(`businessDrivers backtest metric ${metricId} error percentage does not recalculate`);
      requireText(row.method, `businessDrivers backtest metric ${metricId} method`);
      validateSourceIds(row.sourceIds, `businessDrivers backtest metric ${metricId} sourceIds`);
      totalForecast += forecast;
      totalActual += actual;
      totalAbsoluteError += Math.abs(error);
    }
    if (!isRecord(backtest.metrics)) fail("businessDrivers.backtest.metrics is required");
    const publishedTotalForecast = requireFinite(backtest.metrics.totalForecast, "businessDrivers.backtest.metrics.totalForecast");
    const publishedTotalActual = requireFinite(backtest.metrics.totalActual, "businessDrivers.backtest.metrics.totalActual");
    const publishedTotalErrorPct = requireFinite(backtest.metrics.totalErrorPct, "businessDrivers.backtest.metrics.totalErrorPct");
    const publishedWape = requireFinite(backtest.metrics.componentWape, "businessDrivers.backtest.metrics.componentWape");
    if (!nearlyEqual(publishedTotalForecast, totalForecast, 1e-6)
      || !nearlyEqual(publishedTotalActual, totalActual, 1e-6)) {
      fail("businessDrivers backtest totals do not reconcile to component rows");
    }
    if (!nearlyEqual(publishedTotalErrorPct, (totalForecast - totalActual) / totalActual, 1e-9)) {
      fail("businessDrivers backtest total error percentage does not recalculate");
    }
    if (!nearlyEqual(publishedWape, totalAbsoluteError / totalActual, 1e-9)) {
      fail("businessDrivers backtest component WAPE does not recalculate");
    }
    const subscriptionForecast = requireFinite(backtest.metrics.subscriptionGtmForecast, "businessDrivers.backtest.metrics.subscriptionGtmForecast");
    const subscriptionActual = requireFinite(backtest.metrics.subscriptionGtmActual, "businessDrivers.backtest.metrics.subscriptionGtmActual");
    const subscriptionErrorPct = requireFinite(backtest.metrics.subscriptionGtmErrorPct, "businessDrivers.backtest.metrics.subscriptionGtmErrorPct");
    if (subscriptionActual <= 0 || !nearlyEqual(subscriptionErrorPct, (subscriptionForecast - subscriptionActual) / subscriptionActual, 1e-9)) {
      fail("businessDrivers backtest subscription GTM error percentage does not recalculate");
    }
    requireArray(backtest.leakageControls, "businessDrivers.backtest.leakageControls", { nonEmpty: true })
      .forEach((item, index) => requireText(item, `businessDrivers.backtest.leakageControls.${index}`));
    requireArray(backtest.caveats, "businessDrivers.backtest.caveats", { nonEmpty: true })
      .forEach((item, index) => requireText(item, `businessDrivers.backtest.caveats.${index}`));

    const takeawayIds = new Set();
    for (const [index, takeaway] of requireArray(model.integratedTakeaways, "businessDrivers.integratedTakeaways", { nonEmpty: true }).entries()) {
      if (!isRecord(takeaway)) fail(`businessDrivers.integratedTakeaways.${index} must be an object`);
      const takeawayId = requireText(takeaway.takeawayId, `businessDrivers.integratedTakeaways.${index}.takeawayId`);
      if (takeawayIds.has(takeawayId)) fail(`businessDrivers integrated takeaway ${takeawayId} is duplicated`);
      takeawayIds.add(takeawayId);
      requireText(takeaway.headline, `businessDrivers integrated takeaway ${takeawayId} headline`);
      requireText(takeaway.finding, `businessDrivers integrated takeaway ${takeawayId} finding`);
      requireText(takeaway.investmentImplication, `businessDrivers integrated takeaway ${takeawayId} investmentImplication`);
      requireText(takeaway.evidenceClass, `businessDrivers integrated takeaway ${takeawayId} evidenceClass`);
      for (const driverId of requireArray(takeaway.driverIds, `businessDrivers integrated takeaway ${takeawayId} driverIds`, { nonEmpty: true })) {
        if (!driverIds.has(driverId)) fail(`businessDrivers integrated takeaway ${takeawayId} references unknown driver ${driverId}`);
      }
      for (const claimId of requireArray(takeaway.contextClaimIds, `businessDrivers integrated takeaway ${takeawayId} contextClaimIds`, { nonEmpty: true })) {
        if (!claimIds.has(claimId)) fail(`businessDrivers integrated takeaway ${takeawayId} references unknown Context claim ${claimId}`);
      }
      for (const bridgeId of requireArray(takeaway.decisionBridgeIds, `businessDrivers integrated takeaway ${takeawayId} decisionBridgeIds`, { nonEmpty: true })) {
        const bridge = bridgesById.get(bridgeId);
        if (!bridge || bridge.status !== "applied" || bridge.destination !== "memo" || !decisionBridgeIds.has(bridgeId)) {
          fail(`businessDrivers integrated takeaway ${takeawayId} may link only to applied Investment Memo bridges`);
        }
      }
      validateSourceIds(takeaway.sourceIds, `businessDrivers integrated takeaway ${takeawayId} sourceIds`);
    }
  }

  for (const [index, item] of requireArray(model.monitoring, "businessDrivers.monitoring", { nonEmpty: true }).entries()) {
    requireText(item.itemId, `businessDrivers monitoring ${index} itemId`);
    requireText(item.observable, `businessDrivers monitoring ${index} observable`);
    requireText(item.threshold, `businessDrivers monitoring ${index} threshold`);
    requireText(item.investmentImpact, `businessDrivers monitoring ${index} investmentImpact`);
    for (const driverId of requireArray(item.driverIds, `businessDrivers monitoring ${index} driverIds`, { nonEmpty: true })) {
      if (!driverIds.has(driverId)) fail(`businessDrivers monitoring ${item.itemId} references unknown driver ${driverId}`);
    }
    validateSourceIds(item.sourceIds, `businessDrivers monitoring ${item.itemId} sourceIds`);
  }
  for (const [index, check] of requireArray(model.checks, "businessDrivers.checks", { nonEmpty: true }).entries()) {
    requireText(check.check, `businessDrivers check ${index} name`);
    if (requireText(check.status, `businessDrivers check ${index} status`) !== "OK") fail(`businessDrivers check ${check.check} is not OK`);
    requireText(check.detail, `businessDrivers check ${index} detail`);
  }
}

const EXECUTIVE_SUMMARY_KEYS = new Set([
  "version", "asOfDate", "decisionFieldPaths", "contextClaimIds", "businessTakeawayIds",
  "gtmTakeawayIds", "leadershipChallengeIds", "watchReferences",
]);
const GTM_MARKET_KEYS = new Set([
  "version", "asOfDate", "dataQuality", "headline", "summary", "evidenceBoundary",
  "customerSegments", "userSegments", "buyerProfiles", "motions", "marketResearch",
  "competitiveAlternatives", "sentiment", "integratedTakeaways", "monitoring", "checks",
]);
const LEADERSHIP_EXECUTION_KEYS = new Set([
  "version", "asOfDate", "dataQuality", "headline", "summary", "evidenceBoundary",
  "executives", "challenges", "proofPoints", "assessments", "teamDesign", "monitoring", "checks",
]);
const LEADERSHIP_EXECUTIVE_KEYS = new Set([
  "executiveId", "name", "role", "roleStartDate", "roleDateBasis", "mandate", "sourceIds",
]);
const ROLE_DATE_BASES = new Set(["effective", "announcement", "public_verification"]);
const EXECUTIVE_DECISION_PATHS_V1 = new Set([
  "/decision/recommendationClass",
  "/decision/technicalPosture",
  "/decision/twoXVerdict",
  "/decision/expectedReturn",
  "/decision/lossProbability",
  "/decision/valuationEntryCeiling",
  "/decision/falsifier",
]);
const EXECUTIVE_DECISION_PATHS_V2 = new Set([
  "/decision/investmentDecisionStatus",
  "/decision/technicalPosture",
  "/decision/evidenceConfidence",
  "/decision/currentPrice",
  "/decision/valuationStatusExplanation",
  "/decision/valuationUnlockCondition",
  "/decision/falsifier",
]);

function assertAdditiveResearchViews(snapshot, analysisDate) {
  const schemaMatch = String(snapshot.schemaVersion || "").match(/^(\d+)\.(\d+)$/);
  const sparseCoverageViews = Boolean(schemaMatch)
    && (Number(schemaMatch[1]) > 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) >= 9));
  const present = [snapshot.gtmMarket, snapshot.leadershipExecution, snapshot.executiveSummary].filter((value) => value !== undefined).length;
  if (!sparseCoverageViews && present === 0) return;
  if (!sparseCoverageViews && present !== 3) fail("GTM & Market, Leadership & Execution, and Executive Summary must publish together");
  if (sparseCoverageViews && snapshot.executiveSummary === undefined) fail("site snapshot schema 1.9+ requires Executive Summary");
  if (!schemaMatch || Number(schemaMatch[1]) < 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) < 5)) {
    fail("the additive research views require site snapshot schema version 1.5 or newer");
  }

  const sources = new Set((snapshot.sources || []).map((source) => source.id));
  const claims = new Set((snapshot.contextClaims || []).map((claim) => claim.claimId));
  const drivers = new Set((snapshot.businessDrivers?.drivers || []).map((driver) => driver.driverId));
  const appliedBridges = new Set(Object.values(snapshot.decision?.contextBridgeIds || {}).flat());
  const businessTakeaways = new Set((snapshot.businessDrivers?.integratedTakeaways || []).map((item) => item.takeawayId));
  const ids = (values, label, { nonEmpty = true, maximum } = {}) => {
    const result = requireArray(values, label, { nonEmpty }).map((value, index) => requireText(value, `${label}.${index}`));
    if (new Set(result).size !== result.length) fail(`${label} contains duplicates`);
    if (maximum !== undefined && result.length > maximum) fail(`${label} exceeds the ${maximum}-item summary limit`);
    return result;
  };
  const sourceIds = (values, label) => {
    const result = ids(values, label);
    for (const sourceId of result) if (!sources.has(sourceId)) fail(`${label} references unknown source ${sourceId}`);
    return result;
  };
  const resolve = (values, known, label, options) => {
    const result = ids(values, label, options);
    for (const id of result) if (!known.has(id)) fail(`${label} references unknown ID ${id}`);
    return result;
  };
  const validateChecks = (checks, label) => {
    const names = new Set();
    for (const [index, check] of requireArray(checks, `${label}.checks`, { nonEmpty: true }).entries()) {
      const name = requireText(check?.check, `${label}.checks.${index}.check`);
      if (names.has(name)) fail(`${label} check ${name} is duplicated`);
      names.add(name);
      if (requireText(check.status, `${label} check ${name} status`) !== "OK") fail(`${label} check ${name} is not OK`);
      requireText(check.detail, `${label} check ${name} detail`);
    }
  };

  const gtm = snapshot.gtmMarket;
  let takeawayIds = new Set();
  let gtmMonitoringIds = new Set();
  if (gtm !== undefined) {
  if (!isRecord(gtm) || gtm.version !== "gtm-market-v1") fail("gtmMarket requires version gtm-market-v1");
  const unknownGtmKeys = Object.keys(gtm).filter((key) => !GTM_MARKET_KEYS.has(key));
  if (unknownGtmKeys.length) fail(`gtmMarket has unsupported fields that could duplicate decision ownership: ${unknownGtmKeys.join(", ")}`);
  if (datePrefix(gtm.asOfDate, "gtmMarket.asOfDate") !== analysisDate) fail("gtmMarket as-of date must match the report analysis date");
  requireEnum(gtm.dataQuality, DATA_QUALITY_VALUES, "gtmMarket.dataQuality");
  requireText(gtm.headline, "gtmMarket.headline");
  requireText(gtm.summary, "gtmMarket.summary");
  requireText(gtm.evidenceBoundary, "gtmMarket.evidenceBoundary");

  const segmentRows = requireArray(gtm.customerSegments, "gtmMarket.customerSegments", { nonEmpty: true });
  const userRows = requireArray(gtm.userSegments, "gtmMarket.userSegments", { nonEmpty: true });
  const buyerRows = requireArray(gtm.buyerProfiles, "gtmMarket.buyerProfiles", { nonEmpty: true });
  const motionRows = requireArray(gtm.motions, "gtmMarket.motions", { nonEmpty: true });
  assertUniqueIds(segmentRows, "segmentId", "GTM customer segments");
  assertUniqueIds(userRows, "userSegmentId", "GTM user segments");
  assertUniqueIds(buyerRows, "buyerId", "GTM buyer profiles");
  assertUniqueIds(motionRows, "motionId", "GTM motions");
  const segmentIds = new Set(segmentRows.map((row) => row.segmentId));
  const userIds = new Set(userRows.map((row) => row.userSegmentId));
  const buyerIds = new Set(buyerRows.map((row) => row.buyerId));
  const motionIds = new Set(motionRows.map((row) => row.motionId));
  for (const segment of segmentRows) {
    requireText(segment.label, `GTM segment ${segment.segmentId} label`);
    requireText(segment.definition, `GTM segment ${segment.segmentId} definition`);
    ids(segment.needs, `GTM segment ${segment.segmentId} needs`);
    requireText(segment.economicProfile, `GTM segment ${segment.segmentId} economicProfile`);
    requireText(segment.buyingMotion, `GTM segment ${segment.segmentId} buyingMotion`);
    sourceIds(segment.sourceIds, `GTM segment ${segment.segmentId} sourceIds`);
    resolve(segment.contextClaimIds, claims, `GTM segment ${segment.segmentId} contextClaimIds`);
    if (drivers.size) resolve(segment.businessDriverIds, drivers, `GTM segment ${segment.segmentId} businessDriverIds`);
    else ids(segment.businessDriverIds, `GTM segment ${segment.segmentId} businessDriverIds`, { nonEmpty: false });
  }
  for (const user of userRows) {
    requireText(user.label, `GTM user ${user.userSegmentId} label`);
    requireText(user.jobToBeDone, `GTM user ${user.userSegmentId} jobToBeDone`);
    requireText(user.adoptionTrigger, `GTM user ${user.userSegmentId} adoptionTrigger`);
    requireText(user.usagePattern, `GTM user ${user.userSegmentId} usagePattern`);
    requireEnum(user.influence, new Set(["user", "champion", "admin", "decision_influencer"]), `GTM user ${user.userSegmentId} influence`);
    resolve(user.segmentIds, segmentIds, `GTM user ${user.userSegmentId} segmentIds`);
    sourceIds(user.sourceIds, `GTM user ${user.userSegmentId} sourceIds`);
    resolve(user.contextClaimIds, claims, `GTM user ${user.userSegmentId} contextClaimIds`);
    if (drivers.size) resolve(user.businessDriverIds, drivers, `GTM user ${user.userSegmentId} businessDriverIds`);
    else ids(user.businessDriverIds, `GTM user ${user.userSegmentId} businessDriverIds`, { nonEmpty: false });
  }
  for (const buyer of buyerRows) {
    requireText(buyer.label, `GTM buyer ${buyer.buyerId} label`);
    requireText(buyer.role, `GTM buyer ${buyer.buyerId} role`);
    requireEnum(buyer.budgetOwnership, new Set(["owns", "influences", "none"]), `GTM buyer ${buyer.buyerId} budgetOwnership`);
    ids(buyer.priorities, `GTM buyer ${buyer.buyerId} priorities`);
    ids(buyer.objections, `GTM buyer ${buyer.buyerId} objections`);
    ids(buyer.purchaseCriteria, `GTM buyer ${buyer.buyerId} purchaseCriteria`);
    requireText(buyer.approvalPath, `GTM buyer ${buyer.buyerId} approvalPath`);
    resolve(buyer.segmentIds, segmentIds, `GTM buyer ${buyer.buyerId} segmentIds`);
    sourceIds(buyer.sourceIds, `GTM buyer ${buyer.buyerId} sourceIds`);
    resolve(buyer.contextClaimIds, claims, `GTM buyer ${buyer.buyerId} contextClaimIds`);
    if (drivers.size) resolve(buyer.businessDriverIds, drivers, `GTM buyer ${buyer.buyerId} businessDriverIds`);
    else ids(buyer.businessDriverIds, `GTM buyer ${buyer.buyerId} businessDriverIds`, { nonEmpty: false });
  }
  for (const motion of motionRows) {
    requireText(motion.label, `GTM motion ${motion.motionId} label`);
    for (const field of ["entryPoint", "conversionPath", "salesAssistance", "pricingPackaging", "successMeasure"]) requireText(motion[field], `GTM motion ${motion.motionId} ${field}`);
    resolve(motion.segmentIds, segmentIds, `GTM motion ${motion.motionId} segmentIds`);
    resolve(motion.userSegmentIds, userIds, `GTM motion ${motion.motionId} userSegmentIds`);
    resolve(motion.buyerIds, buyerIds, `GTM motion ${motion.motionId} buyerIds`);
    if (drivers.size) resolve(motion.businessDriverIds, drivers, `GTM motion ${motion.motionId} businessDriverIds`);
    else ids(motion.businessDriverIds, `GTM motion ${motion.motionId} businessDriverIds`, { nonEmpty: false });
    sourceIds(motion.sourceIds, `GTM motion ${motion.motionId} sourceIds`);
  }

  if (!isRecord(gtm.marketResearch)) fail("gtmMarket.marketResearch is required");
  requireText(gtm.marketResearch.categoryDefinition, "gtmMarket.marketResearch.categoryDefinition");
  const sizingStatus = requireEnum(gtm.marketResearch.sizingStatus, new Set(["reported", "triangulated", "not_estimated"]), "gtmMarket.marketResearch.sizingStatus");
  sourceIds(gtm.marketResearch.sourceIds, "gtmMarket.marketResearch.sourceIds");
  const sizingRows = requireArray(gtm.marketResearch.sizing, "gtmMarket.marketResearch.sizing", { nonEmpty: sizingStatus !== "not_estimated" });
  if (sizingStatus === "not_estimated" && sizingRows.length) fail("market sizing rows cannot be published when sizingStatus is not_estimated");
  assertUniqueIds(sizingRows, "sizingId", "GTM market sizing");
  for (const item of sizingRows) {
    requireText(item.label, `market sizing ${item.sizingId} label`);
    if (requireFinite(item.value, `market sizing ${item.sizingId} value`) <= 0) fail(`market sizing ${item.sizingId} value must be positive`);
    for (const field of ["unit", "period", "method"]) requireText(item[field], `market sizing ${item.sizingId} ${field}`);
    requireEnum(item.evidenceClass, new Set(["reported", "derived", "proxy"]), `market sizing ${item.sizingId} evidenceClass`);
    sourceIds(item.sourceIds, `market sizing ${item.sizingId} sourceIds`);
  }
  const dynamicRows = requireArray(gtm.marketResearch.categoryDynamics, "gtmMarket.marketResearch.categoryDynamics", { nonEmpty: true });
  assertUniqueIds(dynamicRows, "dynamicId", "GTM category dynamics");
  for (const item of dynamicRows) {
    requireText(item.observation, `category dynamic ${item.dynamicId} observation`);
    requireText(item.implication, `category dynamic ${item.dynamicId} implication`);
    sourceIds(item.sourceIds, `category dynamic ${item.dynamicId} sourceIds`);
  }

  const alternativeRows = requireArray(gtm.competitiveAlternatives, "gtmMarket.competitiveAlternatives", { nonEmpty: true });
  assertUniqueIds(alternativeRows, "alternativeId", "GTM competitive alternatives");
  for (const alternative of alternativeRows) {
    requireText(alternative.label, `competitive alternative ${alternative.alternativeId} label`);
    requireEnum(alternative.type, new Set(["direct", "suite", "internal", "status_quo", "other"]), `competitive alternative ${alternative.alternativeId} type`);
    resolve(alternative.segmentIds, segmentIds, `competitive alternative ${alternative.alternativeId} segmentIds`);
    for (const field of ["whyChosen", "companyAdvantage", "companyWeakness", "monitor"]) requireText(alternative[field], `competitive alternative ${alternative.alternativeId} ${field}`);
    sourceIds(alternative.sourceIds, `competitive alternative ${alternative.alternativeId} sourceIds`);
  }

  if (!isRecord(gtm.sentiment)) fail("gtmMarket.sentiment is required");
  if (datePrefix(gtm.sentiment.asOfDate, "gtmMarket.sentiment.asOfDate") !== analysisDate) fail("sentiment as-of date must match the report analysis date");
  requireText(gtm.sentiment.methodology, "gtmMarket.sentiment.methodology");
  requireText(gtm.sentiment.sampleDescription, "gtmMarket.sentiment.sampleDescription");
  ids(gtm.sentiment.limitations, "gtmMarket.sentiment.limitations");
  const sentimentRows = requireArray(gtm.sentiment.observations, "gtmMarket.sentiment.observations", { nonEmpty: true });
  assertUniqueIds(sentimentRows, "signalId", "GTM sentiment observations");
  for (const signal of sentimentRows) {
    for (const field of ["channel", "cohort", "signal"]) requireText(signal[field], `sentiment ${signal.signalId} ${field}`);
    requireEnum(signal.direction, new Set(["positive", "negative", "mixed", "neutral"]), `sentiment ${signal.signalId} direction`);
    requireEnum(signal.weight, EVIDENCE_CONFIDENCE_VALUES, `sentiment ${signal.signalId} weight`);
    sourceIds(signal.sourceIds, `sentiment ${signal.signalId} sourceIds`);
  }

  const takeawayRows = requireArray(gtm.integratedTakeaways, "gtmMarket.integratedTakeaways", { nonEmpty: true });
  assertUniqueIds(takeawayRows, "takeawayId", "GTM integrated takeaways");
  takeawayIds = new Set(takeawayRows.map((item) => item.takeawayId));
  for (const takeaway of takeawayRows) {
    for (const field of ["headline", "finding", "investmentImplication"]) requireText(takeaway[field], `GTM takeaway ${takeaway.takeawayId} ${field}`);
    const linkedCount = resolve(takeaway.segmentIds, segmentIds, `GTM takeaway ${takeaway.takeawayId} segmentIds`, { nonEmpty: false }).length
      + resolve(takeaway.userSegmentIds, userIds, `GTM takeaway ${takeaway.takeawayId} userSegmentIds`, { nonEmpty: false }).length
      + resolve(takeaway.buyerIds, buyerIds, `GTM takeaway ${takeaway.takeawayId} buyerIds`, { nonEmpty: false }).length
      + resolve(takeaway.motionIds, motionIds, `GTM takeaway ${takeaway.takeawayId} motionIds`, { nonEmpty: false }).length;
    if (!linkedCount) fail(`GTM takeaway ${takeaway.takeawayId} must reference a segment, user, buyer, or motion`);
    resolve(takeaway.contextClaimIds, claims, `GTM takeaway ${takeaway.takeawayId} contextClaimIds`);
    if (drivers.size) resolve(takeaway.businessDriverIds, drivers, `GTM takeaway ${takeaway.takeawayId} businessDriverIds`);
    else ids(takeaway.businessDriverIds, `GTM takeaway ${takeaway.takeawayId} businessDriverIds`, { nonEmpty: false });
    resolve(takeaway.decisionBridgeIds, appliedBridges, `GTM takeaway ${takeaway.takeawayId} decisionBridgeIds`);
    sourceIds(takeaway.sourceIds, `GTM takeaway ${takeaway.takeawayId} sourceIds`);
  }
  const gtmMonitoringRows = requireArray(gtm.monitoring, "gtmMarket.monitoring", { nonEmpty: true });
  assertUniqueIds(gtmMonitoringRows, "itemId", "GTM monitoring");
  gtmMonitoringIds = new Set(gtmMonitoringRows.map((item) => item.itemId));
  for (const item of gtmMonitoringRows) {
    for (const field of ["observable", "threshold", "investmentImpact"]) requireText(item[field], `GTM monitoring ${item.itemId} ${field}`);
    resolve(item.takeawayIds, takeawayIds, `GTM monitoring ${item.itemId} takeawayIds`);
    sourceIds(item.sourceIds, `GTM monitoring ${item.itemId} sourceIds`);
  }
  const monitoredTakeawayIds = new Set(gtmMonitoringRows.flatMap((item) => item.takeawayIds));
  for (const takeawayId of takeawayIds) {
    if (!monitoredTakeawayIds.has(takeawayId)) fail(`GTM takeaway ${takeawayId} has no monitoring coverage`);
  }
  validateChecks(gtm.checks, "gtmMarket");
  }

  const leadership = snapshot.leadershipExecution;
  let challengeIds = new Set();
  let leadershipMonitoringIds = new Set();
  if (leadership !== undefined) {
  if (!isRecord(leadership) || leadership.version !== "leadership-execution-v1") fail("leadershipExecution requires version leadership-execution-v1");
  const unknownLeadershipKeys = Object.keys(leadership).filter((key) => !LEADERSHIP_EXECUTION_KEYS.has(key));
  if (unknownLeadershipKeys.length) fail(`leadershipExecution has unsupported fields that could duplicate decision ownership: ${unknownLeadershipKeys.join(", ")}`);
  if (datePrefix(leadership.asOfDate, "leadershipExecution.asOfDate") !== analysisDate) fail("leadershipExecution as-of date must match the report analysis date");
  requireEnum(leadership.dataQuality, DATA_QUALITY_VALUES, "leadershipExecution.dataQuality");
  requireText(leadership.headline, "leadershipExecution.headline");
  requireText(leadership.summary, "leadershipExecution.summary");
  requireText(leadership.evidenceBoundary, "leadershipExecution.evidenceBoundary");
  const executiveRows = requireArray(leadership.executives, "leadershipExecution.executives", { nonEmpty: true });
  const challengeRows = requireArray(leadership.challenges, "leadershipExecution.challenges", { nonEmpty: true });
  const proofRows = requireArray(leadership.proofPoints, "leadershipExecution.proofPoints", { nonEmpty: true });
  const leadershipMonitoringRows = requireArray(leadership.monitoring, "leadershipExecution.monitoring", { nonEmpty: true });
  assertUniqueIds(executiveRows, "executiveId", "leadership executives");
  assertUniqueIds(challengeRows, "challengeId", "leadership challenges");
  assertUniqueIds(proofRows, "proofPointId", "leadership proof points");
  assertUniqueIds(leadershipMonitoringRows, "itemId", "leadership monitoring");
  const executiveIds = new Set(executiveRows.map((item) => item.executiveId));
  challengeIds = new Set(challengeRows.map((item) => item.challengeId));
  const proofIds = new Set(proofRows.map((item) => item.proofPointId));
  leadershipMonitoringIds = new Set(leadershipMonitoringRows.map((item) => item.itemId));
  for (const executive of executiveRows) {
    const unknownExecutiveKeys = Object.keys(executive).filter((key) => !LEADERSHIP_EXECUTIVE_KEYS.has(key));
    if (unknownExecutiveKeys.length) fail(`executive ${executive.executiveId} has unsupported fields: ${unknownExecutiveKeys.join(", ")}`);
    for (const key of LEADERSHIP_EXECUTIVE_KEYS) {
      if (!(key in executive)) fail(`executive ${executive.executiveId} is missing ${key}`);
    }
    for (const field of ["name", "role", "mandate"]) requireText(executive[field], `executive ${executive.executiveId} ${field}`);
    if (datePrefix(executive.roleStartDate, `executive ${executive.executiveId} roleStartDate`) > analysisDate) fail(`executive ${executive.executiveId} role start date follows the analysis date`);
    requireEnum(executive.roleDateBasis, ROLE_DATE_BASES, `executive ${executive.executiveId} roleDateBasis`);
    sourceIds(executive.sourceIds, `executive ${executive.executiveId} sourceIds`);
  }
  let driverLinkedChallenges = 0;
  for (const challenge of challengeRows) {
    requireText(challenge.label, `leadership challenge ${challenge.challengeId} label`);
    requireText(challenge.whyItMatters, `leadership challenge ${challenge.challengeId} whyItMatters`);
    ids(challenge.requiredCapabilities, `leadership challenge ${challenge.challengeId} requiredCapabilities`);
    resolve(challenge.contextClaimIds, claims, `leadership challenge ${challenge.challengeId} contextClaimIds`);
    const challengeDriverIds = drivers.size
      ? resolve(challenge.businessDriverIds, drivers, `leadership challenge ${challenge.challengeId} businessDriverIds`, { nonEmpty: false })
      : ids(challenge.businessDriverIds, `leadership challenge ${challenge.challengeId} businessDriverIds`, { nonEmpty: false });
    driverLinkedChallenges += challengeDriverIds.length ? 1 : 0;
    resolve(
      challenge.gtmTakeawayIds,
      takeawayIds,
      `leadership challenge ${challenge.challengeId} gtmTakeawayIds`,
      { nonEmpty: Boolean(gtm) },
    );
    resolve(challenge.decisionBridgeIds, appliedBridges, `leadership challenge ${challenge.challengeId} decisionBridgeIds`);
  }
  if (drivers.size && !driverLinkedChallenges) fail("at least one leadership challenge must link to a business driver");
  const reportedProofByChallenge = new Set();
  for (const proof of proofRows) {
    resolve(proof.executiveIds, executiveIds, `leadership proof ${proof.proofPointId} executiveIds`);
    const linkedChallenges = resolve(proof.challengeIds, challengeIds, `leadership proof ${proof.proofPointId} challengeIds`);
    for (const field of ["period", "action", "outcome", "counterEvidence"]) requireText(proof[field], `leadership proof ${proof.proofPointId} ${field}`);
    const evidenceClass = requireEnum(proof.evidenceClass, new Set(["reported", "derived", "inferred"]), `leadership proof ${proof.proofPointId} evidenceClass`);
    if (evidenceClass === "reported") linkedChallenges.forEach((id) => reportedProofByChallenge.add(id));
    sourceIds(proof.sourceIds, `leadership proof ${proof.proofPointId} sourceIds`);
  }
  for (const item of leadershipMonitoringRows) {
    for (const field of ["observable", "threshold", "executionReadThrough"]) requireText(item[field], `leadership monitoring ${item.itemId} ${field}`);
    resolve(item.challengeIds, challengeIds, `leadership monitoring ${item.itemId} challengeIds`);
    sourceIds(item.sourceIds, `leadership monitoring ${item.itemId} sourceIds`);
  }
  const assessments = requireArray(leadership.assessments, "leadershipExecution.assessments", { nonEmpty: true });
  if (assessments.length !== challengeRows.length) fail("leadershipExecution requires exactly one assessment per challenge");
  assertUniqueIds(assessments, "challengeId", "leadership assessments");
  for (const assessment of assessments) {
    if (!challengeIds.has(assessment.challengeId)) fail(`leadership assessment references unknown challenge ${assessment.challengeId}`);
    const read = requireEnum(assessment.read, new Set(["proven", "credible_but_unproven", "mixed", "unproven", "concern"]), `leadership assessment ${assessment.challengeId} read`);
    requireEnum(assessment.confidence, EVIDENCE_CONFIDENCE_VALUES, `leadership assessment ${assessment.challengeId} confidence`);
    requireText(assessment.reasoning, `leadership assessment ${assessment.challengeId} reasoning`);
    resolve(assessment.proofPointIds, proofIds, `leadership assessment ${assessment.challengeId} proofPointIds`);
    for (const proofId of assessment.proofPointIds) {
      const proof = proofRows.find((item) => item.proofPointId === proofId);
      if (!proof.challengeIds.includes(assessment.challengeId)) fail(`leadership assessment ${assessment.challengeId} uses unrelated proof ${proofId}`);
    }
    if (read === "proven" && !reportedProofByChallenge.has(assessment.challengeId)) fail(`leadership assessment ${assessment.challengeId} cannot be proven without reported proof`);
    requireText(assessment.risk, `leadership assessment ${assessment.challengeId} risk`);
    const monitoringId = requireText(assessment.monitoringId, `leadership assessment ${assessment.challengeId} monitoringId`);
    if (!leadershipMonitoringIds.has(monitoringId)) fail(`leadership assessment ${assessment.challengeId} references unknown monitoring item`);
    const monitoringItem = leadershipMonitoringRows.find((item) => item.itemId === monitoringId);
    if (!monitoringItem.challengeIds.includes(assessment.challengeId)) fail(`leadership assessment ${assessment.challengeId} monitoring item does not cover that challenge`);
  }
  if (!isRecord(leadership.teamDesign)) fail("leadershipExecution.teamDesign is required");
  for (const field of ["decisionRights", "successionDepth", "incentiveAlignment"]) requireText(leadership.teamDesign[field], `leadership teamDesign ${field}`);
  sourceIds(leadership.teamDesign.sourceIds, "leadership teamDesign sourceIds");
  validateChecks(leadership.checks, "leadershipExecution");
  }

  const summary = snapshot.executiveSummary;
  if (!isRecord(summary)) fail("executiveSummary is required");
  const unknownSummaryKeys = Object.keys(summary).filter((key) => !EXECUTIVE_SUMMARY_KEYS.has(key));
  if (unknownSummaryKeys.length) fail(`Executive Summary may contain references only; unsupported fields: ${unknownSummaryKeys.join(", ")}`);
  const isResearchOnly = snapshot.publication?.mode === "research_only";
  const expectedSummaryVersion = isResearchOnly ? "executive-summary-v2" : "executive-summary-v1";
  const allowedDecisionPaths = isResearchOnly ? EXECUTIVE_DECISION_PATHS_V2 : EXECUTIVE_DECISION_PATHS_V1;
  if (summary.version !== expectedSummaryVersion) fail(`executiveSummary requires version ${expectedSummaryVersion}`);
  if (datePrefix(summary.asOfDate, "executiveSummary.asOfDate") !== analysisDate) fail("executiveSummary as-of date must match the report analysis date");
  const decisionPaths = ids(summary.decisionFieldPaths, "executiveSummary.decisionFieldPaths", { maximum: 7 });
  for (const path of decisionPaths) {
    if (!allowedDecisionPaths.has(path)) fail(`executiveSummary decision path ${path} is not allowed`);
    const value = path.slice(1).split("/").reduce((current, key) => current?.[key], snapshot);
    if (value === undefined || value === null || value === "") fail(`executiveSummary decision path ${path} does not resolve`);
  }
  for (const requiredPath of allowedDecisionPaths) {
    if (!decisionPaths.includes(requiredPath)) fail(`executiveSummary must reference canonical field ${requiredPath}`);
  }
  resolve(summary.contextClaimIds, claims, "executiveSummary.contextClaimIds", { maximum: 2 });
  resolve(summary.gtmTakeawayIds, takeawayIds, "executiveSummary.gtmTakeawayIds", { nonEmpty: Boolean(gtm), maximum: 2 });
  resolve(summary.leadershipChallengeIds, challengeIds, "executiveSummary.leadershipChallengeIds", { nonEmpty: Boolean(leadership), maximum: 2 });
  if (businessTakeaways.size) resolve(summary.businessTakeawayIds, businessTakeaways, "executiveSummary.businessTakeawayIds", { maximum: 2 });
  else ids(summary.businessTakeawayIds, "executiveSummary.businessTakeawayIds", { nonEmpty: false, maximum: 2 });
  const businessMonitoringIds = new Set((snapshot.businessDrivers?.monitoring || []).map((item) => item.itemId));
  const hasMonitoringSurface = businessMonitoringIds.size > 0 || gtmMonitoringIds.size > 0 || leadershipMonitoringIds.size > 0;
  const watchReferences = requireArray(summary.watchReferences, "executiveSummary.watchReferences", { nonEmpty: hasMonitoringSurface });
  if (watchReferences.length > 3) fail("executiveSummary.watchReferences exceeds the 3-item summary limit");
  const watchKeys = new Set();
  const watchMaps = {
    business_monitoring: businessMonitoringIds,
    gtm_monitoring: gtmMonitoringIds,
    leadership_monitoring: leadershipMonitoringIds,
  };
  for (const reference of watchReferences) {
    const kind = requireEnum(reference.kind, new Set(Object.keys(watchMaps)), "executiveSummary watch reference kind");
    const id = requireText(reference.id, "executiveSummary watch reference id");
    const key = `${kind}:${id}`;
    if (watchKeys.has(key)) fail(`executiveSummary watch reference ${key} is duplicated`);
    watchKeys.add(key);
    const legacyMissingBusinessMonitor = !sparseCoverageViews && kind === "business_monitoring" && !snapshot.businessDrivers;
    if (!watchMaps[kind].has(id) && !legacyMissingBusinessMonitor) fail(`executiveSummary watch reference ${key} does not resolve`);
  }
}

function assertLegacyCompatibility(snapshot, expectedTicker) {
  if (!isRecord(snapshot)) fail("legacy report must be an object");
  assertPublicationMetadata(snapshot, "legacy");
  if (!isRecord(snapshot.identity)) fail("legacy report identity is required");
  if (snapshot.identity.ticker !== expectedTicker) fail(`registry key ${expectedTicker} does not match report ticker ${snapshot.identity.ticker}`);
  requireText(snapshot.identity.company, `${expectedTicker} company`);
  requireText(snapshot.identity.analysisDate, `${expectedTicker} analysis date`);
  requireText(snapshot.decision?.recommendation, `${expectedTicker} legacy recommendation`);
  assertSitePresentation(snapshot);
  assertBasicPrivacy(snapshot);
}

export function validatePublishedReport(snapshot, options = {}) {
  const mode = options.mode || "full";
  const expectedTicker = options.expectedTicker || snapshot?.identity?.ticker;
  if (!PUBLICATION_MODES.has(mode)) fail(`unknown publication mode ${mode}`);
  if (!expectedTicker) fail("expected ticker is required");
  if (mode === "legacy") {
    assertLegacyCompatibility(snapshot, expectedTicker);
    return snapshot;
  }
  if (!isRecord(snapshot)) fail("report must be an object");
  assertPublicationMetadata(snapshot, mode);
  const isPreprofitV4 = isPreprofitV4Snapshot(snapshot);
  const isPreprofitV5 = isPreprofitV5Snapshot(snapshot);
  assertSheetAuditBinding(snapshot, { required: mode === "research_only" || isPreprofitV4 || isPreprofitV5 });
  if (snapshot.identity?.ticker !== expectedTicker) fail(`registry key ${expectedTicker} does not match report ticker ${snapshot.identity?.ticker}`);
  const schemaMatch = typeof snapshot.schemaVersion === "string" && snapshot.schemaVersion.match(/^(\d+)\.(\d+)$/);
  const minimumMinor = mode === "research_only" ? 6 : 2;
  if (!schemaMatch || Number(schemaMatch[1]) < 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) < minimumMinor)) {
    fail(`${mode} reports require schema version 1.${minimumMinor} or newer`);
  }
  const analysisDate = datePrefix(snapshot.identity?.analysisDate, "identity.analysisDate");
  requireText(snapshot.identity?.company, "identity.company");
  requireText(snapshot.identity?.question, "identity.question");
  if (!GOOGLE_SHEET_URL.test(snapshot.links?.googleSheet || "")) fail("full reports require a native Google Sheets URL");
  assertPublicationSafeContent(snapshot);
  assertDataQuality(snapshot);
  assertChecks(snapshot);
  assertContextShape(snapshot, analysisDate);
  const sourcesById = assertSources(snapshot, analysisDate);
  assertAnalysisCoverage(snapshot, schemaMatch, sourcesById);
  assertSitePresentation(snapshot);
  if (mode === "research_only") {
    const sparseCoverageViews = Number(schemaMatch[1]) > 1 || (Number(schemaMatch[1]) === 1 && Number(schemaMatch[2]) >= 9);
    if (!sparseCoverageViews && [snapshot.gtmMarket, snapshot.leadershipExecution, snapshot.executiveSummary].some((value) => value === undefined)) {
      fail("research-only reports require GTM & Market, Leadership & Execution, and Executive Summary views");
    }
    if (sparseCoverageViews && snapshot.executiveSummary === undefined) {
      fail("research-only site snapshot schema 1.9+ requires Executive Summary");
    }
    if (snapshot.businessDrivers !== undefined && snapshot.businessDrivers?.modelVersion !== "business-drivers-v2") {
      fail("research-only reports may omit Business Drivers, but a published model must be business-drivers-v2");
    }
    assertResearchOnlyContract(snapshot);
    assertResearchOnlyMarketAnchor(snapshot, analysisDate);
    assertContextIntegrity(snapshot, sourcesById, analysisDate);
    assertBusinessDrivers(snapshot, analysisDate);
    assertAdditiveResearchViews(snapshot, analysisDate);
    return snapshot;
  }
  const finance = assertFinance(snapshot);
  if (isPreprofitV5) assertPreprofitV5Policy(snapshot, finance, sourcesById);
  else if (isPreprofitV4) assertPreprofitV4Policy(snapshot, finance, sourcesById);
  assertDecisionContract(snapshot, finance);
  assertMarketAnchors(snapshot, analysisDate);
  assertContextIntegrity(snapshot, sourcesById, analysisDate);
  assertBusinessDrivers(snapshot, analysisDate);
  assertAdditiveResearchViews(snapshot, analysisDate);
  return snapshot;
}

export function validateReportRegistry(registry, publicationModes) {
  if (!isRecord(registry) || !isRecord(publicationModes)) fail("report registry and publication modes must be objects");
  const tickers = Object.keys(registry).sort();
  const modeTickers = Object.keys(publicationModes).sort();
  if (JSON.stringify(tickers) !== JSON.stringify(modeTickers)) fail("publication-mode manifest must exactly match the report registry");
  for (const ticker of tickers) validatePublishedReport(registry[ticker], { mode: publicationModes[ticker], expectedTicker: ticker });
  return registry;
}

export { DECISION_BRIDGE_TARGETS, MODEL_BRIDGE_TARGETS, assertBasicPrivacy as assertSafeSnapshot };
