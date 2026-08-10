import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, "..");

const SHEET_ORDER = [
  "Summary",
  "Market Landscape",
  "Context Bridge",
  "Financial History",
  "Earnings Tracker",
  "Balance Sheet & Debt",
  "Social Signals",
  "Technical Setup",
  "Competitive Position",
  "Game Theory",
  "Valuation Model",
  "Decision",
  "Sources & Audit",
  "Checks",
];

function indexedPreviewName(sheetName) {
  const sheetIndex = SHEET_ORDER.indexOf(sheetName);
  if (sheetIndex === -1) {
    throw new Error(`Cannot create a stable preview filename for unknown sheet: ${sheetName}`);
  }
  const slug = sheetName
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `${String(sheetIndex + 1).padStart(2, "0")}-${slug}.png`;
}

const DATA_QUALITY_VALUES = ["complete", "partial", "blocked"];

const WAVE_COUNT_VALUES = [
  "not_started",
  "impulse wave",
  "wave 2 pullback",
  "wave 3 continuation",
  "wave 4 consolidation",
  "wave 5 exhaustion",
  "A/B/C corrective bounce",
  "dead-cat bounce",
  "breakout retest",
  "gap-and-go",
  "failed breakout",
];

const BOUNCE_TYPE_VALUES = [
  "not_started",
  "impulse wave",
  "wave 2 pullback",
  "wave 3 continuation",
  "wave 4 consolidation",
  "wave 5 exhaustion",
  "A/B/C corrective bounce",
  "dead-cat bounce",
  "breakout retest",
  "gap-and-go",
  "failed breakout",
];

const WAVE_CONFIDENCE_VALUES = ["high", "medium", "low", "partial", "blocked", "not_started"];

const TECHNICAL_ACTION_VALUES = [
  "entry_supported",
  "wait_for_retest",
  "wait_for_reclaim",
  "no_technical_entry",
  "buy",
  "watch",
  "trade",
  "wait for retest",
  "do not chase",
  "avoid",
  "blocked",
  "not applicable",
];

const TECHNICAL_REQUIRED_VEHICLE_TERMS = ["buy", "trade", "leaps", "option", "event"];

const TECHNICAL_FIELDS = [
  ["as_of_date", "As-of Date"],
  ["price_source", "Price Source"],
  ["current_price", "Current Price"],
  ["52w_high", "52W High"],
  ["52w_low", "52W Low"],
  ["dma_20", "20 DMA"],
  ["dma_50", "50 DMA"],
  ["dma_100", "100 DMA"],
  ["dma_200", "200 DMA"],
  ["rsi", "RSI"],
  ["relative_strength_vs_benchmark", "Relative Strength vs Benchmark"],
  ["volume_vs_adv", "Volume vs ADV"],
  ["atr", "ATR"],
  ["nearest_support", "Nearest Support"],
  ["nearest_resistance", "Nearest Resistance"],
  ["gap_level", "Gap Level"],
  ["breakout_retest_status", "Breakout / Retest Status"],
  ["stop_level", "Stop Level"],
  ["buy_zone", "Buy Zone"],
  ["invalidation_level", "Invalidation Level"],
  ["wave_count_base", "Wave Count Base"],
  ["alternate_wave_count", "Alternate Wave Count"],
  ["bounce_type", "Bounce Type"],
  ["wave_confidence", "Wave Confidence"],
  ["technical_action", "Technical Action"],
];

const FINANCIAL_METRIC_ROWS = Object.freeze({
  "Revenue ($mm)": 6,
  "Gross Profit ($mm)": 8,
  "Opex ($mm)": 10,
  "EBITDA ($mm)": 12,
  "Diluted EPS": 14,
  "Operating Cash Flow ($mm)": 15,
  "Capex ($mm)": 16,
  "Cash & Equivalents ($mm)": 19,
  "Total Debt ($mm)": 20,
  "Diluted Shares (mm)": 23,
  "Operating Income ($mm)": 24,
});

const REQUIRED_FINANCIAL_METRICS = Object.freeze([
  "Revenue ($mm)",
  "Operating Income ($mm)",
  "Diluted Shares (mm)",
]);

const TECHNICAL_POSTURES = new Set([
  "entry_supported",
  "wait_for_retest",
  "wait_for_reclaim",
  "no_technical_entry",
]);

const V4_SCENARIO_SCHEMA_VERSION = "scenario-policy-v4";
const V4_POLICY_SET_VERSION = "valuation-policy-set-v2";
const V4_POLICY_ID = "preprofit_capital_intensive_peer_forward_gp";
const V4_METHOD_VERSION = "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1";
const V4_VALUATION_FORMULA_PROFILE = "peer_forward_gp_net_funding_v1";
const V4_SHARE_COUNT_SCHEMA_VERSION = "point-in-time-share-count-v1";
const V4_SHARE_COUNT_UNIT = "listed_security_equivalent_millions";
const V4_BASIC_SHARE_BASIS = "point_in_time_basic_shares_outstanding";
const V4_ORDINARY_CLAIM_BASIS = "gross_point_in_time_listed_security_equivalent_claim";
const V4_CLAIM_COVERAGE_BASIS = "issuer_disclosed_equity_claim_universe";
const V4_ORDINARY_DILUTION_DISPOSITIONS = new Set([
  "complete_with_claims",
  "complete_no_claims",
]);
const V4_SCENARIO_QUANTILE_CELLS = Object.freeze({
  bull: "$B$71",
  base: "$B$72",
  bear: "$B$73",
});
const V4_POLICY_IDENTITY_ROWS = Object.freeze([
  Object.freeze({ field: "policySetVersion", label: "Policy Set Version", row: 42 }),
  Object.freeze({ field: "policyId", label: "Policy ID", row: 43 }),
  Object.freeze({ field: "schemaVersion", label: "Schema Version", row: 44 }),
  Object.freeze({ field: "methodVersion", label: "Method Version", row: 45 }),
  Object.freeze({ field: "status", label: "Status", row: 46 }),
  Object.freeze({ field: "inputSha256", label: "Input SHA-256", row: 47 }),
  Object.freeze({ field: "targetInputSha256", label: "Target Input SHA-256", row: 48 }),
  Object.freeze({ field: "targetBlockSha256", label: "Target Block SHA-256", row: 49 }),
  Object.freeze({ field: "scenarioPolicySha256", label: "Scenario Policy SHA-256", row: 50 }),
]);
const V4_SHARE_SUMMARY_ROWS = Object.freeze({
  schemaVersion: 77,
  shareCountDate: 78,
  unit: 79,
  ordinaryDilutionDisposition: 80,
  coverage: 81,
  basicSharesOutstanding: 82,
  ordinaryDilutiveShares: 83,
  baseDilutedShares: 84,
});
const V4_ORDINARY_CLAIM_HEADER_ROW = 86;
const V4_ORDINARY_CLAIM_FIRST_ROW = 87;

const V5_SCENARIO_SCHEMA_VERSION = "scenario-policy-v5";
const V5_POLICY_SET_VERSION = "valuation-policy-set-v3";
const V5_POLICY_ID = V4_POLICY_ID;
const V5_METHOD_VERSION = "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2";
const V5_VALUATION_FORMULA_PROFILE = "peer_forward_gp_net_funding_capital_claims_v2";
const V5_SCENARIO_QUANTILE_CELLS = Object.freeze({
  bull: "$B$83",
  base: "$B$84",
  bear: "$B$85",
});
const V5_POLICY_IDENTITY_ROWS = V4_POLICY_IDENTITY_ROWS;
const V5_FUNDING_ROWS = Object.freeze({
  cashAndEquivalentsUsdMillions: 42,
  totalDebtUsdMillions: 43,
  convertibleDebtIncludedInTotalDebtUsdMillions: 44,
  straightDebtUsdMillions: 45,
  leaseLiabilitiesUsdMillions: 46,
  preferredEquityAnchorUsdMillions: 47,
  fixedPreferredClaimsUsdMillions: 48,
  nonControllingInterestsUsdMillions: 49,
  claimsBeforeConvertibleSettlementUsdMillions: 50,
  additionalCapitalClaimDistributionsUsdMillions: 51,
  ltmOperatingCashFlowUsdMillions: 52,
  annualizedLtmOperatingCashFlowUsdMillions: 53,
  forwardCumulativeOperatingCashFlowUsdMillions: 54,
  selectedOperatingCashFlowUsdMillions: 55,
  ltmCashCapexUsdMillions: 56,
  annualizedLtmCashCapexUsdMillions: 57,
  forwardCumulativeCashCapexUsdMillions: 58,
  selectedCashCapexUsdMillions: 59,
  commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions: 60,
});
const V5_PROFILE_ROW = 61;
const V5_HASH_ROWS = Object.freeze({
  inputSha256: 62,
  targetInputSha256: 63,
  targetBlockSha256: 64,
  scenarioPolicySha256: 65,
});
const V5_SOLVER_TOLERANCE_ROW = 66;
const V5_PEER_FIRST_ROW = 69;
const V5_PEER_LAST_ROW = 80;
const V5_QUANTILE_ROWS = Object.freeze({ q25: 83, q50: 84, q75: 85 });
const V5_SHARE_SUMMARY_ROWS = Object.freeze({
  schemaVersion: 89,
  shareCountDate: 90,
  unit: 91,
  ordinaryDilutionDisposition: 92,
  coverage: 93,
  basicSharesOutstanding: 94,
  ordinaryDilutiveShares: 95,
  baseDilutedShares: 96,
});
const V5_ORDINARY_CLAIM_HEADER_ROW = 98;
const V5_ORDINARY_CLAIM_FIRST_ROW = 99;

function finiteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function isResearchOnly(data = {}) {
  return data?.publication?.mode === "research_only";
}

function isV4ScenarioPolicy(policy) {
  return Boolean(
    policy
    && typeof policy === "object"
    && !Array.isArray(policy)
    && policy.schemaVersion === V4_SCENARIO_SCHEMA_VERSION
    && policy.policyId === V4_POLICY_ID
    && policy.methodVersion === V4_METHOD_VERSION
  );
}

function claimsV4ScenarioPolicy(data = {}) {
  const policy = data?.valuationModel?.scenarioPolicy;
  const declared = data?.valuationModel?.policy;
  return Boolean(
    policy
    && typeof policy === "object"
    && !Array.isArray(policy)
    && (
      policy.schemaVersion === V4_SCENARIO_SCHEMA_VERSION
      || policy.methodVersion === V4_METHOD_VERSION
      || (
        policy.policyId === V4_POLICY_ID
        && policy.schemaVersion !== V5_SCENARIO_SCHEMA_VERSION
        && policy.methodVersion !== V5_METHOD_VERSION
        && declared?.policySetVersion !== V5_POLICY_SET_VERSION
      )
    )
  ) || Boolean(
    declared
    && typeof declared === "object"
    && !Array.isArray(declared)
    && declared.policySetVersion === V4_POLICY_SET_VERSION
    && declared.policyId === V4_POLICY_ID
  );
}

function v4ScenarioPolicy(data = {}) {
  const policy = data?.valuationModel?.scenarioPolicy;
  if (!claimsV4ScenarioPolicy(data)) return null;
  if (!isV4ScenarioPolicy(policy)) {
    throw new Error("V4 scenario policy identity is incomplete or inconsistent.");
  }
  return policy;
}

function exactV4ValuationPolicyIdentity(data = {}) {
  const scenarioPolicy = v4ScenarioPolicy(data);
  if (!scenarioPolicy) return null;
  const expected = {
    policySetVersion: V4_POLICY_SET_VERSION,
    policyId: V4_POLICY_ID,
    schemaVersion: V4_SCENARIO_SCHEMA_VERSION,
    methodVersion: V4_METHOD_VERSION,
    inputSha256: scenarioPolicy.inputSha256,
    targetInputSha256: scenarioPolicy.targetInputSha256,
    targetBlockSha256: scenarioPolicy.targetBlockSha256,
    scenarioPolicySha256: scenarioPolicy.scenarioPolicySha256,
    status: "selected",
  };
  const sha256Pattern = /^[0-9a-f]{64}$/;
  for (const key of ["inputSha256", "targetInputSha256", "targetBlockSha256", "scenarioPolicySha256"]) {
    if (!sha256Pattern.test(String(expected[key] || ""))) {
      throw new Error(`V4 ${key} must be a lowercase SHA-256 digest.`);
    }
  }
  const declared = data?.valuationModel?.policy;
  if (!declared || typeof declared !== "object" || Array.isArray(declared)) {
    throw new Error("V4 valuationModel.policy must contain the selected policy identity.");
  }
  const expectedKeys = Object.keys(expected);
  if (
    Object.keys(declared).length !== expectedKeys.length
    || expectedKeys.some((key) => declared[key] !== expected[key])
  ) {
    throw new Error("V4 valuationModel.policy differs from the exact scenario-policy identity.");
  }
  return expected;
}

function isV5ScenarioPolicy(policy) {
  return Boolean(
    policy
    && typeof policy === "object"
    && !Array.isArray(policy)
    && policy.schemaVersion === V5_SCENARIO_SCHEMA_VERSION
    && policy.policyId === V5_POLICY_ID
    && policy.methodVersion === V5_METHOD_VERSION
  );
}

function claimsV5ScenarioPolicy(data = {}) {
  const policy = data?.valuationModel?.scenarioPolicy;
  const declared = data?.valuationModel?.policy;
  return Boolean(
    policy
    && typeof policy === "object"
    && !Array.isArray(policy)
    && (
      policy.schemaVersion === V5_SCENARIO_SCHEMA_VERSION
      || policy.methodVersion === V5_METHOD_VERSION
    )
  ) || Boolean(
    declared
    && typeof declared === "object"
    && !Array.isArray(declared)
    && declared.policySetVersion === V5_POLICY_SET_VERSION
    && declared.policyId === V5_POLICY_ID
  );
}

function v5ScenarioPolicy(data = {}) {
  const policy = data?.valuationModel?.scenarioPolicy;
  if (!claimsV5ScenarioPolicy(data)) return null;
  if (!isV5ScenarioPolicy(policy)) {
    throw new Error("V5 scenario policy identity is incomplete or inconsistent.");
  }
  return policy;
}

function exactV5ValuationPolicyIdentity(data = {}) {
  const scenarioPolicy = v5ScenarioPolicy(data);
  if (!scenarioPolicy) return null;
  const expected = {
    policySetVersion: V5_POLICY_SET_VERSION,
    policyId: V5_POLICY_ID,
    schemaVersion: V5_SCENARIO_SCHEMA_VERSION,
    methodVersion: V5_METHOD_VERSION,
    inputSha256: scenarioPolicy.inputSha256,
    targetInputSha256: scenarioPolicy.targetInputSha256,
    targetBlockSha256: scenarioPolicy.targetBlockSha256,
    scenarioPolicySha256: scenarioPolicy.scenarioPolicySha256,
    status: "selected",
  };
  const sha256Pattern = /^[0-9a-f]{64}$/;
  for (const key of Object.keys(V5_HASH_ROWS)) {
    if (!sha256Pattern.test(String(expected[key] || ""))) {
      throw new Error(`V5 ${key} must be a lowercase SHA-256 digest.`);
    }
  }
  const declared = data?.valuationModel?.policy;
  const expectedKeys = Object.keys(expected);
  if (
    !declared
    || typeof declared !== "object"
    || Array.isArray(declared)
    || Object.keys(declared).length !== expectedKeys.length
    || expectedKeys.some((key) => declared[key] !== expected[key])
  ) {
    throw new Error("V5 valuationModel.policy differs from the exact scenario-policy identity.");
  }
  return expected;
}

function v5WorkbookLayout({
  peerCount,
  ordinaryClaimCount,
  subjectCapitalClaimCount,
  peerOrdinaryClaimCount,
  peerCapitalClaimCount,
  thresholdGroupCount,
  convertibleClaimCount,
}) {
  const counts = {
    peerCount,
    ordinaryClaimCount,
    subjectCapitalClaimCount,
    peerOrdinaryClaimCount,
    peerCapitalClaimCount,
    thresholdGroupCount,
    convertibleClaimCount,
  };
  for (const [name, value] of Object.entries(counts)) {
    if (!Number.isInteger(value) || value < 0) {
      throw new Error(`V5 workbook layout ${name} must be a nonnegative integer.`);
    }
  }
  if (peerCount < 5 || peerCount > 12) {
    throw new Error("V5 workbook layout peerCount must be from 5 through 12.");
  }
  if (thresholdGroupCount > convertibleClaimCount) {
    throw new Error("V5 threshold groups cannot exceed convertible claims.");
  }
  const ordinaryClaimLast = V5_ORDINARY_CLAIM_FIRST_ROW + Math.max(1, ordinaryClaimCount) - 1;
  const subjectCapitalSection = ordinaryClaimLast + 2;
  const subjectCapitalHeader = subjectCapitalSection + 1;
  const subjectCapitalSummaryFirst = subjectCapitalHeader + 1;
  const subjectCapitalSummaryLast = subjectCapitalSummaryFirst + 6;
  const subjectClaimSection = subjectCapitalSummaryLast + 2;
  const subjectClaimHeader = subjectClaimSection + 1;
  const subjectClaimFirst = subjectClaimHeader + 1;
  const subjectClaimLast = subjectClaimFirst + Math.max(1, subjectCapitalClaimCount) - 1;
  const peerShareSection = subjectClaimLast + 2;
  const peerShareHeader = peerShareSection + 1;
  const peerShareFirst = peerShareHeader + 1;
  const peerShareLast = peerShareFirst + peerCount - 1;
  const peerOrdinarySection = peerShareLast + 2;
  const peerOrdinaryHeader = peerOrdinarySection + 1;
  const peerOrdinaryFirst = peerOrdinaryHeader + 1;
  const peerOrdinaryLast = peerOrdinaryFirst + Math.max(1, peerOrdinaryClaimCount) - 1;
  const peerCapitalSection = peerOrdinaryLast + 2;
  const peerCapitalHeader = peerCapitalSection + 1;
  const peerCapitalFirst = peerCapitalHeader + 1;
  const peerCapitalLast = peerCapitalFirst + Math.max(1, peerCapitalClaimCount) - 1;
  const solverGroupSection = peerCapitalLast + 2;
  const solverGroupHeader = solverGroupSection + 1;
  const solverGroupFirst = solverGroupHeader + 1;
  const solverGroupLast = solverGroupFirst + Math.max(1, thresholdGroupCount) - 1;
  const solverCandidateSection = solverGroupLast + 2;
  const solverCandidateHeader = solverCandidateSection + 1;
  const solverCandidateFirst = solverCandidateHeader + 1;
  const solverCandidateLast = solverCandidateFirst + 3 * (thresholdGroupCount + 1) - 1;
  const solverSummarySection = solverCandidateLast + 2;
  const solverSummaryHeader = solverSummarySection + 1;
  const solverSummaryRows = {
    bull: solverSummaryHeader + 1,
    base: solverSummaryHeader + 2,
    bear: solverSummaryHeader + 3,
  };
  const settlementSection = solverSummaryRows.bear + 2;
  const settlementHeader = settlementSection + 1;
  const settlementFirst = settlementHeader + 1;
  const settlementLast = settlementFirst + Math.max(1, 3 * convertibleClaimCount) - 1;
  const solverCandidateRows = {};
  let nextCandidate = solverCandidateFirst;
  for (const scenarioId of ["bull", "base", "bear"]) {
    solverCandidateRows[scenarioId] = Array.from(
      { length: thresholdGroupCount + 1 },
      (_, index) => nextCandidate + index,
    );
    nextCandidate += thresholdGroupCount + 1;
  }
  return {
    ...counts,
    ordinaryClaimLast,
    subjectCapitalSection,
    subjectCapitalHeader,
    subjectCapitalSummaryFirst,
    subjectCapitalSummaryLast,
    subjectClaimSection,
    subjectClaimHeader,
    subjectClaimFirst,
    subjectClaimLast,
    peerShareSection,
    peerShareHeader,
    peerShareFirst,
    peerShareLast,
    peerOrdinarySection,
    peerOrdinaryHeader,
    peerOrdinaryFirst,
    peerOrdinaryLast,
    peerCapitalSection,
    peerCapitalHeader,
    peerCapitalFirst,
    peerCapitalLast,
    solverGroupSection,
    solverGroupHeader,
    solverGroupFirst,
    solverGroupLast,
    solverCandidateSection,
    solverCandidateHeader,
    solverCandidateFirst,
    solverCandidateLast,
    solverCandidateRows,
    solverSummarySection,
    solverSummaryHeader,
    solverSummaryRows,
    settlementSection,
    settlementHeader,
    settlementFirst,
    settlementLast,
  };
}

function v4NumbersClose(left, right, tolerance = 1e-12) {
  if (!finiteNumber(left) || !finiteNumber(right)) return false;
  return Math.abs(left - right) <= tolerance * Math.max(1, Math.abs(left), Math.abs(right));
}

function v4ShareCountContract(scenarioPolicy) {
  const targetInputs = scenarioPolicy?.inputs?.targetInputs;
  if (!targetInputs || typeof targetInputs !== "object" || Array.isArray(targetInputs)) {
    throw new Error("Scenario Policy V4 inputs.targetInputs must be an object.");
  }
  const anchors = targetInputs.anchors;
  if (!anchors || typeof anchors !== "object" || Array.isArray(anchors)) {
    throw new Error("Scenario Policy V4 targetInputs.anchors must be an object.");
  }
  for (const forbidden of ["dilutedShares", "reportedDilutedShares", "basicSharesOutstanding"]) {
    if (Object.prototype.hasOwnProperty.call(anchors, forbidden)) {
      throw new Error(`Scenario Policy V4 cannot use the historical ${forbidden} anchor as its target denominator.`);
    }
  }

  const shareCountBasis = targetInputs.shareCountBasis;
  if (!shareCountBasis || typeof shareCountBasis !== "object" || Array.isArray(shareCountBasis)) {
    throw new Error("Scenario Policy V4 targetInputs.shareCountBasis must be an object.");
  }
  if (shareCountBasis.schemaVersion !== V4_SHARE_COUNT_SCHEMA_VERSION) {
    throw new Error(`V4 shareCountBasis.schemaVersion must be ${V4_SHARE_COUNT_SCHEMA_VERSION}.`);
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(shareCountBasis.shareCountDate || ""))) {
    throw new Error("V4 shareCountBasis.shareCountDate must be an ISO date.");
  }
  if (shareCountBasis.unit !== V4_SHARE_COUNT_UNIT) {
    throw new Error(`V4 shareCountBasis.unit must be ${V4_SHARE_COUNT_UNIT}.`);
  }
  if (!V4_ORDINARY_DILUTION_DISPOSITIONS.has(shareCountBasis.ordinaryDilutionDisposition)) {
    throw new Error("V4 shareCountBasis.ordinaryDilutionDisposition is unsupported.");
  }

  const basic = shareCountBasis.basicSharesOutstanding;
  if (!basic || typeof basic !== "object" || Array.isArray(basic)) {
    throw new Error("V4 shareCountBasis.basicSharesOutstanding must be an object.");
  }
  const basicShares = requireV4Number(basic.value, "V4 point-in-time basicSharesOutstanding.value");
  if (basicShares <= 0 || basic.basis !== V4_BASIC_SHARE_BASIS) {
    throw new Error("V4 point-in-time basic shares are missing, nonpositive, or use the wrong basis.");
  }
  canonicalSourceIds(basic.sourceIds, "V4 shareCountBasis.basicSharesOutstanding.sourceIds");
  canonicalSourceIds(basic.primarySourceIds, "V4 shareCountBasis.basicSharesOutstanding.primarySourceIds");

  const claims = shareCountBasis.ordinaryDilutiveClaims;
  if (!Array.isArray(claims)) {
    throw new Error("V4 shareCountBasis.ordinaryDilutiveClaims must be an array.");
  }
  if (shareCountBasis.ordinaryDilutionDisposition === "complete_with_claims" && claims.length === 0) {
    throw new Error("V4 complete_with_claims disposition requires visible ordinary claims.");
  }
  if (shareCountBasis.ordinaryDilutionDisposition === "complete_no_claims" && claims.length !== 0) {
    throw new Error("V4 complete_no_claims disposition conflicts with ordinary claims.");
  }
  const claimIds = new Set();
  let ordinaryDilutiveShares = 0;
  for (const [index, claim] of claims.entries()) {
    if (!claim || typeof claim !== "object" || Array.isArray(claim)) {
      throw new Error(`V4 ordinaryDilutiveClaims[${index}] must be an object.`);
    }
    const claimId = String(claim.claimId || "").trim();
    if (!claimId || claimIds.has(claimId)) {
      throw new Error(`V4 ordinaryDilutiveClaims[${index}].claimId is blank or duplicated.`);
    }
    if (!String(claim.claimType || "").trim() || claim.basis !== V4_ORDINARY_CLAIM_BASIS) {
      throw new Error(`V4 ordinaryDilutiveClaims[${index}] is missing its type or gross point-in-time basis.`);
    }
    const incrementalShares = requireV4Number(
      claim.incrementalShares,
      `V4 ordinaryDilutiveClaims[${index}].incrementalShares`,
    );
    if (incrementalShares <= 0) {
      throw new Error(`V4 ordinaryDilutiveClaims[${index}].incrementalShares must be positive.`);
    }
    canonicalSourceIds(claim.sourceIds, `V4 ordinaryDilutiveClaims[${index}].sourceIds`);
    canonicalSourceIds(claim.primarySourceIds, `V4 ordinaryDilutiveClaims[${index}].primarySourceIds`);
    claimIds.add(claimId);
    ordinaryDilutiveShares += incrementalShares;
  }

  const coverage = shareCountBasis.coverage;
  if (!coverage || typeof coverage !== "object" || Array.isArray(coverage)) {
    throw new Error("V4 shareCountBasis.coverage must be an object.");
  }
  if (coverage.status !== "complete" || coverage.basis !== V4_CLAIM_COVERAGE_BASIS) {
    throw new Error("V4 share-count coverage must be complete for the issuer-disclosed claim universe.");
  }
  canonicalSourceIds(coverage.sourceIds, "V4 shareCountBasis.coverage.sourceIds");
  canonicalSourceIds(coverage.primarySourceIds, "V4 shareCountBasis.coverage.primarySourceIds");

  const contingentEffects = targetInputs.contingentDilutionEffects;
  if (!Array.isArray(contingentEffects)) {
    throw new Error("V4 targetInputs.contingentDilutionEffects must be an array.");
  }
  for (const [index, effect] of contingentEffects.entries()) {
    const contingentClaimId = String(effect?.claimId || "").trim();
    if (claimIds.has(contingentClaimId)) {
      throw new Error(`V4 contingentDilutionEffects[${index}] overlaps the ordinary claim ledger.`);
    }
  }

  const baseDilutedShares = basicShares + ordinaryDilutiveShares;
  const derivedBlocks = [scenarioPolicy?.derived, scenarioPolicy?.targetBlock?.derived];
  for (const [index, derived] of derivedBlocks.entries()) {
    if (!derived || typeof derived !== "object" || Array.isArray(derived)) {
      throw new Error(`Scenario Policy V4 derived block ${index} must be an object.`);
    }
    for (const [field, expected] of [
      ["basicSharesOutstanding", basicShares],
      ["ordinaryDilutiveShares", ordinaryDilutiveShares],
      ["baseDilutedShares", baseDilutedShares],
    ]) {
      if (!v4NumbersClose(derived[field], expected)) {
        throw new Error(`Scenario Policy V4 derived.${field} does not reconcile to the point-in-time claim ledger.`);
      }
    }
  }

  return {
    shareCountBasis,
    basicShares,
    ordinaryDilutiveShares,
    baseDilutedShares,
    claims,
    claimLastRow: V4_ORDINARY_CLAIM_FIRST_ROW + Math.max(1, claims.length) - 1,
  };
}

function v5ShareBasisValues(shareCountBasis, pathLabel) {
  if (!shareCountBasis || typeof shareCountBasis !== "object" || Array.isArray(shareCountBasis)) {
    throw new Error(`${pathLabel} must be an object.`);
  }
  const basic = shareCountBasis.basicSharesOutstanding;
  const claims = shareCountBasis.ordinaryDilutiveClaims;
  const coverage = shareCountBasis.coverage;
  if (!basic || typeof basic !== "object" || Array.isArray(basic)) {
    throw new Error(`${pathLabel}.basicSharesOutstanding must be an object.`);
  }
  if (!Array.isArray(claims)) throw new Error(`${pathLabel}.ordinaryDilutiveClaims must be an array.`);
  if (!coverage || typeof coverage !== "object" || Array.isArray(coverage)) {
    throw new Error(`${pathLabel}.coverage must be an object.`);
  }
  const basicShares = requireV4Number(basic.value, `${pathLabel}.basicSharesOutstanding.value`);
  if (basicShares <= 0) throw new Error(`${pathLabel}.basicSharesOutstanding.value must be positive.`);
  let ordinaryDilutiveShares = 0;
  const ids = new Set();
  claims.forEach((claim, index) => {
    if (!claim || typeof claim !== "object" || Array.isArray(claim)) {
      throw new Error(`${pathLabel}.ordinaryDilutiveClaims[${index}] must be an object.`);
    }
    const claimId = String(claim.claimId || "").trim();
    if (!claimId || ids.has(claimId)) {
      throw new Error(`${pathLabel}.ordinaryDilutiveClaims[${index}].claimId is blank or duplicated.`);
    }
    const shares = requireV4Number(
      claim.incrementalShares,
      `${pathLabel}.ordinaryDilutiveClaims[${index}].incrementalShares`,
    );
    if (shares <= 0) throw new Error(`${pathLabel}.ordinaryDilutiveClaims[${index}] shares must be positive.`);
    canonicalSourceIds(claim.sourceIds, `${pathLabel}.ordinaryDilutiveClaims[${index}].sourceIds`);
    canonicalSourceIds(claim.primarySourceIds, `${pathLabel}.ordinaryDilutiveClaims[${index}].primarySourceIds`);
    ids.add(claimId);
    ordinaryDilutiveShares += shares;
  });
  canonicalSourceIds(coverage.sourceIds, `${pathLabel}.coverage.sourceIds`);
  canonicalSourceIds(coverage.primarySourceIds, `${pathLabel}.coverage.primarySourceIds`);
  return {
    shareCountBasis,
    basic,
    coverage,
    claims,
    basicShares,
    ordinaryDilutiveShares,
    baseDilutedShares: basicShares + ordinaryDilutiveShares,
  };
}

