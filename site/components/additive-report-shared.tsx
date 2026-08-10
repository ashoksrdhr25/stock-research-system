import Link from "next/link";
import type { StockResearchSnapshot } from "../lib/report-types";
import { ReportModeSwitch, type ReportView } from "./report-mode-switch";

export function ResearchViewTopbar({ report, view, label }: { report: StockResearchSnapshot; view: ReportView; label: string }) {
  return (
    <header className="topbar">
      <Link className="site-mark" href="/" aria-label="Stock Research Brief library">
        <span>SR</span><strong>Stock Research Brief</strong>
      </Link>
      <div className="topbar-tools">
        <ReportModeSwitch report={report} view={view} />
        <div className="topbar-meta"><span>{report.identity.ticker}</span><span>{label} {report.identity.analysisDate}</span></div>
      </div>
    </header>
  );
}

export function EvidenceBadges({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  return <div className="evidence-badges" aria-label="Evidence IDs">{ids.map((id) => <span key={id}>{id}</span>)}</div>;
}

export function AdditiveSectionHeader({ number, kicker, title, detail }: { number: string; kicker: string; title: string; detail?: string }) {
  return (
    <header className="additive-section-header">
      <span>{number}</span>
      <div><small>{kicker}</small><h2>{title}</h2>{detail ? <p>{detail}</p> : null}</div>
    </header>
  );
}
