# ResearchRunV1

## Purpose

`ResearchRunV1` is the durable state and release manifest for one ticker research run. It records identity, evidence, bridge dispositions, local hashes, native Sheet verification, Sites deployment, cross-artifact facts, and release-gate results.

Use `scripts/research_run.py`; do not hand-edit state fields.

## Required identity

```json
{
  "schemaVersion": "research-run-v1",
  "runId": "AMD-20260710-8f4c1a2b",
  "ticker": "AMD",
  "company": "Advanced Micro Devices, Inc.",
  "prompt": "Research AMD as a 12–18 month investment",
  "mode": "full",
  "releaseKind": "initial",
  "lineage": null,
  "skillRevisionSha256": "...",
  "model": {"name": "gpt-5.5", "reasoningEffort": "xhigh"},
  "dates": {
    "analysisDate": "2026-07-10",
    "researchAsOf": "2026-07-10",
    "marketDataAsOf": "2026-07-10",
    "createdAt": "2026-07-10T18:00:00Z",
    "updatedAt": "2026-07-10T18:00:00Z"
  },
  "status": "research",
  "resumeStatus": null,
  "dataQuality": "partial",
  "externalBlock": null,
  "stageHistory": []
}
```

`mode` is immutable after creation. New manifests declare `releaseKind` and
`lineage`; manifests created before this extension remain valid without those
keys. Use a new run if the user changes the requested scope materially. A
completed manifest is immutable: `research_run.py update` refuses every patch,
including an editorial patch, once `status` is `complete`.

Before `create`, use the run tool's same-ticker discovery operation over the
canonical output root. Resume the newest validated nonterminal manifest unless
scope changed. Creation refuses another active initial run unless the caller
supplies an explicit override reason.

Release-aware manifests also carry `publication.mode`. It is initially null,
may be assigned once at `bridges_reviewed` to `valued` or `research_only`, and
is immutable thereafter. Historical manifests without `publication` are
treated as valued. Research-only manifests follow
`research-only-publication-contract-v1.md`; `complete` means the entire artifact
release was delivered, not that an investment recommendation was issued.

## Artifact references

Store paths relative to the manifest when possible. Required full-run keys are:

```json
{
  "artifacts": {
    "contextPacket": {
      "path": "AMD_Context_2026-07-10.context-data.json",
      "sha256": "...",
      "ticker": "AMD",
      "schemaVersion": "context-packet-v1",
      "validated": true,
      "validatorVersion": "build-company-context-v1"
    },
    "contextMemo": {"path": "AMD_Context_2026-07-10.md", "sha256": "...", "ticker": "AMD"},
    "canonicalPacket": {
      "path": "AMD_Investment_Analysis_2026-07-10.research-data.json",
      "sha256": "...",
      "ticker": "AMD",
      "schemaVersion": "canonical-research-packet-v1",
      "packetVersion": "1.3"
    },
    "workbook": {"path": "AMD_Investment_Analysis_2026-07-10.xlsx", "sha256": "...", "ticker": "AMD"},
    "workbookAudit": {
      "path": "AMD_Investment_Analysis_2026-07-10.workbook-audit.json",
      "sha256": "...",
      "ticker": "AMD",
      "schemaVersion": "stock-research-workbook-audit-v1"
    },
    "writeback": {"path": "AMD_Investment_Analysis_2026-07-10.writeback.json", "sha256": "...", "ticker": "AMD"},
    "siteSnapshot": {"path": "AMD.site-snapshot.json", "sha256": "...", "ticker": "AMD"},
    "valuationEligibility": null,
    "offlineHtml": null
  }
}
```

`valuationEligibility` is required for `publication.mode: research_only` and
forbidden as a release authority for valued runs. It is a hash-bound
`valuation-eligibility-v1` JSON artifact whose attempt set proves that every
qualified policy was ineligible. The canonical packet must embed the same
eligibility payload semantically.

The validator resolves paths against the manifest directory, checks file existence and hashes, and checks JSON ticker identity where present. Internal manifest paths are allowed; local paths embedded in published artifact contents are not.

`contextPacket`, `contextMemo`, `canonicalPacket`, `workbook`, `workbookAudit`,
and `writeback` are required at `local_built`. `siteSnapshot` is deliberately
not a local-build input. It is generated only after the native Sheet has been
verified and becomes required, hash-checked, and privacy-scanned at
`site_validated` for release-aware manifests. This ordering prevents a final
report from retaining a prior run's Sheet link. Historical manifests sometimes
pointed at a mutable live report file. When that legacy file has since changed
or disappeared, validation preserves the completed manifest's recorded
snapshot/deployment hashes instead of pretending the current bytes are the old
release; all new releases must use a distinct immutable snapshot path.

