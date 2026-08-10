# Workbook audit contract v1

## Purpose

The workbook is an executable audit surface, not a picture of canonical values. A native Sheet readback cannot prove the local workbook was formula-driven, and a producer-authored readback cannot prove either artifact. Audit the `.xlsx` package directly before upload, then compare the native Sheet readback to the audited workbook and canonical packet.

## Required finance checks

The `Checks` tab must contain exactly these six calculation rows, in this order, with exact IDs and semantic keys:

| ID | Semantic key | Required calculation |
|---|---|---|
| `CHK-001` | `scenario_probability_sum` | Sum of scenario probabilities equals 1.0. |
| `CHK-002` | `scenario_returns` | Every scenario return equals `target / current_price - 1`. |
| `CHK-003` | `expected_value_and_return` | Expected target and expected return reconcile to the probability-weighted scenarios. |
| `CHK-004` | `downside_probability_and_conditional_loss` | Probability of loss and conditional expected loss reconcile to scenarios below current price. |
| `CHK-005` | `two_x_required_price_and_verdict` | Required price equals two times current price and the controlled verdict follows the deterministic decision contract. |
| `CHK-006` | `dilution` | Dilution equals `(diluted_shares - basic_shares) / basic_shares`. |

Each row must include status `OK`, workbook formula/cell evidence, actual value, expected value, and tolerance. Formula errors are audited independently and must be absent; they are not a seventh semantic row.

The six `CHK` rows remain exact and unchanged for valued releases. A
`publication.mode: research_only` workbook instead uses the versioned
`research_only-v1` audit contract, serialized as
`checkProfile: research_only`, and the six formula-driven `RO-001` through
`RO-006` anti-fabrication checks in
`research-only-publication-contract-v1.md`. That profile must prove valuation
and recommendation outputs are blank, not zero; it does not waive formula,
cache, format, fixed-tab, preview, or native-readback requirements.

A V4 valued workbook uses valuation profile
`peer_forward_gp_net_funding_v1`. It retains the same six `CHK` semantic IDs
and 14-tab order while exposing formula-driven peer yields/quantiles, the
funding bridge, gross profit, enterprise/equity value, dilution, targets,
returns, and the 25% expected-return entry hurdle. The audit and native Sheet
readback bind the exact `valuationPolicy` identity and four policy hashes. V4
uses point-in-time `shareCountBasis`, `baseDilutedShares`,
`preContingentTargetPrice`, final `dilutedShares`, and contingent
`dilutionFactor`; historical GAAP Diluted Shares is not its denominator.
Current price may feed returns, 2x, recommendation, and entry diagnostics; it
must not feed any peer yield, funding bridge, target, target-input hash, or
target-block hash.

A V5 valued workbook uses profile
`peer_forward_gp_net_funding_capital_claims_v2` and the same six `CHK` IDs.
Its audit and native Sheet bind the canonical-derived
`valuationCapitalClaimCounts` and the full flat
`valuationCapitalClaimCells` address/value map. The latter covers the visible
funding and identity cells, complete subject/peer share and capital-claim
ledgers, quantiles, threshold groups, solver candidates and summaries, and all
scenario settlement rows. Canonical, direct-workbook readback, and native-Sheet
values must be exactly equal; an edit that preserves every row count still
fails. V4 and research-only profiles omit both V5-only sentinel objects.

## Direct `.xlsx` inspection

Use the bundled standard-library audit script to inspect the ZIP/XML package and style table. Require:

- the exact 14-tab order;
- real formulas for scenario probabilities, every scenario return, expected target and return, probability of loss, conditional expected loss, 2x required price, and dilution;
- cached formula values that match the canonical packet at full precision within the documented numeric tolerance;
- exact six-row Checks semantics and `OK` results;
- price and target cells that do not use percentage number formats;
- no Excel formula-error token in formulas, cached values, shared strings, or readback values;
- a workbook SHA-256 and canonical-packet SHA-256 bound into the audit report.

A workbook with zero formulas fails even when all displayed numbers happen to match. A stale cached formula value fails even when the formula text is correct. A percent-formatted price or target fails presentation and Sheet release gates.

For the V4 profile, also reject a literal or stale peer quantile, target-block
hash drift, a target formula that references the subject current-price cell, a
net-funding formula that credits positive forward operating cash flow, or a
15% rather than 25% required-return sentinel. Reject any workbook that floors
post-funding equity at zero or continues when bear, base, or bull equity value
is nonpositive.

### Fixed calculation map

Qualification uses a fixed low-freedom map. On `Valuation Model`, `B6` is current price; BULL, BASE, and BEAR occupy rows 17, 18, and 20; column `B` holds probability, `F` formula-derived equity value, `G` formula-derived target, `H` formula-derived return, and `I` formula-derived probability contribution. Summary calculations are `B25` probability sum, `B26` expected return, `B27` probability of loss, `B28` base target, `B29` expected target, `B30` conditional expected loss, and `B33` 2x required price. Basic shares, diluted shares, and formula-derived dilution are `B13`, `B14`, and `C14`. `Decision!B26` is the controlled formula-derived 2x verdict.

`Checks!A4:G10` contains the exact seven-column header and the six rows above. The status and actual cells must themselves be formulas, not literal attestations. The bundled auditor defines the exact formula contract and rejects equivalent-looking layouts, ambiguous label discovery, hard-coded outputs, or producer-authored cell mappings.

For V4, `Valuation Model!F42:G50` is the fixed policy identity map. Labels in
`F42:F50` and values in `G42:G50` bind, in order,
`policySetVersion`, `policyId`, `schemaVersion`, `methodVersion`, `status`,
`inputSha256`, `targetInputSha256`, `targetBlockSha256`, and
`scenarioPolicySha256`. The audit serializes the exact label/value cell map at
`sentinelCells.valuationPolicyCells`; the native Sheet must match it. V2/V3
workbooks and Sheet/Sites readbacks must not populate a `valuationPolicy`
identity as a generic substitute.

## Native Sheet readback

After native conversion, read back the exact 14 tabs and sentinel ranges from `Summary`, `Context Bridge`, `Valuation Model`, `Decision`, `Sources & Audit`, and `Checks`. Require separate full-precision sentinels for the valuation entry ceiling, OHLCV technical buy range, actionable overlap/cap (nullable), and entry binding constraint. Require the six check IDs, semantic keys, statuses, and calculated values to match the direct workbook audit. Verify formula presence and formula-error absence from the native Sheet, not just displayed values.

Presentation evidence must record the source workbook SHA-256 and exactly 14 rendered-tab entries with file names and hashes. The assembler verifies every render file. A missing, modified, reused, or wrong-workbook preview blocks candidate freeze.

Reject a blank URL, non-native file, workbook/readback path or hash mismatch, omitted formula metadata, altered Checks semantics, or any full-precision sentinel disagreement.
