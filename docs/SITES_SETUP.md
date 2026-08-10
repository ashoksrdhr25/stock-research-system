# Sites setup

The `site/` directory is an empty, privacy-safe report application. It ships
without report data, Google links, credentials, or a production project ID.
Each operator initializes and owns a separate Sites project.

## Install and validate locally

```bash
cd site
npm ci
npm run validate:reports
npm test
npx tsc --noEmit
npm run lint
```

Run a local preview when you need visual QA:

```bash
npm run dev
```

A successful local preview is not a deployment and must not be described as a
published research report.

## Initialize your Sites project

From a Codex task with Sites access, ask:

```text
Use the site template in this repository to initialize my own Sites project.
Keep the report registry empty, choose owner-only access, do not add sample
company data, and verify the privacy setting. Do not reuse any existing project
or identifier found outside this repository.
```

The template's hosting file begins in an uninitialized state. The publishing
workflow may add your own project metadata locally. Treat that metadata as
private configuration and do not commit it to a public fork.

After initialization, create the ignored delivery configuration from the
public example:

```bash
cp config/stock-research-delivery.example.json \
  config/stock-research-delivery.json
```

Run that command from the repository root. Ask Codex to add the returned Sites
project identity and base URL only to the local copy and to change
`sites.setupStatus` to `ready`. The public example deliberately contains
neither value.

The hosting file and empty registry skeleton are tracked so a fresh clone can
build. If you also maintain a public fork, prevent routine private deployment
changes from entering commits:

```bash
git update-index --skip-worktree \
  site/.openai/hosting.json \
  site/data/reports/index.ts \
  site/data/reports/publication-modes.json
```

This is convenience, not a security boundary. New report snapshots are ignored
by the root `.gitignore`, but inspect the full change set before every push. Use
`git update-index --no-skip-worktree` on those files before intentionally
updating the public template.

No environment variable or secret is required to build the empty template.
Authentication and project creation are handled by the Sites publishing
workflow available to Codex.

## Add a validated report

Normally `$stock-research-system` publishes the synchronized report after
native Sheet verification. For maintainers exercising the low-level renderer,
the interface is:

```bash
npm run publish:report -- \
  --ticker <TICKER> \
  --mode <MODE> \
  --research-data <CANONICAL-PACKET> \
  --writeback <WORKBOOK-WRITEBACK> \
  --inspect <WORKBOOK-INSPECTION> \
  --sheet-readback <VERIFIED-SHEET-READBACK> \
  --sheet-url <VERIFIED-NATIVE-SHEET-URL> \
  [--driver-sheet-readback <VERIFIED-DRIVER-SHEET-READBACK>] \
  [--driver-model-url <VERIFIED-DRIVER-SHEET-URL>] \
  [--valuation-eligibility <RESEARCH-ONLY-ELIGIBILITY-ARTIFACT>]
```

This command validates and stages a report in the local registry. It does not
waive canonical, workbook, Sheet-readback, privacy, deployment, or live-route
gates. Use `full` or `research_only` for `<MODE>`. The driver arguments are
required when Business Drivers V2 exists; the eligibility artifact is required
in `research_only` mode. Do not pass an
unverified Sheet URL or a packet from a different run.

After staging, run:

```bash
npm run validate:reports
npm test
npx tsc --noEmit
npm run lint
npm run build
```

Then use the Sites workflow in Codex to deploy and verify the live private
route. A full stock-research run should perform these steps through its release
coordinator rather than relying on a manual partial publication.

## Privacy checklist

- [ ] The project belongs to the current operator.
- [ ] Access is owner-only or intentionally restricted to named collaborators.
- [ ] The registry contains only reports the operator chose to publish.
- [ ] Each Google Sheet link has its own appropriate sharing policy.
- [ ] No credentials, local file paths, private source captures, or unpublished
      notes are present in the client bundle.
- [ ] An unauthenticated or unauthorized viewer cannot open the report.
- [ ] Mobile and desktop report views pass validation.
- [ ] The live route resolves to the exact staged snapshot hash.

## Failure behavior

Authentication, permission, quota, deployment, or live-verification failure
puts the research run in `blocked_external`. The run remains resumable from the
last completed state. Do not replace the private Sites deliverable with a
public host or a local HTML file unless you intentionally design a different,
separately documented distribution model.
