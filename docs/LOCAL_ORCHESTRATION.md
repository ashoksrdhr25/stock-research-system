# Local orchestration and external adapter boundary

The public v2 coordinator makes release state and the next legal action
repeatable. It is not an autonomous research agent and does not contact Google
or Sites.

These mechanics are an **unqualified release candidate**, not the installed
production default. Stable tag `v1.0.0` retains production authority. Candidate
installation and execution require explicit opt-in, remain limited to rubric
canaries/live end-to-end evaluation, and cannot authorize promotion. See
[`config/release-status.json`](../config/release-status.json).

Every run created by this coordinator declares the immutable
`releaseContractVersion: public-stock-research-v2`. That release contract
requires canonical packet 1.9 before `local_built`; it cannot be patched away
to obtain older, less complete packet semantics.

## Preflight before research

Create the two ignored operator files:

```bash
cp config/stock-research-delivery.example.json config/stock-research-delivery.json
cp config/stock-research-capabilities.example.json config/stock-research-capabilities.json
```

Record a capability as `true` only after confirming it in the current Codex
environment. The declaration neither grants access nor proves delivery.

```bash
python3 skill/scripts/research_workflow.py doctor --allow-release-candidate
```

`doctor` checks the bundled companions, Python and Node, declared public-equity
capability, native Google creation and independent readback capability, Sites
build/deploy verification, operator configuration, and tracked or untracked
source-workspace changes (Git-ignored output remains operator-local).
It returns exact blockers and a next action before research starts.
Plain `doctor` keeps the unqualified candidate as a blocker. The explicit flag
moves only that qualification notice to `warnings`; it does not bypass any
runtime, companion, workspace, public-equity, Google, or Sites blocker and
does not grant production authority.

## Start, inspect, and resume

```bash
python3 skill/scripts/research_workflow.py start \
  --allow-release-candidate \
  --ticker MSFT \
  --company "Microsoft Corporation" \
  --prompt "Run the full stock-research system for NASDAQ:MSFT" \
  --model MODEL_NAME \
  --reasoning-effort REASONING_EFFORT \
  --analysis-date YYYY-MM-DD \
  --research-as-of YYYY-MM-DD \
  --market-data-as-of YYYY-MM-DD

python3 skill/scripts/research_workflow.py status --ticker MSFT
python3 skill/scripts/research_workflow.py next-action --ticker MSFT
python3 skill/scripts/research_workflow.py resume --ticker MSFT
```

`start` resumes an existing same-ticker run instead of duplicating it. `resume`
only restores a `blocked_external` run to its recorded prior state. None of
these commands skips a stage or marks an external gate passed. The candidate
opt-in must be repeated on `start` so a green canary preflight cannot silently
become an ordinary production run.

## Deterministic fragment assembly

Each input fragment has this shape:

```json
{
  "schemaVersion": "research-fragment-v1",
  "fragmentId": "financial_evidence",
  "identity": {
    "runId": "MSFT-YYYYMMDD-EXAMPLE",
    "ticker": "MSFT",
    "company": "Microsoft Corporation",
    "researchDate": "YYYY-MM-DD",
    "marketDataDate": "YYYY-MM-DD"
  },
  "payload": {
    "financialHistory": {}
  }
}
```

Run:

```bash
python3 skill/scripts/assemble_research_packet.py \
  --packet-version 1.9 \
  --fragment work/identity.json \
  --fragment work/context.json \
  --fragment work/financials.json \
  --fragment work/investor-views.json \
  --fragment work/coverage.json \
  --output work/draft.research-data.json \
  --assembly-record work/draft.assembly-record.json
```

The assembler sorts fragments, rejects identity conflicts and overlapping
top-level owners, validates `analysisCoverage`, and emits deterministic bytes.
It does not fill gaps or assign coverage dispositions. The output remains a
draft until `canonical_packet.py normalize` and `validate` pass.

After bridge review and publication-mode freeze, the ordinary no-Driver branch
can build the final local release artifacts and produce a bounded manifest
patch:

```bash
python3 skill/scripts/research_workflow.py build-local \
  --manifest outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --canonical outputs/stock-research/MSFT/MSFT.research-data.json \
  --patch-output outputs/stock-research/MSFT/MSFT.local-build.patch.json \
  --execute
```

Packet 1.9 Business Drivers uses a stricter two-phase order: economic canonical
draft/model → local Driver XLSX/audit → external native Driver readback → record
the delivery binding into the final canonical packet → final 14-tab main
workbook/audit → `local_built` → main native Sheet. This prevents the main
workbook from being built from a pre-delivery canonical packet.

## Executable Driver workbook model

Packet 1.9 Business Drivers models with complete or partial coverage include a
`businessDrivers.workbookModel`. It is a small auditable DAG:

- typed input nodes contain editable finite values;
- formula nodes allow only numbers, `+ - * /`, parentheses, and
  `@{nodeId}` references;
- the graph must be acyclic;
- output bindings cover every base forecast-series/period coordinate;
- scenario bindings cover every bear/base/bull output coordinate; and
- recalculated values must match the canonical model at full precision.

Build and directly audit the exported XLSX:

```bash
python3 skill/scripts/research_workflow.py build-driver-local \
  --manifest outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --canonical work/MSFT.pre-delivery.research-data.json \
  --driver-model work/MSFT.business-drivers-v2.json \
  --sources work/MSFT.sources.json \
  --patch-output outputs/stock-research/MSFT/MSFT.driver-local.patch.json \
  --execute

python3 skill/scripts/research_run.py update \
  outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --patch outputs/stock-research/MSFT/MSFT.driver-local.patch.json
```

