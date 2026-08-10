# Contributing

Contributions are welcome when they preserve the system's core rule: uncertain
evidence must reduce claims, not relax gates.

## Development setup

```bash
python3 scripts/validate-package.py --json
./scripts/test-package.sh
cd site
npm ci
npm run validate:reports
npm test
npx tsc --noEmit
npm run lint
```

The site registry intentionally starts empty. Tests must not depend on private
reports, live Google file IDs, or a deployed Sites project.

## Good contributions

- stronger source, chronology, identity, schema, workbook, or readback checks;
- deterministic calculations with explicit input and output contracts;
- accessibility, responsive-layout, or privacy improvements to the Site;
- clearer research-only explanations;
- new test fixtures that contain no private or licensed data; and
- documentation that makes blocked and unsupported cases easier to understand.

## New valuation lanes

A proposed lane belongs in `experimental/` until it has all of the following:

1. a versioned written contract with precise eligibility and failure reasons;
2. source requirements and a declared as-of chronology;
3. deterministic input normalization, calculation, serialization, and hashes;
4. an independent validator across canonical packet, workbook, native Sheet,
   Sites, and run manifest;
5. mechanics tests, mutation tests, and compatibility tests;
6. at least one real, source-backed positive canary and one real,
   source-backed ineligible canary; and
7. explicit review and promotion authorization.

Synthetic examples can test arithmetic. They cannot qualify a methodology or
replace the real-canary requirement.

## Pull-request checklist

- [ ] The installer still installs only the stable `skill/` plus the two
      reviewed companion skills, never `experimental/`.
- [ ] Stable and experimental behavior remain visibly separated.
- [ ] All package and Site tests pass.
- [ ] Deterministic outputs are unchanged, or the version and migration are
      explicit.
- [ ] New claims and calculations have source and validation coverage.
- [ ] No private URL, Google ID, Sites ID, credential, personal data, report
      data, or proprietary dataset is committed.
- [ ] Bundled third-party licenses and `THIRD_PARTY_NOTICES.md` remain intact.
- [ ] Research-only withholding still fails closed.
- [ ] Documentation and examples match the executable interface.

## Data and source policy

Fixtures must be fictional, public-domain, or sufficiently minimal to test a
contract without redistributing copyrighted or licensed content. Do not commit
full third-party articles, paid consensus datasets, private filings, user
holdings, or production exports. Link to public primary sources where possible
and store only the citation metadata needed for reproducibility.

## Style

- Prefer controlled schemas and reason codes over prose-only behavior.
- Round only for presentation; compare at full precision.
- Preserve stable IDs and immutable completed runs.
- Keep Context, operating drivers, valuation, technical evidence, and decision
  ownership separate.
- Add a failing test before fixing a correctness or integrity bug when
  practical.
