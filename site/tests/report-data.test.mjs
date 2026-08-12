import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import {
  buildSnapshot,
  mapBusinessDriversPayload,
  mapExecutiveSummaryPayload,
  mapGtmMarketPayload,
  mapLeadershipExecutionPayload,
  mapAnalysisCoverage,
  mapValuationEligibility,
  validateDriverSheetReadbackBinding,
  validateSheetReadbackBinding,
  validateValuationEligibilityBinding,
} from "../scripts/publish-report.mjs";
import {
  canonicalPolicySha256,
  deriveDecisionBridgeIds,
  reconstructPreprofitV4ScenarioPolicy,
  reconstructPreprofitV5ScenarioPolicy,
  validatePublishedReport,
  validateReportRegistry,
} from "../lib/report-validation.mjs";

function businessDriversFixture() {
  return {
    modelVersion: "business-drivers-v1",
    modelSha256: "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    modelAsOfDate: "2026-07-10",
    decisionAsOfDate: "2026-07-10",
    modelStatus: "Research-grade / assumption-led",
    dataQuality: "partial",
    headline: "A driver model makes the operating thesis testable.",
    summary: "The model connects demand, capacity and product assumptions to a reconciled revenue forecast.",
    evidenceBoundary: "Reported revenue is the control; funnel and rep inputs are assumptions.",
    googleSheetUrl: "https://docs.google.com/spreadsheets/d/driver-model/edit",
    decisionIntegration: {
      status: "supplemental_not_incorporated",
      explanation: "The model informs monitoring but does not overwrite the controlled decision.",
      nextAction: "Reconcile the next model refresh before changing valuation.",
    },
    forecastPeriods: ["FY27E", "FY31E"],
    revenueForecast: {
      unit: "$mm",
      rows: [
        { metricId: "revenue_total", driverId: "D1", label: "Total", values: [100, 200], evidenceClass: "formula", sourceIds: ["S1"] },
        { metricId: "revenue_cloud", driverId: "D1", label: "Cloud", values: [70, 180], evidenceClass: "formula", sourceIds: ["S1"] },
        { metricId: "revenue_self_serve", driverId: "D1", label: "Self serve", values: [20, 60], evidenceClass: "assumption", sourceIds: ["S1"] },
        { metricId: "revenue_scale_assisted", driverId: "D1", label: "Scale", values: [50, 120], evidenceClass: "assumption", sourceIds: ["S1"] },
        { metricId: "revenue_data_center", driverId: "D1", label: "Data Center", values: [20, 10], evidenceClass: "scenario", sourceIds: ["S1"] },
        { metricId: "revenue_marketplace_other", driverId: "D1", label: "Other", values: [10, 10], evidenceClass: "scenario", sourceIds: ["S1"] },
      ],
    },
    solutionVerticals: {
      unit: "$mm",
      rows: [
        { metricId: "solution_one", driverId: "D1", label: "Solution one", values: [40, 100], evidenceClass: "allocation", sourceIds: ["S1"] },
        { metricId: "solution_two", driverId: "D1", label: "Solution two", values: [30, 80], evidenceClass: "allocation", sourceIds: ["S1"] },
      ],
    },
    unitEconomics: {
      period: "FY27E",
      metrics: [{ metricId: "ltv_cac", label: "LTV / CAC", value: 4.5, unit: "x", evidenceClass: "derived", interpretation: "Directional only." }],
      benchmarks: [{ label: "Median", value: 4.1, unit: "x", comparison: "Above broad median.", sourceIds: ["S1"] }],
      allocationSensitivity: [{ allocation: 0.1, ltvCac: 4.5, paybackMonths: 11 }],
    },
    scenarios: [
      { id: "bear", revenueFY27: 80, revenueFY31: 120, cagrFY26ToFY31: 0.02, cacFY27: 2000, ltvCacFY27: 2, productiveRepsFY27: 80, bookingsPerRepFY27: 0.8, interpretation: "Downside stress." },
      { id: "base", revenueFY27: 100, revenueFY31: 200, cagrFY26ToFY31: 0.1, cacFY27: 1000, ltvCacFY27: 4.5, productiveRepsFY27: 100, bookingsPerRepFY27: 1.5, interpretation: "Base case." },
      { id: "bull", revenueFY27: 120, revenueFY31: 300, cagrFY26ToFY31: 0.2, cacFY27: 600, ltvCacFY27: 8, productiveRepsFY27: 120, bookingsPerRepFY27: 2, interpretation: "Upside stress." },
    ],
    drivers: [{ driverId: "D1", category: "self_serve", label: "Demand", mechanism: "Demand becomes revenue.", evidenceClass: "assumption-led", baseAssumption: "Base conversion.", sensitivity: "Conversion changes output.", investmentImplication: "Monitor demand.", sourceIds: ["S1"], contextClaimIds: ["C1"], decisionBridgeIds: ["B1"] }],
    monitoring: [{ itemId: "M1", observable: "Demand", threshold: "Remain positive.", investmentImpact: "Change the thesis if it fails.", driverIds: ["D1"], sourceIds: ["S1"] }],
    checks: [{ check: "Revenue ties", status: "OK", detail: "All rows reconcile." }],
  };
}

function businessDriversV2Fixture() {
  const sourceLinkedDisposition = (moduleId, lens, label, status, rationale) => ({
    moduleId, lens, label, status, rationale, driverIds: [], kpiIds: [], sourceIds: ["S1"],
  });
  return {
    modelVersion: "business-drivers-v2",
    modelSha256: "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
    modelAsOfDate: "2026-07-10",
    decisionAsOfDate: "2026-07-10",
    modelStatus: "Research-grade / source-labeled",
    dataQuality: "partial",
    headline: "Royalty-bearing unit volume and price determine the operating path.",
    summary: "The model connects shipped units and royalty rates to a period-specific revenue forecast.",
    evidenceBoundary: "Shipment history is reported; future unit volume and pricing are explicit assumptions.",
    archetype: { primary: "semiconductor", secondary: ["transactional"], rationale: "Revenue follows licensed units and realized royalty rates, not a software acquisition funnel." },
    googleSheetUrl: "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
    forecastPeriods: ["Q4-2026E", "FY2028E"],
    decisionIntegration: {
      status: "supplemental_not_incorporated",
      explanation: "The model sharpens monitoring but remains outside the controlled valuation.",
      nextAction: "Bind revenue and profitability inputs during the next canonical rerun.",
      informs: ["thesis", "monitoring"],
      doesNotChange: ["valuation", "recommendation", "technical_setup"],
      inputBindings: [],
    },
    modules: [
      { moduleId: "MOD-DEMAND", lens: "demand", label: "End-market demand", status: "modeled", rationale: "Unit demand is the primary volume driver.", driverIds: ["DRV-UNITS"], kpiIds: ["KPI-UNITS"], sourceIds: ["S1"] },
      sourceLinkedDisposition("MOD-CAPACITY", "capacity", "Supply capacity", "insufficient_disclosure", "Public filings do not quantify binding capacity by product."),
      sourceLinkedDisposition("MOD-PRODUCT", "product", "Product mix", "not_applicable", "The disclosed revenue bridge is organized by royalty-bearing unit rather than product adoption."),
      sourceLinkedDisposition("MOD-MARGIN", "deployment_margin", "Cost-to-serve", "insufficient_disclosure", "The filing does not disclose cohort-level cost-to-serve."),
      sourceLinkedDisposition("MOD-UNIT", "unit_economics", "Customer acquisition economics", "not_applicable", "CAC and LTV are not decision-useful for this licensing model."),
    ],
    drivers: [{
      driverId: "DRV-UNITS", moduleId: "MOD-DEMAND", label: "Royalty-bearing units", mechanism: "Units multiplied by the realized royalty rate produce licensing revenue.", evidenceClass: "assumption", baseAssumption: "Unit volume grows with the served end market.", sensitivity: "A 5% unit change moves revenue proportionally.", investmentImplication: "Reported units test the top-line thesis.", sourceIds: ["S1"], contextClaimIds: ["C1"], decisionBridgeIds: ["B1"],
    }],
    kpis: [{
      metricId: "KPI-UNITS", moduleId: "MOD-DEMAND", label: "Royalty-bearing units", period: "FY2028E", value: 120, unit: "mm units", evidenceClass: "assumption", formula: "Prior-period units × (1 + growth)", interpretation: "The main volume assumption.", sourceIds: ["S1"],
    }],
    forecastSeries: [
      { metricId: "revenue_total", label: "Total licensing revenue", unit: "$mm", values: [500, 600], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "primary", decisionRole: "top_line" },
      { metricId: "revenue_royalty", label: "Royalty revenue", unit: "$mm", values: [500, 600], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "component", reconciliationGroupId: "REC-REVENUE" },
    ],
    reconciliations: [{ groupId: "REC-REVENUE", parentMetricId: "revenue_total", componentMetricIds: ["revenue_royalty"], relationship: "sum_to_parent", tolerance: 0.001 }],
    scenarios: [
      { id: "bear", probability: 0.25, outputs: [{ metricId: "revenue_total", period: "FY2028E", value: 480 }], interpretation: "End-market demand contracts." },
      { id: "base", probability: 0.5, outputs: [{ metricId: "revenue_total", period: "FY2028E", value: 600 }], interpretation: "Units grow with the served market." },
      { id: "bull", probability: 0.25, outputs: [{ metricId: "revenue_total", period: "FY2028E", value: 720 }], interpretation: "Units and realized pricing both improve." },
    ],
    sensitivities: [{ sensitivityId: "SENS-UNITS", label: "Unit volume", change: "±5% units", impact: "Revenue moves approximately ±5% before mix effects.", driverIds: ["DRV-UNITS"], sourceIds: ["S1"] }],
    monitoring: [{ itemId: "MON-UNITS", observable: "Reported royalty-bearing units", threshold: "Track against the base unit path each quarter.", investmentImpact: "A two-quarter miss weakens the thesis.", driverIds: ["DRV-UNITS"], sourceIds: ["S1"] }],
    holdout: {
      disposition: "prospective_pending", vintageId: "VINTAGE-2026-07-10", cutoffDate: "2026-07-10", frozenAt: "2026-07-10T18:00:00Z", forecastArtifactSha256: "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", validationClaim: "The frozen model awaits the first post-cutoff actual period.", forecastSourceIds: ["S1"], actualSourceIds: [], rows: [], caveats: ["No actual was available at model freeze."],
    },
    integratedTakeaways: [{ takeawayId: "TAKE-UNITS", headline: "Unit volume is the cleanest operating test.", finding: "The base case depends on visible unit growth.", investmentImplication: "Use reported units as the first review trigger.", evidenceClass: "derived", driverIds: ["DRV-UNITS"], contextClaimIds: ["C1"], decisionBridgeIds: ["B1"], sourceIds: ["S1"] }],
    investmentHandoff: {
      headlineMetrics: [{ metricId: "revenue_total", label: "Base licensing revenue", value: 600, unit: "$mm", period: "FY2028E", interpretation: "Declared operating output; not yet a valuation input." }],
      boundary: { headline: "Revenue bridge remains supplemental.", detail: "The operating model has not been frozen into valuation.", investmentImplication: "Use the unit path for monitoring, not to overwrite the target price.", sourceIds: ["S1"], driverIds: ["DRV-UNITS"], contextClaimIds: ["C1"], decisionBridgeIds: ["B1"] },
    },
    checks: [{ check: "Revenue reconciliation", status: "OK", detail: "Components equal the declared primary output." }],
  };
}

function fullFixture() {
  const data = {
    ticker: "TEST",
    company: "Test Company",
    researchDate: "2026-07-10",
    generatedAt: "2026-07-10T12:00:00Z",
    userQuestion: "Can a durable capability improve the underwriting case?",
    listedInstrument: {
      instrumentId: "NASDAQ:TEST:COMMON",
      ticker: "TEST",
      exchange: "NASDAQ",
      listing: "NASDAQ Global Select Market",
      instrumentType: "common_stock",
      tradingCurrency: "USD",
      underlyingSecurity: "Test Company common stock",
      sourceIds: ["S1"],
      primarySourceIds: ["S1"],
    },
    decision: {
      recommendation: "WATCH",
      conviction: "medium",
      recommendationClass: "watch",
      instrumentId: "NASDAQ:TEST:COMMON",
      evidenceConfidence: "medium",
      valuationDataQuality: "complete",
      technicalPosture: "wait_for_retest",
      twoXVerdict: "not_credible",
      currentPrice: 100,
      expectedReturn: 0.125,
      lossProbability: 0.25,
      twoXRequiredPrice: 200,
      valuationEntryCeiling: 97.82608695652175,
      technicalBuyRange: [90, 100],
      actionableBuyRange: [90, 97.82608695652175],
      buyRange: [90, 97.82608695652175],
      entryPolicy: {
        methodVersion: "valuation-technical-entry-v1",
        valuationMethodVersion: "valuation-entry-v1",
        valuationInputSha256: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        valuationEntryCeiling: 97.82608695652175,
        technicalBuyRange: [90, 100],
        actionableBuyRange: [90, 97.82608695652175],
        bindingConstraint: "valuation",
      },
      scenarios: [
        { scenarioId: "BEAR", probability: 0.25, targetPrice: 80 },
        { scenarioId: "BASE", probability: 0.5, targetPrice: 110 },
        { scenarioId: "BULL", probability: 0.25, targetPrice: 150 },
      ],
      vehicle: "shares",
      primaryDownside: "Over 12–18 months, missed customer milestones could reduce revenue and margins, lowering owner returns.",
      falsifier: "At the next quarterly review, repeat customer wins would upgrade the recommendation to buy; missed milestones would downgrade it to avoid.",
      setupBuyRange: "$90-$95",
      maxPositionSize: "2%",
      timeHorizon: "12-18 months",
      nextReview: "2026-08-10",
      thesis: "A source-backed capability improves execution confidence without changing technical levels.",
      bullCase: "Execution compounds.",
      baseCase: "Execution remains steady.",
      bearCase: "Execution slips.",
      confirmationTriggers: "Repeat customer evidence",
      invalidationTriggers: "Missed milestones",
      primaryWayToBeWrong: "The capability may not transfer.",
      dataQuality: "complete",
    },
    valuationModel: {
      currentPrice: 100,
      currentPriceAsOf: "2026-07-10 regular-session close",
      entryPolicy: {
        methodVersion: "valuation-entry-v1",
        inputSha256: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        requiredExpectedReturn: 0.15,
        maximumLossProbability: 0.35,
        expectedTarget: 112.5,
        baseTarget: 110,
        expectedReturnCeiling: 97.82608695652175,
        baseNonLossCeiling: 110,
        lossProbabilityCeiling: 110,
        valuationEntryCeiling: 97.82608695652175,
        bindingConstraints: ["expected_return"],
        expectedReturnAtCeiling: 0.15,
        lossProbabilityAtCeiling: 0.25,
      },
      scenarioRows: [
        ["Bear", 0.25, 0.05, 0.2, 16, 800, 80, -0.2, -0.05, "Downside case", 10, ""],
        ["Base", 0.5, 0.15, 0.25, 20, 1100, 110, 0.1, 0.05, "Base case", 10, ""],
        ["Bull", 0.25, 0.25, 0.3, 24, 1500, 150, 0.5, 0.125, "Upside case", 10, ""],
      ],
    },
    technicalSetup: {
      as_of_date: "2026-07-10",
      price_source: "Primary exchange close",
      current_price: 100,
      posture: "wait_for_retest",
      buyRange: [90, 100],
      statuses: {},
    },
    priorSetupBacktest: { required: false, dataQuality: "complete", scorecard: {} },
    sources: {
      rows: [["S1", "2026-07-10", "company_filing", "Primary filing", "https://example.com/filing", "FY2026", "Context evidence", "high", ""]],
    },
    contextMemo: {
      metadata: { ticker: "TEST", company: "Test Company", asOfDate: "2026-07-10", generatedAt: "2026-07-10T12:00:00Z", scope: "full", readingMinutes: 20, decisionQuestion: "What compounds?", horizon: "12-18 months" },
      framing: { centralQuestion: "What compounds?", oneSentenceArc: "A capability compounded through repeated choices.", whyNow: "The next cycle tests it.", readerPrerequisites: ["Understand the customer promise."] },
      eras: [{ id: "E1", order: 1, period: "2000-2026", title: "Build", tension: "Constraint", decision: "Choice", consequence: "Result", capabilityBuilt: "Capability", legacyToday: "Legacy", investmentReadThrough: "Read-through", sourceIds: ["S1"], narrativeBlocks: [] }],
      businessMachine: { customerPromise: "Promise", valueChainPosition: "Position", revenueEngine: "Revenue", costEngine: "Costs", reinvestmentLoop: "Loop", bottlenecks: ["Constraint"], stakeholderIncentives: ["Customer value"], sourceIds: ["S1"] },
      powerFormation: [],
      mistakesAndCounterfactuals: [],
      currentChapter: { title: "Now", whatIsNew: "New", whatRhymes: "Rhymes", evidenceWindow: "FY2026", sourceIds: ["S1"], confidence: "medium" },
      unresolvedQuestions: [],
      whatHistoryChanges: ["Capability evidence enters the thesis."],
      whatHistoryDoesNotChange: ["Technical levels remain independent."],
      quality: { status: "source-backed", completeness: "Complete for the decision", limitations: [] },
    },
    contextClaims: [{ claimId: "C1", claim: "The capability exists.", class: "company_capability", status: "observed", direction: "supports", horizon: "12-18 months", sourceIds: ["S1"], primarySourceIds: ["S1"], counterEvidence: "Execution can slip.", falsifier: "Missed milestones.", confidence: "medium", reviewTrigger: "Next filing" }],
    contextBridges: [{ bridgeId: "B1", claimId: "C1", destination: "memo", target: "thesis", scenario: null, baselineValue: "Generic execution claim", proposedValue: "Source-backed capability", unit: "memo language", status: "applied", mechanism: "Historical execution informs current thesis framing.", rationale: "Evidence supports the mechanism without changing a numeric input.", confidence: "medium", lastReviewed: "2026-07-10", counterEvidence: "Execution can slip.", falsifier: "Missed milestones.", doubleCountGroup: "DCG-TEST-CAPABILITY" }],
    businessDrivers: businessDriversFixture(),
  };
  const checks = [{ check: "Formula audit", status: "OK", actual: "OK", expected: "OK", fixHint: "", notes: "" }];
  return buildSnapshot(data, { analyses: [{ analysis_date: "2026-07-10" }], version: "test" }, checks, {
    ticker: "TEST",
    benchmark: "QQQ",
    "research-data": "test.json",
    "sheet-url": "https://docs.google.com/spreadsheets/d/test/edit",
  });
}

