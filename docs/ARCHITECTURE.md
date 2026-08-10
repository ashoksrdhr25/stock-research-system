# Architecture and release lifecycle

## One release, several views

The system treats a full research run as one versioned release. A canonical
packet owns the facts and calculations. The Google Sheets model and Sites
reader views are derived from that packet and verified against it.

```mermaid
flowchart LR
  A["Primary sources and market evidence"] --> B["Canonical research packet"]
  B --> C["Audited workbook"]
  C --> D["Verified native Google Sheet"]
  B --> E["Optional Business Drivers model"]
  E --> F["Verified native Driver Sheet"]
  B --> G["Sites snapshot"]
  D --> G
  F -. "when required" .-> G
  G --> H["Private deployed report"]
  R["Research-run manifest"] --- B
  R --- D
  R --- F
  R --- H
```

The manifest binds the exact packet, workbook audit, Sheet readbacks, Sites
snapshot, deployment, timestamps, and hashes. A view cannot become the new
source of truth by being edited independently.

## Runtime dependencies

The installer places three sibling skills in the same Codex skills directory:

| Bundled skill | Responsibility |
|---|---|
| `stock-research-system` | Full-run coordination, contracts, schemas, deterministic policies, workbook generation, and release validation |
| `build-company-context` | Source-backed causal company history and proposed underwriting bridges |
| `no-ai-slop` | Final prose-quality pass without changing facts, IDs, formulas, or numbers |

The bundled `no-ai-slop` subset is third-party MIT software; see
[Third-party notices](../THIRD_PARTY_NOTICES.md). Public-equity analysis,
Google Drive/Sheets, and Sites building/hosting remain external Codex workflows
or authenticated connectors. The repository neither installs nor authorizes
them.

## Component responsibilities

| Component | Owns | Must not own |
|---|---|---|
| Context | Company history, business machine, capability formation, causal claims, proposed underwriting bridges | Price targets, technical levels, or unsourced model changes |
| Business Drivers | Archetype, drivers, KPIs, scenarios, sensitivities, holdout, monitoring, and explicit valuation handoff | A second recommendation or silent model overwrite |
| GTM & Market | Users, buyers, gatekeepers, cohorts, land/expand motion, alternatives, market structure, evidence-weighted sentiment | Unsupported revenue allocation or valuation input |
| Leadership & Execution | Thesis-critical operating challenges, attributable evidence, counterevidence, decision rights, succession, incentives, monitoring | Personality scores or inferred employment dates |
| Valuation policy | Qualified anchors, scenario math, target, expected return, and 2x mechanics | OHLCV-derived technical levels |
| Technical policy | Trend, momentum, volatility, support/resistance, monitoring or entry setup from the exact traded instrument | Fundamental targets or company-history claims |
| Decision policy | Recommendation, valuation ceiling, and intersection with the untouched technical range | New financial assumptions |
| Executive Summary | Pointers to selected canonical fields and cross-view IDs | Copied or independently rewritten decision facts |

## Release states

A full run advances only in this order:

```text
research
  → context_validated
  → bridges_reviewed
  → local_built
  → sheet_verified
  → site_validated
  → deployed
  → complete
```

`blocked_external` is a resumable state for authentication, permission,
connector, quota, or hosting failures. It is not a less complete success mode.

The workflow discovers the newest same-ticker manifest before creating a run.
It resumes a nonterminal run unless scope materially changed and refuses an
accidental duplicate. A change after completion creates a new immutable run
with explicit lineage; it does not overwrite the old release.

## Valued and research-only branches

After Context and bridge review, the stable valuation eligibility gate chooses
one of two publication modes:

- `valued`: a qualified policy produced complete positive bear/base/bull
  scenarios, after which the deterministic decision layer may issue a target,
  recommendation, 2x verdict, valuation entry ceiling, and actionable overlap;
- `research_only`: every installed stable valuation route was deterministically
  ineligible, so the evidence, model, Sheets, and Sites views are published but
  every valuation and investment-decision output is absent.

Research-only is a successful withholding contract, not an invitation to add a
hand-selected multiple. External delivery failures use `blocked_external`
instead.

## Workbook and readback integrity

The main workbook has exactly these 14 tabs, in order:

1. Summary
2. Market Landscape
3. Context Bridge
4. Financial History
5. Earnings Tracker
6. Balance Sheet & Debt
7. Social Signals
8. Technical Setup
9. Competitive Position
10. Game Theory
11. Valuation Model
12. Decision
13. Sources & Audit
14. Checks

The package audit reads the workbook structure directly. It checks required
formulas, cached values, number formats, canonical values, source references,
tab order, and the six profile-specific control checks. After conversion to a
native Google Sheet, the workflow reads back formulas, values, fixed tabs, and
sentinel ranges. An uploaded spreadsheet that was not read back does not satisfy
the release.

When Business Drivers V2 exists, its editable formula model is a separate native
Driver Sheet with its own hash and readback. It is linked to valuation only when
the canonical packet contains an exact reconciled handoff; otherwise it remains
clearly supplemental.

## Sites integrity

The Site is rendered only after every required Sheet is verified. Its snapshot
contains bindings to the run, canonical packet, Sheet readbacks, and optional
Driver Sheet. Validation covers all reader modes, privacy, registry behavior,
desktop and mobile rendering, and the valued/research-only withholding rules.

Deployment completes only after the live route and chosen privacy policy are
verified. A local preview is useful for QA but is not a deployed report.
