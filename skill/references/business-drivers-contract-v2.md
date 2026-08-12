# Business Drivers V2 contract

## Purpose

Business Drivers is the operating-model layer between Context and the
Investment Memo. It shows what creates demand, what constrains delivery, how
product use becomes revenue, what deployment or channel choices cost, and
whether the resulting economics support the forecast. It does not own technical
levels and cannot silently rewrite valuation.

`business-drivers-v1` remains readable for historical packets. Build every new
or materially revised model as `business-drivers-v2`, then normalize and
validate it through `scripts/canonical_packet.py` before rendering the workbook
or Sites report. Packet V1.9 adds a backwards-compatible hardened profile;
older V2 payloads remain valid under their originating packet versions.

## Canonical shape

A V2 payload contains:

- version, deterministic model hash, as-of dates, model status, data quality,
  headline, summary, and evidence boundary;
- `archetype { primary, secondary[], rationale }` and ordered
  `forecastPeriods`;
- for packet V1.9, a 12–18 month `forecastHorizon`, a material
  `disclosureInventory[]`, and an executable `workbookModel`;
- `modules[]`, `drivers[]`, flat `kpis[]`, `forecastSeries[]`, and
  `reconciliations[]`;
- bear, base, and bull `scenarios[]`, plus `sensitivities[]` and `monitoring[]`;
- one leakage-aware `holdout` disposition;
- `integratedTakeaways[]`, `investmentHandoff`, and recalculable `checks[]`;
- `decisionIntegration { status, explanation, nextAction, informs[],
  doesNotChange[], inputBindings[] }`.

For legacy V2, `modelSha256` keeps its historical calculation. For packet V1.9,
`economicModelSha256` is SHA-256 over deterministic economic JSON after
removing both self-hashes and every delivery-only field; `modelSha256` remains
its compatibility alias. Optional `deliveryBindingSha256` independently hashes
the exact provider delivery binding. A supplied mismatch is a hard error.

## Declare horizon and disclosure coverage

Packet V1.9 `forecastHorizon` contains `startDate`, `endDate`, an integer
`horizonMonths` from 12 through 18, every `coveredPeriodId`, and a rationale.
The start equals `decisionAsOfDate`; the end must equal the declared number of
calendar months later. The period IDs cover every forecast period exactly as a
set. A table that only republishes the next quarter cannot be labeled a
complete 12–18 month operating model.

`disclosureInventory[]` contains at least one mechanism for every operating
lens. Each mechanism states its ID, lens, label, materiality, status, rationale,
sources, and modeled driver IDs. Status is `modeled`,
`insufficient_disclosure`, or `not_applicable`; only the last uses
`not_material`. Every modeled driver resolves to exactly one same-lens
mechanism. This is a disclosure-aware completeness test, not a minimum KPI,
row, or word count.

## Executable workbook model

Packet V1.9 may call the Driver Sheet editable only when `workbookModel` passes
`scripts/workbook_model.py`. The graph uses schema
`business-drivers-workbook-model-v1`:

- `nodes[]` contains at least one `input` with a finite editable `value` and one
  `formula` with constrained `+`, `-`, `*`, `/`, parentheses, numeric literals,
  and `@{nodeId}` references;
- every node carries ID, label, forecast period, unit, evidence class, and
  source IDs;
- formulas contain no functions, names, powers, code, or unresolved/repeated
  references, and the graph is acyclic;
- `outputBindings[]` covers every base forecast-series/period coordinate
  exactly once; and
- `scenarioOutputBindings[]` covers every bear/base/bull scenario output
  coordinate exactly once.

Each binding targets a formula node with matching period and unit and must
recalculate to the published value at full precision. The canonical validator
and workbook builder use this single grammar/evaluator; a renderer may compile
the accepted graph to spreadsheet cell formulas but may not reinterpret it.

## Separate economic and delivery identity

Keep external Sheet identity out of the economic model hash. After the native
Driver Sheet verifies, `deliveryBinding` records `economicModelSha256`,
`spreadsheetId`, `googleSheetUrl`, `verifiedAt`, `readbackSha256`, and optional
`sourceWorkbookSha256`; `deliveryBindingSha256` binds that exact object. A
different spreadsheet or readback changes the delivery hash without changing
the economic hash. `readbackSha256` is the SHA-256 of the raw external-provider
response bytes (`providerReadback.responseSha256`), never the hash of a
generated Driver-Sheet-readback wrapper that contains the binding itself.
Provider-backed readback, not a caller-authored local JSON file, is the
verification authority.

