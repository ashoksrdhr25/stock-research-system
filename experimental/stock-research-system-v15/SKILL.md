---
name: stock-research-system
description: Run fail-closed, full public-equity research that synchronizes a source-backed company Context memo, an audited native Google Sheet, and private Sites views for Executive Summary, Context, optional Business Drivers & Projections, GTM & Market, Leadership & Execution, and Investment Memo. Use when the user explicitly invokes stock-research-system or requests substantive ticker research, initiation, thesis refresh, customer/user/buyer segmentation, go-to-market or market/sentiment research, management-caliber assessment, operating-driver or revenue forecasting, valuation and technical-entry analysis, a 2x-upside decision, or a complete publishable stock-research package. Default explicit invocations to the full workflow; use quick-screen or technical-only mode only when the user explicitly asks for that narrower scope.
---

# Stock Research System

Treat full stock research as one versioned release, not three independently written artifacts. Build every reader and audit surface from one canonical research packet. Fail closed when a required artifact, verification, or external publication is unavailable.

## Read before acting

- Read `references/full-run-contract.md` before every full run.
- Read `references/research-run-v1.md` before creating or changing a run manifest.
- Read `references/canonical-research-packet-v1.md` before assembling the canonical packet or changing a renderer.
- Read `references/deterministic-decision-contract-v1.md` before calculating the recommendation, 2x verdict, or technical entry.
- Read `references/context-bridge-policy-v1.md` before reviewing or applying any Context bridge.
- Read `references/business-drivers-contract-v2.md` before building, revising, backtesting, or integrating a Business Drivers model.
- Read `references/integrated-investor-views-contract-v1.md` before building or changing Executive Summary, GTM & Market, or Leadership & Execution views.
- Read `references/scenario-valuation-contract-v1.md` before selecting valuation anchors or constructing scenarios.
- Read `references/preprofit-capital-intensive-valuation-contract-v1.md` whenever reported operating income is nonpositive or a capital-intensive pre-profit lane may apply.
- Read `references/controlled-capital-claims-contract-v1.md` whenever the subject or a peer has convertible debt or preferred equity, or when qualifying policy-set V3 / scenario-policy V5.
- Read `references/workbook-audit-contract-v1.md` before building, auditing, uploading, or reading back a workbook.
- Read `references/research-only-publication-contract-v1.md` whenever a full run may be ineligible under every qualified valuation policy.
- Read `references/evaluation-rubric.md` when qualifying this skill, comparing runs, or promoting a new version.
- Read the project workflow and current output schemas before modifying an existing research system.
- Invoke `build-company-context` for the causal history and proposed bridges. Keep its ownership boundaries intact.
- Invoke `no-ai-slop` after cross-view reconciliation and before freezing user-facing Context, Business Drivers, or Investment Memo prose. Preserve sourced facts, stable IDs, formulas, and numeric values.
- Use the public-equity, spreadsheet/Google Sheets, and Sites workflows for their respective analysis, audit, and publication work.

## Choose the mode

- Use `full` for every explicit invocation and every substantive company-investment decision unless the user explicitly requests a narrower result.
- Use `quick` only when the user explicitly asks for a screen, triage, or lightweight view.
- Use `technical_only` only when the user explicitly limits the request to charts, price levels, or technical setup.
- Never silently downgrade `full` because tools, permissions, authentication, or quotas are unavailable. Record `blocked_external` and preserve resumable state.

Only `full` mode is governed by the publication-completion contract below. Narrow modes must label omitted full-run artifacts explicitly and must not claim a complete stock-research release.

## Execute a full run

Before creating a run, load the project delivery configuration and discover the
latest same-ticker manifest. Validate and resume a nonterminal run unless the
scope materially changed. Refuse a duplicate active initial run without an
explicit lineage or override reason. At startup, state the delivery contract:
full means the verified main native Sheet, the separately verified Driver Sheet
when Business Drivers V2 exists, and the existing private Sites route. Treat
the configured `valuationPolicySetVersion` as the new-run selector; never infer
or silently downgrade it in a new task window. If a
gate stops any promised artifact, notify the user immediately.

