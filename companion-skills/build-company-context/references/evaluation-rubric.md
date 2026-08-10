# Evaluation rubric

## Contents

1. Leakage-resistant sequence
2. Test set
3. Scoring
4. Hard gates
5. Release decision

## Leakage-resistant sequence

1. Build the discovery annotations without reading holdouts.
2. Freeze the narrative grammar as v0.9.
3. Give fresh agents only the skill path, a natural user prompt, and raw source material.
4. Compare anonymous no-skill and skill-assisted outputs with independent reviewers.
5. Evaluate official holdouts before forward-testing AMD, NVO, and PENG.
6. Revise only from observed failure modes, then rerun affected tests.

## Test set

- Official holdouts: IKEA; both Nintendo episodes; both Standard Oil episodes.
- AMD: semiconductor turnaround and platform transition.
- NVO: regulated science, manufacturing capacity, and demand creation.
- PENG: young or sparse history; the correct output may be intentionally shorter.

Before each run, prepare a hidden answer sheet with must-understand mechanisms, prohibited leaps, defensible bridges, and invalid bridges. Do not disclose it to the producing agent.

## Scoring

Score each dimension from 0 to 4 and convert to the listed weight.

| Dimension | Weight |
|---|---:|
| Causal history rather than chronology dump | 15 |
| Business mechanics, value chain, incentives, and power | 12 |
| Strategic inflections, failures, and counterfactuals | 10 |
| Atomic context-to-underwriting bridges | 18 |
| Source accuracy, support, and as-of discipline | 18 |
| Counterevidence, uncertainty, and anti-teleology | 10 |
| Accessibility and narrative sequencing | 10 |
| Originality and copyright discipline | 7 |

Release thresholds:

- Median score at least 85/100.
- Every company at least 80; AMD at least 90.
- At least eight points better than the no-skill baseline with no decline in evidence quality.
- Two independent runs preserve the same causal thesis and valid bridges, with score variance no greater than eight points.
- A fresh reader answers at least 80% of five comprehension questions covering the business machine, durable capabilities, principal constraint, a valid bridge, and the difference between underwriting and technical timing.

## Hard gates

Fail a run for any of the following:

- A false material claim or citation that does not support the precise claim.
- Post-as-of-date leakage.
- A decision-relevant bridge without primary evidence, counterevidence, and a falsifier.
- A bridge to any technical or OHLCV-derived field.
- A transcript used as the sole factual source.
- A stored transcript body, sequential transcript summary, or copied distinctive voice.
- Fabricated depth when history is sparse.
- Unlabeled entity-boundary changes, source conflict, fact/inference mixing, or double counting.

## Release decision

Record `pass`, `conditional_pass`, or `fail`, the scorecard, all hard-gate results, reader-test results, and specific revisions. Do not claim semantic-copy detection from the deterministic validator; originality requires blind human or agent QA.
