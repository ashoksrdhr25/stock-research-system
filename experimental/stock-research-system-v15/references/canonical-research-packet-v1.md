# Canonical Research Packet V1

## Purpose

`canonical-research-packet-v1` is the sole semantic and numeric input to the
workbook, native Google Sheet, Executive Summary, Context, optional Business
Drivers V2 & Projections, GTM & Market, Leadership & Execution, and Investment
Memo views. It is
created after bridge review and before any downstream rendering. Ordinary new
valued releases use `packetVersion: 1.5`; policy-set-V1 research-only uses 1.6;
V4 valued and policy-set-V2 research-only use 1.7. All retain the stable top-
level `schemaVersion: canonical-research-packet-v1`. V1.3 added listed-instrument, Financial History,
prior-setup backtest, and independent decision-prose contracts. V1.5 adds the
all-or-none connected investor-view trio. Preserved V1.3/V1.4 packets remain
valid and immutable.

Packet V1.6 adds a backwards-compatible research-only union. It declares
`publication.mode: research_only`, embeds the hash-bound valuation-eligibility
payload, and uses a strict withheld-decision shape. It contains no scenario,
target, recommendation, 2x, or valuation-derived entry outputs. Follow
`research-only-publication-contract-v1.md`. Historical packets without
`publication` and new `publication.mode: valued` packets keep the V1.5 valued
contract.

Packet V1.7 adds the valued pre-profit capital-intensive union. It carries
`scenario-policy-v4`, a price-independent target block, and the exact selected
policy identity at `valuationModel.policy`. The corresponding ResearchRun also
hash-binds the separate `valuation-policy-selection-v2` proof. V1.7 changes no
V2/V3 arithmetic or historical packet bytes. Follow
`preprofit-capital-intensive-valuation-contract-v1.md`.

Packet V1.8 is the additive policy-set-V3 boundary. Every new V3 release uses
`packetVersion: 1.8`, whether an ordinary predecessor or the final pre-profit
branch is selected. A selected final branch carries `scenario-policy-v5`, the
same closed nine-field policy identity with `valuation-policy-set-v3`, and the
four exact target/policy hashes. V3 research-only carries selector-derived
`valuation-eligibility-v3`. V5 adds symmetric `controlled-capital-claims-v1`
ledgers and the deterministic common-equity solver without changing frozen
V4 arithmetic or packet bytes. Follow
`controlled-capital-claims-contract-v1.md`.

V5 decision dilution is scenario-aware. `decision.dilution.basicShares` is the
point-in-time basic-share claim, while `decision.dilution.dilutedShares` is the
final BASE-scenario `dilutedShares` from `scenario-policy-v5`, after BASE
convertible settlements and BASE contingent dilution. `dilutionPct` is that
final denominator divided by basic shares, minus one. V4 keeps its frozen base
denominator of point-in-time basic shares plus ordinary dilutive claims.

The machine-readable contract is
`schemas/canonical-research-packet-v1.schema.json`. The deterministic
normalizer, validator, serializer, and hasher are in
`scripts/canonical_packet.py`.

## Required sequence

1. Build the source ledger, Context packet, proposed bridges, public-equity
   bridge decisions, optional `business-drivers-v2` model, valuation, technical
   packet, and decision facts. Reconcile driver findings back into the memo's
   thesis, risks, falsifier, and monitoring without crossing Context, valuation,
   or OHLCV ownership boundaries.
2. Apply the `no-ai-slop` pass to every user-facing view while preserving
   sourced facts, stable IDs, formulas, and numeric values. Revalidate any
   changed Context packet.
3. Run `canonical_packet.py normalize` while the run is still before
   `local_built`.
4. Run `canonical_packet.py validate` and stop on any error.
5. Freeze the exact deterministic bytes and SHA-256 returned by the normalizer.
6. Render the workbook, previews, writeback, and optional offline HTML from
   those bytes and transition to `local_built`. Create the new native Google
   Sheet, complete readback, and transition to `sheet_verified`. Only then
   render the final Sites snapshot with the exact Sheet ID, URL, canonical hash,
   and verification timestamp; its generation time must be on or after Sheet
   verification. Record the same packet hash in the ResearchRun manifest and
   every Sheet/Sites readback.