For a public-v2 packet V1.9 containing Business Drivers V2, `local_built` also
requires `driverWorkbook`, `driverWorkbookAudit`, and `driverSheetReadback`.
The Driver workbook is the exported nine-tab XLSX. Its direct audit must pass
`business-drivers-workbook-audit-v2`, bind the canonical economic-model hash,
recalculate its provider-contract hash, and prove the exact tab, formula,
scenario-output, and visible-check observations. The readback must reproduce
that exact provider contract and bind the raw provider request/response hashes.
Its compatibility `sourceWorkbookSha256` equals the Driver XLSX artifact hash,
not the fourteen-tab main workbook hash. The final canonical packet is frozen
after this Driver delivery binding; the final main workbook is built afterward,
so no provisional workbook or self-hash is part of the release graph.

At `local_built`, require a lowercase 64-hex `skillRevisionSha256` and the bound workbook audit. The audit file must pass `stock-research-workbook-audit-v1`, bind its `workbookSha256` and `canonicalResearchSha256` to the artifact hashes, report at least one formula, contain no formula errors or failures, cover the fixed required formula cells, and contain exactly the six profile-specific ordered semantics from `workbook-audit-contract-v1.md`: `CHK-001` through `CHK-006` for valued releases or `RO-001` through `RO-006` for research-only releases.

The canonical file itself must declare
`schemaVersion: canonical-research-packet-v1`, validate with
`scripts/canonical_packet.py`, and match the manifest's ticker, run ID, research
date, market-data date, and data-quality label. The packet and artifact reference
must use `packetVersion: 1.3` or newer while the schema
identifier remains `canonical-research-packet-v1`. For `blocked_external`, compare
the packet label with `externalBlock.previousDataQuality`; the manifest's active
label remains `blocked`. A complete-run mismatch is a hard failure even when all
artifact hashes are internally consistent.

Every manifest created by public v2 records
`releaseContractVersion: public-stock-research-v2`. Once that marker is
present, the run may not reach `local_built` with any canonical packet version
other than `1.9`. Preserved and already-active pre-v2 manifests without the
marker retain their originating packet semantics; the marker is protected from
patch updates and must not be removed to downgrade a new run.

## Immutable revisions and lineage

`releaseKind` is `initial`, `editorial_revision`, or `analytical_revision`.
Initial releases use `lineage: null`. A revision supplies:

```json
{
  "releaseKind": "editorial_revision",
  "lineage": {
    "parentRunId": "AMD-20260710-parent",
    "parentSheetSpreadsheetId": "PARENT_SHEET_ID",
    "parentCanonicalSha256": "...",
    "priorArtifacts": {
      "contextPacket": {"path": "parent/AMD.context.json", "sha256": "...", "ticker": "AMD"},
      "contextMemo": {"path": "parent/AMD-context.md", "sha256": "...", "ticker": "AMD"},
      "canonicalPacket": {"path": "parent/AMD.research.json", "sha256": "...", "ticker": "AMD"},
      "workbook": {"path": "parent/AMD.xlsx", "sha256": "...", "ticker": "AMD"},
      "workbookAudit": {"path": "parent/AMD.audit.json", "sha256": "...", "ticker": "AMD"},
      "writeback": {"path": "parent/AMD.writeback.json", "sha256": "...", "ticker": "AMD"},
      "siteSnapshot": {"path": "parent/AMD.site.json", "sha256": "...", "ticker": "AMD"}
    },
    "numericDiff": {
      "comparedLeafCount": 640,
      "differenceCount": 0,
      "sha256": "..."
    }
  }
}
```

The revision run ID, native Sheet spreadsheet ID, and every artifact path must
differ from the parent. The explicit parent canonical hash must match the prior
canonical artifact reference. An `editorial_revision` must report exactly zero
numeric-leaf differences; an `analytical_revision` may report a nonzero diff.
The numeric-diff hash is optional, but when supplied it must be lowercase
SHA-256. Generate the reproducible summary and ordered change ledger with
`scripts/numeric_leaf_diff.py PARENT_CANONICAL CURRENT_CANONICAL`; the hash is
the SHA-256 of the canonical ordered change array. These checks apply only when
the optional release metadata is present,
so historical completed runs retain their original contract.

## Evidence ledger

