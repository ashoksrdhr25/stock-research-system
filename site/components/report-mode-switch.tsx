import Link from "next/link";
import type { StockResearchSnapshot } from "../lib/report-types";

export type ReportView = "summary" | "context" | "drivers" | "gtm" | "leadership" | "investment";

export function ReportModeSwitch({ report, view }: { report: StockResearchSnapshot; view: ReportView }) {
  if (!report.contextMemo) return null;
  const reportPath = `/research/${report.identity.ticker}`;
  return (
    <nav className="report-mode-switch" aria-label="Report mode">
      {report.executiveSummary ? <Link href={reportPath} aria-current={view === "summary" ? "page" : undefined}>{report.publication.mode === "research_only" ? "Research brief" : "Decision brief"}</Link> : null}
      {report.businessDrivers ? <Link href={`${reportPath}?view=drivers`} aria-current={view === "drivers" ? "page" : undefined}>Operating model</Link> : null}
      {report.gtmMarket || report.analysisCoverage?.gtm ? <Link href={`${reportPath}?view=gtm`} aria-current={view === "gtm" ? "page" : undefined}>Customers &amp; GTM</Link> : null}
      {report.leadershipExecution || report.analysisCoverage?.leadership ? <Link href={`${reportPath}?view=leadership`} aria-current={view === "leadership" ? "page" : undefined}>Execution</Link> : null}
      <Link href={`${reportPath}?view=investment`} aria-current={view === "investment" ? "page" : undefined}>{report.publication.mode === "research_only" ? "Evidence & risk" : "Valuation & risk"}</Link>
      <Link href={report.executiveSummary ? `${reportPath}?view=context` : reportPath} aria-current={view === "context" ? "page" : undefined}>Strategic context</Link>
    </nav>
  );
}