const v4Reported = (value, unit, basis = "latest_twelve_months_reported") => ({
  value, basis, unit, sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
  periodStartDate: "2025-07-01", periodEndDate: "2026-06-30",
});
const v4Balance = (value, unit, basis = "latest_reported") => ({
  value, basis, unit, sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"], balanceSheetDate: "2026-06-30",
});
const v4Forward = (value, unit, cumulative = false) => ({
  value, basis: cumulative ? "consensus_median_cumulative" : "consensus_median", unit,
  sourceIds: ["CONSENSUS"], primarySourceIds: [], horizonEndDate: "2027-12-31",
  observedAt: "2026-07-10", consensusSnapshotId: "CONSENSUS-2026-07-10",
});
const v4MarketPrice = (value, unit) => ({
  value, basis: "frozen_market_close", unit, sourceIds: ["MARKET"], primarySourceIds: ["MARKET"], observedAt: "2026-07-10",
});

function preprofitV4Inputs(currentPrice = 20) {
  const selectedPeerIds = ["PEER-1", "PEER-2", "PEER-3", "PEER-4", "PEER-5"];
  const selection = {
    peerSetId: "SYNTHETIC-CAPITAL-PEERS-2026-07-10", archetypeCode: "SYNTHETIC-CAPITAL-INTENSIVE",
    selectionRuleVersion: "capital-intensive-pure-play-peer-selection-v1", frozenAt: "2026-07-01",
    selectedPeerIds, sourceIds: ["PEERSET"],
  };
  const peer = (number, forwardRevenue) => ({
    peerId: `PEER-${number}`, ultimateParentId: `PARENT-${number}`, ticker: `P${number}`, currency: "USD",
    purePlay: true, archetypeCode: selection.archetypeCode, sourceIds: ["PRIMARY"],
    currentPrice: v4MarketPrice(10, "peer_currency_per_listed_security"),
    basicSharesOutstanding: v4Balance(100, "listed_security_equivalent_millions", "latest_reported_basic_shares_outstanding"),
    cashAndEquivalents: v4Balance(200, "peer_currency_millions"), totalDebt: v4Balance(200, "peer_currency_millions"),
    leaseLiabilities: v4Balance(0, "peer_currency_millions"), preferredEquity: v4Balance(0, "peer_currency_millions"),
    nonControllingInterests: v4Balance(0, "peer_currency_millions"), ltmRevenue: v4Reported(500, "peer_currency_millions"),
    ltmCashCapex: v4Reported(125, "peer_currency_millions", "latest_twelve_months_reported_cash_capex"),
    forwardRevenue: v4Forward(forwardRevenue, "peer_currency_millions"), forwardGrossMargin: v4Forward(0.25, "ratio"),
  });
  return {
    schemaVersion: "scenario-policy-input-v4",
    policyId: "preprofit_capital_intensive_peer_forward_gp",
    forecastMode: "preprofit_capital_intensive_peer_forward_gp",
    targetInputs: {
      ticker: "TEST", instrumentId: "NASDAQ:TEST:COMMON",
      issuerIdentity: { ultimateParentId: "TEST-ULTIMATE-PARENT", sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"] },
      asOfDate: "2026-07-10", horizonMonths: 18, valuationCurrency: "USD",
      predecessorPolicyAttempts: [
        { policyId: "issuer_adjusted_reported_trend", methodVersion: "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1", status: "ineligible", reasonCodes: ["incomplete_issuer_adjusted_reconciliation"], sourceIds: ["PRIMARY"] },
        { policyId: "ordinary_reported_trend", methodVersion: "source-anchored-relative-equity-operating-income-18m-v3", status: "ineligible", reasonCodes: ["nonpositive_reported_operating_income"], sourceIds: ["PRIMARY"] },
        { policyId: "ordinary_source_forward", methodVersion: "source-anchored-relative-equity-operating-income-18m-v3", status: "ineligible", reasonCodes: ["nonpositive_reported_operating_income"], sourceIds: ["PRIMARY"] },
      ],
      anchors: {
        ltmRevenue: v4Reported(1000, "usd_millions"), ltmGrossProfit: v4Reported(300, "usd_millions"),
        ltmOperatingIncome: v4Reported(-100, "usd_millions"), ltmOperatingCashFlow: v4Reported(-150, "usd_millions"),
        ltmCashCapex: v4Reported(300, "usd_millions", "latest_twelve_months_reported_cash_capex"),
        cashAndEquivalents: v4Balance(1000, "usd_millions"), totalDebt: v4Balance(200, "usd_millions"),
        convertibleDebt: v4Balance(0, "usd_millions", "latest_reported_convertible_debt"),
        leaseLiabilities: v4Balance(50, "usd_millions"), preferredEquity: v4Balance(0, "usd_millions"),
        nonControllingInterests: v4Balance(0, "usd_millions"),
        forwardRevenue: v4Forward(2500, "usd_millions"), forwardGrossMargin: v4Forward(0.3, "ratio"),
        forwardCumulativeOperatingCashFlow: v4Forward(-300, "usd_millions", true),
        forwardCumulativeCashCapex: v4Forward(900, "usd_millions", true),
      },
      shareCountBasis: {
        schemaVersion: "point-in-time-share-count-v1",
        shareCountDate: "2026-06-30",
        unit: "listed_security_equivalent_millions",
        ordinaryDilutionDisposition: "complete_with_claims",
        basicSharesOutstanding: {
          value: 100,
          basis: "point_in_time_basic_shares_outstanding",
          sourceIds: ["PRIMARY"],
          primarySourceIds: ["PRIMARY"],
        },
        ordinaryDilutiveClaims: [{
          claimId: "ORDINARY-RSU",
          claimType: "restricted_stock_units",
          incrementalShares: 20,
          basis: "gross_point_in_time_listed_security_equivalent_claim",
          sourceIds: ["PRIMARY"],
          primarySourceIds: ["PRIMARY"],
        }],
        coverage: {
          status: "complete",
          basis: "issuer_disclosed_equity_claim_universe",
          sourceIds: ["PRIMARY"],
          primarySourceIds: ["PRIMARY"],
        },
      },
      peerSet: {
        schemaVersion: "predeclared-peer-set-v1", selection, selectionSha256: canonicalPolicySha256(selection),
        observationsFrozenAt: "2026-07-10", observations: [peer(1, 400), peer(2, 480), peer(3, 560), peer(4, 640), peer(5, 720)],
      },
      contingentDilutionEffects: [],
    },
    marketComparison: { currentPrice: v4MarketPrice(currentPrice, "usd_per_listed_security") },
  };
}

function crossRuntimeV4Inputs(currentPrice = 20) {
  const inputs = preprofitV4Inputs(currentPrice);
  const targetInputs = inputs.targetInputs;
  targetInputs.ticker = "SAMPLE";
  targetInputs.instrumentId = "NASDAQ:SAMPLE:COMMON";
  targetInputs.issuerIdentity.ultimateParentId = "SAMPLE-ULTIMATE-PARENT";
  targetInputs.asOfDate = "2026-08-08";
  targetInputs.peerSet.selection.peerSetId = "SYNTHETIC-CAPITAL-PEERS-2026-08-08";
  targetInputs.peerSet.selection.frozenAt = "2026-07-31";
  targetInputs.peerSet.observationsFrozenAt = "2026-08-08";
  targetInputs.peerSet.selectionSha256 = canonicalPolicySha256(targetInputs.peerSet.selection);
  const evidence = [
    ...Object.values(targetInputs.anchors),
    ...targetInputs.peerSet.observations.flatMap((peer) => [peer.currentPrice, peer.forwardRevenue, peer.forwardGrossMargin]),
    inputs.marketComparison.currentPrice,
  ];
  for (const anchor of evidence) {
    if (anchor.horizonEndDate) {
      anchor.horizonEndDate = "2028-02-08";
      anchor.observedAt = "2026-08-01";
      anchor.consensusSnapshotId = "CONSENSUS-SNAPSHOT-2026-08-01";
    }
    if (anchor.basis === "frozen_market_close") anchor.observedAt = "2026-08-07";
  }
  return inputs;
}

const emptyV5CapitalClaimBasis = (currency = "USD") => ({
  schemaVersion: "controlled-capital-claims-v1",
  claimDate: "2026-06-30",
  currency,
  coverage: {
    status: "complete",
    basis: "issuer_disclosed_convertible_and_preferred_claim_universe",
    sourceIds: ["PRIMARY"],
    primarySourceIds: ["PRIMARY"],
  },
  claims: [],
});

const v5PeerShareCountBasis = () => ({
  schemaVersion: "point-in-time-share-count-v1",
  shareCountDate: "2026-06-30",
  unit: "listed_security_equivalent_millions",
  ordinaryDilutionDisposition: "complete_no_claims",
  basicSharesOutstanding: {
    value: 100,
    basis: "point_in_time_basic_shares_outstanding",
    sourceIds: ["PRIMARY"],
    primarySourceIds: ["PRIMARY"],
  },
  ordinaryDilutiveClaims: [],
  coverage: {
    status: "complete",
    basis: "issuer_disclosed_equity_claim_universe",
    sourceIds: ["PRIMARY"],
    primarySourceIds: ["PRIMARY"],
  },
});

function preprofitV5Inputs(currentPrice = 20, { crossRuntime = false } = {}) {
  const inputs = structuredClone(crossRuntime ? crossRuntimeV4Inputs(currentPrice) : preprofitV4Inputs(currentPrice));
  inputs.schemaVersion = "scenario-policy-input-v5";
  inputs.targetInputs.anchors.totalDebt.value = 1000;
  inputs.targetInputs.anchors.convertibleDebt.value = 1000;
  inputs.targetInputs.capitalClaimBasis = emptyV5CapitalClaimBasis();
  inputs.targetInputs.capitalClaimBasis.claims = [{
    claimId: "SYNTHETIC-CONVERTIBLE-A",
    claimType: "convertible_debt",
    includedInAnchor: "totalDebt",
    anchorValue: 1000,
    seniorClaimValue: 1000,
    maximumConversionShares: 20,
    payoffModel: "holder_max_senior_or_conversion",
    conversionShareBasis: "maximum_contractual_listed_security_equivalent_shares",
    offsetDisposition: "none",
    horizonCashDistributions: 0,
    distributionTreatment: "none",
    sourceIds: ["PRIMARY"],
    primarySourceIds: ["PRIMARY"],
  }];
  inputs.targetInputs.peerSet.schemaVersion = "predeclared-peer-set-v2";
  if (crossRuntime) inputs.targetInputs.peerSet.selection.peerSetId = "SYNTHETIC-CAPITAL-PEERS-2026-08-08-V2";
  for (const peer of inputs.targetInputs.peerSet.observations) {
    peer.convertibleDebt = v4Balance(0, "peer_currency_millions", "latest_reported_convertible_debt");
    peer.shareCountBasis = v5PeerShareCountBasis();
    peer.capitalClaimBasis = emptyV5CapitalClaimBasis(peer.currency);
  }
  inputs.targetInputs.peerSet.selectionSha256 = canonicalPolicySha256(inputs.targetInputs.peerSet.selection);
  return inputs;
}

function preprofitPolicyIdentity(policy) {
  return {
    policySetVersion: policy.schemaVersion === "scenario-policy-v5" ? "valuation-policy-set-v3" : "valuation-policy-set-v2", policyId: policy.policyId, schemaVersion: policy.schemaVersion,
    methodVersion: policy.methodVersion, inputSha256: policy.inputSha256, targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256, scenarioPolicySha256: policy.scenarioPolicySha256, status: "selected",
  };
}

function preprofitV4Snapshot(currentPrice = 20) {
  const snapshot = structuredClone(fullFixture());
  const policy = reconstructPreprofitV4ScenarioPolicy(preprofitV4Inputs(currentPrice));
  const rows = policy.scenarios.map((row) => ({
    id: row.id, name: row.id[0].toUpperCase() + row.id.slice(1), probability: row.probability,
    revenueGrowth: row.revenueMultiplier - 1, revenueMultiplier: row.revenueMultiplier, revenue: row.revenue,
    ebitdaMargin: null, multiple: null, grossMarginDelta: row.grossMarginDelta, peerYieldQuantile: row.peerYieldQuantile,
    forwardGrossProfitYield: row.forwardGrossProfitYield, grossMargin: row.grossMargin, grossProfit: row.grossProfit,
    enterpriseValue: row.enterpriseValue, netFundingAdjustment: row.netFundingAdjustment, equityValue: row.equityValue,
    baseDilutedShares: row.baseDilutedShares, applicableContingentDilutionEffectIds: row.applicableContingentDilutionEffectIds,
    applicableContingentDilutionEffects: row.applicableContingentDilutionEffects, incrementalContingentShares: row.incrementalContingentShares,
    dilutedShares: row.dilutedShares, dilutionFactor: row.dilutionFactor, preContingentTargetPrice: row.preContingentTargetPrice,
    targetPrice: row.targetPrice, return: row.return, contribution: row.probability * row.return, notes: "", contextBridgeIds: [],
  }));
  const scenariosById = new Map(rows.map((row) => [row.id, row]));
  const expectedTarget = rows.reduce((sum, row) => sum + row.probability * row.targetPrice, 0);
  const expectedReturn = rows.reduce((sum, row) => sum + row.contribution, 0);
  const probabilityOfLoss = rows.filter((row) => row.return < 0).reduce((sum, row) => sum + row.probability, 0);
  const expectedReturnCeiling = expectedTarget / 1.25;
  const lossProbabilityCeiling = scenariosById.get("base").targetPrice;
  const valuationEntryCeiling = Math.min(expectedReturnCeiling, scenariosById.get("base").targetPrice, lossProbabilityCeiling);
  const twoXRequired = currentPrice * 2;
  const twoXVerdict = scenariosById.get("base").targetPrice >= twoXRequired ? "credible" : scenariosById.get("bull").targetPrice >= twoXRequired ? "bull_case_only" : "not_credible";
  const recommendationClass = expectedReturn >= 0.25 && scenariosById.get("base").targetPrice >= currentPrice && probabilityOfLoss <= 0.35
    ? "buy" : expectedReturn > 0 && scenariosById.get("base").targetPrice >= currentPrice ? "watch" : "avoid";
  const policyInputHash = policy.targetBlockSha256;
  snapshot.schemaVersion = "1.7";
  snapshot.publication = { mode: "full", policyVersion: "deterministic-decision-v1", valuationPolicyStatus: "preprofit_capital_intensive_v1_qualified", strongBuyAuthorized: false };
  snapshot.valuation = {
    scenarios: rows,
    scenarioPolicy: policy,
    entryPolicy: {
      methodVersion: "valuation-entry-v1", inputSha256: policyInputHash, requiredExpectedReturn: 0.25, maximumLossProbability: 0.35,
      expectedTarget, baseTarget: scenariosById.get("base").targetPrice, expectedReturnCeiling,
      baseNonLossCeiling: scenariosById.get("base").targetPrice, lossProbabilityCeiling, valuationEntryCeiling,
      bindingConstraints: ["expected_return"], expectedReturnAtCeiling: 0.25, lossProbabilityAtCeiling: 0.25,
    },
  };
  snapshot.headlineMetrics = {
    ...snapshot.headlineMetrics, valuationPrice: currentPrice, valuationPriceAsOf: "2026-07-10",
    technicalPrice: currentPrice, technicalPriceAsOf: "2026-07-10", baseTarget: scenariosById.get("base").targetPrice,
    bullTarget: scenariosById.get("bull").targetPrice, twoXRequired, expectedReturn, probabilityOfLoss,
    twoXGatePasses: twoXVerdict !== "not_credible",
  };
  snapshot.technical.currentPrice = currentPrice;
  snapshot.technical.asOfDate = "2026-07-10";
  snapshot.decision = {
    ...snapshot.decision, recommendationClass, valuationDataQuality: "complete", twoXVerdict, currentPrice, expectedReturn,
    lossProbability: probabilityOfLoss, twoXRequiredPrice: twoXRequired, valuationEntryCeiling,
    actionableBuyRange: null, buyRange: null,
    entryPolicy: {
      methodVersion: "valuation-technical-entry-v1", valuationMethodVersion: "valuation-entry-v1",
      valuationInputSha256: policyInputHash, valuationEntryCeiling, technicalBuyRange: [90, 100], actionableBuyRange: null,
      bindingConstraint: "no_overlap",
    },
    scenarios: rows.map((row) => ({ scenarioId: row.id.toUpperCase(), probability: row.probability, targetPrice: row.targetPrice })),
    distanceToBuy: { referencePrice: currentPrice, dollarGap: valuationEntryCeiling - currentPrice, percentGap: (valuationEntryCeiling - currentPrice) / currentPrice },
  };
  snapshot.audit = {
    ...snapshot.audit, runId: "TEST-20260710-v4", canonicalResearchSha256: "d".repeat(64),
    sheet: { spreadsheetId: "test", url: "https://docs.google.com/spreadsheets/d/test/edit", verifiedAt: "2026-07-10T12:00:00Z" },
    valuationPolicy: preprofitPolicyIdentity(policy),
  };
  snapshot.sources.push(
    { id: "PRIMARY", date: "2026-07-10", type: "company_primary", name: "Primary issuer and peer evidence", url: "https://example.com/primary", period: "LTM", use: "V4 issuer and peer anchors", confidence: "high", notes: "" },
    { id: "CONSENSUS", date: "2026-07-10", type: "consensus", name: "Frozen consensus snapshot", url: "https://example.com/consensus", period: "18 months", use: "V4 forward anchors", confidence: "medium", notes: "" },
    { id: "MARKET", date: "2026-07-10", type: "market_data", name: "Frozen market close", url: "https://example.com/market", period: "Close", use: "Comparison-only current price", confidence: "high", notes: "" },
    { id: "PEERSET", date: "2026-07-01", type: "peer_selection", name: "Frozen pure-play peer set", url: "https://example.com/peers", period: "Selection freeze", use: "Predeclared V4 peer selection", confidence: "medium", notes: "" },
  );
  return snapshot;
}

function preprofitV5Snapshot(currentPrice = 20) {
  const snapshot = preprofitV4Snapshot(currentPrice);
  const policy = reconstructPreprofitV5ScenarioPolicy(preprofitV5Inputs(currentPrice));
  const rows = policy.scenarios.map((row) => ({
    id: row.id,
    name: row.id[0].toUpperCase() + row.id.slice(1),
    probability: row.probability,
    revenueGrowth: row.revenueMultiplier - 1,
    revenueMultiplier: row.revenueMultiplier,
    revenue: row.revenue,
    ebitdaMargin: null,
    multiple: null,
    grossMarginDelta: row.grossMarginDelta,
    peerYieldQuantile: row.peerYieldQuantile,
    forwardGrossProfitYield: row.forwardGrossProfitYield,
    grossMargin: row.grossMargin,
    grossProfit: row.grossProfit,
    enterpriseValue: row.enterpriseValue,
    commonValuePoolAdjustmentBeforeConvertibleClaims: row.commonValuePoolAdjustmentBeforeConvertibleClaims,
    commonValuePoolBeforeConvertibleClaims: row.commonValuePoolBeforeConvertibleClaims,
    baseDilutedShares: row.baseDilutedShares,
    incrementalConvertibleShares: row.incrementalConvertibleShares,
    postConversionShares: row.postConversionShares,
    convertibleDilutionFactor: row.convertibleDilutionFactor,
    capitalClaimSettlements: row.capitalClaimSettlements,
    preContingentTargetPrice: row.preContingentTargetPrice,
    applicableContingentDilutionEffectIds: row.applicableContingentDilutionEffectIds,
    applicableContingentDilutionEffects: row.applicableContingentDilutionEffects,
    incrementalContingentShares: row.incrementalContingentShares,
    dilutedShares: row.dilutedShares,
    contingentDilutionFactor: row.contingentDilutionFactor,
    dilutionFactor: row.dilutionFactor,
    targetPrice: row.targetPrice,
    return: row.return,
    contribution: row.probability * row.return,
    notes: "",
    contextBridgeIds: [],
  }));
  const scenariosById = new Map(rows.map((row) => [row.id, row]));
  const expectedTarget = rows.reduce((sum, row) => sum + row.probability * row.targetPrice, 0);
  const expectedReturn = rows.reduce((sum, row) => sum + row.contribution, 0);
  const probabilityOfLoss = rows.filter((row) => row.return < 0).reduce((sum, row) => sum + row.probability, 0);
  const expectedReturnCeiling = expectedTarget / 1.25;
  const lossProbabilityCeiling = scenariosById.get("base").targetPrice;
  const valuationEntryCeiling = Math.min(expectedReturnCeiling, scenariosById.get("base").targetPrice, lossProbabilityCeiling);
  const twoXRequired = currentPrice * 2;
  const twoXVerdict = scenariosById.get("base").targetPrice >= twoXRequired ? "credible" : scenariosById.get("bull").targetPrice >= twoXRequired ? "bull_case_only" : "not_credible";
  const recommendationClass = expectedReturn >= 0.25 && scenariosById.get("base").targetPrice >= currentPrice && probabilityOfLoss <= 0.35
    ? "buy" : expectedReturn > 0 && scenariosById.get("base").targetPrice >= currentPrice ? "watch" : "avoid";
  snapshot.schemaVersion = "1.8";
  snapshot.publication.valuationPolicyStatus = "preprofit_capital_intensive_v2_qualified";
  snapshot.valuation = {
    scenarios: rows,
    scenarioPolicy: policy,
    entryPolicy: {
      methodVersion: "valuation-entry-v1", inputSha256: policy.targetBlockSha256, requiredExpectedReturn: 0.25, maximumLossProbability: 0.35,
      expectedTarget, baseTarget: scenariosById.get("base").targetPrice, expectedReturnCeiling,
      baseNonLossCeiling: scenariosById.get("base").targetPrice, lossProbabilityCeiling, valuationEntryCeiling,
      bindingConstraints: ["expected_return"], expectedReturnAtCeiling: 0.25, lossProbabilityAtCeiling: 0.25,
    },
  };
  snapshot.headlineMetrics = {
    ...snapshot.headlineMetrics,
    baseTarget: scenariosById.get("base").targetPrice,
    bullTarget: scenariosById.get("bull").targetPrice,
    expectedReturn,
    probabilityOfLoss,
    twoXRequired,
    twoXGatePasses: twoXVerdict !== "not_credible",
  };
  snapshot.decision = {
    ...snapshot.decision,
    recommendationClass,
    twoXVerdict,
    expectedReturn,
    lossProbability: probabilityOfLoss,
    twoXRequiredPrice: twoXRequired,
    valuationEntryCeiling,
    entryPolicy: { ...snapshot.decision.entryPolicy, valuationInputSha256: policy.targetBlockSha256, valuationEntryCeiling },
    scenarios: rows.map((row) => ({ scenarioId: row.id.toUpperCase(), probability: row.probability, targetPrice: row.targetPrice })),
    distanceToBuy: { referencePrice: currentPrice, dollarGap: valuationEntryCeiling - currentPrice, percentGap: (valuationEntryCeiling - currentPrice) / currentPrice },
  };
  snapshot.audit = { ...snapshot.audit, runId: "TEST-20260710-v5", valuationPolicy: preprofitPolicyIdentity(policy) };
  return snapshot;
}

function genericV2Snapshot() {
  const snapshot = structuredClone(fullFixture());
  snapshot.schemaVersion = "1.4";
  snapshot.businessDrivers = mapBusinessDriversPayload({ businessDrivers: businessDriversV2Fixture(), researchDate: "2026-07-10" });
  snapshot.links.driverModel = "https://docs.google.com/spreadsheets/d/driver-model-v2/edit";
  snapshot.audit = {
    ...snapshot.audit,
    runId: "TEST-20260710-v2",
    canonicalResearchSha256: "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    sheet: {
      spreadsheetId: "test",
      url: "https://docs.google.com/spreadsheets/d/test/edit",
      verifiedAt: "2026-07-10T18:00:00Z",
    },
    driverSheet: {
      spreadsheetId: "driver-model-v2",
      url: "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
      verifiedAt: "2026-07-10T18:00:00Z",
      modelSha256: "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
    },
  };
  return snapshot;
}

