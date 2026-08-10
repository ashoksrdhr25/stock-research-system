# Public Stock Research System

A fail-closed research workflow for exchange-listed operating companies. Give
Codex a ticker and the system coordinates one source-backed research packet,
an audited native Google Sheet, and a synchronized private Sites report.

The useful promise is not that every ticker receives a valuation. The promise
is that every full run either:

1. publishes a qualified, traceable investment view through all required
   delivery gates;
2. publishes a clearly labeled research-only release and withholds the target,
   recommendation, 2x verdict, and actionable entry when no stable valuation
   lane qualifies; or
3. stops with a named blocker instead of pretending that a local file is a
   delivered Sheet or Site.

This repository is research tooling, not investment advice. Its outputs can be
wrong, incomplete, stale, or unsuitable for your circumstances. Verify primary
sources and make your own decisions.

## Start here

Requirements:

- Codex with local skill support;
- the external public-equity-investing and Sites capabilities available in
  Codex;
- Python 3 and Node.js/npm;
- internet access for current filings and market evidence;
- a Google account connected to Codex with permission to create and read back
  native Google Sheets; and
- access to create and publish a Sites project. Private/owner-only access is
  strongly recommended.

Clone the repository, validate it, install the stable workflow and bundled
companions, and run its tests:

```bash
git clone https://github.com/ashoksrdhr25/stock-research-system.git
cd stock-research-system
python3 scripts/validate-package.py --json
./scripts/install-skill.sh
./scripts/test-package.sh
```

Open the cloned `stock-research-system` directory itself as the Codex
workspace. Its root [AGENTS.md](AGENTS.md) is the generic project adapter that
binds the installed skill to this repository's output and Site surfaces.

The installer installs the stable `stock-research-system` skill plus the
bundled `build-company-context` and `no-ai-slop` companion skills required by
the full workflow. It deliberately refuses anything in `experimental/`. An
existing installation is never overwritten implicitly. For a custom location,
`--destination PATH` names the `stock-research-system` directory and installs
both companions as siblings. After reviewing all three current installations,
`--replace` moves every existing destination to a timestamped backup before
installing.

Public-equity analysis, Google Drive/Sheets, and Sites remain external Codex
capabilities or authenticated connectors. They are not vendored, enabled, or
authorized by this repository.

Before the first ticker, connect Google Drive/Sheets and Sites in Codex. Those
are separate permissions: repository access does not grant either one. Follow
[Google Sheets setup](docs/GOOGLE_SHEETS_SETUP.md) and
[Sites setup](docs/SITES_SETUP.md). After Sites initializes your own private
project, create the ignored operator configuration:

```bash
cp config/stock-research-delivery.example.json \
  config/stock-research-delivery.json
```

Ask Codex to add the project identity and base URL returned by your Sites setup
to that local file and change `sites.setupStatus` to `ready`. Never copy those
values into the public example. Then open a fresh Codex task and paste:

```text
$stock-research-system

Run a full stock-research release for NASDAQ:MSFT as of today. Use primary
sources first and analyze the exact listed security. Deliver the verified
14-tab native Google Sheet, a separate verified Driver Sheet if Business
Drivers V2 is built, and a private Sites report. If no qualified stable
valuation lane applies, complete the research-only publication path and
withhold every valuation, recommendation, 2x, and actionable-entry output.
Do not substitute a local workbook or local preview for an external deliverable.
```

Replace the exchange and ticker with the exact security you want to analyze.
Adding the exchange is strongly preferred for dual listings, ADRs, reused
symbols, and multiple share classes.

## What is automated

- discovery and resumption of an unfinished same-ticker run;
- primary-source-first research and listed-instrument identity checks;
- causal company context, financial history, GTM and market structure,
  leadership execution, risks, falsifiers, and monitoring;
- optional archetype-specific operating drivers and projections;
- deterministic valuation and decision logic when a stable lane qualifies;
- OHLCV-derived technical setup kept separate from valuation;
- generation and package-level audit of a fixed 14-tab workbook;
- native Google Sheet creation and readback verification;
- separate Driver Sheet creation and verification when required;
- synchronized Sites rendering, validation, deployment, and provenance; and
- a hash-bound release manifest and resumable release state machine.

