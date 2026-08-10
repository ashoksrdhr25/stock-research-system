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
- Investment Memo or research-only conclusion

V15 controlled-capital-claims support remains dormant until a packet satisfies its exact source, peer-set, share-count, capital-claim, hash, workbook, and publication gates.