function additiveViewPayloads() {
  return {
    gtmMarket: {
      version: "gtm-market-v1",
      asOfDate: "2026-07-10",
      dataQuality: "partial",
      headline: "The route to revenue depends on one economic buyer and one daily user group.",
      summary: "The model separates the customer contract, daily user, budget owner, conversion motion, category evidence, and sampled sentiment.",
      evidenceBoundary: "Segment definitions and observed use are sourced; segment economics remain directional where the company does not disclose cohorts.",
      customerSegments: [{ segmentId: "SEG-CORE", label: "Core accounts", definition: "Organizations buying the licensed product for a recurring operating need.", needs: ["Reliable workflow completion", "Auditable administration"], economicProfile: "Recurring account revenue with expansion tied to active deployment.", buyingMotion: "A user-led evaluation followed by budget-owner approval.", sourceIds: ["S1"], contextClaimIds: ["C1"], businessDriverIds: ["DRV-UNITS"] }],
      userSegments: [{ userSegmentId: "USR-OPERATOR", label: "Operators", jobToBeDone: "Complete a recurring workflow with less manual coordination.", adoptionTrigger: "A live workflow exposes the cost of the current process.", usagePattern: "Frequent use after team deployment.", influence: "champion", segmentIds: ["SEG-CORE"], sourceIds: ["S1"], contextClaimIds: ["C1"], businessDriverIds: ["DRV-UNITS"] }],
      buyerProfiles: [{ buyerId: "BUY-FUNCTION", label: "Functional leader", role: "Owns the operating budget and deployment outcome.", budgetOwnership: "owns", priorities: ["Time to value", "Administrative control"], objections: ["Implementation risk"], purchaseCriteria: ["Measured adoption", "Clear payback"], approvalPath: "Champion validation, security review, then budget approval.", segmentIds: ["SEG-CORE"], sourceIds: ["S1"], contextClaimIds: ["C1"], businessDriverIds: ["DRV-UNITS"] }],
      motions: [{ motionId: "MOT-EVALUATE", label: "Evaluate then expand", entryPoint: "A team starts with a bounded workflow.", conversionPath: "Repeated use creates a champion and a broader deployment case.", salesAssistance: "Sales supports security, procurement, and rollout planning.", pricingPackaging: "Initial team package with account-level expansion.", successMeasure: "Active deployed accounts and expansion remain on the base path.", segmentIds: ["SEG-CORE"], userSegmentIds: ["USR-OPERATOR"], buyerIds: ["BUY-FUNCTION"], businessDriverIds: ["DRV-UNITS"], sourceIds: ["S1"] }],
      marketResearch: {
        categoryDefinition: "Software and services that complete the declared operating workflow.",
        sizingStatus: "not_estimated",
        sizing: [],
        categoryDynamics: [{ dynamicId: "DYN-CONSOLIDATION", observation: "Buyers compare focused products with broader suites.", implication: "The product must earn its place through workflow depth or measured economics.", sourceIds: ["S1"] }],
        sourceIds: ["S1"],
      },
      competitiveAlternatives: [{ alternativeId: "ALT-SUITE", label: "Broader suite", type: "suite", segmentIds: ["SEG-CORE"], whyChosen: "Consolidated procurement and an existing vendor relationship.", companyAdvantage: "Deeper support for the target workflow.", companyWeakness: "A separate approval and administration burden.", monitor: "Win rates when the buyer already owns the suite alternative.", sourceIds: ["S1"] }],
      sentiment: { asOfDate: "2026-07-10", methodology: "Directional review of the declared public sample; duplicates and company-authored posts are separated.", sampleDescription: "One source-backed customer and user evidence sample for contract testing.", limitations: ["The sample is not statistically representative."], observations: [{ signalId: "SENT-WORKFLOW", channel: "Public customer evidence", cohort: "Operators", signal: "Users value workflow depth but still flag rollout friction.", direction: "mixed", weight: "low", sourceIds: ["S1"] }] },
      integratedTakeaways: [{ takeawayId: "GTM-TAKE-CORE", headline: "User pull needs buyer proof to become durable revenue.", finding: "The operating user can start adoption, but expansion still depends on a budget owner seeing deployment value.", investmentImplication: "Track adoption and buyer-approved expansion as separate signals.", segmentIds: ["SEG-CORE"], userSegmentIds: ["USR-OPERATOR"], buyerIds: ["BUY-FUNCTION"], motionIds: ["MOT-EVALUATE"], contextClaimIds: ["C1"], businessDriverIds: ["DRV-UNITS"], decisionBridgeIds: ["B1"], sourceIds: ["S1"] }],
      monitoring: [{ itemId: "GTM-MON-EXPANSION", observable: "User-led evaluations that convert to budget-approved expansion", threshold: "Remain consistent with the declared base path.", investmentImpact: "A sustained gap weakens the operating thesis.", takeawayIds: ["GTM-TAKE-CORE"], sourceIds: ["S1"] }],
      checks: [{ check: "Segmentation links", status: "OK", detail: "Every motion resolves to a customer, user, buyer, driver, and source." }],
    },
    leadershipExecution: {
      version: "leadership-execution-v1",
      asOfDate: "2026-07-10",
      dataQuality: "partial",
      headline: "The team has relevant execution evidence, with the next challenge still observable.",
      summary: "The assessment links a current mandate to reported proof, counterevidence, and the next measurable test.",
      evidenceBoundary: "Reported company outcomes support the record; causality and transfer to the current challenge remain judgment calls.",
      executives: [{ executiveId: "EXEC-CEO", name: "Casey Morgan", role: "Chief Executive Officer", roleStartDate: "2024-01-15", roleDateBasis: "effective", mandate: "Convert product use into durable customer expansion while preserving execution discipline.", sourceIds: ["S1"] }],
      challenges: [{ challengeId: "CHAL-EXPANSION", label: "Convert adoption into durable expansion", whyItMatters: "The base operating path needs user pull to survive buyer approval and deployment.", requiredCapabilities: ["Product judgment", "Cross-functional GTM execution"], contextClaimIds: ["C1"], businessDriverIds: ["DRV-UNITS"], gtmTakeawayIds: ["GTM-TAKE-CORE"], decisionBridgeIds: ["B1"] }],
      proofPoints: [{ proofPointId: "PROOF-DELIVERY", executiveIds: ["EXEC-CEO"], challengeIds: ["CHAL-EXPANSION"], period: "2024-2026", action: "Focused the organization on the declared product and customer milestone.", outcome: "The company reported completion of the milestone used in the current capability claim.", evidenceClass: "reported", counterEvidence: "The record does not yet prove repeatable expansion across customer cohorts.", sourceIds: ["S1"] }],
      assessments: [{ challengeId: "CHAL-EXPANSION", read: "credible_but_unproven", confidence: "medium", reasoning: "The team delivered a relevant milestone, but repeatable buyer-approved expansion remains the live test.", proofPointIds: ["PROOF-DELIVERY"], risk: "A product milestone may not transfer into a repeatable commercial motion.", monitoringId: "LEAD-MON-EXPANSION" }],
      teamDesign: { decisionRights: "The chief executive owns the integrated product and commercial outcome.", successionDepth: "Public evidence supports the named team but does not establish deep succession coverage.", incentiveAlignment: "The disclosed framework links leadership outcomes to company performance.", sourceIds: ["S1"] },
      monitoring: [{ itemId: "LEAD-MON-EXPANSION", observable: "Management delivers the next buyer-approved expansion milestone", threshold: "Evidence appears within the stated review window without a reset to the operating plan.", executionReadThrough: "Delivery raises confidence; another reset weakens the leadership read.", challengeIds: ["CHAL-EXPANSION"], sourceIds: ["S1"] }],
      checks: [{ check: "Challenge proof links", status: "OK", detail: "Every assessment resolves to a challenge, proof point, and monitoring item." }],
    },
    executiveSummary: {
      version: "executive-summary-v1",
      asOfDate: "2026-07-10",
      decisionFieldPaths: ["/decision/recommendationClass", "/decision/technicalPosture", "/decision/twoXVerdict", "/decision/expectedReturn", "/decision/lossProbability", "/decision/valuationEntryCeiling", "/decision/falsifier"],
      contextClaimIds: ["C1"],
      businessTakeawayIds: ["TAKE-UNITS"],
      gtmTakeawayIds: ["GTM-TAKE-CORE"],
      leadershipChallengeIds: ["CHAL-EXPANSION"],
      watchReferences: [{ kind: "business_monitoring", id: "MON-UNITS" }, { kind: "gtm_monitoring", id: "GTM-MON-EXPANSION" }, { kind: "leadership_monitoring", id: "LEAD-MON-EXPANSION" }],
    },
  };
}

function additiveViewsSnapshot() {
  const snapshot = genericV2Snapshot();
  const payloads = additiveViewPayloads();
  snapshot.schemaVersion = "1.5";
  snapshot.gtmMarket = mapGtmMarketPayload(payloads);
  snapshot.leadershipExecution = mapLeadershipExecutionPayload(payloads);
  snapshot.executiveSummary = mapExecutiveSummaryPayload(payloads);
  return snapshot;
}

function researchOnlySnapshot() {
  const snapshot = additiveViewsSnapshot();
  const explanation = "The installed valuation policy does not support the issuer's current financial profile.";
  const unlockCondition = "Reassess after eligible positive operating-income anchors or a separately qualified valuation method becomes available.";
  snapshot.schemaVersion = "1.6";
  snapshot.publication = {
    mode: "research_only",
    policyVersion: "research-only-v1",
    valuationPolicyStatus: "policy_ineligible",
    strongBuyAuthorized: false,
  };
  snapshot.audit = {
    ...snapshot.audit,
    publicationMode: "research_only",
    valuationEligibilitySha256: "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
  };
  snapshot.decision = {
    investmentDecisionStatus: "not_issued",
    recommendationClass: null,
    instrumentId: snapshot.listedInstrument.instrumentId,
    evidenceConfidence: "medium",
    valuationDataQuality: "blocked",
    technicalPosture: snapshot.technical.posture,
    twoXVerdict: null,
    currentPrice: snapshot.headlineMetrics.technicalPrice,
    expectedReturn: null,
    lossProbability: null,
    twoXRequiredPrice: null,
    valuationEntryCeiling: null,
    technicalBuyRange: snapshot.technical.buyRange,
    actionableBuyRange: null,
    buyRange: null,
    entryPolicy: null,
    scenarios: [],
    distanceToBuy: null,
    valuationStatusExplanation: explanation,
    valuationUnlockCondition: unlockCondition,
    vehicle: "No investment decision issued.",
    setupBuyRange: "Technical monitoring range only.",
    maxPositionSize: "Not applicable without an investment decision.",
    timeHorizon: "Review as evidence changes.",
    nextReview: "2026-08-10",
    thesis: "The operating evidence supports continued monitoring without authorizing a valuation decision.",
    bullCase: "Execution evidence improves.",
    baseCase: "The company remains outside the installed valuation policy.",
    bearCase: "Operating conversion and financing economics deteriorate.",
    confirmationTriggers: "Eligible operating evidence becomes available.",
    invalidationTriggers: "The operating thesis fails its stated milestones.",
    primaryWayToBeWrong: "Operating progress may not produce per-share value.",
    primaryDownside: "Capital intensity and financing needs may outpace recognized profitable growth.",
    falsifier: "A sustained failure to convert operating milestones into recognized profitable growth would end the monitoring thesis.",
    dataQuality: "partial",
    contextBridgeIds: structuredClone(snapshot.decision.contextBridgeIds),
  };
  snapshot.headlineMetrics = {
    valuationPrice: null,
    valuationPriceAsOf: "",
    technicalPrice: 100,
    technicalPriceAsOf: "2026-07-10",
    baseTarget: null,
    bullTarget: null,
    twoXRequired: null,
    expectedReturn: null,
    probabilityOfLoss: null,
    twoXGatePasses: null,
  };
  snapshot.valuation = {
    scenarios: [],
    eligibility: {
      status: "policy_ineligible",
      blockerClass: "deterministic_policy_ineligibility",
      externalBlock: false,
      reason: explanation,
      attemptedModes: [
        { mode: "ordinary_reported_trend", result: "ineligible", reason: "method-v3: nonpositive_reported_operating_income" },
        { mode: "ordinary_source_forward", result: "ineligible", reason: "method-v3: nonpositive_reported_operating_income" },
        { mode: "issuer_adjusted_reported_trend", result: "ineligible", reason: "method-v1: incomplete_issuer_adjusted_reconciliation" },
      ],
      unlockCondition,
      sourceIds: ["S1"],
    },
  };
  snapshot.executiveSummary = {
    ...snapshot.executiveSummary,
    version: "executive-summary-v2",
    decisionFieldPaths: [
      "/decision/investmentDecisionStatus",
      "/decision/technicalPosture",
      "/decision/evidenceConfidence",
      "/decision/currentPrice",
      "/decision/valuationStatusExplanation",
      "/decision/valuationUnlockCondition",
      "/decision/falsifier",
    ],
  };
  return snapshot;
}

