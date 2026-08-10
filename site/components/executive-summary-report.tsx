import type { StockResearchSnapshot } from "../lib/report-types";
import { money, percent, StatusPill } from "./report-visuals";
import { EvidenceBadges, ResearchViewTopbar } from "./additive-report-shared";

const readable = (value?: string) => value ? value.replaceAll("_", " ") : "Pending";

function decisionValue(report: StockResearchSnapshot, path: string) {
  const value = path.slice(1).split("/").reduce<unknown>((current, key) => (
    current && typeof current === "object" ? (current as Record<string, unknown>)[key] : undefined
  ), report);
  if (path.endsWith("expectedReturn") || path.endsWith("lossProbability")) return typeof value === "number" ? percent(value) : "Pending";
  if (path.endsWith("valuationEntryCeiling") || path.endsWith("currentPrice")) return typeof value === "number" ? money(value) : "Pending";
  return typeof value === "string" ? readable(value) : String(value ?? "Pending");
}

const decisionLabel = (path: string) => ({
  "/decision/recommendationClass": "Fundamental rating",
  "/decision/technicalPosture": "Technical timing",
  "/decision/twoXVerdict": "2x verdict",
  "/decision/expectedReturn": "Expected return",
  "/decision/lossProbability": "Probability of loss",
  "/decision/valuationEntryCeiling": "Entry ceiling",
  "/decision/investmentDecisionStatus": "Investment status",
  "/decision/evidenceConfidence": "Evidence confidence",
  "/decision/currentPrice": "Market close",
  "/decision/valuationStatusExplanation": "Valuation availability",
  "/decision/valuationUnlockCondition": "Decision unlock",
  "/decision/falsifier": "Falsifier",
}[path] || path);

export function ExecutiveSummaryReport({ report }: { report: StockResearchSnapshot }) {
  const summary = report.executiveSummary!;
  const isResearchOnly = report.publication.mode === "research_only";
  const claims = new Map((report.contextClaims || []).map((item) => [item.claimId, item]));
  const businessTakeaways = new Map((report.businessDrivers?.integratedTakeaways || []).map((item) => [item.takeawayId, item]));
  const gtmTakeaways = new Map(report.gtmMarket!.integratedTakeaways.map((item) => [item.takeawayId, item]));
  const challenges = new Map(report.leadershipExecution!.challenges.map((item) => [item.challengeId, item]));
  const assessments = new Map(report.leadershipExecution!.assessments.map((item) => [item.challengeId, item]));
  const businessMonitoring = new Map((report.businessDrivers?.monitoring || []).map((item) => [item.itemId, item]));
  const gtmMonitoring = new Map(report.gtmMarket!.monitoring.map((item) => [item.itemId, item]));
  const leadershipMonitoring = new Map(report.leadershipExecution!.monitoring.map((item) => [item.itemId, item]));
  const watchMaps = { business_monitoring: businessMonitoring, gtm_monitoring: gtmMonitoring, leadership_monitoring: leadershipMonitoring } as const;

  return (
    <div className={`research-site additive-site executive-summary-site ${isResearchOnly ? "research-only-site" : ""}`}>
      <ResearchViewTopbar report={report} view="summary" label="Summary" />
      <main className="executive-summary-main">
        <section className="executive-summary-hero">
          <div><span className="eyebrow">{isResearchOnly ? "One-page research map" : "One-page decision map"} / {summary.asOfDate}</span><h1>{report.identity.company}</h1><p>{report.identity.question}</p></div>
          <div className="summary-boundary"><strong>{isResearchOnly ? "Audited research; no valuation decision" : "Canonical synthesis"}</strong><span>{isResearchOnly ? "The operating evidence is published, while targets, expected return, and the 2x assessment remain intentionally unavailable." : "Every decision, fact, and watch item below resolves to another validated report view."}</span></div>
        </section>

        <section className="summary-decision-strip" aria-label="Canonical decision facts">
          {summary.decisionFieldPaths.filter((path) => !path.endsWith("falsifier") && !(isResearchOnly && path.endsWith("valuationUnlockCondition"))).map((path) => (
            <article key={path}><span>{decisionLabel(path)}</span><strong>{decisionValue(report, path)}</strong></article>
          ))}
        </section>

        <section className="summary-dimension-grid" aria-label="Research dimensions">
          <article>
            <span>01 / Context</span><h2>What shaped the company</h2>
            {summary.contextClaimIds.map((id) => { const item = claims.get(id)!; return <div key={id}><strong>{item.claim}</strong><small>{readable(item.epistemicStatus)} · {readable(item.confidence)}</small><EvidenceBadges ids={[id, ...item.sourceIds]} /></div>; })}
          </article>
          <article>
            <span>02 / Business drivers</span><h2>What must work</h2>
            {summary.businessTakeawayIds.map((id) => { const item = businessTakeaways.get(id)!; return <div key={id}><strong>{item.headline}</strong><p>{item.finding}</p><EvidenceBadges ids={[id, ...item.driverIds]} /></div>; })}
          </article>
          <article>
            <span>03 / GTM and market</span><h2>Who buys and why</h2>
            {summary.gtmTakeawayIds.map((id) => { const item = gtmTakeaways.get(id)!; return <div key={id}><strong>{item.headline}</strong><p>{item.finding}</p><EvidenceBadges ids={[id, ...item.sourceIds]} /></div>; })}
          </article>
          <article>
            <span>04 / Leadership</span><h2>Can the team deliver</h2>
            {summary.leadershipChallengeIds.map((id) => { const challenge = challenges.get(id)!; const assessment = assessments.get(id)!; return <div key={id}><div className="summary-card-heading"><strong>{challenge.label}</strong><StatusPill value={readable(assessment.read)} /></div><p>{assessment.reasoning}</p><EvidenceBadges ids={[id, ...assessment.proofPointIds]} /></div>; })}
          </article>
        </section>

        <section className="summary-watch-grid">
          <div className="summary-falsifier"><span>{isResearchOnly ? "What unlocks an investment decision" : "What changes the call"}</span><strong>{decisionValue(report, isResearchOnly ? "/decision/valuationUnlockCondition" : "/decision/falsifier")}</strong>{isResearchOnly ? <p><strong>Falsifier:</strong> {decisionValue(report, "/decision/falsifier")}</p> : null}</div>
          <div className="summary-watch-list"><span>What to watch next</span>{summary.watchReferences.map((reference) => {
            const item = watchMaps[reference.kind].get(reference.id)!;
            const readThrough = "investmentImpact" in item ? item.investmentImpact : item.executionReadThrough;
            return <article key={`${reference.kind}:${reference.id}`}><strong>{item.observable}</strong><p>{item.threshold}</p><small>{readThrough}</small><EvidenceBadges ids={[reference.id]} /></article>;
          })}</div>
        </section>
      </main>
    </div>
  );
}
