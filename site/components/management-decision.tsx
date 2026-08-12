import type { StockResearchSnapshot } from "../lib/report-types";
import { money } from "./report-visuals";

const inRange = (price: number | null, range?: [number, number] | null) => (
  price !== null && Boolean(range) && price >= range![0] && price <= range![1]
);

export const managementPriceRange = (range?: [number, number] | null) => (
  range ? `${money(range[0])}–${money(range[1])}` : "No actionable range"
);

export type ManagementAction = {
  label: string;
  tone: "go" | "wait" | "withheld";
  rationale: string;
  capitalAction: string;
  currentPrice: number | null;
  actionableRange: [number, number] | null;
  valuationOnlyCeiling: number | null;
};

/**
 * Resolve one reader-facing action from canonical decision fields. This helper
 * never upgrades a research-only or legacy report into an investment decision.
 */
export function deriveManagementAction(report: StockResearchSnapshot): ManagementAction {
  const currentPrice = report.decision.currentPrice
    ?? report.headlineMetrics.valuationPrice
    ?? report.headlineMetrics.technicalPrice
    ?? null;
  const actionableRange = report.decision.actionableBuyRange ?? null;
  const valuationOnlyCeiling = report.decision.valuationEntryCeiling ?? null;

  if (report.publication.mode === "research_only") {
    return {
      label: "NO INVESTMENT DECISION",
      tone: "withheld",
      rationale: report.decision.valuationStatusExplanation
        || "The research is published, but the qualified policy set does not support a valuation decision.",
      capitalAction: "Use this release for monitoring and diligence only; do not treat it as a capital-allocation instruction.",
      currentPrice,
      actionableRange: null,
      valuationOnlyCeiling: null,
    };
  }

  if (report.publication.mode !== "full") {
    return {
      label: "ARCHIVED — NO CURRENT ACTION",
      tone: "withheld",
      rationale: "This snapshot predates the controlled decision contract and is retained for historical reference.",
      capitalAction: "Use a current-policy release before allocating new capital.",
      currentPrice,
      actionableRange: null,
      valuationOnlyCeiling: null,
    };
  }

  const rating = report.decision.recommendationClass;
  const technicalPosture = report.decision.technicalPosture;
  const priceSupportsEntry = inRange(currentPrice, actionableRange);
  const entrySupported = rating === "buy"
    && technicalPosture === "entry_supported"
    && priceSupportsEntry;

  if (entrySupported) {
    return {
      label: "ENTRY SUPPORTED",
      tone: "go",
      rationale: `The controlled rating is BUY and the snapshot price ${money(currentPrice)} is inside the actionable range ${managementPriceRange(actionableRange)} with technical confirmation.`,
      capitalAction: report.decision.maxPositionSize || "Follow the sizing limit in the canonical decision record.",
      currentPrice,
      actionableRange,
      valuationOnlyCeiling,
    };
  }

  const ratingLabel = rating ? rating.toUpperCase() : "NOT ISSUED";
  const priceReason = actionableRange
    ? `${money(currentPrice)} is outside the actionable range ${managementPriceRange(actionableRange)}`
    : "there is no valuation/technical overlap";
  const timingReason = technicalPosture === "entry_supported"
    ? priceReason
    : `technical timing is ${String(technicalPosture || "not supported").replaceAll("_", " ")}`;
  return {
    label: rating === "watch" ? "WATCH — NO ENTRY TODAY" : "NO ENTRY TODAY",
    tone: "wait",
    rationale: `The controlled policy output is ${ratingLabel}, but ${timingReason}. A valuation ceiling by itself is not an entry signal.`,
    capitalAction: "Allocate no new capital at this snapshot; re-underwrite only when the stated entry conditions are met.",
    currentPrice,
    actionableRange,
    valuationOnlyCeiling,
  };
}

export function ManagementActionBanner({ report, compact = false }: { report: StockResearchSnapshot; compact?: boolean }) {
  const action = deriveManagementAction(report);
  const hasControlledValuation = report.publication.mode === "full";
  return (
    <section className={`management-action-banner ${action.tone} ${compact ? "compact" : ""}`} aria-label="Portfolio action">
      <div className="management-action-call">
        <span>Portfolio action</span>
        <strong>{action.label}</strong>
        <p>{action.rationale}</p>
        <small>{action.capitalAction}</small>
      </div>
      <dl className="management-price-bridge">
        <div><dt>Current price</dt><dd>{money(action.currentPrice)}</dd></div>
        {hasControlledValuation ? <>
          <div><dt>Actionable range</dt><dd>{managementPriceRange(action.actionableRange)}</dd></div>
          <div><dt>Valuation-only ceiling</dt><dd>{money(action.valuationOnlyCeiling)}</dd></div>
        </> : <>
          <div><dt>Investment status</dt><dd>{report.publication.mode === "research_only" ? "Not issued" : "Archived"}</dd></div>
          <div><dt>Valuation output</dt><dd>Withheld</dd></div>
        </>}
      </dl>
    </section>
  );
}
