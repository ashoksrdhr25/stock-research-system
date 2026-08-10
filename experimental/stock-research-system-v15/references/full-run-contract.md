# Full-run contract

## Purpose

A full run is one auditable release whose Context memo, Google Sheet, one-page Executive Summary, Business Drivers when modeled, GTM & Market, Leadership & Execution, and Investment Memo are renderings of the same canonical research packet. The workflow is fail-closed: a missing external artifact is a resumable block, not permission to substitute another medium.

## Mode contract

| Mode | Selection rule | Required result |
|---|---|---|
| `full` | Default for an explicit skill invocation or substantive public-equity decision | Canonical packet, audited native Sheet, private Executive Summary, Context, GTM & Market, Leadership & Execution, and Investment views, plus Business Drivers V2 when a validated operating model exists |
| `quick` | Only when the user explicitly requests a screen or lightweight result | Labeled partial analysis; no full-release claim |
| `technical_only` | Only when the user explicitly requests chart/technical work | Technical output only; no context, valuation, or full-release claim |

Do not infer a narrow mode from time, model capability, missing connectors, or external quotas.

Before creating a manifest, load the configured delivery target and discover the
latest same-ticker run. Resume a validated nonterminal run unless the requested
scope materially changed. A duplicate active initial run requires an explicit
override and lineage reason. At startup, tell the user that full delivery means
the main native Sheet, the separate Driver Sheet when Business Drivers V2
exists, and the existing private Sites route.

When every qualified valuation policy is deterministically ineligible, use
`research-only-publication-contract-v1.md`. This remains `full` workflow scope:
the Context, operating model, audited Sheets, and Sites views are delivered,
while valuation, recommendation, 2x, and valuation-derived entry facts are
withheld. Do not confuse this internal policy disposition with
`blocked_external`.

New runs use `valuation-policy-set-v3` and fixed selection order:
`ordinary_source_forward`, `ordinary_reported_trend`,
`issuer_adjusted_reported_trend`, then
`preprofit_capital_intensive_peer_forward_gp`. Execute that order with
`select_valuation_policy_set` and stop at the first qualifying policy. When all
four attempts are ineligible, derive the research-only eligibility artifact
from the validated selection proof. Read
`preprofit-capital-intensive-valuation-contract-v1.md` before attempting V4.
For the new V3 final lane, also read
`controlled-capital-claims-contract-v1.md` and attempt scenario-policy V5;
preserved policy-set-V2 runs retain V4 exactly.

## Canonical flow

```text
Frozen evidence and OHLCV
          ↓
Validated Context packet ── proposed bridges
          ↓                       ↓
    independent bridge review and pre-context baseline
          ↓
Optional Business Drivers V2: archetype, five modules, holdout, handoff
          ├── editable formula model → verified native Driver Sheet
          ↓
GTM & Market + Leadership & Execution, linked to Context, drivers, and bridges
          ↓
Cross-view traceability, consistency, and narrative-quality review
          ↓
Ordered valuation-policy selection → hash-bound attempt/selection proof
          ↓
Canonical research packet (stable IDs and full-precision numbers)
          ├── audited workbook → main native Google Sheet readback
          ├── Sites one-page Executive Summary (pointer-resolved)
          ├── Context memo
          ├── Sites Context view
          ├── Sites Business Drivers view when modeled
          ├── Sites GTM & Market view
          ├── Sites Leadership & Execution view
          └── Sites Investment Memo view
```

Never hand-author a downstream number after the canonical packet is frozen. Normalize and validate it with `scripts/canonical_packet.py` before any downstream render. If a decision fact changes, update the packet, recompute every affected scenario, regenerate every surface, and re-run all gates.

When an operating model is material, follow
`business-drivers-contract-v2.md`. Record `archetype.primary`, any
`archetype.secondary[]` values, and the rationale. Include exactly one
`modules[]` disposition for each controlled lens: `demand`, `capacity`,
`product`, `deployment_margin`, and `unit_economics`. Mark each module
`modeled`, `not_applicable`, or `insufficient_disclosure`, explain the
disposition, and resolve its driver, KPI, and source IDs. Do not force
self-serve, rep-productivity, or SaaS unit economics onto an unrelated
archetype. Link every modeled driver to Context claims and applied memo
bridges. The model must carry its thesis, risk, falsifier, and monitoring
implications through `integratedTakeaways`, `investmentHandoff`, and
`decisionIntegration`, even when its numeric outputs remain
`supplemental_not_incorporated`.

