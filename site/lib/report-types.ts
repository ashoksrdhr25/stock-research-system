export type ResearchStatus =
  | "complete"
  | "partial"
  | "blocked"
  | "not_started"
  | "supporting"
  | "process_review"
  | "review_required"
  | "watch"
  | "miss"
  | "beat"
  | "guide_up"
  | string;

export type PublicationMode = "full" | "research_only" | "legacy";
export type PublicationPolicyVersion = "deterministic-decision-v1" | "research-only-v1" | "legacy-unqualified";
export type ValuationPolicyStatus = "legacy_relative_unqualified" | "absolute_v13_qualified" | "preprofit_capital_intensive_v1_qualified" | "preprofit_capital_intensive_v2_qualified" | "policy_ineligible" | "legacy_unqualified";
export type RecommendationClass = "buy" | "watch" | "avoid";
export type EvidenceConfidence = "high" | "medium" | "low";
export type TechnicalPosture = "entry_supported" | "wait_for_retest" | "wait_for_reclaim" | "no_technical_entry";
export type TwoXVerdict = "credible" | "bull_case_only" | "not_credible";
export type InvestmentDecisionStatus = "not_issued";
export type PriceRange = [number, number];

export type AnalysisCoverageStatus =
  | "complete"
  | "partial_with_explicit_gaps"
  | "insufficient_disclosure"
  | "not_applicable";
export type AnalysisCoverageMateriality = "material" | "supporting" | "not_material";
export type AnalysisCoverageKey =
  | "financials"
  | "earnings_catalysts"
  | "balance_sheet"
  | "market_landscape"
  | "competition"
  | "game_theory"
  | "social_customer_evidence"
  | "business_drivers"
  | "gtm"
  | "leadership";
export type SparseResearchViewKey = Extract<AnalysisCoverageKey, "gtm" | "leadership">;
export type AnalysisCoverageItem = {
  status: AnalysisCoverageStatus;
  materiality: AnalysisCoverageMateriality;
  rationale: string;
  sourceIds: string[];
  knownOmissions: string[];
  readerImplication: string;
};
export type AnalysisCoverage = Record<AnalysisCoverageKey, AnalysisCoverageItem>;

export type SitePresentation = {
  profile: "library" | "single_ticker_distribution";
  title?: string;
  subtitle?: string;
  downloads?: Array<{
    id: string;
    label: string;
    url: string;
    kind: "audit_workbook" | "driver_workbook" | "management_brief" | "other";
    sha256: string;
  }>;
};

export type ListedInstrument = {
  instrumentId: string;
  ticker: string;
  exchange: string;
  listing: string;
  instrumentType: string;
  tradingCurrency: string;
  underlyingSecurity: string;
  sourceIds: string[];
  primarySourceIds: string[];
};

export type ValuationEntryPolicy = {
  methodVersion: "valuation-entry-v1";
  inputSha256: string;
  requiredExpectedReturn: number;
  maximumLossProbability: number;
  expectedTarget: number;
  baseTarget: number;
  expectedReturnCeiling: number;
  baseNonLossCeiling: number;
  lossProbabilityCeiling: number;
  valuationEntryCeiling: number;
  bindingConstraints: Array<"expected_return" | "base_non_loss" | "loss_probability">;
  expectedReturnAtCeiling: number;
  lossProbabilityAtCeiling: number;
};

export type ActionableEntryPolicy = {
  methodVersion: "valuation-technical-entry-v1";
  valuationMethodVersion: "valuation-entry-v1";
  valuationInputSha256: string;
  valuationEntryCeiling: number;
  technicalBuyRange: PriceRange;
  actionableBuyRange: PriceRange | null;
  bindingConstraint: "technical" | "valuation" | "valuation_and_technical" | "no_overlap";
};

export type Scenario = {
  id?: "bear" | "base" | "bull";
  name: string;
  probability: number | null;
  revenueGrowth: number | null;
  revenue?: number | null;
  ebitdaMargin: number | null;
  operatingIncome?: number | null;
  multiple: number | null;
  equityValue: number | null;
  targetPrice: number | null;
  return: number | null;
  contribution: number | null;
  notes: string;
  dilutedShares?: number | null;
  contextBridgeIds?: string[];
  revenueMultiplier?: number | null;
  grossMarginDelta?: number | null;
  peerYieldQuantile?: "q25" | "q50" | "q75" | null;
  forwardGrossProfitYield?: number | null;
  grossMargin?: number | null;
  grossProfit?: number | null;
  enterpriseValue?: number | null;
  netFundingAdjustment?: number | null;
  baseDilutedShares?: number | null;
  applicableContingentDilutionEffectIds?: string[];
  applicableContingentDilutionEffects?: PreprofitContingentDilutionEffect[];
  incrementalContingentShares?: number | null;
  dilutionFactor?: number | null;
  preContingentTargetPrice?: number | null;
  commonValuePoolAdjustmentBeforeConvertibleClaims?: number | null;
  commonValuePoolBeforeConvertibleClaims?: number | null;
  incrementalConvertibleShares?: number | null;
  postConversionShares?: number | null;
  convertibleDilutionFactor?: number | null;
  capitalClaimSettlements?: ControlledCapitalClaimSettlement[];
  contingentDilutionFactor?: number | null;
};

export type PreprofitCapitalIntensivePolicyIdentity = {
  policySetVersion: "valuation-policy-set-v2";
  policyId: "preprofit_capital_intensive_peer_forward_gp";
  schemaVersion: "scenario-policy-v4";
  methodVersion: "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1";
  inputSha256: string;
  targetInputSha256: string;
  targetBlockSha256: string;
  scenarioPolicySha256: string;
  status: "selected";
};

export type ControlledCapitalClaimsPolicyIdentity = {
  policySetVersion: "valuation-policy-set-v3";
  policyId: "preprofit_capital_intensive_peer_forward_gp";
  schemaVersion: "scenario-policy-v5";
  methodVersion: "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2";
  inputSha256: string;
  targetInputSha256: string;
  targetBlockSha256: string;
  scenarioPolicySha256: string;
  status: "selected";
};

export type PreprofitEvidenceAnchor = {
  value: number;
  basis: string;
  unit: string;
  sourceIds: string[];
  primarySourceIds: string[];
  periodStartDate?: string;
  periodEndDate?: string;
  balanceSheetDate?: string;
  horizonEndDate?: string;
  observedAt?: string;
  consensusSnapshotId?: string;
};

