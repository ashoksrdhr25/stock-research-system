# Integrated Investor Views Contract V1

## Purpose

Packet version `1.5+` adds three synchronized reader views:

- `gtmMarket` — who uses, champions, buys, approves, and expands the product; how the company reaches each segment; what the market and customer evidence actually show.
- `leadershipExecution` — whether the current team has demonstrated the capabilities required by the operating plan.
- `executiveSummary` — a low-load index into the canonical decision and the strongest cross-view evidence. It is not a second memo or a second recommendation.

Older completed packets remain valid. Packet V1.5 through V1.8 keeps the
historical all-or-none rule: if one V1 view is present, all three must be
present. Packet V1.9 changes only the completeness boundary:
`executiveSummary` is always required, while rich `gtmMarket` and
`leadershipExecution` objects are required independently when their
`analysisCoverage` status is `complete` or `partial_with_explicit_gaps`, may be
present or absent for `insufficient_disclosure`, and must be absent for
`not_applicable`. The private Site still exposes the GTM and Leadership routes
in every V1.9 release; when a rich object is absent, the route renders the
canonical coverage-gap disposition rather than fabricated analysis.

## Shared rules

1. Use one research date across all three views.
2. Resolve every referenced `sourceIds`, Context claim, Business Driver,
   Context bridge, GTM takeaway, leadership challenge, and monitoring
   reference. In V1.9 the corresponding summary ID list is empty when a rich
   GTM or Leadership object is absent.
3. Mark missing issuer disclosure as missing. Do not convert inferred buyer titles, segment economics, CAC, conversion, win rates, retention, or market size into reported facts.
4. Each material takeaway must say what it changes in the investment case and what would confirm or weaken it.
5. Keep numerical recommendation fields in `decision` only. Renderers resolve them by path.
6. Every release `checks[]` row must be `OK`; unresolved evidence is reflected in `dataQuality` and `evidenceBoundary`, not a waived check.

For packet V1.6 research-only releases, Executive Summary uses the validator's
research-only pointer set. It resolves the withheld decision status, current
price, technical monitoring posture/range, and valuation-ineligibility reason.
It cannot invent or substitute a recommendation path that is absent from the
canonical packet.

## `gtmMarket`

Required sections:

- customer segments;
- user segments and jobs to be done;
- buyer and approval profiles;
- land, conversion, expansion, partner, migration, or enterprise motions;
- market definition and carefully labeled sizing status;
- direct, suite, internal-build, and status-quo alternatives where relevant;
- sentiment methodology, sample description, limitations, and observations;
- integrated takeaways, monitoring, and release checks.

### Segmentation discipline

Separate these roles even when one person can occupy more than one:

- user;
- champion;
- administrator;
- decision influencer;
- economic buyer;
- security, legal, procurement, or finance gatekeeper.

Do not use transaction volume as a revenue-mix proxy. Do not treat total customer count as customer quality. Identify the cohort or motion that carries economic value and the evidence boundary around it.

### Market sizing

Use one of:

- `reported` — a directly sourced market estimate;
- `triangulated` — a transparent estimate with non-overlapping components and explicit uncertainty;
- `not_estimated` — the available category definitions overlap or lack enough evidence.

Company-defined TAM may describe strategic scope, but it is not an independent valuation anchor.

### Sentiment

Sentiment is an issue-discovery layer, not a vote. State:

- channels and cohorts sampled;
- the sampling window;
- self-selection, moderation, role, geography, and survivorship limits;
- whether the evidence is customer, administrator, partner, seller, employee, or investor commentary;
- the official operating evidence that confirms or contradicts the signal.

Never infer incidence, churn, demand, or market share from voluntary reviews or social posts alone.

## `leadershipExecution`

Required sections:

- current executives and explicit mandates;
- the execution challenges that matter to the operating and investment case;
- attributed proof points with period, action, outcome, evidence class, and counterevidence;
- exactly one assessment per challenge;
- team design: decision rights, succession depth, and incentive alignment;
- monitoring and release checks.

### Assessment discipline

Use these controlled reads:

- `proven` — repeated, attributable execution on a substantially similar challenge;
- `credible_but_unproven` — relevant capability or prior success, but insufficient attributable evidence in the current role;
- `mixed` — meaningful success and failure evidence coexist;
- `unproven` — little attributable evidence;
- `concern` — current evidence indicates a material capability, coordination, governance, or alignment problem.

Separate résumé quality from company-level execution. A new hire's prior record can establish fit, not current outcome. Treat founder control, board independence, turnover, succession, and incentives as evidence—not personality judgments.

Each executive record carries `roleStartDate` plus a required `roleDateBasis`:

- `effective` — the sourced date the executive assumed the role;
- `announcement` — the sourced appointment or promotion announcement date when the effective date is not disclosed;
- `public_verification` — the first bounded date on which a current issuer-controlled source verifies the person in role when neither an effective nor announcement date is available.

Render the basis explicitly. Never display an announcement or public-verification date as “in role since,” and do not infer an effective date from a current roster.

## `executiveSummary`

The structured summary contains only:

- the seven allowed `/decision/...` field paths;
- selected Context claim IDs;
- selected Business Driver takeaway IDs;
- selected GTM takeaway IDs, empty when `gtmMarket` is absent;
- selected leadership challenge IDs, empty when `leadershipExecution` is
  absent;
- watch references into monitoring surfaces that exist. The list may be empty
  only when no Business Driver, GTM, or Leadership monitor exists.

Select no more than two IDs from each evidence dimension and no more than three
watch references. The seven controlled decision paths remain complete; the
renderer decides how compactly to present them.

Forbidden fields include duplicated prices, recommendation labels, prose thesis, prose risks, setup rows, or renderer-authored numerical claims. The Sites renderer resolves current decision values and source-backed referenced text at render time.

The reader layout should answer, in order:

1. What is the call?
2. Why does the opportunity exist?
3. What must go right across business drivers, GTM, and execution?
4. What is the strongest countercase?
5. What is the next observable proof point?

Keep the page to one screenful where practical. Prefer a few connected claims over a compressed copy of every tab.

## Release gates

- packet normalization and `validate_integrated_views()` pass;
- no unresolved cross-view IDs;
- no duplicate decision values in `executiveSummary`;
- every leadership challenge has exactly one assessment and one monitoring link;
- sentiment methodology and limitations are nonblank;
- V1.5 through V1.8 render the all-or-none trio from the same canonical packet
  and decision;
- V1.9 exact-binds Executive Summary and each present GTM or Leadership object,
  preserves absence, and renders matching coverage-gap routes;
- the editorial pass removes generic transitions, repeated conclusions, and unsupported precision without weakening caveats.
