# Bundled companion skills

The stable `stock-research-system` skill invokes these two sibling skills during
a full run:

- `build-company-context` creates and validates the causal company-history
  packet before the investment workflow reviews any proposed bridge.
- `no-ai-slop` performs the final editorial pass without changing sourced
  facts, identifiers, formulas, or numeric values.

Install both directories beside `stock-research-system` in the same Codex
skills directory. They are runtime dependencies, not optional examples.

`build-company-context` is distributed as part of this repository. The
`no-ai-slop` runtime subset is redistributed under its original MIT license;
see its `LICENSE` and `UPSTREAM.md` files.

Public-equity analysis, Google Sheets, and Sites are external Codex workflows
or authenticated connectors. They are not vendored here and still need to be
available in the operator's Codex environment.