export type PreprofitContingentDilutionEffect = {
  effectId: string;
  claimId: string;
  linkedEconomicEffectId: string;
  scenarioIds: Array<"bear" | "base" | "bull">;
  incrementalShares: number;
  milestoneDescription: string;
  sourceIds: string[];
  primarySourceIds: string[];
};

export type PreprofitOrdinaryDilutiveClaim = {
  claimId: string;
  claimType:
    | "restricted_stock_units"
    | "performance_share_units_maximum"
    | "employee_options_gross"
    | "noncontingent_warrants_gross"
    | "other_equity_settled_gross";
  incrementalShares: number;
  basis: "gross_point_in_time_listed_security_equivalent_claim";
  sourceIds: string[];
  primarySourceIds: string[];
};

export type PreprofitShareCountBasis = {
  schemaVersion: "point-in-time-share-count-v1";
  shareCountDate: string;
  unit: "listed_security_equivalent_millions";
  ordinaryDilutionDisposition: "complete_with_claims" | "complete_no_claims";
  basicSharesOutstanding: {
    value: number;
    basis: "point_in_time_basic_shares_outstanding";
    sourceIds: string[];
    primarySourceIds: string[];
  };
  ordinaryDilutiveClaims: PreprofitOrdinaryDilutiveClaim[];
  coverage: {
    status: "complete";
    basis: "issuer_disclosed_equity_claim_universe";
    sourceIds: string[];
    primarySourceIds: string[];
  };
};

export type PreprofitPeerYieldObservation = {
  peerId: string;
  ticker: string;
  ultimateParentId: string;
  equityValueLocalCurrencyMillions: number;
  enterpriseValueLocalCurrencyMillions: number;
  forwardRevenueLocalCurrencyMillions: number;
  forwardGrossMargin: number;
  forwardGrossProfitLocalCurrencyMillions: number;
  forwardGrossProfitYield: number;
};

export type PreprofitCapitalIntensiveTargetScenario = {
  id: "bear" | "base" | "bull";
  probability: number;
  revenueMultiplier: number;
  grossMarginDelta: number;
  peerYieldQuantile: "q25" | "q50" | "q75";
  forwardGrossProfitYield: number;
  revenue: number;
  grossMargin: number;
  grossProfit: number;
  enterpriseValue: number;
  netFundingAdjustment: number;
  equityValue: number;
  baseDilutedShares: number;
  applicableContingentDilutionEffectIds: string[];
  applicableContingentDilutionEffects: PreprofitContingentDilutionEffect[];
  incrementalContingentShares: number;
  dilutedShares: number;
  dilutionFactor: number;
  preContingentTargetPrice: number;
  targetPrice: number;
};

export type PreprofitCapitalIntensiveScenario = PreprofitCapitalIntensiveTargetScenario & {
  return: number;
};

export type PreprofitCapitalIntensiveFundingBridge = {
  cashAndEquivalentsUsdMillions: number;
  totalDebtUsdMillions: number;
  convertibleDebtIncludedInTotalDebtUsdMillions: number;
  leaseLiabilitiesUsdMillions: number;
  preferredEquityUsdMillions: number;
  nonControllingInterestsUsdMillions: number;
  debtLikeClaimsUsdMillions: number;
  ltmOperatingCashFlowUsdMillions: number;
  annualizedLtmOperatingCashFlowUsdMillions: number;
  forwardCumulativeOperatingCashFlowUsdMillions: number;
  selectedOperatingCashFlowUsdMillions: number;
  ltmCashCapexUsdMillions: number;
  annualizedLtmCashCapexUsdMillions: number;
  forwardCumulativeCashCapexUsdMillions: number;
  selectedCashCapexUsdMillions: number;
  netFundingAdjustmentUsdMillions: number;
};

export type PreprofitCapitalIntensiveScenarioPolicy = {
  schemaVersion: "scenario-policy-v4";
  policyId: "preprofit_capital_intensive_peer_forward_gp";
  methodVersion: "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1";
  ticker: string;
  instrumentId: string;
  asOfDate: string;
  horizonMonths: 18;
  forecastMode: "preprofit_capital_intensive_peer_forward_gp";
  valuationDataQuality: "complete";
  inputSha256: string;
  targetInputSha256: string;
  targetBlockSha256: string;
  inputs: {
    schemaVersion: "scenario-policy-input-v4";
    policyId: "preprofit_capital_intensive_peer_forward_gp";
    forecastMode: "preprofit_capital_intensive_peer_forward_gp";
    targetInputs: {
      ticker: string;
      instrumentId: string;
      issuerIdentity: {
        ultimateParentId: string;
        sourceIds: string[];
        primarySourceIds: string[];
      };
      asOfDate: string;
      horizonMonths: 18;
      valuationCurrency: string;
      predecessorPolicyAttempts: Array<{
        policyId: string;
        methodVersion: string;
        status: "ineligible";
        reasonCodes: string[];
        sourceIds: string[];
      }>;
      anchors: Record<string, PreprofitEvidenceAnchor>;
      shareCountBasis: PreprofitShareCountBasis;
      peerSet: {
        schemaVersion: "predeclared-peer-set-v1";
        selection: {
          peerSetId: string;
          archetypeCode: string;
          selectionRuleVersion: "capital-intensive-pure-play-peer-selection-v1";
          frozenAt: string;
          selectedPeerIds: string[];
          sourceIds: string[];
        };
        selectionSha256: string;
        observationsFrozenAt: string;
        observations: Array<Record<string, unknown>>;
      };
      contingentDilutionEffects: PreprofitContingentDilutionEffect[];
    };
    marketComparison: { currentPrice: PreprofitEvidenceAnchor };
  };
  probabilityPolicy: { bear: number; base: number; bull: number };
  sensitivityPolicy: Record<"bear" | "base" | "bull", { revenueMultiplier: number; grossMarginDelta: number; peerYieldQuantile: "q25" | "q50" | "q75" }>;
  derived: Record<string, unknown>;
  targetBlock: {
    schemaVersion: "preprofit-capital-intensive-target-block-v1";
    policyId: "preprofit_capital_intensive_peer_forward_gp";
    ticker: string;
    instrumentId: string;
    asOfDate: string;
    horizonMonths: 18;
    targetInputSha256: string;
    probabilityPolicy: { bear: number; base: number; bull: number };
    sensitivityPolicy: Record<"bear" | "base" | "bull", { revenueMultiplier: number; grossMarginDelta: number; peerYieldQuantile: "q25" | "q50" | "q75" }>;
    derived: {
      ltmGrossMargin: number;
      capitalIntensity: number;
      forwardRevenueToLtm: number;
      peerCount: number;
      basicSharesOutstanding: number;
      ordinaryDilutiveShares: number;
      baseDilutedShares: number;
      absoluteValuationIdentity: string;
      [key: string]: unknown;
    };
    fundingBridge: PreprofitCapitalIntensiveFundingBridge;
    peerYieldDistribution: {
      quantileMethod: "nearest-rank";
      peerCount: number;
      observations: PreprofitPeerYieldObservation[];
      q25: number;
      q50: number;
      q75: number;
      scenarioYield: { bear: number; base: number; bull: number };
    };
    scenarios: PreprofitCapitalIntensiveTargetScenario[];
  };
  scenarios: PreprofitCapitalIntensiveScenario[];
  scenarioPolicySha256: string;
};

