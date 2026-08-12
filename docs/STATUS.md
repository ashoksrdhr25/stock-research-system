# Status and support matrix

Published tag `v1.0.0` remains the installed stable production default. Public
v2 is an **unqualified release candidate** using canonical packet 1.9 and the
analysis-coverage ledger. It has no production authority and cannot be
promoted until rubric canaries and live end-to-end runs pass. Experimental V15
is a separate quarantined pre-public-v2 candidate based on older stable
semantics; it has not inherited or been qualified against packet 1.9
completeness, local orchestration, or the workbook-model DAG. The
machine-readable source of truth is
[`config/release-status.json`](../config/release-status.json); the candidate
skill also carries a self-contained read-only `skill/RELEASE_STATUS.json` so
its status boundary survives installation outside this workspace.

## Release channels

| Channel | Location | Installed by default | Production authority | Compatibility promise |
|---|---|---:|---:|---|
| Stable v1.0.0 | Git tag `v1.0.0` | Yes, from that tag | Yes, within its qualified scope | Immutable published tag |
| Public-v2 release candidate | `skill/` on this branch | No; requires `--release-candidate` | No | Unqualified until rubric canaries and live runs pass |
| Bundled companions | `companion-skills/` | Follow the selected channel | Support only that selected workflow | Runtime subsets are validated; third-party notices apply |
| Experimental | `experimental/stock-research-system-v15/` | No | No | May change or be removed; must not replace stable |
| Site template | `site/` | No skill installation needed | Candidate reader/publisher only; no independent production authority | Empty registry and uninitialized hosting state are the public baseline |

On this branch, `scripts/install-skill.sh` refuses without
`--release-candidate`; with explicit opt-in it installs `skill/` plus the
bundled `build-company-context` and `no-ai-slop` companions. Stable v1.0.0 is
installed from its tag. Neither installer path selects the experimental tree.
With `--destination PATH`, companions are installed beside the named
stock-research-system directory. `--replace` backs up any existing destination
before replacement. `scripts/validate-package.py` checks the public package
boundary but passing that mechanics gate does not qualify the candidate.

Public-equity analysis, Google Drive/Sheets, and Sites are external Codex
capabilities or authenticated connectors, not bundled skills.

## Capability matrix

| Capability | Stable v1.0.0 | Public-v2 candidate | Experimental V15 | Notes |
|---|---:|---:|---:|---|
| Exact listed-instrument identity | Yes | Mechanics pass | Inherited | Exchange, share class, currency, and ADR mapping must resolve |
| Primary-source-backed Context | Yes | Mechanics pass | Inherited | Causal claims and proposed bridges remain separate from valuation |
| Packet 1.9 analysis-coverage ledger | No | Unqualified RC | No | Ten required research families with explicit gaps |
| Executable Business Drivers workbook DAG | No | Unqualified RC | No | Conditional second Sheet when a validated model exists |
| GTM & Market | Yes | Mechanics pass | Inherited | Role- and evidence-separated |
| Leadership & Execution | Yes | Mechanics pass | Inherited | Attributable evidence and counterevidence required |
| Ordinary source-forward valuation | Yes | Retained under canary | Compatibility only | Strict horizon and definition requirements |
| Ordinary reported-trend valuation | Yes | Retained under canary | Compatibility only | Requires comparable positive reported anchors |
| Issuer-adjusted reported-trend exception | Yes | Retained under canary | Compatibility only | Requires complete issuer reconciliations |
| Research-only publication | Yes | Hardened RC path | Extended schemas under test | Withholds all valuation and recommendation outputs |
| Pre-profit peer-forward-GP valuation | No | No | Yes, unqualified | Requires a source-complete 5–12 member peer set |
| Convertible/preferred capital-claims solver | No | No | Yes, unqualified | Requires symmetric complete claim and share ledgers |
| Audited 14-tab workbook | Yes | Hardened RC profile | Extended profile under test | Zero-formula or mismatched workbooks fail |
| Native Google Sheet readback | Yes | Hardened RC bindings | Extended sentinels under test | External Google permission required |
| Private Sites views | Yes | Hardened RC views | Extended renderer under test | External Sites permission required |

## Security-type support

| Security or issuer type | Support | Expected behavior |
|---|---|---|
| Exchange-listed operating-company common stock | Primary stable scope | Valued when a stable lane qualifies; otherwise research-only |
| ADR | Stable with strict identity checks | Verify exchange, trading currency, ratio, and underlying security |
| Multiple share classes or dual listing | Conditional | Analyze one exact vehicle; ambiguity blocks or withholds |
| OTC operating company | Conditional/high risk | Stale or incomplete identity, filings, and market data often block |
| Bank, insurer, REIT, development-stage biotech, commodity producer | Research supported; valuation often unsupported | Use research-only unless an economically appropriate qualified lane exists |
| Recent SPAC/de-SPAC or complex cross-holding | Conditional/high risk | Capital structure and reporting-entity gaps commonly block valuation |
| Fund, ETF, closed-end fund | Not supported by this company workflow | Use a dedicated fund/index method |
| Option, future, warrant, bond, standalone preferred | Not supported as the analyzed security | Use a dedicated derivative or credit method |
| Cryptocurrency or token | Not supported | Use a dedicated digital-asset method |
| Private company | Not supported | Use a private-company diligence and valuation method |

The experimental controlled-claims lane values listed common equity after
convertible or preferred claims. It does not value those claims as standalone
securities.

## Meaning of stable

Stable means a published package has a versioned contract, deterministic
builders and validators, compatibility coverage, passed its required
qualification evidence, and is allowed to execute the default production
workflow. At present that is tag v1.0.0, not the public-v2 branch. It does not
mean every ticker is eligible, every source is available, or every conclusion
is correct.

Stable completion also depends on external services. Missing Google Sheets or
Sites access causes a resumable blocked run; it is not a repository defect and
does not authorize a local-only success claim.

## Meaning of experimental

Experimental means the method is available for inspection and test only. The
current V15 candidate is explicitly unqualified because the required real,
source-backed positive and ineligible canaries are not both available. Its
status records that promotion is not authorized and it may not replace stable.

Mechanics coverage and synthetic examples are necessary but insufficient. See
[Valuation lanes](VALUATION_LANES.md) and [Contributing](../CONTRIBUTING.md).

## Meaning of release candidate

Release candidate means the intended mechanics and contracts are implemented
and testable but the required source-backed rubric canaries and live delivery
runs have not yet qualified the channel. Explicit opt-in authorizes evaluation
only. It does not authorize production use, promotion, or an investment
recommendation.