1. Resume the discovered `ResearchRunV1`, or create one when none is active. Record the exact prompt, ticker, model, reasoning effort, research date, and market-data date.
2. Refresh primary filings, the exact listed-security identity, quote, catalysts, expectations, peers, and OHLCV history. Freeze source and market-data inputs, then run `scripts/technical_entry.py` on the same listed instrument; do not hand-author technical levels or posture. Build a six-column Financial History with exactly one `LTM` column and source every populated metric. Never invent or back-solve FCF.
3. Build and validate the Context packet and memo. Accept only source-backed causal claims and `proposed` or `supporting_only` bridge candidates. Apply these semantic completeness checks without keyword scoring or predetermined conclusions:
   - For AMD, preserve the full survival-to-platform causal arc, including resource allocation, balance-sheet pressure, and execution risk before the turnaround. Trace announced gigawatts through deployment, customer acceptance, recognized revenue, and profitable economics; distinguish total Data Center results from Instinct-specific economics; and link contingent warrant dilution only to scenarios receiving the associated deployment economics, exactly once.
   - For PENG, use `limited_history` while the public record remains sparse. Preserve every material predecessor, acquisition, divestiture, rebrand, domestication, and reporting-entity boundary supported by the record. Explain the commitment-to-cash chain across supplier funding, inventory, payables, customer acceptance, recognized revenue, receivables, and collection, labeling undisclosed terms rather than filling gaps.
   - For NVO, preserve the science–regulation–manufacturing–access–persistence machine and the reset. Identify the analyzed listed vehicle as the NVO ADR when that is the security priced and traded; do not substitute the Danish ordinary share in decision prose or technical evidence.
