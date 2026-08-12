import type { StockResearchSnapshot } from "../lib/report-types";
import { money, percent, StatusPill } from "./report-visuals";
import { EvidenceBadges, ResearchViewTopbar } from "./additive-report-shared";
import { AnalysisCoveragePanel, AnalysisGapCard } from "./analysis-coverage";
import { deriveManagementAction, ManagementActionBanner } from "./management-decision";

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

const evidenceLabel = (value: string) => ({
  assumption: "Assumed",
  allocation: "Allocated",
  backsolve: "Backsolved",
  derived: "Derived",
  hypothesis: "Hypothesis",
  inferred: "Inferred",
  observed: "Reported / observed",
  proxy: "Proxy",
  reported: "Reported",
  scenario: "Scenario",
  sourced: "Source-backed",
}[value] || readable(value));

function EvidenceClassTag({ value }: { value: string }) {
  return <span className={`evidence-class-tag evidence-${value}`}>{evidenceLabel(value)}</span>;
}

function AuditTrace({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  return <details className="inline-audit-trace"><summary>Evidence trace</summary><EvidenceBadges ids={ids} /></details>;
}

function latestOfficialSourcePack(report: StockResearchSnapshot) {
  const latestEarnings = [...report.earnings.rows]
    .filter((row) => row.date)
    .sort((left, right) => left.date.localeCompare(right.date))
    .at(-1);
  if (!latestEarnings) return null;
  const ids = [...new Set(latestEarnings.sourceIds.split(";").map((id) => id.trim()).filter(Boolean))];
  const sources = ids
    .map((id) => report.sources.find((source) => source.id === id))
    .filter((source): source is NonNullable<typeof source> => Boolean(source?.url))
    .filter((source) => /(?:primary|company_ir|company_filing|regulator|exchange|sec_|earnings|annual_report|quarterly_report|shareholder|datasheet|webcast|replay)/i.test(`${source.confidence} ${source.type}`))
    .map((source) => ({
      ...source,
      role: /(?:call|webcast|replay)/i.test(`${source.type} ${source.name}`) ? "Management commentary" : "Reported data",
    }));
  return sources.length ? { period: latestEarnings.period, sources } : null;
}

export function ExecutiveSummaryReport({ report }: { report: StockResearchSnapshot }) {
  const summary = report.executiveSummary!;
  const isResearchOnly = report.publication.mode === "research_only";
  const action = deriveManagementAction(report);
  const claims = new Map((report.contextClaims || []).map((item) => [item.claimId, item]));
  const businessTakeaways = new Map((report.businessDrivers?.integratedTakeaways || []).map((item) => [item.takeawayId, item]));
  const gtmTakeaways = new Map((report.gtmMarket?.integratedTakeaways || []).map((item) => [item.takeawayId, item]));
  const challenges = new Map((report.leadershipExecution?.challenges || []).map((item) => [item.challengeId, item]));
  const assessments = new Map((report.leadershipExecution?.assessments || []).map((item) => [item.challengeId, item]));
  const businessMonitoring = new Map((report.businessDrivers?.monitoring || []).map((item) => [item.itemId, item]));
  const gtmMonitoring = new Map((report.gtmMarket?.monitoring || []).map((item) => [item.itemId, item]));
  const leadershipMonitoring = new Map((report.leadershipExecution?.monitoring || []).map((item) => [item.itemId, item]));
  const watchMaps = { business_monitoring: businessMonitoring, gtm_monitoring: gtmMonitoring, leadership_monitoring: leadershipMonitoring } as const;
  const selectedBusinessTakeaways = summary.businessTakeawayIds.map((id) => businessTakeaways.get(id)).filter(Boolean);
  const selectedGtmTakeaways = summary.gtmTakeawayIds.map((id) => gtmTakeaways.get(id)).filter(Boolean);
  const changedTakeaway = selectedBusinessTakeaways[0];
  const whyTakeaway = selectedBusinessTakeaways[1] || selectedGtmTakeaways[0];
  const officialSourcePack = latestOfficialSourcePack(report);

  return (
    <div className={`research-site additive-site executive-summary-site ${isResearchOnly ? "research-only-site" : ""}`}>
      <ResearchViewTopbar report={report} view="summary" label="Summary" />
      <main className="executive-summary-main">
        <section className="executive-summary-hero">
          <div><span className="eyebrow">{isResearchOnly ? "One-page research map" : "One-page decision map"} / Management brief / {summary.asOfDate}</span><h1>{report.identity.company}</h1><p>{report.decision.thesis}</p></div>
          <div className="summary-boundary"><strong>{isResearchOnly ? "Audited research; no valuation decision" : "Canonical synthesis"}</strong><span>{isResearchOnly ? "The declared non-valuation evidence is published with any disclosure gaps kept visible; targets, expected return, and the 2x assessment remain intentionally unavailable." : "The controlled rating is an analytical output. The portfolio action also requires price and technical entry conditions."}</span></div>
        </section>

        <ManagementActionBanner report={report} />

        {officialSourcePack ? <section className="official-source-pack" aria-label={`Official ${officialSourcePack.period} source pack`}>
          <div><span className="eyebrow">Official update source pack</span><strong>{officialSourcePack.period}: reported evidence and management context</strong><p>Filings and official data control reported figures. Call materials add management context and are not treated as independently verified operating data.</p></div>
          <nav aria-label={`${officialSourcePack.period} source links`}>{officialSourcePack.sources.map((source) => <a key={source.id} href={source.url!} target="_blank" rel="noreferrer"><span>{source.name}</span><small>{source.role}</small></a>)}</nav>
        </section> : null}

        <section className="management-synthesis-grid" aria-label="Management synthesis">
          <article><span>What changed</span><strong>{changedTakeaway?.headline || report.earnings.rows.at(-1)?.guidance || "The operating evidence has been refreshed."}</strong><p>{changedTakeaway?.finding || report.earnings.rows.at(-1)?.readThrough || report.decision.baseCase || report.decision.thesis}</p><EvidenceClassTag value={changedTakeaway?.evidenceClass || "reported"} /></article>
          <article><span>Why it matters</span><strong>{whyTakeaway?.headline || "The operating path determines whether growth creates owner value."}</strong><p>{whyTakeaway?.investmentImplication || whyTakeaway?.finding || report.decision.primaryDownside || report.decision.primaryWayToBeWrong}</p><EvidenceClassTag value={whyTakeaway && "evidenceClass" in whyTakeaway ? whyTakeaway.evidenceClass : "inferred"} /></article>
          <article className={`management-next-action ${action.tone}`}><span>What to do now</span><strong>{action.label}</strong><p>{action.capitalAction}</p><EvidenceClassTag value="derived" /></article>
        </section>

        <AnalysisCoveragePanel report={report} compact />

        <details className="summary-policy-audit">
          <summary>Controlled policy outputs <small>These fields do not override the portfolio action above.</small></summary>
          <section className="summary-decision-strip" aria-label="Canonical decision facts">
            {summary.decisionFieldPaths.filter((path) => !path.endsWith("falsifier") && !(isResearchOnly && path.endsWith("valuationUnlockCondition"))).map((path) => (
              <article key={path}><span>{decisionLabel(path)}</span><strong>{decisionValue(report, path)}</strong></article>
            ))}
          </section>
        </details>

        <details className="summary-workstream-evidence">
          <summary>Decision support by workstream <small>Expand for operating, customer, execution, and strategic evidence.</small></summary>
          <section className="summary-dimension-grid" aria-label="Research dimensions">
          <article>
            <span>01 / Operating model</span><h2>What must work</h2>
            {summary.businessTakeawayIds.map((id) => { const item = businessTakeaways.get(id)!; return <div key={id}><div className="summary-card-heading"><strong>{item.headline}</strong><EvidenceClassTag value={item.evidenceClass} /></div><p>{item.finding}</p><AuditTrace ids={[id, ...item.driverIds, ...item.sourceIds]} /></div>; })}
          </article>
          <article>
            <span>02 / Customers &amp; GTM</span><h2>Who buys and why</h2>
            {report.gtmMarket ? summary.gtmTakeawayIds.map((id) => { const item = gtmTakeaways.get(id)!; return <div key={id}><div className="summary-card-heading"><strong>{item.headline}</strong><EvidenceClassTag value="sourced" /></div><p>{item.finding}</p><AuditTrace ids={[id, ...item.sourceIds]} /></div>; }) : <AnalysisGapCard report={report} family="gtm" />}
          </article>
          <article>
            <span>03 / Execution</span><h2>Can the team deliver</h2>
            {report.leadershipExecution ? summary.leadershipChallengeIds.map((id) => { const challenge = challenges.get(id)!; const assessment = assessments.get(id)!; return <div key={id}><div className="summary-card-heading"><strong>{challenge.label}</strong><StatusPill value={readable(assessment.read)} /></div><p>{assessment.reasoning}</p><EvidenceClassTag value="inferred" /><AuditTrace ids={[id, ...assessment.proofPointIds]} /></div>; }) : <AnalysisGapCard report={report} family="leadership" />}
          </article>
          <article>
            <span>04 / Strategic context</span><h2>What shaped the company</h2>
            {summary.contextClaimIds.map((id) => { const item = claims.get(id)!; return <div key={id}><div className="summary-card-heading"><strong>{item.claim}</strong><EvidenceClassTag value={item.epistemicStatus} /></div><small>{readable(item.confidence)} confidence</small><AuditTrace ids={[id, ...item.sourceIds]} /></div>; })}
          </article>
          </section>
        </details>

        <section className="summary-watch-grid">
          <div className="summary-falsifier"><span>{isResearchOnly ? "What unlocks an investment decision" : "What changes the call"}</span><strong>{decisionValue(report, isResearchOnly ? "/decision/valuationUnlockCondition" : "/decision/falsifier")}</strong>{isResearchOnly ? <p><strong>Falsifier:</strong> {decisionValue(report, "/decision/falsifier")}</p> : null}</div>
          <div className="summary-watch-list"><span>What to watch next</span>{summary.watchReferences.length ? summary.watchReferences.map((reference) => {
            const item = watchMaps[reference.kind].get(reference.id)!;
            const readThrough = "investmentImpact" in item ? item.investmentImpact : item.executionReadThrough;
            return <article key={`${reference.kind}:${reference.id}`}><strong>{item.observable}</strong><p>{item.threshold}</p><small>{readThrough}</small><EvidenceBadges ids={[reference.id]} /></article>;
          }) : <p>No monitor surface is available. Use the coverage ledger to see which evidence must be added before the next review.</p>}</div>
        </section>
      </main>
    </div>
  );
}