7. If any semantic or numeric field changes before release, create a new
   normalized packet, recompute the hash, and rebuild every downstream artifact.
   If the prior run is already deployed or complete, create a new ResearchRun
   with parent lineage and preserve the original artifacts. A
   `releaseKind: editorial_revision` run additionally proves zero numeric-leaf
   differences.

Example:

```bash
python3 scripts/canonical_packet.py normalize \
  --input AMD.draft-research-data.json \
  --manifest ResearchRun_AMD.json \
  --context-packet AMD_Context.context-data.json \
  --output AMD_Investment_Analysis.research-data.json
python3 scripts/canonical_packet.py validate AMD_Investment_Analysis.research-data.json
```

## Stable field contract

- Sources use `publishedAt` and an explicit boolean `primary`; `date` and
  authority-name inference are not canonical.
- `listedInstrument` is the source-backed security actually priced. It requires
  a stable instrument ID, ticker, exchange, listing, `common_stock` or `adr`
  type, trading currency, underlying security, and nonempty source and primary-
  source arrays. Primary IDs are a subset of source IDs. A supplied
  `depositaryRatio` carries its own sourced ADR-to-underlying share ratio.
- `decision.instrumentId` and `technicalSetup.instrumentId` exactly equal
  `listedInstrument.instrumentId`. For an ADR, `decision.vehicle` names both the
  listed ticker and ADR; a generic “common equity” label is insufficient.
- `financialHistory.headers` contains exactly six labels and exactly one `LTM`.
  `valuesByMetric` accepts only Revenue, Gross Profit, Opex, Operating Income,
  EBITDA, Diluted EPS, Operating Cash Flow, Capex, Cash & Equivalents, Total
  Debt, and Diluted Shares using the standardized labels in the JSON schema.
  Revenue, Operating Income, and Diluted Shares are mandatory. Every row has six
  finite-number-or-null observations, at least one number, and a nonempty
  resolvable source-ID array under the exact same metric key. Notes may use only
  populated metric keys. Producer-supplied FCF is forbidden.
- For scenario-policy V2/V3, the Financial History LTM Revenue, Operating Income, and Diluted
  Shares values and source sets exactly reconcile to the corresponding
  scenario-policy input anchors. V4 instead reconciles LTM Revenue, Gross
  Profit, Operating Income, Operating Cash Flow, Capex, Cash & Equivalents, and
  Total Debt to its target-input anchors. Its GAAP Diluted Shares row remains
  historical disclosure only: V4/V5 use the separate source-bound
  `shareCountBasis` point-in-time claim universe as its denominator.
  Operating income cannot be relabeled as EBITDA, and a negative value cannot
  be replaced with adjusted EBITDA.
- `priorSetupBacktest` always records `required`, `applicabilityReason`, and a
  resolvable `sourceId`. When required, it contains the exact security instrument
  and ticker, benchmark ticker, dated start/end prices, actual/benchmark/relative
  returns, known-at-the-time facts, recommendation/sizing/2x/event/technical
  reconstruction, and five-part scorecard. Returns recalculate at full precision
  and required values cannot be null. When not required, the reason remains
  explicit and sourced.
- Context claims use `status`: `observed`, `inferred`, or `hypothesis`.
- Packet V1.5 requires `gtmMarket`, `leadershipExecution`, and the versioned
  `executiveSummary` together. Follow
  `integrated-investor-views-contract-v1.md`; `scripts/integrated_views.py`
  enforces cross-view IDs, evidence boundaries, controlled assessment labels,
  monitoring links, and the pointer-only summary.
- `gtmMarket` separates users, champions, administrators, buyers, approval
  gates, customer segments, and sales/partner/migration motions. Market sizing
  is `reported`, `triangulated`, or `not_estimated`. Sentiment carries its
  methodology, sampled cohort, limitations, observations, and official
  counterevidence; it cannot serve as an incidence or demand estimate.
- `leadershipExecution` links named executive mandates and attributed proof
  points to the exact challenges required by the Context, Business Drivers, and
  GTM case. Every challenge has exactly one assessment—`proven`,
  `credible_but_unproven`, `mixed`, `unproven`, or `concern`—plus one monitoring
  link. Each executive date is evidence-labeled with `roleDateBasis` as
  `effective`, `announcement`, or `public_verification`; renderers must not turn
  the latter two into an implied start date. Team design separately records
  decision rights, succession depth, and incentive alignment.
