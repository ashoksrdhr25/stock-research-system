# Quickstart

This guide gets a new Codex workspace from clone to its first full ticker run.
The setup has three independent parts: the local skill, Google Sheets access,
and Sites access. A Git clone supplies only the first part.

## 1. Choose the release channel

Published tag `v1.0.0` remains the stable production default. This public-v2
branch is an unqualified release candidate with no production authority until
rubric canaries and live end-to-end runs pass. See the machine-readable
[`release-status.json`](../config/release-status.json).

Install stable v1.0.0 for production:

```bash
git clone --branch v1.0.0 \
  https://github.com/ashoksrdhr25/stock-research-system.git
cd stock-research-system
python3 scripts/validate-package.py --json
./scripts/install-skill.sh
./scripts/test-package.sh
```

On a public-v2 candidate checkout, the unflagged installer refuses. Install
the candidate only for explicitly authorized canary evaluation:

```bash
python3 scripts/validate-package.py --json
./scripts/install-skill.sh --release-candidate
./scripts/test-package.sh
```

Open this cloned directory as the Codex workspace. Codex will read the generic
root `AGENTS.md` adapter; opening only `site/` or another parent directory does
not provide the same project contract.

Both release channels install `stock-research-system` plus the bundled
`build-company-context` and `no-ai-slop` companion skills. Neither installs
`experimental/`. Existing installations are not overwritten: review the
current copies, then use `--replace`, which moves every existing destination to
a timestamped backup. For a custom location, `--destination PATH` names the
`stock-research-system` directory and installs both companions as siblings.

The public-equity workflow and Google Drive/Sheets and Sites integrations are
external Codex capabilities or connectors. Confirm that they are available in
your Codex environment; this repository cannot install or authorize them.

The repository is currently a framework/reference implementation, not a
standalone one-command research service. Its local coordinator tracks and
validates work; authenticated external capabilities still gather evidence,
create/read back native Sheets, and deploy/verify Sites.

Restart Codex or open a fresh task if needed so the installed skill appears as
`$stock-research-system`.

## 2. Connect the delivery services

In Codex:

1. connect Google Drive/Sheets with permission to create native spreadsheets,
   write formulas and values, and read them back;
2. choose a private Drive folder for generated research;
3. enable the Sites publishing workflow;
4. initialize your own Sites project from `site/`; and
5. set the Site to owner-only or another deliberately chosen private policy.

These are separate grants. A Google connection does not grant Sites access and
a Sites login does not grant Google Sheet access. See
[Google Sheets setup](GOOGLE_SHEETS_SETUP.md) and [Sites setup](SITES_SETUP.md).

For a non-mutating preflight, ask Codex:

```text
Confirm that the stock-research-system skill is installed and that the tools
needed for public-equity analysis, native Google Sheet creation/readback, and
private Sites publication are available. Confirm that the bundled
build-company-context and no-ai-slop companion skills are installed. Do not
start ticker research and do not create files. List any missing capability or
permission as a blocker.
```

## 3. Create the ignored operator configuration

After Sites has initialized your project, copy the privacy-safe example:

```bash
cp config/stock-research-delivery.example.json \
  config/stock-research-delivery.json
cp config/stock-research-capabilities.example.json \
  config/stock-research-capabilities.json
```

The local file is ignored by Git. Ask Codex to add the Sites project identity
and base URL returned by your own initialization, then set
`sites.setupStatus` to `ready`. Do not add those values to the public example,
README, issue, fixture, or commit. Keep the stable
`valuationPolicySetVersion` unchanged.

The default output root is `outputs/stock-research`, the Site source is `site`,
the main native Sheet requires 14 tabs, and a separate native Driver Sheet is
required whenever Business Drivers V2 exists.

If the local configuration is absent or still uninitialized, the workspace
adapter tells Codex to finish setup before starting ticker research.

Record only capabilities actually available in the current environment, then
run the non-mutating preflight:

