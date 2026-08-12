"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import type { ContextBridge, StockResearchSnapshot } from "../lib/report-types";
import { StatusPill } from "./report-visuals";
import { ReportModeSwitch } from "./report-mode-switch";

const contextSections = [
  ["context-opening", "The question"],
  ["context-eras", "Strategic eras"],
  ["context-capabilities", "Decision → capability"],
  ["context-machine", "Business machine"],
  ["context-power", "Power formation"],
  ["context-counterfactuals", "Counterfactuals"],
  ["context-current", "Current chapter"],
  ["context-bridge", "Underwriting bridge"],
] as const;

const unique = (items: string[]) => [...new Set(items.map((item) => item.trim()).filter(Boolean))];
const readableEnum = (value?: string) => value ? value.replaceAll("_", " ") : "Pending";

function SourceBadges({ ids }: { ids: string[] }) {
  if (!ids.length) return null;
  return <div className="context-source-badges" aria-label="Source IDs">{ids.map((id) => <span key={id}>{id}</span>)}</div>;
}

function ContextSectionHeader({ number, kicker, title, detail }: { number: string; kicker: string; title: string; detail?: string }) {
  return (
    <header className="context-section-header">
      <span>{number}</span>
      <div><small>{kicker}</small><h2>{title}</h2>{detail ? <p>{detail}</p> : null}</div>
    </header>
  );
}

function bridgeReadThrough(bridge: ContextBridge) {
  const action = bridge.status === "applied" ? "Applied" : bridge.status === "rejected" ? "Not applied" : "Awaiting validation";
  return `${action}: ${bridge.rationale || bridge.mechanism}`;
}