```json
{
  "sources": {
    "declaredCount": 2,
    "items": [
      {"id": "SRC-001", "url": "https://example.com/filing", "type": "filing", "publishedAt": "2026-06-30", "primary": true},
      {"id": "SRC-002", "url": "https://example.com/chart", "type": "market_data", "publishedAt": "2026-07-10", "primary": true}
    ]
  },
  "claims": [
    {"claimId": "CLM-THESIS", "material": true, "sourceIds": ["SRC-001"], "primarySourceIds": ["SRC-001"]},
    {"claimId": "CLM-RISK", "material": true, "sourceIds": ["SRC-001"], "primarySourceIds": ["SRC-001"]},
    {"claimId": "CLM-INVALIDATION", "material": true, "sourceIds": ["SRC-001"], "primarySourceIds": ["SRC-001"]}
  ]
}
```

All IDs must be unique and resolve. A material claim needs at least one resolving primary source. No source may post-date `researchAsOf`.

## Bridge review and model changes

```json
{
  "bridgeDecisions": [
    {
      "bridgeId": "BRG-THESIS",
      "claimId": "CLM-THESIS",
      "status": "applied",
      "destination": "memo",
      "target": "thesis",
      "changeType": "memo_only",
      "stabilityKey": "memo:thesis:memo_only",
      "sourceIds": ["SRC-001"],
      "primarySourceIds": ["SRC-001"],
      "independentValidation": "passed",
      "counterEvidence": "...",
      "falsifier": "...",
      "doubleCountGroup": "CAPABILITY-1",
      "rationale": "..."
    },
    {
      "bridgeId": "BRG-RISK",
      "claimId": "CLM-RISK",
      "status": "applied",
      "destination": "memo",
      "target": "risk",
      "changeType": "memo_only",
      "stabilityKey": "memo:risk:memo_only",
      "sourceIds": ["SRC-001"],
      "primarySourceIds": ["SRC-001"],
      "independentValidation": "passed",
      "counterEvidence": "...",
      "falsifier": "...",
      "doubleCountGroup": "RISK-1",
      "rationale": "..."
    },
    {
      "bridgeId": "BRG-INVALIDATION",
      "claimId": "CLM-INVALIDATION",
      "status": "applied",
      "destination": "memo",
      "target": "invalidation",
      "changeType": "memo_only",
      "stabilityKey": "memo:invalidation:memo_only",
      "sourceIds": ["SRC-001"],
      "primarySourceIds": ["SRC-001"],
      "independentValidation": "passed",
      "counterEvidence": "...",
      "falsifier": "...",
      "doubleCountGroup": "INVALIDATION-1",
      "rationale": "..."
    }
  ],
  "modelChanges": [],
  "technicalIndependence": {
    "preContextSha256": "...",
    "postContextSha256": "..."
  }
}
```

Automated full mode applies exactly one memo-only bridge for each of `thesis`, `risk`, and `invalidation`; one `catalyst` bridge is optional. Normalize `way_to_be_wrong` to `invalidation` and derive the stability key from the normalized target. Numeric/model bridge candidates must be `supporting_only` or `rejected`, and `modelChanges` must remain empty. Reject duplicate applied stability keys and Context claims/bridges carrying valuation, decision, or technical data. See `context-bridge-policy-v1.md`.

## Decision and cross-artifact facts

The canonical decision contains full-precision numbers and stable IDs:

```json
{
  "decision": {
    "recommendationClass": "watch",
    "vehicle": "Watchlist only; no new position until operating evidence improves.",
    "primaryDownside": "Over 12–18 months, slower adoption could compress revenue growth and valuation, reducing owner returns.",
    "falsifier": "At the next quarterly review, two reported revenue misses would downgrade the recommendation to avoid.",
    "technicalPosture": "wait_for_retest",
    "twoXVerdict": "not_credible",
    "currentPrice": 100.0,
    "expectedReturn": 0.12,
    "lossProbability": 0.25,
    "twoXRequiredPrice": 200.0,
    "valuationEntryCeiling": 97.0,
    "technicalBuyRange": [90.0, 100.0],
    "actionableBuyRange": [90.0, 97.0],
    "buyRange": [90.0, 97.0],
    "entryPolicy": {
      "methodVersion": "valuation-technical-entry-v1",
      "valuationMethodVersion": "valuation-entry-v1",
      "valuationInputSha256": "...",
      "valuationEntryCeiling": 97.0,
      "technicalBuyRange": [90.0, 100.0],
      "actionableBuyRange": [90.0, 97.0],
      "bindingConstraint": "valuation"
    },
    "scenarios": [
      {"scenarioId": "BEAR", "probability": 0.25, "targetPrice": 70.0},
      {"scenarioId": "BASE", "probability": 0.50, "targetPrice": 110.0},
      {"scenarioId": "BULL", "probability": 0.25, "targetPrice": 160.0}
    ],
    "dilution": {"basicShares": 100.0, "dilutedShares": 105.0, "dilutionPct": 0.05},
    "sourceIds": ["SRC-001", "SRC-002"],
    "claimIds": ["CLM-THESIS", "CLM-RISK", "CLM-INVALIDATION"],
    "bridgeIds": ["BRG-THESIS", "BRG-RISK", "BRG-INVALIDATION"]
  },
  "crossArtifactFacts": {
    "canonical": {},
    "sheet": {},
    "sites": {}
  }
}
```

