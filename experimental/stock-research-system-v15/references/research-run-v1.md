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

New V14 manifests also declare
`valuationPolicySetVersion: valuation-policy-set-v2`. Omission receives V1
semantics only when `status: complete` and the exact `(runId,
skillRevisionSha256)` pair appears in the nine-entry
`LEGACY_POLICY_SET_V1_RUN_REVISIONS` allowlist in `scripts/research_run.py`.
Every other missing or invalid value is a validation failure and resolves to V3
for fail-closed downstream checks; deleting the field from a new run can never
downgrade it. A V4/V5 valued manifest carries the exact selected
`valuationPolicy` identity; it is immutable and must equal
`canonical.valuationModel.policy`, the Sheet readback, and the Sites snapshot.
That object contains exactly `policySetVersion`, `policyId`, `schemaVersion`,
`methodVersion`, `inputSha256`, `targetInputSha256`, `targetBlockSha256`,
`scenarioPolicySha256`, and `status: selected`; aliases or partial hash sets do
not pass.

New V15 manifests declare
`valuationPolicySetVersion: valuation-policy-set-v3`. Every V3 run stores
`valuation-policy-selection-v3`, including when an ordinary predecessor wins.
V3 research-only stores selector-derived `valuation-eligibility-v3`. A selected
V5 pre-profit run carries the same closed nine-field identity with
`scenario-policy-v5`; the manifest, canonical packet, workbook/Sheet, Sites,
and snapshot audit must agree exactly. New V3 canonical artifacts use packet
1.8. Policy-set V1/V2 manifests cannot carry V3 selection/eligibility or V5
policy metadata, and policy-set V3 cannot substitute the frozen V4 final lane.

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
    "valuationPolicySelection": null,
    "valuationEligibility": null,
    "offlineHtml": null
  }
}
```

`valuationEligibility` is required for `publication.mode: research_only` and
forbidden as a release authority for valued runs. It is a hash-bound
eligibility JSON artifact whose attempt set proves that every qualified policy
was ineligible. Policy set V1 retains `valuation-eligibility-v1` and its three
attempts. Policy set V2 uses `valuation-eligibility-v2` and exactly four
attempts, including the pre-profit capital-intensive policy. The canonical
packet must embed the same eligibility payload semantically.

Policy set V3 uses `valuation-eligibility-v3` and exactly four attempts. Its
final attempt uses the controlled-capital-claim V5 method and reason-code
taxonomy. The attempt rows must be projected from the validated V3 selection;
no manifest, packet, Sheet, or Sites producer may author or relabel them.

Every new policy-set-V2 run derives selection with
`select_valuation_policy_set` and stores the emitted
`valuation-policy-selection-v2` JSON as the hash-bound
`valuationPolicySelection` artifact. The proof embeds normalized candidate
inputs and binds each executed attempt's `inputSha256`, controlled failure
message/`failureSha256` or selected `scenarioPolicySha256`, then binds the whole
record with `selectionSha256`. V4 valued and policy-set-V2 research-only runs
always require it; reported-trend V2 and V3 selections also retain the
predecessor proof. For research-only, generate `valuationEligibility` only with
`build_valuation_eligibility_from_selection`, and require its attempt projection
to equal the selection proof exactly.

Every new policy-set-V3 run follows the same binding with
`valuation-policy-selection-v3` and, when research-only,
`valuation-eligibility-v3`. V2 artifacts retain their exact selector, method,
hashes, and bytes.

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
from `valuationModel.entryPolicy`, which applies the method-specific expected-
return, BASE-non-loss, and 35% loss-probability buy hurdles to the scenario
targets without OHLCV. V2/V3 use 15%; V4/V5 use 25%. `technicalBuyRange` is an exact copy of the frozen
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

The five `drivers*` fields are optional for historical runs and required
together whenever the Sites snapshot contains `businessDrivers`. The route must
be `/research/{TICKER}?view=drivers`. Both `business-drivers-v1` and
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

For V4/V5, the workbook, Sheet, Sites, canonical packet, and manifest additionally
bind the exact `valuationPolicy` object. The finance gate uses
`preprofit_capital_intensive_v1` for V4 or
`preprofit_capital_intensive_v2` for V5; the canonical packet and artifact reference
use `packetVersion: 1.7+` for V4 or `1.8+` for V5. The target-input and target-block hashes must be
identical across surfaces, and current-price comparisons must not alter target
hashes or target prices. The V4 share bridge uses source-backed
`shareCountBasis`, `baseDilutedShares`, `preContingentTargetPrice`, final
`dilutedShares`, and the contingent `dilutionFactor`; historical GAAP Diluted
Shares is not the V4 denominator. Every scenario equity value must be positive.
V5 uses workbook formula profile
`peer_forward_gp_net_funding_capital_claims_v2`. Its workbook audit and Sheet
sentinels must also match both canonical-derived V5 objects exactly.
`valuationCapitalClaimCounts` binds peer observations, subject ordinary and
capital claims, subject convertibles, peer ordinary and capital claims,
threshold groups, solver candidates, and scenario settlements.
`valuationCapitalClaimCells` is the full flat cell-address-to-value map for the
visible V5 funding, identity, subject/peer claim ledgers, solver, and settlement
surface. Exact canonical, audit-readback, and native-Sheet equality is required;
matching row counts cannot substitute for matching cell values. V4 and
research-only releases omit both V5-only objects.

`valuationPolicy` is a V4/V5-only surface. A scenario-policy V2 or V3 release must not add a
`valuationPolicy` object to native Sheet readback, Sites readback, Sites audit,
or snapshot data, even when the object is internally consistent. Historical
artifacts remain byte-preserved; new non-V4 fields fail closed rather than
being interpreted as generic policy metadata.

Presentation requires exactly 14 unique basename/hash preview rows in tab order, bound to `sourceWorkbookSha256`. Both Sites viewport records must show no overflow, zero hydration errors, and passing navigation. Qualification assembly independently binds the authoritative `skillRevisionSha256` and preview basenames to frozen skill and preview bytes.

## Gate results

`gates` has exactly these keys: `structure`, `sources`, `finance`, `crossArtifact`, `sheet`, `sites`, `privacy`, and `presentation`. Each value contains `status` (`pending`, `passed`, `failed`, or `blocked`), `checkedAt`, and optional `details`.

A complete run requires all eight stored statuses to be `passed` and all underlying invariants to pass independently.
