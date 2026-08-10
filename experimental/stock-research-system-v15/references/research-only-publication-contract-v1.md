# Research-Only Publication Contract V1

## Purpose

This contract lets a `full` stock-research run publish its evidence, operating
model, audited Sheets, and private Sites views when every qualified valuation
policy is deterministically ineligible. It does not weaken valuation or
recommendation rules. It replaces an ambiguous mid-run stop with an explicit,
auditable withholding state.

Use this branch only for internal methodological ineligibility. Authentication,
permission, connector, quota, and hosting failures still use
`blocked_external` and never qualify for research-only publication.

## Release disposition

New release-aware manifests declare:

```json
{"publication":{"mode":"valued"}}
```

or:

```json
{"publication":{"mode":"research_only"}}
```

Historical manifests without `publication` are treated as `valued`.
`publication.mode` may be assigned once at `bridges_reviewed`, after the
valuation-eligibility gate, and is immutable thereafter. It must be concrete
before `local_built`.

`complete` continues to mean the promised artifacts were verified and
deployed. For `research_only`, always describe that outcome as “research-only
release complete; no investment decision issued.” Never shorten it to “full
investment analysis complete.”

## Eligibility evidence

Freeze the eligibility artifact matching the manifest's policy set and bind its
SHA-256 in the run manifest. It records:

- ticker, as-of dates, and policy-set version;
- `status: ineligible` and
  `reasonCode: no_supported_valuation_policy`;
- one failed attempt for every policy available in the installed policy set,
  with method version, exact reason codes, source IDs, and no target output;
- the exact observable condition that would make a later valued run eligible.

For policy set V1, `valuation-eligibility-v1` retains ordinary reported trend,
ordinary source forward, and issuer-adjusted reported trend. For policy set V2,
the installed order is exactly `ordinary_source_forward`,
`ordinary_reported_trend`, `issuer_adjusted_reported_trend`, and
`preprofit_capital_intensive_peer_forward_gp`. Run that order with
`select_valuation_policy_set`, persist and validate the resulting
`valuation-policy-selection-v2` proof, and require all four attempts to be
ineligible. Each proof row binds its exact attempted-input hash, method/input
schema, controlled failure reason, failure hash, and source IDs. Generate
`valuation-eligibility-v2` only with
`build_valuation_eligibility_from_selection`; its four projected attempt rows
must never be hand-authored. Research-only publication is forbidden if any
qualified attempt succeeds.

For policy set V3, persist and validate `valuation-policy-selection-v3`, then
generate only `valuation-eligibility-v3` from that proof. Its final attempt is
the controlled-capital-claim V5 method; V4's blanket convertible/preferred
blocker is not a V3 reason code. Incomplete claim coverage, unreconciled claim
anchors, unsupported distribution treatment, nonpositive solved common value,
or an insufficient qualified peer set remain deterministic V5 ineligibility
conditions. Packet V1.8 embeds the exact projected attempt rows.

The manifest stores both hash-bound artifacts: `valuationPolicySelection` for
the reconstruction proof and `valuationEligibility` for the canonical
withholding ledger. Their attempt projection must be exact. The selector input
SHA-256 remains the coordinator-owned input binding; the eligibility SHA-256
separately binds the published withholding state.

Use the packaged CLI when writing the artifact pair:

```bash
python3 scripts/valuation_policy_dispatch.py select \
  --input SCENARIO_POLICY_INPUT.json \
  --sources TICKER.sources.json \
  --output TICKER.valuation-policy-selection.json
python3 scripts/valuation_policy_dispatch.py eligibility \
  --selection TICKER.valuation-policy-selection.json \
  --sources TICKER.sources.json \
  --research-date YYYY-MM-DD \
  --reason "Every installed policy is deterministically ineligible." \
  --unlock-condition "State the exact evidence needed for a valued update." \
  --output TICKER.valuation-eligibility.json
```

The `--sources` input validates the selection before eligibility projection;
the eligibility command never accepts a separately supplied attempt array.

## Canonical packet

Use canonical packet `packetVersion: 1.6` for preserved policy-set-V1 releases.
New policy-set-V2 research-only releases use `packetVersion: 1.7`; new
policy-set-V3 research-only releases use `packetVersion: 1.8`. Both declare
`publication.mode: research_only`.