Populate each cross-artifact object with an exact copy of `decision`. Renderers may display rounded values, but readback must retain canonical precision.

`instrumentId`, `vehicle`, `primaryDownside`, and `falsifier` are required V1.3
decision fields. The instrument ID must equal the canonical listed instrument
and technical setup. The vehicle must agree with the controlled recommendation;
an ADR vehicle must name both the ticker and ADR. The
primary downside must identify one causal 12–18 month path to owner loss, and
the falsifier must identify an observable within a named review window and the
resulting recommendation change. None may use technical-analysis logic or be
an exact normalized copy of reviewed Context-bridge prose.

The entry fields are independently recomputed. `valuationEntryCeiling` comes
from `valuationModel.entryPolicy`, which applies the existing 15% expected-
return, BASE-non-loss, and 35% loss-probability buy hurdles to the scenario
targets without OHLCV. `technicalBuyRange` is an exact copy of the frozen
technical output. `actionableBuyRange` is their overlap/cap, or `null` if no
overlap exists. `buyRange` must exactly alias `actionableBuyRange`.

Expected return is `Σ probability × (targetPrice / currentPrice − 1)`. Loss probability is the probability sum for targets below current price. The 2x-required price is `2 × currentPrice`. Dilution is `(dilutedShares / basicShares) − 1`.

## Market anchors

```json
{
  "marketAnchors": {
    "latest": {"price": 100.0, "asOf": "2026-07-10"},
    "valuation": {"price": 100.0, "recalculatedAt": "2026-07-10"},
    "expectedReturn": {"price": 100.0, "recalculatedAt": "2026-07-10"},
    "technicalDecision": {"price": 100.0, "recalculatedAt": "2026-07-10"}
  }
}
```

Every actionable price must be within 2% of `latest.price`. Every recalculation date must be on or after `marketDataAsOf`. The analysis date may be no more than one Monday–Friday business day after market data.

## External identities and presentation QA

The following compact example shows the historical pre-packet-1.9 metadata
shape. It remains readable for preserved runs; it is not the public-v2 authoring
template.

```json
{
  "sheet": {
    "ticker": "AMD",
    "runId": "AMD-20260710-8f4c1a2b",
    "url": "https://docs.google.com/spreadsheets/d/SHEET_ID/edit",
    "spreadsheetId": "SHEET_ID",
    "verifiedAt": "2026-07-10T19:00:00Z",
    "nativeGoogleSheet": true,
    "canonicalResearchSha256": "...",
    "sourceCount": 2,
    "tabs": [],
    "checks": [],
    "formulaErrors": [],
    "formulaCells": [{"cell": "Valuation Model!B25", "formula": "=SUM(B17:B21)", "value": 1.0}],
    "sentinels": {}
  },
  "sites": {
    "baseUrl": "https://stock-research-brief.example.site",
    "ticker": "AMD",
    "route": "/research/AMD",
    "driversRoute": "/research/AMD?view=drivers",
    "investmentRoute": "/research/AMD?view=investment",
    "private": true,
    "ownerOnly": true,
    "contextDefault": true,
    "driversView": true,
    "driversModelVersion": "business-drivers-v1",
    "driversModelSha256": "...",
    "driversDecisionIntegration": "reconciled_input",
    "investmentView": true,
    "rootRegistryVerified": true,
    "localValidationPassed": true,
    "deploymentStatus": "succeeded",
    "deployedSnapshotSha256": "...",
    "appliedBridgeIds": ["BRG-THESIS", "BRG-RISK", "BRG-INVALIDATION"]
  },
  "presentation": {
    "sourceWorkbookSha256": "...",
    "workbookRenderedTabs": [],
    "workbookPreviews": [{"tab": "Summary", "fileName": "01-summary.png", "sha256": "..."}],
    "siteViewports": {
      "desktop": {"overflow": false, "hydrationErrors": 0, "navigationPass": true},
      "mobile": {"overflow": false, "hydrationErrors": 0, "navigationPass": true}
    }
  }
}
```