The builder uses the same authoritative `workbook_model.py` evaluator as
canonical validation. It never embeds its own byte hash. The direct auditor
reopens the exported XLSX, checks tab order, bindings, input literals, compiled
formulas, scenario links, formula errors, and hashes the completed bytes. In
the Driver delivery contract, the compatibility field `sourceWorkbookSha256`
means this exported 9-tab Driver XLSX byte hash and equals
`driverWorkbookSha256`; it never means the later 14-tab main workbook. This
still creates only a local workbook; native Google creation and provider
readback remain external.

## Provider-readback envelope

An authenticated external adapter must preserve distinct raw request and
response JSON files, then create a small envelope that hash-binds them. Verify
it with independently supplied expected release hashes:

```bash
python3 skill/scripts/provider_readback.py \
  work/main.provider-readback-envelope.json \
  --expected-run-id MSFT-YYYYMMDD-EXAMPLE \
  --expected-ticker MSFT \
  --expected-canonical-sha256 LOWERCASE_CANONICAL_SHA256 \
  --expected-source-workbook-sha256 LOWERCASE_WORKBOOK_SHA256 \
  --output work/main.provider-readback-verification.json
```

The verifier checks request/response hashes, request identity and chronology,
native Google MIME type, spreadsheet identity, ordered tabs, formulas, values,
and release bindings. It has no capture command, cannot contact Google, does
not prove adapter authenticity, and cannot authorize a ResearchRun transition
by itself. The ResearchRun Sheet validator remains the release authority.

Driver Sheet verification is intentionally stricter. It must use the exact
provider contract frozen by the direct Driver XLSX audit:

```bash
python3 skill/scripts/provider_readback.py \
  work/driver.provider-readback-envelope.json \
  --expected-run-id MSFT-YYYYMMDD-EXAMPLE \
  --expected-ticker MSFT \
  --expected-source-workbook-sha256 LOWERCASE_DRIVER_XLSX_SHA256 \
  --expected-model-sha256 LOWERCASE_ECONOMIC_MODEL_SHA256 \
  --expected-driver-workbook-audit outputs/stock-research/MSFT/MSFT.driver-model.audit.json \
  --expected-driver-workbook-audit-sha256 LOWERCASE_DRIVER_AUDIT_SHA256 \
  --output work/driver.provider-readback-verification.json
```

The verifier refuses caller-selected Driver tabs or cells. The envelope's
requirements must exactly match the independently hash-bound
`providerReadbackContract` emitted by the audit. Its result preserves the
Driver workbook, Driver audit, compatibility source-workbook alias, economic
model, and provider-contract hashes plus the exact readback tab order and
cells. Native observations prove the tab/formula/model/check surface; they do
not pretend the native Sheet exposes the original XLSX byte hash.

For a verified Driver envelope, derive the delivery binding, updated canonical
packet, canonical `driverSheetReadback`, and bounded manifest patch with:

```bash
python3 skill/scripts/research_workflow.py record-driver-readback \
  --manifest outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --canonical work/MSFT.pre-delivery.research-data.json \
  --verification work/driver.provider-readback-verification.json \
  --canonical-output outputs/stock-research/MSFT/MSFT.research-data.json \
  --readback-output outputs/stock-research/MSFT/MSFT.driver-sheet-readback.json \
  --patch-output outputs/stock-research/MSFT/MSFT.driver-readback.patch.json

python3 skill/scripts/research_run.py update \
  outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --patch outputs/stock-research/MSFT/MSFT.driver-readback.patch.json
```

Add `--apply-manifest` only after reviewing those files. It uses the canonical
`research_run.py update` operation, never edits status, and never advances a
stage. The helper sets the economic-hash-independent `deliveryBinding`, its
deterministic hash, and the provider response hash as `readbackSha256`. It
adds `driverSheetReadback` only; `driverWorkbook` and `driverWorkbookAudit`
must already be recorded before Driver provider verification. The final main
workbook is then built from the delivery-bound canonical packet, and all local
artifacts are required before `local_built`. The helper still does not prove
the external adapter actually contacted Google or transition the run to
`sheet_verified`.

Now build the final 14-tab workbook from the delivery-bound canonical packet:

```bash
python3 skill/scripts/research_workflow.py build-local \
  --manifest outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --canonical outputs/stock-research/MSFT/MSFT.research-data.json \
  --patch-output outputs/stock-research/MSFT/MSFT.local-build.patch.json \
  --execute

python3 skill/scripts/research_run.py update \
  outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --patch outputs/stock-research/MSFT/MSFT.local-build.patch.json

python3 skill/scripts/research_run.py transition \
  outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json \
  --to local_built
```

The local-build patch also freezes `skillRevisionSha256`. The transition is
deliberately separate so the canonical ResearchRun validator remains the only
authority for whether every required local artifact is present and bound.

## Validation modes

```bash
python3 scripts/validate-package.py --mode package --json
python3 scripts/validate-package.py --mode workspace --json
python3 scripts/validate-package.py --mode release --manifest outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json
python3 scripts/validate-package.py --mode release --manifest outputs/stock-research/MSFT/ResearchRun_MSFT_DATE.json --require-complete
```

Package validation expects a privacy-safe distributable tree. Workspace
validation expects ignored operator configuration and declared external
capabilities. Release validation delegates to the canonical ResearchRun
validator. These are intentionally different checks.

Experimental V15 remains frozen against the pre-public-v2 stable tree. It does not
inherit packet 1.9 completeness, the executable workbook-model contract, or
new orchestration simply because the public-v2 candidate added them. Both the
candidate and V15 remain unqualified until their distinct required evaluations
pass; neither has production authority.