export type ControlledCapitalClaim = {
  claimId: string;
  claimType: "convertible_debt" | "convertible_preferred" | "nonconvertible_preferred";
  includedInAnchor: "totalDebt" | "preferredEquity";
  anchorValue: number;
  seniorClaimValue: number;
  maximumConversionShares: number;
  payoffModel: "holder_max_senior_or_conversion" | "fixed_senior_claim";
  conversionShareBasis: "maximum_contractual_listed_security_equivalent_shares" | "not_applicable";
  offsetDisposition: "none" | "excluded_conservative" | "not_applicable";
  horizonCashDistributions: number;
  distributionTreatment: "none" | "included_in_forward_operating_cash_flow" | "additional_funding_outflow";
  sourceIds: string[];
  primarySourceIds: string[];
};

export type ControlledCapitalClaimBasis = {
  schemaVersion: "controlled-capital-claims-v1";
  claimDate: string;
  currency: string;
  coverage: {
    status: "complete";
    basis: "issuer_disclosed_convertible_and_preferred_claim_universe";
    sourceIds: string[];
    primarySourceIds: string[];
  };
  claims: ControlledCapitalClaim[];
};

export type ControlledCapitalClaimSettlement = {
  claimId: string;
  claimType: "convertible_debt" | "convertible_preferred";
  settlement: "senior_claim" | "as_converted";
  conversionThreshold: number;
  seniorClaimValue: number;
  maximumConversionShares: number;
  economicClaimValue: number;
};

export type ControlledCapitalClaimsPeerObservation = PreprofitPeerYieldObservation & {
  basicSharesOutstanding: number;
  ordinaryDilutiveShares: number;
  baseDilutedShares: number;
  straightDebtLocalCurrencyMillions: number;
  leaseLiabilitiesLocalCurrencyMillions: number;
  nonControllingInterestsLocalCurrencyMillions: number;
  fixedPreferredClaimsLocalCurrencyMillions: number;
  convertibleCapitalClaimValues: ControlledCapitalClaimSettlement[];
  convertibleCapitalClaimValueLocalCurrencyMillions: number;
  cashAndEquivalentsLocalCurrencyMillions: number;
};

export type ControlledCapitalClaimsFundingBridge = {
  cashAndEquivalentsUsdMillions: number;
  totalDebtUsdMillions: number;
  convertibleDebtIncludedInTotalDebtUsdMillions: number;
  straightDebtUsdMillions: number;
  leaseLiabilitiesUsdMillions: number;
  preferredEquityAnchorUsdMillions: number;
  fixedPreferredClaimsUsdMillions: number;
  nonControllingInterestsUsdMillions: number;
  claimsBeforeConvertibleSettlementUsdMillions: number;
  additionalCapitalClaimDistributionsUsdMillions: number;
  ltmOperatingCashFlowUsdMillions: number;
  annualizedLtmOperatingCashFlowUsdMillions: number;
  forwardCumulativeOperatingCashFlowUsdMillions: number;
  selectedOperatingCashFlowUsdMillions: number;
  ltmCashCapexUsdMillions: number;
  annualizedLtmCashCapexUsdMillions: number;
  forwardCumulativeCashCapexUsdMillions: number;
  selectedCashCapexUsdMillions: number;
  commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions: number;
};

export type ControlledCapitalClaimsTargetScenario = {
  id: "bear" | "base" | "bull";
  probability: number;
  revenueMultiplier: number;
  grossMarginDelta: number;
  peerYieldQuantile: "q25" | "q50" | "q75";
  forwardGrossProfitYield: number;
  revenue: number;
  grossMargin: number;
  grossProfit: number;
  enterpriseValue: number;
  commonValuePoolAdjustmentBeforeConvertibleClaims: number;
  commonValuePoolBeforeConvertibleClaims: number;
  baseDilutedShares: number;
  incrementalConvertibleShares: number;
  postConversionShares: number;
  convertibleDilutionFactor: number;
  capitalClaimSettlements: ControlledCapitalClaimSettlement[];
  preContingentTargetPrice: number;
  applicableContingentDilutionEffectIds: string[];
  applicableContingentDilutionEffects: PreprofitContingentDilutionEffect[];
  incrementalContingentShares: number;
  dilutedShares: number;
  contingentDilutionFactor: number;
  dilutionFactor: number;
  targetPrice: number;
};

