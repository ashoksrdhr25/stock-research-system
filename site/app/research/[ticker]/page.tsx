import type { Metadata } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { ResearchReport } from "../../../components/research-report";
import { DistributionResources } from "../../../components/distribution-resources";
import { reportRegistry } from "../../../data/reports";

type PageProps = {
  params: Promise<{ ticker: string }>;
  searchParams?: Promise<{ view?: string | string[] }>;
};

export function generateStaticParams() {
  return Object.keys(reportRegistry).map((ticker) => ({ ticker }));
}

export async function generateMetadata({ params, searchParams }: PageProps): Promise<Metadata> {
  const { ticker: rawTicker } = await params;
  const ticker = rawTicker.toUpperCase();
  const report = reportRegistry[ticker];
  if (!report) return {};
  const rawView = (await searchParams)?.view;
  const requestedView = Array.isArray(rawView) ? rawView[0] : rawView;
  const view = requestedView === "investment"
    ? "investment"
    : requestedView === "drivers" && report.businessDrivers
      ? "drivers"
      : requestedView === "gtm" && (report.gtmMarket || report.analysisCoverage?.gtm)
        ? "gtm"
        : requestedView === "leadership" && (report.leadershipExecution || report.analysisCoverage?.leadership)
          ? "leadership"
          : requestedView === "context" && report.contextMemo
            ? "context"
            : report.executiveSummary
              ? "summary"
              : report.contextMemo
                ? "context"
                : "investment";
  const requestHeaders = await headers();
  const host = requestHeaders.get("x-forwarded-host") || requestHeaders.get("host") || "localhost:3000";
  const protocol = requestHeaders.get("x-forwarded-proto") || (host.includes("localhost") ? "http" : "https");
  const origin = `${protocol}://${host}`;
  const rating = report.publication.mode === "full"
    ? `${report.decision.recommendationClass} (${report.decision.technicalPosture})`
    : report.publication.mode === "research_only"
      ? `Research published; no investment rating issued (${report.decision.technicalPosture})`
      : `Legacy conclusion: ${report.decision.recommendation}`;
  const title = view === "summary"
    ? `${ticker} Executive Summary | Stock Research Brief`
    : view === "context"
    ? `${ticker} Company Context & Strategy | Stock Research Brief`
    : view === "drivers"
      ? `${ticker} Business Drivers & Projections | Stock Research Brief`
      : view === "gtm"
        ? `${ticker} GTM & Market | Stock Research Brief`
        : view === "leadership"
          ? `${ticker} Leadership & Execution | Stock Research Brief`
          : report.publication.mode === "research_only"
            ? `${ticker} Evidence & Risk Dossier | Stock Research Brief`
            : `${ticker} Investment Research | Stock Research Brief`;
  const description = view === "summary"
    ? `${rating}. One-page synthesis of the source-backed Context, operating drivers, GTM, leadership, and ${report.publication.mode === "research_only" ? "valuation-eligibility conclusion" : "Investment Memo"}.`
    : view === "context" && report.contextMemo
    ? `${report.contextMemo.framing.oneSentenceArc} Operating context only; ${report.publication.mode === "research_only" ? "the Investment Memo preserves the non-valuation evidence and explains why valuation is unavailable" : "valuation and timing remain in the Investment Memo"}.`
    : view === "drivers" && report.businessDrivers
      ? `${report.businessDrivers.summary} Integration status: ${report.businessDrivers.decisionIntegration.status.replaceAll("_", " ")}.`
      : view === "gtm"
        ? report.gtmMarket?.summary || report.analysisCoverage?.gtm?.readerImplication || rating
        : view === "leadership"
          ? report.leadershipExecution?.summary || report.analysisCoverage?.leadership?.readerImplication || rating
      : `${rating}. ${report.publication.mode === "research_only" ? report.decision.valuationStatusExplanation : report.decision.thesis}`;
  return {
    title,
    description,
    openGraph: { title, description, type: "article", url: origin },
    twitter: { card: "summary", title, description },
  };
}

export default async function ResearchPage({ params, searchParams }: PageProps) {
  const { ticker: rawTicker } = await params;
  const report = reportRegistry[rawTicker.toUpperCase()];
  if (!report) notFound();
  const rawView = (await searchParams)?.view;
  const requestedView = Array.isArray(rawView) ? rawView[0] : rawView;
  const view = requestedView === "investment"
    ? "investment"
    : requestedView === "drivers" && report.businessDrivers
      ? "drivers"
      : requestedView === "gtm" && (report.gtmMarket || report.analysisCoverage?.gtm)
        ? "gtm"
        : requestedView === "leadership" && (report.leadershipExecution || report.analysisCoverage?.leadership)
          ? "leadership"
          : requestedView === "context" && report.contextMemo
            ? "context"
            : report.executiveSummary
              ? "summary"
              : report.contextMemo
                ? "context"
                : "investment";
  return <><DistributionResources report={report} /><ResearchReport report={report} view={view} /></>;
}