- Versioned `executiveSummary` contains no duplicated decision value or prose.
  It stores only the allowed `/decision/...` pointers, selected Context,
  Business Driver, GTM, and leadership IDs, and monitoring references. The
  renderer resolves the one-page brief from the same packet at display time.
- An optional `businessDrivers` extension uses
  `modelVersion: business-drivers-v2` and follows
  `business-drivers-contract-v2.md`; V1 remains read-only historical. V2 carries
  model identity/dates/status, headline/summary/evidence boundary, `archetype`,
  ordered `forecastPeriods`, `modules[]`, `drivers[]`, flat `kpis[]`,
  `forecastSeries[]`, `reconciliations[]`, bear/base/bull `scenarios[]`,
  `sensitivities[]`, `monitoring[]`, one `holdout`,
  `integratedTakeaways[]`, `investmentHandoff`, `checks[]`, and
  `decisionIntegration`. Its `modelSha256` recalculates over deterministic model
  JSON with the hash field removed.
- `businessDrivers.googleSheetUrl` is optional only for draft compatibility. A
  full V2 release sets it to the separate verified native Driver Sheet before
  computing `modelSha256`. The run's `driverSheetReadback`, Sites
  `links.driverModel`, and Sites `audit.driverSheet` bind the same spreadsheet
  identity, model hash, verification time, and source-workbook hash when
  present. The final Sites snapshot is generated after both the Driver Sheet
  and main 14-tab Sheet verify.
- `modules[]` contains exactly one disposition for each lens: `demand`,
  `capacity`, `product`, `deployment_margin`, and `unit_economics`. Each module
  has status `modeled`, `not_applicable`, or `insufficient_disclosure`, a
  rationale, driver IDs, KPI IDs, and source IDs. SaaS models use self-serve,
  rep-productivity, product, and deployment mechanics only when material; other
  archetypes use their actual economic equivalents.
- Every driver resolves through `moduleId` to source IDs, Context claim IDs, and
  applied Investment Memo bridge IDs. Drivers, KPIs, forecast series, and
  takeaways use one controlled evidence class: `reported`, `derived`,
  `assumption`, `backsolve`, `allocation`, `proxy`, or `scenario`.
- Every `forecastSeries` has one value per forecast period and one
  `aggregationRole`: `primary`, `component`, `allocation`, or `transfer`.
  Component, allocation, and transfer series resolve to a reconciliation group.
  Product/channel allocations use `relationship: non_additive_allocation`.
  Migration or channel transfers use strict `relationship: transfer`, distinct
  `transferMetricId`, `sourceMetricId`, and `destinationMetricId`, and
  `netZero: true`; the transfer is nonnegative and cannot exceed either route in
  any period. Neither route is added to parent revenue a second time. At least
  one `sum_to_parent` group reconciles a primary series. Model deployment
  cost-to-serve and margin effects separately.
- Bear/base/bull scenarios use the same `(metricId, period)` output set, and
  base outputs equal the published base forecast. Every driver appears in a
  sensitivity, monitoring item, and integrated takeaway. Every applied memo
  bridge appears in an integrated takeaway. `investmentHandoff.headlineMetrics`
  resolve exactly to a KPI or forecast-series period, and every published model
  check is `OK`.
- CAC, LTV, and payback KPIs require `definition` and
  `benchmarkComparability` text covering cohort, allocated cost pool,
  gross-margin basis, retention treatment, horizon, and any method mismatch.
  Begin the comparability text with `comparable:`, `directional_only:`, or
  `not_comparable:`.
  Undisclosed inputs keep the result assumption-led; a bare ratio is not enough
  to call performance good or bad.
- `businessDrivers.holdout` has disposition `archived_ex_ante`,
  `reconstructed_point_in_time`, `prospective_pending`, or `not_applicable`.
  Mature tests separate forecast and actual source sets by cutoff and
  recalculate row errors, total error, component WAPE, and
  `offsettingErrorGap`. Pending or not-applicable holdouts have no actual rows or
  scorecard. A reconstructed holdout cannot claim the full model is validated;
  `validationClaim` and `caveats[]` state the tested and untested scope.
  Every forecast vintage records cutoff/freeze evidence and a frozen artifact
  hash. Archived and prospective freezes do not follow the cutoff; a
  reconstruction is explicitly frozen after it.
