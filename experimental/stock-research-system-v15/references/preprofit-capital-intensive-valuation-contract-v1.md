# Pre-profit capital-intensive valuation contract v1

## Purpose

Use this lane only for a listed issuer whose reported operating income is
nonpositive, whose economics are capital intensive, and whose frozen evidence
supports a complete forward gross-profit and funding construction. It is a
qualified policy, not permission to value every loss-making growth company on
revenue, capacity, TAM, bookings, or a producer-selected multiple.

The controlled identity is:

- policy set: `valuation-policy-set-v2`;
- policy ID: `preprofit_capital_intensive_peer_forward_gp`;
- input/output: `scenario-policy-input-v4` / `scenario-policy-v4`;
- method: `qualified-peer-forward-gross-profit-yield-net-funding-18m-v1`;
- peer set: `predeclared-peer-set-v1`;
- horizon: 18 months.

Select through `select_valuation_policy_set`, then reconstruct through
`build_valuation_policy` and `validate_valuation_policy` in
`scripts/valuation_policy_dispatch.py`. Do not call a different policy builder
after observing which output is more favorable.

## Ordered policy selection

Apply the installed policy set in this order and stop at the first qualifying
result:

1. `ordinary_source_forward`;
2. `ordinary_reported_trend`;
3. `issuer_adjusted_reported_trend`, but only with the complete
   same-definition issuer reconciliation required by V3;
4. `preprofit_capital_intensive_peer_forward_gp`.

The selector stops immediately at the first qualifying policy. It emits
`valuation-policy-selection-v2`, embeds the normalized four-candidate input,
and hash-binds each attempted input plus either its controlled failure proof or
its selected scenario-policy hash. V4 receives the selector-derived frozen
ineligibility results for all three predecessor attempts; it must not run if an
earlier policy qualifies. Persist the proof artifact and its `selectionSha256`.
When none qualifies, project the same four attempts with
`eligibility_attempts_from_selection` into `valuation-eligibility-v2`; never
assemble that ledger independently and never include a target output.

## Qualification gates

V4 fails closed unless all of the following hold:

- reported LTM operating income is nonpositive;
- LTM cash capex divided by LTM revenue is at least 20%;
- the target issuer's source-bound `issuerIdentity` names its stable
  `ultimateParentId`, with nonempty `sourceIds` and `primarySourceIds`;
- LTM revenue, gross profit, operating income, operating cash flow, cash capex,
  cash, debt-like claims, and the point-in-time share-claim universe are
  source-backed and dated;
- the 18-month forward revenue, gross margin, cumulative operating cash flow,
  and cumulative cash capex anchors are complete and use their controlled units;
- the issuer target ledger is in USD and its forward horizon is 450–650 days;
- the peer set contains 5–12 frozen pure-play observations in the same
  archetype, with unique issuers and no omitted selected peer;
- every peer has exactly the economically used source-backed anchors: current
  price, basic shares, cash, debt, lease liabilities, preferred equity, NCI,
  LTM revenue, LTM cash capex, forward revenue, and forward gross margin;
- every peer has a unique ticker and `ultimateParentId`, and no peer is the
  target issuer, its ultimate parent, or another listing of that parent;
- the forward observations are no more than 120 days stale, reported anchors
  are no more than 150 days stale, peer horizons differ by no more than 45
  days, and peer-yield dispersion passes the controlled maximum;
- every source ID resolves by the as-of date and every required primary source
  is actually primary.

Announced capacity, total addressable market, contract value, bookings,
management aspirations, adjusted EBITDA without reconciliation, and a
hand-picked peer multiple do not satisfy a missing gate.

## Frozen peer set

Freeze the peer selection before collecting the market/forward observations
used to calculate its distribution and before observing the subject target. The peer-set
selection records its ID, archetype, controlled selection-rule version, freeze
date, exact ordered peer IDs, and sources. `selectionSha256` hashes that exact
selection object. Every selected ID must appear exactly once in observations;
do not trim an inconvenient peer after yields are calculated.

Every peer-selection source must be published on or before
`selection.frozenAt`. Require
`selection.frozenAt < observationsFrozenAt <= targetInputs.asOfDate`. Each
peer `currentPrice`, `forwardRevenue`, and `forwardGrossMargin` observation—and
every source supporting one—must be strictly after `selection.frozenAt` and no
later than `observationsFrozenAt`. Reported and balance-sheet anchors retain
their controlled staleness tests but are not pretended to be post-selection
market observations.

For each peer, calculate in its local currency:

```text
equity value = current price × basic shares outstanding
debt-like claims = debt + lease liabilities + preferred equity + NCI
enterprise value = equity value + debt-like claims − cash
forward gross profit = forward revenue × forward gross margin
forward gross-profit yield = forward gross profit ÷ enterprise value
```

Use all qualified observations. Calculate `q25`, `q50`, and `q75` with the
nearest-rank method. Do not Winsorize, trim, average selectively, substitute the
subject's current multiple, or apply a discretionary premium or discount.

## Price-independent target block

`targetInputs` contains the issuer identity and anchors, predecessor attempts,
the complete `shareCountBasis`, frozen peer set, and coordinator-owned
contingent dilution effects. It never contains the subject's current price.
`shareCountBasis` uses `point-in-time-share-count-v1`: source-backed basic
shares outstanding plus a complete issuer-disclosed universe of ordinary
dilutive claims. GAAP weighted-average Diluted Shares remains a historical
Financial History metric and is not the V4 valuation denominator. The target
block is constructed only from those inputs:

