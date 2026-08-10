# ContextPacketV1

## Contents

1. Purpose and ownership
2. Required shape
3. Claim contract
4. Bridge contract
5. Source and evidence rules

## Purpose and ownership

`ContextPacketV1` is the machine-readable handoff from causal company history to downstream public-equity, workbook, and presentation workflows. It proposes implications but does not apply them.

## Required shape

```json
{
  "schemaVersion": "context-packet-v1",
  "metadata": {
    "ticker": "AMD",
    "company": "Advanced Micro Devices, Inc.",
    "asOfDate": "2026-07-10",
    "generatedAt": "ISO-8601 timestamp",
    "scope": "full",
    "readingMinutes": 25,
    "decisionQuestion": "...",
    "horizon": "12-18 months"
  },
  "framing": {
    "centralQuestion": "...",
    "oneSentenceArc": "...",
    "whyNow": "...",
    "readerPrerequisites": ["..."]
  },
  "eras": [],
  "businessMachine": {},
  "powerFormation": [],
  "mistakesAndCounterfactuals": [],
  "currentChapter": {},
  "unresolvedQuestions": [],
  "claims": [],
  "proposedBridges": [],
  "sources": [],
  "quality": {}
}
```

Use `scope: "full"` for normal dossiers and `scope: "limited_history"` when evidence or company age does not support a long narrative.

### Era

Require `id`, `order`, `period`, `title`, `tension`, `decision`, `consequence`, `capabilityBuilt`, `legacyToday`, `investmentReadThrough`, and `sourceIds`. Use `narrativeBlocks` with `{ "kind": "fact|interpretation|open_question", "text": "...", "sourceIds": [] }`.

### Business machine

Require `customerPromise`, `valueChainPosition`, `revenueEngine`, `costEngine`, `reinvestmentLoop`, `bottlenecks`, `stakeholderIncentives`, and `sourceIds`.

### Power formation, mistakes, and current chapter

- Power rows require `id`, `capabilityOrConstraint`, `formedInEra`, `mechanism`, `evidence`, `erosionRisk`, `sourceIds`, and `confidence`.
- Mistake/counterfactual rows require `id`, `event`, `actualChoice`, `alternative`, `consequence`, `lesson`, `sourceIds`, and `confidence`.
- `currentChapter` requires `title`, `whatIsNew`, `whatRhymes`, `evidenceWindow`, `sourceIds`, and `confidence`.

## Claim contract

Each atomic claim requires:

- `claimId`
- `claim`
- `class`: `structural_tailwind`, `company_capability`, `constraint`, `historical_analogue`, or `regime_change`
- `epistemicStatus`: `observed`, `inferred`, or `hypothesis`
- `direction`: `supports`, `challenges`, or `conditional`
- `horizon`
- `sourceIds`
- `primarySourceIds`
- `counterEvidence`
- `falsifier`
- `confidence`: `high`, `medium`, or `low`
- `reviewTrigger`

An `observed` decision-relevant claim should normally have a primary source. Any claim used by a proposed bridge must have at least one primary source.

## Bridge contract

Each bridge requires:

- `bridgeId`, `claimId`, and `destination`
- `target`
- `scenario` or `null`
- `baselineValue`, `proposedValue`, and `unit`
- `status`: only `supporting_only` or `proposed`
- `mechanism`, `rationale`, `confidence`, and `lastReviewed`
- `counterEvidence`, `falsifier`, and `doubleCountGroup`

Allowed model targets:

- `scenario_probability`
- `revenue_growth`
- `ebitda_margin`
- `ev_ebitda_multiple`
- `diluted_shares`
- `scenario_note`

Allowed memo targets:

- `thesis`
- `catalyst`
- `risk`
- `invalidation`
- `way_to_be_wrong`

Forbidden targets include every technical price, trend, momentum, volume, volatility, wave, stop, or chart field.

One bridge row must affect exactly one destination target. When one claim affects multiple targets, create separate rows and provide a shared `doubleCountGroup` plus an explicit non-duplication rationale.

## Source and evidence rules

Each source requires `id`, `date`, `type`, `name`, `url`, `period`, `use`, `confidence`, and `notes`. Source IDs must resolve everywhere they are used. Use only HTTPS URLs in published packets. Never include a transcript body, long quotation, local path, account identifier, or personal information.
