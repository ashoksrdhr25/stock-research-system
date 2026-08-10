import type { DecisionContextBridgeIds, StockResearchSnapshot } from "./report-types";

export type PublicationMode = "full" | "research_only" | "legacy";

export function collectReferencedSourceIds(snapshot: StockResearchSnapshot): Array<{ id: string; path: string }>;
export function deriveDecisionBridgeIds(bridges: StockResearchSnapshot["contextBridges"]): DecisionContextBridgeIds;
export function canonicalPolicySha256(value: unknown): string;
export function reconstructPreprofitV4ScenarioPolicy(inputs: unknown): import("./report-types").PreprofitCapitalIntensiveScenarioPolicy;
export function reconstructPreprofitV5ScenarioPolicy(inputs: unknown): import("./report-types").ControlledCapitalClaimsScenarioPolicy;
export function validatePublishedReport<T extends StockResearchSnapshot>(snapshot: T, options?: { mode?: PublicationMode; expectedTicker?: string }): T;
export function validateReportRegistry<T extends Record<string, StockResearchSnapshot>>(registry: T, publicationModes: Record<keyof T, PublicationMode>): T;
export function assertSafeSnapshot(snapshot: StockResearchSnapshot): void;
export const DECISION_BRIDGE_TARGETS: Set<string>;
export const MODEL_BRIDGE_TARGETS: Set<string>;