function upgradeSnapshotToV19(snapshot) {
  snapshot.schemaVersion = "1.9";
  const economicModelSha256 = snapshot.businessDrivers.modelSha256;
  const deliveryBinding = {
    economicModelSha256,
    spreadsheetId: snapshot.audit.driverSheet.spreadsheetId,
    googleSheetUrl: snapshot.links.driverModel,
    verifiedAt: snapshot.audit.driverSheet.verifiedAt,
    readbackSha256: "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
    ...(snapshot.audit.driverSheet.sourceWorkbookSha256 ? { sourceWorkbookSha256: snapshot.audit.driverSheet.sourceWorkbookSha256 } : {}),
  };
  const deliveryBindingSha256 = canonicalPolicySha256(deliveryBinding);
  Object.assign(snapshot.businessDrivers, { economicModelSha256, deliveryBinding, deliveryBindingSha256 });
  Object.assign(snapshot.audit.driverSheet, {
    economicModelSha256,
    deliveryBindingSha256,
    readbackSha256: deliveryBinding.readbackSha256,
  });
  return snapshot;
}

function coverageFor(snapshot) {
  const evidencePresent = {
    financials: snapshot.financials.rows.length > 0,
    earnings_catalysts: snapshot.earnings.rows.length > 0 || snapshot.earnings.catalysts.length > 0,
    balance_sheet: snapshot.balanceSheet.history.length > 0 || snapshot.balanceSheet.debtSchedule.length > 0,
    market_landscape: snapshot.marketLandscape.lanes.length > 0 || snapshot.marketLandscape.historicalWinners.length > 0,
    competition: snapshot.competition.powers.length > 0 || snapshot.competition.landscape.length > 0,
    game_theory: snapshot.gameTheory.players.length > 0 || snapshot.gameTheory.games.length > 0,
    social_customer_evidence: snapshot.social.length > 0 || (snapshot.gtmMarket?.sentiment?.observations?.length || 0) > 0,
    business_drivers: Boolean(snapshot.businessDrivers),
    gtm: Boolean(snapshot.gtmMarket),
    leadership: Boolean(snapshot.leadershipExecution),
  };
  return Object.fromEntries(Object.entries(evidencePresent).map(([family, populated]) => [family, {
    status: populated ? "complete" : "insufficient_disclosure",
    materiality: "material",
    rationale: populated ? `${family} evidence is published.` : `${family} evidence is not available in this packet.`,
    sourceIds: ["S1"],
    knownOmissions: populated ? [] : [`No published ${family} evidence.`],
    readerImplication: populated ? "Use the published evidence trace." : "Treat this as a diligence gap rather than a neutral finding.",
  }]));
}

function sparseV19Snapshot(mode, { includeGtm, includeLeadership, absentStatus }) {
  const snapshot = mode === "research_only" ? researchOnlySnapshot() : additiveViewsSnapshot();
  upgradeSnapshotToV19(snapshot);
  if (!includeGtm) {
    delete snapshot.gtmMarket;
    snapshot.executiveSummary.gtmTakeawayIds = [];
    snapshot.executiveSummary.watchReferences = snapshot.executiveSummary.watchReferences.filter((row) => row.kind !== "gtm_monitoring");
    if (includeLeadership) {
      for (const challenge of snapshot.leadershipExecution.challenges) challenge.gtmTakeawayIds = [];
    }
  }
  if (!includeLeadership) {
    delete snapshot.leadershipExecution;
    snapshot.executiveSummary.leadershipChallengeIds = [];
    snapshot.executiveSummary.watchReferences = snapshot.executiveSummary.watchReferences.filter((row) => row.kind !== "leadership_monitoring");
  }
  snapshot.analysisCoverage = coverageFor(snapshot);
  for (const [family, present] of [["gtm", includeGtm], ["leadership", includeLeadership]]) {
    if (present || absentStatus !== "not_applicable") continue;
    snapshot.analysisCoverage[family] = {
      status: "not_applicable",
      materiality: "not_material",
      rationale: `${family} is not applicable to this research packet.`,
      sourceIds: ["S1"],
      knownOmissions: [],
      readerImplication: `No ${family} conclusion should be inferred.`,
    };
  }
  return snapshot;
}

function populatedCoverageFamily(snapshot) {
  return Object.keys(coverageFor(snapshot)).find((family) => coverageFor(snapshot)[family].status === "complete");
}

function emptyCoverageFamily(snapshot) {
  return Object.keys(coverageFor(snapshot)).find((family) => coverageFor(snapshot)[family].status === "insufficient_disclosure");
}

function clearCoverageSurface(snapshot, family) {
  if (family === "financials") snapshot.financials.rows = [];
  if (family === "earnings_catalysts") {
    snapshot.earnings.rows = [];
    snapshot.earnings.catalysts = [];
  }
  if (family === "balance_sheet") {
    snapshot.balanceSheet.history = [];
    snapshot.balanceSheet.debtSchedule = [];
    snapshot.balanceSheet.liquidity = [];
  }
  if (family === "market_landscape") {
    snapshot.marketLandscape.lanes = [];
    snapshot.marketLandscape.historicalWinners = [];
  }
  if (family === "competition") {
    snapshot.competition.powers = [];
    snapshot.competition.landscape = [];
  }
  if (family === "game_theory") {
    snapshot.gameTheory.players = [];
    snapshot.gameTheory.games = [];
  }
  if (family === "social_customer_evidence") {
    snapshot.social = [];
    if (snapshot.gtmMarket?.sentiment) snapshot.gtmMarket.sentiment.observations = [];
  }
  if (family === "business_drivers") delete snapshot.businessDrivers;
  if (family === "gtm") delete snapshot.gtmMarket;
  if (family === "leadership") delete snapshot.leadershipExecution;
}

test("the public template accepts an intentionally empty report registry", () => {
  assert.doesNotThrow(() => validateReportRegistry({}, {}));
});

test("synthetic full-publication scenario calculations tie out", () => {
  const report = fullFixture();
  const probability = report.valuation.scenarios.reduce((sum, item) => sum + item.probability, 0);
  const expected = report.valuation.scenarios.reduce((sum, item) => sum + item.contribution, 0);
  const loss = report.valuation.scenarios.filter((item) => item.return < 0).reduce((sum, item) => sum + item.probability, 0);
  assert.ok(Math.abs(probability - 1) < 0.0001);
  assert.ok(Math.abs(expected - report.headlineMetrics.expectedReturn) < 0.0001);
  assert.ok(Math.abs(loss - report.headlineMetrics.probabilityOfLoss) < 0.0001);
});

test("research-only publication preserves audited research while withholding valuation fields", () => {
  const snapshot = researchOnlySnapshot();
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }));
  assert.equal(snapshot.publication.valuationPolicyStatus, "policy_ineligible");
  assert.equal(snapshot.decision.investmentDecisionStatus, "not_issued");
  assert.equal(snapshot.decision.recommendationClass, null);
  assert.equal(snapshot.decision.valuationEntryCeiling, null);
  assert.deepEqual(snapshot.valuation.scenarios, []);
  assert.equal(snapshot.executiveSummary.version, "executive-summary-v2");
  assert.match(snapshot.links.googleSheet, /^https:\/\/docs\.google\.com\/spreadsheets\/d\//);
  assert.ok(snapshot.audit.sheet);
  assert.ok(snapshot.audit.driverSheet);
});

test("packet 1.9 research-only publication requires an explicit ten-family coverage ledger", () => {
  const snapshot = researchOnlySnapshot();
  upgradeSnapshotToV19(snapshot);
  snapshot.analysisCoverage = coverageFor(snapshot);
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }));
  assert.deepEqual(Object.keys(snapshot.analysisCoverage).sort(), [
    "balance_sheet", "business_drivers", "competition", "earnings_catalysts", "financials",
    "game_theory", "gtm", "leadership", "market_landscape", "social_customer_evidence",
  ]);
});

test("packet 1.9 research-only publication can disclose no Business Drivers model without inventing a Driver Sheet", () => {
  const snapshot = researchOnlySnapshot();
  upgradeSnapshotToV19(snapshot);
  delete snapshot.businessDrivers;
  delete snapshot.links.driverModel;
  delete snapshot.audit.driverSheet;
  for (const row of snapshot.gtmMarket.customerSegments) row.businessDriverIds = [];
  for (const row of snapshot.gtmMarket.userSegments) row.businessDriverIds = [];
  for (const row of snapshot.gtmMarket.buyerProfiles) row.businessDriverIds = [];
  for (const row of snapshot.gtmMarket.motions) row.businessDriverIds = [];
  for (const row of snapshot.gtmMarket.integratedTakeaways) row.businessDriverIds = [];
  for (const row of snapshot.leadershipExecution.challenges) row.businessDriverIds = [];
  snapshot.executiveSummary.businessTakeawayIds = [];
  snapshot.executiveSummary.watchReferences = snapshot.executiveSummary.watchReferences.filter((row) => row.kind !== "business_monitoring");
  snapshot.analysisCoverage = coverageFor(snapshot);
  snapshot.analysisCoverage.business_drivers = {
    status: "insufficient_disclosure",
    materiality: "material",
    rationale: "The available disclosure was reviewed but did not support a complete executable operating model.",
    sourceIds: ["S1"],
    knownOmissions: ["A source-complete formula-linked operating model is unavailable."],
    readerImplication: "Treat the missing Driver model as a diligence gap, not a neutral assumption.",
  };
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }));
});

test("packet 1.9 accepts the sparse GTM and Leadership matrix for valued and research-only reports", () => {
  const matrix = [
    { includeGtm: false, includeLeadership: false },
    { includeGtm: true, includeLeadership: false },
    { includeGtm: false, includeLeadership: true },
    { includeGtm: true, includeLeadership: true },
  ];
  for (const mode of ["full", "research_only"]) {
    for (const absentStatus of ["insufficient_disclosure", "not_applicable"]) {
      for (const shape of matrix) {
        const snapshot = sparseV19Snapshot(mode, { ...shape, absentStatus });
        assert.doesNotThrow(
          () => validatePublishedReport(snapshot, { mode, expectedTicker: "TEST" }),
          `${mode} ${absentStatus} gtm=${shape.includeGtm} leadership=${shape.includeLeadership}`,
        );
      }
    }
  }
});

test("packet 1.9 requires populated GTM and Leadership statuses and forbids not-applicable surfaces", () => {
  const missingGtm = sparseV19Snapshot("research_only", {
    includeGtm: false,
    includeLeadership: false,
    absentStatus: "insufficient_disclosure",
  });
  missingGtm.analysisCoverage.gtm = {
    ...missingGtm.analysisCoverage.gtm,
    status: "complete",
    knownOmissions: [],
  };
  assert.throws(
    () => validatePublishedReport(missingGtm, { mode: "research_only", expectedTicker: "TEST" }),
    /gtm cannot be complete when its published surface is empty/i,
  );

  const forbiddenLeadership = sparseV19Snapshot("full", {
    includeGtm: true,
    includeLeadership: true,
    absentStatus: "insufficient_disclosure",
  });
  forbiddenLeadership.analysisCoverage.leadership = {
    ...forbiddenLeadership.analysisCoverage.leadership,
    status: "not_applicable",
    materiality: "not_material",
    knownOmissions: [],
  };
  assert.throws(
    () => validatePublishedReport(forbiddenLeadership, { mode: "full", expectedTicker: "TEST" }),
    /leadership cannot be not_applicable when its published surface is populated/i,
  );
});

test("packet 1.9 Executive Summary references exactly the surfaces that exist", () => {
  const sparse = sparseV19Snapshot("research_only", {
    includeGtm: false,
    includeLeadership: false,
    absentStatus: "insufficient_disclosure",
  });
  sparse.executiveSummary.gtmTakeawayIds = ["GTM-TAKE-CORE"];
  assert.throws(
    () => validatePublishedReport(sparse, { mode: "research_only", expectedTicker: "TEST" }),
    /gtmTakeawayIds references unknown ID/i,
  );

  const populated = sparseV19Snapshot("full", {
    includeGtm: true,
    includeLeadership: true,
    absentStatus: "insufficient_disclosure",
  });
  populated.executiveSummary.leadershipChallengeIds = [];
  assert.throws(
    () => validatePublishedReport(populated, { mode: "full", expectedTicker: "TEST" }),
    /leadershipChallengeIds must not be empty/i,
  );
});

test("packet 1.9 allows an empty watch list only when no monitor surface exists", () => {
  const sparse = sparseV19Snapshot("research_only", {
    includeGtm: false,
    includeLeadership: false,
    absentStatus: "insufficient_disclosure",
  });
  delete sparse.businessDrivers;
  delete sparse.links.driverModel;
  delete sparse.audit.driverSheet;
  sparse.executiveSummary.businessTakeawayIds = [];
  sparse.executiveSummary.watchReferences = [];
  sparse.analysisCoverage = coverageFor(sparse);
  assert.doesNotThrow(() => validatePublishedReport(sparse, { mode: "research_only", expectedTicker: "TEST" }));

  const monitored = sparseV19Snapshot("full", {
    includeGtm: false,
    includeLeadership: false,
    absentStatus: "insufficient_disclosure",
  });
  monitored.executiveSummary.watchReferences = [];
  assert.throws(
    () => validatePublishedReport(monitored, { mode: "full", expectedTicker: "TEST" }),
    /watchReferences must not be empty/i,
  );
});

test("packet 1.8 preserves the legacy all-or-none additive-view rejection", () => {
  const snapshot = additiveViewsSnapshot();
  snapshot.schemaVersion = "1.8";
  delete snapshot.leadershipExecution;
  assert.throws(
    () => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }),
    /must publish together/i,
  );
});

test("packet 1.9 publisher maps an explicitly sparse view set and rejects coverage/presence drift", () => {
  const payloads = additiveViewPayloads();
  const sourceSnapshot = researchOnlySnapshot();
  const coverage = coverageFor(sourceSnapshot);
  for (const family of ["gtm", "leadership"]) {
    coverage[family] = {
      ...coverage[family],
      status: "insufficient_disclosure",
      knownOmissions: [`No validated ${family} surface.`],
    };
  }
  const sparseSummary = {
    ...payloads.executiveSummary,
    gtmTakeawayIds: [],
    leadershipChallengeIds: [],
    watchReferences: [],
  };
  const args = {
    ticker: "TEST",
    mode: "full",
    "research-data": "test.json",
    "sheet-url": "https://docs.google.com/spreadsheets/d/test/edit",
  };
  assert.doesNotThrow(() => buildSnapshot(
    { ticker: "TEST", packetVersion: "1.9", analysisCoverage: coverage, executiveSummary: sparseSummary },
    { analyses: [{ analysis_date: "2026-07-10" }], version: "test" },
    [],
    args,
  ));

  const requiresGtm = structuredClone(coverage);
  requiresGtm.gtm = { ...requiresGtm.gtm, status: "complete", knownOmissions: [] };
  assert.throws(
    () => buildSnapshot(
      { ticker: "TEST", packetVersion: "1.9", analysisCoverage: requiresGtm, executiveSummary: sparseSummary },
      { analyses: [{ analysis_date: "2026-07-10" }], version: "test" },
      [],
      args,
    ),
    /requires gtmMarket/i,
  );
});

test("publisher preserves the exact packet 1.9 coverage snapshot shape and rejects drift", () => {
  const snapshot = researchOnlySnapshot();
  const canonicalCoverage = coverageFor(snapshot);
  const publishedCoverage = mapAnalysisCoverage(canonicalCoverage);
  assert.deepEqual(publishedCoverage, canonicalCoverage);
  for (const item of Object.values(publishedCoverage)) {
    assert.deepEqual(Object.keys(item), [
      "status", "materiality", "rationale", "sourceIds", "knownOmissions", "readerImplication",
    ]);
  }

  assert.throws(
    () => mapAnalysisCoverage({ ...canonicalCoverage, invented_family: canonicalCoverage.financials }),
    /requires exact families/i,
  );
  const drifted = structuredClone(canonicalCoverage);
  drifted.financials.confidence = "high";
  assert.throws(() => mapAnalysisCoverage(drifted), /requires exact fields/i);
});

test("packet 1.9 cannot infer coverage from populated surfaces", () => {
  const snapshot = researchOnlySnapshot();
  upgradeSnapshotToV19(snapshot);
  assert.throws(
    () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
    /requires analysisCoverage/i,
  );
});

test("coverage gaps must name their omissions and complete coverage must have evidence", () => {
  const snapshot = researchOnlySnapshot();
  upgradeSnapshotToV19(snapshot);
  snapshot.analysisCoverage = coverageFor(snapshot);
  const gapFamily = Object.keys(snapshot.analysisCoverage).find((family) => snapshot.analysisCoverage[family].status !== "complete");
  assert.ok(gapFamily);
  snapshot.analysisCoverage[gapFamily].knownOmissions = [];
  assert.throws(
    () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
    /must name its known omissions/i,
  );
});

test("complete coverage requires material evidence, sources, a populated surface, and no omissions", () => {
  const base = researchOnlySnapshot();
  upgradeSnapshotToV19(base);
  base.analysisCoverage = coverageFor(base);
  const family = populatedCoverageFamily(base);
  assert.ok(family);

  for (const [label, mutate, expected] of [
    ["not-material disposition", (snapshot) => { snapshot.analysisCoverage[family].materiality = "not_material"; }, /complete requires material or supporting materiality/i],
    ["empty source set", (snapshot) => { snapshot.analysisCoverage[family].sourceIds = []; }, /complete requires source IDs/i],
    ["known omission", (snapshot) => { snapshot.analysisCoverage[family].knownOmissions = ["A declared gap."]; }, /cannot be complete with known omissions/i],
    ["empty published surface", (snapshot) => { clearCoverageSurface(snapshot, family); }, new RegExp(`${family} cannot be complete when its published surface is empty`, "i")],
  ]) {
    const snapshot = structuredClone(base);
    mutate(snapshot);
    assert.throws(
      () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
      expected,
      label,
    );
  }
});

