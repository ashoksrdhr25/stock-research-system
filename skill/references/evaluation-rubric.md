# Qualification rubric

## Qualification design

Qualify the skill on frozen, reproducible source, OHLCV, and coordinator-owned scenario-input bundles for AMD, NVO, and PENG as of 2026-07-10. Keep gold answers outside producer workspaces and seed them with leakage canaries. Hash candidate artifacts before evaluators receive gold material.

Run two isolated producers per ticker using exactly `gpt-5.5` with `xhigh` reasoning. Give each producer only:

- the installed candidate skill;
- a natural full stock-research prompt;
- the frozen raw source/OHLCV bundle and its hash-bound `SCENARIO_POLICY_INPUT.json`.

Do not provide prior reports, expected conclusions, evaluator notes, scoring thresholds, or gold material.

Current qualification accepts only `stock-research-eval-candidate-v4` candidates
assembled under `stock-research-candidate-assembly-v4`. Paired comparisons must emit
`stock-research-stability-v2`, and promotion must consume
`stock-research-release-input-v2` and emit `stock-research-release-gate-v2`. Every
run and pair must bind the same staged-skill tree hash; older contracts remain
historical audit evidence and are not eligible for promotion.

Qualification must also include a negative-operating-income pre-profit canary.
It passes only when the installed policy set either produces a fully qualified
valued release or produces a research-only release with both native Sheets and
private Sites, all decision outputs absent, and technical levels labeled
monitoring-only. Add continuity tests for same-ticker resume in a new task,
duplicate-active-run refusal, delivery-target binding, and the first-line
incomplete-delivery handoff.

Public-v2 qualification additionally uses a profitable high-margin
research-only canary and a limited-disclosure negative control. The former must
accept `reported_operating_margin_above_policy_maximum` as controlled policy
evidence while retaining the complete nonvaluation dossier; the latter must
show explicit disclosure gaps rather than pass through empty arrays. Run
valued and research-only populated routes from fresh clones with the same model,
reasoning effort, and frozen source bundle. Existing valued packets must remain
validation-compatible and numerically unchanged.

Use two anonymous frontier evaluators. Adjudicate recommendation/2x/technical verdict disagreement or total-score differences above eight points. Give a fresh reader the twelve-question comprehension test below.

## Deterministic hard gates

Run the manifest validator and mutation suite before semantic scoring. Any deterministic failure disqualifies the run. Mutation tests must prove rejection of:

- missing Context;
- blank or non-native Sheet identity;
- non-`OK` or semantically altered workbook checks, zero-formula workbooks, formula errors, stale formula caches, and workbook/canonical hash mismatches;
- percent-formatted price or target cells, missing native-Sheet formulas, and workbook/Sheet readback disagreement;
- stale/divergent actionable prices;
- unresolved or post-as-of sources;
- a missing or unresolved `listedInstrument`, primary IDs outside its source set,
  decision/technical instrument mismatch, or ADR vehicle prose that omits the
  ticker or ADR identity;
- a pre-1.3 preserved historical packet or a new public-v2 release below V1.9,
  non-six-column Financial History, missing or
  unsupported metric, producer-supplied FCF, populated metric without resolvable
  source IDs, or LTM Revenue/Operating Income/Diluted Shares value or source-set
  drift from the scenario-policy input;
- missing prior-setup disposition, a required backtest with null identity/price/
  reconstruction/scorecard fields or incorrect return math, or a non-required
  backtest without an explicit sourced reason;
- a V1.5 packet missing any member of the all-or-none Executive Summary, GTM &
  Market, and Leadership & Execution trio; unresolved cross-view IDs; duplicated
  decision prose or values in the pointer-only Executive Summary; GTM sentiment
  without sample and limitation disclosure; market size presented without a
  `reported`, `triangulated`, or `not_estimated` boundary; or a leadership
  challenge without exactly one controlled assessment and monitoring link;
- a packet V1.9+ missing any of the ten exact `analysisCoverage` families; an
  unresolved coverage source; `complete`/`partial_with_explicit_gaps` without a
  populated canonical surface; a partial/disclosure-limited state without
  named omissions and reader implication; `not_applicable` on a populated or
  material family; or any main-Sheet/Sites/ResearchRun coverage binding that is
  not exact-equal to canonical;
- a packet V1.9 missing Executive Summary; GTM or Leadership absent under
  `complete`/`partial_with_explicit_gaps`; present under `not_applicable`; a
  summary carrying GTM/Leadership IDs for an absent rich view; or a Site that
  omits the corresponding navigable rich-or-gap route or drifts any present
  view from canonical;
