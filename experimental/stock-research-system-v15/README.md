# Experimental V15 — do not install as stable

This directory is an **unqualified research candidate**. It is included for
inspection and reproducible mechanics testing only.

- It must not replace the stable package in `../../skill/`.
- The repository installer never selects this directory.
- Passing synthetic unit tests does not authorize promotion.
- Real, source-backed positive and negative qualification canaries are still
  required before any production promotion.
- Google Sheets and Sites delivery remains fail-closed: unavailable
  connectors, authentication, permissions, or verification stop a run rather
  than producing a false completion claim.

Automations must read `STATUS.json` and require both `promotionAuthorized` and
`mayReplaceStable` to be `true`. Both are deliberately `false` here.