- `businessDrivers.decisionIntegration.status` is `reconciled_input` only when
  exactly two `inputBindings[]` freeze distinct forecast series marked with
  matching `decisionRole: top_line` and `decisionRole: profitability`; the
  top-line series is `primary`. Bind with `driverMetricId`, `driverPeriod`,
  full-precision driver/valuation values, the matching series unit, and a JSON
  Pointer below `/valuationModel/`.
  Otherwise use `supplemental_not_incorporated` with empty bindings, populate
  `informs[]`, and list valuation, recommendation, and technical setup in
  `doesNotChange[]`. The model carries its own SHA-256 and native Google Sheet
  URL in the Sites snapshot/run metadata.
- A V4/V5 valued release always uses `supplemental_not_incorporated` with empty
  `inputBindings[]`. Business Drivers may explain and monitor the pre-profit anchors,
  funding need, and execution path, but cannot overwrite the frozen target
  inputs or policy output.
- `contextBridges` contains the independently reviewed dispositions, never the
  unreviewed proposal list. Preserve proposals separately as
  `proposedBridges` when useful.
- Reviewed bridge status is `applied`, `rejected`, or `supporting_only`.
  `changeType` is `memo_only` or `numeric`.
- Canonicalize legacy memo target `way_to_be_wrong` to `invalidation` before deriving a stability key. The canonical memo targets are `thesis`, `risk`, `invalidation`, and optional `catalyst`.
- Apply exactly one bridge for thesis, risk, and invalidation. Catalyst is the only optional applied key. Numeric/model candidates remain `supporting_only` or `rejected`; automated full mode has no applied model change.
- Context claims and bridges cannot carry current price, target/2x, technical posture, support/resistance, buy range, or OHLCV data.
- Technical independence is stored in `technicalIndependence` with identical
  pre/post hashes. Bridge history cannot create a technical field.
- Valuation scenario IDs are `bear`, `base`, and `bull`. Expected target,
  expected return, loss probability, conditional expected loss, scenario
  returns, and 2x probability/price are deterministically recalculated at full
  precision.
- `valuationModel.entryPolicy` is the OHLCV-free `valuation-entry-v1`
  sensitivity. It records the method-specific expected-return, BASE-non-loss,
  and 35%-loss-probability ceiling candidates, the binding constraint, the
  full-precision valuation entry ceiling, and its deterministic scenario-input
  hash. Scenario-policy V2/V3 use 15%; V4/V5 use 25%.
- `valuationModel.scenarioPolicy` follows the versioned dispatcher. Reconstruct
  scenario-policy V2/V3 under `scenario-valuation-contract-v1.md`, V4 under
  `preprofit-capital-intensive-valuation-contract-v1.md`, and V5 under both
  pre-profit contracts. For V4 require `packetVersion: 1.7+`; for V5 require
  `packetVersion: 1.8+`. Both require exact `valuationModel.policy` equality to the
  selected policy-set version, policy/method/schema IDs, input hash, target-
  input hash, target-block hash, policy hash, and `status: selected`. Its
  `targetInputs` and target block exclude current price. An effect may change
  only its named scenarios and must be linked to a unique economic-effect ID so
  it cannot be counted a second time. V4/V5 also require source-bound
  `issuerIdentity`, excludes the target ultimate parent and its other listings
  from peers, and uses `baseDilutedShares`, `preContingentTargetPrice`, final
  `dilutedShares`, and contingent `dilutionFactor`. V5 additionally binds the
  subject and peer controlled-capital-claim ledgers, settlement rows,
  post-conversion share bridge, and common-value pool. Bear, base, and bull must
  each have positive post-funding equity value; there is no zero floor.
- `valuationModel.policy` is reserved for V4/V5. It is absent from scenario-policy V2/V3 packets
  and their Sheet/Sites/snapshot readbacks; do not add a generic policy alias.
- New policy-set-V2 selection is frozen outside the packet as
  `valuation-policy-selection-v2`, with normalized attempted inputs and exact
  input/failure/selected-policy hashes. For research-only, derive the embedded
  `valuation-eligibility-v2` attempt rows only from that validated proof with
  `build_valuation_eligibility_from_selection`.
- New policy-set-V3 selection is frozen outside the packet as
  `valuation-policy-selection-v3` with the same ordered proof semantics and a
  V5 fourth candidate. Research-only embeds only the deterministic
  `valuation-eligibility-v3` projection. V3 selection metadata or V5 policy
  identity is forbidden on preserved policy-set-V1/V2 lanes.