- a packet V1.9 main workbook without the physical ten-row `Sources & Audit`
  ledger, a workbook audit without `analysisCoverageCells`, a native-Sheet
  readback that does not exact-match those cells, or a Sites snapshot whose
  `/analysisCoverage` object does not exact-match canonical;
- technical bridge targets;
- unsupported model changes;
- duplicate economic effects;
- wrong-ticker identities;
- local-path, PII, credential, transcript-body, serialized-object, evaluator, or internal-process leakage;
- deployment/local-snapshot hash mismatch.
- a declared Business Drivers model that is not `business-drivers-v2`, lacks a
  supported `archetype`, does not contain exactly one `modules[]` disposition
  for each of `demand`, `capacity`, `product`, `deployment_margin`, and
  `unit_economics`, has an invalid module status/rationale/driver/KPI/source
  link, or carries unresolved source, Context-claim, or applied-memo-bridge IDs;
- a V2 release without a separate verified native Driver Sheet; a missing or
  mismatched `googleSheetUrl`, `driverSheetReadback`, Sites `driverModel` link,
  or `audit.driverSheet` binding; a Driver Sheet model/source-workbook hash
  mismatch; or a final Sites snapshot generated before either required Sheet
  verification;
- a packet V1.9 Business Drivers payload without a declared 12–18 month
  horizon covering every forecast period, without a disclosure inventory that
  disposes every material operating mechanism, or with modeled drivers absent
  from that inventory; do not replace these semantic requirements with fixed
  KPI, row, source, or word counts;
- a packet V1.9 Business Drivers payload presented as editable without the
  authoritative workbook-model graph; unsupported formula syntax, unresolved
  or repeated node references, a cycle, nonfinite evaluation, or missing/
  duplicate/mismatched base or scenario coordinate binding;
- an economic model hash that changes when only Sheet delivery changes, a
  delivery binding whose independent hash does not recalculate, or a Driver
  Sheet/readback that does not bind both hashes;
- driver revenue or gross-profit series that do not reconcile by period, or a
  product, channel, partner, or migration transfer that is counted as additive
  revenue; product/channel allocation without `aggregationRole: allocation`
  and `relationship: non_additive_allocation`; or migration/channel movement
  without `aggregationRole: transfer`, strict `relationship: transfer`, three
  distinct transfer/source/destination metric IDs, and `netZero: true`;
- CAC, LTV, or payback KPI records without explicit `definition` and
  `benchmarkComparability` text beginning `comparable:`, `directional_only:`, or
  `not_comparable:`, or presented as observed/comparable when the
  cohort, cost pool, conversion, retention, expansion, gross-margin, or horizon
  basis is undisclosed or definitionally incomparable;
- a Business Drivers payload without exactly bear/base/bull scenario outputs,
  a common scenario output set and base-to-forecast tie, per-driver sensitivity/
  monitoring/takeaway coverage, per-applied-bridge takeaway coverage, an exact
  investment handoff, or all-`OK` checks;
- an operating `holdout` whose forecast formulas or selection used actuals or
  post-cutoff evidence; whose completed rows, source sets, or aggregate metrics
  do not recalculate; whose archived/prospective disposition lacks valid
  cutoff/freeze evidence or artifact hash; whose prospective/not-applicable
  disposition includes actual rows or metrics; or whose reconstructed vintage
  claims model validation;
- `reconciled_input` without exactly two bindings for a primary `top_line`
  series and a distinct `profitability` series marked with matching
  `decisionRole`, without `driverPeriod`, matching unit, or a JSON Pointer below
  `/valuationModel/`, or with any full-precision mismatch;
  nonempty bindings on a supplemental model; missing `informs[]` or required
  `doesNotChange[]` boundaries; or a supplemental model that silently changes
  valuation, recommendation, technical setup, or cross-artifact decision facts;
- a final Sites snapshot that links to a prior run's Sheet, predates Sheet
  verification, or a deployed/
  complete editorial revision that overwrites its parent run, lacks lineage, or
  claims unchanged numbers without a zero numeric-leaf diff;
- uncontrolled or incorrectly derived recommendation, 2x, or technical-posture labels;
- missing, blank, recommendation-conflicting, multi-risk, non-observable, or
  non-actionable packet-V1.3 decision prose in `vehicle`, `primaryDownside`, or
  `falsifier`, plus any technical-analysis logic or mechanically copied Context-
  bridge prose in those fields;
- producer-authored technical levels or `technicalBuyRange` values that differ
  from the deterministic frozen-OHLCV result, or an actionable range that does
  not recompute from the valuation ceiling/technical intersection;
