"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import type { BusinessDriversModelV1, BusinessDriversModelV2, SparseResearchViewKey, StockResearchSnapshot } from "../lib/report-types";
import { ContextReport } from "./context-report";
import { BusinessDriversReport } from "./business-drivers-report";
import { ExecutiveSummaryReport } from "./executive-summary-report";
import { GtmMarketReport } from "./gtm-market-report";
import { LeadershipExecutionReport } from "./leadership-execution-report";
import { formatDriverMetric } from "./business-drivers-report-v2";
import { AnalysisCoveragePanel, AnalysisGapCard } from "./analysis-coverage";
import { ManagementActionBanner } from "./management-decision";
import { ReportModeSwitch } from "./report-mode-switch";
import type { ReportView } from "./report-mode-switch";
import { ResearchViewTopbar } from "./additive-report-shared";
import {
  compactNumber,
  FinancialTrend,
  LineChart,
  money,
  percent,
  PriceLadder,
  ReturnBars,
  Sparkline,
  StatusPill,
} from "./report-visuals";

const sections = [
  ["overview", "Decision"],
  ["landscape", "Market landscape"],
  ["competition", "Competition & games"],
  ["financials", "Financial history"],
  ["earnings", "Earnings & catalysts"],
  ["balance", "Balance sheet"],
  ["valuation", "Valuation"],
  ["technical", "Technical setup"],
  ["backtest", "Prior-setup backtest"],
  ["social", "Social context"],
  ["audit", "Sources & checks"],
] as const;

const researchOnlySections = sections.map(([id, label]) => [id, id === "overview" ? "Research status" : id === "valuation" ? "Valuation eligibility" : label] as const);

const splitStatements = (value: string) => value.split(";").map((item) => item.trim()).filter(Boolean);
const uniqueStatements = (values: string[]) => [...new Set(values.map((value) => value.trim()).filter(Boolean))];
const readableEnum = (value?: string | null) => value ? value.replaceAll("_", " ") : "Pending";
const priceRange = (value?: [number, number] | null) => value ? `${money(value[0])}–${money(value[1])}` : "No overlap";
const billions = (value?: number | null) => value === null || value === undefined
  ? "Pending"
  : `$${(value / 1000).toFixed(2)}bn`;