Follow `integrated-investor-views-contract-v1.md` for the connected reader
trio. GTM separates users, champions, administrators, buyers, approval gates,
customer segments, and sales or partner motions; social and customer
commentary is an issue-discovery signal with an explicit sample and
limitations. Leadership assesses the specific capabilities required by the
plan, distinguishing prior fit from attributable execution. Executive Summary
stores only canonical decision paths and selected cross-view IDs, never a
duplicate recommendation or price.

Apply `no-ai-slop` after the cross-view review and before canonical freeze.
When GAAP LTM operating income is unusable,
`scripts/issuer_adjusted_scenario_policy.py` is permitted only when complete
same-definition issuer reconciliations support both reconstructed LTM anchors.
If the issuer-adjusted scenario-policy V3 branch is ineligible, continue to the
policy-set-matched final lane: scenario-policy V5 for new policy-set-V3 runs or
the frozen scenario-policy V4 compatibility lane for preserved policy-set-V2
runs. Withhold valuation only after that final lane also fails.

Replace abstract framework language, repetitive restatement, empty contrasts,
and inconsistent heading or bullet style with concrete company-specific prose,
without changing facts, source IDs, formulas, controlled labels, or numbers.

Before canonical normalization, run `scripts/technical_entry.py` against the
frozen ticker OHLCV, construct the ordered policy proof through
`select_valuation_policy_set` in `scripts/valuation_policy_dispatch.py`, and
derive recommendation/2x labels plus
the valuation-entry and actionable-entry policies with
`scripts/decision_policy.py`. Follow `scenario-valuation-contract-v1.md`, the
V4 contract when applicable, and `deterministic-decision-contract-v1.md`;
narrative synonyms are presentation text, never canonical values. V2/V3 use the
15% expected-return hurdle. V4/V5 use 25%, bind the exact selected policy
identity, and must prove current-price mutation leaves their target block and
targets unchanged. When Business Drivers V2 exists, finalize valuation bindings
only for an eligible scenario-policy V2/V3 handoff. Keep V4, V5, and research-only models
`supplemental_not_incorporated` with empty bindings. Build the separate editable
formula model, create and verify a new native Driver Sheet, set
`businessDrivers.googleSheetUrl` to that exact URL, then compute the model hash.
The Driver Sheet readback binds the run, ticker, native spreadsheet identity,
model hash, capture time, and source-workbook hash when present.

After canonical normalization, build the XLSX and 14 indexed previews with
`scripts/create_stock_research_workbook.mjs`, then open and verify the XLSX
package directly with `scripts/audit_stock_research_workbook.py`. Follow
`workbook-audit-contract-v1.md`; a producer-authored readback or stored `OK` label
is not proof of workbook structure, formulas, cached values, or number formats.

After auditing the local workbook, transition to `local_built` without requiring
a Sites snapshot. Create the new main native Google Sheet and complete its
readback. When V2 exists, recheck the already verified separate Driver Sheet
readback and its canonical URL/model-hash binding. Transition to
`sheet_verified` only after every required Sheet verifies. A provisional local
view may be used during development, but it is not the release snapshot. Render
the hash-bound final Sites snapshot only after both verification times. It must
link to the exact main Sheet and conditional Driver Sheet, bind their identities
and hashes, and have `generatedAt` on or after both verification timestamps.
Validate that snapshot locally before transitioning to `site_validated`, then
perform owner-only deployment.

## State machine

| State | Entry requirements |
|---|---|
| `research` | Run identity, prompt, model, dates, and input scope recorded |
| `context_validated` | Context packet exists, matches ticker/as-of, passes its validator, and has a recorded hash |
| `bridges_reviewed` | Every candidate bridge has a disposition and evidence; technical targets are absent |
| `local_built` | Canonical packet, Context memo, workbook, audit, previews, and writeback exist and their hashes verify; when V2 exists, its separate Driver Sheet readback, exact URL, and model hash also verify; no final Sites snapshot is required |
| `sheet_verified` | Main native Sheet identity, 14 tabs, formulas/checks, and required sentinel readbacks verify; the separate Driver Sheet remains verified when V2 exists |
| `site_validated` | A snapshot generated after every required Sheet verification binds the run, canonical packet, exact main Sheet, and conditional Driver Sheet; local Executive Summary, Context, optional Business Drivers V2, GTM & Market, Leadership & Execution, Investment, registry, privacy, desktop, and mobile checks pass |
| `deployed` | Owner-only deployment succeeds and the deployed snapshot hash equals the validated local snapshot hash |
| `complete` | All eight release gates pass and cross-artifact decision facts are identical |