```bash
python3 skill/scripts/research_workflow.py doctor --allow-release-candidate
```

On the candidate, plain `doctor` remains red by design. The explicit flag
moves only the release-qualification gate to warnings. All missing local,
research, Google, and Sites capabilities remain blockers. It grants no
production authority.

See [local orchestration](LOCAL_ORCHESTRATION.md) for start/status/resume,
fragment assembly, Driver-model building, provider-envelope verification, and
the separate package/workspace/release validation modes.

When starting a public-v2 canary through the coordinator, repeat the explicit
authorization on `start`:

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
```

## 4. Invoke the skill explicitly

Skill installation persists, but invocation is task-specific. Start each new
ticker task with `$stock-research-system`; do not rely on a previous chat to
carry the delivery contract forward.

Copy, paste, and edit this prompt:

```text
$stock-research-system

Run a full stock-research release for NASDAQ:MSFT as of today. Analyze the exact
listed security and use primary sources first. Deliver the verified 14-tab
native Google Sheet, a separate verified Driver Sheet if Business Drivers V2
is built, and a private Sites report with Executive Summary, Context, GTM &
Market, Leadership & Execution, Investment Memo, and Business Drivers when
available.

If every qualified stable valuation method is ineligible, use the research-only
publication path and withhold every target, recommendation, 2x verdict,
valuation entry ceiling, and actionable buy range. If Google Sheets or Sites is
unavailable, stop as blocked and tell me the exact resume action. Do not treat a
local workbook or preview as delivery.
```

For an ADR, dual listing, or multiple share classes, add the exchange, share
class, trading currency, and ADR ratio if known. The workflow must verify them;
your prompt is not accepted as evidence.

## 5. Confirm the delivery contract at startup

A healthy full run should state, before doing new research:

- the exact listed instrument being analyzed;
- whether an unfinished same-ticker run will be resumed;
- the expected main native Sheet;
- whether a separate Driver Sheet may be required; and
- the private Sites route that will be created in your own project.

If the response silently narrows the work to a text memo, restate that you want
the `full` workflow. Quick and technical-only modes are intentionally narrower
and should be used only when requested.

## 6. Review the final handoff

A completed valued release should provide:

- the investment decision and 2x verdict;
- whether the technical setup supports entry;
- links to the native main Sheet, conditional Driver Sheet, and private Site;
- the research and market-data as-of dates; and
- confirmation that all release gates passed.

A completed research-only release should lead with “research published;
investment decision withheld,” link the same delivery surfaces, state the exact
valuation unlock condition, and label technical levels monitoring-only.

An incomplete run should say which of the Site, main Sheet, and Driver Sheet
were actually created, name the failed gate, and give an exact resume action.
Continue the same task or explicitly ask a later task to discover and resume the
nonterminal same-ticker run.

## Common first-run problems

| Symptom | Meaning | Response |
|---|---|---|
| The skill is not recognized | It is not installed or Codex has not refreshed its skill catalog | Re-run validation and installation, then open a fresh task |
| A workbook exists but no Google Sheet exists | External Sheet creation or readback did not complete | Fix the Google permission and resume; do not upload manually as a substitute |
| A local Site preview exists but no private link exists | Sites deployment or privacy verification did not complete | Fix Sites access and resume the same run |
| The report has no recommendation | The run may be a valid research-only release | Read the eligibility reason and unlock condition; do not infer a target |
| The ticker maps to the wrong security | Instrument identity is ambiguous | Supply exchange/share-class context and require a fresh identity check |
| Research cannot access forecasts or peers | Required evidence may be licensed or unavailable | Provide lawful access or accept research-only; never backfill invented inputs |

## Deliberately narrower requests

You can explicitly request a quick screen or technical-only analysis. Those
modes do not promise the canonical packet, native Sheets, Sites deployment, or
full release gates and must not be described as a completed full release.
