import type { Metadata } from "next";
import Link from "next/link";
import { reportRegistry } from "../data/reports";
import type { StockResearchSnapshot } from "../lib/report-types";
import { DistributionResources } from "../components/distribution-resources";
import { ResearchReport } from "../components/research-report";

export const metadata: Metadata = {
  title: "Research Library | Stock Research Brief",
  description: "A self-hosted template for source-backed stock research, audited models, valuation scenarios, and technical setups.",
};

const money = (value: number | null) => value === null
  ? "Pending"
  : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(value);

const percent = (value: number | null) => value === null
  ? "Pending"
  : new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 }).format(value);

const readableEnum = (value?: string | null) => value ? value.replaceAll("_", " ") : "Pending";

function ReportCard({ report }: { report: StockResearchSnapshot }) {
  const isFullPolicy = report.publication.mode === "full";
  const isResearchOnly = report.publication.mode === "research_only";
  const isPreprofitV5 = isFullPolicy && report.publication.valuationPolicyStatus === "preprofit_capital_intensive_v2_qualified";
  const isPreprofitV4 = isFullPolicy && report.publication.valuationPolicyStatus === "preprofit_capital_intensive_v1_qualified";
  const rating = isFullPolicy ? readableEnum(report.decision.recommendationClass) : isResearchOnly ? "No investment rating issued" : report.decision.recommendation || "Legacy conclusion";
  const badge = isPreprofitV5 ? "Qualified V15 claim-aware valuation" : isPreprofitV4 ? "Qualified V4 valuation" : isFullPolicy ? "Current decision format" : isResearchOnly ? "Research published · valuation unavailable" : "Legacy archive";
  return (
    <Link className={`report-library-card ${isResearchOnly ? "research-only-card" : isFullPolicy ? "" : "legacy-card"}`} href={`/research/${report.identity.ticker}`}>
      <div className="library-card-header">
        <span className="library-ticker">{report.identity.ticker}</span>
        <div className="library-card-badges">
          <span className={`publication-badge ${isFullPolicy ? "current" : isResearchOnly ? "research-only" : "legacy"}`}>{badge}</span>
          <span className="library-date">{report.identity.analysisDate}</span>
        </div>
      </div>
      <div className="library-company">
        <span>{report.listedInstrument ? `${report.listedInstrument.exchange} · ${report.listedInstrument.tradingCurrency}` : `${report.identity.benchmark} benchmark`}</span>
        <h3>{report.identity.company}</h3>
      </div>
      <div className="library-decision">
        <span>{isFullPolicy ? "Fundamental rating" : isResearchOnly ? "Research status" : "Historical conclusion"}</span>
        <strong>{rating}</strong>
        <p>{isPreprofitV5 ? `${report.decision.recommendationExplanation} The qualified V15 method constructs price-independent targets from symmetric peer capital-claim economics and solves holder-max convertible settlement by scenario.` : isPreprofitV4 ? `${report.decision.recommendationExplanation} The qualified V4 method constructs price-independent targets from peer forward gross-profit yields and a conservative funding bridge.` : isFullPolicy ? `${report.decision.recommendationExplanation} Valuation method is not yet V13-qualified.` : isResearchOnly ? "The installed valuation policy cannot price this company yet. Operating and technical evidence remains published and auditable." : "Archived methodology; excluded from current-policy evidence and counts."}</p>
      </div>
      <div className="library-card-metrics">
        <div><span>{isResearchOnly ? "Market close" : "Analysis price"}</span><strong>{money(isResearchOnly ? report.headlineMetrics.technicalPrice : report.headlineMetrics.valuationPrice)}</strong></div>
        <div><span>{isFullPolicy ? "Entry ceiling" : isResearchOnly ? "Valuation" : "Legacy base target"}</span><strong>{isResearchOnly ? "Unavailable" : money(isFullPolicy ? report.decision.valuationEntryCeiling ?? null : report.headlineMetrics.baseTarget)}</strong></div>
        <div><span>{isFullPolicy ? "Change to ceiling" : isResearchOnly ? "Technical timing" : "Legacy expected return"}</span><strong>{isResearchOnly ? readableEnum(report.decision.technicalPosture) : percent(isFullPolicy ? report.decision.distanceToBuy?.percentGap ?? null : report.headlineMetrics.expectedReturn)}</strong></div>
      </div>
      {isFullPolicy || isResearchOnly ? (
        <div className="library-policy-axes">
          <span>Timing: {readableEnum(report.decision.technicalPosture)}</span>
          <span>Evidence: {readableEnum(report.decision.evidenceConfidence)}</span>
          <span>{isResearchOnly ? "Decision: not issued" : `2x: ${readableEnum(report.decision.twoXVerdict ?? undefined)}`}</span>
        </div>
      ) : null}
      <div className="library-card-footer">
        <span>{isPreprofitV5 ? "Qualified V15 claim-aware valuation · Strong Buy disabled" : isPreprofitV4 ? "Qualified V4 valuation · Strong Buy disabled" : isFullPolicy ? "Strong Buy disabled · valuation calibration pending" : isResearchOnly ? "Targets and returns intentionally unavailable" : "Not current-policy evidence"}</span>
        <strong>{isResearchOnly ? "Open research brief" : report.executiveSummary ? "Open complete research brief" : report.businessDrivers ? "Open Context + Drivers + Memo" : report.contextMemo ? "Open context dossier" : `Open ${report.identity.ticker} report`} →</strong>
      </div>
    </Link>
  );
}