For `publication.mode: research_only`, “cross-artifact decision facts” means
the identical withheld status, eligibility reason, listed-instrument/current-
price identity, and untouched technical monitoring facts. It does not require
or permit a recommendation.

Advance one state at a time. Never edit state directly. The manifest tool rejects skips, regressions, and premature transitions.

### External blocks

Use `blocked_external` for permission, authentication, quota, connector, or hosting failures. Record:

- blocking stage and reason;
- prior state and prior data-quality label;
- timestamp and exact resume action.

Preserve all artifacts and hashes. Resume only to the recorded prior state. Never replace a native Sheet with an Excel upload, replace private Sites with a public host, or call a local report deployed.

After `deployed` or `complete`, do not reopen or overwrite the run. Create a new
ResearchRun with explicit parent lineage for every editorial or analytical
revision and preserve the parent artifacts. For a
`releaseKind: editorial_revision` run,
record the parent canonical hash, prove zero numeric-leaf differences, and
regenerate a new packet, workbook, native Sheet, Sites snapshot, deployment
record, and hashes.

## Artifact contract

The `local_built` stage requires these hashed artifacts:

- validated `ContextPacketV1` JSON;
- Context Markdown memo;
- canonical research-data JSON;
- 14-tab workbook;
- deterministic `stock-research-workbook-audit-v1` JSON bound to the workbook and canonical hashes;
- writeback JSON;
- exactly 14 workbook previews bound to the workbook hash.
- for every new policy-set-V2/V3 run, the deterministic version-matched
  valuation-policy-selection artifact; research-only additionally carries the
  version-matched valuation-eligibility artifact generated only from that proof.

When V2 exists, `local_built` also carries the editable driver-model workbook
and a hashed `driverSheetReadback`. The readback identifies a separate native
Google Sheet and binds its URL, spreadsheet ID, capture time, model hash, and
source-workbook hash when present. `businessDrivers.googleSheetUrl` must equal
that verified URL before canonical freeze.

After `sheet_verified`, the `site_validated` stage additionally requires the
final Sites snapshot JSON. It binds the run ID, canonical hash, exact verified
main Sheet ID and URL, `sheetVerifiedAt`, and, for V2, the exact Driver Sheet
identity, model hash, and `driversSheetVerifiedAt`. Its `generatedAt` timestamp
is on or after every required Sheet verification time.

When present, `businessDrivers` is a canonical `business-drivers-v2` payload
with its own model hash, evidence labels, driver/claim/bridge traceability,
forecast reconciliation, singular holdout disposition, integrated takeaways,
investment handoff, decision-integration record, checks, and monitoring
thresholds. The Sites snapshot and ResearchRun metadata bind the same model
version and hash, and V2 binds the same verified Driver Sheet.

Standalone HTML is optional and must be generated from the same packet when included.

The canonical JSON must use `canonical-research-packet-v1`, conform to
`schemas/canonical-research-packet-v1.schema.json`, and be serialized with the
deterministic writer in `scripts/canonical_packet.py`. The exact packet-byte hash
is the downstream identity. A separately normalized semantic view of a legacy
packet cannot replace that deployed identity without rebuilding every surface.
The top-level schema identifier remains `canonical-research-packet-v1`.
Ordinary new valued releases require `packetVersion: 1.5`; preserved policy-set-
V1 research-only releases use `1.6`; V4 valued and policy-set-V2 research-only
releases use `1.7`; every new policy-set-V3 release uses `1.8`. All new releases include the connected view trio; preserved
historical releases remain valid at `1.3+`. The artifact reference records that
schema identifier and packet version separately.

The Google Sheet must be native, identify the spreadsheet and ticker, contain this tab order, and verify sentinels from the named tabs:

`Summary`, `Market Landscape`, `Context Bridge`, `Financial History`, `Earnings Tracker`, `Balance Sheet & Debt`, `Social Signals`, `Technical Setup`, `Competitive Position`, `Game Theory`, `Valuation Model`, `Decision`, `Sources & Audit`, `Checks`.

For a full completed run, the native Sheet readback must reproduce the workbook audit's six ordered profile-specific semantics (`CHK-001` through `CHK-006` for valued releases or `RO-001` through `RO-006` for research-only releases) and every audited required formula cell, plus the profile-specific finance sentinels defined in `research-run-v1.md`. The direct audit must reject zero formulas, stale caches, formula-error tokens, literal substitutes in required formula cells, altered check semantics, or percent formats on prices and targets. Presentation evidence must bind the source workbook hash and exactly 14 indexed preview hashes in tab order. Record the authoritative lowercase 64-hex skill revision in `skillRevisionSha256`.

