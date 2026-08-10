import Link from "next/link";
import type { StockResearchSnapshot } from "../lib/report-types";

export type ReportView = "summary" | "context" | "drivers" | "gtm" | "leadership" | "investment";

export function ReportModeSwitch({ report, view }: { report: StockResearchSnapshot; view: ReportView }) {
  if (!report.contextMemo) return null;
  const reportPath = `/research/${report.identity.ticker}`;
  return (
    <nav className="report-mode-switch" aria-label="Report mode">
      {report.executiveSummary ? <Link href={reportPath} aria-current={view === "summary" ? "page" : undefined}>Summary</Link> : null}
      <Link href={report.executiveSummary ? `${reportPath}?view=context` : reportPath} aria-current={view === "context" ? "page" : undefined}>Context</Link>
      {report.businessDrivers ? <Link href={`${reportPath}?view=drivers`} aria-current={view === "drivers" ? "page" : undefined}>Business drivers</Link> : null}
      {report.gtmMarket ? <Link href={`${reportPath}?view=gtm`} aria-current={view === "gtm" ? "page" : undefined}>GTM &amp; market</Link> : null}
      {report.leadershipExecution ? <Link href={`${reportPath}?view=leadership`} aria-current={view === "leadership" ? "page" : undefined}>Leadership</Link> : null}
      <Link href={`${reportPath}?view=investment`} aria-current={view === "investment" ? "page" : undefined}>{report.publication.mode === "research_only" ? "Research conclusion" : "Investment memo"}</Link>
    </nav>
  );
}
