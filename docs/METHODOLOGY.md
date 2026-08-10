# Methodology and caveats

## Research objective

The system is designed for source-backed, medium-term public-equity research,
not for automated trading or personalized portfolio advice. A full run asks:

- What is the exact listed security?
- How did the company and its business machine reach the current state?
- Who uses, buys, approves, and expands the product?
- Which operating drivers and constraints matter over the forecast horizon?
- What has management demonstrably executed, and what remains unproved?
- Does a qualified stable valuation method apply?
- What would prove or invalidate the thesis?
- Do independently calculated technical conditions support an entry now?

The answer is frozen as an as-of release. It is not continuously current unless
a new run is created.

## Evidence hierarchy

Use sources in this order where available:

1. regulator filings, exchange records, audited statements, and official legal
   instrument documents;
2. issuer earnings materials, transcripts, presentations, and product or
   governance disclosures;
3. named market-data or consensus observations with a frozen timestamp;
4. reputable independent industry, competitor, customer, or expert evidence;
5. clearly labeled social or anecdotal evidence for sentiment only.

Every material quantitative claim should resolve to a source ID, date, URL or
document reference, evidence type, and confidence. Publication date and period
covered are separate: a recent webpage can still describe stale economics.

Paid, licensed, login-restricted, or non-redistributable sources may be used
only when the operator has lawful access and the release stores permitted
citation metadata rather than republishing the dataset. If a required input is
unavailable, mark it missing.

## Listed-instrument identity

The workflow researches one exact traded vehicle. It verifies ticker, exchange,
share class, reporting entity, trading currency, and—when relevant—ADR ratio
and underlying ordinary share. Price, share count, dilution, technical data,
and decision prose must refer to the same instrument.

Ambiguous identity is a hard evidence problem. The system must not silently use
an ordinary share's fundamentals with an ADR's price, combine two share classes,
or substitute a similarly named security.

## Context and underwriting bridges

Context explains causal history and the operating machine. It can propose
thesis, risk, catalyst, and invalidation bridges for independent public-equity
review. It cannot directly change valuation, technical inputs, or the decision.

Numeric or model-changing Context proposals remain supporting-only or rejected
unless a versioned downstream contract explicitly accepts an exact, sourced
input. This protects the model from persuasive but non-reproducible narrative.

## Operating drivers

Business Drivers V2 is optional and archetype-aware. It considers five lenses:

- demand;
- capacity or fulfillment;
- product and adoption;
- deployment and margin; and
- unit economics.

Each lens is `modeled`, `not_applicable`, or `insufficient_disclosure`. The
workflow does not force SaaS metrics onto manufacturers, banks, biotechnology,
or commodity businesses. Every driver, KPI, scenario, sensitivity, and
monitoring threshold carries an evidence class such as reported, derived,
assumption, allocation, proxy, backsolve, or scenario.

An operating model affects valuation only through an exact reconciled handoff.
Otherwise it is published as supplemental analysis and cannot silently rewrite
the target or recommendation.

## Integrated investor views

GTM & Market separates users, champions, administrators, economic buyers, and
approval gatekeepers. It does not infer revenue mix from transaction volume or
customer quality from logo count.

Leadership & Execution is organized around thesis-critical operating
challenges. It distinguishes credentials from attributable results, includes
counterevidence, and avoids personality scoring. Announcement and public
verification dates are not rewritten as effective start dates.

The Executive Summary contains pointers to canonical facts. It cannot become a
second independently worded recommendation.

## Valuation and decision

Stable valuation is deterministic and eligibility-gated. The installed method
uses a source-forward or conservative reported-trend operating-income path, with
a strict issuer-adjusted exception when complete issuer reconciliations exist.
See [Valuation lanes](VALUATION_LANES.md).

When valuation qualifies, the decision label, 2x verdict, valuation entry
ceiling, and technical/valuation overlap are recomputed from full-precision
canonical values. Narrative can explain them but cannot choose a different
label.

When no stable method qualifies, research-only publication omits—not zeroes—
the scenarios, target, recommendation, 2x verdict, valuation entry ceiling, and
actionable range.

## Technical evidence

Technical posture, support, resistance, volatility, momentum, and technical
range come only from a frozen OHLCV series for the exact listed instrument.
Company history, valuation, management commentary, and desired position size
cannot alter those calculations.

A technical range is not automatically an actionable range. In a valued
release, the decision layer intersects it with the independent valuation
ceiling. In a research-only release, technical levels are monitoring-only.

Technical analysis can fail, market structure changes, and historical patterns
do not establish future returns.

## Important limitations

- Filings and issuer disclosures may be incomplete, delayed, internally
  inconsistent, or later restated.
- Consensus datasets differ in contributor coverage, definitions, horizon, and
  timestamp; an unlabeled estimate is not interchangeable with another.
- Relative valuation can transmit peer mispricing and fails when the peer set
  is not economically comparable.
- The stable operating-income method can be inappropriate for pre-profit,
  financial, asset-value, royalty, exploration, or liquidation-style cases.
- Share counts, convertibles, preferreds, warrants, earn-outs, and cross-holdings
  can make common-equity value highly state-dependent.
- FX, ADR ratios, taxes, leases, minority interests, regulation, and country
  risk may require specialist treatment beyond the installed lane.
- Social and review data are selected samples, not population incidence.
- Management assessment is constrained by public attribution and cannot reveal
  private decision quality.
- A model that passes its contract can still be economically wrong.
- A Site or Sheet link can expose research if the operator chooses unsafe
  sharing permissions.

## No investment advice

Outputs are general research artifacts. They do not account for your objectives,
risk tolerance, tax position, liquidity needs, portfolio concentration, legal
restrictions, or suitability. They are not an offer, solicitation, fiduciary
recommendation, or guarantee of performance. Consult qualified professionals
where appropriate.