export function ContextReport({ report }: { report: StockResearchSnapshot }) {
  const context = report.contextMemo!;
  const isFullPolicy = report.publication.mode === "full";
  const isResearchOnly = report.publication.mode === "research_only";
  const isLegacy = report.publication.mode === "legacy";
  const claims = report.contextClaims || [];
  const bridges = report.contextBridges || [];
  const [activeSection, setActiveSection] = useState("context-opening");
  const eras = useMemo(() => [...context.eras].sort((a, b) => a.order - b.order), [context.eras]);
  const appliedBridges = bridges.filter((bridge) => bridge.status === "applied");
  const heldBridges = bridges.filter((bridge) => bridge.status !== "applied");
  const historyChanges = unique([
    ...(context.whatHistoryChanges || []),
    ...appliedBridges.map(bridgeReadThrough),
  ]).slice(0, 5);
  const historyDoesNotChange = unique([
    ...(context.whatHistoryDoesNotChange || []),
    ...heldBridges.filter((bridge) => bridge.status === "rejected").map(bridgeReadThrough),
    "Historical context does not set support, resistance, trend, wave count, stops, or any other technical price level.",
  ]).slice(0, 5);

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (visible?.target.id) setActiveSection(visible.target.id);
      },
      { rootMargin: "-15% 0px -68% 0px", threshold: [0.05, 0.2, 0.5] },
    );
    contextSections.forEach(([id]) => {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    });
    return () => observer.disconnect();
  }, []);

  return (
    <div className="research-site context-site">
      <header className="topbar">
        <Link className="site-mark" href="/" aria-label="Stock Research Brief library">
          <span>SR</span><strong>Stock Research Brief</strong>
        </Link>
        <div className="topbar-tools">
          <ReportModeSwitch report={report} view="context" />
          <div className="topbar-meta">
            <span>{report.identity.ticker}</span>
            {report.listedInstrument?.instrumentId ? <span>{report.listedInstrument.instrumentId}</span> : null}
            <span>Context {context.metadata.asOfDate || report.identity.analysisDate}</span>
            <span className={`publication-badge ${isFullPolicy ? "current" : isResearchOnly ? "research-only" : "legacy"}`}>{isFullPolicy ? "Current decision format" : isResearchOnly ? "Research only" : "Legacy archive"}</span>
            {report.links.googleSheet
              ? <a href={report.links.googleSheet} target="_blank" rel="noreferrer">Open audit sheet</a>
              : <span>Audit sheet pending</span>}
          </div>
        </div>
      </header>

      <div className="report-shell context-shell">
        <aside className="section-nav context-nav" aria-label="Context dossier sections">
          <div className="nav-context">
            <span className="ticker-chip">{report.identity.ticker}</span>
            <div><strong>{report.identity.company}</strong><span>{context.metadata.readingMinutes || 25} minute context dossier</span></div>
          </div>
          <nav>
            {contextSections.map(([id, label], index) => (
              <a href={`#${id}`} className={activeSection === id ? "active" : ""} key={id}>
                <span>{String(index + 1).padStart(2, "0")}</span>{label}
              </a>
            ))}
          </nav>
          <div className="nav-footer">
            <span className={`publication-badge ${isFullPolicy ? "current" : isResearchOnly ? "research-only" : "legacy"}`}>{isLegacy ? "Legacy / unqualified" : report.publication.policyVersion}</span>
            <StatusPill value={context.quality?.status || "source-backed"} />
            <small>{isFullPolicy ? "Causal history proposes underwriting implications. The investment workflow decides whether to apply them." : isResearchOnly ? "Causal history is published, while the investment rating and valuation remain unavailable." : "Archived methodology. Do not treat this dossier as current-policy evidence."}</small>
          </div>
        </aside>

        <main className="report-main context-main">
          <section id="context-opening" className="report-section context-opening">
            {isLegacy ? (
              <div className="legacy-report-banner" role="note">
                <strong>Legacy research snapshot</strong>
                <span>This dossier predates the controlled decision policy. It remains visible for historical reference but is excluded from current-policy evidence and counts.</span>
              </div>
            ) : null}
            {isFullPolicy ? (
              <div className="context-scope-banner" role="note">
                <strong>Operating context only</strong>
                <span>This view owns the causal business history, strategic constraints, and operating proof. The Investment Memo separately owns recommendation, valuation, and timing.</span>
              </div>
            ) : null}
            {isResearchOnly ? (
              <div className="context-scope-banner research-only-banner" role="note">
                <strong>Operating context published; valuation unavailable</strong>
                <span>This view owns the causal business history, strategic constraints, and operating proof. The research-only Investment Memo preserves the full evidence dossier and explains why no investment rating or target has been issued.</span>
              </div>
            ) : null}
            <div className="context-hero-grid">
              <div>
                <span className="context-kicker">Company context / {context.metadata.asOfDate || report.identity.analysisDate}</span>
                <h1>{report.identity.company}</h1>
                <p className="context-arc">{context.framing.oneSentenceArc}</p>
              </div>
              <div className="context-read-card">
                <span>Read before underwriting</span>
                <strong>{context.metadata.readingMinutes || 25} minutes</strong>
                <small>{context.metadata.horizon || report.decision.timeHorizon}</small>
              </div>
            </div>
            <div className="context-operating-handoff">
              <div className="context-operating-heading">
                <div><span className="eyebrow">From business machine to forecast</span><h2>Carry the operating proof forward</h2></div>
                <p>Context selects the causal drivers and failure modes. Business Drivers tests the operating path; the {isResearchOnly ? "research-only Investment Memo records the evidence and valuation boundary" : "Investment Memo decides what that evidence is worth"}.</p>
              </div>
              <div className="context-operating-status">
                <div>
                  <span>Driver integration</span>
                  <StatusPill value={readableEnum(report.businessDrivers?.decisionIntegration.status || "no driver model")} />
                  <small>{report.businessDrivers?.decisionIntegration.explanation || "No separate operating model is attached to this snapshot."}</small>
                </div>
                <div>
                  <span>Scope boundary</span>
                  <strong>Strategy → drivers → decision</strong>
                  <small>No recommendation, target, entry range, or technical signal is set in this view.</small>
                </div>
              </div>
              <div className="context-operating-actions">
                {report.businessDrivers ? <Link href={`/research/${report.identity.ticker}?view=drivers`}>Open Business Drivers →</Link> : null}
                <Link href={`/research/${report.identity.ticker}?view=investment`}>{isResearchOnly ? "Open Evidence & Risk Dossier" : "Open Investment Memo"} →</Link>
              </div>
            </div>
            <div className="context-central-question">
              <span>The central question</span>
              <h2>{context.framing.centralQuestion}</h2>
              <p>{context.framing.whyNow}</p>
            </div>
            {context.framing.readerPrerequisites.length ? (
              <div className="context-prerequisites">
                <strong>Reader map</strong>
                <ol>{context.framing.readerPrerequisites.map((item) => <li key={item}>{item}</li>)}</ol>
              </div>
            ) : null}
          </section>

          <section id="context-eras" className="report-section context-editorial-section">
            <ContextSectionHeader number="01" kicker="Causal history" title="The strategic eras" detail="Each transition starts with a constraint, follows the choice management made, and ends with the capability—or burden—that survived." />
            <div className="era-timeline">
              {eras.map((era) => (
                <article className="era-entry" key={era.id}>
                  <div className="era-marker"><span>{String(era.order).padStart(2, "0")}</span><i /></div>
                  <div className="era-copy">
                    <div className="era-heading"><div><small>{era.period}</small><h3>{era.title}</h3></div><SourceBadges ids={era.sourceIds} /></div>
                    <div className="causal-chain">
                      <div><span>Constraint</span><p>{era.tension}</p></div>
                      <div><span>Decision</span><p>{era.decision}</p></div>
                      <div><span>Consequence</span><p>{era.consequence}</p></div>
                      <div className="capability-node"><span>Capability built</span><p>{era.capabilityBuilt}</p></div>
                    </div>
                    <div className="era-legacy"><strong>Legacy today</strong><p>{era.legacyToday}</p><small>{era.investmentReadThrough}</small></div>
                    {era.narrativeBlocks.length ? (
                      <details className="context-narrative"><summary>Read the chapter</summary>
                        {era.narrativeBlocks.map((block, index) => (
                          <div className={`narrative-block ${block.kind}`} key={`${era.id}-${index}`}>
                            <span>{block.kind.replace("_", " ")}</span><p>{block.text}</p><SourceBadges ids={block.sourceIds} />
                          </div>
                        ))}
                      </details>
                    ) : null}
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section id="context-capabilities" className="report-section context-editorial-section">
            <ContextSectionHeader number="02" kicker="Path dependence" title="Decision → capability map" detail="The point of history is not chronology. It is to see which past choices still shape what the company can—and cannot—do now." />
            <div className="decision-capability-map">
              {eras.map((era) => (
                <article key={era.id}>
                  <div><span>{era.period}</span><strong>{era.decision}</strong></div>
                  <i aria-hidden="true">→</i>
                  <div className="capability-map-output"><span>Capability / burden</span><strong>{era.capabilityBuilt}</strong><p>{era.legacyToday}</p></div>
                </article>
              ))}
            </div>
          </section>

          <section id="context-machine" className="report-section context-editorial-section">
            <ContextSectionHeader number="03" kicker="How value compounds" title="The business machine" detail="A company is a set of reinforcing economic loops. This diagram separates the customer promise, value-chain position, monetization, cost burden, and reinvestment constraint." />
            {context.businessMachine.valueChainSteps?.length ? (
              <div className="value-chain" aria-label="Company value chain">
                {context.businessMachine.valueChainSteps.map((step, index) => (
                  <article key={`${step.stage}-${index}`}><span>{String(index + 1).padStart(2, "0")}</span><strong>{step.stage}</strong><p>{step.role}</p><small>{step.economics}</small><SourceBadges ids={step.sourceIds} /></article>
                ))}
              </div>
            ) : null}
            <div className="business-machine-grid">
              <article><span>Customer promise</span><strong>{context.businessMachine.customerPromise}</strong></article>
              <article><span>Value-chain position</span><strong>{context.businessMachine.valueChainPosition}</strong></article>
              <article><span>Revenue engine</span><strong>{context.businessMachine.revenueEngine}</strong></article>
              <article><span>Cost engine</span><strong>{context.businessMachine.costEngine}</strong></article>
              <article className="reinvestment-loop"><span>Reinvestment loop</span><strong>{context.businessMachine.reinvestmentLoop}</strong></article>
              <article className="machine-constraint"><span>Binding bottlenecks</span><ul>{context.businessMachine.bottlenecks.map((item) => <li key={item}>{item}</li>)}</ul></article>
            </div>
            <div className="stakeholder-strip"><strong>Incentives that keep the machine moving</strong>{context.businessMachine.stakeholderIncentives.map((item) => <span key={item}>{item}</span>)}<SourceBadges ids={context.businessMachine.sourceIds} /></div>
          </section>

          <section id="context-power" className="report-section context-editorial-section">
            <ContextSectionHeader number="04" kicker="Accumulation, not assertion" title="How power formed" detail="Durability is traced back to the era and mechanism that created it, with the erosion risk shown alongside the supporting evidence." />
            <div className="context-table-scroll" role="region" aria-label="Power accumulation matrix" tabIndex={0}>
              <table className="power-matrix">
                <thead><tr><th>Capability or constraint</th><th>Formed in</th><th>Mechanism</th><th>Evidence</th><th>Erosion risk</th><th>Confidence</th></tr></thead>
                <tbody>{context.powerFormation.map((row) => (
                  <tr key={row.id}><th>{row.capabilityOrConstraint}<SourceBadges ids={row.sourceIds} /></th><td>{row.formedInEra}</td><td>{row.mechanism}</td><td>{row.evidence}</td><td>{row.erosionRisk}</td><td><StatusPill value={row.confidence} /></td></tr>
                ))}</tbody>
              </table>
            </div>
          </section>

          <section id="context-counterfactuals" className="report-section context-editorial-section">
            <ContextSectionHeader number="05" kicker="What nearly broke" title="Mistakes and counterfactuals" detail="The most useful history preserves paths management rejected, crises it survived, and choices whose downside remains embedded in the current company." />
            <div className="counterfactual-grid">
              {context.mistakesAndCounterfactuals.map((row) => (
                <article key={row.id}>
                  <div className="counterfactual-heading"><span>{row.event}</span><StatusPill value={row.confidence} /></div>
                  <dl><div><dt>Actual choice</dt><dd>{row.actualChoice}</dd></div><div><dt>Alternative</dt><dd>{row.alternative}</dd></div><div><dt>Consequence</dt><dd>{row.consequence}</dd></div></dl>
                  <p><strong>Lesson now:</strong> {row.lesson}</p><SourceBadges ids={row.sourceIds} />
                </article>
              ))}
            </div>
          </section>

          <section id="context-current" className="report-section context-editorial-section">
            <ContextSectionHeader number="06" kicker="The present through the past" title={context.currentChapter.title || "The current chapter"} />
            <div className="current-chapter-grid">
              <article><span>What is genuinely new</span><p>{context.currentChapter.whatIsNew}</p></article>
              <article><span>What rhymes with history</span><p>{context.currentChapter.whatRhymes}</p></article>
              <article><span>Evidence window</span><p>{context.currentChapter.evidenceWindow}</p><StatusPill value={context.currentChapter.confidence} /><SourceBadges ids={context.currentChapter.sourceIds} /></article>
            </div>
            {context.unresolvedQuestions.length ? (
              <div className="unresolved-questions"><h3>Questions the story does not settle</h3>{context.unresolvedQuestions.map((row) => <article key={row.question}><strong>{row.question}</strong><p>{row.whyItMatters}</p><small>{row.reviewTrigger}</small><SourceBadges ids={row.sourceIds} /></article>)}</div>
            ) : null}
          </section>

          <section id="context-bridge" className="report-section context-editorial-section">
            <ContextSectionHeader number="07" kicker="Evidence-gated handoff" title="From history to underwriting" detail="Context can propose a model or memo implication. Only the public-equity workflow can mark it applied, and no narrative bridge can create a technical level." />
            <div className="history-impact-grid">
              <article className="history-changes"><span>What history changes</span><ol>{historyChanges.map((item) => <li key={item}>{item}</li>)}</ol></article>
              <article className="history-unchanged"><span>What history does not change</span><ol>{historyDoesNotChange.map((item) => <li key={item}>{item}</li>)}</ol></article>
            </div>
            <div className="bridge-ledger">
              {[...appliedBridges, ...heldBridges].map((bridge) => (
                <article key={bridge.bridgeId} className={bridge.status === "applied" ? "bridge-applied" : ""}>
                  <div><span>{bridge.bridgeId}</span><StatusPill value={bridge.status} /></div>
                  <strong>{bridge.destination} / {bridge.target}{bridge.scenario ? ` / ${bridge.scenario}` : ""}</strong>
                  <p>{bridge.mechanism}</p><small>{bridge.rationale}</small>
                  <dl><div><dt>Baseline</dt><dd>{String(bridge.baselineValue ?? "—")} {bridge.unit}</dd></div><div><dt>Proposed</dt><dd>{String(bridge.proposedValue ?? "—")} {bridge.unit}</dd></div></dl>
                </article>
              ))}
            </div>
            {claims.length ? (
              <details className="context-claims" open><summary>Claims, counterevidence, and falsifiers</summary>
                <div className="context-table-scroll" role="region" aria-label="Context claim ledger" tabIndex={0}><table><thead><tr><th>Claim</th><th>Evidence status</th><th>Counterevidence</th><th>Falsifier / review trigger</th><th>Sources</th></tr></thead>
                  <tbody>{claims.map((claim) => <tr key={claim.claimId}><th>{claim.claimId}<small>{claim.claim}</small></th><td><StatusPill value={claim.epistemicStatus} /><small>{claim.direction} / {claim.confidence}</small></td><td>{claim.counterEvidence}</td><td>{claim.falsifier}<small>{claim.reviewTrigger}</small></td><td><SourceBadges ids={claim.sourceIds} /><small>Primary: {claim.primarySourceIds.join(", ") || "none"}</small></td></tr>)}</tbody>
                </table></div>
              </details>
            ) : null}
            <footer className="context-footer">
              <p>Context packet dated {context.metadata.asOfDate || report.identity.analysisDate}. Historical claims remain labeled observed, inferred, or hypothesis.</p>
              <div>{report.businessDrivers ? <Link href={`/research/${report.identity.ticker}?view=drivers`}>Continue to business drivers →</Link> : null}<Link href={`/research/${report.identity.ticker}?view=investment`}>Continue to {isResearchOnly ? "the research conclusion" : "the investment memo"} →</Link></div>
            </footer>
          </section>
        </main>
      </div>
    </div>
  );
}