The valuation object carries only the current market price, reported financial
anchors, and the frozen eligibility payload. It has
`status: valuation_ineligible`. It contains no scenarios, price target,
expected return, probability, loss estimate, entry ceiling, or 2x verdict.

The decision object carries only:

- `investmentDecisionStatus: not_issued`, `evidenceConfidence`, and the
  valuation-status explanation and unlock condition;
- the exact listed instrument and current price;
- the untouched OHLCV technical posture and technical range;
- one source-backed thesis, one primary downside, one observable falsifier, the
  next review, and an explicit technical-monitoring caveat;
- source, claim, and bridge IDs needed for traceability.

Recommendation, vehicle, target, expected return, loss probability, 2x
verdict, valuation ceiling, actionable range, buy range, entry policy,
scenarios, and dilution-driven decision fields are absent. The technical range
is a monitoring range and must never be rendered as an actionable buy range.

The executive summary uses `version: executive-summary-v2` with exactly these
seven paths:

- `/decision/investmentDecisionStatus`;
- `/decision/technicalPosture`;
- `/decision/evidenceConfidence`;
- `/decision/currentPrice`;
- `/decision/valuationStatusExplanation`;
- `/decision/valuationUnlockCondition`;
- `/decision/falsifier`.

The technical range remains canonical for monitoring but is not a summary
decision pointer. The renderer never synthesizes a recommendation.

Business Drivers V2 must remain `supplemental_not_incorporated` with empty
valuation bindings. Its separate editable Driver Sheet is useful independent
of valuation and is built and verified immediately after the driver model
validates.

## Workbook and Sheet

Keep the fixed 14-tab main workbook. Valuation Model and Decision visibly show
“valuation ineligible” and “decision withheld.” Scenario inputs, targets,
returns, recommendation, 2x verdict, valuation ceiling, and actionable range
are blank—not zero and not error-suppressed stand-ins.

Use formula-driven research-only checks:

- `RO-001`: eligibility artifact and publication mode are bound;
- `RO-002`: valuation outputs are absent;
- `RO-003`: the investment decision is withheld and recommendation fields are
  absent;
- `RO-004`: current price and technical identity match the canonical packet;
- `RO-005`: no 2x verdict or valuation-derived entry output leaked;
- `RO-006`: financial-history and source/dilution evidence remain auditable.

The versioned workbook audit contract is `research_only-v1`; its serialized
`checkProfile` value is `research_only`. Existing valued releases keep the six
ordered `CHK-001` through `CHK-006` semantics unchanged. Both profiles still
require formulas, valid cached results, fixed tab order, 14 previews, and native
Google Sheet readback.

## Sites

Publish all normal reader views and both verified Sheet links when Business
Drivers V2 exists. The default summary and Investment view must lead with:

- “Research published; investment decision withheld”;
- why the installed valuation policy is ineligible;
- which research surfaces remain available;
- the exact condition that would unlock a valued update.

Display technical levels only as monitoring evidence. Never show a rating,
target, expected return, 2x verdict, valuation-derived entry ceiling, or
actionable buy range. Bind the Sites snapshot to the eligibility-artifact hash,
publication mode, canonical hash, main Sheet readback, and conditional Driver
Sheet readback.

For policy set V2, state the V4-specific unlock condition precisely. For policy
set V3, state the V5-specific unlock condition: the
reported/forward/funding evidence and a frozen 5–12 member peer set must pass
both pre-profit contracts, including complete point-in-time share and
controlled-capital-claim ledgers for the issuer and each peer, exact anchor
reconciliation, supported distribution treatment, and positive solved common
value in every scenario. Do not imply that a
higher stock price, lower desired return, producer-selected multiple, or
zero-flooring one scenario unlocks valuation.

## Run gates and handoff

For research-only releases, `finance: passed` means the financial history,
eligibility proof, and withholding controls passed; it does not mean valuation
succeeded. Record finance-gate profile `research_only_withholding`.

All eight gates, both required Sheet readbacks, Sites validation, deployment,
and `--require-complete` remain mandatory. When a full run stops before those
deliverables, the first handoff line must state:

`Site updated: NO; main Sheet created: NO; Driver Sheet created: NO.`

Then name the failed gate and exact resume action. When the research-only path
completes, lead with the links and the explicit decision-withheld label.