test("partial coverage requires material evidence, sources, omissions, and a populated surface", () => {
  const base = researchOnlySnapshot();
  upgradeSnapshotToV19(base);
  base.analysisCoverage = coverageFor(base);
  const family = populatedCoverageFamily(base);
  assert.ok(family);
  base.analysisCoverage[family] = {
    ...base.analysisCoverage[family],
    status: "partial_with_explicit_gaps",
    knownOmissions: ["Segment margins are not disclosed."],
  };
  assert.doesNotThrow(() => validatePublishedReport(base, { mode: "research_only", expectedTicker: "TEST" }));

  for (const [label, mutate, expected] of [
    ["not-material disposition", (snapshot) => { snapshot.analysisCoverage[family].materiality = "not_material"; }, /partial_with_explicit_gaps requires material or supporting materiality/i],
    ["empty source set", (snapshot) => { snapshot.analysisCoverage[family].sourceIds = []; }, /partial_with_explicit_gaps requires source IDs/i],
    ["empty omission set", (snapshot) => { snapshot.analysisCoverage[family].knownOmissions = []; }, /must name its known omissions/i],
    ["empty published surface", (snapshot) => { clearCoverageSurface(snapshot, family); }, /cannot be partial when its published surface is empty/i],
  ]) {
    const snapshot = structuredClone(base);
    mutate(snapshot);
    assert.throws(
      () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
      expected,
      label,
    );
  }
});

test("insufficient-disclosure coverage requires material evidence, sources, and named omissions", () => {
  const base = researchOnlySnapshot();
  upgradeSnapshotToV19(base);
  base.analysisCoverage = coverageFor(base);
  const family = emptyCoverageFamily(base);
  assert.ok(family);
  assert.doesNotThrow(() => validatePublishedReport(base, { mode: "research_only", expectedTicker: "TEST" }));

  for (const [label, mutate, expected] of [
    ["not-material disposition", (snapshot) => { snapshot.analysisCoverage[family].materiality = "not_material"; }, /insufficient_disclosure requires material or supporting materiality/i],
    ["empty source set", (snapshot) => { snapshot.analysisCoverage[family].sourceIds = []; }, /insufficient_disclosure requires source IDs/i],
    ["empty omission set", (snapshot) => { snapshot.analysisCoverage[family].knownOmissions = []; }, /must name its known omissions/i],
  ]) {
    const snapshot = structuredClone(base);
    mutate(snapshot);
    assert.throws(
      () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
      expected,
      label,
    );
  }
});

test("not-applicable coverage requires not-material status, no omissions, and an empty surface", () => {
  const base = researchOnlySnapshot();
  upgradeSnapshotToV19(base);
  base.analysisCoverage = coverageFor(base);
  const family = emptyCoverageFamily(base);
  assert.ok(family);
  base.analysisCoverage[family] = {
    ...base.analysisCoverage[family],
    status: "not_applicable",
    materiality: "not_material",
    knownOmissions: [],
  };
  const populatedFamily = populatedCoverageFamily(base);
  assert.ok(populatedFamily);
  assert.doesNotThrow(() => validatePublishedReport(base, { mode: "research_only", expectedTicker: "TEST" }));

  for (const [label, mutate, expected] of [
    ["material disposition", (snapshot) => { snapshot.analysisCoverage[family].materiality = "material"; }, /not_applicable requires not_material materiality/i],
    ["known omission", (snapshot) => { snapshot.analysisCoverage[family].knownOmissions = ["A gap is not a not-applicable disposition."]; }, /not_applicable cannot carry known omissions/i],
    ["populated published surface", (snapshot) => {
      snapshot.analysisCoverage[populatedFamily] = { ...snapshot.analysisCoverage[family], rationale: "Incorrectly declared not applicable." };
    }, new RegExp(`${populatedFamily} cannot be not_applicable when its published surface is populated`, "i")],
  ]) {
    const snapshot = structuredClone(base);
    mutate(snapshot);
    assert.throws(
      () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
      expected,
      label,
    );
  }
});

test("a public distribution profile publishes only explicitly hash-bound safe downloads", () => {
  const snapshot = researchOnlySnapshot();
  snapshot.sitePresentation = {
    profile: "single_ticker_distribution",
    title: "Test Company research package",
    downloads: [{
      id: "audit",
      label: "Download audit workbook",
      url: "/downloads/TEST-audit.xlsx",
      kind: "audit_workbook",
      sha256: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    }],
  };
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }));
  snapshot.sitePresentation.downloads[0].url = "https://example.com/unbound.xlsx";
  assert.throws(
    () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
    /safe \/downloads\/ URL/i,
  );
});

test("research-only publication accepts the closed-decision prose shape without valued memo fields", () => {
  const snapshot = researchOnlySnapshot();
  for (const field of [
    "vehicle",
    "setupBuyRange",
    "maxPositionSize",
    "timeHorizon",
    "bullCase",
    "baseCase",
    "bearCase",
    "confirmationTriggers",
    "invalidationTriggers",
    "primaryWayToBeWrong",
  ]) delete snapshot.decision[field];
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }));
});

test("publisher maps canonical valuation-eligibility policy attempts without weakening attemptedModes compatibility", () => {
  const canonical = mapValuationEligibility({
    valuationEligibility: {
      schemaVersion: "valuation-eligibility-v1",
      status: "ineligible",
      reasonCode: "no_supported_valuation_policy",
      reason: "No qualified valuation policy is eligible.",
      unlockCondition: "Install a qualified policy or wait for eligible anchors.",
      sourceIds: ["S1"],
      policyAttempts: [{
        policyId: "ordinary_reported_trend",
        methodVersion: "method-v3",
        status: "ineligible",
        reasonCodes: ["nonpositive_reported_operating_income"],
        sourceIds: ["S2"],
      }],
    },
  });
  assert.deepEqual(canonical, {
    status: "policy_ineligible",
    blockerClass: "no_supported_valuation_policy",
    externalBlock: false,
    reason: "No qualified valuation policy is eligible.",
    attemptedModes: [{
      mode: "ordinary_reported_trend",
      result: "ineligible",
      reason: "method-v3: nonpositive_reported_operating_income",
    }],
    unlockCondition: "Install a qualified policy or wait for eligible anchors.",
    sourceIds: ["S1", "S2"],
  });

  const compatible = mapValuationEligibility({
    scenarioGate: {
      statusExplanation: "The prior scenario gate is blocked.",
      unlockCondition: "Supply an eligible anchor.",
      attemptedModes: [{ mode: "reported_trend", result: "blocked", reason: "No positive anchor.", sourceIds: ["S3"] }],
    },
  });
  assert.deepEqual(compatible.attemptedModes, [{ mode: "reported_trend", result: "blocked", reason: "No positive anchor." }]);
  assert.deepEqual(compatible.sourceIds, ["S3"]);
});

test("publisher hash-binds a semantically identical valuation-eligibility artifact", () => {
  const canonicalEligibility = {
    schemaVersion: "valuation-eligibility-v1",
    ticker: "TEST",
    status: "ineligible",
    reasonCode: "no_supported_valuation_policy",
    policyAttempts: [{ policyId: "ordinary", status: "ineligible", reasonCodes: ["nonpositive_anchor"] }],
  };
  const artifactBytes = Buffer.from(`${JSON.stringify({
    status: "ineligible",
    ticker: "TEST",
    policyAttempts: [{ reasonCodes: ["nonpositive_anchor"], status: "ineligible", policyId: "ordinary" }],
    reasonCode: "no_supported_valuation_policy",
    schemaVersion: "valuation-eligibility-v1",
  }, null, 2)}\n`, "utf8");
  const binding = validateValuationEligibilityBinding({
    data: { valuationModel: { eligibility: canonicalEligibility } },
    ticker: "TEST",
    artifactBytes,
  });
  assert.equal(binding.sha256, createHash("sha256").update(artifactBytes).digest("hex"));

  const changedBytes = Buffer.from(JSON.stringify({ ...canonicalEligibility, status: "eligible" }), "utf8");
  assert.throws(
    () => validateValuationEligibilityBinding({
      data: { valuationModel: { eligibility: canonicalEligibility } },
      ticker: "TEST",
      artifactBytes: changedBytes,
    }),
    /differs semantically/i,
  );
});

for (const [label, mutate, expected] of [
  ["a recommendation", (report) => { report.decision.recommendationClass = "buy"; }, /recommendationClass must be null/i],
  ["a numeric expected return", (report) => { report.decision.expectedReturn = 0.2; }, /expectedReturn must be null/i],
  ["a valuation scenario", (report) => { report.valuation.scenarios = [{ id: "base", name: "Base" }]; }, /valuation scenarios must be empty/i],
  ["an external blocker", (report) => { report.valuation.eligibility.externalBlock = true; }, /externalBlock must be false/i],
  ["a valued Executive Summary", (report) => { report.executiveSummary.version = "executive-summary-v1"; }, /requires version executive-summary-v2/i],
  ["a non-V2 Driver model", (report) => { report.businessDrivers.modelVersion = "business-drivers-v1"; }, /published model must be business-drivers-v2/i],
  ["a missing main Sheet binding", (report) => { delete report.audit.sheet; }, /audit\.sheet is required/i],
  ["a missing Driver Sheet binding", (report) => { delete report.audit.driverSheet; }, /verified driver Sheet audit binding/i],
  ["a missing publication-mode audit binding", (report) => { delete report.audit.publicationMode; }, /audit publicationMode must be research_only/i],
  ["a missing valuation-eligibility hash binding", (report) => { delete report.audit.valuationEligibilitySha256; }, /audit valuationEligibilitySha256/i],
  ["an omitted valuation policy attempt", (report) => { report.valuation.eligibility.attemptedModes.pop(); }, /exact installed policy order/i],
]) {
  test(`research-only publication rejects ${label}`, () => {
    const snapshot = researchOnlySnapshot();
    mutate(snapshot);
    assert.throws(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }), expected);
  });
}

