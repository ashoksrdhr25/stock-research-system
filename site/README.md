# Stock Research Brief — Sites template

This is the zero-data Sites application for the public stock-research system. It renders a multi-view report at `/research/{TICKER}` only after the local publisher accepts a complete canonical research packet and verified spreadsheet evidence.

The repository intentionally contains:

- no company report snapshots;
- no Google Sheet identifiers or links;
- no deployment project identifier;
- no credentials, environment files, screenshots, or production registry entries.

The empty home page is a valid build state. Synthetic fixtures exercise the validators, publication modes, operating-driver contracts, and dormant V15 controlled-capital-claims valuation surface without becoming published reports.

## Local use

```bash
npm ci
npm run dev
```

No environment variables or external credentials are required to install, build, test, or preview the empty template.

Run the complete local checks with:

```bash
npm run validate:reports
npm test
npx tsc --noEmit
npm run lint
```

`npm test` performs a production build before running the data-contract and rendered-output suites.

## Add a validated report

The publisher is deliberately fail-closed. A normal `full` or `research_only` release requires the canonical research data, workbook writeback, workbook inspection evidence, the verified native-Sheet readback, and the final Google Sheet URL. Business Drivers V2 additionally requires its separately verified driver-model Sheet readback and URL.

```bash
npm run publish:report -- \
  --ticker SAMPLE \
  --mode full \
  --research-data /path/to/SAMPLE.research-data.json \
  --writeback /path/to/SAMPLE.writeback.json \
  --inspect /path/to/SAMPLE.inspect.ndjson \
  --sheet-readback /path/to/SAMPLE.sheet-readback.json \
  --sheet-url 'https://docs.google.com/spreadsheets/d/SHEET_ID/edit'
```

The command writes the validated snapshot, publication-mode entry, and generated registry import. It does not upload a workbook, create a Google Sheet, or deploy the site. Those remain explicit upstream and hosting steps.

For a Business Drivers V2 report, also provide:

```bash
--driver-sheet-readback /path/to/SAMPLE.driver-sheet-readback.json \
--driver-model-url 'https://docs.google.com/spreadsheets/d/DRIVER_ID/edit'
```

Packet 1.9 additionally binds `economicModelSha256`, `deliveryBindingSha256`, and `readbackSha256` into `audit.driverSheet`. The economic hash remains independent of the Google Sheet identity; the delivery hash changes when the verified provider readback or Sheet changes. Older Business Drivers V2 snapshots keep their original audit shape.

For `research_only`, also provide the frozen valuation-eligibility artifact required by the publisher. Do not use legacy mode to bypass a failed current run.

## Sites hosting

`.openai/hosting.json` starts without a `project_id`:

```json
{
  "d1": null,
  "r2": null
}
```

Create your own Sites project when you are ready to publish; its hosting flow will add your project identifier. Do not commit credentials or copy another deployment’s identifier into this template.

## Report views

Validated packets may expose:

- Executive Summary
- Context
- Business Drivers & Projections
- GTM & Market
- Leadership & Execution
- Investment Memo, including the full non-valuation evidence dossier when publication is research-only

## Public v2 coverage and optional distribution profile

Packet 1.9+ snapshots must carry a top-level `analysisCoverage` ledger with exactly these families: `financials`, `earnings_catalysts`, `balance_sheet`, `market_landscape`, `competition`, `game_theory`, `social_customer_evidence`, `business_drivers`, `gtm`, and `leadership`. Every family has exactly `status`, `materiality`, `rationale`, `sourceIds`, `knownOmissions`, and `readerImplication`. The publisher and release validator reject missing, extra, unsupported, or internally inconsistent coverage fields. Older research-only snapshots may show a visibly labeled UI inference, but that inference never satisfies the packet 1.9 publication gate.

A standalone single-ticker package may optionally pass `--site-presentation /path/to/site-presentation.json`. Use profile `single_ticker_distribution` and bind each download to a local `/downloads/<filename>` URL plus its lowercase SHA-256. The publisher verifies the actual file bytes under `public/downloads/` before adding a link. With no profile—or with the default `library` profile—the empty public template and multi-report library behave as before and expose no download controls.

V15 controlled-capital-claims support remains dormant until a packet satisfies its exact source, peer-set, share-count, capital-claim, hash, workbook, and publication gates.
