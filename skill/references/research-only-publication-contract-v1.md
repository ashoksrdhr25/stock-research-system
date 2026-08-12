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

Freeze a `valuation-eligibility-v1` artifact and bind its SHA-256 in the run
manifest. It records:

- ticker, as-of dates, and policy-set version;
- `status: ineligible` and
  `reasonCode: no_supported_valuation_policy`;
- one failed attempt for every policy available in the installed policy set,
  with method version, exact reason codes, source IDs, and no target output;
- the exact observable condition that would make a later valued run eligible.

For policy set V1, the attempt set is ordinary reported trend, ordinary source
forward, and issuer-adjusted reported trend. Research-only publication is
forbidden if any qualified attempt succeeds.

## Canonical packet

Use canonical packet `packetVersion: 1.9` and
`publication.mode: research_only` for every new public-v2 release. Preserved
V1.6 research-only packets remain valid and immutable; reserved experimental
V1.7/V1.8 packets retain their original semantics.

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

Research-only withholds only the valuation and security-decision outputs above.
It does not collapse the Investment Memo. Packet V1.9 requires the full
`analysisCoverage` ledger for Financials, Earnings & Catalysts, Balance Sheet,
Market Landscape, Competition, Game Theory, Social/Customer Evidence, Business
Drivers, GTM, and Leadership. Publish each populated nonvaluation family in the
normal reader flow. When evidence is unavailable, show the exact
`insufficient_disclosure` or `not_applicable` disposition, source set checked,
omissions, and reader implication; never substitute an empty section or remove
the family silently.

Business Drivers V2 must remain `supplemental_not_incorporated` with empty
valuation bindings. Its separate Driver Sheet is useful independent of
valuation and is built and verified after the packet V1.9 horizon, disclosure
inventory, and executable `workbookModel` validate; a preserved evidence-only
V2 payload does not prove an editable formula model. Business Drivers itself is
conditional: if reviewed disclosure cannot support that payload, omit it and
publish the exact `analysisCoverage.business_drivers` disclosure gap without a
placeholder Driver Sheet.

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

For packet V1.9, `Sources & Audit` also contains the physical ten-row
`analysisCoverage` ledger. The workbook audit emits `analysisCoverageCells`,
and the native-Sheet readback exact-matches it before `sheet_verified`.

## Sites

Publish all normal reader views, the complete nonvaluation Investment dossier,
the analysis-coverage ledger, and both verified Sheet links when Business
Drivers V2 exists. The default summary and Investment view must lead with:

- “Research published; investment decision withheld”;
- why the installed valuation policy is ineligible;
- which research surfaces remain available;
- the exact condition that would unlock a valued update.

Display technical levels only as monitoring evidence. Never show a rating,
target, expected return, 2x verdict, valuation-derived entry ceiling, or
actionable buy range. Bind the Sites snapshot to the eligibility-artifact hash,
publication mode, canonical hash, main Sheet readback, and conditional Driver
Sheet readback. For packet V1.9, bind `analysisCoverage` exact-equal to the
canonical packet; the main workbook/native Sheet exposes the same ledger and
audit sentinel.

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