export type ControlledCapitalClaimsScenarioPolicy = {
  schemaVersion: "scenario-policy-v5";
  policyId: "preprofit_capital_intensive_peer_forward_gp";
  methodVersion: "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2";
  ticker: string;
  instrumentId: string;
  asOfDate: string;
  horizonMonths: 18;
  forecastMode: "preprofit_capital_intensive_peer_forward_gp";
  valuationDataQuality: "complete";
  inputSha256: string;
  targetInputSha256: string;
  targetBlockSha256: string;
  inputs: {
    schemaVersion: "scenario-policy-input-v5";
    policyId: "preprofit_capital_intensive_peer_forward_gp";
    forecastMode: "preprofit_capital_intensive_peer_forward_gp";
    targetInputs: {
      ticker: string;
      instrumentId: string;
      issuerIdentity: { ultimateParentId: string; sourceIds: string[]; primarySourceIds: string[] };
      asOfDate: string;
      horizonMonths: 18;
      valuationCurrency: "USD";
      predecessorPolicyAttempts: Array<{ policyId: string; methodVersion: string; status: "ineligible"; reasonCodes: string[]; sourceIds: string[] }>;
      anchors: Record<string, PreprofitEvidenceAnchor>;
      shareCountBasis: PreprofitShareCountBasis;
      capitalClaimBasis: ControlledCapitalClaimBasis;
      peerSet: {
        schemaVersion: "predeclared-peer-set-v2";
        selection: {
          peerSetId: string;
          archetypeCode: string;
          selectionRuleVersion: "capital-intensive-pure-play-peer-selection-v1";
          frozenAt: string;
          selectedPeerIds: string[];
          sourceIds: string[];
        };
        selectionSha256: string;
        observationsFrozenAt: string;
        observations: Array<Record<string, unknown> & { shareCountBasis: PreprofitShareCountBasis; capitalClaimBasis: ControlledCapitalClaimBasis }>;
      };
      contingentDilutionEffects: PreprofitContingentDilutionEffect[];
    };
    marketComparison: { currentPrice: PreprofitEvidenceAnchor };
  };
  probabilityPolicy: { bear: number; base: number; bull: number };
  sensitivityPolicy: Record<"bear" | "base" | "bull", { revenueMultiplier: number; grossMarginDelta: number; peerYieldQuantile: "q25" | "q50" | "q75" }>;
  derived: Record<string, unknown>;
  targetBlock: {
    schemaVersion: "preprofit-capital-intensive-target-block-v2";
    policyId: "preprofit_capital_intensive_peer_forward_gp";
    ticker: string;
    instrumentId: string;
    asOfDate: string;
    horizonMonths: 18;
    targetInputSha256: string;
    probabilityPolicy: { bear: number; base: number; bull: number };
    sensitivityPolicy: Record<"bear" | "base" | "bull", { revenueMultiplier: number; grossMarginDelta: number; peerYieldQuantile: "q25" | "q50" | "q75" }>;
    derived: {
      ltmGrossMargin: number;
      capitalIntensity: number;
      forwardRevenueToLtm: number;
      peerCount: number;
      basicSharesOutstanding: number;
      ordinaryDilutiveShares: number;
      baseDilutedShares: number;
      absoluteValuationIdentity: string;
    };
    fundingBridge: ControlledCapitalClaimsFundingBridge;
    peerYieldDistribution: {
      quantileMethod: "nearest-rank";
      peerCount: number;
      observations: ControlledCapitalClaimsPeerObservation[];
      q25: number;
      q50: number;
      q75: number;
      scenarioYield: { bear: number; base: number; bull: number };
    };
    scenarios: ControlledCapitalClaimsTargetScenario[];
  };
  scenarios: Array<ControlledCapitalClaimsTargetScenario & { return: number }>;
  scenarioPolicySha256: string;
};

export type ContextNarrativeBlock = {
  kind: "fact" | "interpretation" | "open_question";
  text: string;
  sourceIds: string[];
};

export type ContextEra = {
  id: string;
  order: number;
  period: string;
  title: string;
  tension: string;
  decision: string;
  consequence: string;
  capabilityBuilt: string;
  legacyToday: string;
  investmentReadThrough: string;
  narrativeBlocks: ContextNarrativeBlock[];
  sourceIds: string[];
};

export type ContextBusinessMachine = {
  customerPromise: string;
  valueChainPosition: string;
  revenueEngine: string;
  costEngine: string;
  reinvestmentLoop: string;
  bottlenecks: string[];
  stakeholderIncentives: string[];
  sourceIds: string[];
  valueChainSteps?: Array<{
    stage: string;
    role: string;
    economics: string;
    sourceIds: string[];
  }>;
};

export type ContextPowerFormation = {
  id: string;
  capabilityOrConstraint: string;
  formedInEra: string;
  mechanism: string;
  evidence: string;
  erosionRisk: string;
  sourceIds: string[];
  confidence: string;
};

export type ContextCounterfactual = {
  id: string;
  event: string;
  actualChoice: string;
  alternative: string;
  consequence: string;
  lesson: string;
  sourceIds: string[];
  confidence: string;
};

export type ContextCurrentChapter = {
  title: string;
  whatIsNew: string;
  whatRhymes: string;
  evidenceWindow: string;
  sourceIds: string[];
  confidence: string;
};

export type ContextQuestion = {
  question: string;
  whyItMatters: string;
  reviewTrigger: string;
  sourceIds: string[];
};

export type ContextMemo = {
  metadata: {
    ticker: string;
    company: string;
    asOfDate: string;
    generatedAt: string;
    scope: string;
    readingMinutes: number | null;
    decisionQuestion: string;
    horizon: string;
  };
  framing: {
    centralQuestion: string;
    oneSentenceArc: string;
    whyNow: string;
    readerPrerequisites: string[];
  };
  eras: ContextEra[];
  businessMachine: ContextBusinessMachine;
  powerFormation: ContextPowerFormation[];
  mistakesAndCounterfactuals: ContextCounterfactual[];
  currentChapter: ContextCurrentChapter;
  unresolvedQuestions: ContextQuestion[];
  whatHistoryChanges?: string[];
  whatHistoryDoesNotChange?: string[];
  quality?: {
    status?: string;
    completeness?: string;
    limitations?: string[];
  };
};

export type ContextClaim = {
  claimId: string;
  claim: string;
  class: string;
  epistemicStatus: "observed" | "inferred" | "hypothesis" | string;
  direction: "supports" | "challenges" | "conditional" | string;
  horizon: string;
  sourceIds: string[];
  primarySourceIds: string[];
  counterEvidence: string;
  falsifier: string;
  confidence: string;
  reviewTrigger: string;
};

export type ContextBridge = {
  bridgeId: string;
  claimId: string;
  destination: "model" | "memo" | string;
  target: string;
  scenario: string | null;
  baselineValue: string | number | null;
  proposedValue: string | number | null;
  unit: string;
  status: "supporting_only" | "proposed" | "applied" | "rejected" | string;
  mechanism: string;
  rationale: string;
  confidence: string;
  lastReviewed: string;
  counterEvidence: string;
  falsifier: string;
  doubleCountGroup: string;
};

export type DecisionContextBridgeTarget = "thesis" | "catalyst" | "risk" | "invalidation" | "way_to_be_wrong";

export type DecisionContextBridgeIds = Partial<Record<DecisionContextBridgeTarget, string[]>>;