For packet V1.9, the compatibility name `sourceWorkbookSha256` has one exact
meaning: the byte SHA-256 of the exported nine-tab Driver XLSX. It equals the
audit's `workbookSha256` and provider contract's `driverWorkbookSha256`; it
never identifies the later fourteen-tab main workbook. The Driver XLSX does
not embed its own byte hash. The direct audit calculates that hash after
export, and the provider envelope, readback wrapper, canonical delivery
binding, ResearchRun, and Sites audit all copy and compare it.

This fixes the release order without a hash cycle: freeze the economic model,
export and directly audit the Driver XLSX, create and read back the native
Driver Sheet, add the verified delivery binding to the canonical packet, then
build and audit the final fourteen-tab main workbook from those final canonical
bytes. A provisional main workbook is neither required nor release evidence.

## Choose the archetype before the metrics

Choose one primary archetype and any material secondary archetypes from:

`subscription_saas`, `usage_based`, `transactional`, `marketplace`,
`hardware_systems`, `semiconductor`, `biopharma`, `financials`, `consumer`,
`industrial`, `energy_resources`, `mixed`, or `other`.

The archetype changes the content, not the control structure. A SaaS model may
use trials, paid conversion, rep capacity, seat expansion, migration, and CAC.
A semiconductor model may use design wins, unit demand, wafer or packaging
capacity, product mix, channel inventory, and gross profit per unit. A
biopharma model may use eligible patients, diagnosis and access, site capacity,
persistence, channel deductions, and contribution per patient. Do not rename a
SaaS funnel and force it onto a different business.

## Dispose all five operating modules

`modules[]` contains exactly one entry for each lens:

| `lens` | Question |
|---|---|
| `demand` | What creates qualified customer or unit demand? |
| `capacity` | What limits sales, fulfillment, production, or delivery? |
| `product` | How do adoption, mix, price, attach, or usage become revenue? |
| `deployment_margin` | How do deployment, migration, channel, hosting, implementation, or service choices affect revenue and profit? |
| `unit_economics` | What does an acquired customer, unit, cohort, patient, or deployed asset cost and return? |

Each module has `moduleId`, lens, label, status, rationale, driver IDs, KPI IDs,
and source IDs. Status is `modeled`, `not_applicable`, or
`insufficient_disclosure`. A modeled module has at least one driver and KPI. An
unmodeled module has neither. “Not disclosed” is not permission to omit a lens
or present an assumption as a reported fact.

## Evidence and traceability

Every driver belongs to a modeled module and states its mechanism, base
assumption, sensitivity, investment implication, source IDs, Context claim IDs,
and applied memo bridge IDs. Every reference must resolve. A proposed,
rejected, or `supporting_only` bridge does not qualify as an applied Investment
Memo bridge.

Controlled evidence classes are:

- `reported`: directly disclosed and supported by at least one primary source;
- `derived`: calculated from identified inputs;
- `assumption`: an editable analyst input;
- `backsolve`: inferred by solving from a disclosed control;
- `allocation`: a non-additive split of a disclosed or modeled control;
- `proxy`: another observable used because the target metric is unavailable;
- `scenario`: a deliberate case choice, not a measured fact.

Every modeled driver is covered by its module's KPI set and directly by at
least one sensitivity, monitoring item, and integrated takeaway. Every applied
memo bridge appears in an integrated takeaway. These are release checks, not
presentation conveniences.

## KPI and unit-economics discipline

Each KPI resolves to one modeled module and one declared forecast period. It
states a value, unit, evidence class, formula, interpretation, and sources.

CAC, LTV, LTV/CAC, and payback require two additional strings:

- `definition`, using this auditable form:
  `cohort=...; cost_pool=...; gross_margin=...; horizon=...; retention=...;
  numerator=...; denominator=...`;
- `benchmarkComparability`, beginning with `comparable:`,
  `directional_only:`, or `not_comparable:` and then explaining why.

An undisclosed acquisition funnel, cost allocation, or retention input makes
the metric assumption-led even when the arithmetic is exact. `comparable`
means the benchmark uses the same definition, cohort, and horizon. Use
`directional_only` when it is informative but not like-for-like. A bare 4.5x
ratio is not enough to call unit economics good or bad.

## Forecast series and no-double-count routes

Every `forecastSeries` row has one value per `forecastPeriods` entry, a unit,
evidence class, source set, and `aggregationRole`. A series handed to valuation
also declares `decisionRole: top_line` or `profitability`:

- `primary`: a parent output, such as consolidated revenue or a margin series;
- `component`: included once in a `sum_to_parent` reconciliation;
- `allocation`: reconciles within a `non_additive_allocation` group and is not
  added again;
- `transfer`: movement between explicit source and destination series, such as
  on-premise-to-cloud migration or channel routing, and never additive to the
  consolidated output.

