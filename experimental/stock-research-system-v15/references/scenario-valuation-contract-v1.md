# Scenario valuation contract v1

## Purpose

Use the version-exact dispatcher so two producers with the same frozen evidence
cannot choose different policies, probability grids, scenario arithmetic,
revenue periods, share bases, valuation factors, peer yields, funding bridges,
or bull targets. The V2 ordinary construction in this file remains unchanged.
V3 is the narrow issuer-adjusted exception. V4 is the pre-profit capital-
intensive lane in `preprofit-capital-intensive-valuation-contract-v1.md`.
Scenario-policy V5 is the additive controlled-capital-claim lane in
`controlled-capital-claims-contract-v1.md`; it replaces only the last branch
for policy-set V3 and leaves V4 frozen for policy-set-V2 replay. Run
the selected builder through `scripts/valuation_policy_dispatch.py` before
canonical normalization. A reconstruction error is a release block.

Apply the installed policy IDs in this exact order:
`ordinary_source_forward`, `ordinary_reported_trend`,
`issuer_adjusted_reported_trend`, then
`preprofit_capital_intensive_peer_forward_gp`. Call
`select_valuation_policy_set`; it validates the complete four-candidate
envelope but executes only through the first qualifying branch. Persist its
version-matched valuation-policy-selection proof, including normalized inputs and the
hash-bound input/failure or selected-policy record for every executed attempt.
If every branch rejects the frozen evidence, do not invent a new multiple,
switch to EBITDA, or convert guidance into an unsupported forward observation.
Generate the policy-set-matched valuation-eligibility artifact only with
`build_valuation_eligibility_from_selection` from that fully ineligible proof,
then follow `research-only-publication-contract-v1.md`. That branch publishes
the research artifacts but contains no scenario values, target,
recommendation, 2x verdict, or valuation-derived entry range.

## Ordinary V2 valuation input ledger

The qualification coordinator, not the producer, creates `raw/SCENARIO_POLICY_INPUT.json`. Its exact normalized bytes and SHA-256 are bound by raw-bundle v2, producer-bundle v5, assembly-contract v4, candidate assembly v4, and validation-report v4. Every new policy-set-V2 qualification run uses `valuation-policy-selection-input-v2`: the complete four-candidate envelope contains the attempted `scenario-policy-input-v2`, V3, and V4 inputs in controlled order, and the dispatcher selects or rejects the ordinary V2 branch. A direct `scenario-policy-input-v2` file is accepted only when replaying a grandfathered policy-set-V1 compatibility artifact; it is not a producer input for a new V14 release. When selected, V2 reconstruction emits `scenario-policy-v2` with method `source-anchored-relative-equity-operating-income-18m-v3`. Producers must use the exact coordinator file and may not choose the forecast mode, anchors, values, dates, units, source IDs, contingent-dilution effects, or policy order. Missing, substituted, reordered, or tampered input blocks release.

Required reported anchors are current and prior LTM revenue and operating income plus latest reported diluted weighted-average shares. Every revenue and operating-income anchor carries `periodStartDate` and `periodEndDate`; revenue and operating income must cover the same period within each pair. Each period must span approximately 12 months, the current and prior periods must have comparable duration, and their starts and ends must be approximately one year apart without overlap. Reported financial anchors use the issuer's reporting currency and the canonical unit `reporting_currency_millions`; current price uses the listed security's trading currency. Use only the frozen market close and latest reported diluted share base. Net cash, debt-equivalent claims, producer-inferred warrant shares, and unsupported FX conversions are forbidden scenario-policy inputs.

## Coordinator-owned contingent dilution

`contingentDilutionEffects` is a required top-level array, including when empty. Each effect has exactly `effectId`, `linkedEconomicEffectId`, `scenarioIds`, `incrementalShares`, `milestoneDescription`, `sourceIds`, and `primarySourceIds`. The coordinator may include an effect only when frozen primary evidence supports a positive maximum incremental listed-security-equivalent share count and names the contingent milestone. Every source must resolve by the as-of date. Effect IDs and linked economic-effect IDs are unique, and the scenario list is a nonempty subset of `bear`, `base`, and `bull`.

The linked economic-effect ID prevents double counting: a contingent equity effect is applied exactly once and only in its named scenarios. Producers may not create an effect, infer partial or tranche vesting, change its scenarios or share count, or add a second dilution adjustment elsewhere. If the economics represented by an effect are not modeled in a named scenario, the coordinator must omit that scenario rather than inventing an allocation.

The current revenue and operating-income pair normally uses `latest_twelve_months_reported`. It may instead use `latest_twelve_months_company_adjusted` only when the issuer itself publishes the adjusted figures and the frozen primary sources support both values. Both current anchors must use the same basis and period. This basis preserves an issuer-reported adjustment such as a disclosed one-time provision reversal; it does not authorize the producer to normalize earnings, reverse a charge, or construct an adjusted LTM. The prior pair remains `prior_twelve_months_reported` without an adjusted alternative.

Each revenue and operating-income LTM anchor must record `periodStartDate` and
`periodEndDate`. Revenue and operating income must use identical dates within each
period; both periods must span 350–380 days, have durations within seven days of
each other, be non-overlapping, and be approximately one year apart. The latest
period must end on or before the as-of date. This prevents fiscal-year and rolling
LTM values from being mixed under the same basis label.