export type BusinessDriver = {
  driverId: string;
  category: "self_serve" | "sales_capacity" | "product" | "deployment" | string;
  label: string;
  mechanism: string;
  evidenceClass: string;
  baseAssumption: string;
  sensitivity: string;
  investmentImplication: string;
  sourceIds: string[];
  contextClaimIds: string[];
  decisionBridgeIds: string[];
};

export type BusinessDriverKpi = {
  metricId: string;
  label: string;
  period: string;
  value: number;
  endPeriod?: string;
  endValue?: number;
  unit: string;
  evidenceClass: string;
  formula: string;
  interpretation: string;
  sourceIds: string[];
};

export type BusinessDriverKpiSection = {
  sectionId: string;
  title: string;
  summary: string;
  driverIds: string[];
  metrics: BusinessDriverKpi[];
};

export type BusinessDriverBacktest = {
  methodVersion: "forecast-holdout-v1";
  cutoffDate: string;
  forecastPeriod: string;
  status: "promising_with_material_limitations" | "failed" | "insufficient_evidence";
  verdict: string;
  reconstruction: string;
  unit: "$mm" | string;
  forecastSourceIds: string[];
  actualSourceIds: string[];
  rows: Array<{
    metricId: string;
    label: string;
    forecast: number;
    actual: number;
    error: number;
    errorPct: number;
    method: string;
    sourceIds: string[];
  }>;
  metrics: {
    totalForecast: number;
    totalActual: number;
    totalErrorPct: number;
    componentWape: number;
    subscriptionGtmForecast: number;
    subscriptionGtmActual: number;
    subscriptionGtmErrorPct: number;
  };
  leakageControls: string[];
  caveats: string[];
};

export type BusinessDriverIntegratedTakeaway = {
  takeawayId: string;
  headline: string;
  finding: string;
  investmentImplication: string;
  evidenceClass: string;
  driverIds: string[];
  contextClaimIds: string[];
  decisionBridgeIds: string[];
  sourceIds: string[];
};

export type BusinessDriversModelV1 = {
  modelVersion: "business-drivers-v1";
  driverDetailVersion?: "driver-detail-v2";
  modelSha256: string;
  modelAsOfDate: string;
  decisionAsOfDate: string;
  modelStatus: string;
  dataQuality: "complete" | "partial" | "blocked";
  headline: string;
  summary: string;
  evidenceBoundary: string;
  decisionIntegration: {
    status: "supplemental_not_incorporated" | "reconciled_input";
    explanation: string;
    nextAction: string;
  };
  forecastPeriods: string[];
  revenueForecast: {
    unit: "$mm" | string;
    rows: Array<{
      metricId: string;
      driverId: string;
      label: string;
      values: number[];
      evidenceClass: string;
      sourceIds: string[];
    }>;
  };
  solutionVerticals: {
    unit: "$mm" | string;
    rows: Array<{
      metricId: string;
      driverId: string;
      label: string;
      values: number[];
      evidenceClass: string;
      sourceIds: string[];
    }>;
  };
  unitEconomics: {
    period: string;
    metrics: Array<{
      metricId: string;
      label: string;
      value: number;
      unit: string;
      evidenceClass: string;
      interpretation: string;
    }>;
    benchmarks: Array<{
      label: string;
      value: number;
      unit: string;
      comparison: string;
      sourceIds: string[];
    }>;
    allocationSensitivity: Array<{
      allocation: number;
      ltvCac: number;
      paybackMonths: number;
    }>;
  };
  scenarios: Array<{
    id: "bear" | "base" | "bull";
    revenueFY27: number;
    revenueFY31: number;
    cagrFY26ToFY31: number;
    cacFY27: number;
    ltvCacFY27: number;
    productiveRepsFY27: number;
    bookingsPerRepFY27: number;
    interpretation: string;
  }>;
  driverKpiSections?: BusinessDriverKpiSection[];
  backtest?: BusinessDriverBacktest;
  integratedTakeaways?: BusinessDriverIntegratedTakeaway[];
  drivers: BusinessDriver[];
  monitoring: Array<{
    itemId: string;
    observable: string;
    threshold: string;
    investmentImpact: string;
    driverIds: string[];
    sourceIds: string[];
  }>;
  checks: Array<{
    check: string;
    status: "OK" | "REVIEW" | string;
    detail: string;
  }>;
};

export type BusinessDriverEvidenceClass =
  | "reported"
  | "derived"
  | "assumption"
  | "backsolve"
  | "allocation"
  | "proxy"
  | "scenario";

export type BusinessDriverLens =
  | "demand"
  | "capacity"
  | "product"
  | "deployment_margin"
  | "unit_economics";

