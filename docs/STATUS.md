# Status and support matrix

## Release channels

| Channel | Location | Installed by default | Production authority | Compatibility promise |
|---|---|---:|---:|---|
| Stable | `skill/` | Yes | Yes, within its qualified scope | Changes require versioned contracts, tests, and migration review |
| Bundled companions | `companion-skills/` | Yes, as siblings | Support the stable workflow | Runtime subsets are validated; third-party notices apply |
| Experimental | `experimental/stock-research-system-v15/` | No | No | May change or be removed; must not replace stable |
| Site template | `site/` | No skill installation needed | Reader/publisher only after release gates | Empty registry and uninitialized hosting state are the public baseline |

`scripts/install-skill.sh` installs `skill/` plus the bundled
`build-company-context` and `no-ai-slop` companions and refuses the experimental
tree. With `--destination PATH`, companions are installed beside the named
stock-research-system directory. `--replace` backs up any existing destination
before replacement. `scripts/validate-package.py` checks the public package
boundary.

Public-equity analysis, Google Drive/Sheets, and Sites are external Codex
capabilities or authenticated connectors, not bundled skills.

## Capability matrix

| Capability | Stable | Experimental | Notes |
|---|---:|---:|---|
| Exact listed-instrument identity | Yes | Inherited | Exchange, share class, currency, and ADR mapping must resolve |
| Primary-source-backed Context | Yes | Inherited | Causal claims and proposed bridges remain separate from valuation |
| Business Drivers V2 | Yes | Inherited | Optional; second Sheet required when present |
| GTM & Market | Yes | Inherited | Role- and evidence-separated |
| Leadership & Execution | Yes | Inherited | Attributable evidence and counterevidence required |
| Ordinary source-forward valuation | Yes | Compatibility only | Strict horizon and definition requirements |
| Ordinary reported-trend valuation | Yes | Compatibility only | Requires comparable positive reported anchors |
| Issuer-adjusted reported-trend exception | Yes | Compatibility only | Requires complete issuer reconciliations |
| Research-only publication | Yes | Extended schemas under test | Withholds all valuation and recommendation outputs |
| Pre-profit peer-forward-GP valuation | No | Yes, unqualified | Requires a source-complete 5–12 member peer set |
| Convertible/preferred capital-claims solver | No | Yes, unqualified | Requires symmetric complete claim and share ledgers |
| Audited 14-tab workbook | Yes | Extended profile under test | Zero-formula or mismatched workbooks fail |
| Native Google Sheet readback | Yes | Extended sentinels under test | External Google permission required |
| Private Sites views | Yes | Extended renderer under test | External Sites permission required |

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

Stable means the package has a versioned contract, deterministic builders and
validators, compatibility coverage, and is allowed to execute the default
workflow. It does not mean every ticker is eligible, every source is available,
or every conclusion is correct.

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