test("the full publication fixture passes every release gate and carries decision bridge traceability", () => {
  const snapshot = fullFixture();
  assert.deepEqual(snapshot.decision.contextBridgeIds, { thesis: ["B1"] });
  assert.deepEqual(deriveDecisionBridgeIds(snapshot.contextBridges), { thesis: ["B1"] });
  assert.equal(snapshot.contextClaims[0].epistemicStatus, "observed");
  assert.equal(snapshot.schemaVersion, "1.3");
  assert.equal(snapshot.identity.benchmark, "QQQ");
  assert.equal(snapshot.businessDrivers.modelVersion, "business-drivers-v1");
  assert.match(snapshot.links.driverModel, /^https:\/\/docs\.google\.com\/spreadsheets\/d\//);
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

test("publisher maps the exact qualified V4 policy identity, hashes, and price-free scenario economics", () => {
  const policy = reconstructPreprofitV4ScenarioPolicy(preprofitV4Inputs(20));
  const identity = preprofitPolicyIdentity(policy);
  const snapshot = buildSnapshot({
    ticker: "TEST",
    company: "Test Company",
    researchDate: "2026-07-10",
    listedInstrument: {
      instrumentId: "NASDAQ:TEST:COMMON", ticker: "TEST", exchange: "NASDAQ", listing: "NASDAQ",
      instrumentType: "common_stock", tradingCurrency: "USD", underlyingSecurity: "Test common stock",
      sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
    },
    decision: { instrumentId: "NASDAQ:TEST:COMMON", currentPrice: 20, dataQuality: "complete" },
    valuationModel: { currentPrice: 999, scenarioPolicy: policy, policy: identity },
    technicalSetup: { current_price: 20, as_of_date: "2026-07-10", statuses: {} },
    priorSetupBacktest: { required: false, dataQuality: "complete", scorecard: {} },
    sources: { rows: [["PRIMARY", "2026-07-10", "company_primary", "Primary", "https://example.com/primary", "LTM", "V4", "high", ""]] },
  }, { analyses: [{ analysis_date: "2026-07-10" }], version: "test" }, [], {
    ticker: "TEST", mode: "full", "research-data": "test.json", "sheet-url": "https://docs.google.com/spreadsheets/d/test/edit",
  });
  assert.equal(snapshot.schemaVersion, "1.7");
  assert.equal(snapshot.publication.mode, "full");
  assert.equal(snapshot.publication.valuationPolicyStatus, "preprofit_capital_intensive_v1_qualified");
  assert.equal(snapshot.headlineMetrics.valuationPrice, 20);
  assert.deepEqual(snapshot.valuation.scenarioPolicy, policy);
  assert.deepEqual(snapshot.audit.valuationPolicy, identity);
  assert.equal(snapshot.valuation.scenarios[1].grossMargin, policy.targetBlock.scenarios[1].grossMargin);
  assert.equal(snapshot.valuation.scenarios[1].forwardGrossProfitYield, policy.targetBlock.scenarios[1].forwardGrossProfitYield);
  assert.equal(snapshot.valuation.scenarios[1].netFundingAdjustment, policy.targetBlock.fundingBridge.netFundingAdjustmentUsdMillions);
  assert.equal(snapshot.valuation.scenarios[1].baseDilutedShares, policy.targetBlock.derived.baseDilutedShares);
  assert.equal(snapshot.valuation.scenarios[1].preContingentTargetPrice, policy.targetBlock.scenarios[1].preContingentTargetPrice);
  assert.equal(snapshot.valuation.scenarios[1].reportedDilutedShares, undefined);
});

test("V4 canonical hashes match Python float repr across notation boundaries", () => {
  // Golden digests come from preprofit_capital_intensive_scenario_policy.canonical_sha256({"value": value}).
  const cases = [
    [0, "d8b42cb220d5fd5974287c09df934755174112a8bea29ae02ca97dd50ea1d337"],
    [-0, "c848a4efa987f46ba3bfd46242333afcb1c68c3240e0f35ae9d269b1c980648b"],
    [1e-4, "4e8c736958cd287696c5db2674af41fd38337bb6aa1a732bbfe5d3ff3063a809"],
    [1e-5, "ae608be085de5ef7c25d252b967f74344a8a3ab7743e361cfea45569321eb6b6"],
    [1e-6, "40eb230f5af7b02c83c7be700ea8d95c3f2862ff1cbac50d0da498597e9cfaad"],
    [1e-7, "aece37dfda4992947222ea73b79996bba4aa181345a1fbb7f8c2b56b3fbd6a44"],
    [1e15, "fdf8fc7ac54b0c8205b61e7d06e65e6833ef93b9631da9e8d92ad12d59efbb29"],
    [1e16, "f6b1d8095563fb7f57c554825c9d5402bfc8f69255edfaed38587394a2252515"],
    [1.000000000000001e16, "fcb40805c38665eca6e890097616c75b947184702362154c38920d14e1ea5302"],
    [1.234567890123456e16, "09da03fd4bdbf42e20da9bef400a068a1c9bc59c01aaad2c331c2180979a8294"],
    [1e20, "ff6b79500a63501d96ff451fd1ab5191f8e1284f0f5265b2330b34badc35bcae"],
    [1e21, "776bf0d292f3767fdfca3fdc9683d0ba51886b8e6e79cd228a41bafcfa9a1a6f"],
    [Number.MIN_VALUE, "8f275eb622ce665f3cf21739b40600308dcea7c36627451f1c210a4152343c85"],
    [2.2250738585072014e-308, "d4f55b1dc9e7cc034151fe75693c281a4cf27370127416c58c194ac0659e1110"],
    [Number.MAX_VALUE, "17579ea1287f0c7ed8799e2047914a528123a4c6fb86f604b1d37aa75b09303a"],
    [-1e-5, "094e737afc28f15cc6b8719193e0e16da78025f900c596cae1ae5728e2f65e80"],
    [-1e20, "c876ba4ab3cd006a6209101f52e58ecac2f055495b6d4a8f60cf8eea1df2331a"],
  ];
  for (const [value, expected] of cases) assert.equal(canonicalPolicySha256({ value }), expected, `Python hash parity for ${value}`);
});

test("V4 policy hashes match the frozen cross-runtime serializer when a source anchor uses scientific notation", () => {
  const inputs = preprofitV4Inputs(20);
  inputs.targetInputs.anchors.totalDebt.value = 1e-5;
  const policy = reconstructPreprofitV4ScenarioPolicy(inputs);
  assert.deepEqual({
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
  }, {
    inputSha256: "a62538495249016a2bf081f214bf9083349e7ec23c3d4b1d827dd45ebe021ae2",
    targetInputSha256: "84eec692efb069be6659d92f5e8c5544ef92ac299fd50123119e64036988466d",
    targetBlockSha256: "7fa0e8edc39c6297de9fe99a1d219c452908892bd8932b3f804d03eb8673a4c8",
    scenarioPolicySha256: "4a0d5981f7b0a162e496e81aa5aae7a57d98a6017041c3e19207de50a1f9c063",
  });
});

test("V4 reconstruction matches the frozen synthetic cross-runtime fixture byte-for-byte", () => {
  const inputs = crossRuntimeV4Inputs(20);
  inputs.targetInputs.anchors.totalDebt.value = 1e-5;
  const policy = reconstructPreprofitV4ScenarioPolicy(inputs);
  assert.deepEqual({
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
  }, {
    inputSha256: "9185d7667bda1c68bb2c9522c40eea77986b613e24fc18dd74f2c93b2355c07b",
    targetInputSha256: "300c77f9c8367c21627f6773d45982db8a8165ae25ffd2ed93a649f02db4e714",
    targetBlockSha256: "ec5ad69be558fd85d540dfb3f43942cc02c6273572310eea6d506c67a08a7f48",
    scenarioPolicySha256: "550d9936f77c3d9b971c84a41c40d3e7797cfa6e0105bc0c3145578ccb1f5a30",
  });
  assert.equal(policy.derived.baseDilutedShares, 120);
  assert.equal(policy.targetBlock.fundingBridge.convertibleDebtIncludedInTotalDebtUsdMillions, 0);
  assert.ok(policy.scenarios.every((row) => row.equityValue > 0 && row.baseDilutedShares === 120));
});

test("V5 claim-aware reconstruction matches the frozen synthetic cross-runtime fixture and holder-max settlement", () => {
  const policy = reconstructPreprofitV5ScenarioPolicy(preprofitV5Inputs(20, { crossRuntime: true }));
  assert.deepEqual({
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
  }, {
    inputSha256: "53254d116b3e4d83f6c511c62b91e8e1eec640dc4c179d36a5c855cf575f8ca8",
    targetInputSha256: "75926a655fc7a5698eb4e7ea7155fd738e231a66bad5ab069346eea668c0c9be",
    targetBlockSha256: "e8f4b14ed02686a30f007bdb491aaa70a4e4cb0dd86e0bb035372f10ce3bd767",
    scenarioPolicySha256: "2851149815b5f307db3e5a63e5eac2b75c748272d00b81d97f84609bc89033a2",
  });
  const scenarios = new Map(policy.scenarios.map((row) => [row.id, row]));
  assert.equal(scenarios.get("bear").capitalClaimSettlements[0].settlement, "senior_claim");
  assert.equal(scenarios.get("base").capitalClaimSettlements[0].settlement, "senior_claim");
  assert.equal(scenarios.get("bull").capitalClaimSettlements[0].settlement, "as_converted");
  assert.equal(policy.targetBlock.fundingBridge.straightDebtUsdMillions, 0);
  assert.equal(policy.targetBlock.peerYieldDistribution.observations[0].convertibleCapitalClaimValueLocalCurrencyMillions, 0);
});

test("V5 groups equal conversion thresholds and subtracts fixed preferred plus additional distributions exactly once", () => {
  const inputs = preprofitV5Inputs(20);
  inputs.targetInputs.anchors.preferredEquity.value = 500;
  inputs.targetInputs.capitalClaimBasis.claims = [
    {
      claimId: "NOTE-A", claimType: "convertible_debt", includedInAnchor: "totalDebt", anchorValue: 500,
      seniorClaimValue: 400, maximumConversionShares: 10, payoffModel: "holder_max_senior_or_conversion",
      conversionShareBasis: "maximum_contractual_listed_security_equivalent_shares", offsetDisposition: "none",
      horizonCashDistributions: 0, distributionTreatment: "none", sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
    },
    {
      claimId: "NOTE-B", claimType: "convertible_debt", includedInAnchor: "totalDebt", anchorValue: 500,
      seniorClaimValue: 400, maximumConversionShares: 10, payoffModel: "holder_max_senior_or_conversion",
      conversionShareBasis: "maximum_contractual_listed_security_equivalent_shares", offsetDisposition: "none",
      horizonCashDistributions: 0, distributionTreatment: "none", sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
    },
    {
      claimId: "PREF-A", claimType: "nonconvertible_preferred", includedInAnchor: "preferredEquity", anchorValue: 500,
      seniorClaimValue: 500, maximumConversionShares: 0, payoffModel: "fixed_senior_claim",
      conversionShareBasis: "not_applicable", offsetDisposition: "not_applicable",
      horizonCashDistributions: 25, distributionTreatment: "additional_funding_outflow", sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
    },
  ];
  const policy = reconstructPreprofitV5ScenarioPolicy(inputs);
  assert.equal(policy.targetBlock.fundingBridge.fixedPreferredClaimsUsdMillions, 500);
  assert.equal(policy.targetBlock.fundingBridge.additionalCapitalClaimDistributionsUsdMillions, 25);
  assert.equal(policy.targetBlock.fundingBridge.claimsBeforeConvertibleSettlementUsdMillions, 550);
  assert.equal(policy.targetBlock.fundingBridge.commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions, -775);
  for (const scenario of policy.scenarios) {
    const settlements = scenario.capitalClaimSettlements.filter((claim) => claim.claimType === "convertible_debt");
    assert.equal(settlements.length, 2);
    assert.equal(new Set(settlements.map((claim) => claim.settlement)).size, 1, `${scenario.id} equal-threshold claims settle together`);
  }
});

test("V5 symmetric peer convertible and fixed-preferred economics match frozen cross-runtime hashes", () => {
  const inputs = preprofitV5Inputs(20, { crossRuntime: true });
  const [convertiblePeer, preferredPeer] = inputs.targetInputs.peerSet.observations;
  convertiblePeer.convertibleDebt.value = 200;
  convertiblePeer.capitalClaimBasis.claims = [{
    claimId: "SYNTHETIC-CONVERTIBLE-A", claimType: "convertible_debt", includedInAnchor: "totalDebt", anchorValue: 200,
    seniorClaimValue: 250, maximumConversionShares: 20, payoffModel: "holder_max_senior_or_conversion",
    conversionShareBasis: "maximum_contractual_listed_security_equivalent_shares", offsetDisposition: "none",
    horizonCashDistributions: 0, distributionTreatment: "none", sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
  }];
  preferredPeer.preferredEquity.value = 100;
  preferredPeer.capitalClaimBasis.claims = [{
    claimId: "PREF-A", claimType: "nonconvertible_preferred", includedInAnchor: "preferredEquity", anchorValue: 100,
    seniorClaimValue: 100, maximumConversionShares: 0, payoffModel: "fixed_senior_claim",
    conversionShareBasis: "not_applicable", offsetDisposition: "not_applicable",
    horizonCashDistributions: 0, distributionTreatment: "none", sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
  }];
  const policy = reconstructPreprofitV5ScenarioPolicy(inputs);
  assert.deepEqual({
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
  }, {
    inputSha256: "4844360fd624bb00ad880f2ab4bdd68a88e02399c6e6b788830333a416557b83",
    targetInputSha256: "1ae31ac43d9aa4e3a7be3706440ea9c5986e896720785f40b47ca1fc72ec54c9",
    targetBlockSha256: "4923b0b0eaf6120c15951c69577baae6975f956e1f28c68492be0cae709e9f28",
    scenarioPolicySha256: "2c4b948d764ecef6b85962117646842745b6f9f037b5df1535b1506790035112",
  });
  const [first, second] = policy.targetBlock.peerYieldDistribution.observations;
  assert.equal(first.convertibleCapitalClaimValueLocalCurrencyMillions, 250);
  assert.equal(first.enterpriseValueLocalCurrencyMillions, 1050);
  assert.equal(second.fixedPreferredClaimsLocalCurrencyMillions, 100);
  assert.equal(second.enterpriseValueLocalCurrencyMillions, 1100);
});

test("V5 publisher emits schema 1.8, V3 policy identity, and claim-aware scenario fields", () => {
  const policy = reconstructPreprofitV5ScenarioPolicy(preprofitV5Inputs(20));
  const identity = preprofitPolicyIdentity(policy);
  const snapshot = buildSnapshot({
    ticker: "TEST",
    company: "Test Company",
    researchDate: "2026-07-10",
    listedInstrument: {
      instrumentId: "NASDAQ:TEST:COMMON", ticker: "TEST", exchange: "NASDAQ", listing: "NASDAQ",
      instrumentType: "common_stock", tradingCurrency: "USD", underlyingSecurity: "Test common stock",
      sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
    },
    decision: { instrumentId: "NASDAQ:TEST:COMMON", currentPrice: 20, dataQuality: "complete" },
    valuationModel: { currentPrice: 999, scenarioPolicy: policy, policy: identity },
    technicalSetup: { current_price: 20, as_of_date: "2026-07-10", statuses: {} },
    priorSetupBacktest: { required: false, dataQuality: "complete", scorecard: {} },
    sources: { rows: [["PRIMARY", "2026-07-10", "company_primary", "Primary", "https://example.com/primary", "LTM", "V5", "high", ""]] },
  }, { analyses: [{ analysis_date: "2026-07-10" }], version: "test" }, [], {
    ticker: "TEST", mode: "full", "research-data": "test.json", "sheet-url": "https://docs.google.com/spreadsheets/d/test/edit",
  });
  assert.equal(snapshot.schemaVersion, "1.8");
  assert.equal(snapshot.publication.valuationPolicyStatus, "preprofit_capital_intensive_v2_qualified");
  assert.equal(snapshot.audit.valuationPolicy.policySetVersion, "valuation-policy-set-v3");
  assert.deepEqual(snapshot.valuation.scenarioPolicy, policy);
  assert.deepEqual(snapshot.valuation.scenarios[0].capitalClaimSettlements, policy.scenarios[0].capitalClaimSettlements);
  assert.equal(snapshot.valuation.scenarios[0].commonValuePoolBeforeConvertibleClaims, policy.scenarios[0].commonValuePoolBeforeConvertibleClaims);
});

test("qualified V5 full publication passes and current price cannot change target construction", () => {
  const atTwenty = preprofitV5Snapshot(20);
  const atForty = preprofitV5Snapshot(40);
  assert.doesNotThrow(() => validatePublishedReport(atTwenty, { mode: "full", expectedTicker: "TEST" }));
  assert.doesNotThrow(() => validatePublishedReport(atForty, { mode: "full", expectedTicker: "TEST" }));
  const twentyPolicy = atTwenty.valuation.scenarioPolicy;
  const fortyPolicy = atForty.valuation.scenarioPolicy;
  assert.equal(twentyPolicy.targetInputSha256, fortyPolicy.targetInputSha256);
  assert.equal(twentyPolicy.targetBlockSha256, fortyPolicy.targetBlockSha256);
  assert.deepEqual(twentyPolicy.targetBlock, fortyPolicy.targetBlock);
  assert.deepEqual(twentyPolicy.scenarios.map((row) => row.targetPrice), fortyPolicy.scenarios.map((row) => row.targetPrice));
  assert.notEqual(twentyPolicy.inputSha256, fortyPolicy.inputSha256);
  assert.notEqual(twentyPolicy.scenarioPolicySha256, fortyPolicy.scenarioPolicySha256);
});

for (const [label, mutate, expected] of [
  ["a V4 status downgrade", (report) => { report.publication.valuationPolicyStatus = "preprofit_capital_intensive_v1_qualified"; }, /valuation policy status/i],
  ["a changed capital-claim settlement", (report) => { report.valuation.scenarios[0].capitalClaimSettlements[0].settlement = "as_converted"; }, /claim-aware reconstruction|claim\/dilution details drift/i],
  ["a changed peer convertible claim value", (report) => { report.valuation.scenarioPolicy.targetBlock.peerYieldDistribution.observations[0].convertibleCapitalClaimValueLocalCurrencyMillions = 1; }, /deterministic claim-aware reconstruction/i],
  ["a subject current-price target input", (report) => { report.valuation.scenarioPolicy.inputs.targetInputs.subjectCurrentMultiple = 12; }, /price-independent target inputs contain/i],
  ["a peer selection source published after peer selection", (report) => { report.sources.find((source) => source.id === "PEERSET").date = "2026-07-02"; }, /dated after the selection freeze/i],
  ["a secondary source relabeled as primary evidence", (report) => {
    const source = report.sources.find((row) => row.id === "PRIMARY");
    source.type = "secondary_research";
    source.confidence = "secondary";
  }, /not labeled as primary authority/i],
]) {
  test(`qualified V5 rejects ${label}`, () => {
    const snapshot = preprofitV5Snapshot(20);
    mutate(snapshot);
    assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), expected);
  });
}

test("qualified V4 full publication passes and current-price mutation cannot change targets or target hashes", () => {
  const atTwenty = preprofitV4Snapshot(20);
  const atForty = preprofitV4Snapshot(40);
  assert.doesNotThrow(() => validatePublishedReport(atTwenty, { mode: "full", expectedTicker: "TEST" }));
  assert.doesNotThrow(() => validatePublishedReport(atForty, { mode: "full", expectedTicker: "TEST" }));
  const twentyPolicy = atTwenty.valuation.scenarioPolicy;
  const fortyPolicy = atForty.valuation.scenarioPolicy;
  assert.equal(twentyPolicy.targetInputSha256, fortyPolicy.targetInputSha256);
  assert.equal(twentyPolicy.targetBlockSha256, fortyPolicy.targetBlockSha256);
  assert.deepEqual(twentyPolicy.targetBlock, fortyPolicy.targetBlock);
  assert.deepEqual(twentyPolicy.scenarios.map((row) => row.targetPrice), fortyPolicy.scenarios.map((row) => row.targetPrice));
  assert.notEqual(twentyPolicy.inputSha256, fortyPolicy.inputSha256);
  assert.notEqual(twentyPolicy.scenarioPolicySha256, fortyPolicy.scenarioPolicySha256);
  assert.notDeepEqual(twentyPolicy.scenarios.map((row) => row.return), fortyPolicy.scenarios.map((row) => row.return));
});

test("qualified V4 permits the normal next-business-day research date", () => {
  const snapshot = preprofitV4Snapshot(20);
  // The valuation and frozen close are Friday 2026-07-10; the research packet
  // may be completed on Monday without relabeling the market-data date.
  snapshot.identity.analysisDate = "2026-07-13";
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

test("qualified V4 applies ordinary dilution to every scenario before contingent claims exactly once", () => {
  const inputs = preprofitV4Inputs(20);
  inputs.targetInputs.contingentDilutionEffects = [{
    effectId: "MILESTONE-SHARES",
    claimId: "CONTINGENT-MILESTONE-SHARES",
    linkedEconomicEffectId: "MILESTONE-1",
    scenarioIds: ["bull"],
    incrementalShares: 10,
    milestoneDescription: "Contract milestone consideration",
    sourceIds: ["PRIMARY"],
    primarySourceIds: ["PRIMARY"],
  }];
  const policy = reconstructPreprofitV4ScenarioPolicy(inputs);
  const scenarios = new Map(policy.scenarios.map((row) => [row.id, row]));
  assert.deepEqual(policy.derived, policy.targetBlock.derived);
  assert.equal(policy.derived.basicSharesOutstanding, 100);
  assert.equal(policy.derived.ordinaryDilutiveShares, 20);
  assert.equal(policy.derived.baseDilutedShares, 120);
  assert.equal(scenarios.get("bear").dilutedShares, 120);
  assert.equal(scenarios.get("base").dilutedShares, 120);
  assert.equal(scenarios.get("bull").baseDilutedShares, 120);
  assert.equal(scenarios.get("bull").incrementalContingentShares, 10);
  assert.equal(scenarios.get("bull").dilutedShares, 130);
  assert.equal(scenarios.get("bull").preContingentTargetPrice, scenarios.get("bull").equityValue / 120);
  assert.equal(scenarios.get("bull").targetPrice, scenarios.get("bull").equityValue / 130);
});

test("qualified V4 accepts an explicitly complete ordinary no-claims disposition", () => {
  const inputs = preprofitV4Inputs(20);
  inputs.targetInputs.shareCountBasis.ordinaryDilutionDisposition = "complete_no_claims";
  inputs.targetInputs.shareCountBasis.ordinaryDilutiveClaims = [];
  const policy = reconstructPreprofitV4ScenarioPolicy(inputs);
  assert.equal(policy.derived.basicSharesOutstanding, 100);
  assert.equal(policy.derived.ordinaryDilutiveShares, 0);
  assert.equal(policy.derived.baseDilutedShares, 100);
  assert.ok(policy.scenarios.every((row) => row.baseDilutedShares === 100 && row.dilutedShares === 100));
  assert.deepEqual({
    inputSha256: policy.inputSha256,
    targetInputSha256: policy.targetInputSha256,
    targetBlockSha256: policy.targetBlockSha256,
    scenarioPolicySha256: policy.scenarioPolicySha256,
  }, {
    inputSha256: "012aac6ee2cb9ed90c00057971dbac66ae79886986eecbc573ff93f2f63282f8",
    targetInputSha256: "4f9835dfe4c3b0a4348f2c2be9f11666cdca187b0d4ea12f5a984f278c2b4a96",
    targetBlockSha256: "769d8340ee813441f14e68dbef6b2120ce3ccd99cc3c3940c098cd94b6601f81",
    scenarioPolicySha256: "26c50927b4ee5fa5a3f13628fde5416bd7b37f16beb8783ece6b02384b1a984c",
  });
});

for (const [label, mutate, expected] of [
  ["a subject-current-multiple target input", (snapshot) => { snapshot.valuation.scenarioPolicy.inputs.targetInputs.subjectCurrentMultiple = 4; }, /subject-current-multiple/i],
  ["a wrong peer-yield component", (snapshot) => { snapshot.valuation.scenarioPolicy.targetBlock.peerYieldDistribution.observations[0].forwardGrossProfitYield += 0.01; }, /target block conflicts/i],
  ["a wrong funding component", (snapshot) => { snapshot.valuation.scenarioPolicy.targetBlock.fundingBridge.selectedCashCapexUsdMillions -= 1; }, /target block conflicts/i],
  ["a target price detached from V4 economics", (snapshot) => { snapshot.valuation.scenarioPolicy.targetBlock.scenarios[1].targetPrice += 1; }, /target block conflicts/i],
  ["policy identity drift", (snapshot) => { snapshot.valuation.scenarioPolicy.methodVersion = "wrong-method"; }, /identity has drifted/i],
  ["target hash drift", (snapshot) => { snapshot.valuation.scenarioPolicy.targetBlockSha256 = "0".repeat(64); }, /targetBlockSha256 does not recalculate/i],
  ["audit policy drift", (snapshot) => { snapshot.audit.valuationPolicy.policyId = "wrong-policy"; }, /audit valuation policy identity/i],
  ["an alternate listing of the issuer as a peer", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.peerSet.observations[0].ultimateParentId = "TEST-ULTIMATE-PARENT";
  }, /another listing of the issuer/i],
  ["a peer selection frozen on the observation date", (snapshot) => {
    const peerSet = snapshot.valuation.scenarioPolicy.inputs.targetInputs.peerSet;
    peerSet.selection.frozenAt = peerSet.observationsFrozenAt;
    peerSet.selectionSha256 = canonicalPolicySha256(peerSet.selection);
  }, /selection must be frozen before observations/i],
  ["a nonpositive bear equity value", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.anchors.totalDebt.value = 3750;
  }, /bear equity value is non-positive/i],
  ["a historical weighted-average share anchor substituted for the point-in-time ledger", (snapshot) => {
    const targetInputs = snapshot.valuation.scenarioPolicy.inputs.targetInputs;
    delete targetInputs.shareCountBasis;
    targetInputs.anchors.basicSharesOutstanding = v4Balance(100, "listed_security_equivalent_millions", "latest_reported_basic_shares_outstanding");
    targetInputs.anchors.dilutedShares = v4Balance(110, "listed_security_equivalent_millions", "latest_reported_diluted_weighted_average");
  }, /shareCountBasis/i],
  ["a future point-in-time share-count date", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.shareCountDate = "2026-07-11";
  }, /shareCountDate is post-as-of or stale/i],
  ["a stale point-in-time share-count date", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.shareCountDate = "2026-03-01";
  }, /shareCountDate is post-as-of or stale/i],
  ["an incomplete ordinary dilution coverage review", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.coverage.status = "partial";
  }, /coverage must be complete/i],
  ["a no-claims disposition that conflicts with disclosed ordinary claims", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.ordinaryDilutionDisposition = "complete_no_claims";
  }, /disposition conflicts/i],
  ["an unsupported convertible ordinary claim", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.ordinaryDilutiveClaims[0].claimType = "convertible_debt";
  }, /unsupported claimType/i],
  ["a net treasury-stock-method ordinary claim", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.ordinaryDilutiveClaims[0].basis = "treasury_stock_method_incremental_claim";
  }, /unsupported basis/i],
  ["a duplicated ordinary claim ID", (snapshot) => {
    const claims = snapshot.valuation.scenarioPolicy.inputs.targetInputs.shareCountBasis.ordinaryDilutiveClaims;
    claims.push(structuredClone(claims[0]));
  }, /ordinary dilutive claim ORDINARY-RSU is duplicated/i],
  ["an ordinary claim reused by the contingent ledger", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.contingentDilutionEffects = [{
      effectId: "MILESTONE-SHARES", claimId: "ORDINARY-RSU", linkedEconomicEffectId: "MILESTONE-1",
      scenarioIds: ["bull"], incrementalShares: 10, milestoneDescription: "Contract milestone consideration",
      sourceIds: ["PRIMARY"], primarySourceIds: ["PRIMARY"],
    }];
  }, /ordinary and contingent dilution ledgers reuse claim ID/i],
  ["convertible debt without a controlled conversion policy", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.anchors.convertibleDebt.value = 1;
  }, /unsupported_convertible_claim_interaction/i],
  ["preferred equity without a controlled conversion policy", (snapshot) => {
    snapshot.valuation.scenarioPolicy.inputs.targetInputs.anchors.preferredEquity.value = 1;
  }, /unsupported_convertible_claim_interaction/i],
  ["share-count evidence that predates the point-in-time count", (snapshot) => {
    snapshot.sources.find((source) => source.id === "PRIMARY").date = "2026-06-01";
  }, /predates shareCountDate/i],
]) {
  test(`qualified V4 publication rejects ${label}`, () => {
    const snapshot = preprofitV4Snapshot();
    mutate(snapshot);
    assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), expected);
  });
}