type DriverUnitMetric = BusinessDriversModelV1["unitEconomics"]["metrics"][number];
const driverMetricValue = (metric?: DriverUnitMetric) => {
  if (!metric || !Number.isFinite(metric.value)) return "Pending";
  if (metric.unit === "x") return `${metric.value.toFixed(2)}x`;
  if (metric.unit.toLowerCase().includes("month")) return `${metric.value.toFixed(1)} mo.`;
  if (metric.unit.startsWith("$")) return `$${metric.value.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
  return `${metric.value.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${metric.unit}`;
};
const decisionBridgeLabels = {
  thesis: "Thesis",
  catalyst: "Catalysts",
  risk: "Risks",
  invalidation: "Invalidation",
  way_to_be_wrong: "Way to be wrong",
} as const;

function DecisionBridgeBadges({ ids = [] }: { ids?: string[] }) {
  if (!ids.length) return null;
  return <div className="decision-bridge-badges" aria-label="Applied context bridges">{ids.map((id) => <span key={id}>{id}</span>)}</div>;
}

function SectionHeader({ number, title, kicker, children }: { number: string; title: string; kicker: string; children?: React.ReactNode }) {
  return (
    <header className="section-header">
      <div className="section-number">{number}</div>
      <div>
        <span className="eyebrow">{kicker}</span>
        <h2>{title}</h2>
      </div>
      {children ? <div className="section-header-action">{children}</div> : null}
    </header>
  );
}

function DataTable({ children, label, className = "" }: { children: React.ReactNode; label: string; className?: string }) {
  return <div className={`table-scroll ${className}`} role="region" aria-label={label} tabIndex={0}>{children}</div>;
}

function HistoryImpact({ report }: { report: StockResearchSnapshot }) {
  if (!report.contextMemo) return null;
  const bridges = report.contextBridges || [];
  const changes = uniqueStatements([
    ...(report.contextMemo.whatHistoryChanges || []),
    ...bridges.filter((bridge) => bridge.status === "applied").map((bridge) => bridge.rationale || bridge.mechanism),
  ]).slice(0, 5);
  const unchanged = uniqueStatements([
    ...(report.contextMemo.whatHistoryDoesNotChange || []),
    ...bridges.filter((bridge) => bridge.status === "rejected").map((bridge) => bridge.rationale || bridge.mechanism),
    "Historical context does not set support, resistance, trend, wave count, stops, or any other technical price level.",
  ]).slice(0, 5);
  const decisionBridgeRows = Object.entries(report.decision.contextBridgeIds || {}).filter(([, ids]) => ids?.length);
  const contextHref = `/research/${report.identity.ticker}${report.executiveSummary ? "?view=context" : ""}`;
  return (
    <div className="investment-history-impact">
      <div className="history-impact-heading">
        <div><span className="eyebrow">Context → underwriting</span><h3>What the company&apos;s history changes—and what it does not</h3></div>
        <Link href={contextHref}>Read the context dossier →</Link>
      </div>
      <div className="history-impact-grid">
        <article className="history-changes"><span>What history changes</span><ol>{changes.map((item) => <li key={item}>{item}</li>)}</ol></article>
        <article className="history-unchanged"><span>What history does not change</span><ol>{unchanged.map((item) => <li key={item}>{item}</li>)}</ol></article>
      </div>
      {decisionBridgeRows.length ? (
        <div className="decision-bridge-trace">
          <div><span className="eyebrow">Decision bridge trace</span><strong>Applied context is linked to the exact investment-memo destination.</strong></div>
          <dl>{decisionBridgeRows.map(([target, ids]) => (
            <div key={target}><dt>{decisionBridgeLabels[target as keyof typeof decisionBridgeLabels]}</dt><dd><DecisionBridgeBadges ids={ids} /></dd></div>
          ))}</dl>
        </div>
      ) : null}
    </div>
  );
}

function InvestmentDriverHandoffV2({ report, model }: { report: StockResearchSnapshot; model: BusinessDriversModelV2 }) {
  const boundary = model.investmentHandoff.boundary;
  return (
    <div className="investment-driver-handoff">
      <div className="investment-driver-heading">
        <div><span className="eyebrow">Business Drivers → Investment Memo</span><strong>{model.headline}</strong></div>
        <StatusPill value={readableEnum(model.decisionIntegration.status)} />
      </div>
      <div className="investment-driver-metrics" aria-label="Operating-model evidence carried into the investment memo">
        {model.investmentHandoff.headlineMetrics.map((metric) => (
          <article key={metric.metricId}>
            <span>{metric.label}</span>
            <strong>{formatDriverMetric(metric.value, metric.unit)}</strong>
            <small>{metric.period} · {metric.interpretation}</small>
          </article>
        ))}
      </div>
      <div className="investment-driver-boundary">
        <p><strong>{boundary.headline}</strong> {boundary.detail}</p>
        <p>{boundary.investmentImplication}</p>
        <p><strong>Informs:</strong> {model.decisionIntegration.informs.join(" · ")}</p>
        <p><strong>Does not change:</strong> {model.decisionIntegration.doesNotChange.join(" · ")}</p>
        <Link href={`/research/${report.identity.ticker}?view=drivers`}>Open Business Drivers →</Link>
      </div>
    </div>
  );
}

export function ResearchReport({ report, view = "investment" }: { report: StockResearchSnapshot; view?: ReportView }) {
  if (view === "summary" && report.executiveSummary) return <ExecutiveSummaryReport report={report} />;
  if (view === "context" && report.contextMemo) return <ContextReport report={report} />;
  if (view === "drivers" && report.businessDrivers) return <BusinessDriversReport report={report} />;
  if (view === "gtm" && report.gtmMarket) return <GtmMarketReport report={report} />;
  if (view === "leadership" && report.leadershipExecution) return <LeadershipExecutionReport report={report} />;
  if (view === "gtm" && report.analysisCoverage?.gtm) return <CoverageGapReport report={report} family="gtm" title="Customers & GTM" />;
  if (view === "leadership" && report.analysisCoverage?.leadership) return <CoverageGapReport report={report} family="leadership" title="Leadership & Execution" />;
  return <InvestmentReport report={report} />;
}

function CoverageGapReport({ report, family, title }: { report: StockResearchSnapshot; family: SparseResearchViewKey; title: string }) {
  const item = report.analysisCoverage![family];
  return (
    <div className="research-site additive-site evidence-gap-site">
      <ResearchViewTopbar report={report} view={family === "gtm" ? "gtm" : "leadership"} label={title} />
      <main className="executive-summary-main">
        <section className="executive-summary-hero">
          <div><span className="eyebrow">Explicit evidence boundary / {report.identity.analysisDate}</span><h1>{title}</h1><p>{item.readerImplication}</p></div>
          <div className="summary-boundary"><strong>No synthetic analysis</strong><span>This route remains visible so an omitted surface cannot be mistaken for a neutral conclusion.</span></div>
        </section>
        <AnalysisGapCard report={report} family={family} />
        <AnalysisCoveragePanel report={report} compact />
      </main>
    </div>
  );
}

function InvestmentReport({ report }: { report: StockResearchSnapshot }) {
  const [activeSection, setActiveSection] = useState("overview");
  const latestBalance = report.balanceSheet.history.at(-1);
  const latestEarnings = [...report.earnings.rows]
    .filter((row) => row.date)
    .sort((left, right) => right.date.localeCompare(left.date))[0] || report.earnings.rows[0];
  const catalyst = (name: string) => report.earnings.catalysts.find((item) => item.item.toLowerCase().includes(name));
  const preEvent = catalyst("pre-event trade verdict");
  const postEvent = catalyst("post-event chase verdict");
  const longTerm = catalyst("long-term allocation verdict");
  const bear = report.valuation.scenarios.find((item) => item.name.toLowerCase().includes("bear"));
  const base = report.valuation.scenarios.find((item) => item.name.toLowerCase().includes("base"));
  const bull = report.valuation.scenarios.find((item) => item.name.toLowerCase().includes("bull"));
  const technicalData = report.technical.priceHistory.map((row) => ({
    label: row.date,
    close: row.close,
    dma20: row.dma20,
    dma50: row.dma50,
  }));
  const balanceChart = report.balanceSheet.history.map((row) => ({
    label: row.period,
    cash: row.cash,
    debt: row.totalDebt,
  }));
  const failedChecks = report.checks.filter((item) => item.status.toUpperCase() !== "OK");
  const hasAuditSheet = Boolean(report.links.googleSheet);
  const analysisDate = report.identity.analysisDate;
  const isFullPolicy = report.publication.mode === "full";
  const isResearchOnly = report.publication.mode === "research_only";
  const isPreprofitV5 = isFullPolicy && report.publication.valuationPolicyStatus === "preprofit_capital_intensive_v2_qualified";
  const isPreprofitV4 = isFullPolicy && report.publication.valuationPolicyStatus === "preprofit_capital_intensive_v1_qualified";
  const isQualifiedPreprofit = isPreprofitV5 || isPreprofitV4;
  const preprofitV5Policy = report.valuation.scenarioPolicy?.schemaVersion === "scenario-policy-v5" ? report.valuation.scenarioPolicy : undefined;
  const preprofitV4Policy = report.valuation.scenarioPolicy?.schemaVersion === "scenario-policy-v4" ? report.valuation.scenarioPolicy : undefined;
  const preprofitPolicy = preprofitV5Policy || preprofitV4Policy;
  const preprofitShareCount = preprofitPolicy?.inputs.targetInputs.shareCountBasis;
  const instrumentId = report.listedInstrument?.instrumentId || report.decision.instrumentId;
  const instrumentLabel = report.listedInstrument
    ? `${report.listedInstrument.exchange} · ${readableEnum(report.listedInstrument.instrumentType)}`
    : `${report.identity.benchmark} benchmark`;
  const rating = isFullPolicy ? readableEnum(report.decision.recommendationClass) : isResearchOnly ? "Decision withheld" : report.decision.recommendation || "Legacy conclusion";
  const technicalPosture = isFullPolicy || isResearchOnly ? readableEnum(report.decision.technicalPosture) : report.technical.action;
  const twoXVerdict = isFullPolicy ? readableEnum(report.decision.twoXVerdict) : report.headlineMetrics.twoXGatePasses ? "legacy gate passes" : "legacy gate does not pass";
  const entryHeadline = isResearchOnly
    ? "Technical evidence is monitoring-only"
    : !isFullPolicy
    ? "Historical entry commentary"
    : report.decision.actionableBuyRange
      ? "Actionable valuation/technical overlap"
      : report.decision.recommendationClass === "buy"
        ? "Fundamentals qualify; timing does not"
        : "No actionable entry at this snapshot";
  const changeHeadline = isResearchOnly
    ? "What would unlock a valued update"
    : !isFullPolicy
    ? "Historical methodology"
    : report.decision.recommendationClass === "buy"
      ? "What would invalidate the rating"
      : report.decision.recommendationClass === "watch"
        ? "What would upgrade or downgrade it"
        : "What would reopen the case";
  const twoXExplanation = !isFullPolicy
    ? "This is an archived 2x assessment and is not current-policy evidence."
    : report.decision.twoXVerdict === "credible"
      ? "The BASE scenario reaches the controlled 2x hurdle."
      : report.decision.twoXVerdict === "bull_case_only"
        ? "Only the BULL scenario reaches the controlled 2x hurdle."
        : "The BULL scenario remains below the controlled 2x hurdle.";
  const driverModel = report.businessDrivers;
  const driverModelV1 = driverModel?.modelVersion === "business-drivers-v1" ? driverModel : undefined;
  const valuationBoundary = driverModelV1?.integratedTakeaways?.find((item) => item.takeawayId.toLowerCase().includes("valuation-boundary"));
  const boundaryRevenueMatch = valuationBoundary?.finding.match(/\$([\d.]+)bn[^$]*\$([\d.]+)bn/i);
  const boundaryBottomUpFallback = boundaryRevenueMatch ? Number(boundaryRevenueMatch[1]) * 1000 : null;
  const boundaryControlledFallback = boundaryRevenueMatch ? Number(boundaryRevenueMatch[2]) * 1000 : null;
  const totalDriverRevenue = driverModelV1?.revenueForecast.rows.find((row) => row.metricId === "revenue_total");
  const fy27DriverIndex = driverModelV1?.forecastPeriods.indexOf("FY27E") ?? -1;
  const fy28DriverIndex = driverModelV1?.forecastPeriods.indexOf("FY28E") ?? -1;
  const calculatedJanuary2028Ltm = valuationBoundary && totalDriverRevenue && fy27DriverIndex >= 0 && fy28DriverIndex >= 0
    ? totalDriverRevenue.values[fy27DriverIndex] + (totalDriverRevenue.values[fy28DriverIndex] - totalDriverRevenue.values[fy27DriverIndex]) * (7 / 12)
    : null;
  const bottomUpBaseRevenue = calculatedJanuary2028Ltm ?? boundaryBottomUpFallback;
  const controlledBaseRevenue = valuationBoundary ? (base?.revenue ?? boundaryControlledFallback) : null;
  const revenueCushion = bottomUpBaseRevenue !== null && controlledBaseRevenue !== null && controlledBaseRevenue !== 0
    ? bottomUpBaseRevenue / controlledBaseRevenue - 1
    : null;
  const driverMetric = (metricId: string) => driverModelV1?.unitEconomics.metrics.find((metric) => metric.metricId === metricId);
  const selfServeCac = driverMetric("cac");
  const payback = driverMetric("payback_months");
  const ltvCac = driverMetric("ltv_cac");
  const driverBacktest = driverModelV1?.backtest;

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (visible?.target.id) setActiveSection(visible.target.id);
      },
      { rootMargin: "-15% 0px -68% 0px", threshold: [0.05, 0.2, 0.5] },
    );
    const visibleSections = isResearchOnly ? researchOnlySections : sections;
    visibleSections.forEach(([id]) => {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    });
    return () => observer.disconnect();
  }, [isResearchOnly]);

  const financialSparklines = useMemo(
    () => new Map(report.financials.rows.map((row) => [row.metric, row.values])),
    [report.financials.rows],
  );

  return (
    <div className="research-site">
      <header className="topbar">
        <Link className="site-mark" href="/" aria-label="Stock Research Brief library">
          <span>SR</span>
          <strong>Stock Research Brief</strong>
        </Link>
        <div className="topbar-tools">
          <ReportModeSwitch report={report} view="investment" />
          <div className="topbar-meta">
            <span>{report.identity.ticker}</span>
            {instrumentId ? <span>{instrumentId}</span> : null}
            <span>Analysis {analysisDate}</span>
            <span className={`publication-badge ${isFullPolicy ? "current" : isResearchOnly ? "research-only" : "legacy"}`}>{isFullPolicy ? "Current decision format" : isResearchOnly ? "Research-only" : "Legacy"}</span>
            {hasAuditSheet
              ? <a href={report.links.googleSheet} target="_blank" rel="noreferrer">Open audit sheet</a>
              : <span>Audit sheet pending</span>}
          </div>
        </div>
      </header>

      <div className="report-shell">
        <aside className="section-nav" aria-label="Report sections">
          <div className="nav-context">
            <span className="ticker-chip">{report.identity.ticker}</span>
            <div>
              <strong>{report.identity.company}</strong>
              <span>{instrumentLabel}</span>
            </div>
          </div>
          <nav>
            {(isResearchOnly ? researchOnlySections : sections).map(([id, label], index) => (
              <a href={`#${id}`} className={activeSection === id ? "active" : ""} key={id}>
                <span>{String(index + 1).padStart(2, "0")}</span>{label}
              </a>
            ))}
          </nav>
          <div className="nav-footer">
            <span className={`publication-badge ${isFullPolicy ? "current" : isResearchOnly ? "research-only" : "legacy"}`}>{isFullPolicy || isResearchOnly ? report.publication.policyVersion : "Legacy / unqualified"}</span>
            <StatusPill value={failedChecks.length ? `${failedChecks.length} checks need review` : `${report.checks.length} checks OK`} />
            <small>{isResearchOnly ? "Full non-valuation dossier; investment decision intentionally withheld." : isPreprofitV5 ? "Qualified claim-aware peer-yield valuation; current price affects returns only." : isPreprofitV4 ? "Qualified price-independent peer-yield valuation; current price affects returns only." : isFullPolicy ? "Controlled decision format; legacy relative valuation remains unqualified." : "Archived methodology. Do not treat as current-policy evidence."}</small>
          </div>
        </aside>

        <main className="report-main">
          <section id="overview" className="report-section overview-section">
            <ManagementActionBanner report={report} compact />
            {isResearchOnly ? (
              <div className="research-only-banner" role="note">
                <strong>Research published; investment decision withheld</strong>
                <span>{report.decision.valuationStatusExplanation}. All available non-valuation evidence remains below; technical levels are monitoring-only.</span>
              </div>
            ) : !isFullPolicy ? (
              <div className="legacy-report-banner" role="note">
                <strong>Legacy research snapshot</strong>
                <span>This report predates the controlled decision policy. Its conclusion and ranges remain visible for historical reference, but are excluded from current-policy counts and evidence.</span>
              </div>
            ) : null}
            {isFullPolicy ? isQualifiedPreprofit ? (
              <div className="valuation-method-banner qualified" role="note">
                <strong>{isPreprofitV5 ? "Qualified pre-profit valuation with controlled capital claims" : "Qualified pre-profit capital-intensive valuation"}</strong>
                <span>{isPreprofitV5 ? "Price-independent 18-month targets use symmetric issuer/peer share and capital-claim ledgers. Convertible debt and preferred claims are settled as the holder-max of senior value or conversion value in each scenario, then contingent dilution is applied once. Current price changes returns—not targets or target hashes." : "Price-independent 18-month targets use a frozen pure-play peer forward gross-profit-yield distribution, GAAP gross-margin scenarios, a conservative net-funding bridge, a complete point-in-time ordinary share ledger, and explicit contingent dilution. Current price changes returns—not targets or target hashes."}</span>
              </div>
            ) : (
              <div className="valuation-method-banner" role="note">
                <strong>Decision contract active; valuation qualification pending</strong>
                <span>This snapshot still uses the pre-V13 relative valuation method. Strong Buy is disabled until a price-independent model passes real historical calibration.</span>
              </div>
            ) : null}
            <div className="overview-heading">
              <div>
                <span className="eyebrow">{isResearchOnly ? "Public equity research dossier" : "Public equity research"} / {analysisDate}</span>
                <h1>{report.identity.company} <span>({report.identity.ticker})</span></h1>
                <p className="thesis-lede">{report.decision.thesis}</p>
                <DecisionBridgeBadges ids={report.decision.contextBridgeIds?.thesis} />
              </div>
              <div className="decision-stamp">
                <span>{isFullPolicy ? "Fundamental rating" : isResearchOnly ? "Investment status" : "Legacy conclusion"}</span>
                <strong>{rating}</strong>
                <StatusPill value={technicalPosture} />
                {isFullPolicy ? <small>{report.decision.recommendationExplanation}</small> : isResearchOnly ? <small>{report.decision.valuationUnlockCondition}</small> : null}
              </div>
            </div>

            <div className="snapshot-note">
              <strong>{isResearchOnly ? "Evidence is frozen and auditable; valuation and capital-allocation outputs are absent by policy." : isPreprofitV5 ? "Controlled decision fields, one frozen snapshot; V15 claim-aware target construction is qualified and price-independent." : isPreprofitV4 ? "Controlled decision fields, one frozen snapshot; V4 target construction is qualified and price-independent." : isFullPolicy ? "Controlled decision fields, one frozen snapshot; valuation model not yet V13-qualified." : "Legacy snapshot—methodology not comparable to current policy."}</strong>
              {isResearchOnly ? <span>Valuation unlock: {report.decision.valuationUnlockCondition}</span> : <span>Valuation uses {money(report.headlineMetrics.valuationPrice)} from {report.headlineMetrics.valuationPriceAsOf}.</span>}
              <span>Technical setup uses {money(report.headlineMetrics.technicalPrice)} from {report.headlineMetrics.technicalPriceAsOf}.</span>
            </div>

            {isFullPolicy ? (
              <div className="decision-axis-grid" aria-label="Controlled decision axes">
                <div><span>Fundamental rating</span><StatusPill value={rating} /><small>Derived from scenario math</small></div>
                <div><span>Technical timing</span><StatusPill value={technicalPosture} /><small>OHLCV-only posture</small></div>
                <div><span>Evidence confidence</span><StatusPill value={report.decision.evidenceConfidence || "Pending"} /><small>Controlled evidence label</small></div>
                <div><span>Valuation entry ceiling</span><strong>{money(report.decision.valuationEntryCeiling ?? null)}</strong><small>{isQualifiedPreprofit ? "25% return / BASE / loss gates" : "15% return / BASE / loss gates"}</small></div>
                <div><span>Technical range</span><strong>{priceRange(report.decision.technicalBuyRange)}</strong><small>Unchanged by valuation</small></div>
                <div><span>Actionable range</span><strong>{priceRange(report.decision.actionableBuyRange)}</strong><small>{readableEnum(report.decision.entryPolicy?.bindingConstraint)}</small></div>
                <div><span>Change to Buy ceiling</span><strong>{percent(report.decision.distanceToBuy?.percentGap ?? null)}</strong><small>{money(report.decision.distanceToBuy?.dollarGap ?? null)} from snapshot price</small></div>
                <div><span>2x verdict</span><StatusPill value={twoXVerdict} /><small>{money(report.decision.twoXRequiredPrice ?? null)} required</small></div>
              </div>
            ) : null}

            {!isResearchOnly ? <div className="headline-metrics">
              <div><span>Base target</span><strong>{money(report.headlineMetrics.baseTarget)}</strong><small>{percent(base?.return ?? null)} from valuation price</small></div>
              <div><span>Bull target</span><strong>{money(report.headlineMetrics.bullTarget)}</strong><small>{percent(bull?.return ?? null)} modeled return</small></div>
              <div><span>Expected return</span><strong>{percent(report.headlineMetrics.expectedReturn)}</strong><small>Probability weighted</small></div>
              <div><span>Probability of loss</span><strong>{percent(report.headlineMetrics.probabilityOfLoss)}</strong><small>Downside scenarios</small></div>
              <div className="gate-metric"><span>2x required</span><strong>{money(report.headlineMetrics.twoXRequired)}</strong><small>{isFullPolicy ? twoXVerdict : report.headlineMetrics.twoXGatePasses ? "Legacy gate clears" : "Legacy gate does not clear"}</small></div>
            </div> : <div className="research-only-axis-grid" aria-label="Research-only status">
              <article><span>Research status</span><strong>Published</strong><small>Investment decision not issued</small></article>
              <article><span>Market close</span><strong>{money(report.decision.currentPrice ?? null)}</strong><small>{report.headlineMetrics.technicalPriceAsOf}</small></article>
              <article><span>Technical timing</span><strong>{technicalPosture}</strong><small>Monitoring overlay only</small></article>
              <article><span>Technical range</span><strong>{priceRange(report.decision.technicalBuyRange)}</strong><small>Not an actionable buy range</small></article>
            </div>}

            <AnalysisCoveragePanel report={report} compact />

            {driverModel?.modelVersion === "business-drivers-v2" ? (
              <InvestmentDriverHandoffV2 report={report} model={driverModel} />
            ) : driverModelV1 ? (
              <div className="investment-driver-handoff">
                <div className="investment-driver-heading">
                  <div><span className="eyebrow">Business Drivers → Investment Memo</span><strong>{driverModelV1.headline}</strong></div>
                  <StatusPill value={readableEnum(driverModelV1.decisionIntegration.status)} />
                </div>
                <div className="investment-driver-metrics" aria-label="Operating-model evidence carried into the investment memo">
                  <article>
                    <span>Bottom-up Base</span>
                    <strong>{billions(bottomUpBaseRevenue)}</strong>
                    <small>Simple January 2028 LTM interpolation</small>
                  </article>
                  <article>
                    <span>Controlled Base</span>
                    <strong>{billions(controlledBaseRevenue)}</strong>
                    <small>{revenueCushion === null ? "Awaiting a structured cross-view bridge" : `${percent(revenueCushion)} bottom-up revenue cushion`}</small>
                  </article>
                  <article>
                    <span>{driverModelV1.unitEconomics.period || "Modeled"} self-serve efficiency</span>
                    <strong>{driverMetricValue(selfServeCac)} CAC</strong>
                    <small>{driverMetricValue(payback)} payback · {driverMetricValue(ltvCac)} LTV / CAC</small>
                  </article>
                  <article>
                    <span>{driverBacktest?.forecastPeriod || "Forecast"} reconstructed holdout</span>
                    <strong>{percent(driverBacktest?.metrics.totalErrorPct ?? null, 2)} total error</strong>
                    <small>{percent(driverBacktest?.metrics.componentWape ?? null, 2)} component WAPE · one ex-post vintage</small>
                  </article>
                </div>
                <div className="investment-driver-boundary">
                  <p><strong>Margin gate:</strong> the {percent(base?.ebitdaMargin ?? null)} controlled Base margin still needs confirmation; the driver model does not independently validate it.</p>
                  <p>{valuationBoundary?.investmentImplication || driverModelV1.decisionIntegration.explanation}</p>
                  <Link href={`/research/${report.identity.ticker}?view=drivers`}>Open Business Drivers →</Link>
                </div>
              </div>
            ) : null}

            <div className="decision-brief">
              <article>
                <span className="eyebrow">{isResearchOnly ? "Monitoring boundary" : isFullPolicy ? "Entry discipline" : "Legacy entry commentary"}</span>
                <h3>{entryHeadline}</h3>
                <p>{isResearchOnly ? "No rating, target, valuation ceiling, or actionable entry range has been issued." : report.decision.setupBuyRange}</p>
                {(isFullPolicy || isResearchOnly) && report.decision.primaryDownside ? <p className="decision-risk"><strong>Primary downside:</strong> {report.decision.primaryDownside}</p> : null}
              </article>
              <article>
                <span className="eyebrow">What changes the call</span>
                <h3>{changeHeadline}</h3>
                {isResearchOnly ? <p>{report.decision.valuationUnlockCondition}</p> : <ul>{splitStatements(report.decision.confirmationTriggers).map((item) => <li key={item}>{item}</li>)}</ul>}
                {(isFullPolicy || isResearchOnly) && report.decision.falsifier ? <p className="decision-falsifier"><strong>Falsifier:</strong> {report.decision.falsifier}</p> : null}
                <DecisionBridgeBadges ids={report.decision.contextBridgeIds?.catalyst} />
              </article>
              <article>
                <span className="eyebrow">{isResearchOnly ? "Review timing" : "Vehicle and timing"}</span>
                <h3>{isResearchOnly ? "No capital-allocation vehicle issued" : report.decision.vehicle}</h3>
                <p>{isResearchOnly ? report.decision.valuationStatusExplanation : report.decision.maxPositionSize}</p>
                <small>Next review: {report.decision.nextReview}</small>
              </article>
            </div>

            {!isResearchOnly ? <div className="decision-lanes">
              {[
                ["Pre-event setup", preEvent],
                ["Post-event chase", postEvent],
                ["Long-term allocation", longTerm],
              ].map(([label, item]) => {
                const lane = item as typeof preEvent;
                return (
                  <article key={label as string}>
                    <div><span>{label as string}</span><StatusPill value={lane?.status || "not_started"} /></div>
                    <strong>{lane?.delta || "Not captured"}</strong>
                    <p>{lane?.postEventAction || lane?.longTermAction || lane?.preEventAction || "No action recorded"}</p>
                  </article>
                );
              })}
            </div> : null}
            <HistoryImpact report={report} />
          </section>

          <section id="landscape" className="report-section">
            <SectionHeader number="02" title="Market landscape" kicker="Across before down">
              <span className="section-aside">{report.marketLandscape.lanes.length} decision arenas</span>
            </SectionHeader>
            <p className="section-intro">Each row defines the category first, then follows {report.identity.ticker} across the value chain to competitors, buyers, economics, and the implication for the stock.</p>
            <AnalysisGapCard report={report} family="market_landscape" />
            <div className="landscape-scroll" role="region" aria-label="Market landscape by category" tabIndex={0}>
              <div className="landscape-grid landscape-header">
                <div>Category and definition</div><div>{report.identity.ticker}&apos;s position</div><div>Competitive set</div><div>What wins</div><div>Customers and profit pool</div><div>Investment implication</div>
              </div>
              {report.marketLandscape.lanes.map((lane, index) => (
                <div className="landscape-grid landscape-row" key={lane.category}>
                  <div className="landscape-category"><span>{String(index + 1).padStart(2, "0")}</span><strong>{lane.category}</strong><p>{lane.definition}</p></div>
                  <div><span className="cell-label">Role</span><p>{lane.pengRole}</p></div>
                  <div><span className="cell-label">Players</span><p>{lane.competitors}</p></div>
                  <div><span className="cell-label">Winner pattern</span><p>{lane.winnerPattern}</p><small>{lane.winningFactors}</small></div>
                  <div><span className="cell-label">Buyers</span><p>{lane.customers}</p><small>{lane.profitPool}</small></div>
                  <div className="implication-cell"><span className="cell-label">Read-through</span><p>{lane.implication}</p><small>{lane.sourceIds}</small></div>
                </div>
              ))}
            </div>
            <details className="evidence-details">
              <summary>Historical winner and loser patterns</summary>
              <DataTable label="Historical winner and loser patterns">
                <table>
                  <thead><tr><th>Archetype</th><th>Period</th><th>How winners won</th><th>How losers lost</th><th>{report.identity.ticker} implication</th><th>Confidence</th></tr></thead>
                  <tbody>{report.marketLandscape.historicalWinners.map((row) => (
                    <tr key={row.archetype}><th>{row.archetype}<small>{row.category}</small></th><td>{row.period}</td><td>{row.winnerPattern}</td><td>{row.loserPattern}</td><td>{row.implication}</td><td><StatusPill value={row.confidence} /></td></tr>
                  ))}</tbody>
                </table>
              </DataTable>
            </details>
          </section>

          <section id="competition" className="report-section">
            <SectionHeader number="03" title="Competitive position and game theory" kicker="Power, incentives, response" />
            <AnalysisGapCard report={report} family="competition" />
            <AnalysisGapCard report={report} family="game_theory" />
            <div className="power-layout">
              <div className="power-list">
                {report.competition.powers.map((row) => (
                  <article key={row.power}>
                    <div className="power-title"><strong>{row.power}</strong><span>{row.score === null ? "-" : `${row.score}/5`}</span></div>
                    <div className="score-track"><div style={{ width: `${(row.score || 0) * 20}%` }} /></div>
                    <p>{row.evidence}</p><small>Counterpoint: {row.counterpoint}</small>
                  </article>
                ))}
              </div>
              <div className="power-conclusion">
                <span className="eyebrow">Bottom line</span>
                <strong>{report.decision.primaryDownside || report.decision.primaryWayToBeWrong || report.decision.falsifier || "No canonical competitive conclusion was issued."}</strong>
                <p>{report.decision.falsifier || report.decision.primaryWayToBeWrong || "Use the coverage gaps and source record below before drawing a competitive conclusion."}</p>
                <DecisionBridgeBadges ids={report.decision.contextBridgeIds?.way_to_be_wrong} />
                <div className="mini-stat"><span>Strongest documented power</span><strong>{report.competition.powers[0]?.power || "Not established"}</strong></div>
                <div className="mini-stat"><span>Primary documented constraint</span><strong>{report.competition.powers.at(-1)?.counterpoint || "Not established"}</strong></div>
              </div>
            </div>
            <h3 className="subsection-title">Player-response map</h3>
            <DataTable label="Game theory player response map">
              <table className="game-table">
                <thead><tr><th>Player</th><th>Objective</th><th>Constraints</th><th>Likely action</th><th>Impact on {report.identity.ticker}</th><th>Monitor</th></tr></thead>
                <tbody>{report.gameTheory.players.map((row) => {
                  const monitor = report.gameTheory.games.find((game) => game.question.toLowerCase().includes(row.role.split(" ")[0]?.toLowerCase()))?.monitor;
                  return <tr key={row.player}><th>{row.player}<small>{row.role}</small></th><td>{row.objective}</td><td>{row.constraints}</td><td>{row.likelyAction}</td><td>{row.implication}</td><td>{monitor || row.notes}</td></tr>;
                })}</tbody>
              </table>
            </DataTable>
          </section>

          <section id="financials" className="report-section">
            <SectionHeader number="04" title="Financial history" kicker="Operating evidence">
              <span className="section-aside">{report.financials.periods.length} periods / {report.financials.rows.length} metrics</span>
            </SectionHeader>
            <AnalysisGapCard report={report} family="financials" />
            <FinancialTrend periods={report.financials.periods} rows={report.financials.rows} />
            <DataTable label="Financial history table" className="financial-table-wrap">
              <table className="financial-table">
                <thead><tr><th>Metric</th><th>Trend</th>{report.financials.periods.map((period) => <th key={period}>{period}</th>)}</tr></thead>
                <tbody>{report.financials.rows.map((row) => (
                  <tr key={row.metric}>
                    <th>{row.metric}</th>
                    <td><Sparkline values={financialSparklines.get(row.metric) || []} color={row.values.some((value) => (value || 0) < 0) ? "#b54735" : "#1f5d4c"} /></td>
                    {row.values.map((value, index) => <td className={value !== null && value < 0 ? "number-negative" : ""} key={`${row.metric}-${index}`}>{value === null ? "-" : value.toLocaleString("en-US", { maximumFractionDigits: 1 })}</td>)}
                  </tr>
                ))}</tbody>
              </table>
            </DataTable>
            <details className="evidence-details"><summary>Metric definitions, source IDs, and calculation notes</summary><div className="note-ledger">{report.financials.rows.map((row) => <div key={row.metric}><strong>{row.metric}</strong><p>{row.notes}</p><small>{row.sourceIds}</small></div>)}</div></details>
          </section>

          <section id="earnings" className="report-section">
            <SectionHeader number="05" title="Earnings and catalysts" kicker="What changed, what was priced" />
            <AnalysisGapCard report={report} family="earnings_catalysts" />
            <DataTable label="Quarterly earnings history">
              <table className="earnings-table">
                <thead><tr><th>Quarter</th><th>Revenue</th><th>Growth</th><th>Gross margin</th><th>Adj. EBITDA</th><th>Non-GAAP EPS</th><th>Guidance / read-through</th></tr></thead>
                <tbody>{report.earnings.rows.map((row, index) => (
                  <tr key={row.period} className={index === 0 ? "highlight-row" : ""}><th>{row.period}<small>{row.date}</small></th><td>{money(row.revenue, 1)}mm</td><td>{percent(row.revenueGrowth)}</td><td>{percent(row.grossMargin)}</td><td>{money(row.adjustedEbitda, 1)}mm</td><td>{money(row.nonGaapEps)}</td><td><strong>{row.guidance}</strong><small>{row.readThrough}</small></td></tr>
                ))}</tbody>
              </table>
            </DataTable>
            <div className="catalyst-summary">
              <article><span>Latest revenue</span><strong>{money(latestEarnings?.revenue ?? null, 1)}mm</strong><small>{latestEarnings?.period || "No reported period"}</small></article>
              <article><span>Revenue growth</span><strong>{percent(latestEarnings?.revenueGrowth ?? null)}</strong><small>Reported year-over-year growth</small></article>
              <article><span>Gross margin</span><strong>{percent(latestEarnings?.grossMargin ?? null)}</strong><small>Reported quarter</small></article>
              <article><span>Non-GAAP EPS</span><strong>{money(latestEarnings?.nonGaapEps ?? null)}</strong><small>See catalyst ledger for hurdle deltas</small></article>
            </div>
            <details className="evidence-details" open>
              <summary>Full catalyst setup gate</summary>
              <DataTable label="Catalyst setup gate">
                <table><thead><tr><th>Gate</th><th>Pre-event evidence</th><th>Actual / current</th><th>Delta</th><th>Status</th><th>Action split</th></tr></thead>
                  <tbody>{report.earnings.catalysts.map((row) => <tr key={row.item}><th>{row.item}<small>{row.metric}</small></th><td>{row.preEvent}</td><td>{row.current}</td><td>{row.delta}</td><td><StatusPill value={row.status} /></td><td><strong>Pre:</strong> {row.preEventAction}<br /><strong>Post:</strong> {row.postEventAction}<br /><strong>Long:</strong> {row.longTermAction}</td></tr>)}</tbody>
                </table>
              </DataTable>
            </details>
          </section>

          <section id="balance" className="report-section">
            <SectionHeader number="06" title="Balance sheet and capital structure" kicker="Liquidity is not the same as cash conversion" />
            <AnalysisGapCard report={report} family="balance_sheet" />
            <div className="balance-summary">
              <div><span>Cash</span><strong>{money(latestBalance?.cash ?? null, 1)}mm</strong></div>
              <div><span>Total debt</span><strong>{money(latestBalance?.totalDebt ?? null, 1)}mm</strong></div>
              <div><span>Net debt</span><strong>{money(latestBalance?.netDebt ?? null, 1)}mm</strong></div>
              <div><span>Preferred redemption</span><strong>{money(latestBalance?.preferredRedemption ?? null, 1)}mm</strong></div>
              <div><span>Diluted shares</span><strong>{compactNumber(latestBalance?.dilutedShares ?? null, "mm")}</strong></div>
            </div>
            <div className="two-panel-layout">
              <div>
                <h3>Cash versus debt</h3>
                <LineChart data={balanceChart} series={[{ key: "cash", label: "Cash", color: "#1976a2" }, { key: "debt", label: "Total debt", color: "#8f5d2e" }]} ariaLabel="Cash and total debt history" valueFormatter={(value) => value === null ? "-" : `$${Math.round(value)}mm`} />
              </div>
              <aside className="risk-ledger">
                <span className="eyebrow">Capital structure read</span>
                {report.balanceSheet.liquidity.map((item) => <div key={item.item}><strong>{item.item}</strong><p>{item.read}</p><small>{item.notes}</small></div>)}
              </aside>
            </div>
            <DataTable label="Balance sheet history">
              <table><thead><tr><th>Period</th><th>Cash</th><th>Current debt</th><th>Long-term debt</th><th>Total debt</th><th>Net debt</th><th>Net leverage</th><th>Diluted shares</th><th>Preferred</th></tr></thead>
                <tbody>{report.balanceSheet.history.map((row) => <tr key={row.period}><th>{row.period}<small>{row.date}</small></th><td>{money(row.cash, 1)}</td><td>{money(row.currentDebt, 1)}</td><td>{money(row.longTermDebt, 1)}</td><td>{money(row.totalDebt, 1)}</td><td>{money(row.netDebt, 1)}</td><td>{row.netLeverage === null ? "-" : `${row.netLeverage.toFixed(2)}x`}</td><td>{compactNumber(row.dilutedShares)}</td><td>{money(row.preferredRedemption, 1)}</td></tr>)}</tbody>
              </table>
            </DataTable>
            <details className="evidence-details"><summary>Debt schedule and instrument-level gaps</summary><div className="instrument-list">{report.balanceSheet.debtSchedule.map((row) => <div key={row.instrument}><div><strong>{row.instrument}</strong><StatusPill value={row.status} /></div><span>{money(row.amount, 1)}mm</span><p>{row.risk}</p><small>{row.notes}</small></div>)}</div></details>
          </section>

          <section id="valuation" className="report-section">
            {isResearchOnly ? <>
              <SectionHeader number="07" title="Valuation eligibility" kicker="Policy boundary" />
              <div className="research-only-banner" role="note">
                <strong>Valuation outputs intentionally absent</strong>
                <span>{report.decision.valuationStatusExplanation}</span>
              </div>
              <div className="research-only-policy-grid">
                <article><span>What unlocks a valued update</span><strong>{report.decision.valuationUnlockCondition}</strong></article>
                <article><span>Blocker class</span><strong>{readableEnum(report.valuation.eligibility?.blockerClass)}</strong></article>
              </div>
              <div className="research-only-attempts" aria-label="Valuation policy paths reviewed">
                {(report.valuation.eligibility?.attemptedModes || []).map((attempt) => <article key={attempt.mode}><div><strong>{readableEnum(attempt.mode)}</strong><StatusPill value={readableEnum(attempt.result)} /></div><p>{attempt.reason}</p></article>)}
              </div>
              <p className="method-note">No rating, scenario target, expected return, loss probability, 2x verdict, valuation entry ceiling, actionable range, or position-sizing instruction is published in this release.</p>
            </> : <>
            <SectionHeader number="07" title="Valuation and 2x gate" kicker="Price discipline" />
            <div className={`valuation-callout ${isFullPolicy ? "" : "legacy-callout"}`}>
              <StatusPill value={twoXVerdict} />
              <strong>{twoXExplanation}</strong>
              <p>{report.decision.setupBuyRange}</p>
            </div>
            <PriceLadder levels={[
              { label: "Bear", value: bear?.targetPrice ?? null, tone: "negative" },
              { label: "Valuation price", value: report.headlineMetrics.valuationPrice, tone: "caution" },
              ...(isFullPolicy ? [{ label: "Entry ceiling", value: report.decision.valuationEntryCeiling ?? null, tone: "neutral" as const }] : []),
              { label: "Base", value: base?.targetPrice ?? null, tone: "neutral" },
              { label: "Bull", value: bull?.targetPrice ?? null, tone: "positive" },
              { label: "2x required", value: report.headlineMetrics.twoXRequired, tone: "gate" },
            ]} />
            <div className="two-panel-layout valuation-panels">
              <div>
                <h3>Scenario return distribution</h3>
                <ReturnBars rows={report.valuation.scenarios.map((row) => ({ label: row.name, value: row.return }))} />
              </div>
              <div className="valuation-summary-list">
                <div><span>Probability-weighted return</span><strong>{percent(report.headlineMetrics.expectedReturn)}</strong></div>
                <div><span>Downside probability</span><strong>{percent(report.headlineMetrics.probabilityOfLoss)}</strong></div>
                {isFullPolicy ? <div><span>Valuation entry ceiling</span><strong>{money(report.decision.valuationEntryCeiling ?? null)}</strong></div> : null}
                {isFullPolicy ? <div><span>Actionable range</span><strong>{priceRange(report.decision.actionableBuyRange)}</strong></div> : null}
                <div><span>Current / 2x gap</span><strong>{money((report.headlineMetrics.twoXRequired || 0) - (report.headlineMetrics.valuationPrice || 0))}</strong></div>
              </div>
            </div>
            {preprofitPolicy ? (
              <>
                <div className="qualified-valuation-details" aria-label={isPreprofitV5 ? "Qualified V15 claim-aware valuation construction" : "Qualified V4 valuation construction"}>
                  <div>
                    <span className="eyebrow">Frozen peer distribution</span>
                    <strong>{preprofitPolicy.targetBlock.peerYieldDistribution.peerCount} qualified peers · nearest-rank yields</strong>
                    <p>Bear {percent(preprofitPolicy.targetBlock.peerYieldDistribution.q75)} · Base {percent(preprofitPolicy.targetBlock.peerYieldDistribution.q50)} · Bull {percent(preprofitPolicy.targetBlock.peerYieldDistribution.q25)}</p>
                  </div>
                  <div>
                    <span className="eyebrow">Conservative 18-month funding bridge</span>
                    {preprofitV5Policy ? <>
                      <strong>{money(preprofitV5Policy.targetBlock.fundingBridge.commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions, 1)}mm common-value adjustment</strong>
                      <p>Cash {money(preprofitV5Policy.targetBlock.fundingBridge.cashAndEquivalentsUsdMillions, 1)}mm · straight debt/leases/NCI/fixed preferred {money(preprofitV5Policy.targetBlock.fundingBridge.claimsBeforeConvertibleSettlementUsdMillions, 1)}mm · selected OCF {money(preprofitV5Policy.targetBlock.fundingBridge.selectedOperatingCashFlowUsdMillions, 1)}mm · selected cash capex {money(preprofitV5Policy.targetBlock.fundingBridge.selectedCashCapexUsdMillions, 1)}mm. Convertible claims are solved separately in each scenario.</p>
                    </> : preprofitV4Policy ? <>
                      <strong>{money(preprofitV4Policy.targetBlock.fundingBridge.netFundingAdjustmentUsdMillions, 1)}mm net adjustment</strong>
                      <p>Cash {money(preprofitV4Policy.targetBlock.fundingBridge.cashAndEquivalentsUsdMillions, 1)}mm · debt-like claims {money(preprofitV4Policy.targetBlock.fundingBridge.debtLikeClaimsUsdMillions, 1)}mm · selected OCF {money(preprofitV4Policy.targetBlock.fundingBridge.selectedOperatingCashFlowUsdMillions, 1)}mm · selected cash capex {money(preprofitV4Policy.targetBlock.fundingBridge.selectedCashCapexUsdMillions, 1)}mm</p>
                    </> : null}
                  </div>
                  <div>
                    <span className="eyebrow">Point-in-time share denominator</span>
                    <strong>{compactNumber(preprofitPolicy.targetBlock.derived.baseDilutedShares, "mm")} base diluted shares · {preprofitShareCount?.shareCountDate}</strong>
                    <p>{compactNumber(preprofitPolicy.targetBlock.derived.basicSharesOutstanding, "mm")} basic shares + {compactNumber(preprofitPolicy.targetBlock.derived.ordinaryDilutiveShares, "mm")} disclosed ordinary dilutive claims. Coverage: {readableEnum(preprofitShareCount?.coverage.status)} · {readableEnum(preprofitShareCount?.ordinaryDilutionDisposition)}.</p>
                  </div>
                </div>
                <DataTable label="Point-in-time ordinary share-count and dilution ledger">
                  <table><thead><tr><th>Denominator component</th><th>Classification</th><th>Incremental shares</th><th>Valuation treatment</th></tr></thead>
                    <tbody>
                      <tr><th>Point-in-time basic shares outstanding<small>As of {preprofitShareCount?.shareCountDate}</small></th><td>Issued shares at the frozen count date</td><td>{compactNumber(preprofitShareCount?.basicSharesOutstanding.value ?? null, "mm")}</td><td>Included in every scenario</td></tr>
                      {preprofitShareCount?.ordinaryDilutiveClaims.length ? preprofitShareCount.ordinaryDilutiveClaims.map((claim) => <tr key={claim.claimId}><th>{claim.claimId}<small>{readableEnum(claim.claimType)}</small></th><td>Ordinary gross equity claim</td><td>{compactNumber(claim.incrementalShares, "mm")}</td><td>Included in the base denominator before contingent effects</td></tr>) : <tr><th>No ordinary dilutive claims</th><td>Complete issuer claim review</td><td>{compactNumber(0, "mm")}</td><td>No ordinary increment added</td></tr>}
                    </tbody>
                    <tfoot><tr><th>Base diluted denominator</th><td>{readableEnum(preprofitShareCount?.coverage.basis)}</td><td>{compactNumber(preprofitPolicy.targetBlock.derived.baseDilutedShares, "mm")}</td><td>Contingent claims, if any, are added only in their named scenarios</td></tr></tfoot>
                  </table>
                </DataTable>
                <p className="method-note">GAAP diluted weighted-average shares remain a historical period metric. They are not substituted for this point-in-time target-price denominator.</p>
                {preprofitV5Policy ? <>
                  <DataTable label="Controlled capital-claim ledger">
                    <table><thead><tr><th>Claim</th><th>Type</th><th>Reported anchor</th><th>Horizon senior value</th><th>Maximum conversion shares</th><th>Treatment</th></tr></thead>
                      <tbody>{preprofitV5Policy.inputs.targetInputs.capitalClaimBasis.claims.length ? preprofitV5Policy.inputs.targetInputs.capitalClaimBasis.claims.map((claim) => <tr key={claim.claimId}><th>{claim.claimId}<small>As of {preprofitV5Policy.inputs.targetInputs.capitalClaimBasis.claimDate}</small></th><td>{readableEnum(claim.claimType)}</td><td>{money(claim.anchorValue, 1)}mm · {claim.includedInAnchor}</td><td>{money(claim.seniorClaimValue, 1)}mm</td><td>{compactNumber(claim.maximumConversionShares, "mm")}</td><td>{readableEnum(claim.payoffModel)}<small>{readableEnum(claim.distributionTreatment)}</small></td></tr>) : <tr><th>No convertible or preferred claims</th><td colSpan={5}>Complete controlled-claim coverage; no settlement adjustment required.</td></tr>}</tbody>
                    </table>
                  </DataTable>
                  <DataTable label="Claim-aware price-independent valuation scenarios">
                    <table><thead><tr><th>Scenario</th><th>Forward GP / peer yield</th><th>Common-value pool</th><th>Capital-claim settlement</th><th>Post-conversion shares</th><th>Contingent shares</th><th>Target</th><th>Return</th></tr></thead>
                      <tbody>{report.valuation.scenarios.map((row) => <tr key={row.name}><th>{row.name}<small>{row.peerYieldQuantile?.toUpperCase()} peer yield</small></th><td>{money(row.grossProfit ?? null, 1)}mm / {percent(row.forwardGrossProfitYield ?? null)}</td><td>{money(row.commonValuePoolBeforeConvertibleClaims ?? null, 1)}mm</td><td>{row.capitalClaimSettlements?.length ? row.capitalClaimSettlements.map((claim) => <span key={claim.claimId} className="claim-settlement-line">{claim.claimId}: {readableEnum(claim.settlement)} · {money(claim.economicClaimValue, 1)}mm</span>) : "No convertible claims"}</td><td>{compactNumber(row.postConversionShares ?? null, "mm")}</td><td>{compactNumber(row.incrementalContingentShares ?? null, "mm")}</td><td>{money(row.targetPrice)}</td><td className={(row.return || 0) >= 0 ? "number-positive" : "number-negative"}>{percent(row.return)}</td></tr>)}</tbody>
                    </table>
                  </DataTable>
                </> : <DataTable label="Qualified price-independent valuation scenarios">
                  <table><thead><tr><th>Scenario</th><th>Probability</th><th>Forward revenue</th><th>GAAP gross margin</th><th>Forward gross profit</th><th>Peer GP yield</th><th>Net funding</th><th>Scenario diluted shares</th><th>Target</th><th>Return</th></tr></thead>
                    <tbody>{report.valuation.scenarios.map((row) => <tr key={row.name}><th>{row.name}<small>{row.peerYieldQuantile?.toUpperCase()} peer yield</small></th><td>{percent(row.probability)}</td><td>{money(row.revenue ?? null, 1)}mm</td><td>{percent(row.grossMargin ?? null)}</td><td>{money(row.grossProfit ?? null, 1)}mm</td><td>{percent(row.forwardGrossProfitYield ?? null)}</td><td>{money(row.netFundingAdjustment ?? null, 1)}mm</td><td>{compactNumber(row.dilutedShares ?? null, "mm")}</td><td>{money(row.targetPrice)}</td><td className={(row.return || 0) >= 0 ? "number-positive" : "number-negative"}>{percent(row.return)}</td></tr>)}</tbody>
                  </table>
                </DataTable>}
                <DataTable label="Frozen qualified peer gross-profit-yield distribution">
                  <table><thead><tr><th>Peer</th><th>Forward revenue</th><th>GAAP gross margin</th><th>Forward gross profit</th>{preprofitV5Policy ? <><th>Base shares</th><th>Convertible claim value</th></> : null}<th>Enterprise value</th><th>Forward GP yield</th></tr></thead>
                    <tbody>{preprofitPolicy.targetBlock.peerYieldDistribution.observations.map((row) => <tr key={row.peerId}><th>{row.ticker}<small>{row.peerId}</small></th><td>{money(row.forwardRevenueLocalCurrencyMillions, 1)}mm</td><td>{percent(row.forwardGrossMargin)}</td><td>{money(row.forwardGrossProfitLocalCurrencyMillions, 1)}mm</td>{"baseDilutedShares" in row ? <><td>{compactNumber(row.baseDilutedShares, "mm")}</td><td>{money(row.convertibleCapitalClaimValueLocalCurrencyMillions, 1)}mm</td></> : null}<td>{money(row.enterpriseValueLocalCurrencyMillions, 1)}mm</td><td>{percent(row.forwardGrossProfitYield)}</td></tr>)}</tbody>
                  </table>
                </DataTable>
              </>
            ) : (
              <DataTable label="Valuation scenarios">
                <table><thead><tr><th>Scenario</th><th>Probability</th><th>Revenue growth</th><th>EBITDA margin</th><th>Multiple</th><th>Target</th><th>Return</th><th>Read-through</th><th>Context bridge</th></tr></thead>
                  <tbody>{report.valuation.scenarios.map((row) => <tr key={row.name}><th>{row.name}</th><td>{percent(row.probability)}</td><td>{percent(row.revenueGrowth)}</td><td>{percent(row.ebitdaMargin)}</td><td>{row.multiple === null ? "-" : `${row.multiple.toFixed(0)}x`}</td><td>{money(row.targetPrice)}</td><td className={(row.return || 0) >= 0 ? "number-positive" : "number-negative"}>{percent(row.return)}</td><td>{row.notes}</td><td>{row.contextBridgeIds?.length ? <div className="context-source-badges">{row.contextBridgeIds.map((id) => <span key={id}>{id}</span>)}</div> : "—"}</td></tr>)}</tbody>
                </table>
              </DataTable>
            )}
            </>}
          </section>

          <section id="technical" className="report-section">
            <SectionHeader number="08" title="Technical setup" kicker="Timing and risk control">
              <StatusPill value={isFullPolicy || isResearchOnly ? technicalPosture : `${report.technical.action} / ${report.technical.waveConfidence} wave confidence`} />
            </SectionHeader>
            <div className="technical-intro">
              <div><span>Technical close</span><strong>{money(report.technical.currentPrice)}</strong><small>{report.technical.asOfDate}</small></div>
              <div><span>20 / 50 DMA</span><strong>{money(report.technical.dma20)} / {money(report.technical.dma50)}</strong><small>Frozen OHLCV snapshot</small></div>
              <div><span>RSI / ATR</span><strong>{compactNumber(report.technical.rsi)} / {money(report.technical.atr)}</strong><small>14-session Wilder measures</small></div>
              <div><span>Volume versus ADV</span><strong>{report.technical.volumeVsAdv?.toFixed(1)}x</strong><small>{report.technical.relativeStrength}</small></div>
            </div>
            <LineChart data={technicalData} series={[{ key: "close", label: "Close", color: "#1b5f88" }, { key: "dma20", label: "20 DMA", color: "#c46a28" }, { key: "dma50", label: "50 DMA", color: "#26734d" }]} ariaLabel={`${report.identity.ticker} weekly close with 20 and 50 day moving averages`} />
            <div className="technical-ledger">
              <div><span>{isFullPolicy ? "Technical range" : isResearchOnly ? "Monitoring range" : "Legacy buy zone"}</span><p>{isFullPolicy || isResearchOnly ? priceRange(report.decision.technicalBuyRange) : report.technical.buyZone}</p><StatusPill value={isFullPolicy || isResearchOnly ? technicalPosture : report.technical.statusByField.buy_zone || "partial"} /></div>
              <div><span>Support</span><p>{report.technical.support}</p><StatusPill value={report.technical.statusByField.nearest_support || "partial"} /></div>
              <div><span>Resistance</span><p>{report.technical.resistance}</p><StatusPill value={report.technical.statusByField.nearest_resistance || "partial"} /></div>
              <div><span>Gap / retest</span><p>{report.technical.gap} {report.technical.retest}</p><StatusPill value={report.technical.statusByField.breakout_retest_status || "partial"} /></div>
              <div><span>Stop / invalidation</span><p>{report.technical.stop} {report.technical.invalidation}</p><StatusPill value={report.technical.statusByField.stop_level || "partial"} /></div>
              <div className="wave-guardrail"><span>Wave guardrail</span><p><strong>Base:</strong> {report.technical.baseWave}. <strong>Alternate:</strong> {report.technical.alternateWave}.</p><StatusPill value={`${report.technical.waveConfidence} confidence`} /></div>
            </div>
            <p className="method-note">{isResearchOnly ? "Technical levels are monitoring evidence only. They are not a buy recommendation or an actionable entry range." : "Technical analysis affects timing, sizing, stop, and chase/no-chase only. It does not override the filing-backed thesis or valuation model."}</p>
          </section>

          <section id="backtest" className="report-section">
            <SectionHeader number="09" title="Prior-setup backtest" kicker="What the process missed" />
            {!report.backtest.required && !report.backtest.asOfDate ? <div className="evidence-gap-inline"><strong>Prior setup was not reconstructed</strong><p>{report.backtest.applicabilityReason || "No eligible prior setup was identified for this release."}</p></div> : <>
            <div className="backtest-verdict">
              <strong>{report.backtest.required ? "Prior setup reconstructed against its dated evidence." : "Prior-setup review disposition."}</strong>
              <p>{report.backtest.missType}</p>
            </div>
            <div className="backtest-timeline">
              <article><span>{report.backtest.asOfDate}</span><strong>{money(report.backtest.asOfPrice)}</strong><p>{report.backtest.reconstructedRecommendation}</p></article>
              <div className="timeline-hurdle"><span>Reconstructed 2x hurdle</span><strong>{money(report.backtest.reconstructed2xRequiredPrice)}</strong><small>{report.backtest.reconstructed2xGate || "Historical reconstruction"}</small></div>
              <article><span>{report.backtest.landingDate}</span><strong>{money(report.backtest.landingPrice)}</strong><p>{report.backtest.scenarioHit}</p></article>
            </div>
            <div className="two-panel-layout backtest-panels">
              <div>
                <h3>Three-month return</h3>
                <ReturnBars rows={[
                  { label: report.identity.ticker, value: report.backtest.actualReturn, tone: "positive" },
                  { label: report.backtest.benchmarkTicker, value: report.backtest.benchmarkReturn, tone: "neutral" },
                  { label: report.backtest.alternateBenchmarkTicker, value: report.backtest.alternateBenchmarkReturn, tone: "neutral" },
                ]} />
                <p className="relative-callout">Relative to {report.backtest.benchmarkTicker}: <strong>{percent(report.backtest.relativeReturn)}</strong></p>
              </div>
              <div className="backtest-reconstruction">
                <span className="eyebrow">Knowable then</span>
                <p>{report.backtest.reconstructed2xGate}</p>
                <p>{report.backtest.reconstructedTechnicalSetup}</p>
                <small>{report.backtest.notes}</small>
              </div>
            </div>
            <div className="scorecard-row">
              {Object.entries(report.backtest.scorecard).filter(([key]) => key !== "notes").map(([key, value]) => <div key={key}><span>{key.replace(/([A-Z])/g, " $1")}</span><StatusPill value={value} /></div>)}
            </div>
            <div className="learning-callout"><span>Durable learning</span><strong>{report.backtest.learning}</strong></div>
            </>}
          </section>

          <section id="social" className="report-section supporting-section">
            <SectionHeader number="10" title="Social context" kicker="Supporting evidence only" />
            <p className="section-intro">Community activity is used for attention, volatility, and crowding context. It cannot set valuation assumptions or prove customer demand.</p>
            <AnalysisGapCard report={report} family="social_customer_evidence" />
            {report.social.length ? <DataTable label="Social evidence">
              <table><thead><tr><th>Platform / sample</th><th>Activity</th><th>Engagement</th><th>Leaning</th><th>Interpretation</th><th>Status</th></tr></thead>
                <tbody>{report.social.map((row) => <tr key={`${row.platform}-${row.sample}`}><th>{row.platform}<small>{row.sample}</small></th><td>{row.activity}</td><td>{row.likes === null ? "-" : `${row.likes} likes`}<br />{row.replies === null ? "" : `${row.replies} replies`}</td><td>{row.leaning}</td><td>{row.interpretation}</td><td><StatusPill value={row.status} /></td></tr>)}</tbody>
              </table>
            </DataTable> : <div className="evidence-gap-inline"><strong>No social evidence published</strong><p>Do not infer positive, negative, or neutral sentiment from an empty evidence set. Consult the coverage ledger for the declared limitation.</p></div>}
          </section>

          <section id="audit" className="report-section">
            <SectionHeader number="11" title="Sources and readiness checks" kicker="Traceability">
              {hasAuditSheet
                ? <a className="primary-link" href={report.links.googleSheet} target="_blank" rel="noreferrer">Open canonical Google Sheet</a>
                : <span className="primary-link disabled-link">Canonical Google Sheet pending</span>}
            </SectionHeader>
            <div className="audit-summary">
              <div><span>Filing-first sources</span><strong>{report.sources.filter((row) => row.type.includes("sec_")).length}</strong></div>
              <div><span>Total evidence rows</span><strong>{report.sources.length}</strong></div>
              <div><span>Workbook checks</span><strong>{report.checks.length}</strong></div>
              <div><span>Checks needing review</span><strong>{failedChecks.length}</strong></div>
            </div>
            {report.audit.valuationPolicy ? (
              <details className="evidence-details" open>
                <summary>Qualified valuation policy identity and hash bindings</summary>
                <DataTable label="Qualified valuation policy hash bindings">
                  <table><thead><tr><th>Policy</th><th>Method</th><th>Target inputs</th><th>Target block</th><th>Final policy</th></tr></thead>
                    <tbody><tr><th>{report.audit.valuationPolicy.policyId}<small>{report.audit.valuationPolicy.schemaVersion} · {report.audit.valuationPolicy.status}</small></th><td>{report.audit.valuationPolicy.methodVersion}</td><td><code>{report.audit.valuationPolicy.targetInputSha256}</code></td><td><code>{report.audit.valuationPolicy.targetBlockSha256}</code></td><td><code>{report.audit.valuationPolicy.scenarioPolicySha256}</code></td></tr></tbody>
                  </table>
                </DataTable>
              </details>
            ) : null}
            <details className="evidence-details" open>
              <summary>Sources and audit trail</summary>
              <DataTable label="Research sources">
                <table><thead><tr><th>ID / date</th><th>Source</th><th>Type</th><th>Use in report</th><th>Confidence</th></tr></thead>
                  <tbody>{report.sources.map((row) => <tr key={row.id}><th>{row.id}<small>{row.date}</small></th><td>{row.url ? <a href={row.url} target="_blank" rel="noreferrer">{row.name}</a> : row.name}<small>{row.period}</small></td><td>{row.type}</td><td>{row.use}<small>{row.notes}</small></td><td><StatusPill value={row.confidence} /></td></tr>)}</tbody>
                </table>
              </DataTable>
            </details>
            <details className="evidence-details">
              <summary>All {report.checks.length} workbook readiness checks</summary>
              <DataTable label="Workbook readiness checks">
                <table><thead><tr><th>Check</th><th>Status</th><th>Actual</th><th>Expected</th><th>Remediation</th></tr></thead>
                  <tbody>{report.checks.map((row) => <tr key={row.check}><th>{row.check}</th><td><StatusPill value={row.status} /></td><td>{row.actual}</td><td>{row.expected}</td><td>{row.fixHint}<small>{row.notes}</small></td></tr>)}</tbody>
                </table>
              </DataTable>
            </details>
            <footer className="report-footer">
              <p>Published {report.audit.generatedAt.slice(0, 10)} from audited snapshot {report.audit.sourceSnapshot}. Missing data remains labeled partial or blocked.</p>
              <p>This research report supports an investment decision process; it is not personalized financial advice.</p>
            </footer>
          </section>
        </main>
      </div>
    </div>
  );
}