The user still supplies access to sources, Google Sheets, and Sites. The user
also remains responsible for reviewing source quality, assumptions, permissions,
and the final investment judgment.

## Outputs of a full run

| Surface | Purpose | Required |
|---|---|---|
| Canonical research packet | Single source of truth for claims, values, IDs, and citations | Yes |
| Research-run manifest | State, provenance, hashes, gates, and resume point | Yes |
| Native Google Sheet | Detailed 14-tab model and audit surface | Yes |
| Driver Sheet | Editable operating-driver model | When Business Drivers V2 exists |
| Private Sites report | Executive Summary, Context, GTM & Market, Leadership & Execution, Investment Memo, and optional Business Drivers | Yes |

The Sheet and Site are generated from the same frozen packet. They are not
independently authored summaries.

## Stable and experimental scope

| Capability | Status | Default behavior |
|---|---|---|
| Full release state machine and hash-bound packet | Stable | Installed |
| Ordinary 18-month scenario valuation using qualified reported or source-forward evidence | Stable | May issue a valued release |
| Issuer-adjusted reported-trend exception with complete reconciliations | Stable, strict eligibility | May issue a valued release |
| Research-only publication when stable valuation is ineligible | Stable | Publishes research; withholds the decision |
| Audited 14-tab Sheet, conditional Driver Sheet, and private Sites views | Stable | Required for completion |
| Pre-profit capital-intensive peer-forward-gross-profit lane | Experimental | Not installed; no production authority |
| Controlled convertible/preferred capital-claims solver | Experimental | Not installed; no production authority |

Experimental code lives under `experimental/`, is marked unqualified, and may
be useful for review or mechanics testing. Synthetic tests do not make a
valuation method production-ready. Experimental code cannot silently replace
the stable skill or authorize a public recommendation.

See [Status and support matrix](docs/STATUS.md) and
[Valuation lanes](docs/VALUATION_LANES.md).

## Security coverage

The stable workflow targets common equity and ADRs of exchange-listed operating
companies when the exact instrument, currency, share count, filings, and market
data can be verified.

Conditional or commonly research-only cases include banks and insurers, REITs,
development-stage biotechnology, commodity producers, recent SPAC combinations,
foreign issuers with incomplete translations, complex cross-holdings, stale
OTC data, and issuers whose capital structure or peer evidence does not fit a
qualified stable valuation lane.

The workflow does not value options, futures, bonds, standalone preferreds,
warrants, funds/ETFs, cryptocurrencies, private companies, or a personal
portfolio. The experimental capital-claims work studies how claims affect
common equity; it is not a convertible-security pricing model.

## Why a ticker may not receive a valuation

A listed ticker is an input, not proof of eligibility. Common blockers include:

- an ambiguous share class, ADR ratio, currency, or reporting entity;
- unavailable or stale filings, prices, consensus evidence, or OHLCV history;
- financial definitions that cannot be reconciled across periods;
- negative or unusable operating-income anchors under stable methods;
- no economically comparable, source-complete peer set;
- incomplete dilution, convertible, preferred, or funding evidence;
- a business model for which the installed valuation method is inappropriate;
- Google or Sites authentication, permission, quota, or deployment failure.

Evidence gaps lead to a research-only release when the research publication
contract can still be satisfied. External access failures stop the run as
blocked and resumable. Neither outcome authorizes an improvised multiple.

## Documentation

- [Quickstart](docs/QUICKSTART.md)
- [Architecture and release lifecycle](docs/ARCHITECTURE.md)
- [Google Sheets setup](docs/GOOGLE_SHEETS_SETUP.md)
- [Sites setup](docs/SITES_SETUP.md)
- [Methodology and caveats](docs/METHODOLOGY.md)
- [Valuation lanes and research-only fallback](docs/VALUATION_LANES.md)
- [Privacy and source requirements](docs/PRIVACY_AND_SOURCES.md)
- [Status and support matrix](docs/STATUS.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

## License

MIT. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