test("research-only publication rejects leakage of a qualified V4 policy and hashes", () => {
  const snapshot = researchOnlySnapshot();
  const valued = preprofitV4Snapshot();
  snapshot.valuation.scenarioPolicy = structuredClone(valued.valuation.scenarioPolicy);
  snapshot.audit.valuationPolicy = structuredClone(valued.audit.valuationPolicy);
  snapshot.sources.push(...valued.sources.filter((source) => !snapshot.sources.some((existing) => existing.id === source.id)));
  assert.throws(() => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }), /must not leak a qualified valuation policy/i);
});

test("business-drivers-v2 stays archetype-aware and publishes payload-declared periods and handoff metrics", () => {
  const snapshot = genericV2Snapshot();
  assert.equal(snapshot.businessDrivers.modelVersion, "business-drivers-v2");
  assert.deepEqual(snapshot.businessDrivers.forecastPeriods, ["Q4-2026E", "FY2028E"]);
  assert.equal(snapshot.businessDrivers.investmentHandoff.headlineMetrics[0].label, "Base licensing revenue");
  const serialized = JSON.stringify(snapshot.businessDrivers);
  assert.doesNotMatch(serialized, /revenue_cloud|revenue_data_center|ltv_cac/i);
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

test("publisher maps the additive research views without duplicating a decision in Executive Summary", () => {
  const snapshot = additiveViewsSnapshot();
  assert.equal(snapshot.schemaVersion, "1.5");
  assert.equal(snapshot.gtmMarket.customerSegments[0].segmentId, "SEG-CORE");
  assert.equal(snapshot.leadershipExecution.assessments[0].challengeId, "CHAL-EXPANSION");
  assert.equal(snapshot.leadershipExecution.executives[0].roleDateBasis, "effective");
  assert.deepEqual(Object.keys(snapshot.executiveSummary).sort(), [
    "asOfDate", "businessTakeawayIds", "contextClaimIds", "decisionFieldPaths", "gtmTakeawayIds",
    "leadershipChallengeIds", "version", "watchReferences",
  ]);
  assert.equal("recommendation" in snapshot.executiveSummary, false);
  assert.equal("targetPrice" in snapshot.executiveSummary, false);
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

test("Executive Summary publisher rejects prose or a second recommendation", () => {
  const payloads = additiveViewPayloads();
  payloads.executiveSummary.recommendation = "buy";
  assert.throws(() => mapExecutiveSummaryPayload(payloads), /references only.*recommendation/i);
});

const additiveViewMutations = [
  ["a missing Leadership view", (report) => { delete report.leadershipExecution; }, /must publish together/i],
  ["a GTM target price", (report) => { report.gtmMarket.targetPrice = 999; }, /gtmMarket.*duplicate decision ownership/i],
  ["a Leadership recommendation", (report) => { report.leadershipExecution.recommendationClass = "buy"; }, /leadershipExecution.*duplicate decision ownership/i],
  ["a missing executive role-date basis", (report) => { delete report.leadershipExecution.executives[0].roleDateBasis; }, /missing roleDateBasis/i],
  ["an invalid executive role-date basis", (report) => { report.leadershipExecution.executives[0].roleDateBasis = "estimated"; }, /roleDateBasis.*unsupported value/i],
  ["an unresolved customer driver", (report) => { report.gtmMarket.customerSegments[0].businessDriverIds = ["MISSING"]; }, /unknown ID MISSING/i],
  ["an unresolved motion buyer", (report) => { report.gtmMarket.motions[0].buyerIds = ["MISSING"]; }, /unknown ID MISSING/i],
  ["unsupported sentiment", (report) => { report.gtmMarket.sentiment.observations[0].direction = "bullish"; }, /sentiment.*unsupported value/i],
  ["unsourced market sizing", (report) => { report.gtmMarket.marketResearch.sizingStatus = "reported"; }, /marketResearch\.sizing must not be empty/i],
  ["leadership proof detached from its challenge", (report) => { report.leadershipExecution.proofPoints[0].challengeIds = []; }, /challengeIds must not be empty/i],
  ["a proven leadership read without reported proof", (report) => { report.leadershipExecution.assessments[0].read = "proven"; report.leadershipExecution.proofPoints[0].evidenceClass = "inferred"; }, /cannot be proven without reported proof/i],
  ["a GTM takeaway without monitoring", (report) => {
    report.gtmMarket.integratedTakeaways.push({ ...structuredClone(report.gtmMarket.integratedTakeaways[0]), takeawayId: "GTM-TAKE-UNMONITORED" });
  }, /no monitoring coverage/i],
  ["a Leadership assessment with unrelated monitoring", (report) => {
    const challenge = { ...structuredClone(report.leadershipExecution.challenges[0]), challengeId: "CHAL-OTHER" };
    const proof = { ...structuredClone(report.leadershipExecution.proofPoints[0]), proofPointId: "PROOF-OTHER", challengeIds: ["CHAL-OTHER"] };
    const monitoring = { ...structuredClone(report.leadershipExecution.monitoring[0]), itemId: "LEAD-MON-OTHER", challengeIds: ["CHAL-OTHER"] };
    const assessment = { ...structuredClone(report.leadershipExecution.assessments[0]), challengeId: "CHAL-OTHER", proofPointIds: ["PROOF-OTHER"], monitoringId: "LEAD-MON-OTHER" };
    report.leadershipExecution.challenges.push(challenge);
    report.leadershipExecution.proofPoints.push(proof);
    report.leadershipExecution.monitoring.push(monitoring);
    report.leadershipExecution.assessments.push(assessment);
    report.leadershipExecution.assessments[0].monitoringId = "LEAD-MON-OTHER";
  }, /monitoring item does not cover/i],
  ["an Executive Summary recommendation", (report) => { report.executiveSummary.recommendation = "buy"; }, /references only.*recommendation/i],
  ["an unsupported Executive Summary decision path", (report) => { report.executiveSummary.decisionFieldPaths[0] = "/decision/targetPrice"; }, /decision path.*not allowed/i],
  ["an incomplete Executive Summary decision set", (report) => { report.executiveSummary.decisionFieldPaths = report.executiveSummary.decisionFieldPaths.filter((path) => path !== "/decision/expectedReturn"); }, /must reference canonical field.*expectedReturn/i],
  ["an unresolved Executive Summary GTM reference", (report) => { report.executiveSummary.gtmTakeawayIds = ["MISSING"]; }, /unknown ID MISSING/i],
];

for (const [name, mutate, expected] of additiveViewMutations) {
  test(`additive research views reject ${name}`, () => {
    const snapshot = additiveViewsSnapshot();
    mutate(snapshot);
    assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), expected);
  });
}

test("V2 publication binds the final snapshot to the verified native Sheet", () => {
  const binding = validateSheetReadbackBinding({
    data: { runId: "TEST-20260710-v2" },
    ticker: "TEST",
    sheetUrl: "https://docs.google.com/spreadsheets/d/final-sheet/edit",
    canonicalResearchSha256: "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    readback: {
      ticker: "TEST",
      runId: "TEST-20260710-v2",
      spreadsheetId: "final-sheet",
      spreadsheetUrl: "https://docs.google.com/spreadsheets/d/final-sheet/edit",
      nativeGoogleSheet: true,
      canonicalResearchSha256: "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
      capturedAt: "2026-07-10T18:00:00Z",
    },
  });
  assert.equal(binding.spreadsheetId, "final-sheet");
  assert.throws(() => validateSheetReadbackBinding({
    data: { runId: "TEST-20260710-v2" },
    ticker: "TEST",
    sheetUrl: "https://docs.google.com/spreadsheets/d/stale-sheet/edit",
    canonicalResearchSha256: binding.canonicalResearchSha256,
    readback: { ...binding, ticker: "TEST", spreadsheetUrl: binding.url, nativeGoogleSheet: true, capturedAt: binding.verifiedAt },
  }), /identity does not match/i);
});

test("V2 publication independently binds the driver model to its verified native Sheet", () => {
  const binding = validateDriverSheetReadbackBinding({
    data: { runId: "TEST-20260710-v2", businessDrivers: businessDriversV2Fixture() },
    ticker: "TEST",
    driverModelUrl: "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
    readback: {
      ticker: "TEST",
      runId: "TEST-20260710-v2",
      spreadsheetId: "driver-model-v2",
      spreadsheetUrl: "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
      nativeGoogleSheet: true,
      modelSha256: "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
      capturedAt: "2026-07-10T18:00:00Z",
    },
  });
  assert.equal(binding.spreadsheetId, "driver-model-v2");
  assert.deepEqual(Object.keys(binding).sort(), ["modelSha256", "spreadsheetId", "url", "verifiedAt"]);
  assert.throws(() => validateDriverSheetReadbackBinding({
    data: { runId: "TEST-20260710-v2", businessDrivers: businessDriversV2Fixture() },
    ticker: "TEST",
    driverModelUrl: "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
    readback: { ...binding, ticker: "TEST", runId: "TEST-20260710-v2", spreadsheetUrl: binding.url, nativeGoogleSheet: true, capturedAt: binding.verifiedAt, modelSha256: "f".repeat(64) },
  }), /model hash does not match/i);
});

test("packet 1.9 publisher binds independent Driver economics, delivery, and readback hashes", () => {
  const drivers = businessDriversV2Fixture();
  const readbackSha256 = "e".repeat(64);
  const readback = {
    schemaVersion: "driver-sheet-readback-v2",
    ticker: "TEST",
    runId: "TEST-20260710-v19",
    spreadsheetId: "driver-model-v2",
    spreadsheetUrl: "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
    nativeGoogleSheet: true,
    provider: "google_sheets",
    providerAuthenticityProvenByThisTool: false,
    authorizesResearchRunTransitionByItself: false,
    modelSha256: drivers.modelSha256,
    capturedAt: "2026-07-10T18:00:00Z",
    responseSha256: readbackSha256,
    readbackSha256,
  };
  const deliveryBinding = {
    economicModelSha256: drivers.modelSha256,
    spreadsheetId: readback.spreadsheetId,
    googleSheetUrl: readback.spreadsheetUrl,
    verifiedAt: readback.capturedAt,
    readbackSha256,
  };
  Object.assign(drivers, {
    economicModelSha256: drivers.modelSha256,
    deliveryBinding,
    deliveryBindingSha256: canonicalPolicySha256(deliveryBinding),
  });
  const data = { packetVersion: "1.9", runId: readback.runId, businessDrivers: drivers };
  const binding = validateDriverSheetReadbackBinding({
    data,
    ticker: "TEST",
    driverModelUrl: readback.spreadsheetUrl,
    readback,
  });
  assert.deepEqual(binding, {
    spreadsheetId: readback.spreadsheetId,
    url: readback.spreadsheetUrl,
    verifiedAt: readback.capturedAt,
    modelSha256: drivers.modelSha256,
    economicModelSha256: drivers.economicModelSha256,
    deliveryBindingSha256: drivers.deliveryBindingSha256,
    readbackSha256,
  });
  const published = mapBusinessDriversPayload({ businessDrivers: drivers, researchDate: "2026-07-10" });
  assert.equal(published.economicModelSha256, drivers.economicModelSha256);
  assert.equal(published.deliveryBindingSha256, drivers.deliveryBindingSha256);
  assert.deepEqual(published.deliveryBinding, deliveryBinding);

  const badReadback = structuredClone(data);
  badReadback.businessDrivers.deliveryBinding.readbackSha256 = "f".repeat(64);
  badReadback.businessDrivers.deliveryBindingSha256 = canonicalPolicySha256(badReadback.businessDrivers.deliveryBinding);
  assert.throws(() => validateDriverSheetReadbackBinding({
    data: badReadback,
    ticker: "TEST",
    driverModelUrl: readback.spreadsheetUrl,
    readback,
  }), /deliveryBinding differs from the verified Driver Sheet readback/i);

  const driftedWrapper = { ...readback, readbackSha256: "f".repeat(64) };
  assert.throws(() => validateDriverSheetReadbackBinding({
    data,
    ticker: "TEST",
    driverModelUrl: readback.spreadsheetUrl,
    readback: driftedWrapper,
  }), /wrapper differs from its raw provider response hash/i);
});

test("packet 1.9 Site validation rejects drift in every Driver audit hash while legacy V2 stays unchanged", () => {
  const base = researchOnlySnapshot();
  upgradeSnapshotToV19(base);
  base.analysisCoverage = coverageFor(base);
  assert.deepEqual(Object.keys(base.audit.driverSheet).sort(), [
    "deliveryBindingSha256", "economicModelSha256", "modelSha256", "readbackSha256",
    "spreadsheetId", "url", "verifiedAt",
  ]);
  assert.doesNotThrow(() => validatePublishedReport(base, { mode: "research_only", expectedTicker: "TEST" }));

  for (const field of ["economicModelSha256", "deliveryBindingSha256", "readbackSha256"]) {
    const snapshot = structuredClone(base);
    snapshot.audit.driverSheet[field] = "f".repeat(64);
    assert.throws(
      () => validatePublishedReport(snapshot, { mode: "research_only", expectedTicker: "TEST" }),
      /audit\.driverSheet differs from the packet 1\.9 economic\/delivery binding/i,
      field,
    );
  }

  const legacy = genericV2Snapshot();
  assert.equal(legacy.schemaVersion, "1.4");
  assert.deepEqual(Object.keys(legacy.audit.driverSheet).sort(), ["modelSha256", "spreadsheetId", "url", "verifiedAt"]);
  assert.doesNotThrow(() => validatePublishedReport(legacy, { mode: "full", expectedTicker: "TEST" }));
});

const genericDriverMutations = [
  ["a missing business archetype", (report) => { delete report.businessDrivers.archetype; }, /archetype is required/i],
  ["an invented business archetype", (report) => { report.businessDrivers.archetype.primary = "semiconductor_licensing"; }, /archetype\.primary has unsupported value/i],
  ["a missing operating-lens disposition", (report) => { report.businessDrivers.modules.pop(); }, /all five operating lenses/i],
  ["a stale published Sheet link", (report) => { report.links.googleSheet = "https://docs.google.com/spreadsheets/d/stale/edit"; }, /Sheet audit binding|audit\.sheet identity/i],
  ["a stale driver Sheet link", (report) => { report.audit.driverSheet.url = "https://docs.google.com/spreadsheets/d/stale-driver/edit"; }, /driver Sheet audit binding/i],
  ["a stale driver model hash", (report) => { report.audit.driverSheet.modelSha256 = "f".repeat(64); }, /driver Sheet audit model hash differs/i],
  ["a snapshot rendered before Sheet verification", (report) => { report.audit.generatedAt = "2026-07-09T18:00:00Z"; }, /cannot be generated before Sheet verification/i],
  ["an unresolved module KPI", (report) => { report.businessDrivers.modules[0].kpiIds = ["MISSING"]; }, /not declared by a modeled module|unknown KPI/i],
  ["an undefined CAC metric", (report) => { report.businessDrivers.kpis[0].label = "Customer CAC"; }, /KPI KPI-UNITS definition is required/i],
  ["a supplemental valuation binding", (report) => { report.businessDrivers.decisionIntegration.inputBindings = [{ role: "top_line", driverMetricId: "revenue_total", driverPeriod: "FY2028E", driverValue: 600, valuationPath: "valuation.base.revenue", valuationValue: 600, unit: "$mm" }]; }, /supplemental.*cannot carry valuation input bindings/i],
  ["an additive migration series", (report) => { report.businessDrivers.forecastSeries[1].label = "Customer migration revenue"; report.businessDrivers.forecastSeries[1].aggregationRole = "component"; }, /must use aggregationRole transfer/i],
  ["a driver omitted from monitoring", (report) => { report.businessDrivers.monitoring[0].driverIds = []; }, /must not be empty|missing from monitoring/i],
  ["a Base case detached from the forecast", (report) => { report.businessDrivers.scenarios.find((item) => item.id === "base").outputs[0].value = 601; }, /does not match the published base forecast/i],
  ["a handoff metric detached from its schedule", (report) => { report.businessDrivers.investmentHandoff.headlineMetrics[0].value = 601; }, /does not match its forecast series/i],
  ["an unfrozen prospective holdout", (report) => { delete report.businessDrivers.holdout.forecastArtifactSha256; }, /prospective holdout requires a frozen forecast artifact hash/i],
  ["an overstated prospective holdout", (report) => { report.businessDrivers.holdout.validationClaim = "The model is validated."; }, /prospective holdout cannot claim.*validated/i],
];

for (const [name, mutate, expected] of genericDriverMutations) {
  test(`business-drivers-v2 rejects ${name}`, () => {
    const snapshot = genericV2Snapshot();
    mutate(snapshot);
    assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), expected);
  });
}