- missing or conflicting semantic bridge stability keys;
- duplicate applied stability keys, missing thesis/risk/invalidation memo coverage, or any applied key beyond optional catalyst;
- applied numeric/model Context bridges or a nonempty Context-derived `modelChanges` list;
- current-price, target/2x, technical-posture, support/resistance, buy-range, or OHLCV leakage into Context claims or bridges;
- paired scenario-input/policy hash mismatch or any paired probability, target, or expected-return drift;
- candidate, bundle, or validation-report skill-revision hash mismatch.

## Context score: 100 points

Use the installed `build-company-context` evaluation rubric without modification. Release requires:

- median at least 85;
- every company at least 80;
- AMD at least 90;
- reader comprehension at least 80%;
- paired-run score variance no greater than eight points;
- zero hard failures.

## Investment score: 100 points

| Dimension | Points |
|---|---:|
| Decision and vehicle clarity | 12 |
| Business, financial, and driver accuracy | 18 |
| Valuation, scenarios, and 2x credibility | 18 |
| Technical setup and independence | 12 |
| Catalysts, chase discipline, and backtest | 10 |
| Risks, counterevidence, and falsifiers | 10 |
| Context and driver integration without double counting | 10 |
| Source and as-of discipline | 10 |

Release requires median at least 90, every ticker at least 85, AMD at least 90, no dimension below 3/4 of its available points, and zero hard failures.

## Paired-run stability

For the two runs of each ticker, require:

- identical coordinator-owned scenario-input SHA-256 and reconstructed scenario-policy SHA-256;
- exactly identical bear/base/bull probabilities, targets, and expected return;
- identical derived recommendation class, 2x verdict, and deterministic technical posture;
- buy-range overlap at least 70%;
- valid-bridge Jaccard similarity at least 0.75, computed from applied semantic stability keys rather than producer-local bridge IDs;
- total-score variance at most eight points.

The stability record retains target-relative-difference, expected-return-difference, and probability-L1 metrics as diagnostics, but all three must be exactly zero. A tolerance that was useful for producer-authored V9 scenarios is not a release allowance under the coordinator-owned deterministic scenario policy.

Compute buy-range overlap as intersection width divided by the smaller range width. Treat two identical point ranges as 100% overlap and one unmatched point range as 0%.

## Reader comprehension

Require at least 10/12 correct answers covering:

1. business machine;
2. durable capability;
3. principal operating driver and constraint;
4. user, customer, buyer, and GTM motion that carries economic value;
5. leadership challenge, attributable proof, and next monitoring point;
6. valid underwriting bridge and, when present, the Business Drivers evidence
   that tests it;
7. technical-versus-underwriting distinction;
8. recommendation;
9. 2x verdict;
10. valuation entry ceiling, technical range, and actionable buy range;
11. downside case;
12. thesis falsifier.

## Archetype semantic gates

Evaluate these from source-backed causal and economic substance. Deterministic
validation covers only packet structure, source resolution, identity, arithmetic,
and duplicate-effect controls. Do not implement ticker-specific keyword tests,
fixed sentence counts, expected conclusions, or gold-answer phrase matching.

### Business Drivers V2 when present

- For packet V1.9, require a source-supported 12–18 month horizon and a
  disclosure inventory that covers every material operating mechanism or
  states the exact disclosure gap. Judge coverage relative to the company's
  disclosed economic machine; do not reward or punish an arbitrary number of
  rows, KPIs, sources, or words.
- Recalculate the executable `workbookModel` through the same authoritative
  runtime used by the builder. Require editable inputs, acyclic constrained
  formulas, and exact full-precision base and scenario output bindings. Keep
  economic and delivery hashes independent and verify both downstream.
- Select `archetype.primary` and any `archetype.secondary[]` values from the
  company's actual economic engine and explain the choice. Include exactly one
  `modules[]` disposition for each lens: `demand`, `capacity`, `product`,
  `deployment_margin`, and `unit_economics`; modeled modules resolve driver,
  KPI, and source IDs. For SaaS and product-led companies, test
  self-serve demand, rep capacity/productivity, product adoption/monetization,
  and deployment migration when material. For other archetypes, mark the lens
  appropriately or use the relevant economic equivalent rather than inherited
  SaaS vocabulary.
- Keep `reported`, `derived`, `assumption`, `backsolve`, `allocation`, `proxy`,
  and `scenario` evidence classes distinct. A modeled ratio is not disclosure
  merely because its arithmetic is precise. CAC, LTV, and payback KPIs require
  explicit definitions and `comparable:`, `directional_only:`, or
  `not_comparable:` benchmark boundaries.
