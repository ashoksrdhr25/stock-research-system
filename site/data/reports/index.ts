import type { PublicationMode, StockResearchSnapshot } from "../../lib/report-types";
import { validateReportRegistry } from "../../lib/report-validation.mjs";
import publicationModes from "./publication-modes.json";

// The public template intentionally ships with no company reports. The publisher
// rewrites this file after a user supplies a validated, source-backed packet.
const unvalidatedRegistry: Record<string, StockResearchSnapshot> = {};

export const reportRegistry: Record<string, StockResearchSnapshot> = validateReportRegistry(
  unvalidatedRegistry,
  publicationModes as Record<string, PublicationMode>,
);

export { publicationModes };