test("business-drivers-v2 rejects holdout actual leakage and offsetting-error understatement", () => {
  const snapshot = genericV2Snapshot();
  snapshot.sources.push({ ...snapshot.sources[0], id: "S0", date: "2026-06-30", name: "Frozen forecast evidence" });
  snapshot.businessDrivers.holdout = {
    disposition: "reconstructed_point_in_time",
    vintageId: "VINTAGE-2026-07-10",
    cutoffDate: "2026-06-30",
    validationClaim: "The reconstruction is directionally useful but is not a validation claim.",
    unit: "$mm",
    forecastSourceIds: ["S0"],
    actualSourceIds: ["S1"],
    rows: [
      { metricId: "segment_a", label: "Segment A", forecast: 110, actual: 100, error: 10, errorPct: 0.1, forecastSourceIds: ["S0"], actualSourceIds: ["S1"] },
      { metricId: "segment_b", label: "Segment B", forecast: 90, actual: 100, error: -10, errorPct: -0.1, forecastSourceIds: ["S0"], actualSourceIds: ["S1"] },
    ],
    metrics: { totalForecast: 200, totalActual: 200, totalErrorPct: 0, componentWape: 0.1, offsettingErrorGap: 0 },
    caveats: ["This is one reconstructed vintage."],
  };
  assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), /holdout metrics do not recalculate/i);
  snapshot.businessDrivers.holdout.metrics.offsettingErrorGap = 0.1;
  snapshot.businessDrivers.holdout.rows[0].forecastSourceIds = ["S1"];
  assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), /not in the frozen forecast set/i);
});

test("business-drivers-v2 accepts fully defined unit economics and rejects an ambiguous benchmark", () => {
  const snapshot = genericV2Snapshot();
  snapshot.businessDrivers.modules[4] = {
    moduleId: "MOD-UNIT",
    lens: "unit_economics",
    label: "Customer acquisition economics",
    status: "modeled",
    rationale: "The company discloses enough acquisition and retention evidence for a directional cohort view.",
    driverIds: ["DRV-ECONOMICS"],
    kpiIds: ["KPI-LTV-CAC"],
    sourceIds: ["S1"],
  };
  snapshot.businessDrivers.drivers.push({
    driverId: "DRV-ECONOMICS",
    moduleId: "MOD-UNIT",
    label: "Cohort economics",
    mechanism: "Acquisition spend earns gross profit over a retained customer lifetime.",
    evidenceClass: "proxy",
    baseAssumption: "The disclosed cohort remains representative.",
    sensitivity: "Lower retention compresses lifetime value.",
    investmentImplication: "Treat the ratio as directional until cohort disclosure improves.",
    sourceIds: ["S1"],
    contextClaimIds: ["C1"],
    decisionBridgeIds: ["B1"],
  });
  snapshot.businessDrivers.kpis.push({
    metricId: "KPI-LTV-CAC",
    moduleId: "MOD-UNIT",
    label: "LTV / CAC",
    period: "FY2028E",
    value: 4.5,
    unit: "x",
    evidenceClass: "proxy",
    formula: "Cohort lifetime gross profit / acquisition cost",
    definition: "cohort=new paid customers; cost_pool=sales and marketing allocation; gross_margin=subscription gross margin; horizon=five years; retention=logo retention proxy; numerator=lifetime cohort gross profit; denominator=fully loaded acquisition spend",
    benchmarkComparability: "directional_only: company allocation and retention definitions differ from peer disclosures",
    interpretation: "Above a broad software heuristic, but not directly comparable.",
    sourceIds: ["S1"],
  });
  snapshot.businessDrivers.monitoring.push({ itemId: "MON-ECONOMICS", observable: "Retention and acquisition spend", threshold: "Remain consistent with the modeled cohort.", investmentImpact: "A deterioration weakens operating leverage.", driverIds: ["DRV-ECONOMICS"], sourceIds: ["S1"] });
  snapshot.businessDrivers.integratedTakeaways.push({ takeawayId: "TAKE-ECONOMICS", headline: "Unit economics are useful only within the declared definition.", finding: "The directional cohort clears the broad hurdle.", investmentImplication: "Do not compare the 4.5x mechanically with differently defined peer ratios.", evidenceClass: "proxy", driverIds: ["DRV-ECONOMICS"], contextClaimIds: ["C1"], decisionBridgeIds: ["B1"], sourceIds: ["S1"] });
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
  snapshot.businessDrivers.kpis.at(-1).benchmarkComparability = "Looks better than peers.";
  assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), /must declare comparable:.*directional_only:.*not_comparable:/i);
});

test("business-drivers-v2 supports a component as the parent of a nested non-additive allocation", () => {
  const snapshot = genericV2Snapshot();
  snapshot.businessDrivers.forecastSeries.push(
    { metricId: "royalty_direct", label: "Direct royalty allocation", unit: "$mm", values: [200, 250], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "allocation", reconciliationGroupId: "REC-ROYALTY-ROUTE" },
    { metricId: "royalty_partner", label: "Partner royalty allocation", unit: "$mm", values: [300, 350], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "allocation", reconciliationGroupId: "REC-ROYALTY-ROUTE" },
  );
  snapshot.businessDrivers.reconciliations.push({
    groupId: "REC-ROYALTY-ROUTE",
    parentMetricId: "revenue_royalty",
    componentMetricIds: ["royalty_direct", "royalty_partner"],
    relationship: "non_additive_allocation",
    tolerance: 0.001,
  });
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

test("business-drivers-v2 represents migration as a named net-zero transfer", () => {
  const snapshot = genericV2Snapshot();
  snapshot.businessDrivers.forecastSeries.push(
    { metricId: "source_base", label: "Source installed base", unit: "$mm", values: [100, 80], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "primary" },
    { metricId: "destination_base", label: "Destination installed base", unit: "$mm", values: [40, 70], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "primary" },
    { metricId: "migration_transfer", label: "Installed-base migration transfer", unit: "$mm", values: [10, 20], evidenceClass: "allocation", sourceIds: ["S1"], aggregationRole: "transfer", reconciliationGroupId: "REC-MIGRATION" },
  );
  snapshot.businessDrivers.reconciliations.push({ groupId: "REC-MIGRATION", relationship: "transfer", transferMetricId: "migration_transfer", sourceMetricId: "source_base", destinationMetricId: "destination_base", netZero: true, tolerance: 0.001 });
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
  snapshot.businessDrivers.reconciliations.at(-1).netZero = false;
  assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), /must declare netZero true/i);
});

test("reconciled driver inputs require exact top-line and profitability series bindings", () => {
  const snapshot = genericV2Snapshot();
  snapshot.businessDrivers.forecastSeries.push({ metricId: "profit_total", label: "Operating profit", unit: "$mm", values: [90, 140], evidenceClass: "scenario", sourceIds: ["S1"], aggregationRole: "primary", decisionRole: "profitability" });
  snapshot.businessDrivers.decisionIntegration = {
    status: "reconciled_input",
    explanation: "The operating schedule is reconciled into the controlled valuation inputs.",
    nextAction: "Review both bindings after the next filing.",
    informs: ["valuation", "recommendation", "monitoring"],
    doesNotChange: ["technical_setup"],
    inputBindings: [
      { role: "top_line", driverMetricId: "revenue_total", driverPeriod: "FY2028E", driverValue: 600, valuationPath: "/valuationModel/base/revenue", valuationValue: 600, unit: "$mm" },
      { role: "profitability", driverMetricId: "profit_total", driverPeriod: "FY2028E", driverValue: 140, valuationPath: "/valuationModel/base/operatingProfit", valuationValue: 140, unit: "$mm" },
    ],
  };
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
  snapshot.businessDrivers.decisionIntegration.inputBindings[1].unit = "%";
  assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), /unit does not match forecast series/i);
});

test("publisher preserves every driver-detail-v2 section instead of collapsing to the v1 summary", () => {
  const input = businessDriversFixture();
  input.driverDetailVersion = "driver-detail-v2";
  input.driverKpiSections = [{
    sectionId: "KPI-TEST-DEMAND",
    title: "Demand engine",
    summary: "The operating funnel remains explicit.",
    driverIds: ["D1"],
    metrics: [{
      metricId: "KPI-TEST-CAC",
      label: "CAC",
      period: "FY27E",
      value: 1000,
      endPeriod: "FY31E",
      endValue: 1250,
      unit: "$",
      evidenceClass: "analyst assumption",
      formula: "Spend divided by paid adds",
      interpretation: "Allocation-sensitive.",
      sourceIds: ["S1"],
    }],
  }];
  input.backtest = {
    methodVersion: "forecast-holdout-v1",
    cutoffDate: "2026-01-01",
    forecastPeriod: "FY26",
    status: "promising_with_material_limitations",
    verdict: "One narrow holdout passed.",
    reconstruction: "Reconstructed after the fact.",
    unit: "$mm",
    forecastSourceIds: ["S1"],
    actualSourceIds: ["S1"],
    rows: [{ metricId: "BT-TEST", label: "Revenue", forecast: 100, actual: 99, error: 1, errorPct: 1 / 99, method: "Pre-cutoff forecast", sourceIds: ["S1"] }],
    metrics: { totalForecast: 100, totalActual: 99, totalErrorPct: 1 / 99, componentWape: 1 / 99, subscriptionGtmForecast: 100, subscriptionGtmActual: 99, subscriptionGtmErrorPct: 1 / 99 },
    leakageControls: ["Actuals stay out of forecast formulas."],
    caveats: ["One reconstructed vintage is not calibration."],
  };
  input.integratedTakeaways = [{
    takeawayId: "TAKE-TEST",
    headline: "Revenue proof does not remove the margin gate.",
    finding: "The operating bridge is useful.",
    investmentImplication: "Keep it supplemental.",
    evidenceClass: "supporting only",
    driverIds: ["D1"],
    contextClaimIds: ["C1"],
    decisionBridgeIds: ["B1"],
    sourceIds: ["S1"],
  }];
  const mapped = mapBusinessDriversPayload({ businessDrivers: input, researchDate: "2026-07-10" });
  assert.equal(mapped.driverDetailVersion, "driver-detail-v2");
  assert.deepEqual(mapped.driverKpiSections, input.driverKpiSections);
  assert.deepEqual(mapped.backtest, input.backtest);
  assert.deepEqual(mapped.integratedTakeaways, input.integratedTakeaways);
});

test("privacy scanning allows public URLs whose path contains a home segment", () => {
  const snapshot = fullFixture();
  snapshot.sources[0].url = "https://www.businesswire.com/news/" + "home/20260714408420/en/";
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

test("distinct memo targets may share a double-count group without becoming duplicate model effects", () => {
  const snapshot = fullFixture();
  snapshot.contextBridges.push({
    ...structuredClone(snapshot.contextBridges[0]),
    bridgeId: "B2",
    target: "invalidation",
  });
  snapshot.decision.contextBridgeIds.invalidation = ["B2"];
  assert.doesNotThrow(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }));
});

const mutations = [
  ["missing Context", (snapshot) => { delete snapshot.contextMemo; }, /require contextMemo/i],
  ["blank Sheet URL", (snapshot) => { snapshot.links.googleSheet = ""; }, /native Google Sheets URL/i],
  ["failed workbook check", (snapshot) => { snapshot.checks[0].status = "REVIEW"; }, /is not OK/i],
  ["formula error", (snapshot) => { snapshot.decision.thesis = "Model contains #REF!"; }, /formula error/i],
  ["stale market price", (snapshot) => { snapshot.headlineMetrics.technicalPriceAsOf = "2026-07-07"; snapshot.technical.asOfDate = "2026-07-07"; }, /one trading day stale/i],
  ["divergent market anchors", (snapshot) => { snapshot.headlineMetrics.technicalPrice = 90; snapshot.technical.currentPrice = 90; }, /diverge by more than 2%/i],
  ["unresolved source", (snapshot) => { snapshot.contextClaims[0].sourceIds = ["MISSING"]; }, /does not resolve/i],
  ["post-as-of evidence", (snapshot) => { snapshot.sources[0].date = "2026-07-11"; }, /dated after/i],
  ["technical bridge", (snapshot) => { snapshot.contextBridges[0].target = "technical_support"; snapshot.decision.contextBridgeIds = {}; }, /forbidden technical field/i],
  ["unsupported model change", (snapshot) => {
    snapshot.contextBridges[0] = { ...snapshot.contextBridges[0], destination: "model", target: "revenue_growth", scenario: "Bull", baselineValue: 0.2, proposedValue: 0.3 };
    snapshot.decision.contextBridgeIds = {};
    snapshot.valuation.scenarios[0].contextBridgeIds = ["B1"];
  }, /does not match scenario/i],
  ["duplicate applied memo target", (snapshot) => {
    snapshot.contextBridges.push({ ...snapshot.contextBridges[0], bridgeId: "B2" });
    snapshot.decision.contextBridgeIds.thesis.push("B2");
  }, /applied memo target/i],
  ["wrong ticker", (snapshot) => { snapshot.identity.ticker = "WRONG"; }, /does not match report ticker/i],
  ["private local path", (snapshot) => { snapshot.decision.thesis = ["", "Users", "private", "research.json"].join("/"); }, /privacy scan/i],
  ["private Linux path", (snapshot) => { snapshot.decision.thesis = ["", "home", "private", "research.json"].join("/"); }, /privacy scan/i],
  ["serialized object", (snapshot) => { snapshot.contextMemo.quality.completeness = "[object Object]"; }, /serialized object text/i],
  ["internal process note", (snapshot) => { snapshot.contextMemo.quality.limitations = ["No production context packet or downstream publication artifact."]; }, /publication-process language/i],
  ["invalid data quality", (snapshot) => { snapshot.decision.dataQuality = "mostly complete"; }, /complete, partial, or blocked/i],
  ["missing decision bridge trace", (snapshot) => { snapshot.decision.contextBridgeIds = {}; }, /decision bridge trace/i],
  ["mismatched recommendation", (snapshot) => { snapshot.decision.recommendationClass = "buy"; }, /controlled recommendation/i],
  ["free-text full recommendation", (snapshot) => { snapshot.decision.recommendation = "WATCH"; }, /must not publish free-text/i],
  ["wrong scenario count", (snapshot) => { snapshot.valuation.scenarios.pop(); }, /exactly three valuation scenarios/i],
  ["wrong valuation scenario ID", (snapshot) => { snapshot.valuation.scenarios[0].id = "downside"; }, /unsupported value/i],
  ["mismatched decision scenario", (snapshot) => { snapshot.decision.scenarios[0].targetPrice = 81; }, /target price does not match valuation/i],
  ["mismatched decision price", (snapshot) => { snapshot.decision.currentPrice = 99; }, /current price does not match valuation price/i],
  ["mismatched technical posture", (snapshot) => { snapshot.decision.technicalPosture = "entry_supported"; }, /does not match the technical setup/i],
  ["mismatched actionable range", (snapshot) => { snapshot.decision.actionableBuyRange[1] = 96; }, /actionable range does not match/i],
  ["mismatched publication mode", (snapshot) => { snapshot.publication.mode = "legacy"; }, /does not match registry mode/i],
  ["missing listed instrument", (snapshot) => { delete snapshot.listedInstrument; }, /require listedInstrument/i],
  ["mismatched instrument ID", (snapshot) => { snapshot.decision.instrumentId = "NASDAQ:WRONG:COMMON"; }, /instrument ID does not match/i],
  ["missing primary downside", (snapshot) => { snapshot.decision.primaryDownside = ""; }, /primaryDownside is required/i],
  ["missing falsifier", (snapshot) => { snapshot.decision.falsifier = ""; }, /falsifier is required/i],
  ["bad driver vector length", (snapshot) => { snapshot.businessDrivers.revenueForecast.rows[0].values.pop(); }, /one value per forecast period/i],
  ["unknown driver claim", (snapshot) => { snapshot.businessDrivers.drivers[0].contextClaimIds = ["MISSING"]; }, /unknown Context claim/i],
  ["unknown driver bridge", (snapshot) => { snapshot.businessDrivers.drivers[0].decisionBridgeIds = ["MISSING"]; }, /unknown decision bridge/i],
  ["bad driver model URL", (snapshot) => { snapshot.links.driverModel = "https://example.com/model"; }, /native Google Sheets driver-model URL/i],
  ["driver model overwrites a prior decision", (snapshot) => { snapshot.businessDrivers.decisionIntegration.status = "reconciled_input"; snapshot.businessDrivers.modelAsOfDate = "2026-07-11"; }, /cannot post-date/i],
];

for (const [name, mutate, expected] of mutations) {
  test(`full publication rejects ${name}`, () => {
    const snapshot = structuredClone(fullFixture());
    mutate(snapshot);
    assert.throws(() => validatePublishedReport(snapshot, { mode: "full", expectedTicker: "TEST" }), expected);
  });
}

test("publisher rejects object-to-text coercion and parses false boolean text correctly", () => {
  const snapshot = fullFixture();
  const data = {
    ticker: "BOOL",
    company: "Boolean Co",
    researchDate: "2026-07-10",
    decision: { dataQuality: "partial" },
    valuationModel: { currentPrice: 10, scenarioRows: [] },
    technicalSetup: {},
    priorSetupBacktest: { required: "false", dataQuality: "partial" },
    socialSignals: { rows: [["2026-07-10", "site", "sample", "https://example.com", "public", "metric", "activity", 0, 0, "neutral", "read", "false", "complete", "", ""]] },
  };
  const mapped = buildSnapshot(data, { analyses: [{ analysis_date: "2026-07-10" }], version: "test" }, [], { ticker: "BOOL", "research-data": "bool.json", "sheet-url": "https://docs.google.com/spreadsheets/d/test" });
  assert.equal(mapped.backtest.required, false);
  assert.equal(mapped.social[0].verified, false);

  const unsafe = structuredClone(snapshot);
  const originalCompleteness = unsafe.contextMemo.quality.completeness;
  assert.equal(typeof originalCompleteness, "string");
  const input = {
    ticker: "BAD",
    company: "Bad Co",
    decision: { dataQuality: "partial" },
    valuationModel: { scenarioRows: [] },
    technicalSetup: {},
    contextMemo: { metadata: {}, framing: {}, businessMachine: {}, quality: { completeness: { accidental: "object" } } },
  };
  assert.throws(
    () => buildSnapshot(input, { analyses: [{ analysis_date: "2026-07-10" }] }, [], { ticker: "BAD", "research-data": "bad.json", "sheet-url": "https://docs.google.com/spreadsheets/d/test" }),
    /Expected a text scalar, received an object/,
  );
});