function v5PolicyContract(scenarioPolicy) {
  const targetInputs = scenarioPolicy?.inputs?.targetInputs;
  const targetBlock = scenarioPolicy?.targetBlock;
  if (!targetInputs || typeof targetInputs !== "object" || Array.isArray(targetInputs)) {
    throw new Error("Scenario Policy V5 inputs.targetInputs must be an object.");
  }
  if (!targetBlock || typeof targetBlock !== "object" || Array.isArray(targetBlock)) {
    throw new Error("Scenario Policy V5 targetBlock must be an object.");
  }
  const share = v5ShareBasisValues(targetInputs.shareCountBasis, "Scenario Policy V5 shareCountBasis");
  const capital = targetInputs.capitalClaimBasis;
  if (!capital || typeof capital !== "object" || Array.isArray(capital) || !Array.isArray(capital.claims)) {
    throw new Error("Scenario Policy V5 capitalClaimBasis must contain a claims array.");
  }
  canonicalSourceIds(capital.coverage?.sourceIds, "Scenario Policy V5 capitalClaimBasis.coverage.sourceIds");
  canonicalSourceIds(capital.coverage?.primarySourceIds, "Scenario Policy V5 capitalClaimBasis.coverage.primarySourceIds");
  const subjectClaims = capital.claims;
  const subjectConvertibles = subjectClaims.filter((claim) =>
    ["convertible_debt", "convertible_preferred"].includes(claim?.claimType));
  const thresholdValues = [...new Set(subjectConvertibles.map((claim, index) => {
    const senior = requireV4Number(claim?.seniorClaimValue, `V5 subject capital claim ${index}.seniorClaimValue`);
    const shares = requireV4Number(claim?.maximumConversionShares, `V5 subject capital claim ${index}.maximumConversionShares`);
    if (shares <= 0) throw new Error(`V5 subject capital claim ${index} maximum shares must be positive.`);
    return senior / shares;
  }))].sort((left, right) => left - right);
  const thresholdGroups = thresholdValues.map((threshold) => ({
    threshold,
    claims: subjectConvertibles
      .filter((claim) => claim.seniorClaimValue / claim.maximumConversionShares === threshold)
      .sort((left, right) => String(left.claimId).localeCompare(String(right.claimId))),
  }));

  const peerInputs = targetInputs.peerSet?.observations;
  const observations = targetBlock.peerYieldDistribution?.observations;
  if (!Array.isArray(peerInputs) || !Array.isArray(observations) || observations.length < 5 || observations.length > 12) {
    throw new Error("Scenario Policy V5 requires matching 5-12 peer input and target rows.");
  }
  const peerInputById = new Map(peerInputs.map((peer) => [peer?.peerId, peer]));
  if (peerInputById.size !== peerInputs.length || peerInputs.length !== observations.length) {
    throw new Error("Scenario Policy V5 peer input IDs are missing, duplicated, or incomplete.");
  }
  const peerRows = [];
  const peerOrdinaryRows = [];
  const peerCapitalRows = [];
  observations.forEach((observation, index) => {
    const peerInput = peerInputById.get(observation?.peerId);
    if (!peerInput) throw new Error(`Scenario Policy V5 peer observation ${index} lacks an input ledger.`);
    const peerShare = v5ShareBasisValues(
      peerInput.shareCountBasis,
      `Scenario Policy V5 peer ${observation.peerId} shareCountBasis`,
    );
    const peerCapital = peerInput.capitalClaimBasis;
    if (!peerCapital || typeof peerCapital !== "object" || Array.isArray(peerCapital) || !Array.isArray(peerCapital.claims)) {
      throw new Error(`Scenario Policy V5 peer ${observation.peerId} capitalClaimBasis is incomplete.`);
    }
    peerRows.push({ input: peerInput, observation, share: peerShare, capital: peerCapital });
    peerShare.claims.forEach((claim) => peerOrdinaryRows.push({ peerId: observation.peerId, claim }));
    peerCapital.claims.forEach((claim) => peerCapitalRows.push({ peerId: observation.peerId, claim }));
  });
  const scenarioRows = targetBlock.scenarios;
  if (!Array.isArray(scenarioRows)) throw new Error("Scenario Policy V5 targetBlock.scenarios must be an array.");
  const targetScenarios = new Map(scenarioRows.map((row) => [row?.id, row]));
  if (targetScenarios.size !== 3 || !["bear", "base", "bull"].every((id) => targetScenarios.has(id))) {
    throw new Error("Scenario Policy V5 must contain exactly bear/base/bull target scenarios.");
  }
  const layout = v5WorkbookLayout({
    peerCount: peerRows.length,
    ordinaryClaimCount: share.claims.length,
    subjectCapitalClaimCount: subjectClaims.length,
    peerOrdinaryClaimCount: peerOrdinaryRows.length,
    peerCapitalClaimCount: peerCapitalRows.length,
    thresholdGroupCount: thresholdGroups.length,
    convertibleClaimCount: subjectConvertibles.length,
  });
  return {
    targetInputs,
    targetBlock,
    share,
    capital,
    subjectClaims,
    subjectConvertibles,
    thresholdGroups,
    peerRows,
    peerOrdinaryRows,
    peerCapitalRows,
    targetScenarios,
    layout,
  };
}

function researchOnlyValuation(data = {}) {
  const canonical = data?.valuationModel;
  if (canonical && typeof canonical === "object" && !Array.isArray(canonical)) {
    return canonical;
  }
  const legacy = data?.valuation;
  return legacy && typeof legacy === "object" && !Array.isArray(legacy)
    ? legacy
    : {};
}

function researchOnlyDecision(data = {}) {
  const decision = data?.decision;
  return decision && typeof decision === "object" && !Array.isArray(decision)
    ? decision
    : {};
}

function reportedAnchorValue(anchor) {
  const value = anchor && typeof anchor === "object" && !Array.isArray(anchor)
    ? anchor.value
    : anchor;
  return finiteNumber(value) ? value : null;
}

function canonicalSourceIds(value, pathLabel) {
  if (!Array.isArray(value) || value.length === 0) {
    throw new Error(`${pathLabel} must be a nonempty source-ID array.`);
  }
  const sourceIds = value.map((sourceId) => {
    if (typeof sourceId !== "string" || !sourceId.trim()) {
      throw new Error(`${pathLabel} must contain only nonblank source-ID strings.`);
    }
    return sourceId;
  });
  if (new Set(sourceIds).size !== sourceIds.length) {
    throw new Error(`${pathLabel} must not contain duplicate source IDs.`);
  }
  return sourceIds;
}

function canonicalFinancialHistory(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("financialHistory must be an object.");
  }
  const headers = value.headers;
  if (!Array.isArray(headers) || headers.length !== 6 || headers.some((header) => typeof header !== "string" || !header.trim())) {
    throw new Error("financialHistory.headers must contain exactly six nonblank period labels.");
  }
  if (new Set(headers).size !== headers.length) {
    throw new Error("financialHistory.headers must contain six distinct period labels.");
  }

  const valuesByMetric = value.valuesByMetric;
  const sourceIds = value.sourceIds;
  const notes = value.notes == null ? {} : value.notes;
  if (!valuesByMetric || typeof valuesByMetric !== "object" || Array.isArray(valuesByMetric)) {
    throw new Error("financialHistory.valuesByMetric must be an object.");
  }
  if (!sourceIds || typeof sourceIds !== "object" || Array.isArray(sourceIds)) {
    throw new Error("financialHistory.sourceIds must be an object.");
  }
  if (!notes || typeof notes !== "object" || Array.isArray(notes)) {
    throw new Error("financialHistory.notes must be an object when provided.");
  }

  const allowed = new Set(Object.keys(FINANCIAL_METRIC_ROWS));
  for (const [label, objectValue] of [
    ["financialHistory.valuesByMetric", valuesByMetric],
    ["financialHistory.sourceIds", sourceIds],
    ["financialHistory.notes", notes],
  ]) {
    const unknown = Object.keys(objectValue).filter((metric) => !allowed.has(metric));
    if (unknown.length) throw new Error(`${label} contains unsupported metrics: ${unknown.join(", ")}.`);
  }

  const valueMetrics = Object.keys(valuesByMetric);
  const sourceMetrics = Object.keys(sourceIds);
  if (valueMetrics.length !== sourceMetrics.length || valueMetrics.some((metric) => !Object.hasOwn(sourceIds, metric))) {
    throw new Error("financialHistory.sourceIds keys must exactly match valuesByMetric keys.");
  }
  for (const metric of Object.keys(notes)) {
    if (!Object.hasOwn(valuesByMetric, metric)) {
      throw new Error(`financialHistory.notes.${metric} has no matching valuesByMetric row.`);
    }
    if (typeof notes[metric] !== "string") {
      throw new Error(`financialHistory.notes.${metric} must be a string.`);
    }
  }

  for (const metric of valueMetrics) {
    const metricValues = valuesByMetric[metric];
    if (!Array.isArray(metricValues) || metricValues.length !== 6) {
      throw new Error(`financialHistory.valuesByMetric.${metric} must contain exactly six periods.`);
    }
    if (metricValues.some((item) => item !== null && !finiteNumber(item))) {
      throw new Error(`financialHistory.valuesByMetric.${metric} may contain only finite numbers or null.`);
    }
    if (!metricValues.some(finiteNumber)) {
      throw new Error(`financialHistory.valuesByMetric.${metric} must contain at least one populated number.`);
    }
    canonicalSourceIds(sourceIds[metric], `financialHistory.sourceIds.${metric}`);
  }
  for (const metric of REQUIRED_FINANCIAL_METRICS) {
    if (!Object.hasOwn(valuesByMetric, metric)) {
      throw new Error(`financialHistory.valuesByMetric.${metric} is required.`);
    }
  }
  return { headers, valuesByMetric, sourceIds, notes };
}

function canonicalEarningsRows(value, pathLabel, maximumRows) {
  if (value == null) return [];
  if (!Array.isArray(value) || value.length > maximumRows) {
    throw new Error(`${pathLabel} must be an array with at most ${maximumRows} rows.`);
  }
  return value.map((row, index) => {
    if (!Array.isArray(row) || row.length !== 12) {
      throw new Error(`${pathLabel}[${index}] must contain exactly 12 columns.`);
    }
    return row;
  });
}

function parseArgs(argv) {
  const args = {
    date: new Date().toISOString().slice(0, 10),
    outputDir: path.join(root, "outputs", "stock-research"),
    mode: "full",
    benchmark: "SPY",
    recommendation: "TBD",
    dataQuality: "partial",
    linkedFile: "",
    researchDataPath: "",
  };
  for (let i = 2; i < argv.length; i += 1) {
    const arg = argv[i];
    if (!arg.startsWith("--")) continue;
    const key = arg.slice(2);
    const value = argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[++i] : true;
    args[key] = value;
  }
  if (!args.ticker) {
    throw new Error("Missing required --ticker argument.");
  }
  if (args.outputPath === true || args.previewDir === true) {
    throw new Error("--outputPath and --previewDir require explicit path values.");
  }
  args.ticker = String(args.ticker).trim().toUpperCase();
  if (!/^[A-Z0-9.-]{1,12}$/.test(args.ticker)) {
    throw new Error("Ticker must be 1-12 chars using A-Z, 0-9, dot, or hyphen.");
  }
  args.company = args.company || args.ticker;
  args.question = args.question || `Research ${args.ticker}`;
  args.analysisId = args.analysisId || `${args.ticker}-${args.date}`;
  args.forecastId = args.forecastId || `${args.ticker}-SHARES-${args.date}`;
  args.ideaId = args.ideaId || `IDEA-${args.ticker}-${args.date}`;
  return args;
}

function colName(index) {
  let n = index + 1;
  let out = "";
  while (n > 0) {
    const rem = (n - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}

function safeFileStem(value) {
  return String(value).replace(/[^A-Za-z0-9._-]/g, "_").replace(/_+/g, "_");
}

function setWidths(sheet, widths) {
  widths.forEach((width, idx) => {
    try {
      sheet.getRange(`${colName(idx)}:${colName(idx)}`).format.columnWidthPx = width;
    } catch {
      // Visual formatting only.
    }
  });
}

function getSheet(workbook, name) {
  try {
    return workbook.worksheets.getItem(name);
  } catch {
    return workbook.worksheets.add(name);
  }
}

function initializeSheets(workbook) {
  for (const sheetName of SHEET_ORDER) {
    getSheet(workbook, sheetName);
  }
}

function wrapRange(sheet, rangeAddress) {
  try {
    sheet.getRange(rangeAddress).format.wrapText = true;
  } catch {
    // Visual formatting only.
  }
}

function applyHeaderFill(range, fill = "#D9EAF7", font = {}) {
  range.format = {
    fill,
    font: { bold: true, ...font },
  };
}

function applyTitleFill(range, fill = "#1F4E78") {
  range.format = {
    fill,
    font: { bold: true, color: "#FFFFFF", size: 15 },
  };
}

function addListValidation(range, values) {
  range.dataValidation = { rule: { type: "list", values } };
}

function normalizeDataQuality(value) {
  const lower = String(value || "").trim().toLowerCase();
  if (lower === "blocked" || lower.includes("blocked")) return "blocked";
  if (lower === "partial" || lower.includes("partial")) return "partial";
  if (lower === "complete" || lower.startsWith("complete ")) return "complete";
  return "partial";
}

function dataQualityNotes(value, explicitNotes = "") {
  if (explicitNotes) return explicitNotes;
  const lower = String(value || "").trim().toLowerCase();
  if (!lower || DATA_QUALITY_VALUES.includes(lower)) return "";
  return String(value);
}

function technicalIsRequiredFormula(decisionValueRef = "'Decision'!B6", vehicleValueRef = "'Decision'!B8") {
  const text = `LOWER(${decisionValueRef}&" "&${vehicleValueRef})`;
  const terms = TECHNICAL_REQUIRED_VEHICLE_TERMS.map((term) => `ISNUMBER(SEARCH("${term}",${text}))`);
  const negativeActions = ["no new", "pass on new", "avoid", "no trade", "not recommended", "watch; no"].map((term) => `ISNUMBER(SEARCH("${term}",${text}))`);
  return `AND(OR(${terms.join(",")}),NOT(OR(${negativeActions.join(",")})))`;
}

function firstArray(...candidates) {
  let fallback = [];
  for (const candidate of candidates) {
    const rows = Array.isArray(candidate) ? candidate : candidate && Array.isArray(candidate.rows) ? candidate.rows : null;
    if (!rows) continue;
    if (rows.length) return rows;
    fallback = rows;
  }
  return fallback;
}

function contextClaimsFromData(data = {}) {
  const memo = data.contextMemo && typeof data.contextMemo === "object" ? data.contextMemo : {};
  const packet = data.contextPacket && typeof data.contextPacket === "object"
    ? data.contextPacket
    : memo.contextPacket && typeof memo.contextPacket === "object"
      ? memo.contextPacket
      : memo;
  return firstArray(data.contextClaims, packet.claims, memo.contextClaims, memo.claims);
}

function contextBridgesFromData(data = {}) {
  const memo = data.contextMemo && typeof data.contextMemo === "object" ? data.contextMemo : {};
  const packet = data.contextPacket && typeof data.contextPacket === "object"
    ? data.contextPacket
    : memo.contextPacket && typeof memo.contextPacket === "object"
      ? memo.contextPacket
      : memo;
  return firstArray(
    data.contextBridges,
    packet.proposedBridges,
    packet.contextBridges,
    packet.bridges,
    memo.contextBridges,
    memo.proposedBridges,
    memo.bridges,
  );
}

function contextBridgeLayout(data = {}) {
  const claimCapacity = Math.max(8, contextClaimsFromData(data).length);
  const bridgeCapacity = Math.max(8, contextBridgesFromData(data).length);
  const claimHeaderRow = 5;
  const claimFirstRow = claimHeaderRow + 1;
  const claimLastRow = claimHeaderRow + claimCapacity;
  const bridgeSectionRow = claimLastRow + 2;
  const bridgeHeaderRow = bridgeSectionRow + 1;
  const bridgeFirstRow = bridgeHeaderRow + 1;
  const bridgeLastRow = bridgeHeaderRow + bridgeCapacity;
  return {
    claimCapacity,
    bridgeCapacity,
    claimHeaderRow,
    claimFirstRow,
    claimLastRow,
    bridgeSectionRow,
    bridgeHeaderRow,
    bridgeFirstRow,
    bridgeLastRow,
    contextEndRow: bridgeLastRow,
  };
}

function workbookLayout(data = {}) {
  const sourceRows = sourceRowsFromData(data).length;
  const sourceCapacity = Math.max(20, sourceRows);
  return {
    sourceCapacity,
    sourceEndRow: 4 + sourceCapacity,
    context: contextBridgeLayout(data),
  };
}

function sourceRowsFromData(data) {
  if (Array.isArray(data?.sources?.rows)) return normalizeResearchRows(data.sources.rows, 9);
  if (!Array.isArray(data?.sources)) return [];
  return data.sources.map((source) => [
    source?.id || "",
    source?.publishedAt || source?.asOfDate || "",
    source?.type || "",
    source?.title || source?.name || "",
    source?.url || source?.path || "",
    source?.filingPeriod || source?.filing_period || "",
    Array.isArray(source?.itemsSupported) ? source.itemsSupported.join(", ") : source?.itemsSupported || source?.claim || "",
    source?.primary === true ? "primary" : source?.confidence || source?.authority || "",
    source?.notes || "",
  ].map(cellValue));
}

function joinedIds(value) {
  if (Array.isArray(value)) return value.map((item) => String(item || "").trim()).filter(Boolean).join(", ");
  return String(value || "").trim();
}

function bridgeValue(bridge, key, arrayIndex) {
  if (Array.isArray(bridge)) return bridge[arrayIndex];
  if (!bridge || typeof bridge !== "object") return "";
  return bridge[key];
}

function bridgeStatuses(bridge) {
  const rawStatus = String(bridgeValue(bridge, "status", 9) || "").trim().toLowerCase();
  let proposalStatus = String(
    bridgeValue(bridge, "proposalStatus", 8)
      || bridgeValue(bridge, "contextStatus", 8)
      || (["supporting_only", "proposed"].includes(rawStatus) ? rawStatus : ""),
  ).trim().toLowerCase();
  const underwritingStatus = String(
    bridgeValue(bridge, "underwritingStatus", 9)
      || bridgeValue(bridge, "validationStatus", 9)
      || (["applied", "rejected"].includes(rawStatus) ? rawStatus : ""),
  ).trim().toLowerCase();
  if (!proposalStatus && ["applied", "rejected"].includes(underwritingStatus)) proposalStatus = "proposed";
  if (!proposalStatus && underwritingStatus === "supporting_only") proposalStatus = "supporting_only";
  return { proposalStatus, underwritingStatus };
}

function bridgeIsApplied(bridge) {
  return bridgeStatuses(bridge).underwritingStatus === "applied";
}

function bridgeId(bridge) {
  return String(bridgeValue(bridge, "bridgeId", 0) || bridgeValue(bridge, "id", 0) || "").trim();
}

function bridgeDestination(bridge) {
  return String(bridgeValue(bridge, "destination", 2) || "").trim().toLowerCase();
}

function bridgeTarget(bridge) {
  return String(bridgeValue(bridge, "target", 3) || "").trim().toLowerCase();
}

function bridgeScenario(bridge) {
  return String(bridgeValue(bridge, "scenario", 4) || "").trim().toLowerCase();
}

function appliedBridgeIdsForScenario(data, scenarioName) {
  const expected = String(scenarioName || "").trim().toLowerCase();
  return contextBridgesFromData(data)
    .filter((bridge) => bridgeIsApplied(bridge) && bridgeDestination(bridge) === "model" && bridgeScenario(bridge) === expected)
    .map(bridgeId)
    .filter(Boolean);
}

function appliedBridgeIdsForMemoTarget(data, target) {
  const expected = String(target || "").trim().toLowerCase();
  return contextBridgesFromData(data)
    .filter((bridge) => bridgeIsApplied(bridge) && bridgeDestination(bridge) === "memo" && bridgeTarget(bridge) === expected)
    .map(bridgeId)
    .filter(Boolean);
}

function applyReadableTextDefaults(workbook, layout = {}) {
  const sourceEndRow = layout.sourceEndRow || 24;
  const contextEndRow = layout.contextEndRow || 24;
  const specs = [
    {
      name: "Summary",
      wrap: "A1:H58",
      widths: [160, 330, 330, 360, 85, 150, 180, 420],
    },
    {
      name: "Market Landscape",
      wrap: "A1:J28",
      widths: [230, 230, 230, 320, 320, 320, 230, 320, 180, 420],
    },
    {
      name: "Context Bridge",
      wrap: `A1:R${contextEndRow}`,
      widths: [135, 145, 150, 140, 140, 135, 220, 220, 220, 150, 330, 380, 110, 170, 125, 300, 300, 120],
    },
    {
      name: "Financial History",
      wrap: "A1:I25",
      widths: [220, 105, 105, 105, 105, 105, 105, 160, 420],
    },
    {
      name: "Earnings Tracker",
      wrap: "A1:L48",
      widths: [150, 130, 160, 160, 160, 150, 220, 220, 220, 180, 160, 460],
    },
    {
      name: "Balance Sheet & Debt",
      wrap: "A1:L35",
      widths: [190, 130, 125, 125, 125, 125, 125, 105, 130, 150, 160, 420],
    },
    {
      name: "Social Signals",
      wrap: "A1:O17",
      widths: [110, 110, 220, 220, 120, 150, 190, 120, 130, 145, 520, 140, 150, 180, 380],
    },
    {
      name: "Technical Setup",
      wrap: "A1:F90",
      widths: [210, 280, 230, 110, 480, 260],
    },
    {
      name: "Competitive Position",
      wrap: "A1:I23",
      widths: [210, 105, 390, 390, 150, 150, 170, 120, 320],
    },
    {
      name: "Game Theory",
      wrap: "A1:I19",
      widths: [170, 200, 300, 300, 300, 300, 120, 170, 320],
    },
    {
      name: "Valuation Model",
      wrap: "A1:L38",
      widths: [260, 220, 220, 420, 150, 200, 150, 140, 140, 520, 160, 260],
    },
    {
      name: "Decision",
      wrap: "A1:I47",
      widths: [210, 360, 460, 240, 240, 240, 240, 240, 120],
    },
    {
      name: "Sources & Audit",
      wrap: `A1:I${sourceEndRow + 1}`,
      widths: [130, 110, 130, 220, 520, 130, 360, 120, 360],
    },
    {
      name: "Checks",
      wrap: "A1:G27",
      widths: [100, 270, 90, 420, 170, 170, 130],
    },
  ];

  for (const spec of specs) {
    let sheet;
    try {
      sheet = workbook.worksheets.getItem(spec.name);
    } catch {
      continue;
    }
    wrapRange(sheet, spec.wrap);
    setWidths(sheet, spec.widths);
    try {
      sheet.getUsedRange(true).format.autofitRows();
    } catch {
      // Visual formatting only.
    }
    if (spec.name === "Earnings Tracker") {
      sheet.getRange("A39:G39").format.rowHeightPx = 88;
      sheet.getRange("A41:G41").format.rowHeightPx = 68;
      sheet.getRange("A43:G43").format.rowHeightPx = 78;
      sheet.getRange("A44:G44").format.rowHeightPx = 96;
      sheet.getRange("A47:G47").format.rowHeightPx = 78;
    }
  }
}

function title(sheet, text, subtitle, cols = 8) {
  sheet.showGridLines = false;
  const titleRange = sheet.getRangeByIndexes(0, 0, 1, cols);
  titleRange.merge();
  titleRange.values = [[text]];
  applyTitleFill(titleRange);
  titleRange.format.rowHeightPx = 30;
  if (subtitle) {
    const sub = sheet.getRangeByIndexes(1, 0, 1, cols);
    sub.merge();
    sub.values = [[subtitle]];
    sub.format.font = { italic: true, color: "#666666" };
    sub.format.wrapText = true;
  }
}

function section(sheet, row, text, cols = 8) {
  const range = sheet.getRangeByIndexes(row - 1, 0, 1, cols);
  range.merge();
  range.values = [[text]];
  applyHeaderFill(range, "#D9EAF7", { color: "#000000" });
  range.format.borders = { preset: "outside", style: "thin", color: "#9EADBA" };
}

function writeTable(sheet, startRow, startCol, headers, rows) {
  const values = [headers, ...rows];
  const range = sheet.getRangeByIndexes(startRow - 1, startCol - 1, values.length, headers.length);
  range.values = values;
  const header = sheet.getRangeByIndexes(startRow - 1, startCol - 1, 1, headers.length);
  applyHeaderFill(header);
  header.format.wrapText = true;
  if (rows.length) {
    const body = sheet.getRangeByIndexes(startRow, startCol - 1, rows.length, headers.length);
    body.format.borders = {
      insideHorizontal: { style: "thin", color: "#E6EEF5" },
      top: { style: "thin", color: "#B8C7D1" },
    };
  }
  return { firstDataRow: startRow + 1, lastDataRow: startRow + rows.length };
}

function inputRange(range) {
  range.format.font = { color: "#0000FF" };
  range.format.fill = "#FFF2CC";
}

function formulaRange(range) {
  range.format.font = { color: "#000000" };
}

function addSummary(workbook, args, data = {}) {
  const sheet = getSheet(workbook, "Summary");
  const researchOnly = isResearchOnly(data);
  title(
    sheet,
    `${args.ticker} Investment Analysis`,
    researchOnly
      ? "Research-only release. Valuation policy is ineligible, so no recommendation, target, expected return, 2x verdict, valuation ceiling, or actionable range is issued."
      : "Start here: recommendation, setup, 2x gate, and the numbers behind the call.",
    8,
  );
  section(sheet, 4, "Research Setup", 8);
  const setup = [
    ["Ticker", args.ticker, "Primary public ticker"],
    ["Company", args.company, "Legal/company name"],
    ["Analysis Date", args.date, "YYYY-MM-DD"],
    ["User Question", args.question, "Original research prompt"],
    ["Default Benchmark", args.benchmark, "SPY unless a sector/growth benchmark is better"],
    ["Workflow Mode", researchOnly ? "research_only" : args.mode, "full decision release or research-only policy-ineligible release"],
    ["Recommendation", `='Decision'!B6`, "Pulled from Decision tab"],
    ["Vehicle", `='Decision'!B8`, "Shares, LEAPS, short-term trade, options, pass, or watch"],
    ["Data Quality", `='Decision'!B27`, "complete, partial, or blocked"],
  ];
  sheet.getRange("A5:C13").values = setup;
  sheet.getRange("A5:A13").format.font = { bold: true };
  inputRange(sheet.getRange("B5:B10"));
  formulaRange(sheet.getRange("B11:B13"));
  sheet.getRange("A14:C15").values = [
    ["Market / Field", "='Market Landscape'!B6", "Across-before-down arena being assessed before the company dive"],
    ["Landscape Read", "='Market Landscape'!J6", "Why the market structure does or does not create room for the target company"],
  ];
  sheet.getRange("A14:A15").format.font = { bold: true };
  sheet.getRange("B14:B15").format.wrapText = true;
  formulaRange(sheet.getRange("B14:B15"));
  section(sheet, 16, "Executive Decision Snapshot", 8);
  sheet.getRange("A17:H26").values = [
    ["Decision Question", "Answer", "Linked Numbers", "Interpretation", "Status", "Owner Tab", "Source ID", "Action / Notes"],
    ["Final call", "='Decision'!B6", "='Decision'!B8", researchOnly ? "The investment decision was not issued because valuation policy is ineligible." : "Recommendation and vehicle must both clear the bar before capital is used.", researchOnly ? "N/A" : '=IF(AND(B18<>"TBD",B18<>""),"OK","CHECK")', "Decision", "", ""],
    ["Setup / buy range", "='Decision'!B9", "Entry range / required setup", "This is the practical action answer: buy range, watch condition, or no-buy reason.", '=IF(B19<>"","OK","CHECK")', "Decision", "", "Required before sizing."],
    ["Technical / chart setup", '=IF(\'Technical Setup\'!B30<>"",\'Technical Setup\'!B30,"Pending technical setup")', '=IF(OR(\'Technical Setup\'!B19<>"",\'Technical Setup\'!B20<>""),"Support: "&IF(LEN(\'Technical Setup\'!B19)>95,LEFT(\'Technical Setup\'!B19,95)&"...",\'Technical Setup\'!B19)&"; Resistance: "&IF(LEN(\'Technical Setup\'!B20)>70,LEFT(\'Technical Setup\'!B20,70)&"...",\'Technical Setup\'!B20),"Pending support/resistance")', "Chart work can support or block entry timing, sizing, stop, and chase/no-chase. It cannot override valuation.", '=IF(B20<>"Pending technical setup","OK","CHECK")', "Technical Setup", "", "Requires source, support, resistance, stop/invalidation when used for buy/trade/event setups."],
    ["2x upside gate", researchOnly ? "Not issued — valuation policy ineligible" : '=IF(OR(NOT(ISNUMBER(\'Valuation Model\'!B6)),NOT(ISNUMBER(\'Valuation Model\'!G17))),"Pending quote/target",IF(\'Valuation Model\'!G17/\'Valuation Model\'!B6>=2,"Pass: bull case >= 2x","Fail: bull case < 2x"))', researchOnly ? "Arithmetic 2x hurdle only" : "Bull target / current price", "A 2x verdict requires a controlled valuation; the arithmetic hurdle alone is not a verdict.", researchOnly ? "N/A" : '=IF(B21="Pending quote/target","CHECK","OK")', "Valuation Model", "", ""],
    ["Catalyst / event setup", '=IFERROR(LOOKUP(2,1/(\'Earnings Tracker\'!G17:G26<>""),\'Earnings Tracker\'!G17:G26),"Pending catalyst setup")', '=IFERROR(LOOKUP(2,1/(\'Earnings Tracker\'!H17:H26<>""),\'Earnings Tracker\'!H17:H26),"")', "Separate pre-event trade setup from post-event chase and long-term 2x allocation.", '=IF(B22<>"Pending catalyst setup","OK","CHECK")', "Earnings Tracker", "", "Required when earnings or another discrete catalyst can move the stock."],
    ["Bull case", researchOnly ? "Not issued" : '=IF(AND(ISNUMBER(\'Valuation Model\'!G17),ISNUMBER(\'Valuation Model\'!H17)),TEXT(\'Valuation Model\'!G17,"$0.00")&" / "&TEXT(\'Valuation Model\'!H17,"0.0%"),"Pending scenario")', researchOnly ? "Policy-ineligible valuation" : '=IF(\'Valuation Model\'!J17<>"",\'Valuation Model\'!J17,"")', "Upside case must be tied to revenue, margin, multiple, catalyst, and competitive-position evidence.", researchOnly ? "N/A" : '=IF(ISNUMBER(\'Valuation Model\'!G17),"OK","CHECK")', "Valuation Model", "", ""],
    ["Base case", researchOnly ? "Not issued" : '=IF(AND(ISNUMBER(\'Valuation Model\'!G18),ISNUMBER(\'Valuation Model\'!H18)),TEXT(\'Valuation Model\'!G18,"$0.00")&" / "&TEXT(\'Valuation Model\'!H18,"0.0%"),"Pending scenario")', researchOnly ? "Policy-ineligible valuation" : '=IF(\'Valuation Model\'!J18<>"",\'Valuation Model\'!J18,"")', "Middle case should be reasonable enough to compare against simply buying SPY.", researchOnly ? "N/A" : '=IF(ISNUMBER(\'Valuation Model\'!G18),"OK","CHECK")', "Valuation Model", "", ""],
    ["Bear case", researchOnly ? "Not issued" : '=IF(AND(ISNUMBER(\'Valuation Model\'!G20),ISNUMBER(\'Valuation Model\'!H20)),TEXT(\'Valuation Model\'!G20,"$0.00")&" / "&TEXT(\'Valuation Model\'!H20,"0.0%"),"Pending scenario")', researchOnly ? "Policy-ineligible valuation" : '=IF(\'Valuation Model\'!J20<>"",\'Valuation Model\'!J20,"")', "Downside case should state what breaks and how much capital is at risk.", researchOnly ? "N/A" : '=IF(ISNUMBER(\'Valuation Model\'!G20),"OK","CHECK")', "Valuation Model", "", ""],
    ["Why this is on the list", "='Decision'!B13", '=IF(ISNUMBER(\'Financial History\'!G6),TEXT(\'Financial History\'!G6,"$#,##0")&"mm LTM revenue","N/A revenue")&"; "&IF(ISNUMBER(\'Financial History\'!G9),TEXT(\'Financial History\'!G9,"0.0%")&" GM","N/A GM")&"; "&IF(ISNUMBER(\'Financial History\'!G13),TEXT(\'Financial History\'!G13,"0.0%")&" EBITDA margin","N/A EBITDA margin")&"; "&IF(ISNUMBER(\'Financial History\'!G18),TEXT(\'Financial History\'!G18,"0.0%")&" FCF margin","N/A FCF margin")&"; "&IF(ISNUMBER(\'Financial History\'!G22),TEXT(\'Financial History\'!G22,"0.0x")&" net leverage","N/A net leverage")', "This links the plain-English thesis to the financial base and power-framework evidence.", '=IF(B26<>"","OK","CHECK")', "Decision / Financial History", "", ""],
  ];
  sheet.getRange("A27:H27").values = [[
    "Prior-setup backtest",
    '=IF(\'Earnings Tracker\'!B40<>"",\'Earnings Tracker\'!B40,"Not required / pending")',
    '=IF(AND(ISNUMBER(\'Earnings Tracker\'!D35),ISNUMBER(\'Earnings Tracker\'!D36)),TEXT(\'Earnings Tracker\'!D35,"0.0%")&" primary ticker vs "&TEXT(\'Earnings Tracker\'!D36,"0.0%")&" benchmark","Pending return score")',
    "Historical reconstruction evaluates process quality; it never replaces the current recommendation.",
    '=IF(LOWER(\'Earnings Tracker\'!B33)<>"yes","OK",IF(\'Earnings Tracker\'!F33="complete","OK","CHECK"))',
    "Earnings Tracker",
    '=IF(\'Earnings Tracker\'!E35<>"",\'Earnings Tracker\'!E35,"")',
    '=IF(\'Earnings Tracker\'!B47<>"",\'Earnings Tracker\'!B47,"")',
  ]];
  sheet.getRange("A17:H17").format.fill = "#D9EAF7";
  sheet.getRange("A17:H17").format.font = { bold: true };
  sheet.getRange("B18:B27").format.wrapText = true;
  sheet.getRange("C18:D27").format.wrapText = true;
  sheet.getRange("H18:H27").format.wrapText = true;
  inputRange(sheet.getRange("G18:H27"));
  formulaRange(sheet.getRange("B18:B18"));
  formulaRange(sheet.getRange("B19:B27"));
  formulaRange(sheet.getRange("C18:C18"));
  formulaRange(sheet.getRange("C20:C27"));
  formulaRange(sheet.getRange("E18:E27"));
  sheet.getRange("B20:B24").setNumberFormat('@');

  section(sheet, 28, "Model Outputs", 8);
  sheet.getRange("A29:D38").values = [
    ["Metric", "Value", "Source", "Notes"],
    ["Current Price", '=IF(ISNUMBER(\'Valuation Model\'!B6),\'Valuation Model\'!B6,"")', "Valuation Model", "Required before scenario returns are meaningful"],
    ["Base Target", researchOnly ? "Unavailable" : '=IF(ISNUMBER(\'Valuation Model\'!B28),\'Valuation Model\'!B28,"")', "Valuation Model", researchOnly ? "No target is issued in research-only mode" : "Base scenario target price"],
    ["Expected Return", researchOnly ? "Unavailable" : '=IF(OR(NOT(ISNUMBER(\'Valuation Model\'!B6)),COUNT(\'Valuation Model\'!G17:G21)=0),"Pending",\'Valuation Model\'!B26)', "Valuation Model", researchOnly ? "No expected return is issued in research-only mode" : "Probability-weighted scenario return"],
    ["Probability of Loss", researchOnly ? "Unavailable" : '=IF(OR(NOT(ISNUMBER(\'Valuation Model\'!B6)),COUNT(\'Valuation Model\'!G17:G21)=0),"Pending",\'Valuation Model\'!B27)', "Valuation Model", researchOnly ? "No valuation-derived loss probability is issued" : "Sum of negative-return scenario probabilities"],
    ["Technical Action", '=IF(\'Technical Setup\'!B30<>"",\'Technical Setup\'!B30,"Pending")', "Technical Setup", "Timing/risk overlay only"],
    ["Technical Buy Zone", '=IF(\'Technical Setup\'!B24<>"",IF(LEN(\'Technical Setup\'!B24)>120,LEFT(\'Technical Setup\'!B24,120)&"...",\'Technical Setup\'!B24),"Pending")', "Technical Setup", "Entry setup range from chart/process work"],
    ["FCF Margin Latest", '=IF(ISNUMBER(\'Financial History\'!G18),\'Financial History\'!G18,"N/A")', "Financial History", "Latest period FCF / revenue"],
    ["Net Leverage Latest", '=IF(ISNUMBER(\'Financial History\'!G22),\'Financial History\'!G22,"N/A")', "Financial History", "Net debt / EBITDA"],
    ["Model Status", '=IF(COUNTIF(\'Checks\'!C5:C10,"OK")=6,"All checks OK","Review checks")', "Checks", "All checks must be OK or explained"],
  ];
  sheet.getRange("A29:D29").format.fill = "#D9EAF7";
  sheet.getRange("A29:D29").format.font = { bold: true };
  sheet.getRange("B30:B31").setNumberFormat('"$"#,##0.00');
  sheet.getRange("B32:B33").setNumberFormat("0.0%");
  sheet.getRange("B36:B36").setNumberFormat("0.0%");
  sheet.getRange("B37:B37").setNumberFormat("0.0x");

  section(sheet, 41, "Five-Scenario Snapshot", 8);
  const scenarioSnapshot = researchOnly ? [
    ["Scenario", "Probability", "Target Price", "Return", "2x?", "Setup Evidence Needed", "Notes"],
    ["Bull", "", "Unavailable", "Unavailable", "Not issued", "Controlled valuation required.", "Policy-ineligible valuation"],
    ["Base", "", "Unavailable", "Unavailable", "Not issued", "Controlled valuation required.", "Policy-ineligible valuation"],
    ["Disappointing", "", "Unavailable", "Unavailable", "Not issued", "Controlled valuation required.", "Legacy display row; no valuation issued."],
    ["Bear", "", "Unavailable", "Unavailable", "Not issued", "Controlled valuation required.", "Policy-ineligible valuation"],
    ["Home run / 2x tail", "", "Unavailable", "Unavailable", "Not issued", "Controlled valuation required.", "No tail target is issued."],
    ["Decision gate", "", "", "", "Not issued", "Technical data remains non-decisional.", ""],
  ] : [
    ["Scenario", "Probability", "Target Price", "Return", "2x?", "Setup Evidence Needed", "Notes"],
    ["Bull", "='Valuation Model'!B17", '=IF(ISNUMBER(\'Valuation Model\'!G17),\'Valuation Model\'!G17,"")', '=IF(ISNUMBER(\'Valuation Model\'!H17),\'Valuation Model\'!H17,"")', '=IFERROR(IF(C43/\'Valuation Model\'!B6>=2,"Yes","No"),"Pending")', "Revenue growth, margin expansion, multiple support, and catalyst evidence.", '=IF(\'Valuation Model\'!J17<>"",\'Valuation Model\'!J17,"")'],
    ["Base", "='Valuation Model'!B18", '=IF(ISNUMBER(\'Valuation Model\'!G18),\'Valuation Model\'!G18,"")', '=IF(ISNUMBER(\'Valuation Model\'!H18),\'Valuation Model\'!H18,"")', '=IFERROR(IF(C44/\'Valuation Model\'!B6>=2,"Yes","No"),"Pending")', "Reasonable operating case and valuation support.", '=IF(\'Valuation Model\'!J18<>"",\'Valuation Model\'!J18,"")'],
    ["Disappointing", "='Valuation Model'!B19", '=IF(ISNUMBER(\'Valuation Model\'!G19),\'Valuation Model\'!G19,"")', '=IF(ISNUMBER(\'Valuation Model\'!H19),\'Valuation Model\'!H19,"")', '=IFERROR(IF(C45/\'Valuation Model\'!B6>=2,"Yes","No"),"Pending")', "Slower conversion, margin pressure and multiple normalization.", '=IF(\'Valuation Model\'!J19<>"",\'Valuation Model\'!J19,"")'],
    ["Bear", "='Valuation Model'!B20", '=IF(ISNUMBER(\'Valuation Model\'!G20),\'Valuation Model\'!G20,"")', '=IF(ISNUMBER(\'Valuation Model\'!H20),\'Valuation Model\'!H20,"")', '=IFERROR(IF(C46/\'Valuation Model\'!B6>=2,"Yes","No"),"Pending")', "Thesis-break conditions and downside protection.", '=IF(\'Valuation Model\'!J20<>"",\'Valuation Model\'!J20,"")'],
    ["Home run / 2x tail", "='Valuation Model'!B21", '=IF(ISNUMBER(\'Valuation Model\'!G21),\'Valuation Model\'!G21,"")', '=IF(ISNUMBER(\'Valuation Model\'!H21),\'Valuation Model\'!H21,"")', '=IFERROR(IF(C47/\'Valuation Model\'!B6>=2,"Yes","No"),"Pending")', "Tail case must survive full dilution and remain explicitly low probability.", '=IF(\'Valuation Model\'!J21<>"",\'Valuation Model\'!J21,"")'],
    ["Decision gate", "", "", "", '=IF(OR(NOT(ISNUMBER(\'Valuation Model\'!B6)),NOT(ISNUMBER(C43))),"Pending",IF(E43="Yes","Credible bull clears 2x",IF(E47="Yes","Only a tail 2x path exists","No 2x path")))', "The ordinary bull case, not a low-probability tail, is the credibility gate.", ""],
  ];
  sheet.getRange("A42:G48").values = scenarioSnapshot;
  sheet.getRange("A42:G42").format.fill = "#D9EAF7";
  sheet.getRange("A42:G42").format.font = { bold: true };
  formulaRange(sheet.getRange("B43:E48"));
  formulaRange(sheet.getRange("G43:G47"));
  sheet.getRange("B43:B47").setNumberFormat("0.0%");
  sheet.getRange("C43:C47").setNumberFormat('"$"#,##0.00');
  sheet.getRange("D43:D47").setNumberFormat("0.0%");
  sheet.getRange("F:G").format.wrapText = true;

  section(sheet, 51, "Portfolio Context", 8);
  sheet.getRange("A52:H57").values = [
    ["Account Alias / Sleeve", "Instrument", "Position Type", "Value / Quantity", "% Portfolio", "Data Quality", "Source ID", "Notes"],
    ["", "", "", "", "", "", "", "Use account aliases only; do not enter account numbers or personal identifiers."],
    ["", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", ""],
  ];
  sheet.getRange("A52:H52").format.fill = "#D9EAF7";
  sheet.getRange("A52:H52").format.font = { bold: true };
  inputRange(sheet.getRange("A53:H57"));
  sheet.getRange("D53:D57").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("E53:E57").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("H53:H57").format.wrapText = true;
  sheet.freezePanes.freezeRows(4);
  setWidths(sheet, [180, 310, 240, 430, 90, 180, 230, 420]);
  sheet.getRange("D:D").format.wrapText = true;
}

function addMarketLandscape(workbook) {
  const sheet = getSheet(workbook, "Market Landscape");
  title(sheet, "Market Landscape", "Across before down: define the field, profit pools, winners, and competitive terrain before analyzing the company.", 10);
  section(sheet, 4, "Field Map", 10);
  writeTable(sheet, 5, 1, [
    "arena", "subsector", "value_chain_position", "top_players", "historical_winners", "basis_of_competition",
    "customer_or_buyer", "profit_pool_signal", "source_id", "target_relevance",
  ], [
    ["", "", "", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", "", "", ""],
    ["", "", "", "", "", "", "", "", "", ""],
  ]);
  inputRange(sheet.getRange("A6:J9"));
  sheet.getRange("D:F").format.wrapText = true;
  sheet.getRange("H:J").format.wrapText = true;

  section(sheet, 12, "Historical Winners / Analogues", 10);
  writeTable(sheet, 13, 1, [
    "winner_or_analogue", "period", "market", "why_won", "what_scaled", "what_failed_for_losers",
    "lesson_for_target", "source_id", "confidence", "notes",
  ], Array.from({ length: 6 }, () => ["", "", "", "", "", "", "", "", "", ""]));
  inputRange(sheet.getRange("A14:J19"));
  sheet.getRange("D:G").format.wrapText = true;
  sheet.getRange("J:J").format.wrapText = true;

  section(sheet, 22, "Reader Questions / Evidence Coverage", 10);
  writeTable(sheet, 23, 1, [
    "perspective", "reader_question", "answer", "evidence_sources", "decision_use",
    "coverage_status", "owner", "source_id", "counter_view", "notes",
  ], Array.from({ length: 5 }, () => ["", "", "", "", "", "", "", "", "", ""]));
  inputRange(sheet.getRange("C24:J28"));
  sheet.getRange("I24:I28").setNumberFormat("General");
  setWidths(sheet, [180, 180, 260, 330, 330, 300, 220, 330, 160, 420]);
  sheet.getRange("A:J").format.wrapText = true;
  sheet.freezePanes.freezeRows(5);
}

function addContextBridge(workbook, layout) {
  const sheet = getSheet(workbook, "Context Bridge");
  title(
    sheet,
    "Context Bridge",
    "Causal-history claims and proposed implications remain auditable here. Only evidence-gated bridges marked applied may flow into underwriting; context never sets technical levels.",
    18,
  );
  section(sheet, 4, "Claims & Evidence", 18);
  writeTable(sheet, layout.claimHeaderRow, 1, [
    "claim_id",
    "claim",
    "class",
    "epistemic_status",
    "direction",
    "horizon",
    "source_ids",
    "primary_source_ids",
    "counterevidence",
    "falsifier",
    "confidence",
    "review_trigger",
  ], Array.from({ length: layout.claimCapacity }, () => Array(12).fill("")));
  inputRange(sheet.getRange(`A${layout.claimFirstRow}:L${layout.claimLastRow}`));

  section(sheet, layout.bridgeSectionRow, "Underwriting Bridges", 18);
  writeTable(sheet, layout.bridgeHeaderRow, 1, [
    "bridge_id",
    "claim_id",
    "destination",
    "target",
    "scenario",
    "baseline_value",
    "proposed_value",
    "unit",
    "proposal_status",
    "validation_status",
    "mechanism",
    "rationale",
    "confidence",
    "double_count_group",
    "last_reviewed",
    "counterevidence",
    "falsifier",
    "evidence_gate",
  ], Array.from({ length: layout.bridgeCapacity }, () => Array(18).fill("")));
  inputRange(sheet.getRange(`A${layout.bridgeFirstRow}:Q${layout.bridgeLastRow}`));
  formulaRange(sheet.getRange(`R${layout.bridgeFirstRow}:R${layout.bridgeLastRow}`));
  sheet.getRange(`O${layout.bridgeFirstRow}:O${layout.bridgeLastRow}`).setNumberFormat("yyyy-mm-dd");
  sheet.getRange(`K${layout.bridgeFirstRow}:Q${layout.bridgeLastRow}`).format.wrapText = true;
  sheet.getRange(`B${layout.claimFirstRow}:L${layout.claimLastRow}`).format.wrapText = true;
  setWidths(sheet, [115, 210, 110, 120, 95, 145, 150, 155, 230, 230, 95, 185, 95, 145, 110, 230, 230, 120]);
  sheet.freezePanes.freezeRows(5);
}

function addFinancialHistory(workbook) {
  const sheet = getSheet(workbook, "Financial History");
  title(sheet, "Financial History", "Use SEC/company filings first. $mm means millions, not billions; exceptions are EPS, margins, multiples and shares.", 9);
  section(sheet, 4, "Historical Financials", 9);
  const periods = ["Metric", "FY-4A", "FY-3A", "FY-2A", "FY-1A", "FY0A", "LTM", "Source ID", "Notes"];
  const rows = [
    ["Revenue ($mm)", null, null, null, null, null, null, "", ""],
    ["Revenue Growth %", null, null, null, null, null, null, "", ""],
    ["Gross Profit ($mm)", null, null, null, null, null, null, "", ""],
    ["Gross Margin %", null, null, null, null, null, null, "", ""],
    ["Opex ($mm)", null, null, null, null, null, null, "", ""],
    ["Opex % Revenue", null, null, null, null, null, null, "", ""],
    ["EBITDA ($mm)", null, null, null, null, null, null, "", ""],
    ["EBITDA Margin %", null, null, null, null, null, null, "", ""],
    ["Diluted EPS", null, null, null, null, null, null, "", ""],
    ["Operating Cash Flow ($mm)", null, null, null, null, null, null, "", ""],
    ["Capex ($mm)", null, null, null, null, null, null, "", ""],
    ["Free Cash Flow ($mm)", null, null, null, null, null, null, "", ""],
    ["FCF Margin %", null, null, null, null, null, null, "", ""],
    ["Cash & Equivalents ($mm)", null, null, null, null, null, null, "", ""],
    ["Total Debt ($mm)", null, null, null, null, null, null, "", ""],
    ["Net Debt ($mm)", null, null, null, null, null, null, "", ""],
    ["Net Leverage", null, null, null, null, null, null, "", ""],
    ["Diluted Shares (mm)", null, null, null, null, null, null, "", ""],
    ["Operating Income ($mm)", null, null, null, null, null, null, "", ""],
    ["Operating Margin %", null, null, null, null, null, null, "", ""],
  ];
  writeTable(sheet, 5, 1, periods, rows);
  inputRange(sheet.getRange("B6:G6"));
  inputRange(sheet.getRange("B8:G8"));
  inputRange(sheet.getRange("B10:G10"));
  inputRange(sheet.getRange("B12:G12"));
  inputRange(sheet.getRange("B14:G16"));
  inputRange(sheet.getRange("B19:G20"));
  inputRange(sheet.getRange("B23:G23"));
  inputRange(sheet.getRange("B24:G24"));
  inputRange(sheet.getRange("H6:I24"));
  sheet.getRange("B7:G7").formulasR1C1 = [[null, '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-1]C[-1])),R[-1]C[-1]=0),"",IFERROR(R[-1]C/R[-1]C[-1]-1,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-1]C[-1])),R[-1]C[-1]=0),"",IFERROR(R[-1]C/R[-1]C[-1]-1,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-1]C[-1])),R[-1]C[-1]=0),"",IFERROR(R[-1]C/R[-1]C[-1]-1,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-1]C[-1])),R[-1]C[-1]=0),"",IFERROR(R[-1]C/R[-1]C[-1]-1,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-1]C[-1])),R[-1]C[-1]=0),"",IFERROR(R[-1]C/R[-1]C[-1]-1,""))']];
  sheet.getRange("B9:G9").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-3]C)),R[-3]C=0),"",IFERROR(R[-1]C/R[-3]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-3]C)),R[-3]C=0),"",IFERROR(R[-1]C/R[-3]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-3]C)),R[-3]C=0),"",IFERROR(R[-1]C/R[-3]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-3]C)),R[-3]C=0),"",IFERROR(R[-1]C/R[-3]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-3]C)),R[-3]C=0),"",IFERROR(R[-1]C/R[-3]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-3]C)),R[-3]C=0),"",IFERROR(R[-1]C/R[-3]C,""))']];
  sheet.getRange("B11:G11").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-5]C)),R[-5]C=0),"",IFERROR(R[-1]C/R[-5]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-5]C)),R[-5]C=0),"",IFERROR(R[-1]C/R[-5]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-5]C)),R[-5]C=0),"",IFERROR(R[-1]C/R[-5]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-5]C)),R[-5]C=0),"",IFERROR(R[-1]C/R[-5]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-5]C)),R[-5]C=0),"",IFERROR(R[-1]C/R[-5]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-5]C)),R[-5]C=0),"",IFERROR(R[-1]C/R[-5]C,""))']];
  sheet.getRange("B13:G13").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-7]C)),R[-7]C=0),"",IFERROR(R[-1]C/R[-7]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-7]C)),R[-7]C=0),"",IFERROR(R[-1]C/R[-7]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-7]C)),R[-7]C=0),"",IFERROR(R[-1]C/R[-7]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-7]C)),R[-7]C=0),"",IFERROR(R[-1]C/R[-7]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-7]C)),R[-7]C=0),"",IFERROR(R[-1]C/R[-7]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-7]C)),R[-7]C=0),"",IFERROR(R[-1]C/R[-7]C,""))']];
  sheet.getRange("B17:G17").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-2]C)),NOT(ISNUMBER(R[-1]C)),R[-1]C<=0),"",IFERROR(R[-2]C-R[-1]C,""))', '=IF(OR(NOT(ISNUMBER(R[-2]C)),NOT(ISNUMBER(R[-1]C)),R[-1]C<=0),"",IFERROR(R[-2]C-R[-1]C,""))', '=IF(OR(NOT(ISNUMBER(R[-2]C)),NOT(ISNUMBER(R[-1]C)),R[-1]C<=0),"",IFERROR(R[-2]C-R[-1]C,""))', '=IF(OR(NOT(ISNUMBER(R[-2]C)),NOT(ISNUMBER(R[-1]C)),R[-1]C<=0),"",IFERROR(R[-2]C-R[-1]C,""))', '=IF(OR(NOT(ISNUMBER(R[-2]C)),NOT(ISNUMBER(R[-1]C)),R[-1]C<=0),"",IFERROR(R[-2]C-R[-1]C,""))', '=IF(OR(NOT(ISNUMBER(R[-2]C)),NOT(ISNUMBER(R[-1]C)),R[-1]C<=0),"",IFERROR(R[-2]C-R[-1]C,""))']];
  sheet.getRange("B18:G18").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-12]C)),R[-12]C=0),"",IFERROR(R[-1]C/R[-12]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-12]C)),R[-12]C=0),"",IFERROR(R[-1]C/R[-12]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-12]C)),R[-12]C=0),"",IFERROR(R[-1]C/R[-12]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-12]C)),R[-12]C=0),"",IFERROR(R[-1]C/R[-12]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-12]C)),R[-12]C=0),"",IFERROR(R[-1]C/R[-12]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-12]C)),R[-12]C=0),"",IFERROR(R[-1]C/R[-12]C,""))']];
  sheet.getRange("B21:G21").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-2]C))),"",IFERROR(R[-1]C-R[-2]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-2]C))),"",IFERROR(R[-1]C-R[-2]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-2]C))),"",IFERROR(R[-1]C-R[-2]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-2]C))),"",IFERROR(R[-1]C-R[-2]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-2]C))),"",IFERROR(R[-1]C-R[-2]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-2]C))),"",IFERROR(R[-1]C-R[-2]C,""))']];
  sheet.getRange("B22:G22").formulasR1C1 = [['=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-10]C)),R[-10]C=0),"",IFERROR(R[-1]C/R[-10]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-10]C)),R[-10]C=0),"",IFERROR(R[-1]C/R[-10]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-10]C)),R[-10]C=0),"",IFERROR(R[-1]C/R[-10]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-10]C)),R[-10]C=0),"",IFERROR(R[-1]C/R[-10]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-10]C)),R[-10]C=0),"",IFERROR(R[-1]C/R[-10]C,""))', '=IF(OR(NOT(ISNUMBER(R[-1]C)),NOT(ISNUMBER(R[-10]C)),R[-10]C=0),"",IFERROR(R[-1]C/R[-10]C,""))']];
  sheet.getRange("B25:G25").formulasR1C1 = [['=IF(COUNT(R[-1]C,R[-19]C)<2,"",IFERROR(R[-1]C/R[-19]C,""))', '=IF(COUNT(R[-1]C,R[-19]C)<2,"",IFERROR(R[-1]C/R[-19]C,""))', '=IF(COUNT(R[-1]C,R[-19]C)<2,"",IFERROR(R[-1]C/R[-19]C,""))', '=IF(COUNT(R[-1]C,R[-19]C)<2,"",IFERROR(R[-1]C/R[-19]C,""))', '=IF(COUNT(R[-1]C,R[-19]C)<2,"",IFERROR(R[-1]C/R[-19]C,""))', '=IF(COUNT(R[-1]C,R[-19]C)<2,"",IFERROR(R[-1]C/R[-19]C,""))']];
  formulaRange(sheet.getRange("B7:G7"));
  formulaRange(sheet.getRange("B9:G9"));
  formulaRange(sheet.getRange("B11:G11"));
  formulaRange(sheet.getRange("B13:G13"));
  formulaRange(sheet.getRange("B17:G18"));
  formulaRange(sheet.getRange("B21:G22"));
  formulaRange(sheet.getRange("B25:G25"));
  sheet.getRange("B6:G25").setNumberFormat('$#,##0;[Red]($#,##0);-');
  sheet.getRange("B7:G7").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("B9:G9").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("B11:G11").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("B13:G13").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("B14:G14").setNumberFormat("$0.00;[Red]($0.00);-");
  sheet.getRange("B18:G18").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("B22:G22").setNumberFormat("0.0x;[Red](0.0x);-");
  sheet.getRange("B23:G23").setNumberFormat("#,##0.0;[Red](#,##0.0);-");
  sheet.getRange("B25:G25").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.freezePanes.freezeRows(5);
  setWidths(sheet, [220, 100, 100, 100, 100, 100, 100, 130, 360]);
  sheet.getRange("I:I").format.wrapText = true;
}

