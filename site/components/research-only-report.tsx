import Link from "next/link";
import type { StockResearchSnapshot } from "../lib/report-types";
import { EvidenceBadges, ResearchViewTopbar } from "./additive-report-shared";
import { money, StatusPill } from "./report-visuals";

const readable = (value?: string | null) => value ? value.replaceAll("_", " ") : "Unavailable";
const range = (value?: [number, number] | null) => value ? `${money(value[0])}–${money(value[1])}` : "Unavailable";

export function ResearchOnlyReport({ report }: { report: StockResearchSnapshot }) {
  const eligibility = report.valuation.eligibility!;
  return (
    <div className="research-site additive-site research-only-site">
      <ResearchViewTopbar report={report} view="investment" label="Research conclusion" />
      <main className="research-only-main">
        <section className="research-only-hero">
          <div>
            <span className="eyebrow">Research conclusion / {report.identity.analysisDate}</span>
            <h1>{report.identity.company} <span>({report.identity.ticker})</span></h1>
            <p>{report.decision.thesis}</p>
          </div>
          <div className="research-only-status-card">
            <span>Investment status</span>
            <strong>No investment rating issued</strong>
            <StatusPill value={readable(report.decision.technicalPosture)} />
          </div>
        </section>

        <section className="research-only-banner" role="note">
          <strong>Research published; investment decision withheld</strong>
          <span>The installed valuation policy cannot price this company yet. Context, operating drivers, financial history, and technical evidence are published; target, expected return, 2x verdict, and valuation-derived entry range are intentionally unavailable.</span>
        </section>

        <section className="research-only-axis-grid" aria-label="Research-only status">
          <article><span>Research status</span><strong>{readable(report.decision.investmentDecisionStatus)}</strong><small>Audited evidence remains available</small></article>
          <article><span>Market close</span><strong>{money(report.decision.currentPrice ?? null)}</strong><small>{report.headlineMetrics.technicalPriceAsOf}</small></article>
          <article><span>Technical timing</span><strong>{readable(report.decision.technicalPosture)}</strong><small>Monitoring overlay only</small></article>
          <article><span>Technical range</span><strong>{range(report.decision.technicalBuyRange)}</strong><small>Not a valuation-derived entry range</small></article>
        </section>

        <section className="research-only-section">
          <header><span className="eyebrow">Policy boundary</span><h2>Why valuation is unavailable</h2></header>
          <div className="research-only-policy-grid">
            <article>
              <span>Current conclusion</span>
              <strong>{report.decision.valuationStatusExplanation}</strong>
              <EvidenceBadges ids={eligibility.sourceIds} />
            </article>
            <article>
              <span>What unlocks a decision</span>
              <strong>{report.decision.valuationUnlockCondition}</strong>
              <small>{eligibility.blockerClass.replaceAll("_", " ")}</small>
            </article>
          </div>
          <div className="research-only-attempts" aria-label="Valuation policy paths reviewed">
            {eligibility.attemptedModes.map((attempt) => (
              <article key={attempt.mode}>
                <div><strong>{readable(attempt.mode)}</strong><StatusPill value={readable(attempt.result)} /></div>
                <p>{attempt.reason}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="research-only-section research-only-technical">
          <header><span className="eyebrow">Monitoring overlay</span><h2>Technical evidence remains separate</h2></header>
          <div className="research-only-technical-grid">
            <article><span>Close</span><strong>{money(report.technical.currentPrice)}</strong><small>{report.technical.asOfDate}</small></article>
            <article><span>Support</span><strong>{report.technical.support || "See audit sheet"}</strong></article>
            <article><span>Resistance</span><strong>{report.technical.resistance || "See audit sheet"}</strong></article>
            <article><span>Posture</span><strong>{readable(report.technical.posture)}</strong></article>
          </div>
          <p className="research-only-caveat">Technical levels are available for monitoring only and are not a buy recommendation.</p>
        </section>

        <section className="research-only-section research-only-conclusion">
          <header><span className="eyebrow">Research conclusion</span><h2>What the evidence says—and what would change it</h2></header>
          <div className="research-only-conclusion-grid">
            <article><span>Operating thesis</span><p>{report.decision.thesis}</p></article>
            <article><span>Primary downside</span><p>{report.decision.primaryDownside}</p></article>
            <article><span>Falsifier</span><p>{report.decision.falsifier}</p></article>
            <article><span>Next review</span><p>{report.decision.nextReview}</p></article>
          </div>
          <div className="research-only-actions">
            <Link href={`/research/${report.identity.ticker}?view=context`}>Open Context</Link>
            {report.businessDrivers ? <Link href={`/research/${report.identity.ticker}?view=drivers`}>Open Business Drivers</Link> : null}
            <a href={report.links.googleSheet} target="_blank" rel="noreferrer">Open audit sheet</a>
            {report.links.driverModel ? <a href={report.links.driverModel} target="_blank" rel="noreferrer">Open driver model</a> : null}
          </div>
        </section>
      </main>
    </div>
  );
}
