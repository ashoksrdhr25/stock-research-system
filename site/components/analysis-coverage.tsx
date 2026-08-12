import type {
  AnalysisCoverageItem,
  AnalysisCoverageKey,
  StockResearchSnapshot,
} from "../lib/report-types";
import { EvidenceBadges } from "./additive-report-shared";
import { StatusPill } from "./report-visuals";

const LABELS: Record<AnalysisCoverageKey, string> = {
  financials: "Financial history",
  earnings_catalysts: "Earnings and catalysts",
  balance_sheet: "Balance sheet and capital structure",
  market_landscape: "Market landscape",
  competition: "Competitive position",
  game_theory: "Game theory",
  social_customer_evidence: "Social and customer evidence",
  business_drivers: "Business Drivers",
  gtm: "GTM and market",
  leadership: "Leadership and execution",
};

const hasRows = (value: unknown) => Array.isArray(value) && value.length > 0;

function inferredFamily(report: StockResearchSnapshot, family: AnalysisCoverageKey): AnalysisCoverageItem {
  const complete = {
    financials: hasRows(report.financials.rows),
    earnings_catalysts: hasRows(report.earnings.rows) || hasRows(report.earnings.catalysts),
    balance_sheet: hasRows(report.balanceSheet.history) || hasRows(report.balanceSheet.debtSchedule),
    market_landscape: hasRows(report.marketLandscape.lanes) || hasRows(report.marketLandscape.historicalWinners),
    competition: hasRows(report.competition.powers) || hasRows(report.competition.landscape),
    game_theory: hasRows(report.gameTheory.players) || hasRows(report.gameTheory.games),
    social_customer_evidence: hasRows(report.social) || Boolean(report.gtmMarket?.sentiment?.observations.length),
    business_drivers: Boolean(report.businessDrivers),
    gtm: Boolean(report.gtmMarket),
    leadership: Boolean(report.leadershipExecution),
  }[family];
  return {
    materiality: "material",
    status: complete ? "complete" : "insufficient_disclosure",
    rationale: complete
      ? `${LABELS[family]} is populated in this published snapshot.`
      : `${LABELS[family]} is not populated in this snapshot; no conclusion should be inferred from the empty surface.`,
    sourceIds: [],
    knownOmissions: complete ? [] : [`No published ${LABELS[family].toLowerCase()} evidence.`],
    readerImplication: complete
      ? "Use the linked section and its evidence trace."
      : "Treat this as an explicit diligence gap, not as evidence that the risk or opportunity is absent.",
  };
}

export function resolvedAnalysisCoverage(report: StockResearchSnapshot) {
  return (Object.keys(LABELS) as AnalysisCoverageKey[]).map((family) => report.analysisCoverage?.[family] || inferredFamily(report, family));
}

export function AnalysisGapCard({ report, family }: { report: StockResearchSnapshot; family: AnalysisCoverageKey }) {
  const item = report.analysisCoverage?.[family] || inferredFamily(report, family);
  if (item.status === "complete") return null;
  return (
    <div className="evidence-gap-inline" role="note">
      <strong>{LABELS[family]}: {item.status.replaceAll("_", " ")}</strong>
      <p>{item.rationale}</p>
      {item.knownOmissions.length ? <ul>{item.knownOmissions.map((omission) => <li key={omission}>{omission}</li>)}</ul> : null}
      <small>{item.readerImplication}{report.analysisCoverage ? "" : " Legacy inference only; no canonical coverage disposition is present."}</small>
    </div>
  );
}

export function AnalysisCoveragePanel({ report, compact = false }: { report: StockResearchSnapshot; compact?: boolean }) {
  const rows = resolvedAnalysisCoverage(report);
  const isCanonical = Boolean(report.analysisCoverage);
  const gaps = rows.filter((item) => item.status !== "complete" && item.materiality !== "not_material");
  if (!report.analysisCoverage && report.publication.mode !== "research_only") return null;
  return (
    <section className={`analysis-coverage-panel ${compact ? "compact" : ""}`} aria-label="Analysis coverage and evidence gaps">
      <header>
        <div><span className="eyebrow">{isCanonical ? "Canonical coverage ledger" : "Legacy coverage preview"}</span><h2>{gaps.length ? `${gaps.length} material evidence gap${gaps.length === 1 ? "" : "s"}` : isCanonical ? "All declared analysis families covered" : "Published surfaces appear populated"}</h2></div>
        <p>{isCanonical ? "Missing evidence stays visible. An empty section never silently becomes a neutral investment conclusion." : "Inferred from the rendered legacy payload; this is not a canonical coverage disposition and does not satisfy the packet 1.9 contract."}</p>
      </header>
      <div className="analysis-coverage-grid">
        {rows.map((item, index) => {
          const family = (Object.keys(LABELS) as AnalysisCoverageKey[])[index];
          return (
          <article className={`coverage-${item.status}`} key={family}>
            <div><strong>{LABELS[family]}</strong><StatusPill value={item.status.replaceAll("_", " ")} /></div>
            <p>{item.rationale}</p>
            {item.knownOmissions.length ? <details><summary>{item.knownOmissions.length} known omission{item.knownOmissions.length === 1 ? "" : "s"}</summary><ul>{item.knownOmissions.map((omission) => <li key={omission}>{omission}</li>)}</ul></details> : null}
            <small>{item.readerImplication}</small>
            <EvidenceBadges ids={item.sourceIds} />
          </article>
        )})}
      </div>
    </section>
  );
}