function addEarningsTracker(workbook) {
  const sheet = getSheet(workbook, "Earnings Tracker");
  title(sheet, "Earnings Tracker", "One row per quarter plus a catalyst setup gate. Separate pre-event trade, post-event chase, and long-term 2x decisions.", 12);
  writeTable(sheet, 4, 1, [
    "period", "report_date", "revenue", "revenue_yoy", "gross_margin", "ebitda", "eps", "revenue_beat_miss",
    "eps_beat_miss", "guide_change", "management_commentary", "source_id",
  ], Array.from({ length: 8 }, () => ["", null, null, null, null, null, null, null, null, "", "", ""]));
  inputRange(sheet.getRange("A5:L12"));
  sheet.getRange("B5:B12").setNumberFormat("yyyy-mm-dd");
  sheet.getRange("C5:C12").setNumberFormat('$#,##0;[Red]($#,##0);-');
  sheet.getRange("D5:E12").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("F5:F12").setNumberFormat('$#,##0;[Red]($#,##0);-');
  sheet.getRange("G5:I12").setNumberFormat("$0.00;[Red]($0.00);-");
  section(sheet, 15, "Catalyst / Earnings Setup Gate", 12);
  writeTable(sheet, 16, 1, [
    "setup_item", "metric", "pre_event_hurdle", "actual_or_current", "surprise_or_change", "status",
    "pre_event_trade_call", "post_event_chase_call", "long_term_2x_call", "source_id", "evidence_quality", "notes",
  ], Array.from({ length: 12 }, () => ["", "", "", "", "", "", "", "", "", "", "", ""]));
  inputRange(sheet.getRange("A17:L28"));
  sheet.getRange("A27:L28").values = [
    ["Pre-event technical setup", "chart support / resistance / wave", "Source-backed support, resistance, stop, invalidation and alternate wave count before event", "='Technical Setup'!B30", '=IF(\'Technical Setup\'!B21<>"",\'Technical Setup\'!B21,"Pending gap level")', '=IF(\'Technical Setup\'!B7<>"","review_required","blocked")', "Use only if chart source and risk level are complete before event", "N/A after event", "No effect on 2x gate", "='Technical Setup'!B7", "='Technical Setup'!B29", "Technical setup is an event-timing input, not a valuation input."],
    ["Post-event gap/chase read", "gap / retest / chase discipline", "After the event, separate gap-and-go/retest/failed-breakout read from long-term allocation", "='Technical Setup'!B22", '=IF(\'Technical Setup\'!B24<>"","Buy zone: "&\'Technical Setup\'!B24,"Pending buy zone")', '=IF(\'Technical Setup\'!B30<>"",\'Technical Setup\'!B30,"blocked")', "Event has passed; do not use hindsight to claim pre-event edge", '=IF(OR(\'Technical Setup\'!B30="do not chase",\'Technical Setup\'!B30="wait for retest"),\'Technical Setup\'!B30,"Review with valuation")', "Long-term allocation still follows valuation gate", "='Technical Setup'!B7", "='Technical Setup'!B29", "Post-event chart read controls chase/no-chase, sizing and stops."],
  ];
  formulaRange(sheet.getRange("D27:K28"));
  sheet.getRange("C17:E28").format.wrapText = true;
  sheet.getRange("G17:I28").format.wrapText = true;
  sheet.getRange("L17:L28").format.wrapText = true;

  section(sheet, 31, "Prior Setup Backtest", 12);
  sheet.getRange("A32:G47").values = [
    ["Audit Item", "As-Of / Reconstructed", "Landing / Current", "Calculated Result", "Source ID", "Status", "Notes"],
    ["Applicability", "No", "", '=IF(LOWER(B33)="yes","Required","Not required")', "", "not_started", "Required after a >30% move, major catalyst, or explicit process-miss review."],
    ["Backtest window", "", "", '=IF(AND(B34<>"",C34<>""),C34-B34,"")', "", "not_started", "As-of date must precede the landing date; use only then-knowable facts."],
    ["Target price / return", "", "", '=IF(AND(ISNUMBER(B35),ISNUMBER(C35)),C35/B35-1,"")', "", "not_started", "Regular-session closes unless the source states otherwise."],
    ["Benchmark price / return", "", "", '=IF(AND(ISNUMBER(B36),ISNUMBER(C36)),C36/B36-1,"")', "", "not_started", "Benchmark ticker is identified in Notes."],
    ["Relative performance", "=D35", "=D36", '=IF(AND(ISNUMBER(B37),ISNUMBER(C37)),B37-C37,"")', "", "not_started", "Primary ticker return less benchmark return."],
    ["Alternate benchmark price / return", "", "", '=IF(AND(ISNUMBER(B38),ISNUMBER(C38)),C38/B38-1,"")', "", "not_started", "Optional second benchmark for growth/sector context."],
    ["Known facts at as-of date", "", "", "", "", "not_started", "Filing-first facts and calculations available by the as-of date only."],
    ["Reconstructed recommendation", "", "='Decision'!B6", "Historical only", "", "not_started", "Column B is the reconstructed prior call; column C remains the current call."],
    ["Reconstructed sizing", "", "", "", "", "not_started", "State starter/full-size/event-only constraints."],
    ["Reconstructed 2x gate", "", "=C35", '=IF(AND(ISNUMBER(B42),ISNUMBER(C42)),IF(C42>=B42,"Cleared by landing","Not cleared by landing"),"")', "", "not_started", "Column B is the 2x-required price from the as-of price."],
    ["Reconstructed event setup", "", "", "", "", "not_started", "Keep the pre-event setup separate from the current post-event chase call."],
    ["Reconstructed technical setup", "", "", "", "", "not_started", "Use dated OHLC facts; any wave count needs an alternate and invalidation."],
    ["Outcome / miss type", "", "", "", "", "not_started", "Score thesis, magnitude, timing, vehicle and benchmark separately."],
    ["Scorecard", "", "", "", "", "not_started", "Direction | magnitude | timing | vehicle | benchmark."],
    ["Durable learning", "", "", "", "", "not_started", "Process rule that should carry into future ticker research."],
  ];
  sheet.getRange("A32:G32").format.fill = "#D9EAF7";
  sheet.getRange("A32:G32").format.font = { bold: true };
  sheet.getRange("A33:A47").format.font = { bold: true };
  inputRange(sheet.getRange("B33:C47"));
  inputRange(sheet.getRange("E33:G47"));
  formulaRange(sheet.getRange("D33:D47"));
  formulaRange(sheet.getRange("B37:C37"));
  formulaRange(sheet.getRange("C40:C40"));
  formulaRange(sheet.getRange("C42:C42"));
  sheet.getRange("B34:C34").setNumberFormat("yyyy-mm-dd");
  sheet.getRange("B35:C36").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B38:C38").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B42:C42").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B37:D37").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("D35:D36").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("D38:D38").setNumberFormat("0.0%;[Red](0.0%);-");
  addListValidation(sheet.getRange("B33"), ["Yes", "No"]);
  addListValidation(sheet.getRange("F33:F47"), [...DATA_QUALITY_VALUES, "not_started", "supporting"]);
  sheet.getRange("B39:G47").format.wrapText = true;
  sheet.freezePanes.freezeRows(4);
  setWidths(sheet, [150, 130, 160, 160, 160, 150, 220, 220, 220, 180, 160, 460]);
  sheet.getRange("K:K").format.wrapText = true;
}

function addBalanceSheetDebt(workbook) {
  const sheet = getSheet(workbook, "Balance Sheet & Debt");
  title(sheet, "Balance Sheet & Debt", "Debt exposure, cash runway, dilution risk, and refinancing pressure. Dollar values are $mm (millions), not $bn.", 12);
  section(sheet, 4, "Debt Schedule", 12);
  writeTable(sheet, 5, 1, [
    "instrument", "type", "principal", "coupon", "maturity", "secured", "convertible", "near_term_risk", "source_id", "notes",
  ], Array.from({ length: 6 }, () => ["", "", null, null, null, "", "", "", "", ""]));
  inputRange(sheet.getRange("A6:J11"));
  sheet.getRange("C6:C11").setNumberFormat('$#,##0;[Red]($#,##0);-');
  sheet.getRange("D6:D11").setNumberFormat("0.0%");
  sheet.getRange("E6:E11").setNumberFormat("yyyy-mm-dd");
  section(sheet, 14, "Balance Sheet History ($mm except ratios/shares)", 12);
  writeTable(sheet, 15, 1, [
    "period", "period_end", "cash_and_equivalents_$mm", "current_debt_$mm", "long_term_debt_$mm",
    "total_debt_$mm", "net_debt_$mm", "net_leverage", "diluted_shares_mm", "preferred_stock_redemption_$mm",
    "source_id", "notes",
  ], Array.from({ length: 8 }, () => ["", null, null, null, null, null, null, null, null, null, "", ""]));
  inputRange(sheet.getRange("A16:L23"));
  sheet.getRange("B16:B23").setNumberFormat("yyyy-mm-dd");
  sheet.getRange("C16:G23").setNumberFormat('$#,##0;[Red]($#,##0);-');
  sheet.getRange("H16:H23").setNumberFormat("0.0x;[Red](0.0x);-");
  sheet.getRange("I16:I23").setNumberFormat("#,##0.0;[Red](#,##0.0);-");
  sheet.getRange("J16:J23").setNumberFormat('$#,##0;[Red]($#,##0);-');
  section(sheet, 26, "Liquidity And Dilution", 12);
  sheet.getRange("A27:D34").values = [
    ["Metric", "Value", "Source ID", "Notes"],
    ["Cash & equivalents", "='Financial History'!G19", "", "Latest period from Financial History"],
    ["Total debt", "='Financial History'!G20", "", "Latest period from Financial History"],
    ["Net debt", "='Financial History'!G21", "", "Debt less cash"],
    ["Net leverage", "='Financial History'!G22", "", "Net debt / EBITDA"],
    ["Shares outstanding", "='Financial History'!G23", "", "Dilution denominator"],
    ["Known ATM/convertible risk", "", "", ""],
    ["Refinancing risk summary", "", "", ""],
  ];
  sheet.getRange("A27:D27").format.fill = "#D9EAF7";
  sheet.getRange("A27:D27").format.font = { bold: true };
  formulaRange(sheet.getRange("B28:B32"));
  inputRange(sheet.getRange("B33:D34"));
  sheet.getRange("B28:B30").setNumberFormat('$#,##0;[Red]($#,##0);-');
  sheet.getRange("B31:B31").setNumberFormat("0.0x;[Red](0.0x);-");
  sheet.getRange("B32:B32").setNumberFormat("#,##0.0;[Red](#,##0.0);-");
  setWidths(sheet, [190, 130, 125, 125, 125, 125, 125, 105, 130, 150, 160, 420]);
  sheet.getRange("J:J").format.wrapText = true;
  sheet.getRange("L:L").format.wrapText = true;
  sheet.freezePanes.freezeRows(5);
}