4. Independently review every bridge. Apply exactly one memo-only bridge for thesis, risk, and measurable invalidation; catalyst is the only optional applied memo key. Normalize `way_to_be_wrong` to `invalidation`. Consolidate related evidence instead of duplicating applied keys.
5. Mark every numeric/model Context bridge `supporting_only` or `rejected`; automated full mode has no applied numeric bridge or model change. Keep current price, targets/2x, technical posture, support/resistance, buy range, and OHLCV out of Context claims and bridges.
   - When the company warrants an explicit operating model, build `business-drivers-v2` before valuation. Record `archetype.primary`, `archetype.secondary[]`, and `archetype.rationale`, then create exactly one `modules[]` disposition for each lens: `demand`, `capacity`, `product`, `deployment_margin`, and `unit_economics`. Each module is `modeled`, `not_applicable`, or `insufficient_disclosure` and carries its rationale, driver IDs, KPI IDs, and source IDs. For SaaS and product-led companies, cover self-serve demand, sales-rep productivity, product KPIs, and deployment migration when material. Do not force SaaS metrics onto another archetype.
   - Assign every driver, KPI, forecast series, and integrated takeaway one controlled evidence class: `reported`, `derived`, `assumption`, `backsolve`, `allocation`, `proxy`, or `scenario`. Treat CAC, LTV, and payback as sensitivities unless their KPI `definition` and `benchmarkComparability` establish comparable cohort and cost inputs; start the comparability text with `comparable:`, `directional_only:`, or `not_comparable:`. Use `aggregationRole: allocation` with `relationship: non_additive_allocation` for product/channel splits. Use `aggregationRole: transfer` with strict `relationship: transfer`, distinct `transferMetricId`, `sourceMetricId`, and `destinationMetricId`, plus `netZero: true`, for migration or channel movement. Neither route adds to parent revenue a second time. Model deployment cost-to-serve and margin effects separately.
   - Link every driver to resolving Context claim IDs and applied Investment Memo bridge IDs, and link every modeled module to its declared drivers and flat `kpis[]`. Require bear/base/bull scenarios over the same output coordinates, with base equal to the published forecast. Cover every driver with a sensitivity, monitoring threshold, and integrated takeaway; cover every applied memo bridge in an integrated takeaway. Resolve every `investmentHandoff.headlineMetrics[]` value to its KPI or forecast-series period and require all `checks[]` to be `OK`.
   - Record one leakage-controlled `holdout`. Its `disposition` is `archived_ex_ante`, `reconstructed_point_in_time`, `prospective_pending`, or `not_applicable`. Freeze forecast sources before actuals. Every forecast vintage carries cutoff/freeze evidence and the frozen artifact hash; archived and prospective vintages freeze no later than the cutoff, while reconstructed vintages freeze after it and remain diagnostic. Pending and not-applicable holdouts contain no actual rows or metrics. Completed tests keep forecast and actual sources separate and recalculate component WAPE and `offsettingErrorGap`. One reconstruction cannot validate undisclosed funnel, capacity, product-allocation, or margin assumptions.
   - Set `decisionIntegration.status` to `reconciled_input` only when exactly two `inputBindings[]` freeze distinct forecast series marked with matching `decisionRole: top_line` and `decisionRole: profitability`. The top-line series is `primary`; both bindings use `driverPeriod`, matching units and full-precision values, and JSON Pointer paths below `/valuationModel/`. Otherwise use `supplemental_not_incorporated` with empty bindings, populate `informs[]`, and state valuation, recommendation, and technical setup in `doesNotChange[]`. Carry the traceable outputs into `investmentHandoff`.
   - Build `gtmMarket` as a role-separated map of users, champions, administrators, economic buyers, approval gatekeepers, customer cohorts, land/expand motions, market structure, alternatives, and evidence-weighted sentiment. Do not infer revenue mix from transaction volume, customer quality from total logos, or incidence from voluntary reviews. Link every integrated GTM takeaway to Context claims, Business Drivers, memo bridges, sources, and an observable monitor.
   - Build `leadershipExecution` around the operating challenges that matter to the thesis. Separate résumé fit from attributable results, assign one controlled read to every challenge, include counterevidence and confidence, and link each challenge to one monitor. Label every executive date as `effective`, `announcement`, or `public_verification`; never render the latter two as an inferred start date. Cover decision rights, succession depth, incentives, founder control, and operating-bench cohesion without personality scoring.
   - Build pointer-only `executiveSummary`. It contains the seven allowed `/decision/...` paths and selected Context, Business Driver, GTM, leadership, and monitoring IDs—never copied prices, recommendation labels, setup prose, or a second thesis. Render the one-page summary by resolving those canonical references.
   - Select valuation with `select_valuation_policy_set` from `scripts/valuation_policy_dispatch.py` in exact order: `ordinary_source_forward`, `ordinary_reported_trend`, `issuer_adjusted_reported_trend`, then `preprofit_capital_intensive_peer_forward_gp`. Supply all four exact, source-bound candidate wrappers; the selector stops execution at the first qualifying policy. A selected input must be structurally complete. When required evidence is genuinely absent, preserve that absence inside the attempted input—never insert placeholder values—so the deterministic builder emits a hash-bound ineligibility proof. New runs use policy-set V3 and persist `valuation-policy-selection-v3`; preserved policy-set V2 runs retain `valuation-policy-selection-v2`. Use scenario-policy V3 only when complete same-definition issuer reconciliations reconstruct both LTM anchors. Use scenario-policy V5 only when all predecessor attempts are ineligible and the frozen evidence passes both pre-profit contracts, including the symmetric controlled-capital-claim ledger; keep the subject current price outside its target block. Preserve scenario-policy V4 as the exact policy-set-V2 compatibility lane.
   - When every qualified valuation policy is deterministically ineligible, follow `research-only-publication-contract-v1.md`: generate the policy-set-matched eligibility artifact only with `build_valuation_eligibility_from_selection` from the validated four-attempt proof, hash-bind both selection and eligibility artifacts in ResearchRun, assign `publication.mode: research_only`, withhold all valuation and recommendation outputs, and continue to both Sheets and private Sites. Never hand-author attempt rows. This is not `blocked_external` and does not authorize an ad hoc valuation method.
   - Build and verify the separate Driver Sheet immediately after Business Drivers V2 validates. Keep it `supplemental_not_incorporated` with empty decision bindings when valuation is unavailable.