When Business Drivers V2 exists, its editable formula model lives in a second
native Google Sheet. The Driver Sheet readback and run metadata must match the
canonical `googleSheetUrl` and `modelSha256`; the main 14-tab research Sheet is
not a substitute.

The private Sites project must provide:

- `/research/{TICKER}` with the one-page Executive Summary as default for V1.5 packets;
- `/research/{TICKER}?view=context` with Context;
- `/research/{TICKER}?view=drivers` when a validated `business-drivers-v2` payload exists;
- `/research/{TICKER}?view=gtm` with GTM & Market;
- `/research/{TICKER}?view=leadership` with Leadership & Execution;
- `/research/{TICKER}?view=investment` with the decision-first memo;
- an exact verified Driver Sheet link and audit binding when V2 exists;
- the ticker in the root registry;
- owner-only access;
- a deployed snapshot hash equal to the validated local snapshot hash.

## Evidence and bridge contract

- Resolve every source ID used by a material claim or bridge.
- Reject sources published after `researchAsOf`.
- Require primary support for material claims and applied bridges.
- Keep transcript-derived discovery subordinate to independently verified factual evidence.
- Record bridge status as `applied`, `rejected`, or `supporting_only`.
- Derive each reviewed bridge `stabilityKey` as `<destination>:<normalized_target>:<changeType>`; never use claim, bridge, or double-count IDs in that cross-run key.
- Normalize `way_to_be_wrong` to the measurable `invalidation` target.
- Require exactly one applied memo-only bridge for thesis, risk, and invalidation; catalyst is the only optional applied memo key.
- Forbid applied numeric/model Context bridges in automated full mode. Keep numeric candidates `supporting_only` or `rejected` and keep `modelChanges` empty.
- Forbid numeric values on memo-only bridges.
- Reject duplicate applied stability keys and consolidate related claims/evidence.
- Reject current price, price targets/2x, technical posture, support/resistance, buy range, and OHLCV in Context claims or bridges.
- Reject support, resistance, trend, moving-average, RSI, volume, ATR, volatility, wave, stop, chart, and other OHLCV targets.
- Require pre-context and post-context technical hashes to be identical.
- Require a source-backed `listedInstrument`. Its ticker must equal the run ticker;
  its primary source IDs must be a subset of its source IDs; and both
  `decision.instrumentId` and `technicalSetup.instrumentId` must equal its stable
  instrument ID. When the listed instrument is an ADR, decision vehicle prose
  names both the ticker and ADR.
- Require Financial History to use exactly six columns with exactly one `LTM`
  column. Every populated standardized metric has resolvable source IDs, and the
  V2/V3 LTM Revenue, Operating Income, and Diluted Shares values and source sets
  equal the corresponding scenario-policy anchors. V4 instead reconciles its
  reported target anchors and keeps GAAP Diluted Shares historical; its
  denominator comes from the source-bound point-in-time `shareCountBasis`. Free
  cash flow is not a permitted producer-supplied row.
- Require a `priorSetupBacktest` disposition. A required backtest has complete
  security/benchmark identities, non-null prices, known-at-the-time facts,
  reconstruction, scorecard, and exactly recalculating actual, benchmark, and
  relative returns. A non-required backtest has an explicit sourced reason.
- When Business Drivers applies, require a supported `archetype` and exactly
  one `modules[]` disposition for each controlled lens: `demand`, `capacity`,
  `product`, `deployment_margin`, and `unit_economics`. Resolve every modeled
  module's driver, KPI, and source IDs, and every driver's Context-claim and
  applied-memo-bridge links.
- Require all drivers, KPIs, forecast series, and integrated takeaways to use
  one controlled evidence class: `reported`, `derived`, `assumption`,
  `backsolve`, `allocation`, `proxy`, or `scenario`. Reconcile period revenue
  and gross profit, including at least one `sum_to_parent` group. For
  product/channel splits, use `aggregationRole: allocation` with
  `relationship: non_additive_allocation`. For migration or channel movement,
  use `aggregationRole: transfer` with strict `relationship: transfer`, distinct `transferMetricId`,
  `sourceMetricId`, and `destinationMetricId`, and `netZero: true` for migration
  or channel movement. The transfer stays nonnegative and no larger than either
  route in each period. Neither route adds to parent revenue a second time.
  Model deployment cost-to-serve and margin effects separately.
