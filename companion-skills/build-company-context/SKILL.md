---
name: build-company-context
description: Build source-backed, context-first company histories and structured proposed underwriting bridges. Use for requests such as Acquired-style deep dives, founder-to-present histories, strategic-era narratives, business-machine explainers, company prehistory, moat formation, or contextualization before public-equity analysis. Do not use for quick screens, earnings-only updates, technical analysis, trade construction, valuation-only work, position sizing, or website implementation.
---

# Build Company Context

Produce an original causal history that helps an intelligent reader understand how a company became its present business. End with auditable proposed implications; never let narrative prose silently rewrite a model or technical setup.

Method version: v1.0 validated release (2026-07-10). The discovery grammar was frozen as v0.9 before official holdouts were opened; holdouts validated the method but did not contribute rules.

## Required references

Read these files before substantive work:

- `references/narrative-grammar.md` for sequencing, archetype variants, and anti-patterns.
- `references/context-packet-v1.md` for the output contract and bridge rules.
- `references/corpus-map.md` only when auditing the method's provenance or extending the corpus.
- `references/evaluation-rubric.md` when validating, forward-testing, or revising this skill.

## Boundaries

- Own company prehistory, causal eras, business-machine explanation, capability formation, failures, counterfactuals, the present chapter, atomic context claims, and proposed underwriting bridges.
- Leave valuation, recommendation, scenario application, technical levels, position sizing, workbook editing, site rendering, and deployment to their owning workflows.
- Emit only `supporting_only` or `proposed` bridges. Never emit `applied` or `rejected`.
- Never target support, resistance, trend, moving averages, RSI, volume, wave counts, stop levels, or any other OHLCV-derived field.
- Treat transcripts, biographies, and retrospective histories as discovery material. Revalidate decision-relevant facts with primary or near-primary sources.

## Workflow

1. **Define the reader and decision.** Record the ticker or company, as-of date, reader prerequisites, decision question, horizon, and whether the history is full or limited by evidence.
2. **Build the evidence ledger.** Prefer filings, company archives, regulatory records, patents or technical papers, official interviews, and contemporaneous primary material. Label each source by type, date, confidence, and claims supported.
3. **Frame one central tension.** State the present-day paradox or question and a provisional one-sentence causal arc. Avoid generic greatness, inevitability, and founder mythology.
4. **Rewind only as far as causally useful.** Include founder formation, predecessor institutions, enabling technology, regulation, geography, or industry structure only when it explains a later decision or capability.
5. **Build causal eras.** For each era, identify the binding constraint, strategic choice, immediate consequence, capability or liability created, and what survives today. Use chronology as scaffolding, not as the thesis.
6. **Insert explainers just in time.** Explain technology, regulation, accounting, or industry mechanics immediately before the narrative depends on them.
7. **Explain the business machine.** Map the customer promise, value chain, revenue engine, cost engine, reinvestment loop, bottlenecks, incentives, and who captures economics.
8. **Show how power accumulated.** Connect durable advantages and constraints to specific historical choices. Include erosion risks, failed bets, near-death moments, and plausible counterfactuals.
9. **Name the current chapter.** Separate what is genuinely new from what resembles an earlier regime. Identify the evidence window and unresolved questions.
10. **Atomize claims.** Classify every decision-relevant claim as `observed`, `inferred`, or `hypothesis`; attach sources, counterevidence, a falsifier, confidence, and a review trigger.
11. **Propose bridges.** Map a claim to exactly one memo or model target, explain the mechanism, preserve baseline and proposed values, and identify double-counting when one claim touches multiple targets.
12. **Draft in an original editorial voice.** Use narrative momentum, concrete comparisons, and selective detail without copying a source's diction, branded sections, jokes, or page design.
13. **Validate.** Run `scripts/validate_context_packet.py` against the JSON packet, resolve all failures, and inspect the memo for unsupported certainty, hindsight bias, excess trivia, and copied phrasing.

## Output sequence

Write two sibling artifacts:

1. `{TICKER}_Context_{DATE}.context-data.json` conforming to `ContextPacketV1`.
2. `{TICKER}_Context_{DATE}.md` rendered from that packet for human review.

The memo should normally follow this spine:

1. The one big question
2. Before the company existed
3. Four to seven causal eras
4. How the machine works
5. How capabilities and constraints accumulated
6. Mistakes, near misses, and counterfactuals
7. The current chapter
8. What history may change in underwriting
9. What history does not change
10. Sources, disputes, and unresolved questions

## Source and originality rules

- Store URLs, source metadata, and original abstractions; never store transcript bodies or sequential transcript summaries.
- Do not retain direct quotes unless uniquely necessary. Keep any excerpt short, attributed, and within applicable source limits.
- Never use an Acquired transcript as the sole factual support for a claim or bridge.
- Distinguish fact, management claim, inference, hypothesis, model output, and judgment.
- Preserve corrections, source conflicts, uncertainty, entity-boundary changes, and as-of discipline.
- Shorten the history when evidence is sparse. Do not invent a heroic origin story to satisfy the format.

## Handoffs

- Hand proposed bridges to the public-equity workflow for independent validation and application.
- Hand structured context data to the spreadsheet workflow for an auditable Context Bridge sheet.
- Hand the memo and packet to Sites or another presentation workflow only after validation.
- Keep technical analysis independent even when historical context changes conviction or willingness to act on a valid setup.

## Validation command

```bash
python3 scripts/validate_context_packet.py /absolute/path/to/TICKER_Context_DATE.context-data.json
```
