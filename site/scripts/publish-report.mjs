import fs from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import {
  assertSafeSnapshot as assertPublicationPrivacy,
  deriveDecisionBridgeIds,
  validatePublishedReport,
} from "../lib/report-validation.mjs";

const siteRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const googleSheetId = (value) => String(value || "").match(/^https:\/\/docs\.google\.com\/spreadsheets\/d\/([^/?#]+)/i)?.[1] || "";
const PREPROFIT_V4_SCHEMA = "scenario-policy-v4";
const PREPROFIT_V4_POLICY_ID = "preprofit_capital_intensive_peer_forward_gp";
const PREPROFIT_V4_METHOD = "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1";
const PREPROFIT_V4_STATUS = "preprofit_capital_intensive_v1_qualified";
const PREPROFIT_V5_SCHEMA = "scenario-policy-v5";
const PREPROFIT_V5_METHOD = "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2";
const PREPROFIT_V5_STATUS = "preprofit_capital_intensive_v2_qualified";

function validateSheetReadbackBinding({ data, ticker, sheetUrl, readback, canonicalResearchSha256 }) {
  const sheetId = googleSheetId(sheetUrl);
  if (!sheetId || readback.spreadsheetId !== sheetId || googleSheetId(readback.spreadsheetUrl) !== sheetId) {
    throw new Error("Sheet readback identity does not match --sheet-url");
  }
  if (readback.ticker !== ticker || readback.runId !== data.runId) throw new Error("Sheet readback ticker/run identity does not match the canonical packet");
  if (readback.nativeGoogleSheet !== true) throw new Error("Sheet readback must verify a native Google Sheet");
  if (readback.canonicalResearchSha256 !== canonicalResearchSha256) throw new Error("Sheet readback canonical hash does not match the published packet bytes");
  const verifiedAt = asText(readback.capturedAt);
  if (!verifiedAt) throw new Error("Sheet readback must include capturedAt");
  return {
    runId: readback.runId,
    canonicalResearchSha256,
    spreadsheetId: sheetId,
    url: readback.spreadsheetUrl,
    verifiedAt,
  };
}

function validateDriverSheetReadbackBinding({ data, ticker, driverModelUrl, readback }) {
  const sheetId = googleSheetId(driverModelUrl);
  if (!sheetId || readback.spreadsheetId !== sheetId || googleSheetId(readback.spreadsheetUrl) !== sheetId) {
    throw new Error("Driver Sheet readback identity does not match the driver-model URL");
  }
  if (readback.ticker !== ticker || readback.runId !== data.runId) throw new Error("Driver Sheet readback ticker/run identity does not match the canonical packet");
  if (readback.nativeGoogleSheet !== true) throw new Error("Driver Sheet readback must verify a native Google Sheet");
  const drivers = data.businessDrivers;
  if (readback.modelSha256 !== drivers?.modelSha256) throw new Error("Driver Sheet readback model hash does not match businessDrivers.modelSha256");
  const verifiedAt = asText(readback.capturedAt);
  if (!verifiedAt) throw new Error("Driver Sheet readback must include capturedAt");
  const sourceWorkbookSha256 = asText(readback.sourceWorkbookSha256);
  if (sourceWorkbookSha256 && !/^[a-f0-9]{64}$/.test(sourceWorkbookSha256)) throw new Error("Driver Sheet readback sourceWorkbookSha256 must be a lowercase SHA-256");
  const legacyBinding = {
    spreadsheetId: sheetId,
    url: readback.spreadsheetUrl,
    verifiedAt,
    modelSha256: readback.modelSha256,
    ...(sourceWorkbookSha256 ? { sourceWorkbookSha256 } : {}),
  };
  const packetVersion = Number.parseFloat(asText(data.packetVersion));
  if (!(Number.isFinite(packetVersion) && packetVersion >= 1.9)) return legacyBinding;

  if (readback.schemaVersion !== "driver-sheet-readback-v2"
    || readback.provider !== "google_sheets"
    || readback.providerAuthenticityProvenByThisTool !== false
    || readback.authorizesResearchRunTransitionByItself !== false) {
    throw new Error("packet 1.9 Driver Sheet readback must preserve the verified external-provider trust boundary");
  }

  const economicModelSha256 = asText(drivers?.economicModelSha256);
  const deliveryBindingSha256 = asText(drivers?.deliveryBindingSha256);
  const deliveryBinding = drivers?.deliveryBinding;
  if (!/^[a-f0-9]{64}$/.test(economicModelSha256) || economicModelSha256 !== drivers?.modelSha256) {
    throw new Error("packet 1.9 Driver Sheet requires economicModelSha256 equal to businessDrivers.modelSha256");
  }
  if (!deliveryBinding || typeof deliveryBinding !== "object" || Array.isArray(deliveryBinding)) {
    throw new Error("packet 1.9 Driver Sheet requires businessDrivers.deliveryBinding");
  }
  const expectedDeliveryKeys = new Set([
    "economicModelSha256", "spreadsheetId", "googleSheetUrl", "verifiedAt", "readbackSha256",
    ...(deliveryBinding.sourceWorkbookSha256 !== undefined ? ["sourceWorkbookSha256"] : []),
  ]);
  const deliveryKeys = Object.keys(deliveryBinding);
  if (deliveryKeys.length !== expectedDeliveryKeys.size || deliveryKeys.some((key) => !expectedDeliveryKeys.has(key))) {
    throw new Error("packet 1.9 businessDrivers.deliveryBinding has unsupported or missing fields");
  }
  const readbackSha256 = asText(readback.responseSha256);
  if (!/^[a-f0-9]{64}$/.test(readbackSha256)) throw new Error("packet 1.9 Driver Sheet readback requires the raw provider response SHA-256");
  if (asText(readback.readbackSha256) !== readbackSha256) {
    throw new Error("packet 1.9 Driver Sheet readback wrapper differs from its raw provider response hash");
  }
  if (deliveryBinding.economicModelSha256 !== economicModelSha256
    || deliveryBinding.spreadsheetId !== sheetId
    || deliveryBinding.googleSheetUrl !== readback.spreadsheetUrl
    || deliveryBinding.verifiedAt !== verifiedAt
    || deliveryBinding.readbackSha256 !== readbackSha256
    || asText(deliveryBinding.sourceWorkbookSha256) !== sourceWorkbookSha256) {
    throw new Error("packet 1.9 businessDrivers.deliveryBinding differs from the verified Driver Sheet readback");
  }
  const calculatedDeliveryHash = createHash("sha256")
    .update(JSON.stringify(canonicalJsonValue(deliveryBinding)), "utf8")
    .digest("hex");
  if (!/^[a-f0-9]{64}$/.test(deliveryBindingSha256) || deliveryBindingSha256 !== calculatedDeliveryHash) {
    throw new Error("packet 1.9 businessDrivers.deliveryBindingSha256 does not recalculate");
  }
  return {
    ...legacyBinding,
    economicModelSha256,
    deliveryBindingSha256,
    readbackSha256,
  };
}

const canonicalJsonValue = (value) => {
  if (Array.isArray(value)) return value.map(canonicalJsonValue);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonicalJsonValue(value[key])]));
  }
  return value;
};

function clonePublicationJson(value, label) {
  const visit = (item, itemPath) => {
    if (item === null || typeof item === "string" || typeof item === "boolean") return item;
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new TypeError(`${itemPath} must contain only finite JSON numbers`);
      return item;
    }
    if (Array.isArray(item)) return item.map((child, index) => visit(child, `${itemPath}.${index}`));
    if (item && typeof item === "object") {
      return Object.fromEntries(Object.entries(item).map(([key, child]) => [key, visit(child, `${itemPath}.${key}`)]));
    }
    throw new TypeError(`${itemPath} is not publication-safe JSON`);
  };
  return visit(value, label);
}

function isPreprofitV4Policy(value) {
  if (isPreprofitV5Policy(value)) return false;
  return value?.schemaVersion === PREPROFIT_V4_SCHEMA
    || value?.methodVersion === PREPROFIT_V4_METHOD;
}

function isPreprofitV5Policy(value) {
  return value?.schemaVersion === PREPROFIT_V5_SCHEMA
    || value?.methodVersion === PREPROFIT_V5_METHOD;
}