- Require exactly bear, base, and bull `scenarios[]` over the same output
  coordinates, with base equal to the published forecast. Require nonempty
  `sensitivities[]`, `monitoring[]`, `integratedTakeaways[]`,
  `investmentHandoff`, and all-`OK` `checks[]`. Every driver appears in at least
  one sensitivity, monitoring item, and takeaway; every applied memo bridge
  appears in an integrated takeaway.
- Require one `holdout` with disposition `archived_ex_ante`,
  `reconstructed_point_in_time`, `prospective_pending`, or `not_applicable`.
  Actuals or post-cutoff sources cannot enter forecast formulas. Completed
  holdouts keep forecast and actual source sets separate and recalculate row
  errors, total error, component WAPE, and the offsetting-error gap. Every
  forecast vintage requires cutoff/freeze evidence and its artifact hash.
  Archived ex-ante and prospective freezes cannot follow the cutoff. A
  reconstructed vintage is frozen after the cutoff, remains diagnostic, and
  cannot claim validation.
  A prospective or not-applicable holdout has no actual rows or metrics.
- Require `decisionIntegration.inputBindings[]` to be empty for
  `supplemental_not_incorporated`; its `doesNotChange[]` must cover valuation,
  recommendation, and technical setup, and `informs[]` must state its use. A
  `reconciled_input` model has exactly two bindings to distinct forecast series
  marked with matching `decisionRole: top_line` and
  `decisionRole: profitability`; the top-line series is `primary`. Each binding uses
  `driverMetricId`, `driverPeriod`, `driverValue`, a JSON Pointer
  `valuationPath` below `/valuationModel/`, `valuationValue`, and the series
  `unit`; the three referenced values agree at full precision.
- Treat CAC, LTV, and payback as definition-bound cohort measures. Their KPI
  records require explicit `definition` and `benchmarkComparability` text; the
  latter begins `comparable:`, `directional_only:`, or `not_comparable:`. Keep
  them assumption-led sensitivities when acquisition allocation, cohort adds,
  conversion, retention, expansion, margin, or horizon inputs are undisclosed,
  and state when an external benchmark is only directional or not comparable.

## Archetype semantic completeness

These are evidence-backed semantic review requirements, not deterministic
keyword or expected-conclusion tests:

- AMD must preserve the resource-allocation, balance-sheet, and execution crisis
  through the survival-to-platform turnaround; separate announced gigawatts from
  deployment, customer acceptance, recognized revenue, and profitable economics;
  reconcile total Data Center and Instinct-specific evidence without aliasing
  them; and associate warrant dilution with the same scenarios as its milestone
  economics exactly once.
- PENG remains `limited_history` while evidence is sparse, preserves all material
  entity boundaries supported by the record, and explains commitments, supplier
  funding, inventory, payables, customer acceptance, recognized revenue,
  receivables, collection, and undisclosed terms as one cash-conversion system.
- NVO preserves the science–regulation–manufacturing–access–persistence machine
  and the reset, while the listed-instrument identity gate ensures the priced NVO
  ADR is not silently replaced with the Danish ordinary share.

## Deterministic decision and technical contract

- Recompute `recommendationClass` as `buy`, `watch`, or `avoid` from full-precision scenario math and `scenarioPolicy.valuationDataQuality`; reject a supplied mismatch.
- Require independent decision prose: a recommendation-aware `vehicle`, one
  causal 12–18 month `primaryDownside` to owners, and an observable review-window
  `falsifier` that states the recommendation change. Reject blanks, technical
  logic, recommendation conflicts, and mechanically copied Context-bridge
  prose.
- Rebuild `scenarioPolicy` from the exact coordinator-owned, hash-bound,
  versioned selected input through the dispatcher. Rebuild and validate the
  ordered version-matched valuation-policy-selection proof first; bind each attempt input
  and failure/selected-policy hash and reject any skipped or reordered branch.
  Scenario-policy V2/V3 retain the fixed 18-month
  probability/sensitivity grid, reported diluted-share base, relative
  equity/operating-income construction, and either exact forward evidence or
  the deterministic reported-trend fallback. Require the
  `contingentDilutionEffects` array even when empty. Apply each supported effect
  exactly once and only to its coordinator-named scenarios, after calculating
  the pre-dilution target; reject producer-created effects, inferred tranche
  vesting, duplicate linked economic-effect IDs, and any second dilution
  adjustment.
