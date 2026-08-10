# Valuation lanes and research-only fallback

Valuation is a qualified policy decision, not a mandatory section that must be
filled for every ticker.

## Stable policy set

The stable installer contains three evidence paths within one controlled
18-month relative equity-value/operating-income construction.

### Source-forward ordinary path

This path requires a frozen 18-month revenue estimate and operating-margin
estimate with the same horizon and observation date. The input must be a
consensus median or a management range midpoint, with resolvable sources and
the required reported anchors.

It is preferred when all evidence requirements pass. Capacity announcements,
TAM, bookings, management aspiration, or a producer-selected multiple are not
substitutes for the required forward observations.

### Reported-trend ordinary path

When source-forward evidence is unavailable, the stable system may derive a
conservative continuation from true current and prior LTM revenue and operating
income covering comparable, non-overlapping periods.

The method constrains extreme trailing changes and retains only part of the
observed trend. It still requires a positive, usable reported operating-income
anchor. It is a fallback rule, not a claim that history will repeat.

### Issuer-adjusted reported-trend exception

If GAAP LTM operating income is unusable, this exception is available only when
the issuer publishes complete, same-definition reconciliations sufficient to
reconstruct both required adjusted LTM anchors. The producer cannot invent a
normalization, reverse a disliked charge, or mix definitions across periods.

## Fixed valued-release construction

When one stable path qualifies, it constructs bear, base, and bull scenarios at
a fixed 25%/50%/25% probability grid over an 18-month horizon. Scenario revenue,
operating margin, operating-income index, relative valuation factor, and
supported contingent dilution are deterministic.

The decision layer derives:

- `buy` only when evidence is complete, expected return is at least 15%, the
  base target is not below current price, and loss probability is at most 35%;
- `watch` when expected return is positive and the base target is not below
  current price but at least one buy condition is unmet; and
- `avoid` otherwise.

The 2x verdict is `credible` when the base target reaches 2x current price,
`bull_case_only` when only the bull target does, and `not_credible` otherwise.

The valuation entry ceiling is the most conservative of the price that
preserves a 15% expected return, the base target, and the price that preserves
the loss-probability limit. The actionable range is its intersection with the
separately calculated technical range. If they do not overlap, no actionable
range is manufactured.

These rules make two runs with the same frozen evidence reproducible. They do
not guarantee that the evidence, model family, or market is correct.

## Research-only fallback

If every stable path is deterministically ineligible, the workflow freezes an
eligibility artifact containing every failed attempt, reason code, source
binding, and the exact evidence that would unlock a later valued run.

The completed research-only release still requires:

- the canonical evidence and research packet;
- a formula-bearing audited 14-tab native Google Sheet;
- a separate verified Driver Sheet when Business Drivers V2 exists;
- all standard private Sites views;
- Sheet readbacks, Sites validation, deployment, privacy verification, hashes,
  and a complete run manifest.

It must not contain:

- valuation scenarios or targets;
- expected return or loss probability;
- a recommendation or investment vehicle;
- a 2x verdict;
- a valuation entry ceiling or actionable buy range; or
- technical levels presented as investment action.

Research-only addresses a methodology/evidence gap. Authentication, permission,
quota, or deployment failures instead stop the run as `blocked_external`.

## Experimental policy set

The repository includes, but does not install, experimental methods for
pre-profit capital-intensive common equity:

| Lane | Intended use | Status |
|---|---|---|
| Peer forward-gross-profit yield with net funding | Pre-profit, capital-intensive issuers with a simple supported capital structure and a predeclared comparable peer set | Unqualified experimental |
| Controlled capital-claims extension | The same archetype when subject and peers have source-complete convertible debt or preferred-equity claims | Unqualified experimental |

The controlled-claims extension uses symmetric subject/peer share and claim
ledgers, recognizes the holder's more valuable senior or conversion payoff,
and solves common-equity value piecewise without using the subject's current
price to set the target. It is designed to avoid double counting debt,
preferred claims, distributions, and dilution.

These mechanics have tests, but the experimental release has not satisfied its
real source-backed positive and ineligible canary requirements. Its status is
`unqualified`; promotion is not authorized; and it may not replace the stable
skill. Synthetic fixtures prove arithmetic only.

Do not copy an experimental method into `skill/`, bypass the installer, or
describe its output as a production recommendation. A future promotion requires
the qualification evidence and process in [Contributing](../CONTRIBUTING.md).

## Cases needing another method

The stable policy set is not a universal valuation library. Banks and insurers
often require balance-sheet and regulatory-capital methods; REITs may require
FFO/NAV; development-stage biotechnology may require probability-adjusted
clinical value; commodity producers may require reserve and cycle assumptions;
and holding companies may require sum-of-the-parts or cross-holding analysis.

Until a suitable method is explicitly contracted, tested, and qualified, those
cases should remain research-only rather than being forced through an ordinary
operating-income lane.