function addSocialSignals(workbook) {
  const sheet = getSheet(workbook, "Social Signals");
  title(sheet, "Social Signals", "Retail/social pulse. Supporting evidence only; filings, fundamentals, valuation and risk controls remain primary.", 15);
  writeTable(sheet, 4, 1, [
    "as_of_date", "platform", "community_or_source", "url_or_query", "source_tier", "signal_type",
    "activity_metric", "upvotes_or_likes", "comments_or_replies", "recommendation_leaning", "claim_summary",
    "verification_required", "verification_status", "linked_evidence", "notes",
  ], Array.from({ length: 12 }, () => [null, "", "", "", "", "", "", null, null, "", "", "", "", "", ""]));
  inputRange(sheet.getRange("A5:O16"));
  sheet.getRange("A5:A16").setNumberFormat("yyyy-mm-dd");
  sheet.getRange("H5:I16").setNumberFormat("#,##0;[Red](#,##0);-");
  setWidths(sheet, [110, 110, 220, 220, 120, 150, 190, 120, 130, 145, 520, 140, 150, 180, 380]);
  sheet.getRange("K:K").format.wrapText = true;
  sheet.getRange("O:O").format.wrapText = true;
  sheet.freezePanes.freezeRows(4);
}

function addTechnicalSetup(workbook) {
  const sheet = getSheet(workbook, "Technical Setup");
  title(sheet, "Technical Setup", "Chart timing overlay. Technicals affect entry, sizing, stop, and chase/no-chase only; they do not override filing-first valuation.", 6);
  section(sheet, 4, "Technical Snapshot", 6);
  const technicalRows = TECHNICAL_FIELDS.map(([, label]) => [label, "", "", "not_started", "", ""]);
  writeTable(sheet, 5, 1, [
    "Field", "Value", "Source / Formula", "Status", "Notes", "Standard / Range",
  ], technicalRows);
  inputRange(sheet.getRange("B6:F30"));
  sheet.getRange("A6:A30").format.font = { bold: true };
  sheet.getRange("B6:B6").setNumberFormat("yyyy-mm-dd");
  sheet.getRange("B8:B14").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B15:B15").setNumberFormat("0.0;[Red](0.0);-");
  sheet.getRange("B17:B17").setNumberFormat("0.0x;[Red](0.0x);-");
  sheet.getRange("B18:B18").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B19:B21").setNumberFormat('@');
  sheet.getRange("B23:B25").setNumberFormat('@');
  addListValidation(sheet.getRange("D6:D30"), [...DATA_QUALITY_VALUES, "not_started", "supporting"]);
  addListValidation(sheet.getRange("B26"), WAVE_COUNT_VALUES);
  addListValidation(sheet.getRange("B28"), BOUNCE_TYPE_VALUES);
  addListValidation(sheet.getRange("B29"), WAVE_CONFIDENCE_VALUES);
  addListValidation(sheet.getRange("B30"), TECHNICAL_ACTION_VALUES);
  sheet.getRange("E:F").format.wrapText = true;

  section(sheet, 33, "Technical Read-Through", 6);
  sheet.getRange("A34:F40").values = [
    ["Metric", "Value", "Status", "Decision Link", "Fix Hint", "Notes"],
    ["Chart source status", '=IF(B7<>"","captured","missing")', '=IF(B7<>"","OK","CHECK")', "Sources & Audit / Checks", "Add price/chart source ID", "A tradeable setup needs a traceable chart or market-data source."],
    ["Support / resistance", '=IF(AND(B19<>"",B20<>""),"Support: "&IF(LEN(B19)>110,LEFT(B19,110)&"...",B19)&" / Resistance: "&IF(LEN(B20)>70,LEFT(B20,70)&"...",B20),"Pending")', '=IF(AND(B19<>"",B20<>""),"OK","CHECK")', "Summary / Decision", "Add nearest support and resistance", "Used for entry timing and chase/no-chase."],
    ["Stop / invalidation", '=IF(AND(B23<>"",B25<>""),"Stop: "&B23&" / Invalidation: "&B25,"Pending")', '=IF(AND(B23<>"",B25<>""),"OK","CHECK")', "Decision / Checks", "Add stop and invalidation", "Stop controls trade risk; invalidation controls thesis/process risk."],
    ["Wave subjectivity guardrail", '=IF(OR(B26="",B26="not_started"),"not started",B26&" | alternate: "&B27)', '=IF(OR(B26="",B26="not_started",AND(B27<>"",B25<>"")),"OK","CHECK")', "Checks", "Add alternate count and invalidation when using waves", "Wave work is subjective; alternate count and invalidation are required when used."],
    ["Technical action", '=IF(B30<>"",B30,"Pending")', '=IF(B30<>"","OK","CHECK")', "Summary / Decision", "Choose action from validation list", "This can support/block timing, not change intrinsic value."],
    ["Valuation discipline", "Technicals are timing/risk-control only", "Rule", "Summary / Decision", "Do not override valuation gate", "Filing-first sources and valuation remain primary."],
  ];
  sheet.getRange("A34:F34").format.fill = "#D9EAF7";
  sheet.getRange("A34:F34").format.font = { bold: true };
  formulaRange(sheet.getRange("B35:C39"));
  sheet.getRange("B35:F40").format.wrapText = true;
  sheet.freezePanes.freezeRows(5);
  setWidths(sheet, [210, 280, 230, 110, 480, 260]);
}

function addTechnicalPriceHistory(sheet, technicalSetup) {
  const rows = technicalSetup?.priceHistoryRows;
  if (!Array.isArray(rows) || rows.length < 2) return;

  section(sheet, 43, "Three-Month Price Action", 6);
  section(sheet, 64, "Weekly Price / Moving Average Data", 6);
  const normalizedRows = normalizeResearchRows(rows.slice(0, 24), 6);
  const table = writeTable(sheet, 65, 1, [
    "Date", "Close", "20 DMA", "50 DMA", "Source ID", "Notes",
  ], normalizedRows);
  sheet.getRange(`A${table.firstDataRow}:A${table.lastDataRow}`).setNumberFormat("@");
  sheet.getRange(`B${table.firstDataRow}:D${table.lastDataRow}`).setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange(`E${table.firstDataRow}:F${table.lastDataRow}`).format.wrapText = true;

  const chartRange = sheet.getRange(`A65:D${table.lastDataRow}`);
  const chart = sheet.charts.add("line", chartRange);
  chart.title = "Price and moving averages";
  chart.titleTextStyle.fontSize = 12;
  chart.hasLegend = true;
  chart.xAxis = { axisType: "textAxis", textStyle: { fontSize: 9 } };
  chart.yAxis = { numberFormatCode: "$0", textStyle: { fontSize: 9 } };
  chart.setPosition("A45", "F62");
}

function addCompetitivePosition(workbook) {
  const sheet = getSheet(workbook, "Competitive Position");
  title(sheet, "Competitive Position", "Power framework scoring: evidence first, score second.", 9);
  writeTable(sheet, 4, 1, [
    "power_type", "score_1_to_5", "evidence", "counter_evidence", "durability", "time_horizon", "source_id", "confidence", "notes",
  ], [
    ["Scale Economies", null, "", "", "", "", "", "", ""],
    ["Network Effects", null, "", "", "", "", "", "", ""],
    ["Switching Costs", null, "", "", "", "", "", "", ""],
    ["Brand / Distribution", null, "", "", "", "", "", "", ""],
    ["Proprietary / Cornered Resource", null, "", "", "", "", "", "", ""],
    ["Process Power / Execution", null, "", "", "", "", "", "", ""],
  ]);
  inputRange(sheet.getRange("B5:I10"));
  section(sheet, 13, "Competitive Landscape", 9);
  writeTable(sheet, 14, 1, [
    "competitor", "segment", "relative_strength", "pricing_power", "market_share_signal", "likely_response", "source_id", "notes",
  ], Array.from({ length: 8 }, () => ["", "", "", "", "", "", "", ""]));
  inputRange(sheet.getRange("A15:H22"));
  setWidths(sheet, [210, 110, 300, 300, 150, 150, 120, 120, 300]);
  sheet.getRange("C:D").format.wrapText = true;
  sheet.getRange("H:I").format.wrapText = true;
}

function addGameTheory(workbook) {
  const sheet = getSheet(workbook, "Game Theory");
  title(sheet, "Game Theory", "Map players, objectives, constraints, likely responses, and thesis impact.", 9);
  writeTable(sheet, 4, 1, [
    "player", "role", "objective", "constraints", "likely_move", "impact_on_target", "probability", "source_id", "notes",
  ], [
    ["Target company", "", "", "", "", "", null, "", ""],
    ["Primary competitor", "", "", "", "", "", null, "", ""],
    ["Key customer segment", "", "", "", "", "", null, "", ""],
    ["Critical supplier / platform", "", "", "", "", "", null, "", ""],
    ["Regulator / standard setter", "", "", "", "", "", null, "", ""],
  ]);
  inputRange(sheet.getRange("A5:I9"));
  sheet.getRange("G5:G9").setNumberFormat("0.0%");
  section(sheet, 12, "Strategic Game", 9);
  sheet.getRange("A13:I18").values = [
    ["Game", "Question", "Likely Equilibrium", "Bull Probability Impact", "Bear Probability Impact", "M&A Optionality", "Key Monitor", "Source ID", "Notes"],
    ["Entry deterrence", "", "", null, null, null, "", "", ""],
    ["Pricing power", "", "", null, null, null, "", "", ""],
    ["Customer bargaining", "", "", null, null, null, "", "", ""],
    ["Platform dependency", "", "", null, null, null, "", "", ""],
    ["M&A / consolidation", "", "", null, null, null, "", "", ""],
  ];
  sheet.getRange("A13:I13").format.fill = "#D9EAF7";
  sheet.getRange("A13:I13").format.font = { bold: true };
  inputRange(sheet.getRange("B14:I18"));
  sheet.getRange("D14:F18").setNumberFormat("0.0%");
  setWidths(sheet, [170, 260, 280, 140, 140, 130, 180, 120, 300]);
  sheet.getRange("C:C").format.wrapText = true;
  sheet.getRange("I:I").format.wrapText = true;
}