function mapPreprofitV4Policy(valuation, { ticker, instrumentId }) {
  const raw = valuation.scenarioPolicy;
  const identity = valuation.policy;
  if (!isPreprofitV4Policy(raw)) {
    if (isPreprofitV4Policy(identity)) throw new Error("valuationModel.policy selects V4 but valuationModel.scenarioPolicy is missing");
    return null;
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("V4 scenario policy must be an object");
  if (raw.schemaVersion !== PREPROFIT_V4_SCHEMA || raw.policyId !== PREPROFIT_V4_POLICY_ID || raw.methodVersion !== PREPROFIT_V4_METHOD) {
    throw new Error("V4 scenario policy identity is incomplete or has drifted");
  }
  if (raw.ticker !== ticker || raw.instrumentId !== instrumentId) throw new Error("V4 scenario policy ticker/instrument identity does not match the canonical packet");
  if (!identity || typeof identity !== "object" || Array.isArray(identity)) throw new Error("V4 valued publication requires valuationModel.policy");
  const expectedIdentity = {
    policySetVersion: "valuation-policy-set-v2",
    policyId: PREPROFIT_V4_POLICY_ID,
    schemaVersion: PREPROFIT_V4_SCHEMA,
    methodVersion: PREPROFIT_V4_METHOD,
    inputSha256: raw.inputSha256,
    targetInputSha256: raw.targetInputSha256,
    targetBlockSha256: raw.targetBlockSha256,
    scenarioPolicySha256: raw.scenarioPolicySha256,
    status: "selected",
  };
  if (JSON.stringify(canonicalJsonValue(identity)) !== JSON.stringify(canonicalJsonValue(expectedIdentity))) {
    throw new Error("valuationModel.policy does not exactly bind the selected V4 scenario policy");
  }
  return {
    scenarioPolicy: clonePublicationJson(raw, "valuationModel.scenarioPolicy"),
    identity: clonePublicationJson(identity, "valuationModel.policy"),
  };
}

function mapPreprofitV5Policy(valuation, { ticker, instrumentId }) {
  const raw = valuation.scenarioPolicy;
  const identity = valuation.policy;
  if (!isPreprofitV5Policy(raw)) {
    if (isPreprofitV5Policy(identity)) throw new Error("valuationModel.policy selects V5 but valuationModel.scenarioPolicy is missing");
    return null;
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("V5 scenario policy must be an object");
  if (raw.schemaVersion !== PREPROFIT_V5_SCHEMA || raw.policyId !== PREPROFIT_V4_POLICY_ID || raw.methodVersion !== PREPROFIT_V5_METHOD) {
    throw new Error("V5 scenario policy identity is incomplete or has drifted");
  }
  if (raw.ticker !== ticker || raw.instrumentId !== instrumentId) throw new Error("V5 scenario policy ticker/instrument identity does not match the canonical packet");
  if (!identity || typeof identity !== "object" || Array.isArray(identity)) throw new Error("V5 valued publication requires valuationModel.policy");
  const expectedIdentity = {
    policySetVersion: "valuation-policy-set-v3",
    policyId: PREPROFIT_V4_POLICY_ID,
    schemaVersion: PREPROFIT_V5_SCHEMA,
    methodVersion: PREPROFIT_V5_METHOD,
    inputSha256: raw.inputSha256,
    targetInputSha256: raw.targetInputSha256,
    targetBlockSha256: raw.targetBlockSha256,
    scenarioPolicySha256: raw.scenarioPolicySha256,
    status: "selected",
  };
  if (JSON.stringify(canonicalJsonValue(identity)) !== JSON.stringify(canonicalJsonValue(expectedIdentity))) {
    throw new Error("valuationModel.policy does not exactly bind the selected V5 scenario policy");
  }
  return {
    scenarioPolicy: clonePublicationJson(raw, "valuationModel.scenarioPolicy"),
    identity: clonePublicationJson(identity, "valuationModel.policy"),
  };
}

function validateValuationEligibilityBinding({ data, ticker, artifactBytes }) {
  const canonicalEligibility = data.valuationModel?.eligibility;
  if (!canonicalEligibility || typeof canonicalEligibility !== "object" || Array.isArray(canonicalEligibility)) {
    throw new Error("research_only publication requires canonical valuationModel.eligibility");
  }
  const bytes = typeof artifactBytes === "string" ? Buffer.from(artifactBytes, "utf8") : Buffer.from(artifactBytes);
  let artifact;
  try {
    artifact = JSON.parse(bytes.toString("utf8"));
  } catch (error) {
    throw new Error(`Valuation eligibility artifact is not valid JSON: ${error.message}`);
  }
  if (!artifact || typeof artifact !== "object" || Array.isArray(artifact)) {
    throw new Error("Valuation eligibility artifact must be a JSON object");
  }
  if (artifact.ticker !== ticker) throw new Error("Valuation eligibility artifact ticker does not match --ticker");
  if (JSON.stringify(canonicalJsonValue(artifact)) !== JSON.stringify(canonicalJsonValue(canonicalEligibility))) {
    throw new Error("Valuation eligibility artifact differs semantically from canonical valuationModel.eligibility");
  }
  return { sha256: createHash("sha256").update(bytes).digest("hex") };
}

function parseArgs(argv) {
  const result = {};
  for (let index = 2; index < argv.length; index += 1) {
    if (!argv[index].startsWith("--")) continue;
    const key = argv[index].slice(2);
    result[key] = argv[index + 1] && !argv[index + 1].startsWith("--") ? argv[++index] : true;
  }
  for (const required of ["ticker", "research-data", "writeback", "inspect", "sheet-url"]) {
    if (!result[required]) throw new Error(`Missing --${required}`);
  }
  result.ticker = String(result.ticker).toUpperCase();
  if (!/^[A-Z0-9.-]{1,12}$/.test(result.ticker)) throw new Error("Invalid ticker");
  result.mode = result.mode || "full";
  if (!["full", "research_only", "legacy"].includes(result.mode)) throw new Error("--mode must be full, research_only, or legacy");
  if (result.benchmark && !/^[A-Z0-9.-]{1,12}$/.test(String(result.benchmark).toUpperCase())) {
    throw new Error("Invalid --benchmark ticker");
  }
  if (result.benchmark) result.benchmark = String(result.benchmark).toUpperCase();
  return result;
}

const asNumber = (value) => {
  if (value === null || value === undefined || (typeof value === "string" && !value.trim())) return null;
  if (typeof value === "object") throw new TypeError("Expected a numeric scalar, received an object");
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
};
const asText = (value) => {
  if (value === null || value === undefined) return "";
  if (!["string", "number", "boolean", "bigint"].includes(typeof value)) {
    throw new TypeError("Expected a text scalar, received an object");
  }
  return String(value);
};
const asBoolean = (value) => {
  if (typeof value === "boolean") return value;
  if (typeof value === "number" && [0, 1].includes(value)) return Boolean(value);
  if (typeof value === "string") {
    const normalized = value.trim().toLowerCase();
    if (["true", "yes", "1"].includes(normalized)) return true;
    if (["false", "no", "0", ""].includes(normalized)) return false;
  }
  if (value === null || value === undefined) return false;
  throw new TypeError(`Expected a boolean scalar, received ${typeof value}`);
};
const publicUrl = (value) => {
  const text = asText(value);
  return /^https:\/\//i.test(text) ? text : null;
};
const asTextArray = (value) => Array.isArray(value)
  ? value.map(asText).map((item) => item.trim()).filter(Boolean)
  : asText(value).trim() ? [asText(value).trim()] : [];
const asCoverageText = (value) => value && typeof value === "object" && !Array.isArray(value)
  ? Object.entries(value).map(([key, item]) => `${key}: ${asText(item)}`).join("; ")
  : asText(value);
const asIdArray = (value) => {
  const values = Array.isArray(value) ? value : asText(value).split(/[,;|\s]+/);
  return [...new Set(values.map(asText).map((item) => item.trim()).filter((item) => /^[A-Za-z0-9._:-]+$/.test(item)))];
};
const asSourceText = (value) => asIdArray(value).join("; ");
const asScalar = (value) => {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value !== "string") throw new TypeError("Expected a string or numeric scalar, received an object");
  return value;
};
const asNumberPair = (value) => {
  if (value === null || value === undefined || value === "") return null;
  if (!Array.isArray(value) || value.length !== 2) throw new TypeError("Expected a two-number price range");
  const pair = value.map(asNumber);
  if (pair.some((item) => item === null)) throw new TypeError("Expected a two-number price range");
  return pair;
};
const ANALYSIS_COVERAGE_KEYS = [
  "financials", "earnings_catalysts", "balance_sheet", "market_landscape", "competition",
  "game_theory", "social_customer_evidence", "business_drivers", "gtm", "leadership",
];
const ANALYSIS_COVERAGE_ITEM_KEYS = [
  "status", "materiality", "rationale", "sourceIds", "knownOmissions", "readerImplication",
];

export function mapAnalysisCoverage(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const rawKeys = Object.keys(raw);
  const missing = ANALYSIS_COVERAGE_KEYS.filter((key) => !rawKeys.includes(key));
  const extras = rawKeys.filter((key) => !ANALYSIS_COVERAGE_KEYS.includes(key));
  if (missing.length || extras.length) {
    throw new Error(`analysisCoverage requires exact families; missing=${missing.join(",") || "none"}, extras=${extras.join(",") || "none"}`);
  }
  return Object.fromEntries(ANALYSIS_COVERAGE_KEYS.map((key) => {
    const item = raw[key];
    if (!item || typeof item !== "object" || Array.isArray(item)) throw new Error(`analysisCoverage.${key} is required`);
    const itemKeys = Object.keys(item);
    const missingItemFields = ANALYSIS_COVERAGE_ITEM_KEYS.filter((field) => !itemKeys.includes(field));
    const extraItemFields = itemKeys.filter((field) => !ANALYSIS_COVERAGE_ITEM_KEYS.includes(field));
    if (missingItemFields.length || extraItemFields.length) {
      throw new Error(`analysisCoverage.${key} requires exact fields; missing=${missingItemFields.join(",") || "none"}, extras=${extraItemFields.join(",") || "none"}`);
    }
    return [key, {
      status: asText(item.status),
      materiality: asText(item.materiality),
      rationale: asText(item.rationale),
      sourceIds: asIdArray(item.sourceIds),
      knownOmissions: asTextArray(item.knownOmissions),
      readerImplication: asText(item.readerImplication),
    }];
  }));
}

function mapSitePresentation(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("--site-presentation must contain a JSON object");
  const profile = asText(raw.profile);
  if (!['library', 'single_ticker_distribution'].includes(profile)) throw new Error("site presentation profile is invalid");
  return {
    profile,
    ...(asText(raw.title).trim() ? { title: asText(raw.title).trim() } : {}),
    ...(asText(raw.subtitle).trim() ? { subtitle: asText(raw.subtitle).trim() } : {}),
    downloads: (raw.downloads || []).map((resource, index) => ({
      id: asText(resource.id),
      label: asText(resource.label),
      url: asText(resource.url),
      kind: asText(resource.kind),
      sha256: asText(resource.sha256),
      _index: index,
    })),
  };
}

async function validateDistributionDownloads(presentation) {
  const downloads = presentation.downloads || [];
  for (const resource of downloads) {
    if (!/^\/downloads\/[A-Za-z0-9][A-Za-z0-9._-]*$/.test(resource.url)) throw new Error(`distribution download ${resource.id || resource._index} must use a safe /downloads/ path`);
    if (!/^[a-f0-9]{64}$/.test(resource.sha256)) throw new Error(`distribution download ${resource.id || resource._index} requires a lowercase SHA-256`);
    const bytes = await fs.readFile(path.join(siteRoot, "public", resource.url));
    if (createHash("sha256").update(bytes).digest("hex") !== resource.sha256) throw new Error(`distribution download ${resource.id || resource._index} differs from its SHA-256 binding`);
    delete resource._index;
  }
  return presentation;
}
const asScenarioId = (value) => {
  const id = asText(value).trim().toLowerCase();
  return ["bear", "base", "bull"].includes(id) ? id : "";
};

function mapContextPayload(data) {
  const packet = data.contextPacket && typeof data.contextPacket === "object" ? data.contextPacket : {};
  const rawMemo = data.contextMemo && typeof data.contextMemo === "object" ? data.contextMemo : packet;
  const rawClaims = Array.isArray(data.contextClaims) ? data.contextClaims : (Array.isArray(packet.claims) ? packet.claims : []);
  const rawBridges = Array.isArray(data.contextBridges) ? data.contextBridges : (Array.isArray(packet.proposedBridges) ? packet.proposedBridges : []);
  const hasMemo = Boolean(data.contextMemo || packet.metadata || packet.framing);
  const hasContext = hasMemo || rawClaims.length > 0 || rawBridges.length > 0;
  if (!hasContext) return null;

  const memo = hasMemo ? {
    metadata: {
      ticker: asText(rawMemo.metadata?.ticker || data.ticker),
      company: asText(rawMemo.metadata?.company || data.company),
      asOfDate: asText(rawMemo.metadata?.asOfDate || data.researchDate),
      generatedAt: asText(rawMemo.metadata?.generatedAt || data.generatedAt),
      scope: asText(rawMemo.metadata?.scope || "full"),
      readingMinutes: asNumber(rawMemo.metadata?.readingMinutes),
      decisionQuestion: asText(rawMemo.metadata?.decisionQuestion || data.userQuestion),
      horizon: asText(rawMemo.metadata?.horizon || data.decision?.timeHorizon),
    },
    framing: {
      centralQuestion: asText(rawMemo.framing?.centralQuestion),
      oneSentenceArc: asText(rawMemo.framing?.oneSentenceArc),
      whyNow: asText(rawMemo.framing?.whyNow),
      readerPrerequisites: asTextArray(rawMemo.framing?.readerPrerequisites),
    },
    eras: (rawMemo.eras || []).map((era, index) => ({
      id: asText(era.id || `era-${index + 1}`),
      order: asNumber(era.order) ?? index + 1,
      period: asText(era.period),
      title: asText(era.title),
      tension: asText(era.tension),
      decision: asText(era.decision),
      consequence: asText(era.consequence),
      capabilityBuilt: asText(era.capabilityBuilt),
      legacyToday: asText(era.legacyToday),
      investmentReadThrough: asText(era.investmentReadThrough),
      narrativeBlocks: (era.narrativeBlocks || []).map((block) => ({
        kind: ["fact", "interpretation", "open_question"].includes(block.kind) ? block.kind : "interpretation",
        text: asText(block.text),
        sourceIds: asIdArray(block.sourceIds),
      })),
      sourceIds: asIdArray(era.sourceIds),
    })),
    businessMachine: {
      customerPromise: asText(rawMemo.businessMachine?.customerPromise),
      valueChainPosition: asText(rawMemo.businessMachine?.valueChainPosition),
      revenueEngine: asText(rawMemo.businessMachine?.revenueEngine),
      costEngine: asText(rawMemo.businessMachine?.costEngine),
      reinvestmentLoop: asText(rawMemo.businessMachine?.reinvestmentLoop),
      bottlenecks: asTextArray(rawMemo.businessMachine?.bottlenecks),
      stakeholderIncentives: asTextArray(rawMemo.businessMachine?.stakeholderIncentives),
      sourceIds: asIdArray(rawMemo.businessMachine?.sourceIds),
      valueChainSteps: (rawMemo.businessMachine?.valueChainSteps || []).map((step) => ({
        stage: asText(step.stage), role: asText(step.role), economics: asText(step.economics), sourceIds: asIdArray(step.sourceIds),
      })),
    },
    powerFormation: (rawMemo.powerFormation || []).map((row) => ({
      id: asText(row.id), capabilityOrConstraint: asText(row.capabilityOrConstraint), formedInEra: asText(row.formedInEra),
      mechanism: asText(row.mechanism), evidence: asText(row.evidence), erosionRisk: asText(row.erosionRisk),
      sourceIds: asIdArray(row.sourceIds), confidence: asText(row.confidence),
    })),
    mistakesAndCounterfactuals: (rawMemo.mistakesAndCounterfactuals || []).map((row) => ({
      id: asText(row.id), event: asText(row.event), actualChoice: asText(row.actualChoice), alternative: asText(row.alternative),
      consequence: asText(row.consequence), lesson: asText(row.lesson), sourceIds: asIdArray(row.sourceIds), confidence: asText(row.confidence),
    })),
    currentChapter: {
      title: asText(rawMemo.currentChapter?.title), whatIsNew: asText(rawMemo.currentChapter?.whatIsNew),
      whatRhymes: asText(rawMemo.currentChapter?.whatRhymes), evidenceWindow: asText(rawMemo.currentChapter?.evidenceWindow),
      sourceIds: asIdArray(rawMemo.currentChapter?.sourceIds), confidence: asText(rawMemo.currentChapter?.confidence),
    },
    unresolvedQuestions: (rawMemo.unresolvedQuestions || []).map((row) => typeof row === "string"
      ? { question: row, whyItMatters: "", reviewTrigger: "", sourceIds: [] }
      : { question: asText(row.question), whyItMatters: asText(row.whyItMatters), reviewTrigger: asText(row.reviewTrigger), sourceIds: asIdArray(row.sourceIds) }),
    whatHistoryChanges: asTextArray(rawMemo.whatHistoryChanges).length
      ? asTextArray(rawMemo.whatHistoryChanges)
      : rawBridges.filter((row) => ["applied", "proposed"].includes(asText(row.validationStatus || row.underwritingStatus || row.status)))
        .map((row) => `${asText(row.target)}: ${asText(row.rationale || row.mechanism)}`).filter(Boolean),
    whatHistoryDoesNotChange: asTextArray(rawMemo.whatHistoryDoesNotChange).length
      ? asTextArray(rawMemo.whatHistoryDoesNotChange)
      : ["Historical context does not independently change scenario probabilities, target prices, recommendation, position size, or technical levels without separately cited current evidence."],
    quality: {
      status: asText(rawMemo.quality?.status || rawMemo.quality?.dataQuality),
      completeness: rawMemo.quality?.completeness !== undefined
        ? asText(rawMemo.quality.completeness)
        : asCoverageText(rawMemo.quality?.sourceCoverage),
      limitations: asTextArray(rawMemo.quality?.limitations || rawMemo.quality?.knownLimitations),
    },
  } : null;

  const claims = rawClaims.map((row) => ({
    claimId: asText(row.claimId), claim: asText(row.claim), class: asText(row.class), epistemicStatus: asText(row.epistemicStatus || row.status),
    direction: asText(row.direction), horizon: asText(row.horizon), sourceIds: asIdArray(row.sourceIds),
    primarySourceIds: asIdArray(row.primarySourceIds), counterEvidence: asText(row.counterEvidence), falsifier: asText(row.falsifier),
    confidence: asText(row.confidence), reviewTrigger: asText(row.reviewTrigger),
  }));
  const bridges = rawBridges.map((row) => ({
    bridgeId: asText(row.bridgeId), claimId: asText(row.claimId), destination: asText(row.destination), target: asText(row.target),
    scenario: asText(row.scenario) || null, baselineValue: asScalar(row.baselineValue), proposedValue: asScalar(row.proposedValue),
    unit: asText(row.unit), status: asText(row.validationStatus || row.underwritingStatus || row.status),
    mechanism: asText(row.mechanism), rationale: asText(row.rationale),
    confidence: asText(row.confidence), lastReviewed: asText(row.lastReviewed), counterEvidence: asText(row.counterEvidence),
    falsifier: asText(row.falsifier), doubleCountGroup: asText(row.doubleCountGroup),
  }));
  return { memo, claims, bridges };
}

function mapBusinessDriversV2Payload(data, raw) {
  const mapSourceLinked = (row) => ({
    sourceIds: asIdArray(row?.sourceIds),
    driverIds: asIdArray(row?.driverIds),
  });
  return {
    modelVersion: "business-drivers-v2",
    modelSha256: asText(raw.modelSha256),
    ...(raw.economicModelSha256 !== undefined ? { economicModelSha256: asText(raw.economicModelSha256) } : {}),
    ...(raw.deliveryBindingSha256 !== undefined ? { deliveryBindingSha256: asText(raw.deliveryBindingSha256) } : {}),
    ...(raw.deliveryBinding !== undefined ? {
      deliveryBinding: {
        economicModelSha256: asText(raw.deliveryBinding?.economicModelSha256),
        spreadsheetId: asText(raw.deliveryBinding?.spreadsheetId),
        googleSheetUrl: asText(raw.deliveryBinding?.googleSheetUrl),
        verifiedAt: asText(raw.deliveryBinding?.verifiedAt),
        readbackSha256: asText(raw.deliveryBinding?.readbackSha256),
        ...(raw.deliveryBinding?.sourceWorkbookSha256 !== undefined ? { sourceWorkbookSha256: asText(raw.deliveryBinding.sourceWorkbookSha256) } : {}),
      },
    } : {}),
    ...(raw.googleSheetUrl !== undefined ? { googleSheetUrl: asText(raw.googleSheetUrl) } : {}),
    modelAsOfDate: asText(raw.modelAsOfDate),
    decisionAsOfDate: asText(raw.decisionAsOfDate || data.researchDate),
    modelStatus: asText(raw.modelStatus),
    dataQuality: asText(raw.dataQuality),
    headline: asText(raw.headline),
    summary: asText(raw.summary),
    evidenceBoundary: asText(raw.evidenceBoundary),
    archetype: {
      primary: asText(raw.archetype?.primary),
      secondary: asTextArray(raw.archetype?.secondary),
      rationale: asText(raw.archetype?.rationale),
    },
    forecastPeriods: asTextArray(raw.forecastPeriods),
    decisionIntegration: {
      status: asText(raw.decisionIntegration?.status),
      explanation: asText(raw.decisionIntegration?.explanation),
      nextAction: asText(raw.decisionIntegration?.nextAction),
      informs: asTextArray(raw.decisionIntegration?.informs),
      doesNotChange: asTextArray(raw.decisionIntegration?.doesNotChange),
      inputBindings: (Array.isArray(raw.decisionIntegration?.inputBindings) ? raw.decisionIntegration.inputBindings : []).map((binding) => ({
        role: asText(binding.role),
        driverMetricId: asText(binding.driverMetricId),
        driverPeriod: asText(binding.driverPeriod),
        driverValue: asNumber(binding.driverValue),
        valuationPath: asText(binding.valuationPath),
        valuationValue: asNumber(binding.valuationValue),
        unit: asText(binding.unit),
      })),
    },
    modules: (Array.isArray(raw.modules) ? raw.modules : []).map((module) => ({
      moduleId: asText(module.moduleId),
      lens: asText(module.lens),
      label: asText(module.label),
      status: asText(module.status),
      rationale: asText(module.rationale),
      driverIds: asIdArray(module.driverIds),
      kpiIds: asIdArray(module.kpiIds),
      sourceIds: asIdArray(module.sourceIds),
    })),
    drivers: (Array.isArray(raw.drivers) ? raw.drivers : []).map((driver) => ({
      driverId: asText(driver.driverId),
      moduleId: asText(driver.moduleId),
      label: asText(driver.label),
      mechanism: asText(driver.mechanism),
      evidenceClass: asText(driver.evidenceClass),
      baseAssumption: asText(driver.baseAssumption),
      sensitivity: asText(driver.sensitivity),
      investmentImplication: asText(driver.investmentImplication),
      sourceIds: asIdArray(driver.sourceIds),
      contextClaimIds: asIdArray(driver.contextClaimIds),
      decisionBridgeIds: asIdArray(driver.decisionBridgeIds),
    })),
    kpis: (Array.isArray(raw.kpis) ? raw.kpis : []).map((metric) => ({
      metricId: asText(metric.metricId),
      moduleId: asText(metric.moduleId),
      label: asText(metric.label),
      period: asText(metric.period),
      value: asNumber(metric.value),
      unit: asText(metric.unit),
      evidenceClass: asText(metric.evidenceClass),
      formula: asText(metric.formula),
      interpretation: asText(metric.interpretation),
      ...(metric.definition !== undefined ? { definition: asText(metric.definition) } : {}),
      ...(metric.benchmarkComparability !== undefined ? { benchmarkComparability: asText(metric.benchmarkComparability) } : {}),
      sourceIds: asIdArray(metric.sourceIds),
    })),
    forecastSeries: (Array.isArray(raw.forecastSeries) ? raw.forecastSeries : []).map((series) => ({
      metricId: asText(series.metricId),
      label: asText(series.label),
      unit: asText(series.unit),
      values: (Array.isArray(series.values) ? series.values : []).map(asNumber),
      evidenceClass: asText(series.evidenceClass),
      sourceIds: asIdArray(series.sourceIds),
      aggregationRole: asText(series.aggregationRole),
      ...(series.decisionRole !== undefined ? { decisionRole: asText(series.decisionRole) } : {}),
      ...(series.reconciliationGroupId !== undefined ? { reconciliationGroupId: asText(series.reconciliationGroupId) } : {}),
    })),
    reconciliations: (Array.isArray(raw.reconciliations) ? raw.reconciliations : []).map((group) => ({
      groupId: asText(group.groupId),
      ...(group.parentMetricId !== undefined ? { parentMetricId: asText(group.parentMetricId) } : {}),
      ...(group.componentMetricIds !== undefined ? { componentMetricIds: asIdArray(group.componentMetricIds) } : {}),
      relationship: asText(group.relationship),
      ...(group.transferMetricId !== undefined ? { transferMetricId: asText(group.transferMetricId) } : {}),
      ...(group.sourceMetricId !== undefined ? { sourceMetricId: asText(group.sourceMetricId) } : {}),
      ...(group.destinationMetricId !== undefined ? { destinationMetricId: asText(group.destinationMetricId) } : {}),
      ...(group.netZero !== undefined ? { netZero: asBoolean(group.netZero) } : {}),
      tolerance: asNumber(group.tolerance),
    })),
    scenarios: (Array.isArray(raw.scenarios) ? raw.scenarios : []).map((scenario) => ({
      id: asScenarioId(scenario.id),
      ...(scenario.probability !== undefined ? { probability: asNumber(scenario.probability) } : {}),
      outputs: (Array.isArray(scenario.outputs) ? scenario.outputs : []).map((output) => ({
        metricId: asText(output.metricId),
        period: asText(output.period),
        value: asNumber(output.value),
      })),
      interpretation: asText(scenario.interpretation),
    })),
    sensitivities: (Array.isArray(raw.sensitivities) ? raw.sensitivities : []).map((sensitivity) => ({
      sensitivityId: asText(sensitivity.sensitivityId),
      label: asText(sensitivity.label),
      change: asText(sensitivity.change),
      impact: asText(sensitivity.impact),
      ...mapSourceLinked(sensitivity),
    })),
    monitoring: (Array.isArray(raw.monitoring) ? raw.monitoring : []).map((item) => ({
      itemId: asText(item.itemId),
      observable: asText(item.observable),
      threshold: asText(item.threshold),
      investmentImpact: asText(item.investmentImpact),
      ...mapSourceLinked(item),
    })),
    holdout: {
      disposition: asText(raw.holdout?.disposition),
      vintageId: asText(raw.holdout?.vintageId),
      ...(raw.holdout?.cutoffDate !== undefined ? { cutoffDate: asText(raw.holdout.cutoffDate) } : {}),
      ...(raw.holdout?.frozenAt !== undefined ? { frozenAt: asText(raw.holdout.frozenAt) } : {}),
      ...(raw.holdout?.forecastArtifactSha256 !== undefined ? { forecastArtifactSha256: asText(raw.holdout.forecastArtifactSha256) } : {}),
      validationClaim: asText(raw.holdout?.validationClaim),
      ...(raw.holdout?.unit !== undefined ? { unit: asText(raw.holdout.unit) } : {}),
      forecastSourceIds: asIdArray(raw.holdout?.forecastSourceIds),
      actualSourceIds: asIdArray(raw.holdout?.actualSourceIds),
      rows: (Array.isArray(raw.holdout?.rows) ? raw.holdout.rows : []).map((row) => ({
        metricId: asText(row.metricId),
        label: asText(row.label),
        forecast: asNumber(row.forecast),
        actual: asNumber(row.actual),
        error: asNumber(row.error),
        errorPct: asNumber(row.errorPct),
        forecastSourceIds: asIdArray(row.forecastSourceIds),
        actualSourceIds: asIdArray(row.actualSourceIds),
      })),
      ...(raw.holdout && Object.prototype.hasOwnProperty.call(raw.holdout, "metrics") ? {
        metrics: raw.holdout.metrics === null ? null : {
          totalForecast: asNumber(raw.holdout.metrics.totalForecast),
          totalActual: asNumber(raw.holdout.metrics.totalActual),
          totalErrorPct: asNumber(raw.holdout.metrics.totalErrorPct),
          componentWape: asNumber(raw.holdout.metrics.componentWape),
          offsettingErrorGap: asNumber(raw.holdout.metrics.offsettingErrorGap),
        },
      } : {}),
      caveats: asTextArray(raw.holdout?.caveats),
    },
    integratedTakeaways: (Array.isArray(raw.integratedTakeaways) ? raw.integratedTakeaways : []).map((takeaway) => ({
      takeawayId: asText(takeaway.takeawayId),
      headline: asText(takeaway.headline),
      finding: asText(takeaway.finding),
      investmentImplication: asText(takeaway.investmentImplication),
      evidenceClass: asText(takeaway.evidenceClass),
      driverIds: asIdArray(takeaway.driverIds),
      contextClaimIds: asIdArray(takeaway.contextClaimIds),
      decisionBridgeIds: asIdArray(takeaway.decisionBridgeIds),
      sourceIds: asIdArray(takeaway.sourceIds),
    })),
    investmentHandoff: {
      headlineMetrics: (Array.isArray(raw.investmentHandoff?.headlineMetrics) ? raw.investmentHandoff.headlineMetrics : []).map((metric) => ({
        metricId: asText(metric.metricId),
        label: asText(metric.label),
        value: asNumber(metric.value),
        unit: asText(metric.unit),
        period: asText(metric.period),
        interpretation: asText(metric.interpretation),
      })),
      boundary: {
        headline: asText(raw.investmentHandoff?.boundary?.headline),
        detail: asText(raw.investmentHandoff?.boundary?.detail),
        investmentImplication: asText(raw.investmentHandoff?.boundary?.investmentImplication),
        sourceIds: asIdArray(raw.investmentHandoff?.boundary?.sourceIds),
        driverIds: asIdArray(raw.investmentHandoff?.boundary?.driverIds),
        contextClaimIds: asIdArray(raw.investmentHandoff?.boundary?.contextClaimIds),
        decisionBridgeIds: asIdArray(raw.investmentHandoff?.boundary?.decisionBridgeIds),
      },
    },
    checks: (Array.isArray(raw.checks) ? raw.checks : []).map((check) => ({
      check: asText(check.check), status: asText(check.status), detail: asText(check.detail),
    })),
  };
}

function mapBusinessDriversPayload(data) {
  const raw = data.businessDrivers;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  if (raw.modelVersion === "business-drivers-v2") return mapBusinessDriversV2Payload(data, raw);
  const mapForecastRows = (rows) => (Array.isArray(rows) ? rows : []).map((row) => ({
    metricId: asText(row.metricId),
    driverId: asText(row.driverId),
    label: asText(row.label),
    values: (Array.isArray(row.values) ? row.values : []).map(asNumber),
    evidenceClass: asText(row.evidenceClass),
    sourceIds: asIdArray(row.sourceIds),
  }));
  const hasDetailExtension = [
    raw.driverDetailVersion,
    raw.driverKpiSections,
    raw.backtest,
    raw.integratedTakeaways,
  ].some((value) => value !== undefined);
  const detailExtension = hasDetailExtension ? {
    driverDetailVersion: asText(raw.driverDetailVersion),
    driverKpiSections: (Array.isArray(raw.driverKpiSections) ? raw.driverKpiSections : []).map((section) => ({
      sectionId: asText(section.sectionId),
      title: asText(section.title),
      summary: asText(section.summary),
      driverIds: asIdArray(section.driverIds),
      metrics: (Array.isArray(section.metrics) ? section.metrics : []).map((metric) => ({
        metricId: asText(metric.metricId),
        label: asText(metric.label),
        period: asText(metric.period),
        value: asNumber(metric.value),
        ...(metric.endPeriod !== undefined ? { endPeriod: asText(metric.endPeriod) } : {}),
        ...(metric.endValue !== undefined ? { endValue: asNumber(metric.endValue) } : {}),
        unit: asText(metric.unit),
        evidenceClass: asText(metric.evidenceClass),
        formula: asText(metric.formula),
        interpretation: asText(metric.interpretation),
        sourceIds: asIdArray(metric.sourceIds),
      })),
    })),
    backtest: raw.backtest && typeof raw.backtest === "object" && !Array.isArray(raw.backtest) ? {
      methodVersion: asText(raw.backtest.methodVersion),
      cutoffDate: asText(raw.backtest.cutoffDate),
      forecastPeriod: asText(raw.backtest.forecastPeriod),
      status: asText(raw.backtest.status),
      verdict: asText(raw.backtest.verdict),
      reconstruction: asText(raw.backtest.reconstruction),
      unit: asText(raw.backtest.unit),
      forecastSourceIds: asIdArray(raw.backtest.forecastSourceIds),
      actualSourceIds: asIdArray(raw.backtest.actualSourceIds),
      rows: (Array.isArray(raw.backtest.rows) ? raw.backtest.rows : []).map((row) => ({
        metricId: asText(row.metricId),
        label: asText(row.label),
        forecast: asNumber(row.forecast),
        actual: asNumber(row.actual),
        error: asNumber(row.error),
        errorPct: asNumber(row.errorPct),
        method: asText(row.method),
        sourceIds: asIdArray(row.sourceIds),
      })),
      metrics: {
        totalForecast: asNumber(raw.backtest.metrics?.totalForecast),
        totalActual: asNumber(raw.backtest.metrics?.totalActual),
        totalErrorPct: asNumber(raw.backtest.metrics?.totalErrorPct),
        componentWape: asNumber(raw.backtest.metrics?.componentWape),
        subscriptionGtmForecast: asNumber(raw.backtest.metrics?.subscriptionGtmForecast),
        subscriptionGtmActual: asNumber(raw.backtest.metrics?.subscriptionGtmActual),
        subscriptionGtmErrorPct: asNumber(raw.backtest.metrics?.subscriptionGtmErrorPct),
      },
      leakageControls: asTextArray(raw.backtest.leakageControls),
      caveats: asTextArray(raw.backtest.caveats),
    } : null,
    integratedTakeaways: (Array.isArray(raw.integratedTakeaways) ? raw.integratedTakeaways : []).map((takeaway) => ({
      takeawayId: asText(takeaway.takeawayId),
      headline: asText(takeaway.headline),
      finding: asText(takeaway.finding),
      investmentImplication: asText(takeaway.investmentImplication),
      evidenceClass: asText(takeaway.evidenceClass),
      driverIds: asIdArray(takeaway.driverIds),
      contextClaimIds: asIdArray(takeaway.contextClaimIds),
      decisionBridgeIds: asIdArray(takeaway.decisionBridgeIds),
      sourceIds: asIdArray(takeaway.sourceIds),
    })),
  } : {};
  return {
    modelVersion: asText(raw.modelVersion),
    ...detailExtension,
    modelSha256: asText(raw.modelSha256),
    modelAsOfDate: asText(raw.modelAsOfDate),
    decisionAsOfDate: asText(raw.decisionAsOfDate || data.researchDate),
    modelStatus: asText(raw.modelStatus),
    dataQuality: asText(raw.dataQuality),
    headline: asText(raw.headline),
    summary: asText(raw.summary),
    evidenceBoundary: asText(raw.evidenceBoundary),
    decisionIntegration: {
      status: asText(raw.decisionIntegration?.status),
      explanation: asText(raw.decisionIntegration?.explanation),
      nextAction: asText(raw.decisionIntegration?.nextAction),
    },
    forecastPeriods: asTextArray(raw.forecastPeriods),
    revenueForecast: {
      unit: asText(raw.revenueForecast?.unit),
      rows: mapForecastRows(raw.revenueForecast?.rows),
    },
    solutionVerticals: {
      unit: asText(raw.solutionVerticals?.unit),
      rows: mapForecastRows(raw.solutionVerticals?.rows),
    },
    unitEconomics: {
      period: asText(raw.unitEconomics?.period),
      metrics: (raw.unitEconomics?.metrics || []).map((row) => ({
        metricId: asText(row.metricId), label: asText(row.label), value: asNumber(row.value), unit: asText(row.unit),
        evidenceClass: asText(row.evidenceClass), interpretation: asText(row.interpretation),
      })),
      benchmarks: (raw.unitEconomics?.benchmarks || []).map((row) => ({
        label: asText(row.label), value: asNumber(row.value), unit: asText(row.unit), comparison: asText(row.comparison),
        sourceIds: asIdArray(row.sourceIds),
      })),
      allocationSensitivity: (raw.unitEconomics?.allocationSensitivity || []).map((row) => ({
        allocation: asNumber(row.allocation), ltvCac: asNumber(row.ltvCac), paybackMonths: asNumber(row.paybackMonths),
      })),
    },
    scenarios: (raw.scenarios || []).map((row) => ({
      id: asScenarioId(row.id), revenueFY27: asNumber(row.revenueFY27), revenueFY31: asNumber(row.revenueFY31),
      cagrFY26ToFY31: asNumber(row.cagrFY26ToFY31), cacFY27: asNumber(row.cacFY27), ltvCacFY27: asNumber(row.ltvCacFY27),
      productiveRepsFY27: asNumber(row.productiveRepsFY27), bookingsPerRepFY27: asNumber(row.bookingsPerRepFY27),
      interpretation: asText(row.interpretation),
    })),
    drivers: (raw.drivers || []).map((row) => ({
      driverId: asText(row.driverId), category: asText(row.category), label: asText(row.label), mechanism: asText(row.mechanism),
      evidenceClass: asText(row.evidenceClass), baseAssumption: asText(row.baseAssumption), sensitivity: asText(row.sensitivity),
      investmentImplication: asText(row.investmentImplication), sourceIds: asIdArray(row.sourceIds),
      contextClaimIds: asIdArray(row.contextClaimIds), decisionBridgeIds: asIdArray(row.decisionBridgeIds),
    })),
    monitoring: (raw.monitoring || []).map((row) => ({
      itemId: asText(row.itemId), observable: asText(row.observable), threshold: asText(row.threshold),
      investmentImpact: asText(row.investmentImpact), driverIds: asIdArray(row.driverIds), sourceIds: asIdArray(row.sourceIds),
    })),
    checks: (raw.checks || []).map((row) => ({
      check: asText(row.check), status: asText(row.status), detail: asText(row.detail),
    })),
  };
}

function mapGtmMarketPayload(data) {
  const raw = data.gtmMarket;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const sourceLinked = (row) => ({
    sourceIds: asIdArray(row?.sourceIds),
    contextClaimIds: asIdArray(row?.contextClaimIds),
    businessDriverIds: asIdArray(row?.businessDriverIds),
  });
  return {
    version: asText(raw.version),
    asOfDate: asText(raw.asOfDate || data.researchDate),
    dataQuality: asText(raw.dataQuality),
    headline: asText(raw.headline),
    summary: asText(raw.summary),
    evidenceBoundary: asText(raw.evidenceBoundary),
    customerSegments: (Array.isArray(raw.customerSegments) ? raw.customerSegments : []).map((segment) => ({
      segmentId: asText(segment.segmentId),
      label: asText(segment.label),
      definition: asText(segment.definition),
      needs: asTextArray(segment.needs),
      economicProfile: asText(segment.economicProfile),
      buyingMotion: asText(segment.buyingMotion),
      ...sourceLinked(segment),
    })),
    userSegments: (Array.isArray(raw.userSegments) ? raw.userSegments : []).map((segment) => ({
      userSegmentId: asText(segment.userSegmentId),
      label: asText(segment.label),
      jobToBeDone: asText(segment.jobToBeDone),
      adoptionTrigger: asText(segment.adoptionTrigger),
      usagePattern: asText(segment.usagePattern),
      influence: asText(segment.influence),
      segmentIds: asIdArray(segment.segmentIds),
      ...sourceLinked(segment),
    })),
    buyerProfiles: (Array.isArray(raw.buyerProfiles) ? raw.buyerProfiles : []).map((buyer) => ({
      buyerId: asText(buyer.buyerId),
      label: asText(buyer.label),
      role: asText(buyer.role),
      budgetOwnership: asText(buyer.budgetOwnership),
      priorities: asTextArray(buyer.priorities),
      objections: asTextArray(buyer.objections),
      purchaseCriteria: asTextArray(buyer.purchaseCriteria),
      approvalPath: asText(buyer.approvalPath),
      segmentIds: asIdArray(buyer.segmentIds),
      ...sourceLinked(buyer),
    })),
    motions: (Array.isArray(raw.motions) ? raw.motions : []).map((motion) => ({
      motionId: asText(motion.motionId),
      label: asText(motion.label),
      entryPoint: asText(motion.entryPoint),
      conversionPath: asText(motion.conversionPath),
      salesAssistance: asText(motion.salesAssistance),
      pricingPackaging: asText(motion.pricingPackaging),
      successMeasure: asText(motion.successMeasure),
      segmentIds: asIdArray(motion.segmentIds),
      userSegmentIds: asIdArray(motion.userSegmentIds),
      buyerIds: asIdArray(motion.buyerIds),
      businessDriverIds: asIdArray(motion.businessDriverIds),
      sourceIds: asIdArray(motion.sourceIds),
    })),
    marketResearch: {
      categoryDefinition: asText(raw.marketResearch?.categoryDefinition),
      sizingStatus: asText(raw.marketResearch?.sizingStatus),
      sizing: (Array.isArray(raw.marketResearch?.sizing) ? raw.marketResearch.sizing : []).map((item) => ({
        sizingId: asText(item.sizingId),
        label: asText(item.label),
        value: asNumber(item.value),
        unit: asText(item.unit),
        period: asText(item.period),
        method: asText(item.method),
        evidenceClass: asText(item.evidenceClass),
        sourceIds: asIdArray(item.sourceIds),
      })),
      categoryDynamics: (Array.isArray(raw.marketResearch?.categoryDynamics) ? raw.marketResearch.categoryDynamics : []).map((item) => ({
        dynamicId: asText(item.dynamicId),
        observation: asText(item.observation),
        implication: asText(item.implication),
        sourceIds: asIdArray(item.sourceIds),
      })),
      sourceIds: asIdArray(raw.marketResearch?.sourceIds),
    },
    competitiveAlternatives: (Array.isArray(raw.competitiveAlternatives) ? raw.competitiveAlternatives : []).map((item) => ({
      alternativeId: asText(item.alternativeId),
      label: asText(item.label),
      type: asText(item.type),
      segmentIds: asIdArray(item.segmentIds),
      whyChosen: asText(item.whyChosen),
      companyAdvantage: asText(item.companyAdvantage),
      companyWeakness: asText(item.companyWeakness),
      monitor: asText(item.monitor),
      sourceIds: asIdArray(item.sourceIds),
    })),
    sentiment: {
      asOfDate: asText(raw.sentiment?.asOfDate || raw.asOfDate || data.researchDate),
      methodology: asText(raw.sentiment?.methodology),
      sampleDescription: asText(raw.sentiment?.sampleDescription),
      limitations: asTextArray(raw.sentiment?.limitations),
      observations: (Array.isArray(raw.sentiment?.observations) ? raw.sentiment.observations : []).map((item) => ({
        signalId: asText(item.signalId),
        channel: asText(item.channel),
        cohort: asText(item.cohort),
        signal: asText(item.signal),
        direction: asText(item.direction),
        weight: asText(item.weight),
        sourceIds: asIdArray(item.sourceIds),
      })),
    },
    integratedTakeaways: (Array.isArray(raw.integratedTakeaways) ? raw.integratedTakeaways : []).map((item) => ({
      takeawayId: asText(item.takeawayId),
      headline: asText(item.headline),
      finding: asText(item.finding),
      investmentImplication: asText(item.investmentImplication),
      segmentIds: asIdArray(item.segmentIds),
      userSegmentIds: asIdArray(item.userSegmentIds),
      buyerIds: asIdArray(item.buyerIds),
      motionIds: asIdArray(item.motionIds),
      contextClaimIds: asIdArray(item.contextClaimIds),
      businessDriverIds: asIdArray(item.businessDriverIds),
      decisionBridgeIds: asIdArray(item.decisionBridgeIds),
      sourceIds: asIdArray(item.sourceIds),
    })),
    monitoring: (Array.isArray(raw.monitoring) ? raw.monitoring : []).map((item) => ({
      itemId: asText(item.itemId),
      observable: asText(item.observable),
      threshold: asText(item.threshold),
      investmentImpact: asText(item.investmentImpact),
      takeawayIds: asIdArray(item.takeawayIds),
      sourceIds: asIdArray(item.sourceIds),
    })),
    checks: (Array.isArray(raw.checks) ? raw.checks : []).map((check) => ({
      check: asText(check.check), status: asText(check.status), detail: asText(check.detail),
    })),
  };
}

function mapLeadershipExecutionPayload(data) {
  const raw = data.leadershipExecution;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  return {
    version: asText(raw.version),
    asOfDate: asText(raw.asOfDate || data.researchDate),
    dataQuality: asText(raw.dataQuality),
    headline: asText(raw.headline),
    summary: asText(raw.summary),
    evidenceBoundary: asText(raw.evidenceBoundary),
    executives: (Array.isArray(raw.executives) ? raw.executives : []).map((executive) => ({
      executiveId: asText(executive.executiveId),
      name: asText(executive.name),
      role: asText(executive.role),
      roleStartDate: asText(executive.roleStartDate),
      roleDateBasis: asText(executive.roleDateBasis),
      mandate: asText(executive.mandate),
      sourceIds: asIdArray(executive.sourceIds),
    })),
    challenges: (Array.isArray(raw.challenges) ? raw.challenges : []).map((challenge) => ({
      challengeId: asText(challenge.challengeId),
      label: asText(challenge.label),
      whyItMatters: asText(challenge.whyItMatters),
      requiredCapabilities: asTextArray(challenge.requiredCapabilities),
      contextClaimIds: asIdArray(challenge.contextClaimIds),
      businessDriverIds: asIdArray(challenge.businessDriverIds),
      gtmTakeawayIds: asIdArray(challenge.gtmTakeawayIds),
      decisionBridgeIds: asIdArray(challenge.decisionBridgeIds),
    })),
    proofPoints: (Array.isArray(raw.proofPoints) ? raw.proofPoints : []).map((proof) => ({
      proofPointId: asText(proof.proofPointId),
      executiveIds: asIdArray(proof.executiveIds),
      challengeIds: asIdArray(proof.challengeIds),
      period: asText(proof.period),
      action: asText(proof.action),
      outcome: asText(proof.outcome),
      evidenceClass: asText(proof.evidenceClass),
      counterEvidence: asText(proof.counterEvidence),
      sourceIds: asIdArray(proof.sourceIds),
    })),
    assessments: (Array.isArray(raw.assessments) ? raw.assessments : []).map((assessment) => ({
      challengeId: asText(assessment.challengeId),
      read: asText(assessment.read),
      confidence: asText(assessment.confidence),
      reasoning: asText(assessment.reasoning),
      proofPointIds: asIdArray(assessment.proofPointIds),
      risk: asText(assessment.risk),
      monitoringId: asText(assessment.monitoringId),
    })),
    teamDesign: {
      decisionRights: asText(raw.teamDesign?.decisionRights),
      successionDepth: asText(raw.teamDesign?.successionDepth),
      incentiveAlignment: asText(raw.teamDesign?.incentiveAlignment),
      sourceIds: asIdArray(raw.teamDesign?.sourceIds),
    },
    monitoring: (Array.isArray(raw.monitoring) ? raw.monitoring : []).map((item) => ({
      itemId: asText(item.itemId),
      observable: asText(item.observable),
      threshold: asText(item.threshold),
      executionReadThrough: asText(item.executionReadThrough),
      challengeIds: asIdArray(item.challengeIds),
      sourceIds: asIdArray(item.sourceIds),
    })),
    checks: (Array.isArray(raw.checks) ? raw.checks : []).map((check) => ({
      check: asText(check.check), status: asText(check.status), detail: asText(check.detail),
    })),
  };
}

const EXECUTIVE_SUMMARY_FIELDS = new Set([
  "version", "asOfDate", "decisionFieldPaths", "contextClaimIds", "businessTakeawayIds",
  "gtmTakeawayIds", "leadershipChallengeIds", "watchReferences",
]);

function mapExecutiveSummaryPayload(data) {
  const raw = data.executiveSummary;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const unknown = Object.keys(raw).filter((key) => !EXECUTIVE_SUMMARY_FIELDS.has(key));
  if (unknown.length) throw new Error(`Executive Summary may contain references only; unsupported fields: ${unknown.join(", ")}`);
  return {
    version: asText(raw.version),
    asOfDate: asText(raw.asOfDate || data.researchDate),
    decisionFieldPaths: asTextArray(raw.decisionFieldPaths),
    contextClaimIds: asIdArray(raw.contextClaimIds),
    businessTakeawayIds: asIdArray(raw.businessTakeawayIds),
    gtmTakeawayIds: asIdArray(raw.gtmTakeawayIds),
    leadershipChallengeIds: asIdArray(raw.leadershipChallengeIds),
    watchReferences: (Array.isArray(raw.watchReferences) ? raw.watchReferences : []).map((reference) => ({
      kind: asText(reference.kind), id: asText(reference.id),
    })),
  };
}

function mapValuationEligibility(data) {
  const raw = data.valuationEligibility
    || data.valuationModel?.eligibility
    || data.valuation?.eligibility
    || data.scenarioGate;
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const rawAttempts = Array.isArray(raw.attemptedModes)
    ? raw.attemptedModes
    : Array.isArray(raw.policyAttempts)
      ? raw.policyAttempts
      : [];
  const attemptedModes = rawAttempts.map((attempt) => ({
    mode: asText(attempt?.mode || attempt?.policyId),
    result: asText(attempt?.result || attempt?.status),
    reason: asText(attempt?.reason || [attempt?.methodVersion, ...asTextArray(attempt?.reasonCodes)].filter(Boolean).join(": ")),
  }));
  const sourceIds = asIdArray([
    ...(Array.isArray(raw.sourceIds) ? raw.sourceIds : []),
    ...rawAttempts.flatMap((attempt) => attempt?.sourceIds || []),
    ...(Array.isArray(raw.anchors?.currentLtm?.sourceIds) ? raw.anchors.currentLtm.sourceIds : []),
  ]);
  return {
    status: "policy_ineligible",
    blockerClass: asText(raw.blockerClass || raw.reasonCode || "deterministic_policy_ineligibility"),
    externalBlock: false,
    reason: asText(raw.reason || raw.statusExplanation || "The installed valuation policy does not support the issuer's current financial profile."),
    attemptedModes,
    unlockCondition: asText(raw.unlockCondition),
    sourceIds,
  };
}

async function readChecks(inspectPath) {
  const lines = (await fs.readFile(inspectPath, "utf8")).split(/\r?\n/).filter(Boolean);
  for (const line of lines) {
    let row;
    try {
      row = JSON.parse(line);
    } catch {
      continue;
    }
    if (row.kind !== "table" || row.sheet !== "Checks" || !Array.isArray(row.values)) continue;
    const header = row.values[3] || [];
    const indexOf = (name, fallback) => {
      const index = header.indexOf(name);
      return index >= 0 ? index : fallback;
    };
    return row.values.slice(4).filter((item) => item?.[0]).map((item) => ({
      check: asText(item[indexOf("check_id", 0)]),
      status: asText(item[indexOf("status", 1)]),
      actual: asText(item[indexOf("actual", 2)]),
      expected: asText(item[indexOf("expected", 3)]),
      fixHint: asText(item[indexOf("fix_hint", 5)]),
      notes: asText(item[indexOf("formula_or_cell_evidence", 6)]),
    }));
  }
  throw new Error("Checks table not found in workbook inspection output");
}

function assertSafeSnapshot(snapshot) {
  assertPublicationPrivacy(snapshot);
}

const MODEL_BRIDGE_TARGETS = new Set(["scenario_probability", "revenue_growth", "ebitda_margin", "ev_ebitda_multiple", "diluted_shares", "scenario_note"]);
const MEMO_BRIDGE_TARGETS = new Set(["thesis", "catalyst", "risk", "invalidation", "way_to_be_wrong"]);
const FORBIDDEN_TECHNICAL_TARGET = /(technical|support|resistance|trend|wave|ohlcv|volume|momentum|rsi|dma|moving[_ -]?average|atr|stop|buy[_ -]?zone|price[_ -]?level|breakout|retest)/i;

function collectMemoSourceIds(memo) {
  const ids = [];
  const walk = (value, key = "") => {
    if (!value) return;
    if ((key === "sourceIds" || key === "primarySourceIds") && Array.isArray(value)) {
      ids.push(...value);
      return;
    }
    if (Array.isArray(value)) value.forEach((item) => walk(item));
    else if (typeof value === "object") Object.entries(value).forEach(([childKey, child]) => walk(child, childKey));
  };
  walk(memo);
  return [...new Set(ids)];
}

function assertUniqueIds(rows, key, label) {
  const values = rows.map((row) => row[key]);
  if (values.some((value) => !value)) throw new Error(`${label} contains a blank ${key}`);
  if (new Set(values).size !== values.length) throw new Error(`${label} contains duplicate ${key} values`);
}

function assertResolvableSourceIds(ids, sourceIds, label) {
  const missing = [...new Set(ids)].filter((id) => !sourceIds.has(id));
  if (missing.length) throw new Error(`${label} references unknown source IDs: ${missing.join(", ")}`);
}

function assertContextIntegrity(snapshot) {
  if (!snapshot.contextMemo) return;
  const claims = snapshot.contextClaims || [];
  const bridges = snapshot.contextBridges || [];
  const sourcesById = new Map(snapshot.sources.map((row) => [row.id, row]));
  const sourceIds = new Set(sourcesById.keys());
  assertUniqueIds(claims, "claimId", "Context claims");
  assertUniqueIds(bridges, "bridgeId", "Context bridges");
  if (snapshot.contextMemo) assertResolvableSourceIds(collectMemoSourceIds(snapshot.contextMemo), sourceIds, "Context memo");

  const claimsById = new Map(claims.map((claim) => [claim.claimId, claim]));
  for (const claim of claims) {
    assertResolvableSourceIds(claim.sourceIds, sourceIds, `Claim ${claim.claimId}`);
    assertResolvableSourceIds(claim.primarySourceIds, sourceIds, `Claim ${claim.claimId} primary evidence`);
    if (!claim.claim.trim()) throw new Error(`Claim ${claim.claimId} has no claim text`);
    if (claim.epistemicStatus === "observed" && claim.primarySourceIds.length === 0) {
      throw new Error(`Observed claim ${claim.claimId} requires primary evidence`);
    }
    const factualSources = claim.sourceIds.map((id) => sourcesById.get(id)).filter(Boolean);
    if (factualSources.length && factualSources.every((source) => /transcript/i.test(source.type))) {
      throw new Error(`Claim ${claim.claimId} cannot rely only on transcript evidence`);
    }
  }

  const bridgeStatuses = new Set(["supporting_only", "proposed", "applied", "rejected"]);
  const nonAppliedScenarioAliases = new Set(["all", "scenario-specific", "scenario specific"]);
  const scenarioNames = new Set(snapshot.valuation.scenarios.map((row) => row.name.toLowerCase()));
  const bridgesById = new Map(bridges.map((bridge) => [bridge.bridgeId, bridge]));
  for (const bridge of bridges) {
    if (!claimsById.has(bridge.claimId)) throw new Error(`Bridge ${bridge.bridgeId} references unknown claim ${bridge.claimId}`);
    if (!bridgeStatuses.has(bridge.status)) throw new Error(`Bridge ${bridge.bridgeId} has invalid status ${bridge.status}`);
    if (FORBIDDEN_TECHNICAL_TARGET.test(bridge.target)) throw new Error(`Bridge ${bridge.bridgeId} targets forbidden technical field ${bridge.target}`);
    const targets = bridge.destination === "model" ? MODEL_BRIDGE_TARGETS : bridge.destination === "memo" ? MEMO_BRIDGE_TARGETS : null;
    if (!targets || !targets.has(bridge.target)) throw new Error(`Bridge ${bridge.bridgeId} has invalid destination/target ${bridge.destination}/${bridge.target}`);
    if (bridge.scenario) {
      const scenario = bridge.scenario.toLowerCase();
      const exactScenario = scenarioNames.has(scenario);
      const allowedProposalAlias = bridge.status !== "applied" && nonAppliedScenarioAliases.has(scenario);
      if (!exactScenario && !allowedProposalAlias) {
        throw new Error(`Bridge ${bridge.bridgeId} references unknown scenario ${bridge.scenario}`);
      }
    }
    if (["proposed", "applied"].includes(bridge.status) && claimsById.get(bridge.claimId).primarySourceIds.length === 0) {
      throw new Error(`Bridge ${bridge.bridgeId} requires a claim with primary evidence`);
    }
  }

  for (const scenario of snapshot.valuation.scenarios) {
    for (const bridgeId of scenario.contextBridgeIds || []) {
      const bridge = bridgesById.get(bridgeId);
      if (!bridge) throw new Error(`Scenario ${scenario.name} references unknown bridge ${bridgeId}`);
      if (bridge.status !== "applied") throw new Error(`Scenario ${scenario.name} may reference only applied bridges; ${bridgeId} is ${bridge.status}`);
      if (bridge.destination !== "model") throw new Error(`Scenario ${scenario.name} references non-model bridge ${bridgeId}`);
      if (bridge.scenario && bridge.scenario.toLowerCase() !== scenario.name.toLowerCase()) {
        throw new Error(`Scenario ${scenario.name} references bridge ${bridgeId} assigned to ${bridge.scenario}`);
      }
    }
  }
}

function buildSnapshot(data, writeback, checks, args) {
  const decision = data.decision || {};
  const valuation = data.valuationModel || {};
  const technical = data.technicalSetup || {};
  const publicationMode = args.mode || "full";
  const isFull = publicationMode === "full";
  const isResearchOnly = publicationMode === "research_only";
  const instrumentId = asText(data.listedInstrument?.instrumentId || data.decision?.instrumentId);
  if (!isFull && (isPreprofitV4Policy(valuation.scenarioPolicy) || isPreprofitV4Policy(valuation.policy)
    || isPreprofitV5Policy(valuation.scenarioPolicy) || isPreprofitV5Policy(valuation.policy))) {
    throw new Error(`A qualified valuation policy must publish in full mode; ${publicationMode} would leak, withhold, or misclassify a valued decision`);
  }
  const preprofitV5 = isFull ? mapPreprofitV5Policy(valuation, { ticker: asText(data.ticker || args.ticker), instrumentId }) : null;
  const preprofitV4 = isFull ? mapPreprofitV4Policy(valuation, { ticker: asText(data.ticker || args.ticker), instrumentId }) : null;
  const qualifiedPreprofit = preprofitV5 || preprofitV4;
  if (isResearchOnly && !/^[a-f0-9]{64}$/.test(args._valuationEligibilityBinding?.sha256 || "")) {
    throw new Error("research_only publication requires a verified valuation-eligibility artifact binding");
  }
  const usesControlledTechnical = isFull || isResearchOnly;
  const context = mapContextPayload(data);
  const businessDrivers = mapBusinessDriversPayload(data);
  const gtmMarket = mapGtmMarketPayload(data);
  const leadershipExecution = mapLeadershipExecutionPayload(data);
  const executiveSummary = mapExecutiveSummaryPayload(data);
  const analysisCoverage = mapAnalysisCoverage(data.analysisCoverage);
  const packetVersion = Number.parseFloat(asText(data.packetVersion));
  const isCoverageV2 = analysisCoverage !== null || (Number.isFinite(packetVersion) && packetVersion >= 1.9);
  if (isCoverageV2) {
    if (!executiveSummary) throw new Error("packet 1.9 publisher requires Executive Summary");
    for (const [family, field, surface] of [
      ["gtm", "gtmMarket", gtmMarket],
      ["leadership", "leadershipExecution", leadershipExecution],
    ]) {
      const status = analysisCoverage?.[family]?.status;
      if (["complete", "partial_with_explicit_gaps"].includes(status) && !surface) {
        throw new Error(`analysisCoverage.${family}.status ${status} requires ${field}`);
      }
      if (status === "not_applicable" && surface) {
        throw new Error(`analysisCoverage.${family}.status not_applicable requires ${field} to be absent`);
      }
    }
  }
  const valuationEligibility = mapValuationEligibility(data);
  const driverModelUrl = publicUrl(args["driver-model-url"] || data.businessDrivers?.deliveryBinding?.googleSheetUrl || data.businessDrivers?.googleSheetUrl);
  const scenarioBridgeIdsByName = valuation.contextBridgeIdsByScenario || valuation.scenarioContextBridgeIds || {};
  const rawScenarios = qualifiedPreprofit?.scenarioPolicy.scenarios || valuation.scenarioRows || valuation.scenarios || [];
  const scenarios = (isResearchOnly ? [] : rawScenarios).map((row) => Array.isArray(row) ? ({
    id: asScenarioId(row[0]) || undefined,
    name: asText(row[0]), probability: asNumber(row[1]), revenueGrowth: asNumber(row[2]),
    ebitdaMargin: asNumber(row[3]), multiple: asNumber(row[4]), equityValue: asNumber(row[5]),
    targetPrice: asNumber(row[6]), return: asNumber(row[7]), contribution: asNumber(row[8]), notes: asText(row[9]),
    dilutedShares: asNumber(row[10]),
    contextBridgeIds: asIdArray(row[11] || scenarioBridgeIdsByName[asText(row[0])] || []),
  }) : preprofitV5 ? ({
    id: asScenarioId(row.id) || undefined,
    name: asText(row.id).replace(/^./, (letter) => letter.toUpperCase()),
    probability: asNumber(row.probability),
    revenueGrowth: asNumber(row.revenueMultiplier) === null ? null : asNumber(row.revenueMultiplier) - 1,
    revenueMultiplier: asNumber(row.revenueMultiplier),
    revenue: asNumber(row.revenue),
    ebitdaMargin: null,
    multiple: null,
    grossMarginDelta: asNumber(row.grossMarginDelta),
    peerYieldQuantile: asText(row.peerYieldQuantile) || null,
    forwardGrossProfitYield: asNumber(row.forwardGrossProfitYield),
    grossMargin: asNumber(row.grossMargin),
    grossProfit: asNumber(row.grossProfit),
    enterpriseValue: asNumber(row.enterpriseValue),
    commonValuePoolAdjustmentBeforeConvertibleClaims: asNumber(row.commonValuePoolAdjustmentBeforeConvertibleClaims),
    commonValuePoolBeforeConvertibleClaims: asNumber(row.commonValuePoolBeforeConvertibleClaims),
    baseDilutedShares: asNumber(row.baseDilutedShares),
    incrementalConvertibleShares: asNumber(row.incrementalConvertibleShares),
    postConversionShares: asNumber(row.postConversionShares),
    convertibleDilutionFactor: asNumber(row.convertibleDilutionFactor),
    capitalClaimSettlements: clonePublicationJson(row.capitalClaimSettlements || [], `valuationModel.scenarioPolicy.scenarios.${asText(row.id)}.capitalClaimSettlements`),
    preContingentTargetPrice: asNumber(row.preContingentTargetPrice),
    applicableContingentDilutionEffectIds: asIdArray(row.applicableContingentDilutionEffectIds),
    applicableContingentDilutionEffects: clonePublicationJson(row.applicableContingentDilutionEffects || [], `valuationModel.scenarioPolicy.scenarios.${asText(row.id)}.applicableContingentDilutionEffects`),
    incrementalContingentShares: asNumber(row.incrementalContingentShares),
    dilutedShares: asNumber(row.dilutedShares),
    contingentDilutionFactor: asNumber(row.contingentDilutionFactor),
    dilutionFactor: asNumber(row.dilutionFactor),
    targetPrice: asNumber(row.targetPrice),
    return: asNumber(row.return),
    contribution: asNumber(row.probability) * asNumber(row.return),
    notes: "",
    contextBridgeIds: asIdArray(scenarioBridgeIdsByName[asText(row.id)] || []),
  }) : preprofitV4 ? ({
    id: asScenarioId(row.id) || undefined,
    name: asText(row.id).replace(/^./, (letter) => letter.toUpperCase()),
    probability: asNumber(row.probability),
    revenueGrowth: asNumber(row.revenueMultiplier) === null ? null : asNumber(row.revenueMultiplier) - 1,
    revenueMultiplier: asNumber(row.revenueMultiplier),
    revenue: asNumber(row.revenue),
    ebitdaMargin: null,
    multiple: null,
    grossMarginDelta: asNumber(row.grossMarginDelta),
    peerYieldQuantile: asText(row.peerYieldQuantile) || null,
    forwardGrossProfitYield: asNumber(row.forwardGrossProfitYield),
    grossMargin: asNumber(row.grossMargin),
    grossProfit: asNumber(row.grossProfit),
    enterpriseValue: asNumber(row.enterpriseValue),
    netFundingAdjustment: asNumber(row.netFundingAdjustment),
    equityValue: asNumber(row.equityValue),
    baseDilutedShares: asNumber(row.baseDilutedShares),
    applicableContingentDilutionEffectIds: asIdArray(row.applicableContingentDilutionEffectIds),
    applicableContingentDilutionEffects: clonePublicationJson(row.applicableContingentDilutionEffects || [], `valuationModel.scenarioPolicy.scenarios.${asText(row.id)}.applicableContingentDilutionEffects`),
    incrementalContingentShares: asNumber(row.incrementalContingentShares),
    dilutedShares: asNumber(row.dilutedShares),
    dilutionFactor: asNumber(row.dilutionFactor),
    preContingentTargetPrice: asNumber(row.preContingentTargetPrice),
    targetPrice: asNumber(row.targetPrice),
    return: asNumber(row.return),
    contribution: asNumber(row.probability) * asNumber(row.return),
    notes: "",
    contextBridgeIds: asIdArray(scenarioBridgeIdsByName[asText(row.id)] || []),
  }) : ({
    id: asScenarioId(row.id || row.name) || undefined,
    name: asText(row.name || row.id), probability: asNumber(row.probability), revenueGrowth: asNumber(row.revenueGrowth),
    ebitdaMargin: asNumber(row.ebitdaMargin ?? row.operatingMargin), multiple: asNumber(row.multiple ?? row.relativeValuationFactor),
    revenue: asNumber(row.revenue), operatingIncome: asNumber(row.operatingIncome),
    equityValue: asNumber(row.equityValue ?? row.operatingIncome), targetPrice: asNumber(row.targetPrice), return: asNumber(row.return),
    contribution: asNumber(row.contribution ?? (asNumber(row.probability) * asNumber(row.return))), notes: asText(row.notes),
    dilutedShares: asNumber(row.dilutedShares),
    contextBridgeIds: asIdArray(row.contextBridgeIds || scenarioBridgeIdsByName[asText(row.name || row.id)] || []),
  }));
  const valuationPrice = isResearchOnly
    ? null
    : asNumber(qualifiedPreprofit?.scenarioPolicy.inputs?.marketComparison?.currentPrice?.value ?? valuation.currentPrice);
  const expectedReturn = isResearchOnly ? null : scenarios.reduce((sum, row) => sum + (row.contribution || 0), 0);
  const probabilityOfLoss = isResearchOnly ? null : scenarios
    .filter((row) => (row.return || 0) < 0)
    .reduce((sum, row) => sum + (row.probability || 0), 0);
  const bull = scenarios.find((row) => row.name.toLowerCase().includes("bull"));
  const base = scenarios.find((row) => row.name.toLowerCase().includes("base"));
  const twoXRequired = valuationPrice === null ? null : valuationPrice * 2;
  const financial = data.financialHistory || {};
  const backtest = data.priorSetupBacktest || {};
  const decisionContextBridgeIds = deriveDecisionBridgeIds(context?.bridges || []);
  const technicalBuyRange = asNumberPair(decision.technicalBuyRange ?? technical.buyRange);
  const actionableBuyRange = asNumberPair(decision.actionableBuyRange ?? decision.buyRange);
  const valuationEntryCeiling = asNumber(decision.valuationEntryCeiling ?? valuation.entryPolicy?.valuationEntryCeiling);
  const controlledCurrentPrice = asNumber(decision.currentPrice ?? (isResearchOnly
    ? technical.currentPrice ?? technical.current_price
    : qualifiedPreprofit?.scenarioPolicy.inputs?.marketComparison?.currentPrice?.value ?? valuation.currentPrice));
  const controlledExpectedReturn = isResearchOnly ? null : asNumber(decision.expectedReturn) ?? expectedReturn;
  const controlledLossProbability = isResearchOnly ? null : asNumber(decision.lossProbability) ?? probabilityOfLoss;
  const controlledTwoXRequiredPrice = isResearchOnly ? null : asNumber(decision.twoXRequiredPrice) ?? twoXRequired;
  const recommendationClass = asText(decision.recommendationClass).trim().toLowerCase();
  const technicalPosture = asText(decision.technicalPosture || technical.posture || technical.technical_action).trim().toLowerCase();
  const twoXVerdict = asText(decision.twoXVerdict || valuation.twoX?.verdict).trim().toLowerCase();
  const evidenceConfidence = asText(decision.evidenceConfidence || decision.conviction).trim().toLowerCase();
  const valuationDataQuality = asText(decision.valuationDataQuality || valuation.scenarioPolicy?.valuationDataQuality || decision.dataQuality).trim().toLowerCase();
  const listedInstrument = data.listedInstrument && typeof data.listedInstrument === "object" && !Array.isArray(data.listedInstrument) ? {
    instrumentId: asText(data.listedInstrument.instrumentId),
    ticker: asText(data.listedInstrument.ticker || data.ticker || args.ticker),
    exchange: asText(data.listedInstrument.exchange),
    listing: asText(data.listedInstrument.listing),
    instrumentType: asText(data.listedInstrument.instrumentType),
    tradingCurrency: asText(data.listedInstrument.tradingCurrency),
    underlyingSecurity: asText(data.listedInstrument.underlyingSecurity),
    sourceIds: asIdArray(data.listedInstrument.sourceIds),
    primarySourceIds: asIdArray(data.listedInstrument.primarySourceIds),
  } : null;
  const canonicalDecisionScenarios = (isResearchOnly ? [] : (decision.scenarios || [])).map((row) => ({
    scenarioId: asText(row.scenarioId || row.id).trim().toUpperCase(),
    probability: asNumber(row.probability),
    targetPrice: asNumber(row.targetPrice),
  }));
  const valuationEntryPolicy = valuation.entryPolicy ? {
    methodVersion: asText(valuation.entryPolicy.methodVersion),
    inputSha256: asText(valuation.entryPolicy.inputSha256),
    requiredExpectedReturn: asNumber(valuation.entryPolicy.requiredExpectedReturn),
    maximumLossProbability: asNumber(valuation.entryPolicy.maximumLossProbability),
    expectedTarget: asNumber(valuation.entryPolicy.expectedTarget),
    baseTarget: asNumber(valuation.entryPolicy.baseTarget),
    expectedReturnCeiling: asNumber(valuation.entryPolicy.expectedReturnCeiling),
    baseNonLossCeiling: asNumber(valuation.entryPolicy.baseNonLossCeiling),
    lossProbabilityCeiling: asNumber(valuation.entryPolicy.lossProbabilityCeiling),
    valuationEntryCeiling: asNumber(valuation.entryPolicy.valuationEntryCeiling),
    bindingConstraints: asTextArray(valuation.entryPolicy.bindingConstraints),
    expectedReturnAtCeiling: asNumber(valuation.entryPolicy.expectedReturnAtCeiling),
    lossProbabilityAtCeiling: asNumber(valuation.entryPolicy.lossProbabilityAtCeiling),
  } : null;
  const decisionEntryPolicy = decision.entryPolicy ? {
    methodVersion: asText(decision.entryPolicy.methodVersion),
    valuationMethodVersion: asText(decision.entryPolicy.valuationMethodVersion),
    valuationInputSha256: asText(decision.entryPolicy.valuationInputSha256),
    valuationEntryCeiling: asNumber(decision.entryPolicy.valuationEntryCeiling),
    technicalBuyRange: asNumberPair(decision.entryPolicy.technicalBuyRange),
    actionableBuyRange: asNumberPair(decision.entryPolicy.actionableBuyRange),
    bindingConstraint: asText(decision.entryPolicy.bindingConstraint),
  } : null;
  const distanceToBuy = !isResearchOnly && controlledCurrentPrice !== null && valuationEntryCeiling !== null ? {
    referencePrice: controlledCurrentPrice,
    dollarGap: valuationEntryCeiling - controlledCurrentPrice,
    percentGap: (valuationEntryCeiling - controlledCurrentPrice) / controlledCurrentPrice,
  } : null;
  const narrativeDecision = isResearchOnly
    ? {
        nextReview: asText(decision.nextReview), thesis: asText(decision.thesis),
        primaryDownside: asText(decision.primaryDownside), falsifier: asText(decision.falsifier),
        dataQuality: asText(decision.dataQuality), contextBridgeIds: decisionContextBridgeIds,
      }
    : {
        vehicle: asText(decision.vehicle), setupBuyRange: asText(decision.setupBuyRange),
        maxPositionSize: asText(decision.maxPositionSize), timeHorizon: asText(decision.timeHorizon),
        nextReview: asText(decision.nextReview), thesis: asText(decision.thesis),
        bullCase: asText(decision.bullCase), baseCase: asText(decision.baseCase), bearCase: asText(decision.bearCase),
        confirmationTriggers: asText(decision.confirmationTriggers), invalidationTriggers: asText(decision.invalidationTriggers),
        primaryWayToBeWrong: asText(decision.primaryWayToBeWrong), dataQuality: asText(decision.dataQuality),
        ...(decision.primaryDownside ? { primaryDownside: asText(decision.primaryDownside) } : {}),
        ...(decision.falsifier ? { falsifier: asText(decision.falsifier) } : {}),
        contextBridgeIds: decisionContextBridgeIds,
      };

  return {
    schemaVersion: isCoverageV2
      ? "1.9"
      : isResearchOnly
      ? "1.6"
      : preprofitV5
        ? "1.8"
      : preprofitV4
        ? "1.7"
      : isFull
      ? (gtmMarket || leadershipExecution || executiveSummary)
        ? "1.5"
        : businessDrivers?.modelVersion === "business-drivers-v2"
          ? "1.4"
          : businessDrivers
            ? "1.3"
            : "1.2"
      : context ? "1.1" : "1.0",
    publication: {
      mode: publicationMode,
      policyVersion: isFull ? "deterministic-decision-v1" : isResearchOnly ? "research-only-v1" : "legacy-unqualified",
      valuationPolicyStatus: preprofitV5 ? PREPROFIT_V5_STATUS : preprofitV4 ? PREPROFIT_V4_STATUS : isFull ? "legacy_relative_unqualified" : isResearchOnly ? "policy_ineligible" : "legacy_unqualified",
      strongBuyAuthorized: false,
    },
    ...(analysisCoverage ? { analysisCoverage } : {}),
    ...(args._sitePresentation ? { sitePresentation: args._sitePresentation } : {}),
    ...(listedInstrument ? { listedInstrument } : {}),
    identity: {
      ticker: asText(data.ticker || args.ticker), company: asText(data.company || args.ticker),
      analysisDate: asText(writeback.analyses?.[0]?.analysis_date || decision.analysisDate || data.generatedAt || "").slice(0, 10),
      benchmark: asText(args.benchmark || valuation.benchmark || decision.benchmark || "SPY"),
      question: asText(data.userQuestion || `Research ${data.ticker || args.ticker} as a potential investment`),
    },
    decision: isFull ? {
      recommendationClass,
      recommendationExplanation: asText(decision.recommendationExplanation || decision.recommendation),
      instrumentId: asText(decision.instrumentId || listedInstrument?.instrumentId),
      evidenceConfidence,
      valuationDataQuality,
      technicalPosture,
      twoXVerdict,
      currentPrice: controlledCurrentPrice,
      expectedReturn: controlledExpectedReturn,
      lossProbability: controlledLossProbability,
      twoXRequiredPrice: controlledTwoXRequiredPrice,
      valuationEntryCeiling,
      technicalBuyRange,
      actionableBuyRange,
      buyRange: asNumberPair(decision.buyRange),
      entryPolicy: decisionEntryPolicy,
      scenarios: canonicalDecisionScenarios,
      distanceToBuy,
      ...narrativeDecision,
    } : isResearchOnly ? {
      investmentDecisionStatus: "not_issued",
      recommendationClass: null,
      instrumentId: asText(decision.instrumentId || listedInstrument?.instrumentId),
      evidenceConfidence,
      valuationDataQuality: "blocked",
      technicalPosture,
      twoXVerdict: null,
      currentPrice: controlledCurrentPrice,
      expectedReturn: null,
      lossProbability: null,
      twoXRequiredPrice: null,
      valuationEntryCeiling: null,
      technicalBuyRange,
      actionableBuyRange: null,
      buyRange: null,
      entryPolicy: null,
      scenarios: [],
      distanceToBuy: null,
      valuationStatusExplanation: asText(decision.valuationStatusExplanation || valuationEligibility?.reason),
      valuationUnlockCondition: asText(decision.valuationUnlockCondition || valuationEligibility?.unlockCondition),
      ...narrativeDecision,
      dataQuality: asText(decision.dataQuality || "partial"),
    } : {
      recommendation: asText(decision.recommendation),
      conviction: asText(decision.conviction),
      ...narrativeDecision,
    },
    headlineMetrics: {
      valuationPrice, valuationPriceAsOf: isResearchOnly ? "" : asText(valuation.currentPriceAsOf || qualifiedPreprofit?.scenarioPolicy.inputs?.marketComparison?.currentPrice?.observedAt || technical.as_of_date || data.researchDate),
      technicalPrice: asNumber(technical.currentPrice ?? technical.current_price), technicalPriceAsOf: asText(technical.asOfDate || technical.as_of_date),
      baseTarget: base?.targetPrice ?? null, bullTarget: bull?.targetPrice ?? null, twoXRequired,
      expectedReturn, probabilityOfLoss, twoXGatePasses: isResearchOnly
        ? null
        : isFull
          ? twoXVerdict !== "not_credible"
          : Boolean(twoXRequired && (bull?.targetPrice || 0) >= twoXRequired),
    },
    marketLandscape: {
      lanes: (data.marketLandscape?.fieldRows || []).map((row) => ({
        category: asText(row[0]), definition: asText(row[1]), pengRole: asText(row[2]), competitors: asText(row[3]),
        winnerPattern: asText(row[4]), winningFactors: asText(row[5]), customers: asText(row[6]),
        profitPool: asText(row[7]), sourceIds: asSourceText(row[8]), implication: asText(row[9]),
      })),
      historicalWinners: (data.marketLandscape?.historicalWinnerRows || []).map((row) => ({
        archetype: asText(row[0]), period: asText(row[1]), category: asText(row[2]), winnerPattern: asText(row[3]),
        winningFactors: asText(row[4]), loserPattern: asText(row[5]), implication: asText(row[6]),
        sourceIds: asSourceText(row[7]), confidence: asText(row[8]), notes: asText(row[9]),
      })),
    },
    financials: {
      periods: (financial.headers || []).map(asText),
      rows: Object.entries(financial.valuesByMetric || {}).map(([metric, values]) => ({
        metric, values: values.map(asNumber), sourceIds: asSourceText(financial.sourceIds?.[metric]), notes: asText(financial.notes?.[metric]),
      })),
    },
    earnings: {
      rows: (data.earningsTracker?.rows || []).map((row) => ({
        period: asText(row[0]), date: asText(row[1]), revenue: asNumber(row[2]), revenueGrowth: asNumber(row[3]),
        grossMargin: asNumber(row[4]), adjustedEbitda: asNumber(row[5]), nonGaapEps: asNumber(row[6]),
        revenueHurdle: asText(row[7]), epsHurdle: asText(row[8]), guidance: asText(row[9]),
        readThrough: asText(row[10]), sourceIds: asSourceText(row[11]),
      })),
      catalysts: (data.earningsTracker?.catalystSetupRows || []).map((row) => ({
        item: asText(row[0]), metric: asText(row[1]), preEvent: asText(row[2]), current: asText(row[3]), delta: asText(row[4]),
        status: asText(row[5]), preEventAction: asText(row[6]), postEventAction: asText(row[7]), longTermAction: asText(row[8]),
        sourceIds: asSourceText(row[9]), dataQuality: asText(row[10]), notes: asText(row[11]),
      })),
    },
    balanceSheet: {
      history: (data.balanceSheetDebt?.historyRows || []).map((row) => ({
        period: asText(row[0]), date: asText(row[1]), cash: asNumber(row[2]), currentDebt: asNumber(row[3]),
        longTermDebt: asNumber(row[4]), totalDebt: asNumber(row[5]), netDebt: asNumber(row[6]), netLeverage: asNumber(row[7]),
        dilutedShares: asNumber(row[8]), preferredRedemption: asNumber(row[9]), sourceIds: asSourceText(row[10]), notes: asText(row[11]),
      })),
      debtSchedule: (data.balanceSheetDebt?.debtScheduleRows || []).map((row) => ({
        instrument: asText(row[0]), type: asText(row[1]), amount: asNumber(row[2]), rate: asText(row[3]), maturity: asText(row[4]),
        status: asText(row[6]), risk: asText(row[7]), sourceIds: asSourceText(row[8]), notes: asText(row[9]),
      })),
      liquidity: (data.balanceSheetDebt?.liquidityRows || []).map((row) => ({
        item: asText(row[0]), read: asText(row[1]), sourceIds: asSourceText(row[2]), notes: asText(row[3]),
      })),
    },
    valuation: isResearchOnly
      ? { scenarios: [], ...(valuationEligibility ? { eligibility: valuationEligibility } : {}) }
      : {
          scenarios,
          ...(valuationEntryPolicy ? { entryPolicy: valuationEntryPolicy } : {}),
          ...(qualifiedPreprofit ? { scenarioPolicy: qualifiedPreprofit.scenarioPolicy } : {}),
        },
    technical: {
      asOfDate: asText(technical.asOfDate || technical.as_of_date), priceSource: asSourceText(technical.sourceIds || technical.price_source), currentPrice: asNumber(technical.currentPrice ?? technical.current_price),
      fiftyTwoWeekHigh: asNumber(technical["52w_high"]), fiftyTwoWeekLow: asNumber(technical["52w_low"]),
      dma20: asNumber(technical.indicators?.sma20 ?? technical.dma_20), dma50: asNumber(technical.indicators?.sma50 ?? technical.dma_50), dma100: asNumber(technical.dma_100), dma200: asNumber(technical.indicators?.sma200 ?? technical.dma_200),
      rsi: asNumber(technical.indicators?.rsi14 ?? technical.rsi), relativeStrength: asText(technical.relative_strength_vs_benchmark),
      volumeVsAdv: asNumber(technical.volume_vs_adv), atr: asNumber(technical.indicators?.atr14 ?? technical.atr), support: asText(technical.nearestSupport ?? technical.nearest_support),
      resistance: asText(technical.nearestResistance ?? technical.nearest_resistance), gap: asText(technical.gap_level), retest: asText(technical.breakout_retest_status),
      stop: asText(technical.stop_level), buyZone: Array.isArray(technical.buyRange) ? technical.buyRange.map((value) => `$${Number(value).toFixed(2)}`).join("–") : asText(technical.buy_zone),
      ...(technicalBuyRange ? { buyRange: technicalBuyRange } : {}), invalidation: asText(technical.invalidation_level),
      baseWave: asText(technical.wave_count_base), alternateWave: asText(technical.alternate_wave_count), bounceType: asText(technical.bounce_type),
      waveConfidence: asText(technical.wave_confidence), action: usesControlledTechnical ? technicalPosture : asText(technical.technical_action || technical.posture),
      ...(usesControlledTechnical ? { posture: technicalPosture } : {}), statusByField: technical.statuses || {},
      priceHistory: (technical.priceHistoryRows || []).map((row) => ({
        date: asText(row[0]), close: asNumber(row[1]), dma20: asNumber(row[2]), dma50: asNumber(row[3]),
        sourceIds: asSourceText(row[4]), readThrough: asText(row[5]),
      })),
    },
    competition: {
      powers: (data.competitivePosition?.powerRows || []).map((row) => ({
        power: asText(row[0]), score: asNumber(row[1]), evidence: asText(row[2]), counterpoint: asText(row[3]),
        durability: asText(row[4]), horizon: asText(row[5]), sourceIds: asSourceText(row[6]), confidence: asText(row[7]), notes: asText(row[8]),
      })),
      landscape: (data.competitivePosition?.landscapeRows || []).map((row) => ({
        player: asText(row[0]), category: asText(row[1]), advantage: asText(row[2]), power: asText(row[3]),
        action: asText(row[4]), implication: asText(row[5]), sourceIds: asSourceText(row[6]), monitor: asText(row[7]),
      })),
    },
    gameTheory: {
      players: (data.gameTheory?.playerRows || []).map((row) => ({
        player: asText(row[0]), role: asText(row[1]), objective: asText(row[2]), constraints: asText(row[3]), likelyAction: asText(row[4]),
        implication: asText(row[5]), probability: asNumber(row[6]), sourceIds: asSourceText(row[7]), notes: asText(row[8]),
      })),
      games: (data.gameTheory?.gameRows || []).map((row) => ({
        game: asText(row[0]), question: asText(row[1]), currentRead: asText(row[2]), upsideImpact: asNumber(row[3]),
        downsideImpact: asNumber(row[4]), probabilityShift: asNumber(row[5]), monitor: asText(row[6]), sourceIds: asSourceText(row[7]), notes: asText(row[8]),
      })),
    },
    social: (data.socialSignals?.rows || []).map((row) => ({
      date: asText(row[0]), platform: asText(row[1]), sample: asText(row[2]), url: publicUrl(row[3]), sourceType: asText(row[4]),
      metric: asText(row[5]), activity: asText(row[6]), likes: asNumber(row[7]), replies: asNumber(row[8]), leaning: asText(row[9]),
      interpretation: asText(row[10]), verified: asBoolean(row[11]), status: asText(row[12]), sourceIds: asSourceText(row[13]), notes: asText(row[14]),
    })),
    backtest: {
      required: asBoolean(backtest.required), applicabilityReason: asText(backtest.applicabilityReason), asOfDate: asText(backtest.asOfDate),
      asOfPrice: asNumber(backtest.asOfPrice), landingDate: asText(backtest.landingDate), landingPrice: asNumber(backtest.landingPrice),
      benchmarkTicker: asText(backtest.benchmarkTicker), benchmarkStartPrice: asNumber(backtest.benchmarkStartPrice),
      benchmarkEndPrice: asNumber(backtest.benchmarkEndPrice), alternateBenchmarkTicker: asText(backtest.alternateBenchmarkTicker),
      reconstructedRecommendation: asText(backtest.reconstructedRecommendation), reconstructedSizing: asText(backtest.reconstructedSizing),
      reconstructed2xGate: asText(backtest.reconstructed2xGate), reconstructed2xRequiredPrice: asNumber(backtest.reconstructed2xRequiredPrice),
      reconstructedEventSetup: asText(backtest.reconstructedEventSetup), reconstructedTechnicalSetup: asText(backtest.reconstructedTechnicalSetup),
      actualReturn: asNumber(backtest.actualReturn), benchmarkReturn: asNumber(backtest.benchmarkReturn), relativeReturn: asNumber(backtest.relativeReturn),
      alternateBenchmarkReturn: asNumber(backtest.alternateBenchmarkReturn), scenarioHit: asText(backtest.scenarioHit), missType: asText(backtest.missType),
      scorecard: backtest.scorecard || {}, learning: asText(backtest.learning), dataQuality: asText(backtest.dataQuality), notes: asText(backtest.notes),
    },
    sources: (Array.isArray(data.sources) ? data.sources : (data.sources?.rows || [])).map((row) => Array.isArray(row) ? ({
      id: asText(row[0]), date: asText(row[1]), type: asText(row[2]), name: asText(row[3]), url: publicUrl(row[4]),
      period: asText(row[5]), use: asText(row[6]), confidence: asText(row[7]), notes: asText(row[8]),
    }) : ({
      id: asText(row.id), date: asText(row.publishedAt), type: asText(row.type), name: asText(row.title), url: publicUrl(row.url),
      period: asText(row.period || row.publishedAt), use: asText(row.use || `${asText(row.type)} evidence`), confidence: asText(row.authority || row.confidence), notes: asText(row.notes),
    })),
    checks,
    links: {
      googleSheet: publicUrl(args["sheet-url"]) || "",
      ...(driverModelUrl ? { driverModel: driverModelUrl } : {}),
    },
    audit: {
      generatedAt: new Date().toISOString(),
      sourceSnapshot: path.basename(args["research-data"]),
      writebackVersion: asText(writeback.version),
      publicationMode,
      ...(args._valuationEligibilityBinding ? {
        valuationEligibilitySha256: args._valuationEligibilityBinding.sha256,
      } : {}),
      ...(qualifiedPreprofit ? { valuationPolicy: qualifiedPreprofit.identity } : {}),
      ...(args._sheetBinding ? {
        runId: args._sheetBinding.runId,
        canonicalResearchSha256: args._sheetBinding.canonicalResearchSha256,
        sheet: {
          spreadsheetId: args._sheetBinding.spreadsheetId,
          url: args._sheetBinding.url,
          verifiedAt: args._sheetBinding.verifiedAt,
        },
      } : {}),
      ...(args._driverSheetBinding ? {
        driverSheet: {
          spreadsheetId: args._driverSheetBinding.spreadsheetId,
          url: args._driverSheetBinding.url,
          verifiedAt: args._driverSheetBinding.verifiedAt,
          modelSha256: args._driverSheetBinding.modelSha256,
          ...(args._driverSheetBinding.economicModelSha256 ? {
            economicModelSha256: args._driverSheetBinding.economicModelSha256,
            deliveryBindingSha256: args._driverSheetBinding.deliveryBindingSha256,
            readbackSha256: args._driverSheetBinding.readbackSha256,
          } : {}),
          ...(args._driverSheetBinding.sourceWorkbookSha256 ? { sourceWorkbookSha256: args._driverSheetBinding.sourceWorkbookSha256 } : {}),
        },
      } : {}),
    },
    ...(context?.memo ? { contextMemo: context.memo } : {}),
    ...(context ? { contextClaims: context.claims, contextBridges: context.bridges } : {}),
    ...(businessDrivers ? { businessDrivers } : {}),
    ...(gtmMarket ? { gtmMarket } : {}),
    ...(leadershipExecution ? { leadershipExecution } : {}),
    ...(executiveSummary ? { executiveSummary } : {}),
  };
}

async function writeRegistry() {
  const directory = path.join(siteRoot, "data", "reports");
  const files = (await fs.readdir(directory)).filter((file) => /^[A-Z0-9.-]+\.json$/.test(file)).sort();
  const imports = files.map((file, index) => `import report${index} from "./${file}";`).join("\n");
  const entries = files.map((file, index) => `  ${JSON.stringify(file.slice(0, -5))}: report${index} as unknown as StockResearchSnapshot,`).join("\n");
  const output = `import type { PublicationMode, StockResearchSnapshot } from "../../lib/report-types";\nimport { validateReportRegistry } from "../../lib/report-validation.mjs";\n${imports}\nimport publicationModes from "./publication-modes.json";\n\nconst unvalidatedRegistry: Record<string, StockResearchSnapshot> = {\n${entries}\n};\n\nexport const reportRegistry: Record<string, StockResearchSnapshot> = validateReportRegistry(\n  unvalidatedRegistry,\n  publicationModes as Record<string, PublicationMode>,\n);\nexport { publicationModes };\n`;
  await fs.writeFile(path.join(directory, "index.ts"), output, "utf8");
}

async function updatePublicationMode(ticker, mode) {
  const manifestPath = path.join(siteRoot, "data", "reports", "publication-modes.json");
  const manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"));
  manifest[ticker] = mode;
  const ordered = Object.fromEntries(Object.entries(manifest).sort(([left], [right]) => left.localeCompare(right)));
  await fs.writeFile(manifestPath, `${JSON.stringify(ordered, null, 2)}\n`, "utf8");
}

async function main() {
  const args = parseArgs(process.argv);
  const [researchDataText, writeback, checks] = await Promise.all([
    fs.readFile(path.resolve(args["research-data"]), "utf8"),
    fs.readFile(path.resolve(args.writeback), "utf8").then(JSON.parse),
    readChecks(path.resolve(args.inspect)),
  ]);
  const data = JSON.parse(researchDataText);
  if (args.mode === "research_only") {
    if (!args["valuation-eligibility"]) throw new Error("research_only publication requires --valuation-eligibility");
    const eligibilityBytes = await fs.readFile(path.resolve(args["valuation-eligibility"]));
    args._valuationEligibilityBinding = validateValuationEligibilityBinding({
      data,
      ticker: args.ticker,
      artifactBytes: eligibilityBytes,
    });
  }
  if (["full", "research_only"].includes(args.mode)) {
    if (!args["sheet-readback"]) throw new Error(`${args.mode} publication requires --sheet-readback after native Sheet verification`);
    const readback = JSON.parse(await fs.readFile(path.resolve(args["sheet-readback"]), "utf8"));
    const canonicalResearchSha256 = createHash("sha256").update(researchDataText).digest("hex");
    args._sheetBinding = validateSheetReadbackBinding({
      data,
      ticker: args.ticker,
      sheetUrl: args["sheet-url"],
      readback,
      canonicalResearchSha256,
    });
  }
  if (data.businessDrivers?.modelVersion === "business-drivers-v2") {
    if (!args["driver-sheet-readback"]) throw new Error("business-drivers-v2 publication requires --driver-sheet-readback after driver-model Sheet verification");
    const driverReadback = JSON.parse(await fs.readFile(path.resolve(args["driver-sheet-readback"]), "utf8"));
    const driverModelUrl = publicUrl(args["driver-model-url"] || data.businessDrivers.deliveryBinding?.googleSheetUrl || data.businessDrivers.googleSheetUrl);
    args._driverSheetBinding = validateDriverSheetReadbackBinding({
      data,
      ticker: args.ticker,
      driverModelUrl,
      readback: driverReadback,
    });
  }
  if (args["site-presentation"]) {
    const presentation = mapSitePresentation(JSON.parse(await fs.readFile(path.resolve(args["site-presentation"]), "utf8")));
    args._sitePresentation = await validateDistributionDownloads(presentation);
  }
  const snapshot = buildSnapshot(data, writeback, checks, args);
  assertContextIntegrity(snapshot);
  validatePublishedReport(snapshot, { mode: args.mode, expectedTicker: args.ticker });
  const outputPath = path.join(siteRoot, "data", "reports", `${args.ticker}.json`);
  const serializedSnapshot = `${JSON.stringify(snapshot, null, 2)}\n`;
  await fs.writeFile(outputPath, serializedSnapshot, "utf8");
  if (args["snapshot-output"]) {
    await fs.writeFile(path.resolve(args["snapshot-output"]), serializedSnapshot, "utf8");
  }
  await updatePublicationMode(args.ticker, args.mode);
  await writeRegistry();
  console.log(JSON.stringify({ outputPath, mode: args.mode, checks: checks.length, sources: snapshot.sources.length }, null, 2));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(error);
    process.exit(1);
  });
}

export {
  assertContextIntegrity,
  assertSafeSnapshot,
  buildSnapshot,
  mapBusinessDriversPayload,
  mapContextPayload,
  mapExecutiveSummaryPayload,
  mapGtmMarketPayload,
  mapLeadershipExecutionPayload,
  mapValuationEligibility,
  validateDriverSheetReadbackBinding,
  validateSheetReadbackBinding,
  validateValuationEligibilityBinding,
};
