import type { StockResearchSnapshot } from "../lib/report-types";
import { StatusPill } from "./report-visuals";
import { AdditiveSectionHeader, EvidenceBadges, ResearchViewTopbar } from "./additive-report-shared";

const readable = (value: string) => value.replaceAll("_", " ");
const roleDateLabel = (basis: "effective" | "announcement" | "public_verification", date: string) => {
  if (basis === "announcement") return `Appointment announced ${date}`;
  if (basis === "public_verification") return `Publicly verified in role ${date}`;
  return `Role effective ${date}`;
};

export function LeadershipExecutionReport({ report }: { report: StockResearchSnapshot }) {
  const leadership = report.leadershipExecution!;
  const challenges = new Map(leadership.challenges.map((item) => [item.challengeId, item]));
  const proofPoints = new Map(leadership.proofPoints.map((item) => [item.proofPointId, item]));
  const monitoring = new Map(leadership.monitoring.map((item) => [item.itemId, item]));
  return (
    <div className="research-site additive-site leadership-site">
      <ResearchViewTopbar report={report} view="leadership" label="Leadership" />
      <main className="additive-main">
        <section className="additive-hero leadership-hero">
          <div><span className="eyebrow">Leadership and execution / {leadership.asOfDate}</span><h1>{leadership.headline}</h1><p>{leadership.summary}</p></div>
          <aside><span>Evidence boundary</span><strong>{leadership.evidenceBoundary}</strong><StatusPill value={leadership.dataQuality} /></aside>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="01" kicker="Current team" title="Mandates, not biographies" detail="The relevant question is what each executive owns now and whether prior evidence bears on that mandate." />
          <div className="executive-grid">{leadership.executives.map((executive) => <article key={executive.executiveId}><span>{executive.executiveId}</span><h3>{executive.name}</h3><strong>{executive.role}</strong><p>{executive.mandate}</p><small>{roleDateLabel(executive.roleDateBasis, executive.roleStartDate)}</small><EvidenceBadges ids={executive.sourceIds} /></article>)}</div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="02" kicker="Challenge map" title="What this team must execute" detail="Each challenge links company history, operating drivers, the GTM read, and the applied Investment Memo bridge." />
          <div className="leadership-challenge-grid">{leadership.challenges.map((challenge) => <article key={challenge.challengeId}><span>{challenge.challengeId}</span><h3>{challenge.label}</h3><p>{challenge.whyItMatters}</p><div><strong>Required capabilities</strong>{challenge.requiredCapabilities.map((item) => <small key={item}>{item}</small>)}</div><EvidenceBadges ids={[...challenge.contextClaimIds, ...challenge.businessDriverIds, ...challenge.gtmTakeawayIds, ...challenge.decisionBridgeIds]} /></article>)}</div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="03" kicker="Execution record" title="Actions, outcomes, and counterevidence" detail="Proof points remain tied to named executives and live challenges. Inference is labeled separately from reported outcomes." />
          <div className="proof-ledger">{leadership.proofPoints.map((proof) => <article key={proof.proofPointId}><header><span>{proof.period}</span><StatusPill value={proof.evidenceClass} /></header><div><small>Action</small><strong>{proof.action}</strong></div><div><small>Outcome</small><p>{proof.outcome}</p></div><div className="proof-counter"><small>Counterevidence</small><p>{proof.counterEvidence}</p></div><EvidenceBadges ids={[proof.proofPointId, ...proof.executiveIds, ...proof.challengeIds, ...proof.sourceIds]} /></article>)}</div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="04" kicker="Underwriting judgment" title="Is the team up to each challenge" detail="The read is challenge-specific. A strong record in one domain does not prove capability in another." />
          <div className="assessment-grid">{leadership.assessments.map((assessment) => { const challenge = challenges.get(assessment.challengeId)!; const monitor = monitoring.get(assessment.monitoringId)!; return <article key={assessment.challengeId}><header><div><span>{assessment.challengeId}</span><h3>{challenge.label}</h3></div><StatusPill value={readable(assessment.read)} /></header><p>{assessment.reasoning}</p><div className="assessment-proof-list"><span>Proof used</span>{assessment.proofPointIds.map((id) => <small key={id}>{id} · {proofPoints.get(id)!.outcome}</small>)}</div><div className="assessment-risk"><span>Execution risk</span><p>{assessment.risk}</p></div><div className="assessment-monitor"><span>Next proof</span><strong>{monitor.observable}</strong><p>{monitor.threshold}</p></div><small>{assessment.confidence} confidence</small></article>; })}</div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="05" kicker="Team design" title="Decision rights, succession, and incentives" />
          <div className="team-design-grid"><article><span>Decision rights</span><p>{leadership.teamDesign.decisionRights}</p></article><article><span>Succession depth</span><p>{leadership.teamDesign.successionDepth}</p></article><article><span>Incentive alignment</span><p>{leadership.teamDesign.incentiveAlignment}</p></article></div><EvidenceBadges ids={leadership.teamDesign.sourceIds} />
          <div className="additive-monitoring leadership-monitoring">{leadership.monitoring.map((item) => <article key={item.itemId}><span>{item.itemId}</span><strong>{item.observable}</strong><p>{item.threshold}</p><small>{item.executionReadThrough}</small><EvidenceBadges ids={item.sourceIds} /></article>)}</div>
        </section>
      </main>
    </div>
  );
}