Every component, allocation, and transfer declares one
`reconciliationGroupId` and appears in exactly one matching reconciliation.
`sum_to_parent` and `non_additive_allocation` name a parent and component IDs.
The strict `transfer` relationship instead names `transferMetricId`,
`sourceMetricId`, and `destinationMetricId`, sets `netZero: true`, and proves
the transfer is nonnegative and does not exceed either declared route in any
period. Math recalculates within tolerance. At least one `sum_to_parent` group
reconciles a primary series.

This structure supports nested bridges. A recurring-revenue series can be a
component of total revenue and also the parent of a non-additive product or
route allocation. That does not make the inner allocation a second revenue
stream.

## Scenarios, sensitivities, and handoff

`scenarios[]` contains bear, base, and bull exactly once. If probabilities are
present, all three are present and sum to one. Each scenario uses the same set
of `(metricId, period)` outputs. Base outputs equal the declared
`forecastSeries` values; scenario labels cannot conceal a second base model.

`sensitivities[]` ties explicit assumption changes to driver IDs and investment
impact. `monitoring[]` turns each driver into an observable threshold and states
what crossing it changes.

`investmentHandoff.headlineMetrics[]` resolves to a KPI or forecast series and
matches its period, unit, and full-precision value. The boundary object links
the finding back to sources, drivers, Context claims, and applied memo bridges.
It states what the operating work means for the investment case even when the
numeric model is still supplemental.

## Holdout and leakage contract

The singular `holdout` records the current validation vintage. Its
`disposition` is:

- `archived_ex_ante`: the forecast artifact was frozen no later than the
  pre-actual cutoff;
- `reconstructed_point_in_time`: it was built later using only evidence
  available by the cutoff;
- `prospective_pending`: an ex-ante forecast is frozen, but actuals are not yet
  available;
- `not_applicable`: no defensible holdout can be formed, with the reason in
  `validationClaim` and `caveats`.

An archived, reconstructed, or prospective forecast records `cutoffDate`,
`frozenAt`, `forecastArtifactSha256`, and a frozen forecast source set. Frozen
time cannot follow the cutoff for archived or prospective vintages; a
reconstruction is explicitly frozen after the cutoff. Prospective vintages
have no actual sources, result rows, or metrics and cannot claim validation.

A completed holdout keeps forecast and actual sources in separate arrays.
Forecast sources must be published on or before the cutoff; actual sources must
be published after it. Each row repeats those subsets and recalculates
`error = forecast - actual` and `errorPct = error / actual`.

The scorecard recalculates total forecast and actual, total error percentage,
component WAPE, and
`offsettingErrorGap = componentWape - abs(totalErrorPct)`. This prevents a good
total from hiding large offsetting component misses. One reconstructed vintage
cannot validate undisclosed demand, capacity, allocation, or margin
assumptions. State what the test did not cover in `caveats`.

## Decision integration

Use `supplemental_not_incorporated` when the model sharpens the thesis,
monitoring, or risk framing but its numbers are not inside canonical valuation.
`inputBindings` must be empty, and `doesNotChange` explicitly includes
`valuation`, `recommendation`, and `technical_setup`.

Use `reconciled_input` only when two exact bindings prove both the top-line and
profitability handoff. Each binding contains `role`, `driverMetricId`,
`driverPeriod`, `driverValue`, `valuationPath`, `valuationValue`, and `unit`.
The valuation path is a JSON Pointer below `/valuationModel/`. The top-line
binding uses a primary forecast series marked `decisionRole: top_line`; the
profitability binding uses a different series marked
`decisionRole: profitability`. The modeled value, binding value, and resolved
valuation value match at full precision.

```json
{
  "role": "top_line",
  "driverMetricId": "revenue_total",
  "driverPeriod": "FY2028E",
  "driverValue": 6955.8451018265805,
  "valuationPath": "/valuationModel/scenarios/1/revenue",
  "valuationValue": 6955.8451018265805,
  "unit": "$mm"
}
```

Neither status can change technical setup. A supplemental model cannot claim to
drive the target, recommendation, or 2x verdict.

## What automation proves—and what review still owns

The validator proves controlled labels, dates and hashes, ID resolution,
module dispositions, period alignment, reconciliation math, non-additive and
transfer routes, unit-economics definition completeness, scenario consistency,
holdout source separation and error math, valuation bindings, handoff ties, and
reverse coverage.

Reviewer judgment still owns whether the archetype fits the company, each
mechanism is economically sound, assumptions are plausible, sources genuinely
support the claims, benchmark differences are material, the holdout is a fair
test, and the final prose makes a real investment point. Apply `no-ai-slop`
after cross-view reconciliation; never let an editorial pass change IDs,
evidence classes, formulas, or numbers.