export default function Home() {
  const reports = Object.values(reportRegistry).sort((a, b) =>
    b.identity.analysisDate.localeCompare(a.identity.analysisDate),
  );
  const currentReports = reports.filter((report) => report.publication.mode === "full");
  const qualifiedV5Reports = currentReports.filter((report) => report.publication.valuationPolicyStatus === "preprofit_capital_intensive_v2_qualified");
  const qualifiedV4Reports = currentReports.filter((report) => report.publication.valuationPolicyStatus === "preprofit_capital_intensive_v1_qualified");
  const qualifiedPreprofitReports = [...qualifiedV5Reports, ...qualifiedV4Reports];
  const unqualifiedFullReports = currentReports.filter((report) => !["preprofit_capital_intensive_v1_qualified", "preprofit_capital_intensive_v2_qualified"].includes(report.publication.valuationPolicyStatus));
  const researchOnlyReports = reports.filter((report) => report.publication.mode === "research_only");
  const legacyReports = reports.filter((report) => report.publication.mode === "legacy");
  const latest = currentReports[0];
  const isEmpty = reports.length === 0;
  const distributionReport = reports.length === 1 && reports[0].sitePresentation?.profile === "single_ticker_distribution"
    ? reports[0]
    : null;

  if (distributionReport) return <><DistributionResources report={distributionReport} /><ResearchReport report={distributionReport} view={distributionReport.executiveSummary ? "summary" : distributionReport.contextMemo ? "context" : "investment"} /></>;

  return (
    <div className="library-site">
      <header className="topbar">
        <Link className="site-mark" href="/" aria-label="Stock Research Brief library">
          <span>SR</span>
          <strong>Stock Research Brief</strong>
        </Link>
        <div className="topbar-meta">
          <span>Self-hosted research library</span>
          <span>{`${currentReports.length} decision-format / ${researchOnlyReports.length} research-only / ${legacyReports.length} legacy`}</span>
        </div>
      </header>

      <main className="library-main">
        <section className="library-hero">
          <span className="eyebrow">Source-backed public-equity research</span>
          <h1>{isEmpty ? "Your research library is ready." : "Investment analyses, separated by company."}</h1>
          <p>
            {isEmpty
              ? "This public template contains no company data, spreadsheet identifiers, or investment conclusions. Run the fail-closed research workflow with your own source packet to publish the first synchronized report and audit model."
              : "Each ticker has its own permanent report page, company Context, valuation model, technical setup, catalyst ledger, source trail, and linked audit sheet. Where available, a Business Drivers view makes the operating forecast and sensitivities explicit. Newer releases can also carry a one-page summary, GTM and market view, and challenge-linked leadership assessment."}
          </p>
          <div className="library-summary" aria-label="Research library summary">
            <div><span>Controlled decision format</span><strong>{currentReports.length}</strong></div>
            <div><span>Research-only</span><strong>{researchOnlyReports.length}</strong></div>
            <div><span>Legacy archive</span><strong>{legacyReports.length}</strong></div>
            <div><span>Latest current analysis</span><strong>{latest?.identity.analysisDate || "—"}</strong></div>
            <div><span>Latest current company</span><strong>{latest?.identity.ticker || "—"}</strong></div>
          </div>
        </section>

        {isEmpty ? (
          <section className="library-section" aria-labelledby="empty-library">
            <div className="empty-library-card">
              <span className="eyebrow">Zero-data starting point</span>
              <h2 id="empty-library">No reports have been published</h2>
              <p>The publisher accepts a canonical research packet, verified workbook evidence, and your native Google Sheet URL. It will reject incomplete or internally inconsistent releases before they enter this registry.</p>
              <div className="empty-library-steps" aria-label="Publication workflow">
                <div><span>01</span><strong>Research</strong><small>Build a source-backed company packet.</small></div>
                <div><span>02</span><strong>Verify</strong><small>Audit the model and native Sheet bindings.</small></div>
                <div><span>03</span><strong>Publish</strong><small>Add the synchronized ticker report.</small></div>
              </div>
            </div>
          </section>
        ) : (
        <section className="library-section" aria-labelledby="published-reports">
          <div className="library-section-heading">
            <div>
              <span className="eyebrow">Controlled decision fields</span>
              <h2 id="published-reports">Decision-contract snapshots</h2>
            </div>
            <p>{qualifiedPreprofitReports.length
              ? `${qualifiedPreprofitReports.length} report${qualifiedPreprofitReports.length === 1 ? " uses" : "s use"} a qualified, price-independent pre-profit capital-intensive method.${qualifiedV5Reports.length ? ` ${qualifiedV5Reports.length} uses the V15 symmetric capital-claim lane.` : ""}${unqualifiedFullReports.length ? " Earlier full reports retain their legacy relative valuation disclosure." : ""} Strong Buy remains disabled pending real historical calibration.`
              : "These reports use controlled rating, timing, entry-range, and 2x fields. Their legacy relative valuation method is not V13-qualified, and Strong Buy remains disabled pending real historical calibration."}</p>
          </div>

          <div className="report-library-grid">
            {currentReports.map((report) => <ReportCard report={report} key={report.identity.ticker} />)}
          </div>
        </section>
        )}

        {researchOnlyReports.length ? (
          <section className="library-section research-only-library-section" aria-labelledby="research-only-reports">
            <div className="library-section-heading">
              <div>
                <span className="eyebrow">Audited evidence without a valuation decision</span>
                <h2 id="research-only-reports">Research published without valuation</h2>
              </div>
              <p>These reports preserve Context, operating drivers, financial history, technical monitoring, and audit links while targets, expected returns, ratings, and 2x conclusions remain unavailable.</p>
            </div>
            <div className="report-library-grid">
              {researchOnlyReports.map((report) => <ReportCard report={report} key={report.identity.ticker} />)}
            </div>
          </section>
        ) : null}

        {legacyReports.length ? <section className="library-section legacy-library-section" aria-labelledby="legacy-reports">
          <div className="library-section-heading">
            <div>
              <span className="eyebrow">Historical reference only</span>
              <h2 id="legacy-reports">Legacy archive</h2>
            </div>
            <p>These reports predate the current decision policy. They remain readable but are never counted as comparable current-policy evidence.</p>
          </div>
          <div className="report-library-grid">
            {legacyReports.map((report) => <ReportCard report={report} key={report.identity.ticker} />)}
          </div>
        </section> : null}
      </main>
    </div>
  );
}