export type BusinessDriversModelV2 = {
  modelVersion: "business-drivers-v2";
  modelSha256: string;
  economicModelSha256?: string;
  deliveryBindingSha256?: string;
  deliveryBinding?: {
    economicModelSha256: string;
    spreadsheetId: string;
    googleSheetUrl: string;
    verifiedAt: string;
    readbackSha256: string;
    sourceWorkbookSha256?: string;
  };
  googleSheetUrl?: string;
  modelAsOfDate: string;
  decisionAsOfDate: string;
  modelStatus: string;
  dataQuality: "complete" | "partial" | "blocked";
  headline: string;
  summary: string;
  evidenceBoundary: string;
  archetype: {
    primary: string;
    secondary: string[];
    rationale: string;
  };
  forecastPeriods: string[];
  decisionIntegration: {
    status: "supplemental_not_incorporated" | "reconciled_input";
    explanation: string;
    nextAction: string;
    informs: string[];
    doesNotChange: string[];
    inputBindings: Array<{
      role: "top_line" | "profitability";
      driverMetricId: string;
      driverPeriod: string;
      driverValue: number;
      valuationPath: string;
      valuationValue: number;
      unit: string;
    }>;
  };
  modules: Array<{
    moduleId: string;
    lens: BusinessDriverLens;
    label: string;
    status: "modeled" | "not_applicable" | "insufficient_disclosure";
    rationale: string;
    driverIds: string[];
    kpiIds: string[];
    sourceIds: string[];
  }>;
  drivers: Array<{
    driverId: string;
    moduleId: string;
    label: string;
    mechanism: string;
    evidenceClass: BusinessDriverEvidenceClass;
    baseAssumption: string;
    sensitivity: string;
    investmentImplication: string;
    sourceIds: string[];
    contextClaimIds: string[];
    decisionBridgeIds: string[];
  }>;
  kpis: Array<{
    metricId: string;
    moduleId: string;
    label: string;
    period: string;
    value: number;
    unit: string;
    evidenceClass: BusinessDriverEvidenceClass;
    formula: string;
    interpretation: string;
    definition?: string;
    benchmarkComparability?: string;
    sourceIds: string[];
  }>;
  forecastSeries: Array<{
    metricId: string;
    label: string;
    unit: string;
    values: number[];
    evidenceClass: BusinessDriverEvidenceClass;
    sourceIds: string[];
    aggregationRole: "primary" | "component" | "allocation" | "transfer";
    decisionRole?: "top_line" | "profitability";
    reconciliationGroupId?: string;
  }>;
  reconciliations: Array<{
    groupId: string;
    parentMetricId?: string;
    componentMetricIds?: string[];
    relationship: "sum_to_parent" | "non_additive_allocation" | "transfer";
    transferMetricId?: string;
    sourceMetricId?: string;
    destinationMetricId?: string;
    netZero?: true;
    tolerance: number;
  }>;
  scenarios: Array<{
    id: "bear" | "base" | "bull";
    probability?: number;
    outputs: Array<{ metricId: string; period: string; value: number }>;
    interpretation: string;
  }>;
  sensitivities: Array<{
    sensitivityId: string;
    label: string;
    change: string;
    impact: string;
    driverIds: string[];
    sourceIds: string[];
  }>;
  monitoring: Array<{
    itemId: string;
    observable: string;
    threshold: string;
    investmentImpact: string;
    driverIds: string[];
    sourceIds: string[];
  }>;
  holdout: {
    disposition: "archived_ex_ante" | "reconstructed_point_in_time" | "prospective_pending" | "not_applicable";
    vintageId: string;
    cutoffDate?: string;
    frozenAt?: string;
    forecastArtifactSha256?: string;
    validationClaim: string;
    unit?: string;
    forecastSourceIds: string[];
    actualSourceIds: string[];
    rows: Array<{
      metricId: string;
      label: string;
      forecast: number;
      actual: number;
      error: number;
      errorPct: number;
      forecastSourceIds: string[];
      actualSourceIds: string[];
    }>;
    metrics?: {
      totalForecast: number;
      totalActual: number;
      totalErrorPct: number;
      componentWape: number;
      offsettingErrorGap: number;
    } | null;
    caveats: string[];
  };
  integratedTakeaways: BusinessDriverIntegratedTakeaway[];
  investmentHandoff: {
    headlineMetrics: Array<{
      metricId: string;
      label: string;
      value: number;
      unit: string;
      period: string;
      interpretation: string;
    }>;
    boundary: {
      headline: string;
      detail: string;
      investmentImplication: string;
      sourceIds: string[];
      driverIds: string[];
      contextClaimIds: string[];
      decisionBridgeIds: string[];
    };
  };
  checks: Array<{ check: string; status: "OK" | "REVIEW" | string; detail: string }>;
};

export type BusinessDriversModel = BusinessDriversModelV1 | BusinessDriversModelV2;

export type GtmMarketView = {
  version: "gtm-market-v1";
  asOfDate: string;
  dataQuality: "complete" | "partial" | "blocked";
  headline: string;
  summary: string;
  evidenceBoundary: string;
  customerSegments: Array<{
    segmentId: string;
    label: string;
    definition: string;
    needs: string[];
    economicProfile: string;
    buyingMotion: string;
    sourceIds: string[];
    contextClaimIds: string[];
    businessDriverIds: string[];
  }>;
  userSegments: Array<{
    userSegmentId: string;
    label: string;
    jobToBeDone: string;
    adoptionTrigger: string;
    usagePattern: string;
    influence: "user" | "champion" | "admin" | "decision_influencer";
    segmentIds: string[];
    sourceIds: string[];
    contextClaimIds: string[];
    businessDriverIds: string[];
  }>;
  buyerProfiles: Array<{
    buyerId: string;
    label: string;
    role: string;
    budgetOwnership: "owns" | "influences" | "none";
    priorities: string[];
    objections: string[];
    purchaseCriteria: string[];
    approvalPath: string;
    segmentIds: string[];
    sourceIds: string[];
    contextClaimIds: string[];
    businessDriverIds: string[];
  }>;
  motions: Array<{
    motionId: string;
    label: string;
    entryPoint: string;
    conversionPath: string;
    salesAssistance: string;
    pricingPackaging: string;
    successMeasure: string;
    segmentIds: string[];
    userSegmentIds: string[];
    buyerIds: string[];
    businessDriverIds: string[];
    sourceIds: string[];
  }>;
  marketResearch: {
    categoryDefinition: string;
    sizingStatus: "reported" | "triangulated" | "not_estimated";
    sizing: Array<{
      sizingId: string;
      label: string;
      value: number;
      unit: string;
      period: string;
      method: string;
      evidenceClass: "reported" | "derived" | "proxy";
      sourceIds: string[];
    }>;
    categoryDynamics: Array<{
      dynamicId: string;
      observation: string;
      implication: string;
      sourceIds: string[];
    }>;
    sourceIds: string[];
  };
  competitiveAlternatives: Array<{
    alternativeId: string;
    label: string;
    type: "direct" | "suite" | "internal" | "status_quo" | "other";
    segmentIds: string[];
    whyChosen: string;
    companyAdvantage: string;
    companyWeakness: string;
    monitor: string;
    sourceIds: string[];
  }>;
  sentiment: {
    asOfDate: string;
    methodology: string;
    sampleDescription: string;
    limitations: string[];
    observations: Array<{
      signalId: string;
      channel: string;
      cohort: string;
      signal: string;
      direction: "positive" | "negative" | "mixed" | "neutral";
      weight: "high" | "medium" | "low";
      sourceIds: string[];
    }>;
  };
  integratedTakeaways: Array<{
    takeawayId: string;
    headline: string;
    finding: string;
    investmentImplication: string;
    segmentIds: string[];
    userSegmentIds: string[];
    buyerIds: string[];
    motionIds: string[];
    contextClaimIds: string[];
    businessDriverIds: string[];
    decisionBridgeIds: string[];
    sourceIds: string[];
  }>;
  monitoring: Array<{
    itemId: string;
    observable: string;
    threshold: string;
    investmentImpact: string;
    takeawayIds: string[];
    sourceIds: string[];
  }>;
  checks: Array<{ check: string; status: "OK" | string; detail: string }>;
};

