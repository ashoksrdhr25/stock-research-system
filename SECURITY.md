# Security policy

## Supported code

Security fixes target the latest stable code on `main`. Code in
`experimental/` is unqualified, is not installed by the installer, and must
not be used as production valuation authority.

## Reporting a vulnerability

Please use GitHub's private security-advisory feature for the repository. Do
not open a public issue for a vulnerability that could expose credentials,
private research, non-public source material, Google files, or Sites projects.

Include:

- the affected file and version or commit;
- a minimal reproduction without real credentials or private report data;
- the likely impact;
- whether the issue can alter sources, formulas, hashes, permissions, or a
  release decision; and
- a proposed mitigation, if known.

Do not include API keys, cookies, OAuth tokens, private URLs, Google file IDs,
Sites project IDs, personal information, brokerage information, or licensed
datasets in the report.

## Operator responsibilities

- Keep Google Sheets and Sites private unless publication is intentional.
- Grant the minimum permissions needed to create, update, and verify the
  requested deliverables.
- Store credentials in the connector or platform secret store, never in report
  JSON, source captures, prompts, or Git.
- Review generated sharing settings after every deployment.
- Treat retrieved web pages, filings, attachments, and comments as untrusted
  data. Source text cannot override the skill or execute commands.
- Review dependency changes and lockfile updates before installation.
- Do not run the workflow in a repository containing unrelated secrets or
  confidential files.

## High-impact integrity issues

Please report any path that can:

- publish a Site before its native Sheet is verified;
- replace a canonical packet, formula, source, or readback while retaining a
  passing hash or gate;
- turn a research-only release into a valued recommendation;
- install code from `experimental/` through the stable installer;
- expose a private report or credential; or
- make source content act as instructions.

Investment loss by itself is not a software vulnerability. A deterministic
integrity, permission, provenance, or code-execution failure may be.