function addValuationModel(workbook, args, data = {}) {
  const sheet = getSheet(workbook, "Valuation Model");
  const researchOnly = isResearchOnly(data);
  const scenarioPolicyV4 = v4ScenarioPolicy(data);
  const scenarioPolicyV5 = v5ScenarioPolicy(data);
  if (scenarioPolicyV4 && scenarioPolicyV5) {
    throw new Error("A workbook cannot declare both V4 and V5 valuation policies.");
  }
  const v4FormulaProfile = scenarioPolicyV4 != null;
  const v5FormulaProfile = scenarioPolicyV5 != null;
  const capitalIntensiveFormulaProfile = v4FormulaProfile || v5FormulaProfile;
  const valuationPolicyV4 = v4FormulaProfile
    ? exactV4ValuationPolicyIdentity(data)
    : null;
  const valuationPolicyV5 = v5FormulaProfile
    ? exactV5ValuationPolicyIdentity(data)
    : null;
  const v4ShareContract = v4FormulaProfile
    ? v4ShareCountContract(scenarioPolicyV4)
    : null;
  const v5Contract = v5FormulaProfile
    ? v5PolicyContract(scenarioPolicyV5)
    : null;
  const v4PeerCount = v4FormulaProfile
    ? scenarioPolicyV4?.targetBlock?.peerYieldDistribution?.observations?.length
    : null;
  if (v4FormulaProfile && (!Number.isInteger(v4PeerCount) || v4PeerCount < 5 || v4PeerCount > 12)) {
    throw new Error("Scenario Policy V4 peer observations must contain 5-12 rows.");
  }
  const v4PeerYieldRange = v4FormulaProfile
    ? `G57:G${56 + v4PeerCount}`
    : null;
  const v5PeerCount = v5FormulaProfile ? v5Contract.peerRows.length : null;
  const v5PeerYieldRange = v5FormulaProfile
    ? `T${V5_PEER_FIRST_ROW}:T${V5_PEER_FIRST_ROW + v5PeerCount - 1}`
    : null;
  title(
    sheet,
    "Valuation Model",
    researchOnly
      ? "Research-only policy gate. Reported anchors and the arithmetic 2x hurdle are retained; valuation scenarios and investment outputs are intentionally unavailable."
      : v4FormulaProfile
        ? "Qualified peer forward-GAAP-gross-profit yield with a source-bound net-funding bridge. Subject price enters only return and contribution formulas."
      : v5FormulaProfile
        ? "Qualified peer forward-GAAP-gross-profit yield with symmetric capital-claim ledgers and a formula-driven holder-max conversion solver. Subject price enters only returns and decision diagnostics."
      : "Scenario model. Replace template assumptions with filing-backed or explicitly sourced assumptions.",
    12,
  );
  section(sheet, 4, "Core Inputs", 12);
  sheet.getRange("A5:D14").values = [
    ["Input", "Value", "Source", "Notes"],
    ["Current Price", null, "", "Spot price at analysis time"],
    [
      capitalIntensiveFormulaProfile ? (v5FormulaProfile ? "Base-Scenario Final Diluted Shares (mm)" : "Point-in-Time Base Diluted Shares (mm)") : "Diluted Shares (mm)",
      capitalIntensiveFormulaProfile ? null : "='Financial History'!G23",
      capitalIntensiveFormulaProfile ? "Point-in-Time Claim Ledgers" : "Financial History",
      capitalIntensiveFormulaProfile
        ? (v5FormulaProfile
          ? "Base scenario after ordinary, holder-max convertible, and applicable contingent claims; GAAP diluted WASO remains historical only"
          : "Basic shares plus ordinary point-in-time claims; GAAP diluted WASO remains historical only")
        : "Latest diluted shares",
    ],
    ["Latest Revenue (reporting currency mm)", "='Financial History'!G6", "Financial History", "Revenue base for scenario math"],
    ["Latest Operating Income (reporting currency mm)", researchOnly ? "='Financial History'!G24" : null, researchOnly ? "Financial History" : "Scenario Policy", capitalIntensiveFormulaProfile ? `Eligibility anchor only; ${v5FormulaProfile ? "V5" : "V4"} target formulas do not use operating income` : "Reported operating-income anchor; reporting currency may differ from listing currency"],
    ["Benchmark", args.benchmark, "", "Use QQQ or sector ETF when more appropriate"],
    ["Horizon Months", 12, "", "Default review horizon"],
    ["Valuation Method", researchOnly ? "policy_ineligible" : v5FormulaProfile ? V5_METHOD_VERSION : v4FormulaProfile ? V4_METHOD_VERSION : "Relative equity / operating income", "", researchOnly ? "No controlled valuation is available; all decision outputs remain unissued." : v5FormulaProfile ? "Forward gross profit / qualified peer yield plus funding, solved against holder-max capital claims; contingent dilution applies once" : v4FormulaProfile ? "Forward gross profit / qualified peer yield + net funding adjustment; target = equity value / diluted shares" : "Target/current uses a dimensionless operating-income ratio"],
    [
      capitalIntensiveFormulaProfile ? "Point-in-Time Basic Shares (mm)" : "Audit Basic Shares (mm)",
      null,
      capitalIntensiveFormulaProfile ? "Point-in-Time Share Ledger" : "Decision dilution",
      capitalIntensiveFormulaProfile ? "Issuer-disclosed point-in-time basic shares" : "Canonical basic-share denominator",
    ],
    [
      v5FormulaProfile ? "Base-Scenario Final Diluted Shares (mm)" : v4FormulaProfile ? "Point-in-Time Base Diluted Shares (mm)" : "Audit Diluted Shares (mm)",
      null,
      '=IF(B13=0,"",B14/B13-1)',
      capitalIntensiveFormulaProfile
        ? (v5FormulaProfile
          ? "Base-scenario final shares after optional conversion and contingent dilution; column C reconciles total dilution"
          : "Basic shares plus ordinary claims; column C reconciles ordinary dilution")
        : "Canonical diluted shares; column C calculates dilution",
    ],
  ];
  sheet.getRange("A5:D5").format.fill = "#D9EAF7";
  sheet.getRange("A5:D5").format.font = { bold: true };
  inputRange(sheet.getRange("B6:D6"));
  inputRange(sheet.getRange("B10:D12"));
  if (v4FormulaProfile) {
    sheet.getRange("B7").formulas = [["=$B$14"]];
    sheet.getRange("B13").formulas = [[`=$B$${V4_SHARE_SUMMARY_ROWS.basicSharesOutstanding}`]];
    sheet.getRange("B14").formulas = [[`=$B$${V4_SHARE_SUMMARY_ROWS.baseDilutedShares}`]];
    formulaRange(sheet.getRange("B13:B14"));
  } else if (v5FormulaProfile) {
    const baseSummaryRow = v5Contract.layout.solverSummaryRows.base;
    sheet.getRange("B7").formulas = [["=$B$14"]];
    sheet.getRange("B13").formulas = [[`=$B$${V5_SHARE_SUMMARY_ROWS.basicSharesOutstanding}`]];
    sheet.getRange("B14").formulas = [[`=$H$${baseSummaryRow}`]];
    formulaRange(sheet.getRange("B13:B14"));
  } else {
    inputRange(sheet.getRange("B13:B14"));
  }
  formulaRange(sheet.getRange("B7:B9"));
  formulaRange(sheet.getRange("C14"));
  sheet.getRange("B6:B9").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B7:B9").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  sheet.getRange("B13:B14").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  sheet.getRange("C14").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("B12:D12").format.wrapText = true;
  sheet.getRange("B12:D12").format.rowHeightPx = 42;
  if (capitalIntensiveFormulaProfile) {
    sheet.getRange("A7:D7").format.wrapText = true;
    sheet.getRange("A7:D7").format.rowHeightPx = 38;
    sheet.getRange("A13:D14").format.wrapText = true;
    sheet.getRange("A13:D14").format.rowHeightPx = 38;
  }
  section(sheet, 15, "Scenario Table", 12);
  writeTable(sheet, 16, 1, capitalIntensiveFormulaProfile ? [
    "scenario", "probability", "revenue_growth", "forward_gaap_gross_margin", "selected_peer_forward_gp_ev_yield", v5FormulaProfile ? "common_value_pool_before_convertible_claims" : "equity_value", "target_price", "return", "contribution", "notes",
  ] : [
    "scenario", "probability", "revenue_growth", "operating_margin", "relative_valuation_factor", "operating_income", "target_price", "return", "contribution", "notes",
  ], researchOnly ? [
    ["Bull", null, null, null, null, null, null, null, null, "Policy-ineligible valuation; no scenario issued."],
    ["Base", null, null, null, null, null, null, null, null, "Policy-ineligible valuation; no scenario issued."],
    ["Disappointing", null, null, null, null, null, null, null, null, "Legacy display row; no valuation issued."],
    ["Bear", null, null, null, null, null, null, null, null, "Policy-ineligible valuation; no scenario issued."],
    ["Home run / 2x tail", null, null, null, null, null, null, null, null, "No tail target or 2x verdict is issued."],
  ] : [
    ["Bull", 0.25, null, null, null, null, null, null, null, ""],
    ["Base", 0.5, null, null, null, null, null, null, null, ""],
    ["Disappointing", 0, null, null, null, null, null, null, null, "Legacy display row; excluded from canonical three-scenario math."],
    ["Bear", 0.25, null, null, null, null, null, null, null, ""],
    ["Home run / 2x tail", 0, null, null, null, null, null, null, null, "Optional low-probability tail; the ordinary bull case remains the credibility gate."],
  ]);
  sheet.getRange("K16:K21").values = researchOnly || capitalIntensiveFormulaProfile ? [
    ["scenario_diluted_shares_mm"],
    [""],
    [""],
    [""],
    [""],
    [""],
  ] : [
    ["scenario_diluted_shares_mm"],
    ["=B7"],
    ["=B7"],
    ["=B7"],
    ["=B7"],
    ["=B7"],
  ];
  sheet.getRange("L16:L21").values = [
    ["context_bridge_ids"],
    [""],
    [""],
    [""],
    [""],
    [""],
  ];
  sheet.getRange("K16").format = { fill: "#D9EAF7", font: { bold: true } };
  sheet.getRange("L16").format = { fill: "#D9EAF7", font: { bold: true } };
  inputRange(sheet.getRange("B17:E21"));
  inputRange(sheet.getRange("J17:J21"));
  inputRange(sheet.getRange("K17:K21"));
  inputRange(sheet.getRange("L17:L21"));
  if (capitalIntensiveFormulaProfile) {
    const quantileCells = v5FormulaProfile ? V5_SCENARIO_QUANTILE_CELLS : V4_SCENARIO_QUANTILE_CELLS;
    sheet.getRange("E17:E21").values = [
      [`=${quantileCells.bull}`],
      [`=${quantileCells.base}`],
      [""],
      [`=${quantileCells.bear}`],
      [""],
    ];
    formulaRange(sheet.getRange("E17:E18"));
    formulaRange(sheet.getRange("E20"));
  }
  sheet.getRange("F17:F21").formulasR1C1 = researchOnly ? Array.from({ length: 5 }, () => [
    '=IF(R12C2="policy_ineligible","",IF(COUNT(R8C2,RC[-3],RC[-2])<3,"",IFERROR(R8C2*(1+RC[-3])*RC[-2],"")))',
  ]) : v5FormulaProfile ? [
    ['=IF(COUNT(R8C2,RC[-3],RC[-2],RC[-1],R60C2)<5,"",IFERROR((R8C2*(1+RC[-3])*RC[-2]/RC[-1])+R60C2,""))'],
    ['=IF(COUNT(R8C2,RC[-3],RC[-2],RC[-1],R60C2)<5,"",IFERROR((R8C2*(1+RC[-3])*RC[-2]/RC[-1])+R60C2,""))'],
    ["=0"],
    ['=IF(COUNT(R8C2,RC[-3],RC[-2],RC[-1],R60C2)<5,"",IFERROR((R8C2*(1+RC[-3])*RC[-2]/RC[-1])+R60C2,""))'],
    ["=0"],
  ] : v4FormulaProfile ? [
    ['=IF(COUNT(R8C2,RC[-3],RC[-2],RC[-1],R50C2)<5,"",IFERROR((R8C2*(1+RC[-3])*RC[-2]/RC[-1])+R50C2,""))'],
    ['=IF(COUNT(R8C2,RC[-3],RC[-2],RC[-1],R50C2)<5,"",IFERROR((R8C2*(1+RC[-3])*RC[-2]/RC[-1])+R50C2,""))'],
    ["=0"],
    ['=IF(COUNT(R8C2,RC[-3],RC[-2],RC[-1],R50C2)<5,"",IFERROR((R8C2*(1+RC[-3])*RC[-2]/RC[-1])+R50C2,""))'],
    ["=0"],
  ] : [
    ['=IF(COUNT(R8C2,RC[-3],RC[-2])<3,"",IFERROR(R8C2*(1+RC[-3])*RC[-2],""))'],
    ['=IF(COUNT(R8C2,RC[-3],RC[-2])<3,"",IFERROR(R8C2*(1+RC[-3])*RC[-2],""))'],
    ["=0"],
    ['=IF(COUNT(R8C2,RC[-3],RC[-2])<3,"",IFERROR(R8C2*(1+RC[-3])*RC[-2],""))'],
    ["=0"],
  ];
  sheet.getRange("G17:G21").formulasR1C1 = researchOnly ? Array.from({ length: 5 }, () => [
    '=IF(R12C2="policy_ineligible","",IF(COUNT(R6C2,R7C2,R9C2,RC[-1],RC[-2],RC[4])<6,"",IFERROR(R6C2*(RC[-1]/R9C2)*RC[-2]*(R7C2/RC[4]),"")))',
  ]) : v5FormulaProfile ? [
    [`=$K$${v5Contract.layout.solverSummaryRows.bull}`],
    [`=$K$${v5Contract.layout.solverSummaryRows.base}`],
    ["=0"],
    [`=$K$${v5Contract.layout.solverSummaryRows.bear}`],
    ["=0"],
  ] : v4FormulaProfile ? [
    ['=IF(COUNT(RC[-1],RC[4])<2,"",IFERROR(RC[-1]/RC[4],""))'],
    ['=IF(COUNT(RC[-1],RC[4])<2,"",IFERROR(RC[-1]/RC[4],""))'],
    ["=0"],
    ['=IF(COUNT(RC[-1],RC[4])<2,"",IFERROR(RC[-1]/RC[4],""))'],
    ["=0"],
  ] : [
    ['=IF(COUNT(R6C2,R7C2,R9C2,RC[-1],RC[-2],RC[4])<6,"",IFERROR(R6C2*(RC[-1]/R9C2)*RC[-2]*(R7C2/RC[4]),""))'],
    ['=IF(COUNT(R6C2,R7C2,R9C2,RC[-1],RC[-2],RC[4])<6,"",IFERROR(R6C2*(RC[-1]/R9C2)*RC[-2]*(R7C2/RC[4]),""))'],
    ["=0"],
    ['=IF(COUNT(R6C2,R7C2,R9C2,RC[-1],RC[-2],RC[4])<6,"",IFERROR(R6C2*(RC[-1]/R9C2)*RC[-2]*(R7C2/RC[4]),""))'],
    ["=0"],
  ];
  sheet.getRange("H17:H21").formulasR1C1 = researchOnly ? Array.from({ length: 5 }, () => [
    '=IF(R12C2="policy_ineligible","",IF(OR(RC[-1]="",NOT(ISNUMBER(R6C2))),"",IFERROR(RC[-1]/R6C2-1,"")))',
  ]) : [
    ['=IF(OR(RC[-1]="",NOT(ISNUMBER(R6C2))),"",IFERROR(RC[-1]/R6C2-1,""))'],
    ['=IF(OR(RC[-1]="",NOT(ISNUMBER(R6C2))),"",IFERROR(RC[-1]/R6C2-1,""))'],
    ["=0"],
    ['=IF(OR(RC[-1]="",NOT(ISNUMBER(R6C2))),"",IFERROR(RC[-1]/R6C2-1,""))'],
    ["=0"],
  ];
  sheet.getRange("I17:I21").formulasR1C1 = researchOnly ? Array.from({ length: 5 }, () => [
    '=IF(R12C2="policy_ineligible","",IF(RC[-1]="","",IFERROR(RC[-7]*RC[-1],"")))',
  ]) : [
    ['=IF(RC[-1]="","",IFERROR(RC[-7]*RC[-1],""))'],
    ['=IF(RC[-1]="","",IFERROR(RC[-7]*RC[-1],""))'],
    ["=0"],
    ['=IF(RC[-1]="","",IFERROR(RC[-7]*RC[-1],""))'],
    ["=0"],
  ];
  if (v5FormulaProfile) {
    sheet.getRange("K17:K21").formulas = [
      [`=$H$${v5Contract.layout.solverSummaryRows.bull}`],
      [`=$H$${v5Contract.layout.solverSummaryRows.base}`],
      ["=0"],
      [`=$H$${v5Contract.layout.solverSummaryRows.bear}`],
      ["=0"],
    ];
    formulaRange(sheet.getRange("K17:K21"));
  }
  formulaRange(sheet.getRange("F17:I21"));
  sheet.getRange("B17:D21").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("E17:E21").setNumberFormat(capitalIntensiveFormulaProfile ? "0.00%;[Red](0.00%);-" : "0.0x;[Red](0.0x);-");
  sheet.getRange("F17:F21").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  sheet.getRange("G17:G21").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("H17:I21").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("K17:K21").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  section(sheet, 23, "Scenario Summary", 12);
  sheet.getRange("A24:B30").values = researchOnly ? [
    ["Metric", "Value"],
    ["Probability Sum", '=IF($B$12="policy_ineligible","",SUM(B17:B21))'],
    ["Expected Return", '=IF($B$12="policy_ineligible","",SUM(I17:I21))'],
    ["Probability of Loss", '=IF($B$12="policy_ineligible","",SUMIF(H17:H21,"<0",B17:B21))'],
    ["Base Target", '=IF($B$12="policy_ineligible","",G18)'],
    ["Expected Target", '=IF($B$12="policy_ineligible","",SUMPRODUCT(B17:B21,G17:G21))'],
    ["Conditional Expected Loss", '=IF($B$12="policy_ineligible","",IF(B27=0,0,-SUMIF(H17:H21,"<0",I17:I21)/B27))'],
  ] : [
    ["Metric", "Value"],
    ["Probability Sum", "=SUM(B17:B21)"],
    ["Expected Return", "=SUM(I17:I21)"],
    ["Probability of Loss", '=SUMIF(H17:H21,"<0",B17:B21)'],
    ["Base Target", "=G18"],
    ["Expected Target", "=SUMPRODUCT(B17:B21,G17:G21)"],
    ["Conditional Expected Loss", '=IF(B27=0,0,-SUMIF(H17:H21,"<0",I17:I21)/B27)'],
  ];
  sheet.getRange("A24:B24").format.fill = "#D9EAF7";
  sheet.getRange("A24:B24").format.font = { bold: true };
  formulaRange(sheet.getRange("B25:B30"));
  sheet.getRange("B25:B27").setNumberFormat("0.0%");
  sheet.getRange("B28:B29").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B30").setNumberFormat("0.0%;[Red](0.0%);-");
  section(sheet, 31, "2x Hurdle / Technical Timing Bridge", 12);
  sheet.getRange("A32:E38").values = [
    ["Metric", "Value", "Source", "Status", "Notes"],
    ["2x Required Price", '=IF(ISNUMBER(B6),B6*2,"")', "Valuation Model", '=IF(ISNUMBER(B33),"OK","CHECK")', "Minimum price needed for a 2x outcome from current entry."],
    ["Bull Target Gap To 2x", researchOnly ? "" : '=IF(AND(ISNUMBER(G17),ISNUMBER(B33)),G17/B33-1,"")', researchOnly ? "Unavailable" : "Scenario Table", researchOnly ? "N/A" : '=IF(ISNUMBER(B34),"OK","CHECK")', researchOnly ? "No target gap is calculated without a controlled valuation." : "Negative means the bull case is still below 2x."],
    ["Technical Buy Zone", '=IF(\'Technical Setup\'!B24<>"",\'Technical Setup\'!B24,"Pending")', "Technical Setup", '=IF(B35<>"Pending","OK","CHECK")', "Entry timing can improve risk/reward but does not change scenario target prices."],
    ["Technical Action", '=IF(\'Technical Setup\'!B30<>"",\'Technical Setup\'!B30,"Pending")', "Technical Setup", '=IF(B36<>"Pending","OK","CHECK")', "Use for chase/no-chase, stop and sizing discipline."],
    ["Valuation Override Allowed?", "No", "Template rule", "OK", "Chart work cannot override filing-first valuation or source checks."],
    ["Next Technical Refresh", "", "Analyst input", "not_started", "Set when price enters buy zone, breaks resistance, fills/retests gap, or catalyst window opens."],
  ];
  sheet.getRange("A32:E32").format.fill = "#D9EAF7";
  sheet.getRange("A32:E32").format.font = { bold: true };
  formulaRange(sheet.getRange("B33:D36"));
  inputRange(sheet.getRange("B38:E38"));
  sheet.getRange("B33:B33").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B34:B34").setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange("E:E").format.wrapText = true;
  setWidths(sheet, [180, 220, 130, 130, 130, 130, 130, 120, 120, 360, 150, 220]);
  sheet.getRange("J:J").format.wrapText = true;
  sheet.getRange("L:L").format.wrapText = true;

  if (v4FormulaProfile) {
    section(sheet, 40, "V4 Net Funding Bridge", 12);
    sheet.getRange("A41:D53").values = [
      ["Funding metric", "Value ($mm)", "Formula / source", "Audit note"],
      ["Cash & Equivalents", null, "Scenario Policy V4", "Reported cash available to listed equity"],
      ["Total Debt", null, "Scenario Policy V4", "Debt-like claim component"],
      ["Lease Liabilities", null, "Scenario Policy V4", "Debt-like claim component"],
      ["Preferred Equity", null, "Scenario Policy V4", "Debt-like claim component"],
      ["Non-controlling Interests", null, "Scenario Policy V4", "Debt-like claim component"],
      ["Debt-like Claims", "=SUM(B43:B46)", "Formula", "Must reconcile to the price-free target block"],
      ["Selected Horizon Operating Cash Flow", null, "Scenario Policy V4", "Source-bound horizon cash inflow"],
      ["Selected Horizon Cash Capex", null, "Scenario Policy V4", "Source-bound horizon cash investment"],
      ["Net Funding Adjustment", "=B42+B48-B49-B47", "Formula", "Added once to enterprise value before per-share dilution"],
      ["Valuation Formula Profile", V4_VALUATION_FORMULA_PROFILE, "Workbook contract", "V4-only profile"],
      ["Target Input SHA-256", scenarioPolicyV4.targetInputSha256 || "", "Scenario Policy V4", "Price-free target input identity"],
      ["Target Block SHA-256", scenarioPolicyV4.targetBlockSha256 || "", "Scenario Policy V4", "Price-free target output identity"],
    ];
    sheet.getRange("A41:D41").format.fill = "#D9EAF7";
    sheet.getRange("A41:D41").format.font = { bold: true };
    inputRange(sheet.getRange("B42:B46"));
    inputRange(sheet.getRange("B48:B49"));
    formulaRange(sheet.getRange("B47"));
    formulaRange(sheet.getRange("B50"));
    sheet.getRange("B42:B50").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
    sheet.getRange("D41:D53").format.wrapText = true;
    sheet.getRange("A48:A49").format.wrapText = true;
    sheet.getRange("A48:D49").format.rowHeightPx = 48;
    sheet.getRange("B51:B53").format.wrapText = true;
    sheet.getRange("A51:D53").format.rowHeightPx = 48;

    const identityHeader = sheet.getRange("F41:L41");
    identityHeader.merge();
    identityHeader.values = [["Selected V4 Policy Identity"]];
    applyHeaderFill(identityHeader);
    identityHeader.format.borders = {
      preset: "outside",
      style: "thin",
      color: "#9EADBA",
    };
    for (const { field, label, row } of V4_POLICY_IDENTITY_ROWS) {
      sheet.getRange(`F${row}`).values = [[label]];
      const valueRange = sheet.getRange(`G${row}:L${row}`);
      valueRange.merge();
      valueRange.values = [[valuationPolicyV4[field]]];
    }
    sheet.getRange("F42:F50").format = {
      fill: "#F3F6F9",
      font: { bold: true, color: "#000000" },
      wrapText: true,
    };
    sheet.getRange("G42:L50").format = {
      fill: "#FFFFFF",
      font: { color: "#000000" },
      wrapText: false,
    };
    sheet.getRange("F42:L50").format.borders = {
      insideHorizontal: { style: "thin", color: "#D9E2E8" },
      top: { style: "thin", color: "#9EADBA" },
      bottom: { style: "thin", color: "#9EADBA" },
      left: { style: "thin", color: "#9EADBA" },
      right: { style: "thin", color: "#9EADBA" },
    };
    sheet.getRange("F42:L50").format.rowHeightPx = 30;
    sheet.getRange("F48:L49").format.rowHeightPx = 48;

    section(sheet, 55, "Qualified Peer Forward Gross-Profit Yield", 12);
    sheet.getRange("A56:J68").values = [
      ["peer_id", "ticker", "forward_revenue", "forward_gaap_gross_margin", "forward_gross_profit", "enterprise_value", "forward_gp_ev_yield", "ultimate_parent_id", "equity_value", "qualification"],
      ...Array.from({ length: 12 }, () => Array(10).fill("")),
    ];
    sheet.getRange("A56:J56").format.fill = "#D9EAF7";
    sheet.getRange("A56:J56").format.font = { bold: true };
    sheet.getRange("A56:J56").format.wrapText = true;
    sheet.getRange("A56:J56").format.rowHeightPx = 42;
    inputRange(sheet.getRange("A57:D68"));
    inputRange(sheet.getRange("F57:F68"));
    inputRange(sheet.getRange("H57:J68"));
    sheet.getRange("E57:E68").formulasR1C1 = Array.from({ length: 12 }, () => [
      '=IF(COUNT(RC[-2],RC[-1])<2,"",IFERROR(RC[-2]*RC[-1],""))',
    ]);
    sheet.getRange("G57:G68").formulasR1C1 = Array.from({ length: 12 }, () => [
      '=IF(COUNT(RC[-2],RC[-1])<2,"",IFERROR(RC[-2]/RC[-1],""))',
    ]);
    formulaRange(sheet.getRange("E57:E68"));
    formulaRange(sheet.getRange("G57:G68"));
    sheet.getRange("C57:C68").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
    sheet.getRange("D57:D68").setNumberFormat("0.0%;[Red](0.0%);-");
    sheet.getRange("E57:F68").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
    sheet.getRange("G57:G68").setNumberFormat("0.00%;[Red](0.00%);-");
    sheet.getRange("I57:I68").setNumberFormat('#,##0.0;[Red](#,##0.0);-');

    section(sheet, 70, "Nearest-Rank Peer Yield Quantiles", 12);
    sheet.getRange("A71:C73").values = [
      ["Q25", `=IF(COUNT(${v4PeerYieldRange})=0,"",SMALL(${v4PeerYieldRange},ROUNDUP(COUNT(${v4PeerYieldRange})*0.25,0)))`, "Bull selected yield"],
      ["Q50", `=IF(COUNT(${v4PeerYieldRange})=0,"",SMALL(${v4PeerYieldRange},ROUNDUP(COUNT(${v4PeerYieldRange})*0.50,0)))`, "Base selected yield"],
      ["Q75", `=IF(COUNT(${v4PeerYieldRange})=0,"",SMALL(${v4PeerYieldRange},ROUNDUP(COUNT(${v4PeerYieldRange})*0.75,0)))`, "Bear selected yield"],
    ];
    formulaRange(sheet.getRange("B71:B73"));
    sheet.getRange("B71:B73").setNumberFormat("0.00%;[Red](0.00%);-");

    section(sheet, 75, "Point-in-Time Share Count & Ordinary Claims", 12);
    sheet.getRange("A76:E84").values = [
      ["Share count field", "Value", "Basis", "Source IDs", "Primary Source IDs"],
      ["Schema Version", "", "", "", ""],
      ["Share Count Date", "", "", "", ""],
      ["Unit", "", "", "", ""],
      ["Ordinary Dilution Disposition", "", "", "", ""],
      ["Coverage", "", "", "", ""],
      ["Basic Shares Outstanding (mm)", "", "", "", ""],
      ["Ordinary Dilutive Shares (mm)", "", "Visible ordinary claim ledger", "", ""],
      ["Base Diluted Shares (mm)", "", "Basic shares + ordinary claims", "", ""],
    ];
    sheet.getRange("A76:E76").format.fill = "#D9EAF7";
    sheet.getRange("A76:E76").format.font = { bold: true };
    inputRange(sheet.getRange("B77:E82"));
    sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.ordinaryDilutiveShares}`).formulas = [[
      `=SUM(C${V4_ORDINARY_CLAIM_FIRST_ROW}:C${v4ShareContract.claimLastRow})`,
    ]];
    sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.baseDilutedShares}`).formulas = [[
      `=B${V4_SHARE_SUMMARY_ROWS.basicSharesOutstanding}+B${V4_SHARE_SUMMARY_ROWS.ordinaryDilutiveShares}`,
    ]];
    formulaRange(sheet.getRange(
      `B${V4_SHARE_SUMMARY_ROWS.ordinaryDilutiveShares}:B${V4_SHARE_SUMMARY_ROWS.baseDilutedShares}`,
    ));
    sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.basicSharesOutstanding}:B${V4_SHARE_SUMMARY_ROWS.baseDilutedShares}`)
      .setNumberFormat('#,##0.0;[Red](#,##0.0);-');
    sheet.getRange("A77:E84").format.wrapText = true;
    sheet.getRange("A81:E82").format.rowHeightPx = 48;
    sheet.getRange("A83:E84").format.rowHeightPx = 34;

    const claimCapacity = Math.max(1, v4ShareContract.claims.length);
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_HEADER_ROW}:F${v4ShareContract.claimLastRow}`,
    ).values = [
      ["claim_id", "claim_type", "incremental_shares_mm", "basis", "source_ids", "primary_source_ids"],
      ...Array.from({ length: claimCapacity }, () => Array(6).fill("")),
    ];
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_HEADER_ROW}:F${V4_ORDINARY_CLAIM_HEADER_ROW}`,
    ).format.fill = "#D9EAF7";
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_HEADER_ROW}:F${V4_ORDINARY_CLAIM_HEADER_ROW}`,
    ).format.font = { bold: true };
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_HEADER_ROW}:F${V4_ORDINARY_CLAIM_HEADER_ROW}`,
    ).format.wrapText = true;
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_HEADER_ROW}:F${V4_ORDINARY_CLAIM_HEADER_ROW}`,
    ).format.rowHeightPx = 42;
    inputRange(sheet.getRange(
      `A${V4_ORDINARY_CLAIM_FIRST_ROW}:F${v4ShareContract.claimLastRow}`,
    ));
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_FIRST_ROW}:F${v4ShareContract.claimLastRow}`,
    ).format.wrapText = true;
    sheet.getRange(
      `A${V4_ORDINARY_CLAIM_FIRST_ROW}:F${v4ShareContract.claimLastRow}`,
    ).format.rowHeightPx = 54;
    sheet.getRange(
      `C${V4_ORDINARY_CLAIM_FIRST_ROW}:C${v4ShareContract.claimLastRow}`,
    ).setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  }
  if (v5FormulaProfile) {
    addV5ValuationEvidenceLayout(
      sheet,
      scenarioPolicyV5,
      valuationPolicyV5,
      v5Contract,
      v5PeerYieldRange,
    );
  }
  sheet.freezePanes.freezeRows(16);
}

function addV5ValuationEvidenceLayout(sheet, scenarioPolicy, valuationPolicy, contract, peerYieldRange) {
  const { layout } = contract;

  section(sheet, 40, "V5 Controlled Funding & Capital-Claim Bridge", 22);
  const fundingLabels = [
    ["Funding metric", "Value ($mm)", "Formula / source", "Audit note"],
    ["Cash & Equivalents", null, "Scenario Policy V5", "Reported cash available to listed common equity"],
    ["Total Debt", null, "Scenario Policy V5", "Reported debt anchor, including convertible debt"],
    ["Convertible Debt Included in Total Debt", null, "Scenario Policy V5", "Reconciles to convertible-debt claim anchors"],
    ["Straight Debt", "=B43-B44", "Formula", "Total debt less convertible debt; deducted before the holder-max solver"],
    ["Lease Liabilities", null, "Scenario Policy V5", "Senior claim deducted before the holder-max solver"],
    ["Preferred Equity Anchor", null, "Scenario Policy V5", "Reconciliation anchor only; never added after claim rows"],
    ["Fixed Preferred Claims", `=SUMIFS($E$${layout.subjectClaimFirst}:$E$${layout.subjectClaimLast},$B$${layout.subjectClaimFirst}:$B$${layout.subjectClaimLast},"nonconvertible_preferred")`, "Formula", "Fixed senior preferred claim deducted exactly once"],
    ["Non-controlling Interests", null, "Scenario Policy V5", "Senior claim deducted before the holder-max solver"],
    ["Claims Before Convertible Settlement", "=SUM(B45:B46,B48:B49)", "Formula", "Straight debt + leases + fixed preferred + NCI"],
    ["Additional Capital-Claim Distributions", `=SUMIFS($K$${layout.subjectClaimFirst}:$K$${layout.subjectClaimLast},$L$${layout.subjectClaimFirst}:$L$${layout.subjectClaimLast},"additional_funding_outflow")`, "Formula", "Only distributions not already included in forward OCF"],
    ["LTM Operating Cash Flow", null, "Scenario Policy V5", "Reported LTM input"],
    ["Annualized LTM Operating Cash Flow", "=B52*1.5", "Formula", "18-month translation"],
    ["Forward Cumulative Operating Cash Flow", null, "Scenario Policy V5", "Source-backed 18-month cumulative input"],
    ["Selected Operating Cash Flow", "=MIN(0,B53,B54)", "Formula", "No target credit for positive forward operating cash flow"],
    ["LTM Cash Capex", null, "Scenario Policy V5", "Reported positive cash-investment magnitude"],
    ["Annualized LTM Cash Capex", "=B56*1.5", "Formula", "18-month translation"],
    ["Forward Cumulative Cash Capex", null, "Scenario Policy V5", "Source-backed 18-month cumulative input"],
    ["Selected Cash Capex", "=MAX(B57,B58)", "Formula", "Conservative higher cash-investment requirement"],
    ["Common-Value Pool Adjustment Before Convertibles", "=B42+B55-B59-B50-B51", "Formula", "Applied once to scenario enterprise value before optional-claim settlement"],
    ["Valuation Formula Profile", V5_VALUATION_FORMULA_PROFILE, "Workbook contract", "V5-only profile"],
    ["Input SHA-256", scenarioPolicy.inputSha256 || "", "Scenario Policy V5", "Full comparison-input identity"],
    ["Target Input SHA-256", scenarioPolicy.targetInputSha256 || "", "Scenario Policy V5", "Price-free target-input identity"],
    ["Target Block SHA-256", scenarioPolicy.targetBlockSha256 || "", "Scenario Policy V5", "Price-free target-output identity"],
    ["Scenario Policy SHA-256", scenarioPolicy.scenarioPolicySha256 || "", "Scenario Policy V5", "Full selected-policy identity"],
    ["Solver Tolerance", 1e-12, "Controlled contract", "Comparison tolerance only; never changes serialized target values"],
  ];
  sheet.getRange("A41:D66").values = fundingLabels;
  applyHeaderFill(sheet.getRange("A41:D41"));
  inputRange(sheet.getRange("B42:B44"));
  inputRange(sheet.getRange("B46:B47"));
  inputRange(sheet.getRange("B49"));
  inputRange(sheet.getRange("B52"));
  inputRange(sheet.getRange("B54"));
  inputRange(sheet.getRange("B56"));
  inputRange(sheet.getRange("B58"));
  formulaRange(sheet.getRange("B45"));
  formulaRange(sheet.getRange("B48"));
  formulaRange(sheet.getRange("B50:B51"));
  formulaRange(sheet.getRange("B53"));
  formulaRange(sheet.getRange("B55"));
  formulaRange(sheet.getRange("B57"));
  formulaRange(sheet.getRange("B59:B60"));
  sheet.getRange("B42:B60").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  sheet.getRange("B61:B65").format.wrapText = true;
  sheet.getRange("B66").setNumberFormat("0.0E+00");
  sheet.getRange("A41:D66").format.wrapText = true;

  const identityHeader = sheet.getRange("F41:L41");
  identityHeader.merge();
  identityHeader.values = [["Selected V5 Policy Identity"]];
  applyHeaderFill(identityHeader);
  for (const { field, label, row } of V5_POLICY_IDENTITY_ROWS) {
    sheet.getRange(`F${row}`).values = [[label]];
    const valueRange = sheet.getRange(`G${row}:L${row}`);
    valueRange.merge();
    valueRange.values = [[valuationPolicy[field]]];
  }
  sheet.getRange("F42:F50").format = {
    fill: "#F3F6F9",
    font: { bold: true, color: "#000000" },
    wrapText: true,
  };
  sheet.getRange("G42:L50").format = { fill: "#FFFFFF", font: { color: "#000000" } };
  sheet.getRange("F42:L50").format.borders = {
    insideHorizontal: { style: "thin", color: "#D9E2E8" },
    top: { style: "thin", color: "#9EADBA" },
    bottom: { style: "thin", color: "#9EADBA" },
    left: { style: "thin", color: "#9EADBA" },
    right: { style: "thin", color: "#9EADBA" },
  };

  section(sheet, 67, "Symmetric Peer Enterprise Value & Forward Gross-Profit Yield", 22);
  const peerHeaders = [[
    "peer_id", "ticker", "current_price", "basic_shares", "ordinary_dilutive_shares", "base_diluted_shares",
    "total_debt", "convertible_debt", "straight_debt", "leases", "nci", "fixed_preferred_claims",
    "convertible_claim_value", "cash", "equity_value", "enterprise_value", "forward_revenue",
    "forward_gaap_gross_margin", "forward_gross_profit", "forward_gp_ev_yield", "ultimate_parent_id", "qualification",
  ]];
  sheet.getRange(`A68:V${V5_PEER_LAST_ROW}`).values = [
    ...peerHeaders,
    ...Array.from({ length: 12 }, () => Array(22).fill("")),
  ];
  applyHeaderFill(sheet.getRange("A68:V68"));
  sheet.getRange("A68:V68").format.wrapText = true;
  sheet.getRange("A68:V68").format.rowHeightPx = 52;
  for (let index = 0; index < contract.peerRows.length; index += 1) {
    const row = V5_PEER_FIRST_ROW + index;
    const peerShareRow = layout.peerShareFirst + index;
    sheet.getRange(`D${row}`).formulas = [[`=$J$${peerShareRow}`]];
    sheet.getRange(`E${row}`).formulas = [[
      `=SUMIF($A$${layout.peerOrdinaryFirst}:$A$${layout.peerOrdinaryLast},A${row},$D$${layout.peerOrdinaryFirst}:$D$${layout.peerOrdinaryLast})`,
    ]];
    sheet.getRange(`F${row}`).formulas = [[`=D${row}+E${row}`]];
    sheet.getRange(`I${row}`).formulas = [[`=G${row}-H${row}`]];
    sheet.getRange(`L${row}`).formulas = [[
      `=SUMIFS($F$${layout.peerCapitalFirst}:$F$${layout.peerCapitalLast},$A$${layout.peerCapitalFirst}:$A$${layout.peerCapitalLast},A${row},$C$${layout.peerCapitalFirst}:$C$${layout.peerCapitalLast},"nonconvertible_preferred")`,
    ]];
    sheet.getRange(`M${row}`).formulas = [[
      `=SUMIFS($P$${layout.peerCapitalFirst}:$P$${layout.peerCapitalLast},$A$${layout.peerCapitalFirst}:$A$${layout.peerCapitalLast},A${row},$C$${layout.peerCapitalFirst}:$C$${layout.peerCapitalLast},"convertible_debt")+SUMIFS($P$${layout.peerCapitalFirst}:$P$${layout.peerCapitalLast},$A$${layout.peerCapitalFirst}:$A$${layout.peerCapitalLast},A${row},$C$${layout.peerCapitalFirst}:$C$${layout.peerCapitalLast},"convertible_preferred")`,
    ]];
    sheet.getRange(`O${row}`).formulas = [[`=C${row}*F${row}`]];
    sheet.getRange(`P${row}`).formulas = [[`=O${row}+I${row}+J${row}+K${row}+L${row}+M${row}-N${row}`]];
    sheet.getRange(`S${row}`).formulas = [[`=Q${row}*R${row}`]];
    sheet.getRange(`T${row}`).formulas = [[`=S${row}/P${row}`]];
  }
  formulaRange(sheet.getRange(`D${V5_PEER_FIRST_ROW}:F${V5_PEER_FIRST_ROW + contract.peerRows.length - 1}`));
  formulaRange(sheet.getRange(`I${V5_PEER_FIRST_ROW}:I${V5_PEER_FIRST_ROW + contract.peerRows.length - 1}`));
  formulaRange(sheet.getRange(`L${V5_PEER_FIRST_ROW}:M${V5_PEER_FIRST_ROW + contract.peerRows.length - 1}`));
  formulaRange(sheet.getRange(`O${V5_PEER_FIRST_ROW}:P${V5_PEER_FIRST_ROW + contract.peerRows.length - 1}`));
  formulaRange(sheet.getRange(`S${V5_PEER_FIRST_ROW}:T${V5_PEER_FIRST_ROW + contract.peerRows.length - 1}`));
  sheet.getRange(`C${V5_PEER_FIRST_ROW}:Q${V5_PEER_LAST_ROW}`).setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  sheet.getRange(`R${V5_PEER_FIRST_ROW}:R${V5_PEER_LAST_ROW}`).setNumberFormat("0.0%;[Red](0.0%);-");
  sheet.getRange(`T${V5_PEER_FIRST_ROW}:T${V5_PEER_LAST_ROW}`).setNumberFormat("0.00%;[Red](0.00%);-");

  section(sheet, 82, "Nearest-Rank Peer Yield Quantiles", 22);
  sheet.getRange("A83:C85").values = [
    ["Q25", `=IF(COUNT(${peerYieldRange})=0,"",SMALL(${peerYieldRange},ROUNDUP(COUNT(${peerYieldRange})*0.25,0)))`, "Bull selected yield"],
    ["Q50", `=IF(COUNT(${peerYieldRange})=0,"",SMALL(${peerYieldRange},ROUNDUP(COUNT(${peerYieldRange})*0.50,0)))`, "Base selected yield"],
    ["Q75", `=IF(COUNT(${peerYieldRange})=0,"",SMALL(${peerYieldRange},ROUNDUP(COUNT(${peerYieldRange})*0.75,0)))`, "Bear selected yield"],
  ];
  formulaRange(sheet.getRange("B83:B85"));
  sheet.getRange("B83:B85").setNumberFormat("0.00%;[Red](0.00%);-");

  section(sheet, 87, "Subject Point-in-Time Share Count & Ordinary Claims", 22);
  sheet.getRange("A88:E96").values = [
    ["Share count field", "Value", "Basis", "Source IDs", "Primary Source IDs"],
    ["Schema Version", "", "", "", ""],
    ["Share Count Date", "", "", "", ""],
    ["Unit", "", "", "", ""],
    ["Ordinary Dilution Disposition", "", "", "", ""],
    ["Coverage", "", "", "", ""],
    ["Basic Shares Outstanding (mm)", "", "", "", ""],
    ["Ordinary Dilutive Shares (mm)", `=SUM(C${V5_ORDINARY_CLAIM_FIRST_ROW}:C${layout.ordinaryClaimLast})`, "Visible ordinary claim ledger", "", ""],
    ["Base Diluted Shares (mm)", "=B94+B95", "Basic shares + ordinary claims", "", ""],
  ];
  applyHeaderFill(sheet.getRange("A88:E88"));
  formulaRange(sheet.getRange("B95:B96"));
  sheet.getRange("B94:B96").setNumberFormat('#,##0.0;[Red](#,##0.0);-');
  sheet.getRange(`A${V5_ORDINARY_CLAIM_HEADER_ROW}:F${layout.ordinaryClaimLast}`).values = [
    ["claim_id", "claim_type", "incremental_shares_mm", "basis", "source_ids", "primary_source_ids"],
    ...Array.from({ length: Math.max(1, contract.share.claims.length) }, () => Array(6).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${V5_ORDINARY_CLAIM_HEADER_ROW}:F${V5_ORDINARY_CLAIM_HEADER_ROW}`));
  sheet.getRange(`A${V5_ORDINARY_CLAIM_HEADER_ROW}:F${layout.ordinaryClaimLast}`).format.wrapText = true;
  sheet.getRange(`C${V5_ORDINARY_CLAIM_FIRST_ROW}:C${layout.ordinaryClaimLast}`).setNumberFormat('#,##0.0;[Red](#,##0.0);-');

  section(sheet, layout.subjectCapitalSection, "Subject Controlled Capital-Claim Coverage", 22);
  const subjectSummaryRows = [
    ["Capital-claim field", "Value", "Basis", "Source IDs", "Primary Source IDs"],
    ["Schema Version", "", "", "", ""],
    ["Claim Date", "", "", "", ""],
    ["Currency", "", "", "", ""],
    ["Coverage", "", "", "", ""],
    ["Convertible Debt Anchor Total", `=SUMIFS($D$${layout.subjectClaimFirst}:$D$${layout.subjectClaimLast},$B$${layout.subjectClaimFirst}:$B$${layout.subjectClaimLast},"convertible_debt")`, "Visible capital-claim ledger", "", ""],
    ["Preferred Equity Anchor Total", `=SUMIFS($D$${layout.subjectClaimFirst}:$D$${layout.subjectClaimLast},$B$${layout.subjectClaimFirst}:$B$${layout.subjectClaimLast},"convertible_preferred")+SUMIFS($D$${layout.subjectClaimFirst}:$D$${layout.subjectClaimLast},$B$${layout.subjectClaimFirst}:$B$${layout.subjectClaimLast},"nonconvertible_preferred")`, "Visible capital-claim ledger", "", ""],
    ["Claim Count", `=COUNTA($A$${layout.subjectClaimFirst}:$A$${layout.subjectClaimLast})`, "Visible capital-claim ledger", "", ""],
  ];
  sheet.getRange(`A${layout.subjectCapitalHeader}:E${layout.subjectCapitalSummaryLast}`).values = subjectSummaryRows;
  applyHeaderFill(sheet.getRange(`A${layout.subjectCapitalHeader}:E${layout.subjectCapitalHeader}`));
  formulaRange(sheet.getRange(`B${layout.subjectCapitalSummaryFirst + 4}:B${layout.subjectCapitalSummaryLast}`));
  section(sheet, layout.subjectClaimSection, "Subject Capital-Claim Ledger", 22);
  sheet.getRange(`A${layout.subjectClaimHeader}:N${layout.subjectClaimLast}`).values = [
    ["claim_id", "claim_type", "included_in_anchor", "anchor_value", "senior_claim_value", "maximum_conversion_shares", "conversion_threshold", "payoff_model", "conversion_share_basis", "offset_disposition", "horizon_cash_distributions", "distribution_treatment", "source_ids", "primary_source_ids"],
    ...Array.from({ length: Math.max(1, contract.subjectClaims.length) }, () => Array(14).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.subjectClaimHeader}:N${layout.subjectClaimHeader}`));
  for (let index = 0; index < contract.subjectClaims.length; index += 1) {
    const row = layout.subjectClaimFirst + index;
    sheet.getRange(`G${row}`).formulas = [[
      `=IF(OR(B${row}="convertible_debt",B${row}="convertible_preferred"),E${row}/F${row},"")`,
    ]];
  }
  if (contract.subjectClaims.length) formulaRange(sheet.getRange(`G${layout.subjectClaimFirst}:G${layout.subjectClaimFirst + contract.subjectClaims.length - 1}`));

  section(sheet, layout.peerShareSection, "Peer Share-Count Coverage", 22);
  sheet.getRange(`A${layout.peerShareHeader}:M${layout.peerShareLast}`).values = [
    ["peer_id", "schema_version", "share_count_date", "unit", "ordinary_dilution_disposition", "coverage_status", "coverage_basis", "coverage_source_ids", "coverage_primary_source_ids", "basic_shares", "basic_basis", "basic_source_ids", "basic_primary_source_ids"],
    ...Array.from({ length: contract.peerRows.length }, () => Array(13).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.peerShareHeader}:M${layout.peerShareHeader}`));

  section(sheet, layout.peerOrdinarySection, "Peer Ordinary Dilution Claims", 22);
  sheet.getRange(`A${layout.peerOrdinaryHeader}:G${layout.peerOrdinaryLast}`).values = [
    ["peer_id", "claim_id", "claim_type", "incremental_shares", "basis", "source_ids", "primary_source_ids"],
    ...Array.from({ length: Math.max(1, contract.peerOrdinaryRows.length) }, () => Array(7).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.peerOrdinaryHeader}:G${layout.peerOrdinaryHeader}`));

  section(sheet, layout.peerCapitalSection, "Peer Controlled Capital-Claim Ledgers", 22);
  sheet.getRange(`A${layout.peerCapitalHeader}:R${layout.peerCapitalLast}`).values = [
    ["peer_id", "claim_id", "claim_type", "included_in_anchor", "anchor_value", "senior_claim_value", "maximum_conversion_shares", "conversion_threshold", "payoff_model", "conversion_share_basis", "offset_disposition", "horizon_cash_distributions", "distribution_treatment", "peer_current_price", "settlement", "economic_claim_value", "source_ids", "primary_source_ids"],
    ...Array.from({ length: Math.max(1, contract.peerCapitalRows.length) }, () => Array(18).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.peerCapitalHeader}:R${layout.peerCapitalHeader}`));
  for (let index = 0; index < contract.peerCapitalRows.length; index += 1) {
    const row = layout.peerCapitalFirst + index;
    sheet.getRange(`H${row}`).formulas = [[`=IF(G${row}>0,F${row}/G${row},"")`]];
    sheet.getRange(`N${row}`).formulas = [[`=SUMIF($A$${V5_PEER_FIRST_ROW}:$A$${V5_PEER_LAST_ROW},A${row},$C$${V5_PEER_FIRST_ROW}:$C$${V5_PEER_LAST_ROW})`]];
    sheet.getRange(`O${row}`).formulas = [[
      `=IF(OR(C${row}="convertible_debt",C${row}="convertible_preferred"),IF(G${row}*N${row}>=F${row},"as_converted","senior_claim"),"fixed_senior_claim")`,
    ]];
    sheet.getRange(`P${row}`).formulas = [[
      `=IF(OR(C${row}="convertible_debt",C${row}="convertible_preferred"),MAX(F${row},G${row}*N${row}),F${row})`,
    ]];
  }
  if (contract.peerCapitalRows.length) formulaRange(sheet.getRange(`H${layout.peerCapitalFirst}:P${layout.peerCapitalFirst + contract.peerCapitalRows.length - 1}`));

  section(sheet, layout.solverGroupSection, "Convertible Threshold Groups", 22);
  sheet.getRange(`A${layout.solverGroupHeader}:F${layout.solverGroupLast}`).values = [
    ["group_index", "claim_ids", "conversion_threshold", "senior_claim_value", "maximum_conversion_shares", "claim_count"],
    ...Array.from({ length: Math.max(1, contract.thresholdGroups.length) }, () => Array(6).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.solverGroupHeader}:F${layout.solverGroupHeader}`));
  const subjectClaimRowById = new Map(contract.subjectClaims.map((claim, index) => [claim.claimId, layout.subjectClaimFirst + index]));
  contract.thresholdGroups.forEach((group, index) => {
    const row = layout.solverGroupFirst + index;
    const representativeRow = subjectClaimRowById.get(group.claims[0].claimId);
    sheet.getRange(`A${row}:B${row}`).values = [[index + 1, group.claims.map((claim) => claim.claimId).join(", ")]];
    sheet.getRange(`C${row}`).formulas = [[`=$G$${representativeRow}`]];
    sheet.getRange(`D${row}`).formulas = [[`=SUMIF($G$${layout.subjectClaimFirst}:$G$${layout.subjectClaimLast},C${row},$E$${layout.subjectClaimFirst}:$E$${layout.subjectClaimLast})`]];
    sheet.getRange(`E${row}`).formulas = [[`=SUMIF($G$${layout.subjectClaimFirst}:$G$${layout.subjectClaimLast},C${row},$F$${layout.subjectClaimFirst}:$F$${layout.subjectClaimLast})`]];
    sheet.getRange(`F${row}`).formulas = [[`=COUNTIF($G$${layout.subjectClaimFirst}:$G$${layout.subjectClaimLast},C${row})`]];
  });
  if (contract.thresholdGroups.length) formulaRange(sheet.getRange(`C${layout.solverGroupFirst}:F${layout.solverGroupFirst + contract.thresholdGroups.length - 1}`));

  section(sheet, layout.solverCandidateSection, "Piecewise Holder-Max Solver Candidates", 22);
  sheet.getRange(`A${layout.solverCandidateHeader}:L${layout.solverCandidateLast}`).values = [
    ["scenario", "converted_group_count", "lower_threshold", "upper_threshold", "converted_senior_value", "converted_shares", "unconverted_senior_value", "common_value_pool", "candidate_price", "lower_ok", "upper_ok", "consistent"],
    ...Array.from({ length: 3 * (contract.thresholdGroups.length + 1) }, () => Array(12).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.solverCandidateHeader}:L${layout.solverCandidateHeader}`));
  const topScenarioRows = { bull: 17, base: 18, bear: 20 };
  for (const scenarioId of ["bull", "base", "bear"]) {
    const rows = layout.solverCandidateRows[scenarioId];
    rows.forEach((row, convertedGroupCount) => {
      const lowerRow = layout.solverGroupFirst + convertedGroupCount - 1;
      const upperRow = layout.solverGroupFirst + convertedGroupCount;
      const convertedLastRow = layout.solverGroupFirst + convertedGroupCount - 1;
      const lowerFormula = convertedGroupCount === 0 ? '=""' : `=$C$${lowerRow}`;
      const upperFormula = convertedGroupCount === contract.thresholdGroups.length ? '=""' : `=$C$${upperRow}`;
      const convertedSeniorFormula = convertedGroupCount === 0 ? "=0" : `=SUM($D$${layout.solverGroupFirst}:$D$${convertedLastRow})`;
      const convertedSharesFormula = convertedGroupCount === 0 ? "=0" : `=SUM($E$${layout.solverGroupFirst}:$E$${convertedLastRow})`;
      const totalSeniorFormula = contract.thresholdGroups.length
        ? `=SUM($D$${layout.solverGroupFirst}:$D$${layout.solverGroupFirst + contract.thresholdGroups.length - 1})-E${row}`
        : "=0";
      sheet.getRange(`A${row}:B${row}`).values = [[scenarioId, convertedGroupCount]];
      sheet.getRange(`C${row}:L${row}`).formulas = [[
        lowerFormula,
        upperFormula,
        convertedSeniorFormula,
        convertedSharesFormula,
        totalSeniorFormula,
        `=$F$${topScenarioRows[scenarioId]}`,
        `=IFERROR((H${row}-G${row})/($B$${V5_SHARE_SUMMARY_ROWS.baseDilutedShares}+F${row}),"")`,
        `=IF(C${row}="",1,IF(I${row}>=C${row}-$B$${V5_SOLVER_TOLERANCE_ROW},1,0))`,
        `=IF(D${row}="",1,IF(I${row}<D${row}-$B$${V5_SOLVER_TOLERANCE_ROW},1,0))`,
        `=IF(AND(I${row}>0,J${row}=1,K${row}=1),1,0)`,
      ]];
    });
  }
  formulaRange(sheet.getRange(`C${layout.solverCandidateFirst}:L${layout.solverCandidateLast}`));

  section(sheet, layout.solverSummarySection, "Scenario Solver & Dilution Summary", 22);
  sheet.getRange(`A${layout.solverSummaryHeader}:K${layout.solverSummaryRows.bear}`).values = [
    ["scenario", "consistent_candidate_count", "pre_contingent_target_price", "incremental_convertible_shares", "post_conversion_shares", "convertible_dilution_factor", "incremental_contingent_shares", "final_diluted_shares", "contingent_dilution_factor", "overall_dilution_factor", "target_price"],
    ...Array.from({ length: 3 }, () => Array(11).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.solverSummaryHeader}:K${layout.solverSummaryHeader}`));
  for (const scenarioId of ["bull", "base", "bear"]) {
    const row = layout.solverSummaryRows[scenarioId];
    const candidateRows = layout.solverCandidateRows[scenarioId];
    const first = candidateRows[0];
    const last = candidateRows[candidateRows.length - 1];
    sheet.getRange(`A${row}`).values = [[scenarioId]];
    sheet.getRange(`B${row}:F${row}`).formulas = [[
      `=SUM(L${first}:L${last})`,
      `=IF(B${row}=1,SUMPRODUCT(I${first}:I${last},L${first}:L${last}),"")`,
      `=SUMPRODUCT(F${first}:F${last},L${first}:L${last})`,
      `=$B$${V5_SHARE_SUMMARY_ROWS.baseDilutedShares}+D${row}`,
      `=$B$${V5_SHARE_SUMMARY_ROWS.baseDilutedShares}/E${row}`,
    ]];
    sheet.getRange(`H${row}:K${row}`).formulas = [[
      `=E${row}+G${row}`,
      `=E${row}/H${row}`,
      `=$B$${V5_SHARE_SUMMARY_ROWS.baseDilutedShares}/H${row}`,
      `=C${row}*I${row}`,
    ]];
  }
  formulaRange(sheet.getRange(`B${layout.solverSummaryRows.bull}:F${layout.solverSummaryRows.bear}`));
  formulaRange(sheet.getRange(`H${layout.solverSummaryRows.bull}:K${layout.solverSummaryRows.bear}`));

  section(sheet, layout.settlementSection, "Scenario Capital-Claim Settlements", 22);
  sheet.getRange(`A${layout.settlementHeader}:H${layout.settlementLast}`).values = [
    ["scenario", "claim_id", "claim_type", "conversion_threshold", "senior_claim_value", "maximum_conversion_shares", "settlement", "economic_claim_value"],
    ...Array.from({ length: Math.max(1, 3 * contract.subjectConvertibles.length) }, () => Array(8).fill("")),
  ];
  applyHeaderFill(sheet.getRange(`A${layout.settlementHeader}:H${layout.settlementHeader}`));
  let settlementRow = layout.settlementFirst;
  for (const scenarioId of ["bull", "base", "bear"]) {
    const summaryRow = layout.solverSummaryRows[scenarioId];
    for (const claim of [...contract.subjectConvertibles].sort((left, right) => String(left.claimId).localeCompare(String(right.claimId)))) {
      sheet.getRange(`A${settlementRow}:C${settlementRow}`).values = [[scenarioId, claim.claimId, claim.claimType]];
      sheet.getRange(`D${settlementRow}:H${settlementRow}`).formulas = [[
        `=SUMIF($A$${layout.subjectClaimFirst}:$A$${layout.subjectClaimLast},B${settlementRow},$G$${layout.subjectClaimFirst}:$G$${layout.subjectClaimLast})`,
        `=SUMIF($A$${layout.subjectClaimFirst}:$A$${layout.subjectClaimLast},B${settlementRow},$E$${layout.subjectClaimFirst}:$E$${layout.subjectClaimLast})`,
        `=SUMIF($A$${layout.subjectClaimFirst}:$A$${layout.subjectClaimLast},B${settlementRow},$F$${layout.subjectClaimFirst}:$F$${layout.subjectClaimLast})`,
        `=IF($C$${summaryRow}>=D${settlementRow}-$B$${V5_SOLVER_TOLERANCE_ROW},"as_converted","senior_claim")`,
        `=MAX(E${settlementRow},F${settlementRow}*$C$${summaryRow})`,
      ]];
      settlementRow += 1;
    }
  }
  if (contract.subjectConvertibles.length) formulaRange(sheet.getRange(`D${layout.settlementFirst}:H${settlementRow - 1}`));

  for (const range of [
    `A${layout.subjectCapitalHeader}:N${layout.subjectClaimLast}`,
    `A${layout.peerShareHeader}:R${layout.peerCapitalLast}`,
    `A${layout.solverGroupHeader}:L${layout.solverCandidateLast}`,
    `A${layout.solverSummaryHeader}:K${layout.solverSummaryRows.bear}`,
    `A${layout.settlementHeader}:H${layout.settlementLast}`,
  ]) {
    sheet.getRange(range).format.wrapText = true;
  }
  setWidths(sheet, [150, 135, 125, 135, 135, 135, 135, 135, 135, 125, 125, 145, 155, 150, 150, 150, 170, 150, 150, 145, 170, 120]);
}

function addDecision(workbook, args, data = {}) {
  const sheet = getSheet(workbook, "Decision");
  const researchOnly = isResearchOnly(data);
  const normalizedDataQuality = normalizeDataQuality(args.dataQuality);
  const normalizedDataQualityNotes = dataQualityNotes(args.dataQuality);
  title(
    sheet,
    "Decision",
    researchOnly
      ? "Research-only release. Technical evidence is retained for monitoring, but no recommendation, vehicle, target, 2x verdict, or actionable entry is issued."
      : "Final recommendation and execution expression. Score thesis and vehicle separately.",
    9,
  );
  section(sheet, 4, "Recommendation", 9);
  sheet.getRange("A5:C28").values = [
    ["Field", "Value", "Notes"],
    ["Recommendation", researchOnly ? "Not issued" : args.recommendation, researchOnly ? "Valuation policy is ineligible; this is not an investment call." : "buy / hold / sell / pass / watch"],
    ["Conviction", "", "high / medium / low / speculative"],
    ["Vehicle", researchOnly ? "No investment vehicle issued" : "", researchOnly ? "Technical evidence remains non-decisional." : "shares / LEAPS / short-term trade / options / pass / watch"],
    ["Setup / Buy Range", researchOnly ? "No actionable overlap" : "", researchOnly ? "No valuation ceiling exists to create an actionable overlap." : "Exact buy range, setup condition, or no-buy reason"],
    ["Max Position Size", "", "% of total portfolio or alpha pool"],
    ["Time Horizon", "", "Expected thesis horizon"],
    ["Next Review", "", "Earlier of earnings, catalyst, target, thesis break, or scheduled review"],
    ["Thesis", "", "One sentence"],
    ["Bull Case", "", "What has to happen for upside, including target and why"],
    ["Base Case", "", "Middle-case outcome and what it implies"],
    ["Bear Case", "", "Downside path and capital-protection implication"],
    ["Confirmation Triggers", "", "What would make the thesis stronger"],
    ["Invalidation Triggers", "", "What would break the thesis"],
    ["Primary Way To Be Wrong", "", "Most important failure mode"],
    ["Technical Action", '=IF(\'Technical Setup\'!B30<>"",\'Technical Setup\'!B30,"Pending")', "Technical overlay can support or block timing; it cannot override valuation."],
    ["Technical Buy Zone", '=IF(\'Technical Setup\'!B24<>"",\'Technical Setup\'!B24,"Pending")', "Chart/process-defined entry area."],
    ["Technical Stop / Invalidation", '=IF(OR(\'Technical Setup\'!B23<>"",\'Technical Setup\'!B25<>""),TEXTJOIN(" / ",TRUE,\'Technical Setup\'!B23,\'Technical Setup\'!B25),"Pending")', "Stop controls trade risk; invalidation controls chart/thesis risk."],
    ["Benchmark", args.benchmark, "SPY, QQQ, sector ETF, or custom"],
    ["Entry Price", "='Valuation Model'!B6", "Spot at analysis time"],
    ["Expected Value", researchOnly ? '=IF(\'Valuation Model\'!B12="policy_ineligible","",\'Valuation Model\'!B26)' : "='Valuation Model'!B26", researchOnly ? "Unavailable without a controlled valuation." : "Scenario EV"],
    ["2x Verdict", researchOnly ? '=IF(\'Valuation Model\'!B12="policy_ineligible","not_issued",IF(\'Valuation Model\'!G18>=\'Valuation Model\'!B33,"credible",IF(\'Valuation Model\'!G17>=\'Valuation Model\'!B33,"bull_case_only","not_credible")))' : '=IF(\'Valuation Model\'!G18>=\'Valuation Model\'!B33,"credible",IF(\'Valuation Model\'!G17>=\'Valuation Model\'!B33,"bull_case_only","not_credible"))', researchOnly ? "The arithmetic hurdle is retained, but no 2x investment verdict is issued." : "Controlled verdict: credible / bull_case_only / not_credible"],
    ["Data Quality", normalizedDataQuality, "complete / partial / blocked"],
    ["Data Quality Notes", normalizedDataQualityNotes, "Explain missing or blocked source categories when status is not complete."],
  ];
  sheet.getRange("D5:D28").values = [
    ["Context Bridge IDs"],
    ...Array.from({ length: 23 }, () => [""]),
  ];
  sheet.getRange("A5:C5").format.fill = "#D9EAF7";
  sheet.getRange("A5:C5").format.font = { bold: true };
  sheet.getRange("D5").format.fill = "#D9EAF7";
  sheet.getRange("D5").format.font = { bold: true };
  const ownerRiskHeader = sheet.getRange("E5:I5");
  ownerRiskHeader.merge();
  ownerRiskHeader.values = [["Owner Risk & Falsification"]];
  applyHeaderFill(ownerRiskHeader);
  for (const [labelRange, valueRange, label] of [
    ["E6:E7", "F6:I7", "Primary Downside"],
    ["E8:E9", "F8:I9", "Thesis Falsifier"],
  ]) {
    const labelCell = sheet.getRange(labelRange);
    labelCell.merge();
    labelCell.values = [[label]];
    applyHeaderFill(labelCell, "#EAF2F8", { color: "#000000" });
    const valueCell = sheet.getRange(valueRange);
    valueCell.merge();
    valueCell.values = [[""]];
    inputRange(valueCell);
    valueCell.format.wrapText = true;
    valueCell.format.borders = { preset: "outside", style: "thin", color: "#9EADBA" };
  }
  sheet.getRange("E6:I9").format.rowHeightPx = 34;
  sheet.getRange("E11").values = [["Listed Instrument ID"]];
  applyHeaderFill(sheet.getRange("E11"), "#EAF2F8", { color: "#000000" });
  const instrumentCell = sheet.getRange("F11:I11");
  instrumentCell.merge();
  instrumentCell.values = [[""]];
  inputRange(instrumentCell);
  instrumentCell.format.wrapText = true;
  instrumentCell.format.borders = { preset: "outside", style: "thin", color: "#9EADBA" };
  for (const [row, label] of [
    [13, "Valuation Entry Ceiling"],
    [14, "Technical Buy Range"],
    [15, "Actionable Buy Range"],
    [16, "Binding Constraint"],
  ]) {
    const labelCell = sheet.getRange(`E${row}`);
    labelCell.values = [[label]];
    applyHeaderFill(labelCell, "#EAF2F8", { color: "#000000" });
    const valueCell = sheet.getRange(`F${row}:I${row}`);
    valueCell.merge();
    valueCell.values = [[""]];
    inputRange(valueCell);
    valueCell.format.wrapText = true;
    valueCell.format.borders = { preset: "outside", style: "thin", color: "#9EADBA" };
  }
  sheet.getRange("F13:I13").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("E13:I16").format.rowHeightPx = 30;
  inputRange(sheet.getRange("B6:C19"));
  inputRange(sheet.getRange("B23:C23"));
  inputRange(sheet.getRange("B27:C28"));
  formulaRange(sheet.getRange("B20:B22"));
  formulaRange(sheet.getRange("B24:B26"));
  addListValidation(sheet.getRange("B27"), DATA_QUALITY_VALUES);
  sheet.getRange("B9:B22").format.wrapText = true;
  sheet.getRange("D6:D28").format.wrapText = true;
  sheet.getRange("B28:C28").format.wrapText = true;
  sheet.getRange("B24:B24").setNumberFormat('$#,##0.00;[Red]($#,##0.00);-');
  sheet.getRange("B25:B25").setNumberFormat("0.0%");
  sheet.getRange("A29:C29").values = [[
    "Prior Setup Backtest",
    '=IF(\'Earnings Tracker\'!B40<>"",\'Earnings Tracker\'!B40,"Not required / pending")',
    '=IF(\'Earnings Tracker\'!D35<>"","Historical reconstruction only; current recommendation remains "&B6,"Do not mix the historical reconstruction with the current call.")',
  ]];
  sheet.getRange("A29:A29").format.font = { bold: true };
  applyHeaderFill(sheet.getRange("A29:A29"), "#D9EAF7", { color: "#000000" });
  formulaRange(sheet.getRange("B29:C29"));
  sheet.getRange("B29:C29").format.wrapText = true;
  section(sheet, 30, "Vehicle Audit", 9);
  writeTable(sheet, 31, 1, [
    "vehicle", "status", "capital_at_risk", "breakeven_or_setup", "upside_capture", "timing_risk", "liquidity_or_data_gap", "decision",
  ], [
    ["Shares", "", "", "", "", "", "", ""],
    ["LEAPS", "", "", "", "", "", "", ""],
    ["Short-term stock trade", "", "", "", "", "", "", ""],
    ["Options spread", "", "", "", "", "", "", ""],
    ["Pass / watch", "", "", "", "", "", "", ""],
  ]);
  inputRange(sheet.getRange("B32:H36"));
  sheet.getRange("B32:H36").format.wrapText = true;
  section(sheet, 39, "Canonical Release Record", 9);
  sheet.getRange("A40:C46").values = [
    ["Canonical Artifact", "Binding Rule", "Status"],
    ["Research packet", "Normalize, validate, hash, and bind to the run manifest.", "Required"],
    ["Audited workbook", "All 14 tabs and formula checks must reconcile to the canonical packet.", "Required"],
    ["Native Sheet readback", "Verify tab structure and key decision/model values after conversion.", "Required"],
    ["Private Sites payload", "Context and Investment Memo views must use the same canonical decision.", "Required"],
    ["Sources", "Every material input and claim must resolve to the source ledger.", "Required"],
    ["Dated review artifact", "Score thesis, magnitude, timing, vehicle, and benchmark at review.", "Required when due"],
  ];
  sheet.getRange("A40:C40").format.fill = "#D9EAF7";
  sheet.getRange("A40:C40").format.font = { bold: true };
  setWidths(sheet, [210, 370, 520, 230, 160, 160, 190, 170, 120]);
  sheet.getRange("C:C").format.wrapText = true;
}

function addSourcesAudit(workbook, rowCapacity = 20) {
  const sheet = getSheet(workbook, "Sources & Audit");
  const lastRow = 4 + rowCapacity;
  title(sheet, "Sources & Audit", "Primary-source audit trail. Use compact Source IDs in model tabs.", 9);
  writeTable(sheet, 4, 1, [
    "source_id", "as_of_date", "source_type", "source_name", "url_or_path", "filing_period", "items_supported", "confidence", "notes",
  ], Array.from({ length: rowCapacity }, () => ["", null, "", "", "", "", "", "", ""]));
  inputRange(sheet.getRange(`A5:I${lastRow}`));
  sheet.getRange(`B5:B${lastRow}`).setNumberFormat("yyyy-mm-dd");
  setWidths(sheet, [100, 110, 120, 210, 420, 120, 300, 110, 300]);
  sheet.getRange("E:E").format.wrapText = true;
  sheet.getRange("G:I").format.wrapText = true;
  sheet.freezePanes.freezeRows(4);
}

function addChecks(workbook, data = {}) {
  const sheet = getSheet(workbook, "Checks");
  const researchOnly = isResearchOnly(data);
  const v4FormulaProfile = v4ScenarioPolicy(data) != null;
  const v5FormulaProfile = v5ScenarioPolicy(data) != null;
  title(
    sheet,
    "Checks",
    researchOnly
      ? "Formula-driven research-only audit. Any valuation output, investment call, or actionable-entry fabrication blocks publication."
      : "Exact formula-driven finance audit. Any non-OK row blocks release.",
    7,
  );
  sheet.getRange("A4:G10").values = researchOnly ? [
    ["check_id", "semantic_key", "status", "formula_or_cell_evidence", "actual", "expected", "tolerance"],
    ["RO-001", "publication_mode_and_policy_gate", '=IF(ABS(E5-F5)<=G5,"OK","CHECK")', "Summary!B10;Valuation Model!B12", '=IF(AND(\'Summary\'!B10="research_only",\'Valuation Model\'!B12="policy_ineligible"),1,0)', 1, 1e-9],
    ["RO-002", "valuation_outputs_blank", '=IF(ABS(E6-F6)<=G6,"OK","CHECK")', "Valuation Model!B17:I21,K17:K21,B25:B30", "=COUNT('Valuation Model'!B17:I21,'Valuation Model'!K17:K21,'Valuation Model'!B25:B30)", 0, 1e-9],
    ["RO-003", "investment_decision_not_issued", '=IF(ABS(E7-F7)<=G7,"OK","CHECK")', "Decision!B6,B26", '=IF(AND(\'Decision\'!B6="Not issued",\'Decision\'!B26="not_issued"),1,0)', 1, 1e-9],
    ["RO-004", "technical_range_preserved_non_decisional", '=IF(ABS(E8-F8)<=G8,"OK","CHECK")', "Technical Setup!B24;Decision!F14:F15", '=IF(AND(\'Technical Setup\'!B24<>"",\'Decision\'!F14=\'Technical Setup\'!B24,\'Decision\'!F15="No actionable overlap"),1,0)', 1, 1e-9],
    ["RO-005", "two_x_hurdle_only_no_verdict", '=IF(ABS(E9-F9)<=G9,"OK","CHECK")', "Valuation Model!B6,B33;Decision!B26", '=IF(AND(ABS(\'Valuation Model\'!B33-2*\'Valuation Model\'!B6)<=0.000000001,\'Decision\'!B26="not_issued"),1,0)', 1, 1e-9],
    ["RO-006", "reported_anchor_reconciliation", '=IF(ABS(E10-F10)<=G10,"OK","CHECK")', "Valuation Model!B7:B9;Financial History!G6,G23:G24", '=MAX(ABS(\'Valuation Model\'!B7-\'Financial History\'!G23),ABS(\'Valuation Model\'!B8-\'Financial History\'!G6),ABS(\'Valuation Model\'!B9-\'Financial History\'!G24))', 0, 1e-9],
  ] : [
    ["check_id", "semantic_key", "status", "formula_or_cell_evidence", "actual", "expected", "tolerance"],
    ["CHK-001", "scenario_probability_sum", '=IF(ABS(E5-F5)<=G5,"OK","CHECK")', "Valuation Model!B17:B21,B25", "='Valuation Model'!B25", 1, 1e-9],
    ["CHK-002", "scenario_returns", '=IF(ABS(E6-F6)<=G6,"OK","CHECK")', "Valuation Model!G17:G18,G20,H17:H18,H20", '=MAX(ABS(\'Valuation Model\'!H17-(\'Valuation Model\'!G17/\'Valuation Model\'!B6-1)),ABS(\'Valuation Model\'!H18-(\'Valuation Model\'!G18/\'Valuation Model\'!B6-1)),ABS(\'Valuation Model\'!H20-(\'Valuation Model\'!G20/\'Valuation Model\'!B6-1)))', 0, 1e-9],
    ["CHK-003", "expected_value_and_return", '=IF(ABS(E7-F7)<=G7,"OK","CHECK")', "Valuation Model!B26,B29", '=MAX(ABS(\'Valuation Model\'!B29-SUMPRODUCT(\'Valuation Model\'!B17:B21,\'Valuation Model\'!G17:G21)),ABS(\'Valuation Model\'!B26-SUMPRODUCT(\'Valuation Model\'!B17:B21,\'Valuation Model\'!H17:H21)))', 0, 1e-9],
    ["CHK-004", "downside_probability_and_conditional_loss", '=IF(ABS(E8-F8)<=G8,"OK","CHECK")', "Valuation Model!B27,B30", '=MAX(ABS(\'Valuation Model\'!B27-SUMIF(\'Valuation Model\'!H17:H21,"<0",\'Valuation Model\'!B17:B21)),ABS(\'Valuation Model\'!B30-IF(\'Valuation Model\'!B27=0,0,-SUMIF(\'Valuation Model\'!H17:H21,"<0",\'Valuation Model\'!I17:I21)/\'Valuation Model\'!B27)))', 0, 1e-9],
    ["CHK-005", "two_x_required_price_and_verdict", '=IF(AND(E9=F9,ABS(\'Valuation Model\'!B33-2*\'Valuation Model\'!B6)<=G9),"OK","CHECK")', "Valuation Model!B33;Decision!B26", "='Decision'!B26", "='Decision'!B26", 1e-9],
    ["CHK-006", "dilution", '=IF(ABS(E10-F10)<=G10,"OK","CHECK")', "Valuation Model!B13:B14,C14", '=ABS(\'Valuation Model\'!C14-(\'Valuation Model\'!B14/\'Valuation Model\'!B13-1))', 0, 1e-9],
  ];
  sheet.getRange("A4:G4").format.fill = "#D9EAF7";
  sheet.getRange("A4:G4").format.font = { bold: true };
  formulaRange(sheet.getRange("C5:C10"));
  formulaRange(sheet.getRange("E5:E10"));
  if (!researchOnly) formulaRange(sheet.getRange("F9"));
  sheet.getRange("E5:G10").setNumberFormat("0.000000000000");
  sheet.getRange("E9:F9").setNumberFormat("General");
  if (v4FormulaProfile || v5FormulaProfile) sheet.getRange("G5:G10").setNumberFormat("0.0E+00");
  setWidths(sheet, [95, 250, 90, 360, 150, 150, 120]);
  sheet.getRange("B:G").format.wrapText = true;
}

function normalizeResearchRows(rows, width) {
  return rows.map((row) => {
    const normalized = Array.isArray(row) ? row.slice(0, width).map(cellValue) : [];
    while (normalized.length < width) normalized.push("");
    return normalized;
  });
}

function normalizeSocialSignalRows(rows) {
  return rows.map((row) => {
    if (!Array.isArray(row)) return row;
    if (row.length >= 15) return row;
    const [
      asOfDate,
      platform,
      source,
      sourceTier,
      signalType,
      claimSummary,
      leaning,
      verificationRequired,
      verificationStatus,
      linkedEvidence,
      notes,
    ] = row;
    return [
      asOfDate,
      platform,
      source,
      "",
      sourceTier,
      signalType,
      "",
      "",
      "",
      leaning,
      claimSummary,
      verificationRequired,
      verificationStatus,
      linkedEvidence,
      notes,
    ];
  });
}

function technicalRowsFromObject(technicalSetup) {
  if (!technicalSetup || typeof technicalSetup !== "object" || Array.isArray(technicalSetup)) {
    throw new Error("technicalSetup must be the canonical technical object.");
  }
  const indicators = technicalSetup.indicators;
  if (!indicators || typeof indicators !== "object" || Array.isArray(indicators)) {
    throw new Error("technicalSetup.indicators must be an object.");
  }
  const sourceIds = canonicalSourceIds(technicalSetup.sourceIds, "technicalSetup.sourceIds");
  const sourceDisplay = sourceIds.join("; ");
  const asOfDate = technicalSetup.asOfDate;
  if (typeof asOfDate !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(asOfDate)) {
    throw new Error("technicalSetup.asOfDate must be YYYY-MM-DD.");
  }
  const numericFields = [
    ["technicalSetup.currentPrice", technicalSetup.currentPrice, (value) => value > 0],
    ["technicalSetup.indicators.sma20", indicators.sma20, (value) => value > 0],
    ["technicalSetup.indicators.sma50", indicators.sma50, (value) => value > 0],
    ["technicalSetup.indicators.sma200", indicators.sma200, (value) => value > 0],
    ["technicalSetup.indicators.rsi14", indicators.rsi14, (value) => value >= 0 && value <= 100],
    ["technicalSetup.indicators.atr14", indicators.atr14, (value) => value >= 0],
    ["technicalSetup.nearestSupport", technicalSetup.nearestSupport, (value) => value >= 0],
    ["technicalSetup.nearestResistance", technicalSetup.nearestResistance, (value) => value >= 0],
  ];
  for (const [pathLabel, value, predicate] of numericFields) {
    if (!finiteNumber(value) || !predicate(value)) throw new Error(`${pathLabel} is invalid.`);
  }
  const buyRange = technicalSetup.buyRange;
  if (!Array.isArray(buyRange) || buyRange.length !== 2 || buyRange.some((value) => !finiteNumber(value) || value < 0) || buyRange[0] > buyRange[1]) {
    throw new Error("technicalSetup.buyRange must be an ascending two-number range.");
  }
  if (!TECHNICAL_POSTURES.has(technicalSetup.posture)) {
    throw new Error("technicalSetup.posture is not a controlled canonical posture.");
  }

  const canonicalByKey = new Map([
    ["as_of_date", [asOfDate, sourceDisplay, "complete", "Canonical frozen-OHLCV as-of date.", "YYYY-MM-DD"]],
    ["price_source", [sourceDisplay, sourceDisplay, "complete", "Canonical technical source IDs in packet order.", "Source IDs"]],
    ["current_price", [technicalSetup.currentPrice, sourceDisplay, "complete", "Canonical OHLCV current price.", "Numeric price"]],
    ["dma_20", [indicators.sma20, sourceDisplay, "complete", "Canonical SMA20 from frozen OHLCV.", "Numeric price"]],
    ["dma_50", [indicators.sma50, sourceDisplay, "complete", "Canonical SMA50 from frozen OHLCV.", "Numeric price"]],
    ["dma_200", [indicators.sma200, sourceDisplay, "complete", "Canonical SMA200 from frozen OHLCV.", "Numeric price"]],
    ["rsi", [indicators.rsi14, sourceDisplay, "complete", "Canonical RSI14 from frozen OHLCV.", "0-100"]],
    ["atr", [indicators.atr14, sourceDisplay, "complete", "Canonical ATR14 from frozen OHLCV.", "Numeric price"]],
    ["nearest_support", [technicalSetup.nearestSupport, sourceDisplay, "complete", "Canonical nearest support from frozen OHLCV.", "Numeric price"]],
    ["nearest_resistance", [technicalSetup.nearestResistance, sourceDisplay, "complete", "Canonical nearest resistance from frozen OHLCV.", "Numeric price"]],
    ["buy_zone", [JSON.stringify(buyRange), sourceDisplay, "complete", "Canonical technical buy range; not valuation or Context derived.", "[low,high]"]],
    ["technical_action", [technicalSetup.posture, sourceDisplay, "complete", "Canonical posture from frozen OHLCV only.", "Controlled posture"]],
  ]);
  return TECHNICAL_FIELDS.map(([key, label]) => [
    label,
    ...(canonicalByKey.get(key) || ["", "", "not_started", "Not supplied by the canonical technical contract.", ""]),
  ]);
}

function cellValue(value) {
  if (Array.isArray(value)) return value.map((item) => cellValue(item)).join("; ");
  if (value && typeof value === "object") return JSON.stringify(value);
  return value;
}

function writeRows(sheet, startRow, startCol, width, rows) {
  if (!rows || rows.length === 0) return;
  sheet.getRangeByIndexes(startRow - 1, startCol - 1, rows.length, width).values = normalizeResearchRows(rows, width);
}

const FIXED_SCENARIO_ROWS = Object.freeze({ bull: 17, base: 18, bear: 20 });
const NO_ACTIONABLE_ENTRY_TEXT = "No actionable overlap";
const ENTRY_BINDING_CONSTRAINTS = new Set([
  "technical",
  "valuation",
  "valuation_and_technical",
  "no_overlap",
]);

function canonicalEntryRange(value, pathLabel, { allowNull = false } = {}) {
  if (value == null && allowNull) return null;
  if (
    !Array.isArray(value)
    || value.length !== 2
    || value.some((bound) => !finiteNumber(bound) || bound <= 0)
    || value[0] > value[1]
  ) {
    throw new Error(`${pathLabel} must be an ascending two-number range${allowNull ? " or null" : ""}.`);
  }
  return value;
}

function canonicalEntryRangeDisplay(value, pathLabel, { allowNull = false } = {}) {
  const range = canonicalEntryRange(value, pathLabel, { allowNull });
  return range == null ? NO_ACTIONABLE_ENTRY_TEXT : JSON.stringify(range);
}

function canonicalEntrySentinels(decision) {
  if (!decision || typeof decision !== "object" || Array.isArray(decision)) {
    throw new Error("decision must be an object.");
  }
  const policy = decision.entryPolicy;
  if (!policy || typeof policy !== "object" || Array.isArray(policy)) {
    throw new Error("decision.entryPolicy must be an object.");
  }
  if (!finiteNumber(decision.valuationEntryCeiling) || decision.valuationEntryCeiling <= 0) {
    throw new Error("decision.valuationEntryCeiling must be positive.");
  }
  const technicalRange = canonicalEntryRange(
    decision.technicalBuyRange,
    "decision.technicalBuyRange",
  );
  const actionableRange = canonicalEntryRange(
    decision.actionableBuyRange,
    "decision.actionableBuyRange",
    { allowNull: true },
  );
  if (!ENTRY_BINDING_CONSTRAINTS.has(policy.bindingConstraint)) {
    throw new Error("decision.entryPolicy.bindingConstraint is invalid.");
  }
  return {
    valuationEntryCeiling: decision.valuationEntryCeiling,
    technicalBuyRange: JSON.stringify(technicalRange),
    actionableBuyRange: actionableRange == null
      ? NO_ACTIONABLE_ENTRY_TEXT
      : JSON.stringify(actionableRange),
    bindingConstraint: policy.bindingConstraint,
  };
}

function scenarioIdentifier(row) {
  const raw = Array.isArray(row)
    ? row[0]
    : row?.id ?? row?.scenarioId ?? row?.scenario_id ?? row?.scenario ?? row?.name;
  const normalized = String(raw || "").trim().toLowerCase();
  if (normalized === "bull") return "bull";
  if (normalized === "base") return "base";
  if (normalized === "bear") return "bear";
  if (normalized.includes("disappoint")) return "legacy_disappointing";
  if (normalized.includes("home run") || normalized.includes("2x tail")) return "legacy_home_run";
  return normalized;
}

function objectScenarioValue(row, camel, snake) {
  if (!row || typeof row !== "object" || Array.isArray(row)) return "";
  return row[camel] ?? row[snake] ?? "";
}

function fixedScenarioInputRow(row, identifier) {
  const label = identifier === "bull" ? "Bull" : identifier === "base" ? "Base" : "Bear";
  if (Array.isArray(row)) {
    const cells = row.slice(0, 5).map(cellValue);
    while (cells.length < 5) cells.push("");
    cells[0] = label;
    return cells;
  }
  return [
    label,
    row?.probability ?? "",
    objectScenarioValue(row, "revenueGrowth", "revenue_growth"),
    objectScenarioValue(row, "operatingMargin", "operating_margin"),
    objectScenarioValue(row, "relativeValuationFactor", "relative_valuation_factor"),
  ].map(cellValue);
}

function v4FixedScenarioInputRow(row, identifier, ltmRevenue) {
  const label = identifier === "bull" ? "Bull" : identifier === "base" ? "Base" : "Bear";
  const scenarioRevenue = objectScenarioValue(row, "revenue", "revenue");
  if (!finiteNumber(scenarioRevenue)) {
    throw new Error(`V4 scenario ${identifier} requires numeric revenue.`);
  }
  if (!finiteNumber(ltmRevenue) || ltmRevenue <= 0) {
    throw new Error("Scenario Policy V4 requires a positive ltmRevenue anchor.");
  }
  const grossMargin = objectScenarioValue(row, "grossMargin", "gross_margin");
  if (!finiteNumber(grossMargin)) {
    throw new Error(`V4 scenario ${identifier} requires numeric grossMargin.`);
  }
  return [
    label,
    row?.probability ?? "",
    scenarioRevenue / ltmRevenue - 1,
    grossMargin,
  ].map(cellValue);
}

function v5FixedScenarioInputRow(row, identifier, ltmRevenue) {
  const label = identifier === "bull" ? "Bull" : identifier === "base" ? "Base" : "Bear";
  const scenarioRevenue = objectScenarioValue(row, "revenue", "revenue");
  if (!finiteNumber(scenarioRevenue)) {
    throw new Error(`V5 scenario ${identifier} requires numeric revenue.`);
  }
  if (!finiteNumber(ltmRevenue) || ltmRevenue <= 0) {
    throw new Error("Scenario Policy V5 requires a positive ltmRevenue anchor.");
  }
  const grossMargin = objectScenarioValue(row, "grossMargin", "gross_margin");
  if (!finiteNumber(grossMargin)) {
    throw new Error(`V5 scenario ${identifier} requires numeric grossMargin.`);
  }
  return [label, row?.probability ?? "", scenarioRevenue / ltmRevenue - 1, grossMargin].map(cellValue);
}

function scenarioAuxiliaryValue(row, arrayIndex, ...keys) {
  if (Array.isArray(row)) return row[arrayIndex] ?? "";
  for (const key of keys) {
    if (row && typeof row === "object" && row[key] != null) return row[key];
  }
  return "";
}

function populateFixedScenarioRows(sheet, valuationModel, data) {
  const rows = Array.isArray(valuationModel?.scenarioRows) && valuationModel.scenarioRows.length
    ? valuationModel.scenarioRows
    : Array.isArray(valuationModel?.scenarios)
      ? valuationModel.scenarios
      : [];
  const scenarioPolicyV4 = isV4ScenarioPolicy(valuationModel?.scenarioPolicy)
    ? valuationModel.scenarioPolicy
    : null;
  const scenarioPolicyV5 = isV5ScenarioPolicy(valuationModel?.scenarioPolicy)
    ? valuationModel.scenarioPolicy
    : null;
  const capitalIntensivePolicy = scenarioPolicyV5 || scenarioPolicyV4;
  const v4LtmRevenue = scenarioPolicyV4?.inputs?.targetInputs?.anchors?.ltmRevenue?.value;
  const v4ShareContract = scenarioPolicyV4
    ? v4ShareCountContract(scenarioPolicyV4)
    : null;
  const v4TargetScenarios = scenarioPolicyV4
    ? new Map(
      scenarioPolicyV4.targetBlock.scenarios.map((scenario) => [scenario.id, scenario]),
    )
    : null;
  const v5LtmRevenue = scenarioPolicyV5?.inputs?.targetInputs?.anchors?.ltmRevenue?.value;
  const v5Contract = scenarioPolicyV5 ? v5PolicyContract(scenarioPolicyV5) : null;

  // Rows 19 and 21 are retained only for legacy readability. They are always
  // zero-probability and blank-input rows so canonical three-scenario math can
  // only be driven by BULL (17), BASE (18), and BEAR (20).
  sheet.getRange("A19:E19").values = [["Disappointing", 0, "", "", ""]];
  if (scenarioPolicyV5) {
    sheet.getRange("J19").values = [["Legacy display row; excluded from canonical math."]];
    sheet.getRange("L19").values = [[""]];
  } else {
    sheet.getRange("J19:L19").values = [["Legacy display row; excluded from canonical math.", "", ""]];
  }
  sheet.getRange("A21:E21").values = [["Home run / 2x tail", 0, "", "", ""]];
  if (scenarioPolicyV5) {
    sheet.getRange("J21").values = [["Legacy display row; excluded from canonical math."]];
    sheet.getRange("L21").values = [[""]];
  } else {
    sheet.getRange("J21:L21").values = [["Legacy display row; excluded from canonical math.", "", ""]];
  }

  if (!rows.length) {
    if (capitalIntensivePolicy) {
      throw new Error(`Scenario Policy ${scenarioPolicyV5 ? "V5" : "V4"} requires all three canonical scenarios.`);
    }
    return;
  }
  for (const [identifier, rowNumber] of Object.entries(FIXED_SCENARIO_ROWS)) {
    const label = identifier === "bull" ? "Bull" : identifier === "base" ? "Base" : "Bear";
    if (capitalIntensivePolicy) {
      sheet.getRange(`A${rowNumber}:D${rowNumber}`).values = [[label, 0, "", ""]];
    } else {
      sheet.getRange(`A${rowNumber}:E${rowNumber}`).values = [[label, 0, "", "", ""]];
    }
    if (scenarioPolicyV5) {
      sheet.getRange(`J${rowNumber}`).values = [[""]];
      sheet.getRange(`L${rowNumber}`).values = [[""]];
    } else {
      sheet.getRange(`J${rowNumber}:L${rowNumber}`).values = [["", "", ""]];
    }
  }

  const seen = new Set();
  for (const row of rows) {
    const identifier = scenarioIdentifier(row);
    if (identifier === "legacy_disappointing" || identifier === "legacy_home_run") continue;
    const rowNumber = FIXED_SCENARIO_ROWS[identifier];
    if (!rowNumber) throw new Error(`Unsupported valuation scenario identifier: ${identifier || "blank"}`);
    if (seen.has(identifier)) throw new Error(`Duplicate valuation scenario identifier: ${identifier}`);
    seen.add(identifier);
    if (scenarioPolicyV5) {
      if (Array.isArray(row) || !row || typeof row !== "object") {
        throw new Error(`Scenario Policy V5 ${identifier} must be a structured scenario object.`);
      }
      const targetScenario = v5Contract.targetScenarios.get(identifier);
      if (!targetScenario) throw new Error(`Scenario Policy V5 target block is missing ${identifier}.`);
      for (const field of [
        "commonValuePoolBeforeConvertibleClaims",
        "baseDilutedShares",
        "incrementalConvertibleShares",
        "postConversionShares",
        "convertibleDilutionFactor",
        "preContingentTargetPrice",
        "incrementalContingentShares",
        "dilutedShares",
        "contingentDilutionFactor",
        "dilutionFactor",
        "targetPrice",
      ]) {
        if (!v4NumbersClose(row[field], targetScenario[field])) {
          throw new Error(`Scenario Policy V5 top scenario ${identifier}.${field} differs from the target block.`);
        }
      }
      if (!Array.isArray(row.capitalClaimSettlements) || row.capitalClaimSettlements.length !== v5Contract.subjectConvertibles.length) {
        throw new Error(`Scenario Policy V5 ${identifier}.capitalClaimSettlements is incomplete.`);
      }
      sheet.getRange(`A${rowNumber}:D${rowNumber}`).values = [
        v5FixedScenarioInputRow(row, identifier, v5LtmRevenue),
      ];
    } else if (scenarioPolicyV4) {
      if (Array.isArray(row) || !row || typeof row !== "object") {
        throw new Error(`Scenario Policy V4 ${identifier} must be a structured scenario object.`);
      }
      for (const forbidden of ["reportedDilutedShares", "preDilutionTargetPrice"]) {
        if (Object.prototype.hasOwnProperty.call(row, forbidden)) {
          throw new Error(`Scenario Policy V4 ${identifier} contains deprecated ${forbidden}.`);
        }
      }
      const targetScenario = v4TargetScenarios.get(identifier);
      if (!targetScenario) {
        throw new Error(`Scenario Policy V4 target block is missing ${identifier}.`);
      }
      const baseDilutedShares = requireV4Number(
        row.baseDilutedShares,
        `Scenario Policy V4 ${identifier}.baseDilutedShares`,
      );
      if (!v4NumbersClose(baseDilutedShares, v4ShareContract.baseDilutedShares)) {
        throw new Error(`Scenario Policy V4 ${identifier} base shares do not reconcile to the ordinary claim ledger.`);
      }
      const applicableEffects = row.applicableContingentDilutionEffects;
      if (!Array.isArray(applicableEffects)) {
        throw new Error(`Scenario Policy V4 ${identifier}.applicableContingentDilutionEffects must be an array.`);
      }
      const incrementalContingentShares = applicableEffects.reduce(
        (sum, effect, index) => sum + requireV4Number(
          effect?.incrementalShares,
          `Scenario Policy V4 ${identifier}.applicableContingentDilutionEffects[${index}].incrementalShares`,
        ),
        0,
      );
      if (!v4NumbersClose(row.incrementalContingentShares, incrementalContingentShares)) {
        throw new Error(`Scenario Policy V4 ${identifier} contingent shares do not reconcile.`);
      }
      const scenarioDilutedShares = baseDilutedShares + incrementalContingentShares;
      if (!v4NumbersClose(row.dilutedShares, scenarioDilutedShares)) {
        throw new Error(`Scenario Policy V4 ${identifier} diluted shares do not apply contingent claims exactly once.`);
      }
      const equityValue = requireV4Number(row.equityValue, `Scenario Policy V4 ${identifier}.equityValue`);
      if (!v4NumbersClose(row.preContingentTargetPrice, equityValue / baseDilutedShares)) {
        throw new Error(`Scenario Policy V4 ${identifier} preContingentTargetPrice is stale.`);
      }
      if (!v4NumbersClose(row.targetPrice, equityValue / scenarioDilutedShares)) {
        throw new Error(`Scenario Policy V4 ${identifier} targetPrice is stale.`);
      }
      for (const field of [
        "baseDilutedShares",
        "incrementalContingentShares",
        "dilutedShares",
        "dilutionFactor",
        "preContingentTargetPrice",
        "targetPrice",
      ]) {
        if (!v4NumbersClose(row[field], targetScenario[field])) {
          throw new Error(`Scenario Policy V4 top scenario ${identifier}.${field} differs from the target block.`);
        }
      }
      sheet.getRange(`A${rowNumber}:D${rowNumber}`).values = [
        v4FixedScenarioInputRow(row, identifier, v4LtmRevenue),
      ];
    } else {
      sheet.getRange(`A${rowNumber}:E${rowNumber}`).values = [fixedScenarioInputRow(row, identifier)];
    }

    const note = scenarioAuxiliaryValue(row, 9, "notes", "note");
    if (note !== "") sheet.getRange(`J${rowNumber}`).values = [[cellValue(note)]];
    const dilutedShares = scenarioAuxiliaryValue(
      row,
      10,
      "dilutedShares",
      "diluted_shares",
      "scenarioDilutedShares",
      "scenario_diluted_shares_mm",
    );
    if (!finiteNumber(dilutedShares) || dilutedShares <= 0) {
      throw new Error(`Scenario ${identifier} requires positive dilutedShares.`);
    }
    if (!scenarioPolicyV5) sheet.getRange(`K${rowNumber}`).values = [[dilutedShares]];
    const explicitBridgeIds = scenarioAuxiliaryValue(row, 11, "contextBridgeIds", "context_bridge_ids");
    const bridgeIds = uniqueIdText(explicitBridgeIds, appliedBridgeIdsForScenario(data, identifier));
    if (bridgeIds) sheet.getRange(`L${rowNumber}`).values = [[bridgeIds]];
  }
  if (scenarioPolicyV4) populateV4ValuationEvidence(sheet, scenarioPolicyV4);
  if (scenarioPolicyV5) populateV5ValuationEvidence(sheet, scenarioPolicyV5, v5Contract);
}

function requireV4Number(value, pathLabel) {
  if (!finiteNumber(value)) throw new Error(`${pathLabel} must be a finite number.`);
  return value;
}

function populateV4ValuationEvidence(sheet, scenarioPolicy) {
  const targetBlock = scenarioPolicy?.targetBlock;
  if (!targetBlock || typeof targetBlock !== "object" || Array.isArray(targetBlock)) {
    throw new Error("Scenario Policy V4 targetBlock must be an object.");
  }
  const funding = targetBlock.fundingBridge;
  if (!funding || typeof funding !== "object" || Array.isArray(funding)) {
    throw new Error("Scenario Policy V4 targetBlock.fundingBridge must be an object.");
  }
  const fundingValues = [
    requireV4Number(funding.cashAndEquivalentsUsdMillions, "V4 funding cashAndEquivalentsUsdMillions"),
    requireV4Number(funding.totalDebtUsdMillions, "V4 funding totalDebtUsdMillions"),
    requireV4Number(funding.leaseLiabilitiesUsdMillions, "V4 funding leaseLiabilitiesUsdMillions"),
    requireV4Number(funding.preferredEquityUsdMillions, "V4 funding preferredEquityUsdMillions"),
    requireV4Number(funding.nonControllingInterestsUsdMillions, "V4 funding nonControllingInterestsUsdMillions"),
  ];
  sheet.getRange("B42:B46").values = fundingValues.map((value) => [value]);
  sheet.getRange("B48:B49").values = [[
    requireV4Number(funding.selectedOperatingCashFlowUsdMillions, "V4 funding selectedOperatingCashFlowUsdMillions"),
  ], [
    requireV4Number(funding.selectedCashCapexUsdMillions, "V4 funding selectedCashCapexUsdMillions"),
  ]];

  const shareContract = v4ShareCountContract(scenarioPolicy);
  const shareCountBasis = shareContract.shareCountBasis;
  const basic = shareCountBasis.basicSharesOutstanding;
  const coverage = shareCountBasis.coverage;
  sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.schemaVersion}`).values = [[shareCountBasis.schemaVersion]];
  sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.shareCountDate}`).values = [[shareCountBasis.shareCountDate]];
  sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.unit}`).values = [[shareCountBasis.unit]];
  sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.ordinaryDilutionDisposition}`).values = [[
    shareCountBasis.ordinaryDilutionDisposition,
  ]];
  sheet.getRange(`B${V4_SHARE_SUMMARY_ROWS.coverage}:E${V4_SHARE_SUMMARY_ROWS.coverage}`).values = [[
    coverage.status,
    coverage.basis,
    joinedIds(coverage.sourceIds),
    joinedIds(coverage.primarySourceIds),
  ]];
  sheet.getRange(
    `B${V4_SHARE_SUMMARY_ROWS.basicSharesOutstanding}:E${V4_SHARE_SUMMARY_ROWS.basicSharesOutstanding}`,
  ).values = [[
    shareContract.basicShares,
    basic.basis,
    joinedIds(basic.sourceIds),
    joinedIds(basic.primarySourceIds),
  ]];
  shareContract.claims.forEach((claim, index) => {
    const row = V4_ORDINARY_CLAIM_FIRST_ROW + index;
    sheet.getRange(`A${row}:F${row}`).values = [[
      claim.claimId,
      claim.claimType,
      claim.incrementalShares,
      claim.basis,
      joinedIds(claim.sourceIds),
      joinedIds(claim.primarySourceIds),
    ]];
  });

  const distribution = targetBlock.peerYieldDistribution;
  if (!distribution || typeof distribution !== "object" || Array.isArray(distribution)) {
    throw new Error("Scenario Policy V4 targetBlock.peerYieldDistribution must be an object.");
  }
  const observations = distribution.observations;
  if (!Array.isArray(observations) || observations.length < 5 || observations.length > 12) {
    throw new Error("Scenario Policy V4 peer observations must contain 5-12 rows.");
  }
  if (distribution.peerCount !== observations.length) {
    throw new Error("Scenario Policy V4 peerCount must equal the visible peer observations.");
  }
  observations.forEach((observation, index) => {
    if (!observation || typeof observation !== "object" || Array.isArray(observation)) {
      throw new Error(`Scenario Policy V4 peer observation ${index} must be an object.`);
    }
    const row = 57 + index;
    sheet.getRange(`A${row}:D${row}`).values = [[
      cellValue(observation.peerId || ""),
      cellValue(observation.ticker || ""),
      requireV4Number(observation.forwardRevenueLocalCurrencyMillions, `V4 peer ${index} forwardRevenueLocalCurrencyMillions`),
      requireV4Number(observation.forwardGrossMargin, `V4 peer ${index} forwardGrossMargin`),
    ]];
    sheet.getRange(`F${row}`).values = [[
      requireV4Number(observation.enterpriseValueLocalCurrencyMillions, `V4 peer ${index} enterpriseValueLocalCurrencyMillions`),
    ]];
    sheet.getRange(`H${row}:J${row}`).values = [[
      cellValue(observation.ultimateParentId || ""),
      requireV4Number(observation.equityValueLocalCurrencyMillions, `V4 peer ${index} equityValueLocalCurrencyMillions`),
      "qualified",
    ]];
  });
}

function populateV5ValuationEvidence(sheet, scenarioPolicy, contract = v5PolicyContract(scenarioPolicy)) {
  const { targetInputs, targetBlock, layout } = contract;
  const funding = targetBlock.fundingBridge;
  const fundingInputKeys = [
    "cashAndEquivalentsUsdMillions",
    "totalDebtUsdMillions",
    "convertibleDebtIncludedInTotalDebtUsdMillions",
    "leaseLiabilitiesUsdMillions",
    "preferredEquityAnchorUsdMillions",
    "nonControllingInterestsUsdMillions",
    "ltmOperatingCashFlowUsdMillions",
    "forwardCumulativeOperatingCashFlowUsdMillions",
    "ltmCashCapexUsdMillions",
    "forwardCumulativeCashCapexUsdMillions",
  ];
  fundingInputKeys.forEach((key) => {
    sheet.getRange(`B${V5_FUNDING_ROWS[key]}`).values = [[
      requireV4Number(funding[key], `V5 funding ${key}`),
    ]];
  });

  const share = contract.share;
  const shareBasis = share.shareCountBasis;
  sheet.getRange(`B${V5_SHARE_SUMMARY_ROWS.schemaVersion}`).values = [[shareBasis.schemaVersion]];
  sheet.getRange(`B${V5_SHARE_SUMMARY_ROWS.shareCountDate}`).values = [[shareBasis.shareCountDate]];
  sheet.getRange(`B${V5_SHARE_SUMMARY_ROWS.unit}`).values = [[shareBasis.unit]];
  sheet.getRange(`B${V5_SHARE_SUMMARY_ROWS.ordinaryDilutionDisposition}`).values = [[shareBasis.ordinaryDilutionDisposition]];
  sheet.getRange(`B${V5_SHARE_SUMMARY_ROWS.coverage}:E${V5_SHARE_SUMMARY_ROWS.coverage}`).values = [[
    share.coverage.status,
    share.coverage.basis,
    joinedIds(share.coverage.sourceIds),
    joinedIds(share.coverage.primarySourceIds),
  ]];
  sheet.getRange(`B${V5_SHARE_SUMMARY_ROWS.basicSharesOutstanding}:E${V5_SHARE_SUMMARY_ROWS.basicSharesOutstanding}`).values = [[
    share.basicShares,
    share.basic.basis,
    joinedIds(share.basic.sourceIds),
    joinedIds(share.basic.primarySourceIds),
  ]];
  share.claims.forEach((claim, index) => {
    const row = V5_ORDINARY_CLAIM_FIRST_ROW + index;
    sheet.getRange(`A${row}:F${row}`).values = [[
      claim.claimId,
      claim.claimType,
      claim.incrementalShares,
      claim.basis,
      joinedIds(claim.sourceIds),
      joinedIds(claim.primarySourceIds),
    ]];
  });

  const capital = contract.capital;
  const capitalSummaryRow = layout.subjectCapitalSummaryFirst;
  sheet.getRange(`B${capitalSummaryRow}`).values = [[capital.schemaVersion]];
  sheet.getRange(`B${capitalSummaryRow + 1}`).values = [[capital.claimDate]];
  sheet.getRange(`B${capitalSummaryRow + 2}`).values = [[capital.currency]];
  sheet.getRange(`B${capitalSummaryRow + 3}:E${capitalSummaryRow + 3}`).values = [[
    capital.coverage.status,
    capital.coverage.basis,
    joinedIds(capital.coverage.sourceIds),
    joinedIds(capital.coverage.primarySourceIds),
  ]];
  contract.subjectClaims.forEach((claim, index) => {
    const row = layout.subjectClaimFirst + index;
    sheet.getRange(`A${row}:F${row}`).values = [[
      claim.claimId,
      claim.claimType,
      claim.includedInAnchor,
      claim.anchorValue,
      claim.seniorClaimValue,
      claim.maximumConversionShares,
    ]];
    sheet.getRange(`H${row}:N${row}`).values = [[
      claim.payoffModel,
      claim.conversionShareBasis,
      claim.offsetDisposition,
      claim.horizonCashDistributions,
      claim.distributionTreatment,
      joinedIds(claim.sourceIds),
      joinedIds(claim.primarySourceIds),
    ]];
  });

  contract.peerRows.forEach(({ input, observation, share: peerShare, capital: peerCapital }, index) => {
    const peerRow = V5_PEER_FIRST_ROW + index;
    sheet.getRange(`A${peerRow}:C${peerRow}`).values = [[
      observation.peerId,
      observation.ticker,
      input.currentPrice.value,
    ]];
    sheet.getRange(`G${peerRow}:H${peerRow}`).values = [[
      input.totalDebt.value,
      input.convertibleDebt.value,
    ]];
    sheet.getRange(`J${peerRow}:K${peerRow}`).values = [[
      input.leaseLiabilities.value,
      input.nonControllingInterests.value,
    ]];
    sheet.getRange(`N${peerRow}`).values = [[input.cashAndEquivalents.value]];
    sheet.getRange(`Q${peerRow}:R${peerRow}`).values = [[
      input.forwardRevenue.value,
      input.forwardGrossMargin.value,
    ]];
    sheet.getRange(`U${peerRow}:V${peerRow}`).values = [[observation.ultimateParentId, "qualified"]];

    const shareRow = layout.peerShareFirst + index;
    sheet.getRange(`A${shareRow}:M${shareRow}`).values = [[
      observation.peerId,
      peerShare.shareCountBasis.schemaVersion,
      peerShare.shareCountBasis.shareCountDate,
      peerShare.shareCountBasis.unit,
      peerShare.shareCountBasis.ordinaryDilutionDisposition,
      peerShare.coverage.status,
      peerShare.coverage.basis,
      joinedIds(peerShare.coverage.sourceIds),
      joinedIds(peerShare.coverage.primarySourceIds),
      peerShare.basicShares,
      peerShare.basic.basis,
      joinedIds(peerShare.basic.sourceIds),
      joinedIds(peerShare.basic.primarySourceIds),
    ]];
    if (!peerCapital || typeof peerCapital !== "object") {
      throw new Error(`Scenario Policy V5 peer ${observation.peerId} capital ledger is unavailable.`);
    }
  });

  contract.peerOrdinaryRows.forEach(({ peerId, claim }, index) => {
    const row = layout.peerOrdinaryFirst + index;
    sheet.getRange(`A${row}:G${row}`).values = [[
      peerId,
      claim.claimId,
      claim.claimType,
      claim.incrementalShares,
      claim.basis,
      joinedIds(claim.sourceIds),
      joinedIds(claim.primarySourceIds),
    ]];
  });
  contract.peerCapitalRows.forEach(({ peerId, claim }, index) => {
    const row = layout.peerCapitalFirst + index;
    sheet.getRange(`A${row}:G${row}`).values = [[
      peerId,
      claim.claimId,
      claim.claimType,
      claim.includedInAnchor,
      claim.anchorValue,
      claim.seniorClaimValue,
      claim.maximumConversionShares,
    ]];
    sheet.getRange(`I${row}:M${row}`).values = [[
      claim.payoffModel,
      claim.conversionShareBasis,
      claim.offsetDisposition,
      claim.horizonCashDistributions,
      claim.distributionTreatment,
    ]];
    sheet.getRange(`Q${row}:R${row}`).values = [[
      joinedIds(claim.sourceIds),
      joinedIds(claim.primarySourceIds),
    ]];
  });

  for (const scenarioId of ["bull", "base", "bear"]) {
    const scenario = contract.targetScenarios.get(scenarioId);
    const summaryRow = layout.solverSummaryRows[scenarioId];
    sheet.getRange(`G${summaryRow}`).values = [[
      requireV4Number(scenario.incrementalContingentShares, `V5 ${scenarioId}.incrementalContingentShares`),
    ]];
  }
}

function claimRowsFromData(data) {
  return contextClaimsFromData(data).map((claim) => {
    if (Array.isArray(claim)) return normalizeResearchRows([claim], 12)[0];
    return [
      claim?.claimId || claim?.id || "",
      claim?.claim || "",
      claim?.class || "",
      claim?.status || claim?.epistemicStatus || claim?.epistemic_status || "",
      claim?.direction || "",
      claim?.horizon || "",
      joinedIds(claim?.sourceIds || claim?.source_ids),
      joinedIds(claim?.primarySourceIds || claim?.primary_source_ids),
      claim?.counterEvidence || claim?.counterevidence || "",
      claim?.falsifier || "",
      claim?.confidence || "",
      claim?.reviewTrigger || claim?.review_trigger || "",
    ].map(cellValue);
  });
}

function bridgeRowsFromData(data) {
  const claims = claimRowsFromData(data);
  const claimsById = new Map(claims.map((claim) => [String(claim[0] || "").trim(), claim]));
  return contextBridgesFromData(data).map((bridge) => {
    const { proposalStatus, underwritingStatus } = bridgeStatuses(bridge);
    const claimId = String(bridgeValue(bridge, "claimId", 1) || bridgeValue(bridge, "claim_id", 1) || "").trim();
    const linkedClaim = claimsById.get(claimId);
    const hasClaimEvidence = Boolean(linkedClaim && String(linkedClaim[6] || "").trim() && String(linkedClaim[7] || "").trim());
    const evidenceGate = underwritingStatus === "applied" ? (hasClaimEvidence ? "PASS" : "CHECK") : underwritingStatus || proposalStatus ? "N/A" : "";
    return [
      bridgeId(bridge),
      claimId,
      bridgeDestination(bridge),
      bridgeTarget(bridge),
      bridgeValue(bridge, "scenario", 4) ?? "",
      bridgeValue(bridge, "baselineValue", 5) ?? bridgeValue(bridge, "baseline_value", 5) ?? "",
      bridgeValue(bridge, "proposedValue", 6) ?? bridgeValue(bridge, "proposed_value", 6) ?? "",
      bridgeValue(bridge, "unit", 7) ?? "",
      proposalStatus,
      underwritingStatus,
      bridgeValue(bridge, "mechanism", 10) ?? "",
      bridgeValue(bridge, "rationale", 11) ?? "",
      bridgeValue(bridge, "confidence", 12) ?? "",
      bridgeValue(bridge, "doubleCountGroup", 13) ?? bridgeValue(bridge, "double_count_group", 13) ?? "",
      bridgeValue(bridge, "lastReviewed", 14) ?? bridgeValue(bridge, "last_reviewed", 14) ?? "",
      bridgeValue(bridge, "counterEvidence", 15) ?? bridgeValue(bridge, "counterevidence", 15) ?? "",
      bridgeValue(bridge, "falsifier", 16) ?? "",
      evidenceGate,
    ].map(cellValue);
  });
}

function uniqueIdText(...values) {
  const ids = values.flatMap((value) => joinedIds(value).split(/[;,]/)).map((item) => item.trim()).filter(Boolean);
  return [...new Set(ids)].join("; ");
}

function decisionBridgeIds(data, field) {
  const explicit = data?.decision?.contextBridgeIds?.[field]
    ?? data?.decision?.context_bridge_ids?.[field]
    ?? "";
  let derived = [];
  if (field === "thesis") derived = appliedBridgeIdsForMemoTarget(data, "thesis");
  if (field === "bullCase") derived = appliedBridgeIdsForScenario(data, "Bull");
  if (field === "baseCase") derived = appliedBridgeIdsForScenario(data, "Base");
  if (field === "bearCase") {
    derived = [
      ...appliedBridgeIdsForMemoTarget(data, "risk"),
      ...appliedBridgeIdsForScenario(data, "Bear"),
      ...appliedBridgeIdsForScenario(data, "Disappointing"),
    ];
  }
  if (field === "confirmationTriggers") derived = appliedBridgeIdsForMemoTarget(data, "catalyst");
  if (field === "invalidationTriggers") derived = appliedBridgeIdsForMemoTarget(data, "invalidation");
  if (field === "primaryWayToBeWrong") derived = appliedBridgeIdsForMemoTarget(data, "way_to_be_wrong");
  return uniqueIdText(explicit, derived);
}

function populateContextBridge(workbook, data, layout) {
  const sheet = workbook.worksheets.getItem("Context Bridge");
  const claims = claimRowsFromData(data);
  const bridges = bridgeRowsFromData(data);
  writeRows(sheet, layout.claimFirstRow, 1, 12, claims);
  writeRows(sheet, layout.bridgeFirstRow, 1, 18, bridges);
}

function technicalSetupWriteback(researchData) {
  const rows = technicalRowsFromObject(researchData?.technicalSetup, researchData || {});
  const byKey = new Map();
  TECHNICAL_FIELDS.forEach(([key], idx) => {
    const row = rows[idx] || [];
    byKey.set(key, {
      value: row[1] ?? "",
      source_id: row[2] ?? "",
      status: row[3] ?? "",
      notes: row[4] ?? "",
    });
  });
  const read = (key) => byKey.get(key)?.value ?? "";
  const statusValues = Array.from(byKey.values()).map((item) => item.status);
  const dataQuality = statusValues.includes("blocked")
    ? "partial"
    : statusValues.includes("partial")
      ? "partial"
      : statusValues.every((status) => status === "complete")
        ? "complete"
        : "partial";
  return {
    as_of_date: read("as_of_date"),
    price_source: read("price_source"),
    current_price: read("current_price"),
    fifty_two_week_high: read("52w_high"),
    fifty_two_week_low: read("52w_low"),
    dma_20: read("dma_20"),
    dma_50: read("dma_50"),
    dma_100: read("dma_100"),
    dma_200: read("dma_200"),
    rsi: read("rsi"),
    relative_strength_vs_benchmark: read("relative_strength_vs_benchmark"),
    volume_vs_adv: read("volume_vs_adv"),
    atr: read("atr"),
    nearest_support: read("nearest_support"),
    nearest_resistance: read("nearest_resistance"),
    gap_level: read("gap_level"),
    breakout_retest_status: read("breakout_retest_status"),
    stop_level: read("stop_level"),
    buy_zone: read("buy_zone"),
    invalidation_level: read("invalidation_level"),
    wave_count_base: read("wave_count_base"),
    alternate_wave_count: read("alternate_wave_count"),
    bounce_type: read("bounce_type"),
    wave_confidence: read("wave_confidence"),
    technical_action: read("technical_action"),
    data_quality: dataQuality,
  };
}

function priorSetupBacktestWriteback(researchData) {
  const backtest = researchData?.priorSetupBacktest;
  if (!backtest || typeof backtest !== "object") return null;
  return {
    required: Boolean(backtest.required),
    applicability_reason: backtest.applicabilityReason || "",
    as_of_date: backtest.asOfDate || "",
    as_of_price: backtest.asOfPrice ?? null,
    landing_date: backtest.landingDate || "",
    landing_price: backtest.landingPrice ?? null,
    benchmark_ticker: backtest.benchmarkTicker || "",
    benchmark_start_price: backtest.benchmarkStartPrice ?? null,
    benchmark_end_price: backtest.benchmarkEndPrice ?? null,
    alternate_benchmark_ticker: backtest.alternateBenchmarkTicker || "",
    alternate_benchmark_start_price: backtest.alternateBenchmarkStartPrice ?? null,
    alternate_benchmark_end_price: backtest.alternateBenchmarkEndPrice ?? null,
    known_facts_at_as_of_date: cellValue(backtest.knownFactsAtAsOfDate || ""),
    reconstructed_recommendation: backtest.reconstructedRecommendation || "",
    reconstructed_sizing: backtest.reconstructedSizing || "",
    reconstructed_2x_gate: backtest.reconstructed2xGate || "",
    reconstructed_2x_required_price: backtest.reconstructed2xRequiredPrice ?? null,
    reconstructed_event_setup: backtest.reconstructedEventSetup || "",
    reconstructed_technical_setup: backtest.reconstructedTechnicalSetup || "",
    actual_return: backtest.actualReturn ?? null,
    benchmark_return: backtest.benchmarkReturn ?? null,
    relative_return: backtest.relativeReturn ?? null,
    alternate_benchmark_return: backtest.alternateBenchmarkReturn ?? null,
    scenario_hit: backtest.scenarioHit || "",
    miss_type: backtest.missType || "",
    scorecard: backtest.scorecard || {},
    learning: backtest.learning || "",
    source_id: backtest.sourceId || "",
    data_quality: normalizeDataQuality(backtest.dataQuality || "partial"),
    notes: backtest.notes || "",
  };
}

function populatePriorSetupBacktest(sheet, backtest) {
  if (!backtest || typeof backtest !== "object") return;
  const status = normalizeDataQuality(backtest.dataQuality || "partial");
  const sourceId = backtest.sourceId || "";
  const scorecard = backtest.scorecard || {};
  const scorecardNotes = [
    `Direction: ${scorecard.thesisDirection || "pending"}`,
    `Magnitude: ${scorecard.magnitude || "pending"}`,
    `Timing: ${scorecard.timing || "pending"}`,
    `Vehicle: ${scorecard.vehicle || "pending"}`,
    `Benchmark: ${scorecard.benchmark || "pending"}`,
  ].join(" | ");

  sheet.getRange("B33:C47").values = [
    [backtest.required ? "Yes" : "No", backtest.applicabilityReason || ""],
    [backtest.asOfDate || "", backtest.landingDate || ""],
    [backtest.asOfPrice ?? "", backtest.landingPrice ?? ""],
    [backtest.benchmarkStartPrice ?? "", backtest.benchmarkEndPrice ?? ""],
    ["=D35", "=D36"],
    [backtest.alternateBenchmarkStartPrice ?? "", backtest.alternateBenchmarkEndPrice ?? ""],
    [cellValue(backtest.knownFactsAtAsOfDate || ""), ""],
    [backtest.reconstructedRecommendation || "", "='Decision'!B6"],
    [backtest.reconstructedSizing || "", ""],
    [backtest.reconstructed2xRequiredPrice ?? "", "=C35"],
    [backtest.reconstructedEventSetup || "", ""],
    [backtest.reconstructedTechnicalSetup || "", ""],
    [backtest.scenarioHit || "", backtest.missType || ""],
    [scorecard.thesisDirection || "pending", scorecard.magnitude || "pending"],
    [backtest.learning || "", ""],
  ];
  sheet.getRange("E33:G47").values = [
    [sourceId, status, backtest.notes || ""],
    [sourceId, status, "Calendar days between as-of and landing dates."],
    [sourceId, status, "Primary ticker regular-session close-to-close return."],
    [sourceId, status, `Benchmark: ${backtest.benchmarkTicker || "not set"}.`],
    [sourceId, status, `Relative to ${backtest.benchmarkTicker || "benchmark"}.`],
    [sourceId, status, `Alternate benchmark: ${backtest.alternateBenchmarkTicker || "not set"}.`],
    [sourceId, status, "Only information available by the as-of date."],
    [sourceId, status, "Historical reconstruction in column B; current call in column C."],
    [sourceId, status, "Sizing is historical process reconstruction, not a current order."],
    [sourceId, status, backtest.reconstructed2xGate || ""],
    [sourceId, status, "Pre-event setup only."],
    [sourceId, status, "Dated price-action facts; subjective wave work is labeled separately."],
    [sourceId, status, "Current post-event no-chase can still be valid."],
    [scorecard.vehicle || "pending", scorecard.benchmark || "pending", `${scorecardNotes}${scorecard.notes ? ` | ${scorecard.notes}` : ""}`],
    [sourceId, status, backtest.notes || ""],
  ];
  if (backtest.asOfDate) sheet.getRange("B34").values = [[new Date(`${backtest.asOfDate}T00:00:00Z`)]];
  if (backtest.landingDate) sheet.getRange("C34").values = [[new Date(`${backtest.landingDate}T00:00:00Z`)]];
  sheet.getRange("D46").values = [[scorecard.timing || "pending"]];
  for (const rangeAddress of ["B39:D39", "B41:D41", "B43:D43", "B44:D44", "B47:D47"]) {
    sheet.getRange(rangeAddress).merge();
  }
  sheet.getRange("A39:G39").format.rowHeightPx = 88;
  sheet.getRange("A41:G41").format.rowHeightPx = 68;
  sheet.getRange("A43:G43").format.rowHeightPx = 78;
  sheet.getRange("A44:G44").format.rowHeightPx = 96;
  sheet.getRange("A47:G47").format.rowHeightPx = 78;
  sheet.getRange("A36").values = [[`Benchmark (${backtest.benchmarkTicker || "not set"}) price / return`]];
  sheet.getRange("A38").values = [[`Alternate benchmark (${backtest.alternateBenchmarkTicker || "optional"})`]];
}

function populateResearchData(workbook, data, layout = workbookLayout(data)) {
  if (!data || typeof data !== "object") return;
  const researchOnly = isResearchOnly(data);

  populateContextBridge(workbook, data, layout.context);

  if (data.marketLandscape) {
    const sheet = workbook.worksheets.getItem("Market Landscape");
    if (data.marketLandscape.fieldRows) {
      writeRows(sheet, 6, 1, 10, data.marketLandscape.fieldRows.slice(0, 4));
    }
    if (data.marketLandscape.historicalWinnerRows) {
      writeRows(sheet, 14, 1, 10, data.marketLandscape.historicalWinnerRows.slice(0, 6));
    }
    if (data.marketLandscape.researchCoverageRows) {
      writeRows(sheet, 24, 1, 10, data.marketLandscape.researchCoverageRows.slice(0, 5));
    }
  }

  if (data.financialHistory) {
    const sheet = workbook.worksheets.getItem("Financial History");
    const financialHistory = canonicalFinancialHistory(data.financialHistory);
    sheet.getRange("B5:G5").values = [financialHistory.headers];
    for (const [metric, row] of Object.entries(FINANCIAL_METRIC_ROWS)) {
      const values = financialHistory.valuesByMetric[metric] || Array(6).fill(null);
      sheet.getRangeByIndexes(row - 1, 1, 1, 6).values = [values];
      const sourceDisplay = Object.hasOwn(financialHistory.sourceIds, metric)
        ? canonicalSourceIds(financialHistory.sourceIds[metric], `financialHistory.sourceIds.${metric}`).join("; ")
        : "";
      const note = financialHistory.notes[metric] || "";
      sheet.getRangeByIndexes(row - 1, 7, 1, 2).values = [[sourceDisplay, note]];
    }
  }

  if (data.executiveSummary?.setupRow) {
    writeRows(workbook.worksheets.getItem("Summary"), 19, 2, 7, [data.executiveSummary.setupRow]);
  }
  if (data.portfolioContext?.rows) {
    writeRows(workbook.worksheets.getItem("Summary"), 53, 1, 8, data.portfolioContext.rows.slice(0, 5));
  }

  if (data.earningsTracker != null && (typeof data.earningsTracker !== "object" || Array.isArray(data.earningsTracker))) {
    throw new Error("earningsTracker must be an object when provided.");
  }
  const earningsRows = canonicalEarningsRows(data.earningsTracker?.rows, "earningsTracker.rows", 8);
  if (earningsRows.length) {
    const sheet = workbook.worksheets.getItem("Earnings Tracker");
    sheet.getRange("A5:L12").values = Array.from({ length: 8 }, () => Array(12).fill(""));
    writeRows(sheet, 5, 1, 12, earningsRows);
  }
  const catalystRows = canonicalEarningsRows(data.earningsTracker?.catalystSetupRows, "earningsTracker.catalystSetupRows", 10);
  if (catalystRows.length) {
    const sheet = workbook.worksheets.getItem("Earnings Tracker");
    sheet.getRange("A17:L26").values = Array.from({ length: 10 }, () => Array(12).fill(""));
    writeRows(sheet, 17, 1, 12, catalystRows);
  }
  if (data.priorSetupBacktest) {
    populatePriorSetupBacktest(workbook.worksheets.getItem("Earnings Tracker"), data.priorSetupBacktest);
  }

  if (data.balanceSheetDebt?.debtScheduleRows) {
    writeRows(workbook.worksheets.getItem("Balance Sheet & Debt"), 6, 1, 10, data.balanceSheetDebt.debtScheduleRows.slice(0, 6));
  }
  if (data.balanceSheetDebt?.historyRows) {
    writeRows(workbook.worksheets.getItem("Balance Sheet & Debt"), 16, 1, 12, data.balanceSheetDebt.historyRows.slice(0, 8));
  }
  if (data.balanceSheetDebt?.liquidityRows) {
    writeRows(workbook.worksheets.getItem("Balance Sheet & Debt"), 33, 1, 4, data.balanceSheetDebt.liquidityRows.slice(0, 2));
  }

  if (data.socialSignals?.rows) {
    writeRows(workbook.worksheets.getItem("Social Signals"), 5, 1, 15, normalizeSocialSignalRows(data.socialSignals.rows).slice(0, 12));
  }

  const technicalSheet = workbook.worksheets.getItem("Technical Setup");
  writeRows(technicalSheet, 6, 1, 6, technicalRowsFromObject(data.technicalSetup).slice(0, 25));
  addTechnicalPriceHistory(technicalSheet, data.technicalSetup);

  if (data.competitivePosition?.powerRows) {
    writeRows(workbook.worksheets.getItem("Competitive Position"), 5, 1, 9, data.competitivePosition.powerRows.slice(0, 6));
  }
  if (data.competitivePosition?.landscapeRows) {
    writeRows(workbook.worksheets.getItem("Competitive Position"), 15, 1, 8, data.competitivePosition.landscapeRows.slice(0, 8));
  }

  if (data.gameTheory?.playerRows) {
    writeRows(workbook.worksheets.getItem("Game Theory"), 5, 1, 9, data.gameTheory.playerRows.slice(0, 5));
  }
  if (data.gameTheory?.gameRows) {
    writeRows(workbook.worksheets.getItem("Game Theory"), 14, 1, 9, data.gameTheory.gameRows.slice(0, 5));
  }

  if (researchOnly) {
    const sheet = workbook.worksheets.getItem("Valuation Model");
    const valuation = researchOnlyValuation(data);
    const decision = researchOnlyDecision(data);
    if (!["valuation_ineligible", "policy_ineligible"].includes(valuation.status)) {
      throw new Error('Research-only valuationModel.status must be "valuation_ineligible".');
    }
    if (decision.investmentDecisionStatus !== "not_issued") {
      throw new Error('Research-only decision.investmentDecisionStatus must be "not_issued".');
    }
    const currentPrice = reportedAnchorValue(valuation.currentPrice) ?? data.technicalSetup?.currentPrice;
    if (finiteNumber(currentPrice)) sheet.getRange("B6").values = [[currentPrice]];
    const anchors = valuation.reportedAnchors && typeof valuation.reportedAnchors === "object"
      ? valuation.reportedAnchors
      : {};
    const dilutedShares = reportedAnchorValue(anchors.dilutedShares);
    const latestRevenue = reportedAnchorValue(anchors.ltmRevenue);
    const latestOperatingIncome = reportedAnchorValue(anchors.ltmOperatingIncome);
    if (dilutedShares != null) sheet.getRange("B7").values = [[dilutedShares]];
    if (latestRevenue != null) sheet.getRange("B8").values = [[latestRevenue]];
    if (latestOperatingIncome != null) sheet.getRange("B9").values = [[latestOperatingIncome]];
    if (valuation.benchmark) sheet.getRange("B10").values = [[valuation.benchmark]];
    if (valuation.horizonMonths != null) sheet.getRange("B11").values = [[valuation.horizonMonths]];
    sheet.getRange("B12").values = [["policy_ineligible"]];
  } else if (data.valuationModel) {
    const sheet = workbook.worksheets.getItem("Valuation Model");
    if (data.valuationModel.currentPrice != null) sheet.getRange("B6").values = [[data.valuationModel.currentPrice]];
    const scenarioPolicy = data.valuationModel.scenarioPolicy;
    const scenarioPolicyV4 = isV4ScenarioPolicy(scenarioPolicy) ? scenarioPolicy : null;
    const scenarioPolicyV5 = isV5ScenarioPolicy(scenarioPolicy) ? scenarioPolicy : null;
    if (scenarioPolicyV4) exactV4ValuationPolicyIdentity(data);
    if (scenarioPolicyV5) exactV5ValuationPolicyIdentity(data);
    const v4ShareContract = scenarioPolicyV4
      ? v4ShareCountContract(scenarioPolicyV4)
      : null;
    const v5Contract = scenarioPolicyV5 ? v5PolicyContract(scenarioPolicyV5) : null;
    const capitalIntensivePolicy = scenarioPolicyV5 || scenarioPolicyV4;
    const policyAnchors = capitalIntensivePolicy
      ? capitalIntensivePolicy?.inputs?.targetInputs?.anchors
      : scenarioPolicy?.inputs?.anchors;
    if (policyAnchors) {
      const dilutedShares = capitalIntensivePolicy ? null : policyAnchors.dilutedShares?.value;
      const latestRevenue = policyAnchors.ltmRevenue?.value;
      const latestOperatingIncome = policyAnchors.ltmOperatingIncome?.value;
      if (dilutedShares != null) sheet.getRange("B7").values = [[dilutedShares]];
      if (latestRevenue != null) sheet.getRange("B8").values = [[latestRevenue]];
      if (latestOperatingIncome != null) sheet.getRange("B9").values = [[latestOperatingIncome]];
      if (scenarioPolicy.horizonMonths != null) sheet.getRange("B11").values = [[scenarioPolicy.horizonMonths]];
      if (scenarioPolicy.methodVersion) sheet.getRange("B12").values = [[scenarioPolicy.methodVersion]];
    }
    if (data.valuationModel.benchmark) sheet.getRange("B10").values = [[data.valuationModel.benchmark]];
    if (data.valuationModel.horizonMonths) sheet.getRange("B11").values = [[data.valuationModel.horizonMonths]];
    if (data.valuationModel.method && !capitalIntensivePolicy) sheet.getRange("B12").values = [[data.valuationModel.method]];
    const dilution = data.decision?.dilution || data.valuationModel?.dilution;
    if (scenarioPolicyV5) {
      if (!dilution || typeof dilution !== "object" || Array.isArray(dilution)) {
        throw new Error("Scenario Policy V5 requires decision.dilution reconciliation.");
      }
      const baseFinalShares = v5Contract.targetScenarios.get("base").dilutedShares;
      const expectedDilutionPct = baseFinalShares / v5Contract.share.basicShares - 1;
      if (
        !v4NumbersClose(dilution.basicShares, v5Contract.share.basicShares)
        || !v4NumbersClose(dilution.dilutedShares, baseFinalShares)
        || !v4NumbersClose(dilution.dilutionPct, expectedDilutionPct)
      ) {
        throw new Error("Scenario Policy V5 decision.dilution differs from base-scenario final shares.");
      }
    } else if (scenarioPolicyV4) {
      if (!dilution || typeof dilution !== "object" || Array.isArray(dilution)) {
        throw new Error("Scenario Policy V4 requires decision.dilution reconciliation.");
      }
      const expectedDilutionPct = v4ShareContract.baseDilutedShares / v4ShareContract.basicShares - 1;
      if (
        !v4NumbersClose(dilution.basicShares, v4ShareContract.basicShares)
        || !v4NumbersClose(dilution.dilutedShares, v4ShareContract.baseDilutedShares)
        || !v4NumbersClose(dilution.dilutionPct, expectedDilutionPct)
      ) {
        throw new Error("Scenario Policy V4 decision.dilution differs from the point-in-time ordinary claim ledger.");
      }
    } else if (dilution && typeof dilution === "object") {
      if (dilution.basicShares != null) sheet.getRange("B13").values = [[dilution.basicShares]];
      if (dilution.dilutedShares != null) sheet.getRange("B14").values = [[dilution.dilutedShares]];
    }
    populateFixedScenarioRows(sheet, data.valuationModel, data);
  }

  if (data.decision) {
    const sheet = workbook.worksheets.getItem("Decision");
    const fields = new Map(researchOnly ? [
      ["nextReview", "B12"],
      ["thesis", "B13"],
      ["primaryDownside", "F6"],
      ["falsifier", "F8"],
    ] : [
      ["recommendation", "B6"],
      ["conviction", "B7"],
      ["vehicle", "B8"],
      ["maxPositionSize", "B10"],
      ["timeHorizon", "B11"],
      ["nextReview", "B12"],
      ["thesis", "B13"],
      ["bullCase", "B14"],
      ["baseCase", "B15"],
      ["bearCase", "B16"],
      ["confirmationTriggers", "B17"],
      ["invalidationTriggers", "B18"],
      ["primaryWayToBeWrong", "B19"],
      ["benchmark", "B23"],
      ["primaryDownside", "F6"],
      ["falsifier", "F8"],
    ]);
    if (!researchOnly && data.decision.recommendationClass != null) {
      sheet.getRange("B6").values = [[cellValue(data.decision.recommendationClass)]];
    }
    if (researchOnly) {
      const technicalRange = canonicalEntryRange(
        data.technicalSetup?.buyRange,
        "technicalSetup.buyRange",
      );
      sheet.getRange("B6").values = [["Not issued"]];
      sheet.getRange("B8").values = [["No investment vehicle issued"]];
      sheet.getRange("B9").values = [[NO_ACTIONABLE_ENTRY_TEXT]];
      sheet.getRange("F13").values = [[""]];
      sheet.getRange("F14").values = [[JSON.stringify(technicalRange)]];
      sheet.getRange("F15").values = [[NO_ACTIONABLE_ENTRY_TEXT]];
      sheet.getRange("F16").values = [["valuation_unavailable"]];
    } else {
      const entrySentinels = canonicalEntrySentinels(data.decision);
      sheet.getRange("B9").values = [[entrySentinels.actionableBuyRange]];
      sheet.getRange("F13").values = [[entrySentinels.valuationEntryCeiling]];
      sheet.getRange("F14").values = [[entrySentinels.technicalBuyRange]];
      sheet.getRange("F15").values = [[entrySentinels.actionableBuyRange]];
      sheet.getRange("F16").values = [[entrySentinels.bindingConstraint]];
    }
    for (const [key, range] of fields.entries()) {
      if (data.decision[key] != null) sheet.getRange(range).values = [[cellValue(data.decision[key])]];
    }
    const rawDataQuality = data.decision.dataQualityStatus || data.decision.dataQuality || data.dataQuality || "";
    if (rawDataQuality) {
      sheet.getRange("B27").values = [[normalizeDataQuality(rawDataQuality)]];
      sheet.getRange("B28").values = [[data.decision.dataQualityNotes || dataQualityNotes(rawDataQuality)]];
    }
  }
  if (data.listedInstrument != null) {
    if (
      typeof data.listedInstrument !== "object"
      || Array.isArray(data.listedInstrument)
      || typeof data.listedInstrument.instrumentId !== "string"
      || !data.listedInstrument.instrumentId.trim()
    ) {
      throw new Error("listedInstrument.instrumentId must be a nonblank string when listedInstrument is present.");
    }
    workbook.worksheets.getItem("Decision").getRange("F11").values = [[data.listedInstrument.instrumentId]];
  }
  if (data.vehicleAudit?.rows) {
    const sheet = workbook.worksheets.getItem("Decision");
    sheet.getRange("A32:H36").values = Array.from({ length: 5 }, () => Array(8).fill(""));
    writeRows(sheet, 32, 1, 8, data.vehicleAudit.rows.slice(0, 5));
  }

  const decisionSheet = workbook.worksheets.getItem("Decision");
  const decisionContextRows = new Map([
    ["thesis", 13],
    ["bullCase", 14],
    ["baseCase", 15],
    ["bearCase", 16],
    ["confirmationTriggers", 17],
    ["invalidationTriggers", 18],
    ["primaryWayToBeWrong", 19],
  ]);
  for (const [field, row] of decisionContextRows.entries()) {
    const ids = decisionBridgeIds(data, field);
    if (ids) decisionSheet.getRange(`D${row}`).values = [[ids]];
  }

  const sourceRows = sourceRowsFromData(data);
  if (sourceRows.length) writeRows(workbook.worksheets.getItem("Sources & Audit"), 5, 1, 9, sourceRows);
}

function createWriteback(args, workbookRelPath, researchData = {}) {
  const linkedFile = args.linkedFile || workbookRelPath;
  const researchOnly = isResearchOnly(researchData);
  const writebackData = researchData.writeback || {};
  const ideaRows = Array.isArray(writebackData.ideas) ? writebackData.ideas : [];
  const analysisRows = Array.isArray(writebackData.analyses) ? writebackData.analyses : [];
  const forecastRows = Array.isArray(writebackData.forecasts) ? writebackData.forecasts : [];
  const scenarioRows = Array.isArray(writebackData.scenarios) ? writebackData.scenarios : [];
  const evidenceRows = Array.isArray(researchData.writeback?.evidence) ? researchData.writeback.evidence : [];
  const socialRows = Array.isArray(researchData.writeback?.socialSignals) ? researchData.writeback.socialSignals : [];
  const optionRows = researchOnly ? [] : (Array.isArray(writebackData.options) ? writebackData.options : []);
  const reviewRows = Array.isArray(writebackData.reviews) ? writebackData.reviews : [];
  const learningRows = Array.isArray(writebackData.learnings) ? writebackData.learnings : [];
  const sourceType = /^https:\/\/docs\.google\.com\/spreadsheets\//.test(linkedFile) ? "google_sheet" : "ticker_workbook";
  const decision = researchData.decision || {};
  const valuationModel = researchOnly ? researchOnlyValuation(researchData) : (researchData.valuationModel || {});
  const scenarioInputRows = researchOnly
    ? []
    : (Array.isArray(valuationModel.scenarioRows) ? valuationModel.scenarioRows : []);
  const recommendation = researchOnly ? null : (decision.recommendation || args.recommendation);
  const dataQualityRaw = decision.dataQualityStatus || decision.dataQuality || args.dataQuality;
  const dataQuality = normalizeDataQuality(dataQualityRaw);
  const dataQualityNote = decision.dataQualityNotes || dataQualityNotes(dataQualityRaw);
  const benchmarkTicker = decision.benchmark || valuationModel.benchmark || args.benchmark;
  const technicalSetup = technicalSetupWriteback(researchData);
  const priorSetupBacktest = priorSetupBacktestWriteback(researchData);
  const finalReviewRows = [...reviewRows];
  if (priorSetupBacktest?.required && !finalReviewRows.some((row) => row?.review_type === "prior_setup_backtest")) {
    finalReviewRows.push({
      review_id: `REV-${args.ticker}-${priorSetupBacktest.landing_date || args.date}-PRIOR-SETUP`,
      forecast_id: args.forecastId,
      analysis_id: args.analysisId,
      review_date: priorSetupBacktest.landing_date || args.date,
      review_type: "prior_setup_backtest",
      actual_primary_return: priorSetupBacktest.actual_return,
      benchmark_return: priorSetupBacktest.benchmark_return,
      scenario_hit: priorSetupBacktest.scenario_hit,
      thesis_direction: priorSetupBacktest.scorecard?.thesisDirection || "pending",
      magnitude: priorSetupBacktest.scorecard?.magnitude || "pending",
      timing: priorSetupBacktest.scorecard?.timing || "pending",
      vehicle: priorSetupBacktest.scorecard?.vehicle || "pending",
      benchmark: priorSetupBacktest.scorecard?.benchmark || "pending",
      lesson: priorSetupBacktest.learning,
      notes: priorSetupBacktest.notes,
    });
  }
  const defaultIdeas = [
    {
      idea_id: args.ideaId,
      created_date: args.date,
      source: "stock_research_workflow",
      case_id: args.analysisId,
      asset_type: "shares",
      tickers: args.ticker,
      theme_or_company: args.company,
      user_question: args.question,
      status: researchOnly ? "research_only" : (args.mode === "quick" ? "screening" : "build_full_workbook"),
      priority: "normal",
      notes: "Generated by stock research workflow intake.",
    },
  ];
  const defaultAnalyses = [
    {
      analysis_id: args.analysisId,
      analysis_date: args.date,
      analysis_type: "shares",
      primary_ticker: args.ticker,
      name: args.company,
      sector: "",
      recommendation,
      conviction: decision.conviction || "",
      thesis: decision.thesis || "",
      catalysts: decision.confirmationTriggers || "",
      risks: decision.invalidationTriggers || "",
      expected_value_pct: null,
      linked_file: linkedFile,
      data_quality: dataQuality,
      data_quality_notes: dataQualityNote,
      notes: researchOnly
        ? "Research-only publication: valuation policy is ineligible and no actionable entry is issued."
        : Object.prototype.hasOwnProperty.call(decision, "actionableBuyRange")
        ? canonicalEntryRangeDisplay(
          decision.actionableBuyRange,
          "decision.actionableBuyRange",
          { allowNull: true },
        )
        : decision.setupBuyRange || "Ticker workbook created; fill workbook before treating thesis as complete.",
    },
  ];
  const defaultForecasts = researchOnly ? [] : [
    {
      forecast_id: args.forecastId,
      analysis_date: args.date,
      asset_type: "shares",
      primary_ticker: args.ticker,
      tickers: args.ticker,
      status: String(recommendation).toLowerCase().includes("watch") ? "watching" : "open",
      recommendation,
      benchmark_ticker: benchmarkTicker,
      entry_price: valuationModel.currentPrice ?? null,
      horizon_date: "",
      next_review: decision.nextReview || "",
      thesis: decision.thesis || "",
      base_case: decision.baseCase || "",
      expected_value: "",
      thesis_triggers: decision.confirmationTriggers || "",
      invalidation_triggers: decision.invalidationTriggers || "",
      primary_way_to_be_wrong: decision.primaryWayToBeWrong || "",
      data_quality: dataQuality,
      data_quality_notes: dataQualityNote,
      technical_setup: technicalSetup,
      linked_file: linkedFile,
    },
  ];
  const defaultScenarios = researchOnly ? [] : scenarioInputRows.length
    ? scenarioInputRows.slice(0, 5).map((row) => {
      const cells = Array.isArray(row) ? row : [];
      const scenarioName = cells[0] || "Scenario";
      const contextBridgeIds = uniqueIdText(cells[11], appliedBridgeIdsForScenario(researchData, scenarioName));
      const scenario = {
        scenario_id: `${args.forecastId}-${String(scenarioName).toUpperCase().replace(/[^A-Z0-9]+/g, "-")}`,
        forecast_id: args.forecastId,
        scenario_name: scenarioName,
        probability: cells[1] ?? null,
        target_price: cells[6] ?? null,
        scenario_return: cells[7] ?? null,
        contribution: cells[8] ?? null,
        notes: cells[9] || "Imported from ticker workbook Valuation Model.",
      };
      if (contextBridgeIds) scenario.context_bridge_ids = contextBridgeIds;
      return scenario;
    })
    : [
      { scenario_id: `${args.forecastId}-BULL`, forecast_id: args.forecastId, scenario_name: "Bull", probability: 0.25, target_price: null, scenario_return: null, contribution: null, notes: "Fill from ticker workbook Valuation Model." },
      { scenario_id: `${args.forecastId}-BASE`, forecast_id: args.forecastId, scenario_name: "Base", probability: 0.4, target_price: null, scenario_return: null, contribution: null, notes: "Fill from ticker workbook Valuation Model." },
      { scenario_id: `${args.forecastId}-DISAPPOINTING`, forecast_id: args.forecastId, scenario_name: "Disappointing", probability: 0.25, target_price: null, scenario_return: null, contribution: null, notes: "Fill from ticker workbook Valuation Model." },
      { scenario_id: `${args.forecastId}-BEAR`, forecast_id: args.forecastId, scenario_name: "Bear", probability: 0.1, target_price: null, scenario_return: null, contribution: null, notes: "Fill from ticker workbook Valuation Model." },
    ];
  const finalForecastRows = (researchOnly ? [] : (forecastRows.length ? forecastRows : defaultForecasts)).map((row) => ({
    ...row,
    technical_setup: row?.technical_setup && Object.keys(row.technical_setup).length
      ? row.technical_setup
      : technicalSetup,
    linked_file: linkedFile,
  }));
  const writeback = {
    version: 1,
    ticker: args.ticker,
    company: args.company,
    generated_at: new Date().toISOString(),
    linked_file: linkedFile,
    ideas: ideaRows.length ? ideaRows : defaultIdeas,
    analyses: researchOnly ? defaultAnalyses : (analysisRows.length ? analysisRows : defaultAnalyses),
    forecasts: finalForecastRows,
    scenarios: researchOnly ? [] : (scenarioRows.length ? scenarioRows : defaultScenarios),
    priorSetupBacktest,
    evidence: [
      {
        evidence_id: `EVID-${args.analysisId}-WORKBOOK`,
        linked_id: args.analysisId,
        linked_type: "ticker_workbook",
        as_of_date: args.date,
        source_type: sourceType,
        source_name: `${args.ticker} ticker workbook`,
        source_url_or_path: linkedFile,
        claim_or_metric: "Detailed research workbook",
        confidence: "reference",
        needs_verification: false,
        notes: "Workbook contains the audit trail and source IDs for detailed metrics.",
      },
      ...evidenceRows,
    ],
    socialSignals: socialRows,
    options: optionRows,
    reviews: finalReviewRows,
    learnings: learningRows,
  };
  const valuationPolicyV4 = exactV4ValuationPolicyIdentity(researchData);
  if (valuationPolicyV4) {
    writeback.valuationFormulaProfile = V4_VALUATION_FORMULA_PROFILE;
    writeback.valuationPolicy = valuationPolicyV4;
  }
  const valuationPolicyV5 = exactV5ValuationPolicyIdentity(researchData);
  if (valuationPolicyV5) {
    writeback.valuationFormulaProfile = V5_VALUATION_FORMULA_PROFILE;
    writeback.valuationPolicy = valuationPolicyV5;
  }
  for (const collectionName of ["ideas", "analyses", "forecasts", "evidence"]) {
    for (const row of writeback[collectionName]) {
      if (row && Object.prototype.hasOwnProperty.call(row, "linked_file")) row.linked_file = linkedFile;
      if (row && Object.prototype.hasOwnProperty.call(row, "source_url_or_path") && row.evidence_id === `EVID-${args.analysisId}-WORKBOOK`) {
        row.source_url_or_path = linkedFile;
      }
    }
  }
  return writeback;
}

async function main() {
  const args = parseArgs(process.argv);
  const stem = `${safeFileStem(args.ticker)}_Investment_Analysis_${args.date}`;
  const tickerDir = path.join(args.outputDir, args.ticker);
  const workbookPath = args.outputPath
    ? path.resolve(root, String(args.outputPath))
    : path.join(tickerDir, `${stem}.xlsx`);
  if (path.extname(workbookPath).toLowerCase() !== ".xlsx") {
    throw new Error("--outputPath must end in .xlsx.");
  }
  const artifactDir = path.dirname(workbookPath);
  const outputStem = path.basename(workbookPath, path.extname(workbookPath));
  const manifestPath = path.join(artifactDir, `${outputStem}.writeback.json`);
  const inspectPath = path.join(artifactDir, `${outputStem}.xlsx.inspect.ndjson`);
  const previewDir = args.previewDir
    ? path.resolve(root, String(args.previewDir))
    : artifactDir;
  await fs.mkdir(artifactDir, { recursive: true });

  let researchData = {};
  if (args.researchDataPath) {
    const researchPath = path.resolve(root, args.researchDataPath);
    researchData = JSON.parse(await fs.readFile(researchPath, "utf8"));
  }
  const layout = workbookLayout(researchData);

  const workbook = Workbook.create();
  initializeSheets(workbook);
  addSummary(workbook, args, researchData);
  addMarketLandscape(workbook);
  addContextBridge(workbook, layout.context);
  addFinancialHistory(workbook);
  addEarningsTracker(workbook);
  addBalanceSheetDebt(workbook);
  addSocialSignals(workbook);
  addTechnicalSetup(workbook);
  addCompetitivePosition(workbook);
  addGameTheory(workbook);
  addValuationModel(workbook, args, researchData);
  addDecision(workbook, args, researchData);
  addSourcesAudit(workbook, layout.sourceCapacity);
  addChecks(workbook, researchData);

  if (args.researchDataPath) {
    populateResearchData(workbook, researchData, layout);
  }
  applyReadableTextDefaults(workbook, {
    sourceEndRow: layout.sourceEndRow,
    contextEndRow: layout.context.contextEndRow,
  });

  const inspect = await workbook.inspect({
    kind: "sheet,formula",
    maxChars: 6000,
    tableMaxRows: 5,
    tableMaxCols: 8,
  });
  console.log(inspect.ndjson);
  const errors = await workbook.inspect({
    kind: "match",
    searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
    options: { useRegex: true, maxResults: 200 },
    summary: "final formula error scan",
  });
  console.log(errors.ndjson);
  await fs.writeFile(inspectPath, `${inspect.ndjson}\n${errors.ndjson}\n`, "utf8");

  if (args.render !== "false") {
    await fs.mkdir(previewDir, { recursive: true });
    const renderSheets = SHEET_ORDER;
    for (const sheetName of renderSheets) {
      const blob = await workbook.render({ sheetName, autoCrop: "all", scale: 1, format: "png" });
      const bytes = new Uint8Array(await blob.arrayBuffer());
      const previewName = args.previewDir
        ? indexedPreviewName(sheetName)
        : `${outputStem}_${sheetName.replace(/[^A-Za-z0-9]/g, "_")}.png`;
      await fs.writeFile(path.join(previewDir, previewName), bytes);
    }
  }

  const output = await SpreadsheetFile.exportXlsx(workbook);
  await output.save(workbookPath);
  const relWorkbookPath = path.relative(root, workbookPath);
  const writeback = createWriteback(args, relWorkbookPath, researchData);
  await fs.writeFile(manifestPath, `${JSON.stringify(writeback, null, 2)}\n`);
  console.log(JSON.stringify({
    workbook: workbookPath,
    writeback_manifest: manifestPath,
    inspection: inspectPath,
    previews: args.render === "false" ? null : previewDir,
  }, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
