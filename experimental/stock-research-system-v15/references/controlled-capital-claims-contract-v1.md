# Controlled capital claims contract v1

## Purpose and version boundary

This contract extends the pre-profit capital-intensive lane to issuers and
peers with source-backed convertible debt or preferred equity. It is additive:
V2, V3, and V4 artifacts retain their exact builders, hashes, and release
semantics.

New controlled-claim runs use:

- policy set `valuation-policy-set-v3`;
- selection input/output `valuation-policy-selection-input-v3` and
  `valuation-policy-selection-v3`;
- policy ID `preprofit_capital_intensive_peer_forward_gp`;
- scenario input/output `scenario-policy-input-v5` and `scenario-policy-v5`;
- target block `preprofit-capital-intensive-target-block-v2`;
- peer set `predeclared-peer-set-v2`;
- claim ledger `controlled-capital-claims-v1`;
- method
  `qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2`;
- canonical packet `packetVersion: 1.8`;
- finance profile `preprofit_capital_intensive_v2`.

Policy-set V3 keeps the same ordered branches as V2 and replaces only the last
branch's V4 input with V5. The selector must attempt
`ordinary_source_forward`, `ordinary_reported_trend`,
`issuer_adjusted_reported_trend`, then
`preprofit_capital_intensive_peer_forward_gp`, stopping at the first success.
Every new V3 run persists the V3 selection proof. A fully ineligible selection
may create `valuation-eligibility-v3` only through the packaged projection
builder.

## Capital-claim ledger

Both the subject and every peer carry one exact `capitalClaimBasis` object:

```json
{
  "schemaVersion": "controlled-capital-claims-v1",
  "claimDate": "YYYY-MM-DD",
  "currency": "USD",
  "coverage": {
    "status": "complete",
    "basis": "issuer_disclosed_convertible_and_preferred_claim_universe",
    "sourceIds": ["..."],
    "primarySourceIds": ["..."]
  },
  "claims": []
}
```

`currency` is USD for the subject and equals the peer observation currency for
a peer. `claimDate` may differ from the point-in-time share-count date but must
be no more than 150 days stale. Coverage evidence must be primary, published on
or after `claimDate`, and available by the analysis as-of date. Offering or
instrument terms may predate `claimDate`, but every claim source must resolve
and be available by the as-of date.

Every claim row uses exactly these fields:

```json
{
  "claimId": "NOTE-2031",
  "claimType": "convertible_debt",
  "includedInAnchor": "totalDebt",
  "anchorValue": 1000.0,
  "seniorClaimValue": 1000.0,
  "maximumConversionShares": 8.0,
  "payoffModel": "holder_max_senior_or_conversion",
  "conversionShareBasis": "maximum_contractual_listed_security_equivalent_shares",
  "offsetDisposition": "none",
  "horizonCashDistributions": 0.0,
  "distributionTreatment": "none",
  "sourceIds": ["..."],
  "primarySourceIds": ["..."]
}
```

Controlled claim types and invariants are:

| `claimType` | `includedInAnchor` | `payoffModel` | Share fields |
|---|---|---|---|
| `convertible_debt` | `totalDebt` | `holder_max_senior_or_conversion` | maximum shares positive; controlled basis required |
| `convertible_preferred` | `preferredEquity` | `holder_max_senior_or_conversion` | maximum shares positive; controlled basis required |
| `nonconvertible_preferred` | `preferredEquity` | `fixed_senior_claim` | maximum shares zero; conversion basis and offset are `not_applicable` |

`anchorValue` reconciles to the reported balance-sheet anchor;
`seniorClaimValue` is the contractual cash/senior payoff used in the equity
bridge. Both must be positive. Convertible offsets are either `none` or
`excluded_conservative`; V15 gives no target credit for a capped call, hedge,
or other offset. A fixed claim must use `not_applicable`.

`horizonCashDistributions` is nonnegative. It is zero exactly when
`distributionTreatment` is `none`. A nonzero value is either
`included_in_forward_operating_cash_flow`, in which case it is not deducted a
second time, or `additional_funding_outflow`, in which case it is deducted once
from the subject's funding pool. Unsupported, undisclosed, or mixed treatment
makes the policy ineligible.

The sum of `anchorValue` for `convertible_debt` must equal the reported
`convertibleDebt` anchor. The sum for both preferred claim types must equal the
reported `preferredEquity` anchor. `convertibleDebt` cannot exceed
`totalDebt`; straight debt is `totalDebt - convertibleDebt`. A nonzero anchor
without complete claim rows, an unmatched claim row, or a negative residual is
ineligible. Claim IDs are unique and disjoint from ordinary-dilution and
contingent-effect IDs.