- For V4/V5, require the predeclared 5–12 peer set, forward gross-profit-yield
  quantiles, conservative net-funding bridge, price-independent target block,
  four selected-policy hashes, and exact cross-surface policy identity. Reject
  a target or target hash that changes when only current price changes. Require
  source-bound target `issuerIdentity`, exclude its ultimate parent and other
  listings from peers, enforce the selection/observation freeze chronology,
  and use the complete point-in-time `shareCountBasis`. V5 additionally
  requires symmetric controlled-capital-claim ledgers, peer claim-aware EV,
  and the deterministic common-equity solver. Reject the entire attempt
  attempt if any scenario has nonpositive post-funding equity value; do not
  floor it or release a partial distribution.
- Generate policy-set-V2/V3 research-only attempts only through
  `build_valuation_eligibility_from_selection`; a hand-authored, reordered, or
  hash-unbound eligibility ledger fails.
- Forbid `valuationPolicy` metadata on scenario-policy V2/V3 Sheet, Sites, Sites-audit, and
  snapshot surfaces. The exact cross-surface identity object is reserved for
  V4/V5.
- Derive recommendation eligibility from `scenarioPolicy.valuationDataQuality`; narrative-level partial labels cannot mask the controlled recommendation.
- Recompute `twoXVerdict` as `credible`, `bull_case_only`, or `not_credible` from BASE/BULL targets and current price; accept scenario IDs case-insensitively but store canonical IDs.
- Recompute the controlled technical posture, support, resistance, indicators, and buy range from frozen OHLCV only.
- Independently derive the valuation entry ceiling from the scenario-policy
  targets using the method-specific expected-return hurdle (15% for scenario-policy V2/V3 or
  25% for V4/V5), BASE non-loss, and 35% maximum loss probability. Then cap the OHLCV technical interval
  by that ceiling. Preserve separate `technicalBuyRange`,
  `valuationEntryCeiling`, and `actionableBuyRange` facts; use `null` for no
  overlap and reject a silently copied technical range.
- Require `technical-entry-v1`, the normalized OHLCV input hash, ATR14, RSI14, SMA20/50/200, support-method inputs, source IDs, and the non-self-referential technical hash.
- Compute `technicalSha256` from the exact controlled payload documented in `canonical-research-packet-v1.md`, excluding only the hash field itself.

## Price and calculation freshness

Maintain one latest market anchor and three actionable anchors: valuation, expected return, and technical decision. At release:

- each actionable anchor price must be within 2% of the latest market anchor;
- each actionable anchor must have been recalculated on or after the market-data date;
- the analysis date may be at most one weekday trading day after the market-data date;
- historical and backtest prices must be labeled separately and cannot populate actionable fields.

If any check fails, refresh the price, recompute the model and decision, regenerate artifacts, and revalidate.

## Deterministic release gates

1. **Structure:** required artifacts, ticker/run/date identity, allowed data-quality label.
2. **Sources:** resolvable IDs, as-of discipline, primary support, count reconciliation.
3. **Finance:** `OK` workbook checks, no formula errors, scenario math, loss probability, 2x price, dilution math, sourced Financial History reconciliation, and prior-setup return math.
4. **Cross-artifact:** exact stable IDs and full-precision decision facts across canonical data, Sheet readback, and Sites snapshot.
5. **Sheet:** main native identity, exact tabs, formula-bearing readbacks that match the direct workbook audit, six fixed check semantics, required finance/decision sentinels, and, for V2, a separate native Driver Sheet readback bound to its URL and model hash.
6. **Sites:** private routes, Context default, Investment view, optional validated Business Drivers V2 view, root registry, successful deployment, matching hash, the new run's exact main Sheet and conditional Driver Sheet identities, and snapshot generation on or after every required Sheet verification.
7. **Privacy:** no local paths in published content, PII, credentials, transcript bodies, object serialization, evaluator language, internal notes, or wrong-ticker identity.
8. **Presentation:** all workbook tabs rendered; desktop/mobile overflow,
   hydration, navigation, and ticker-isolation checks passed; Context, optional
   Business Drivers, and Investment prose passed the pre-freeze narrative-
   quality review without semantic or numeric drift.

The stored gate label is an audit record, not proof by itself. The validator recomputes underlying invariants and fails even when a gate was manually marked `passed`.

## Completion and handoff

Run:

```bash
python3 scripts/research_run.py validate RUN.json --require-complete
```

Only exit code `0` authorizes the word “complete.” Otherwise report `blocked_external` or the failed gate and preserve the manifest for resumption.