6. Validate the selection proof with `validate_valuation_policy_selection`, then reconstruct only its selected 18-month policy with `build_valuation_policy` and `validate_valuation_policy`. If one qualified path succeeds, set `publication.mode: valued`, require the coordinator-owned `contingentDilutionEffects` array even when empty, and apply each supported effect exactly once only to its named scenarios after the applicable pre-dilution/pre-contingent target is calculated. Never create an effect, infer tranche vesting, reuse a linked economic-effect ID, or add a second dilution adjustment. For V4/V5, require source-bound issuer ultimate-parent identity, the frozen peer selection/observation chronology, and complete point-in-time `shareCountBasis`; V5 additionally requires symmetric `controlled-capital-claims-v1` ledgers for the subject and every peer and uses the deterministic common-equity solver. Reject the entire attempt if bear, base, or bull has nonpositive post-funding common value—never zero-floor a case. Bind the exact `valuationModel.policy` identity, prove current-price mutation leaves every target and target hash unchanged, keep Business Drivers supplemental with empty valuation bindings, and use the 25% expected-return hurdle; scenario-policy V2/V3 retain 15% and must not publish a `valuationPolicy` object on Sheet/Sites/snapshot surfaces. Derive the controlled recommendation, 2x verdict, OHLCV-free valuation entry ceiling, and valuation/technical actionable intersection with `scripts/decision_policy.py`. Keep `technicalBuyRange`, `valuationEntryCeiling`, and `actionableBuyRange` separate; the actionable range is the technical interval capped by valuation, or `null` when there is no overlap. Write the independent V1.3 decision prose: a recommendation-aware `vehicle`, one 12–18 month causal `primaryDownside` to owners, and an observable review-window `falsifier` that states how the recommendation changes. Keep all three nontechnical and do not mechanically copy a Context bridge. Bind `decision.instrumentId` and `technicalSetup.instrumentId` to `listedInstrument.instrumentId`; ADR vehicle prose must name both the ticker and ADR. Add `priorSetupBacktest`: complete its empirical identity, prices, benchmark, reconstruction, scorecard, and exact return math when required, or give an explicit sourced non-applicability reason. When Business Drivers V2 exists, finalize its decision bindings only when an eligible scenario-policy V2/V3 valuation succeeds; V4, V5, and research-only preserve the separately verified supplemental model. Bind `driverSheetReadback` to the run, ticker, model hash, native spreadsheet ID/URL, capture time, and source-workbook hash when present. Reconcile Context, Business Drivers, GTM, Leadership, and Investment Memo findings in both directions without crossing their ownership boundaries. Apply the `no-ai-slop` pass, revalidate Context if its prose changed, then normalize and validate ordinary valued releases as packet `packetVersion: 1.5`, preserved policy-set-V1 research-only releases as `packetVersion: 1.6`, V4 valued and policy-set-V2 research-only releases as `packetVersion: 1.7`, or every new policy-set-V3 release as `packetVersion: 1.8` with `scripts/canonical_packet.py`; older preserved releases remain valid at `1.3+`. Freeze deterministic bytes and hash; do not restate values manually.
7. Build the 14-tab workbook and indexed previews from the frozen packet with `scripts/create_stock_research_workbook.mjs`, then audit the XLSX package directly with `scripts/audit_stock_research_workbook.py`. Reject a zero-formula workbook, stale cache, formula error, altered check semantics, percent-formatted price/target, or workbook/canonical hash mismatch. Render the writeback and optional offline HTML from the same packet, then transition to `local_built`; a final Sites snapshot is not required at this stage.
8. Create or update the main native Google Sheet and capture its new immutable spreadsheet ID and URL. Read back and verify the fixed tab order, the profile-specific six checks (`CHK-001` through `CHK-006` for valued releases or `RO-001` through `RO-006` for research-only releases), every required formula cell, and the profile-specific finance and decision sentinels. For V5, require exact canonical, workbook-audit, and native-Sheet equality for both `valuationCapitalClaimCounts` and the full address-keyed `valuationCapitalClaimCells` map; equal row counts do not excuse any claim-ledger, solver, or settlement cell drift. Separately verify the workbook-bound 14-preview evidence. When V2 exists, also recheck the separate Driver Sheet readback and exact `googleSheetUrl`/model-hash binding. Transition to `sheet_verified` only after every required Sheet verifies.
9. After all required Sheet verification, render the final Sites snapshot with the new run's exact main Sheet and conditional Driver Sheet IDs, URLs, hashes, and verification timestamps. Require snapshot generation on or after both verification times. Validate Executive Summary, Context, Investment Memo, GTM & Market, Leadership & Execution, optional Business Drivers and Driver Sheet link, root registry, privacy, desktop, and mobile behavior, then transition to `site_validated`.
10. Deploy to the existing private Sites project. Verify owner-only access, live routes, and deployed-snapshot hash.
11. Run the deterministic validator with `--require-complete`. Only then transition the manifest to `complete` and write the canonical forecast or dated review artifact beside the ticker's research packet.

