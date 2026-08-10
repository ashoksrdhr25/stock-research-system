# Context Bridge Policy V1

## Purpose

Context explains causal history and changes what the Investment Memo must test. It does not set the current security decision, technical entry, or automated valuation inputs.

## Canonical applied memo set

Every full run must contain exactly one independently validated, source-backed applied memo bridge for each semantic key:

- `memo:thesis:memo_only`
- `memo:risk:memo_only`
- `memo:invalidation:memo_only`

One `memo:catalyst:memo_only` bridge is optional. No other applied key is allowed. This produces a minimum paired-run applied-key Jaccard of 0.75: three required keys divided by the four-key union when only one run includes the optional catalyst.

Use `invalidation` for a measurable claim whose review trigger or falsifier can be observed. Normalize the legacy label `way_to_be_wrong` to `invalidation` before deriving the stability key. Do not preserve both labels as separate classes.

Exactly one applied bridge may occupy a stability key. Consolidate related evidence into one claim and one applied bridge rather than manufacturing producer-local duplicate claims or bridge IDs.

## Model boundary

An automated full run cannot mark a numeric/model Context bridge `applied`. A numeric candidate must be `supporting_only` or `rejected`. `modelChanges` therefore remains empty. Historical context may motivate independent public-equity research, but source-backed scenario inputs must stand on their own under the scenario policy.

No exception or self-authorization field exists in V1. A future exception would require a separately versioned explicit-authorization contract and validator before any numeric bridge could be applied.

## Business Drivers handoff

Business Drivers V2 may use Context claims to identify the causal mechanisms to
model and applied memo bridges to identify the thesis, risk, invalidation, and
optional catalyst that the model must test. Every driver resolves to both sets
of IDs. Every driver must feed a sensitivity, monitoring, and
`integratedTakeaways`; every applied memo bridge must appear in an integrated
takeaway. The handoff's headline metrics must resolve exactly to a published KPI
or forecast-series period. The operating model may sharpen the Investment
Memo's explanation, risk, falsifier, and monitoring plan, but it does not
retroactively convert a numeric Context candidate into an applied bridge or
populate `modelChanges`.

If driver work exposes a factual or causal error in Context, revise and
revalidate the Context packet before canonical freeze. Do not insert forecast
outputs, valuation targets, or technical facts into Context merely to make the
views agree. Record whether the driver model is a frozen `reconciled_input` or
`supplemental_not_incorporated` under the Business Drivers V2 contract. A
supplemental handoff keeps `inputBindings[]` empty, states its use in
`informs[]`, and lists valuation, recommendation, and technical setup in
`doesNotChange[]`. A reconciled handoff binds exact `top_line` and
`profitability` forecast values from distinct series marked with matching
`decisionRole`, by `driverMetricId` and `driverPeriod`, to the matching canonical
valuation paths.

## Context data boundary

Context claims, proposed bridges, and reviewed bridges cannot contain:

- current price, price targets, or the 2x verdict;
- technical posture or its controlled labels;
- support, resistance, technical/actionable buy range, valuation entry ceiling,
  entry-policy payloads, or OHLCV data;
- fields carrying any of those values.

Those facts belong only to valuation, decision, and deterministic technical components. Narrative paraphrases do not bypass the boundary.

The packet-version-1.2 decision fields `vehicle`, `primaryDownside`, and
`falsifier` remain independently authored public-equity synthesis. Context may
identify the mechanism or question to test, but exact normalized copying from a
reviewed bridge into any of those fields is forbidden.

## Review sequence

1. Consolidate materially identical claims.
2. Review all proposed bridges independently and resolve every source ID.
3. Normalize `way_to_be_wrong` to `invalidation`.
4. Apply exactly the three required memo bridges and, only when evidence warrants it, one catalyst bridge.
5. Mark every numeric/model candidate `supporting_only` or `rejected`.
6. When Business Drivers applies, verify driver-to-claim and driver-to-applied-
   bridge traceability and review its effect on memo synthesis.
7. Run canonical normalization and validation before rendering.
