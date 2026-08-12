import type { StockResearchSnapshot } from "../lib/report-types";

export function DistributionResources({ report }: { report: StockResearchSnapshot }) {
  const presentation = report.sitePresentation;
  if (presentation?.profile !== "single_ticker_distribution" || !presentation.downloads?.length) return null;
  return (
    <aside className="distribution-resources" aria-label="Research distribution package">
      <div>
        <span>{presentation.title || `${report.identity.company} research package`}</span>
        <strong>{presentation.subtitle || "Report and explicitly bound supporting files"}</strong>
      </div>
      <nav aria-label="Research package downloads">
        {presentation.downloads.map((resource) => (
          <a href={resource.url} download key={resource.id}>{resource.label}</a>
        ))}
      </nav>
    </aside>
  );
}
