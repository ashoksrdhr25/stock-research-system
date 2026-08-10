# Deterministic decision contract v1

## Purpose

Qualification and production runs must express the same economic conclusion with the same controlled label. Narrative wording belongs in the memo; it cannot create a second recommendation, 2x verdict, technical posture, valuation ceiling, or actionable buy range.

This valued-decision contract does not manufacture a label when valuation is
ineligible. Under `publication.mode: research_only`, use the distinct
`decision.investmentDecisionStatus: not_issued` shape in
`research-only-publication-contract-v1.md`. Recommendation, 2x, valuation
ceiling, actionable range, and their prose are absent; the technical posture
and range remain independent monitoring facts only.

## Recommendation class

Allowed values are `buy`, `watch`, and `avoid`. Derive the class from full-precision canonical values after all scenario calculations. For a full canonical run, use the scenario policy's reconstructed `valuationDataQuality`, not a producer-authored narrative limitation:

- `buy` only when `valuationDataQuality` is `complete`, expected return meets
  the selected policy's hurdle, the BASE target is at least the current price,
  and probability of loss is at most 0.35. V2/V3 use 0.15. The exact
  `scenario-policy-v4` or `scenario-policy-v5` pre-profit capital-intensive method uses 0.25; a partial
  or aliased policy identity cannot opt into that threshold.
- `watch` when expected return is greater than zero and the BASE target is at least the current price, but one or more `buy` conditions are unmet.
- `avoid` otherwise.

The investment memo may explain entry timing separately. A waiting technical posture does not change a mathematically derived `buy` into a new recommendation label.

## Required decision prose (packet version 1.3+)

Every full decision requires three nonblank public-equity synthesis fields:

- `vehicle`: the investable expression of the controlled recommendation. A
  `buy` expresses affirmative ownership; a `watch` expresses watchlist/no-new-
  position treatment; an `avoid` expresses no ownership or exit. It cannot
  contradict the recommendation label.
- `primaryDownside`: exactly one causal sentence covering the 12–18 month owner
  downside. State the business or financial cause, its transmission through
  revenue, margin, cash flow, valuation, or another owner-economic channel, and
  the owner consequence. Do not provide a list of unrelated risks.
- `falsifier`: an observable company or financial signal within an explicit
  review window, plus the recommendation change that follows if it occurs. A
  `buy` falsifier must downgrade or exit, a `watch` falsifier must upgrade to
  buy or downgrade to avoid, and an `avoid` falsifier must upgrade to watch or
  buy.

All three fields are independent security-level judgment. They must not use
support, resistance, trend, moving averages, RSI, volume, ATR, volatility,
waves, chart patterns, entry ranges, or other technical logic. They must not be
mechanically copied from Context: exact equality after case, punctuation, and
whitespace normalization to any reviewed Context-bridge prose is a validation
failure. Context can determine what requires testing, but the decision must
restate the investment implication independently and recommendation-aware.

## 2x verdict

Allowed values are `credible`, `bull_case_only`, and `not_credible`. Normalize scenario IDs case-insensitively, require exactly one BASE and one BULL scenario, and derive:

- `credible` when the BASE target is at least two times current price.
- `bull_case_only` when the BASE target is below two times current price and the BULL target is at least two times current price.
- `not_credible` when the BULL target is below two times current price.

Always calculate `requiredPrice = 2 * currentPrice`. The memo may discuss the probability and proof required for the bull case, but it may not substitute another verdict string.

## Technical entry

Allowed postures are `entry_supported`, `wait_for_retest`, `wait_for_reclaim`, and `no_technical_entry`. Recompute the posture, support, resistance, indicators, and buy range from the frozen ticker OHLCV input with the bundled deterministic technical-entry script. Context, valuation, management commentary, position size, and narrative judgment are forbidden inputs.

The canonical technical object must record the method version and frozen-OHLCV input hash. Candidate validation reruns the same method and compares full-precision values. Store its range as `technicalSetup.buyRange` and expose the exact copy as `decision.technicalBuyRange`; never call that range the valuation or actionable range. The pre-context and post-context technical hashes must remain identical.

## Valuation entry discipline

Run `decision_hurdles_for_scenario_policy`, then
`derive_valuation_entry_policy` from `scripts/decision_policy.py` on the
same three full-precision scenario rows used for the recommendation. It uses no
OHLCV input. The controlled `valuation-entry-v1` ceiling is the lowest of:

- `expectedTarget / (1 + requiredExpectedReturn)`, the highest price that still
  provides 15% for scenario-policy V2/V3 or 25% for V4/V5;
- the BASE target, so BASE is not a loss at the entry price; and
- the highest scenario-target threshold at which strict loss probability
  (`targetPrice < entryPrice`) is no more than the existing 35% limit.

Record all three candidate ceilings, their binding constraints, expected return
and loss probability at the ceiling, and the deterministic valuation-input
hash at `valuationModel.entryPolicy`. This is an entry-price sensitivity of the
existing scenario math, not a new target, multiple, scenario, or Context model
bridge.

For V4/V5, changing subject current price may change the controlled recommendation,
2x verdict, and diagnostics, but cannot change scenario targets or the
valuation-policy target hashes. Recompute decisions from the unchanged targets;
do not back-solve a target to preserve a label. A V4/V5 decision exists only after
bear, base, and bull each produce positive post-funding equity value; a zero
floor or partial scenario distribution cannot reach this contract.

Then run `derive_actionable_entry_policy`. Store its
`valuation-technical-entry-v1` output at `decision.entryPolicy` and expose:

- `decision.valuationEntryCeiling`, copied from the valuation policy;
- `decision.technicalBuyRange`, copied byte-for-byte from the OHLCV result;
- `decision.actionableBuyRange`, the technical interval capped by the
  valuation ceiling, or `null` when no overlap exists; and
- `decision.buyRange`, a compatibility alias that must exactly equal
  `actionableBuyRange`.

`bindingConstraint` is `technical`, `valuation`,
`valuation_and_technical`, or `no_overlap`. Exact equality between the
actionable and technical ranges is allowed only when the policy explicitly
shows that valuation is nonbinding (or exactly coincident); a silently copied
technical range fails validation. If no overlap exists, do not manufacture a
single-price range—store `null` and state that there is no actionable entry.

## Enforcement

Do not merely test membership in the allowed vocabulary. Recompute all controlled outputs, the valuation ceiling, and the valuation/technical intersection; reject any producer-supplied value that differs. Validate the V1.3 decision prose before rendering. Renderers may translate a controlled value into reader-friendly prose only when the underlying controlled value and its required prose remain present in the canonical packet, Sheet readback, and Sites readback.