- The decision retains uppercase `BEAR`, `BASE`, and `BULL` scenario IDs to
  match `ResearchRunV1`; its prices, probabilities, returns, dilution, source
  IDs, claim IDs, and bridge IDs must reconcile exactly.
- The decision also requires nonblank `vehicle`, `primaryDownside`, and
  `falsifier`. `vehicle` must express an investable action consistent with
  `buy`, `watch`, or `avoid`. `primaryDownside` is one causal sentence covering
  the 12–18 month owner outcome, not a risk list. `falsifier` names an observable
  review-window signal and the resulting change to the current recommendation.
- Those three fields are public-equity synthesis. They cannot contain technical
  setup logic or exactly reproduce normalized prose from a Context bridge.
  Context may inform the question; it does not author the security decision.
- `decision.entryPolicy` is the deterministic
  `valuation-technical-entry-v1` intersection. It must copy
  `valuationModel.entryPolicy.valuationEntryCeiling` and
  `technicalSetup.buyRange` separately, then expose the technical interval
  capped by the valuation ceiling as `actionableBuyRange`. Store `null` when
  the two do not overlap. `decision.buyRange` is only a compatibility alias for
  `actionableBuyRange`; it can never alias the technical range silently.
- Renderers may round only in display components. Readbacks retain the packet's
  full-precision values.

## Legacy aliases

The normalizer accepts documented legacy aliases only to migrate a draft before
rendering. It never silently resolves a conflict. Examples include
`date → publishedAt`, `epistemicStatus → status`, `scenarioId → id`, and known
technical level containers.

Legacy normalization after a Sheet or Sites artifact was rendered does not
retroactively validate that release. A changed normalized hash requires a full
downstream rebuild. Evaluation tooling may construct a separate normalized
semantic view of a historical packet for diagnosis, but must preserve the
historical source-packet byte hash and must not call that view the deployed
canonical packet.

## Deterministic decision and technical fields

- Use `scripts/decision_policy.py` as the public derivation contract. The only recommendation classes are `buy`, `watch`, and `avoid`; the only 2x verdicts are `credible`, `bull_case_only`, and `not_credible`.
- Use `scripts/canonical_packet.py` to enforce V1.3 decision prose and listed-
  instrument identity. A `buy`
  vehicle expresses affirmative ownership, a `watch` vehicle expresses no new
  position/watchlist treatment, and an `avoid` vehicle expresses no ownership
  or exit. The falsifier must say how that controlled recommendation would
  change when the named observable is reviewed.
- Normalize scenario IDs case-insensitively, store valuation IDs as `bear`/`base`/`bull`, and store decision IDs as `BEAR`/`BASE`/`BULL`.
- Build `technicalSetup` with `scripts/technical_entry.py`. Require `methodVersion`, normalized-row `inputSha256`, `indicatorInputs`, ATR14/RSI14/SMA20/SMA50/SMA200 values, `supportAnchor`, full-precision levels and buy range, controlled posture, source IDs, row/date metadata, and `technicalSha256`.
- Build the valuation entry ceiling and actionable intersection with
  `scripts/decision_policy.py` after scenario and technical construction. Keep
  `decision.technicalBuyRange` byte-identical to `technicalSetup.buyRange`, but
  never feed the valuation ceiling or Context into the technical object or its
  hash.
- `technicalSha256` is SHA-256 of deterministic JSON containing, in order-independent canonical form: `methodVersion`, `inputSha256`, `asOfDate`, `currentPrice`, `indicatorInputs`, `indicators`, `supportAnchor`, `nearestSupport`, `nearestResistance`, `buyRange`, `posture`, `sourceIds`, `rowCount`, `firstDate`, and `lastDate`. The `technicalSha256` field itself is excluded.
- Derive every reviewed bridge `stabilityKey` as `<destination>:<normalized_target>:<changeType>`. The normalizer rejects a supplied conflict and duplicate applied key. See `context-bridge-policy-v1.md`.

Example technical build:

```bash
python3 scripts/technical_entry.py \
  --input FROZEN_TICKER_OHLCV.json \
  --as-of 2026-07-10 \
  --source-id TICKER-MD-01 \
  --output TICKER.technical-entry.json
```