The Sheet URL must encode the same ID as `spreadsheetId`. For manifests carrying
the release extension, `verifiedAt` is a timezone-aware timestamp. The final
Sites snapshot is created after that timestamp and carries this binding:

```json
{
  "links": {
    "googleSheet": "https://docs.google.com/spreadsheets/d/SHEET_ID/edit"
  },
  "audit": {
    "generatedAt": "2026-07-10T19:05:00Z",
    "runId": "AMD-20260710-8f4c1a2b",
    "canonicalResearchSha256": "...",
    "sheet": {
      "spreadsheetId": "SHEET_ID",
      "url": "https://docs.google.com/spreadsheets/d/SHEET_ID/edit",
      "verifiedAt": "2026-07-10T19:00:00Z"
    }
  }
}
```

The snapshot run ID, canonical hash, Sheet ID, Sheet URL, and Sheet verification
timestamp must match the manifest exactly, and `audit.generatedAt` cannot
precede `sheet.verifiedAt`. If any new binding field is present, the complete
binding is required. Historical snapshots without release metadata or binding
fields remain readable under the earlier contract.

Packet V1.9 uses Executive Summary as the default and must not carry
`contextDefault`. Its `sites` metadata requires `summaryDefault`, `summaryView`,
`contextView`, `gtmView`, and `leadershipView` all `true`, plus exact
`summaryRoute`, `contextRoute`, `gtmRoute`, and `leadershipRoute` values. GTM
and Leadership flags describe navigable surfaces: when the rich canonical
object is absent, the route renders the exact coverage-gap disposition. The
Sites snapshot always exact-binds Executive Summary and independently
preserves presence and exact content for GTM and Leadership.

The five `drivers*` fields are optional for historical runs and required
together whenever the Sites snapshot contains `businessDrivers`. For packet
V1.9, canonical `businessDrivers` presence is authoritative: the Site cannot
omit a canonical model or invent one when canonical records no model. When the
canonical V2 model exists, all Driver route/view/model fields, the exact Sites
payload, verified Driver link, provider-readback audit fields, and ResearchRun
bindings are required. The route must be `/research/{TICKER}?view=drivers`.
Both `business-drivers-v1` and
`business-drivers-v2` are accepted; the model version, hash, and normalized
`decisionIntegration.status` must match across run metadata, the canonical
packet, and the exact Sites payload. Run metadata may carry the integration as
a status string or an object with `status`; canonical V1/V2 payloads commonly
use the object form. Every declared modeled integration—including
`supplemental_not_incorporated`—requires the canonical embedded driver payload.
Use `reconciled_input` only when that payload's exact revenue and profitability
handoff is frozen in valuation. A supplemental model must not change
cross-artifact decision facts.

For a full run, `sheet.tabs` and `presentation.workbookRenderedTabs` must equal the exact 14-tab order. `sheet.checks` must exactly match the workbook-audit rows (`CHK-001` through `CHK-006` for valued releases or `RO-001` through `RO-006` for research-only releases), and `sheet.formulaCells` must reproduce every audited required cell as `{cell, formula, value}` with the leading `=` preserved—literal readbacks do not pass. For valued releases, `sheet.sentinels` must contain exactly: `recommendation`, `currentPrice`, bear/base/bull targets, scenario probabilities and returns, probability sum, expected target and return, probability of loss, conditional expected loss, 2x required price and verdict, dilution, valuation entry ceiling, technical buy range, actionable buy range, entry binding constraint, the compatibility buy-range alias, technical posture, support, resistance, source IDs, and bridge IDs. For research-only releases, use the exact withholding sentinel set returned by `expected_sheet_sentinels`: publication, valuation, eligibility, and decision-withheld identities; current price and untouched technical-monitoring facts; null valued outputs; valuation-eligibility hash; and source/bridge IDs.

Presentation requires exactly 14 unique basename/hash preview rows in tab order, bound to `sourceWorkbookSha256`. Both Sites viewport records must show no overflow, zero hydration errors, and passing navigation. Qualification assembly independently binds the authoritative `skillRevisionSha256` and preview basenames to frozen skill and preview bytes.

## Gate results

`gates` has exactly these keys: `structure`, `sources`, `finance`, `crossArtifact`, `sheet`, `sites`, `privacy`, and `presentation`. Each value contains `status` (`pending`, `passed`, `failed`, or `blocked`), `checkedAt`, and optional `details`.

A complete run requires all eight stored statuses to be `passed` and all underlying invariants to pass independently.