```text
selected operating cash flow = min(0, 1.5 × LTM OCF, forward cumulative OCF)
selected cash capex = max(1.5 × LTM cash capex, forward cumulative cash capex)
debt-like claims = debt + lease liabilities + preferred equity + NCI
net funding adjustment = cash − debt-like claims
                         + selected operating cash flow − selected cash capex

scenario gross profit = scenario revenue × scenario gross margin
scenario enterprise value = scenario gross profit ÷ peer gross-profit yield
scenario equity value = scenario enterprise value + net funding adjustment
base diluted shares = point-in-time basic shares + ordinary dilutive claims
scenario diluted shares = base diluted shares + applicable contingent shares
pre-contingent target = scenario equity value ÷ base diluted shares
contingent dilution factor = base diluted shares ÷ scenario diluted shares
target = pre-contingent target × contingent dilution factor
```

The funding bridge deliberately gives no target credit for positive projected
operating cash flow and uses the more conservative of annualized LTM and
forward cumulative cash burn/capex. There is no zero floor: if bear, base, or
bull produces nonpositive post-funding equity value, the entire V4 attempt is
ineligible and no scenario, target, recommendation, or entry output may be
released.

Apply the fixed cases:

| Case | Probability | Revenue | Gross margin | Peer yield |
|---|---:|---:|---:|---:|
| Bear | 25% | 90% of forward | forward less 2 points | q75 |
| Base | 50% | 100% of forward | forward | q50 |
| Bull | 25% | 110% of forward | forward plus 2 points | q25 |

Use the coordinator-owned contingent-dilution array even when empty. Apply an
effect once, after the pre-contingent target is calculated, and only to
scenarios that receive its linked economics. Never infer tranche vesting or
add another dilution adjustment. V4 scenario fields are exactly
`baseDilutedShares`, `incrementalContingentShares`, final `dilutedShares`,
`dilutionFactor`, `preContingentTargetPrice`, and `targetPrice` for this share
bridge; do not alias them to V2/V3's reported-share vocabulary.

## Current-price isolation

Store the frozen subject quote only at
`inputs.marketComparison.currentPrice`. It may calculate scenario returns, the
2x test, recommendation, valuation-entry ceiling, and diagnostic comparisons.
It may not change `targetInputs`, `targetInputSha256`, `targetBlock`,
`targetBlockSha256`, peer quantiles, or any scenario target.

Qualification must mutate only the subject current price and prove:

- identical `targetInputSha256`;
- identical `targetBlockSha256` and target block;
- identical bear/base/bull target prices;
- changed returns and current-price-dependent decision diagnostics.

Any target movement under that mutation is circular valuation and a hard
failure.

## Hash and release identity

Use canonical JSON with sorted keys, compact separators, UTF-8, and no NaN.
Bind these identities across the canonical packet, ResearchRun manifest,
workbook/Sheet readback, and Sites snapshot:

```json
{
  "policySetVersion": "valuation-policy-set-v2",
  "policyId": "preprofit_capital_intensive_peer_forward_gp",
  "schemaVersion": "scenario-policy-v4",
  "methodVersion": "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1",
  "inputSha256": "...",
  "targetInputSha256": "...",
  "targetBlockSha256": "...",
  "scenarioPolicySha256": "...",
  "status": "selected"
}
```

Store that exact object at `valuationModel.policy`. A V4 valued release uses
canonical packet `packetVersion: 1.7` or newer and finance-gate profile
`preprofit_capital_intensive_v1`. A partial label, method alias, missing hash,
or cross-surface mismatch blocks release.

Also store `valuation-policy-selection-v2` as the manifest's hash-bound
`artifacts.valuationPolicySelection`. Its `inputSha256`, every attempt
`inputSha256`, every ineligible `failureSha256`, any selected
`scenarioPolicySha256`, and final `selectionSha256` must reconstruct exactly.
The selector-input hash is the coordinator input binding; it does not replace
the selected V4 policy's own input, target-input, target-block, or policy hashes.

## Decision hurdle and Business Drivers boundary

V2 and V3 retain the existing 15% expected-return hurdle. V4 uses 25% expected
return, BASE non-loss, and at most 35% probability of loss for both the `buy`
classification and the OHLCV-free valuation-entry ceiling. `watch`, `avoid`,
the 2x verdict, and the technical intersection otherwise retain the
deterministic decision contract.

Business Drivers V2 remains `supplemental_not_incorporated` for this policy,
with empty valuation bindings. It may explain demand, capacity, deployment,
margin, funding, and monitoring, but it cannot overwrite the frozen peer,
forward-anchor, funding, target, or recommendation inputs.

## Execution

Use `select_valuation_policy_set`, `validate_valuation_policy_selection`, and
`eligibility_attempts_from_selection` for selection/proof, and use
`build_valuation_policy` plus `validate_valuation_policy` only for the
version-exact selected-policy reconstruction. Reconstruct the selection and
selected policy before canonical freeze and again during qualification.
Unknown input or output versions fail; the dispatcher never guesses a
compatible method.