Use stable source, claim, bridge, scenario, and decision IDs throughout. Compare numbers at full precision; round only in presentation components.

## Enforce the release state machine

Advance in order only:

`research → context_validated → bridges_reviewed → local_built → sheet_verified → site_validated → deployed → complete`

Use `blocked_external` from any active stage for an external permission, authentication, connector, quota, or deployment failure. Resume only to the recorded prior stage. Never substitute an uploaded Excel file, public site, or local-only report for the blocked requirement.

Create and operate the manifest with:

```bash
python3 scripts/research_run.py create --output RUN.json --ticker AMD --company "Advanced Micro Devices" --prompt "Research AMD" --model gpt-5.5 --reasoning-effort xhigh --analysis-date 2026-07-10 --research-as-of 2026-07-10 --market-data-as-of 2026-07-10
python3 scripts/research_run.py update RUN.json --patch PATCH.json
python3 scripts/research_run.py transition RUN.json --to context_validated
python3 scripts/research_run.py transition RUN.json --to blocked_external --reason "Google authorization required"
python3 scripts/research_run.py validate RUN.json --require-complete
```

Treat a nonzero exit as a hard stop. Do not edit `status` directly through a patch.

Use the discovery command before `create` in every new task window:

```bash
python3 scripts/research_run.py discover --ticker AMD --root outputs/stock-research
```

After a run reaches `deployed` or `complete`, treat every editorial or analytical change as a new immutable ResearchRun with explicit parent lineage. Preserve the original run and artifacts. A `releaseKind: editorial_revision` run must prove zero numeric-leaf differences, then regenerate and verify a new packet, workbook, native Sheet, Sites snapshot, deployment record, and hashes.

## Preserve ownership and isolation