## Symmetric peer enterprise value

`predeclared-peer-set-v2` retains the V1 chronology, ultimate-parent exclusion,
pure-play, staleness, horizon, capex-intensity, and 5–12 member gates. Every V2
peer additionally supplies complete `point-in-time-share-count-v1` and
`controlled-capital-claims-v1` ledgers plus a reported `convertibleDebt`
anchor.

For a peer at its frozen current price:

```text
base diluted shares = point-in-time basic shares + ordinary dilutive claims
straight debt = total debt - convertible debt
fixed preferred claims = sum senior claim value for nonconvertible preferred
convertible claim value = max(senior claim value,
                              maximum conversion shares × peer current price)
peer enterprise value = current price × base diluted shares
                      + straight debt + leases + NCI
                      + fixed preferred claims
                      + sum convertible claim value
                      - cash
forward GP yield = forward gross profit / peer enterprise value
```

Do not also add the preferred or convertible anchor after adding its claim
rows. Do not use GAAP diluted weighted-average shares for a loss-making peer.
All selected peers must pass the same claim coverage and reconciliation rules
as the subject.

## Subject common-equity solver

The target enterprise value remains scenario gross profit divided by the
frozen peer-yield quantile. Current subject price is absent from every target
input and target calculation.

For each scenario, first calculate:

```text
base diluted shares = point-in-time basic shares + ordinary dilutive claims
straight debt = total debt - convertible debt
fixed preferred claims = nonconvertible preferred senior claims
additional distributions = claims marked additional_funding_outflow
common-value pool before convertible claims =
    scenario enterprise value + cash
    + selected operating cash flow - selected cash capex
    - straight debt - leases - NCI
    - fixed preferred claims - additional distributions
```

Then solve the unique nonnegative common-share price `p` from:

```text
common-value pool before convertible claims =
    base diluted shares × p
    + Σ max(convertible senior claim value,
            convertible maximum shares × p)
```

Implement the solution deterministically by sorting the conversion thresholds
`seniorClaimValue / maximumConversionShares`, evaluating the piecewise-linear
regions, and accepting the unique region whose calculated price is consistent
with every threshold. Equal-threshold claims move as one group. Numerical
tolerance may compare values but cannot change the serialized full-precision
result. No current-price, discretionary conversion probability, Black-Scholes
value, treasury-stock method, or hand-selected settlement state is permitted.

For every convertible claim, emit the scenario settlement as `senior_claim` or
`as_converted`, its threshold, senior value, maximum shares, and economic claim
value. If the equation has no unique consistent positive solution, the entire
policy is ineligible.

The solved `p` is `preContingentTargetPrice`. Apply coordinator-owned
contingent dilution after that solve, exactly once and only to scenarios that
receive the linked economics:

```text
post-conversion shares = base diluted shares + converted claim shares
final diluted shares = post-conversion shares + applicable contingent shares
contingent dilution factor = post-conversion shares / final diluted shares
target price = pre-contingent target × contingent dilution factor
```

Each V5 scenario exposes `baseDilutedShares`,
`incrementalConvertibleShares`, `postConversionShares`,
`convertibleDilutionFactor`, `capitalClaimSettlements`,
`preContingentTargetPrice`, `incrementalContingentShares`, final
`dilutedShares`, `contingentDilutionFactor`, overall `dilutionFactor`, and
`targetPrice`. Every bear, base, and bull target and its underlying common-value
pool must be positive. There is no zero floor or partial scenario release.

## Price isolation, release binding, and compatibility

Mutating only the subject current price must leave the normalized target
inputs, peer distribution, capital-claim ledgers, target block, all target
hashes, all settlement rows, and all three target prices unchanged. Only
returns, 2x, recommendation, and entry diagnostics may change.

The canonical packet, ResearchRun, workbook/Sheet, and Sites snapshot bind the
exact selected identity and all four hashes. V5 uses a distinct workbook
valuation profile `peer_forward_gp_net_funding_capital_claims_v2` and Sites
status `preprofit_capital_intensive_v2_qualified`. V2/V3 remain free of policy
metadata, V4 retains its V1 profile and identity, and frozen V1/V2 selection,
eligibility, packet, workbook, and Sites artifacts remain byte-valid.

Qualification requires one source-backed real V5 selected canary and one
opaque real V5-ineligible canary, plus byte/hash compatibility for TEAM, META,
and the completed NBIS research-only release. Synthetic fixtures prove only
mechanics and cannot satisfy the positive real-canary gate.