For a qualification bundle, `currentPrice.value` must equal the security OHLCV
series' final close exactly, and both `sourceIds` and `primarySourceIds` must contain
only that series' frozen market-data source ID. Raw-bundle validation reopens every
OHLCV row, checks finite numeric values and strictly ascending start/end coverage,
and rejects any unlisted file, directory, or symlink before producer preparation.

Choose the forward anchor by this order:

1. `source_forward` when the frozen bundle contains both an 18-month revenue estimate and an operating income-margin estimate on the same horizon and observation date. Accept only a consensus median or management range midpoint.
2. `reported_trend` otherwise. Supply true current and prior LTM primary-source anchors with the dated, comparable periods defined above and omit forward estimates. The script computes the reported trend only from those two periods. It clamps trailing revenue growth to -25%/+50% and retains 50% of that clamped rate; it clamps the trailing operating-margin change to ±5 points and retains 50% of that clamped change. The true current LTM remains the valuation base. This half-retention fallback is deliberately conservative and does not imply that the trailing change fully recurs.

Do not use PM judgment, announced capacity, gigawatts, TAM, unrecognized bookings, a hand-selected peer multiple, or a history-derived premium as a forward anchor. If neither mode can be built, block the run; do not hand-author targets.

## Fixed construction

- Horizon: 18 months.
- Probabilities: bear 25%, base 50%, bull 25%.
- Scenario operating income: scenario revenue × scenario operating margin.
- Operating-income index: scenario operating income ÷ reported LTM operating income.
- Bear: 90% of forward revenue, forward margin minus 2 points, relative valuation factor 0.85.
- Base: source-backed forward revenue and margin, relative valuation factor 1.00.
- Bull: 110% of forward revenue, forward margin plus 2 points, relative valuation factor 1.15.
- Pre-dilution target/current: operating-income index × relative valuation factor.
- Scenario diluted shares: reported diluted shares + the incremental shares of each applicable coordinator-owned contingent effect.
- Dilution factor: reported diluted shares ÷ scenario diluted shares.
- Target/current: pre-dilution target/current × dilution factor.

The exact relative-model identity is `target/current = operating-income-index × relative-valuation-factor × dilution-factor`. Because the target is calculated as a price ratio, listing currency and reporting currency cancel. The policy never subtracts DKK net cash from a USD ADR equity value or creates a pseudo EV/EBIT multiple without an FX anchor. The script blocks unsupported margins, extreme forward/reported revenue relationships, unresolved or post-as-of sources, mixed forward horizons, extra net-cash/debt fields, duplicate economic-effect links, unsupported contingent-effect sources, and any producer-authored probability, dilution effect, or target.

## Data-quality rule

A reconstructed policy emits `valuationDataQuality: complete`. Derive the recommendation from that field. Overall narrative `dataQuality` may still disclose a limitation, but it cannot downgrade a mathematically qualifying `buy` to `watch` or otherwise mask the valuation decision.

## Valuation-derived entry ceiling

After reconstructing the scenario policy, derive `valuationModel.entryPolicy`
with `scripts/decision_policy.py`. The `valuation-entry-v1` method uses only the
three scenario probabilities and targets. It takes the minimum of the price
that provides a 15% expected return, the BASE target, and the highest price
that keeps loss probability at or below 35%. Those are the same controlled buy
hurdles used at the current price, applied as an entry-price sensitivity.

The 15% return hurdle remains exact for scenario-policy V2 and V3. V4/V5 use 25% expected return,
BASE non-loss, and the same 35% maximum loss probability. Its current price is
comparison-only: changing it can change returns, recommendation diagnostics,
2x, and entry outputs, but never its target block, hashes, peer quantiles, or
bear/base/bull targets.

This ceiling is independent of the chart. Do not use ATR, support, resistance,
momentum, or the technical range to calculate it. It is also independent of
Context and does not authorize a model bridge. Preserve every candidate
ceiling, the binding constraint, the result at full precision, and the
valuation-input SHA-256. The downstream decision policy intersects this ceiling
with the separately computed OHLCV technical range; see
`deterministic-decision-contract-v1.md`.

## Execution

New policy-set-V2/V3 runs use `select_valuation_policy_set` and
`validate_valuation_policy_selection` for ordered selection/proof. Use
`build_valuation_policy` and `validate_valuation_policy` only to reconstruct an
already selected version. The dispatcher reads the exact input schema version,
invokes only its matching builder, and rejects unknown versions; do not infer a
version or call several builders and compare their targets.

The following direct CLI remains only for reconstructing preserved V2 fixtures
and releases:

```bash
python3 scripts/scenario_policy.py \
  --input raw/SCENARIO_POLICY_INPUT.json \
  --sources TICKER.sources.json \
  --output TICKER.scenario-policy.json
```

Embed the exact version-dispatched output at `valuationModel.scenarioPolicy`. Copy its
exact three scenario rows to `valuationModel.scenarios`; canonical normalization
reconstructs by schema version and rejects drift. V4/V5 also store the exact
policy-set identity and four hashes at `valuationModel.policy`, plus the
separate hash-bound selection proof artifact. Their three post-funding scenario
equity values must all be positive; no case may be floored at zero or omitted.