- Let Context explain causal history, the business machine, capability formation, failure, and proposed underwriting implications.
- Let Business Drivers V2 translate those claims into archetype-appropriate modules, drivers, KPIs, forecast series, cases, sensitivities, holdout evidence, monitoring thresholds, and an Investment Memo handoff. It may inform valuation only through a frozen `reconciled_input` handoff with exact `top_line` and `profitability` bindings; otherwise keep it visibly supplemental.
- Let GTM & Market identify who uses, buys, approves, and expands the product; how each motion works; and what independent market or sentiment evidence reveals. It may sharpen thesis, risk, and monitoring, but it does not create an unsourced valuation input.
- Let Leadership & Execution assess whether the present team has demonstrated the capabilities the Context, drivers, and GTM plan require. Attribute proof, preserve counterevidence, and distinguish team cohesion from individual credentials.
- Let Executive Summary resolve canonical decision fields and selected cross-view IDs. It never owns a recommendation, price, target, or independent prose thesis.
- Let public-equity research validate bridges, freeze one source-backed scenario-input ledger before production, value the security, determine the 2x verdict, and form the recommendation. During qualification, the coordinator owns and hash-binds that ledger so producers cannot reinterpret it.
- Let OHLCV evidence alone set support, resistance, trend, momentum, volatility, waves, stops, and technical posture.
- Let scenario math alone set the valuation entry ceiling. Intersect that
  ceiling with the untouched OHLCV technical range only in the decision layer;
  never feed valuation or Context back into `technicalSetup`.
- Require identical pre-context and post-context technical hashes.
- Reject applied numeric/model Context bridges, unsupported model changes, duplicate applied semantic keys, unresolved sources, post-as-of evidence, and stale actionable prices.
- Keep predecessor and entity boundaries explicit. Use `limited_history` when evidence cannot support a full origin narrative.
- Treat the listed instrument, Financial History source map, and prior-setup arithmetic as deterministic identity/evidence gates. Treat the adequacy of the causal arc, commercial conversion mechanics, and archetype explanation as semantic review; do not replace judgment with ticker-specific keyword tests.

## Completion standard

Do not say the run is complete until the manifest validator passes with `--require-complete`. A full completed run must include:

- validated Context packet and Context memo;
- canonical research packet and audited workbook;
- hash-bound version-matched selection proof for every new policy-set-V2/V3
  run, plus selector-derived version-matched eligibility for research-only;
- native Google Sheet with the required 14 tabs and verified sentinel ranges;
- a separate verified native Driver Sheet with the editable formula model when Business Drivers V2 exists;
- private Sites route with Executive Summary, Context, GTM & Market, Leadership & Execution, and Investment Memo modes, plus Business Drivers when a validated operating model exists;
- a passing narrative-quality review for every published view, performed before the packet hash is frozen;
- matching canonical, manifest, Sheet, and Sites policy identity and decision facts;
- packet `packetVersion: 1.5` for preserved ordinary valued releases, `1.6` for preserved policy-set-V1 research-only releases, `1.7` for V4 valued and policy-set-V2 research-only releases, or `1.8` for every new policy-set-V3 release, with the connected investor-view trio, a source-backed `listedInstrument`, six-column Financial History, and `priorSetupBacktest` disposition; preserved historical packets remain valid at `1.3+`;
- nonblank V1.3 decision prose (`vehicle`, `primaryDownside`, and `falsifier`) that passes the independence, instrument-identity, and semantic checks;
- separately verified valuation entry ceiling, OHLCV technical range, and
  actionable overlap/cap, including an explicit `no_overlap` result when
  applicable;
- all eight release gates marked and independently validated as passed;
- canonical forecast or dated review artifact unless the user explicitly opts out.

For `publication.mode: research_only`, replace the valued-only decision,
scenario, and entry requirements with the anti-fabrication and withholding
requirements in `research-only-publication-contract-v1.md`. Every delivery
artifact and release gate remains required.

If external work remains, report the blocking system, the last completed stage, and the exact resume action. Do not describe a local artifact as published.

## Final response

For a completed valued release, lead with the investment decision, 2x verdict,
and whether the technical setup supports entry. For a completed research-only
release, lead with “research published; investment decision withheld,” then
link the private report, main native Sheet, and Driver Sheet. State the as-of
date, unlock condition, and that technical levels are monitoring-only. If an
incomplete full run stops, the first line must say whether the Site, main Sheet,
and Driver Sheet were created. Link only artifacts that actually exist and give
the exact resume action.