export type LeadershipExecutionView = {
  version: "leadership-execution-v1";
  asOfDate: string;
  dataQuality: "complete" | "partial" | "blocked";
  headline: string;
  summary: string;
  evidenceBoundary: string;
  executives: Array<{
    executiveId: string;
    name: string;
    role: string;
    roleStartDate: string;
    roleDateBasis: "effective" | "announcement" | "public_verification";
    mandate: string;
    sourceIds: string[];
  }>;
  challenges: Array<{
    challengeId: string;
    label: string;
    whyItMatters: string;
    requiredCapabilities: string[];
    contextClaimIds: string[];
    businessDriverIds: string[];
    gtmTakeawayIds: string[];
    decisionBridgeIds: string[];
  }>;
  proofPoints: Array<{
    proofPointId: string;
    executiveIds: string[];
    challengeIds: string[];
    period: string;
    action: string;
    outcome: string;
    evidenceClass: "reported" | "derived" | "inferred";
    counterEvidence: string;
    sourceIds: string[];
  }>;
  assessments: Array<{
    challengeId: string;
    read: "proven" | "credible_but_unproven" | "mixed" | "unproven" | "concern";
    confidence: "high" | "medium" | "low";
    reasoning: string;
    proofPointIds: string[];
    risk: string;
    monitoringId: string;
  }>;
  teamDesign: {
    decisionRights: string;
    successionDepth: string;
    incentiveAlignment: string;
    sourceIds: string[];
  };
  monitoring: Array<{
    itemId: string;
    observable: string;
    threshold: string;
    executionReadThrough: string;
    challengeIds: string[];
    sourceIds: string[];
  }>;
  checks: Array<{ check: string; status: "OK" | string; detail: string }>;
};

export type ExecutiveSummaryView = {
  version: "executive-summary-v1" | "executive-summary-v2";
  asOfDate: string;
  decisionFieldPaths: Array<
    | "/decision/recommendationClass"
    | "/decision/technicalPosture"
    | "/decision/twoXVerdict"
    | "/decision/expectedReturn"
    | "/decision/lossProbability"
    | "/decision/valuationEntryCeiling"
    | "/decision/investmentDecisionStatus"
    | "/decision/evidenceConfidence"
    | "/decision/currentPrice"
    | "/decision/valuationStatusExplanation"
    | "/decision/valuationUnlockCondition"
    | "/decision/falsifier"
  >;
  contextClaimIds: string[];
  businessTakeawayIds: string[];
  gtmTakeawayIds: string[];
  leadershipChallengeIds: string[];
  watchReferences: Array<{
    kind: "business_monitoring" | "gtm_monitoring" | "leadership_monitoring";
    id: string;
  }>;
};

export type MarketLane = {
  category: string;
  definition: string;
  pengRole: string;
  competitors: string;
  winnerPattern: string;
  winningFactors: string;
  customers: string;
  profitPool: string;
  sourceIds: string;
  implication: string;
};