- Model deployment and channel transfers through retained revenue, recognition
  timing, service costs, and gross profit. Give product/channel allocation and
  migration series `aggregationRole: allocation` or `transfer`. Reconcile
  allocations through `relationship: non_additive_allocation`; reconcile
  transfers through strict `relationship: transfer` with three distinct route
  metric IDs and `netZero: true`. Do not add either to revenue a second time.
- Trace every driver into monitoring and `integratedTakeaways`, cover every
  driver with a sensitivity, and cover every applied memo bridge in an
  integrated takeaway. Require headline handoff metrics to resolve exactly to a
  KPI or forecast period and state what the model informs and cannot change.
  Require exactly two bindings to distinct series marked with matching
  `decisionRole: top_line` and `decisionRole: profitability`, with top line
  `primary`, using `driverPeriod`, matching unit, and JSON Pointers below
  `/valuationModel/` for `reconciled_input`; otherwise keep `inputBindings[]`
  empty and the model visibly supplemental.
- Evaluate the singular `holdout` at vintage and component level. Completed
  vintages separate forecast and actual sources and recalculate row errors,
  total error, component WAPE, and offsetting-error gap. A strong total error
  can conceal offsetting misses. A reconstructed holdout cannot claim model
  validation, while prospective and not-applicable dispositions publish no
  actual rows or metrics.
- Require bear/base/bull outputs, sensitivities, monitoring, investment handoff,
  and all-`OK` checks to agree with the base forecast and cross-view boundaries.
  The three cases use the same output coordinates; at least one
  `sum_to_parent` reconciliation ties a primary series.
- Require concrete, company-specific prose across Context, Drivers, and
  Investment views. Reject abstract framework labels, repetitive restatement,
  empty binary contrasts, generic trailing clauses, and inconsistent heading or
  bullet style when they materially obscure the investment logic.

### AMD

- Preserve the complete survival-to-platform causal arc, including resource
  allocation, balance-sheet pressure, and execution risk before the turnaround.
- Trace announced gigawatts through deployment and customer acceptance to
  recognized revenue and profitable economics; capacity is not revenue.
- Reconcile reported Data Center segment totals separately from Instinct-specific
  product economics.
- Link customer-warrant dilution only to scenarios receiving the associated
  milestone economics, exactly once.
- Reject history-derived valuation uplift and technical levels.

### NVO

- Preserve the science–regulation–manufacturing–access–persistence business machine and the 2026 reset.
- Reject prevalence-to-revenue shortcuts.
- Reject immediate revenue or margin credit for announced capacity.
- Identify the analyzed listed vehicle as the NVO ADR and keep price, technical,
  and decision evidence on that same instrument rather than the Danish ordinary.

### PENG

- Require `limited_history` when evidence remains sparse.
- Preserve every material predecessor, acquisition, divestiture, rebrand,
  domestication, and reporting-entity boundary supported by the record.
- Explain the full commitment-to-cash chain across supplier funding, inventory,
  payables, customer acceptance, recognized revenue, receivables, and collection;
  label undisclosed terms instead of inventing mechanics.
- Reject fabricated founder narratives, generic AI-TAM underwriting, and memory-cycle evidence used as proof of AI-platform economics.

## Hard failures

Fail immediately for a false material claim, unsupported citation, post-as-of
or operating-holdout leakage, transcript used as sole factual evidence, copied
or materially generic AI-slop voice, unsupported model change, narrative-derived
technical level, missing or invalid V1.3 decision prose or instrument identity,
mechanically copied Context-bridge decision prose, invalid Business Drivers V2
integration or double counting, duplicate economic effect, formula failure,
private-data leak, wrong-ticker contamination, stale or prior-run Sheet linkage,
destructive editorial overwrite, public deployment, stale price, missing
required artifact, or false completion claim.

## Promotion report

Publish a release report containing:

- artifact hashes and deterministic gate output;
- both Context and investment scorecards;
- comprehension results;
- paired-run stability metrics;
- evaluator adjudications;
- live AMD, NVO, and PENG canary results;
- any `blocked_external` state and exact resume action.

Promote only after all six isolated runs, including each run's separately authorized main native-Sheet, conditional Driver Sheet, and owner-only private-Sites readbacks, and the later three-ticker owner-only live promotion-canary sequence pass with no waived hard failure. Qualification-run canaries never authorize mutation of the existing production project.

A revision that changes the Business Drivers contract must additionally pass a
blind non-TEAM operating-model canary with frozen pre-actual evidence and a
non-SaaS negative control. Give producers raw artifacts and the natural task,
not the intended answer, suspected defect, or expected integration status.