export type StockResearchSnapshot = {
  schemaVersion: string;
  publication: {
    mode: PublicationMode;
    policyVersion: PublicationPolicyVersion;
    valuationPolicyStatus: ValuationPolicyStatus;
    strongBuyAuthorized: false;
  };
  analysisCoverage?: AnalysisCoverage;
  sitePresentation?: SitePresentation;
  listedInstrument?: ListedInstrument;
  identity: {
    ticker: string;
    company: string;
    analysisDate: string;
    benchmark: string;
    question: string;
  };
  decision: {
    /** Legacy-only prose. Full reports use recommendationClass. */
    recommendation?: string;
    /** Optional explanation of a full report's controlled rating. */
    recommendationExplanation?: string;
    conviction?: string;
    investmentDecisionStatus?: InvestmentDecisionStatus;
    recommendationClass?: RecommendationClass | null;
    instrumentId?: string;
    evidenceConfidence?: EvidenceConfidence;
    valuationDataQuality?: "complete" | "partial" | "blocked";
    technicalPosture?: TechnicalPosture;
    twoXVerdict?: TwoXVerdict | null;
    currentPrice?: number;
    expectedReturn?: number | null;
    lossProbability?: number | null;
    twoXRequiredPrice?: number | null;
    valuationEntryCeiling?: number | null;
    technicalBuyRange?: PriceRange;
    actionableBuyRange?: PriceRange | null;
    buyRange?: PriceRange | null;
    entryPolicy?: ActionableEntryPolicy | null;
    scenarios?: Array<{
      scenarioId: "BEAR" | "BASE" | "BULL";
      probability: number;
      targetPrice: number;
    }>;
    distanceToBuy?: {
      referencePrice: number;
      dollarGap: number;
      percentGap: number;
    } | null;
    valuationStatusExplanation?: string;
    valuationUnlockCondition?: string;
    vehicle: string;
    setupBuyRange: string;
    maxPositionSize: string;
    timeHorizon: string;
    nextReview: string;
    thesis: string;
    bullCase: string;
    baseCase: string;
    bearCase: string;
    confirmationTriggers: string;
    invalidationTriggers: string;
    primaryWayToBeWrong: string;
    primaryDownside?: string;
    falsifier?: string;
    dataQuality: string;
    contextBridgeIds?: DecisionContextBridgeIds;
  };
  headlineMetrics: {
    valuationPrice: number | null;
    valuationPriceAsOf: string;
    technicalPrice: number | null;
    technicalPriceAsOf: string;
    baseTarget: number | null;
    bullTarget: number | null;
    twoXRequired: number | null;
    expectedReturn: number | null;
    probabilityOfLoss: number | null;
    twoXGatePasses: boolean | null;
  };
  marketLandscape: {
    lanes: MarketLane[];
    historicalWinners: Array<{
      archetype: string;
      period: string;
      category: string;
      winnerPattern: string;
      winningFactors: string;
      loserPattern: string;
      implication: string;
      sourceIds: string;
      confidence: string;
      notes: string;
    }>;
  };
  financials: {
    periods: string[];
    rows: Array<{
      metric: string;
      values: Array<number | null>;
      sourceIds: string;
      notes: string;
    }>;
  };
  earnings: {
    rows: Array<{
      period: string;
      date: string;
      revenue: number | null;
      revenueGrowth: number | null;
      grossMargin: number | null;
      adjustedEbitda: number | null;
      nonGaapEps: number | null;
      revenueHurdle: string;
      epsHurdle: string;
      guidance: string;
      readThrough: string;
      sourceIds: string;
    }>;
    catalysts: Array<{
      item: string;
      metric: string;
      preEvent: string;
      current: string;
      delta: string;
      status: ResearchStatus;
      preEventAction: string;
      postEventAction: string;
      longTermAction: string;
      sourceIds: string;
      dataQuality: ResearchStatus;
      notes: string;
    }>;
  };
  balanceSheet: {
    history: Array<{
      period: string;
      date: string;
      cash: number | null;
      currentDebt: number | null;
      longTermDebt: number | null;
      totalDebt: number | null;
      netDebt: number | null;
      netLeverage: number | null;
      dilutedShares: number | null;
      preferredRedemption: number | null;
      sourceIds: string;
      notes: string;
    }>;
    debtSchedule: Array<{
      instrument: string;
      type: string;
      amount: number | null;
      maturity: string;
      rate: string;
      status: ResearchStatus;
      risk: string;
      sourceIds: string;
      notes: string;
    }>;
    liquidity: Array<{ item: string; read: string; sourceIds: string; notes: string }>;
  };
  valuation: {
    scenarios: Scenario[];
    entryPolicy?: ValuationEntryPolicy;
    scenarioPolicy?: PreprofitCapitalIntensiveScenarioPolicy | ControlledCapitalClaimsScenarioPolicy;
    eligibility?: {
      status: "policy_ineligible";
      blockerClass: string;
      externalBlock: false;
      reason: string;
      attemptedModes: Array<{ mode: string; result: string; reason: string }>;
      unlockCondition: string;
      sourceIds: string[];
    };
  };
  technical: {
    asOfDate: string;
    priceSource: string;
    currentPrice: number | null;
    fiftyTwoWeekHigh: number | null;
    fiftyTwoWeekLow: number | null;
    dma20: number | null;
    dma50: number | null;
    dma100: number | null;
    dma200: number | null;
    rsi: number | null;
    relativeStrength: string;
    volumeVsAdv: number | null;
    atr: number | null;
    support: string;
    resistance: string;
    gap: string;
    retest: string;
    stop: string;
    buyZone: string;
    buyRange?: PriceRange;
    invalidation: string;
    baseWave: string;
    alternateWave: string;
    bounceType: string;
    waveConfidence: string;
    action: string;
    posture?: TechnicalPosture;
    statusByField: Record<string, ResearchStatus>;
    priceHistory: Array<{
      date: string;
      close: number | null;
      dma20: number | null;
      dma50: number | null;
      sourceIds: string;
      readThrough: string;
    }>;
  };
  competition: {
    powers: Array<{
      power: string;
      score: number | null;
      evidence: string;
      counterpoint: string;
      durability: string;
      horizon: string;
      sourceIds: string;
      confidence: string;
      notes: string;
    }>;
    landscape: Array<{
      player: string;
      category: string;
      advantage: string;
      power: string;
      action: string;
      implication: string;
      sourceIds: string;
      monitor: string;
    }>;
  };
  gameTheory: {
    players: Array<{
      player: string;
      role: string;
      objective: string;
      constraints: string;
      likelyAction: string;
      implication: string;
      probability: number | null;
      sourceIds: string;
      notes: string;
    }>;
    games: Array<{
      game: string;
      question: string;
      currentRead: string;
      upsideImpact: number | null;
      downsideImpact: number | null;
      probabilityShift: number | null;
      monitor: string;
      sourceIds: string;
      notes: string;
    }>;
  };
  social: Array<{
    date: string;
    platform: string;
    sample: string;
    url: string | null;
    sourceType: string;
    metric: string;
    activity: string;
    likes: number | null;
    replies: number | null;
    leaning: string;
    interpretation: string;
    verified: boolean;
    status: ResearchStatus;
    sourceIds: string;
    notes: string;
  }>;
  backtest: {
    required: boolean;
    applicabilityReason: string;
    asOfDate: string;
    asOfPrice: number | null;
    landingDate: string;
    landingPrice: number | null;
    benchmarkTicker: string;
    benchmarkStartPrice: number | null;
    benchmarkEndPrice: number | null;
    alternateBenchmarkTicker: string;
    reconstructedRecommendation: string;
    reconstructedSizing: string;
    reconstructed2xGate: string;
    reconstructed2xRequiredPrice: number | null;
    reconstructedEventSetup: string;
    reconstructedTechnicalSetup: string;
    actualReturn: number | null;
    benchmarkReturn: number | null;
    relativeReturn: number | null;
    alternateBenchmarkReturn: number | null;
    scenarioHit: string;
    missType: string;
    scorecard: Record<string, string>;
    learning: string;
    dataQuality: string;
    notes: string;
  };
  sources: Array<{
    id: string;
    date: string;
    type: string;
    name: string;
    url: string | null;
    period: string;
    use: string;
    confidence: string;
    notes: string;
  }>;
  checks: Array<{
    check: string;
    status: string;
    actual: string;
    expected: string;
    fixHint: string;
    notes: string;
  }>;
  links: { googleSheet: string; driverModel?: string };
  audit: {
    generatedAt: string;
    sourceSnapshot: string;
    writebackVersion: string;
    publicationMode?: PublicationMode;
    valuationEligibilitySha256?: string;
    valuationPolicy?: PreprofitCapitalIntensivePolicyIdentity | ControlledCapitalClaimsPolicyIdentity;
    runId?: string;
    canonicalResearchSha256?: string;
    sheet?: {
      spreadsheetId: string;
      url: string;
      verifiedAt: string;
    };
    driverSheet?: {
      spreadsheetId: string;
      url: string;
      verifiedAt: string;
      modelSha256: string;
      economicModelSha256?: string;
      deliveryBindingSha256?: string;
      readbackSha256?: string;
      sourceWorkbookSha256?: string;
    };
  };
  contextMemo?: ContextMemo;
  contextClaims?: ContextClaim[];
  contextBridges?: ContextBridge[];
  businessDrivers?: BusinessDriversModel;
  gtmMarket?: GtmMarketView;
  leadershipExecution?: LeadershipExecutionView;
  executiveSummary?: ExecutiveSummaryView;
};
