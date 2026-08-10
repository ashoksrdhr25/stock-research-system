import type { StockResearchSnapshot } from "../lib/report-types";
import { StatusPill } from "./report-visuals";
import { AdditiveSectionHeader, EvidenceBadges, ResearchViewTopbar } from "./additive-report-shared";

const readable = (value: string) => value.replaceAll("_", " ");

export function GtmMarketReport({ report }: { report: StockResearchSnapshot }) {
  const gtm = report.gtmMarket!;
  return (
    <div className="research-site additive-site gtm-site">
      <ResearchViewTopbar report={report} view="gtm" label="GTM & market" />
      <main className="additive-main">
        <section className="additive-hero">
          <div><span className="eyebrow">GTM and market / {gtm.asOfDate}</span><h1>{gtm.headline}</h1><p>{gtm.summary}</p></div>
          <aside><span>Evidence boundary</span><strong>{gtm.evidenceBoundary}</strong><StatusPill value={gtm.dataQuality} /></aside>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="01" kicker="Customer segmentation" title="The economic customer" detail="Customer segments separate the contract, buying motion, and economic profile." />
          <div className="gtm-card-grid">
            {gtm.customerSegments.map((segment) => <article key={segment.segmentId}>
              <div className="additive-card-heading"><span>{segment.segmentId}</span><h3>{segment.label}</h3></div>
              <p>{segment.definition}</p><dl><div><dt>Economics</dt><dd>{segment.economicProfile}</dd></div><div><dt>Buying motion</dt><dd>{segment.buyingMotion}</dd></div></dl>
              <ul>{segment.needs.map((need) => <li key={need}>{need}</li>)}</ul><EvidenceBadges ids={[...segment.contextClaimIds, ...segment.businessDriverIds, ...segment.sourceIds]} />
            </article>)}
          </div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="02" kicker="Users and buyers" title="Usage and purchase authority are different" detail="Users create adoption. Champions, admins, and budget owners determine whether usage becomes a durable account." />
          <div className="gtm-split-grid">
            <div><h3>User segments</h3>{gtm.userSegments.map((user) => <article key={user.userSegmentId}><div className="additive-card-heading"><span>{readable(user.influence)}</span><strong>{user.label}</strong></div><p>{user.jobToBeDone}</p><dl><div><dt>Adoption trigger</dt><dd>{user.adoptionTrigger}</dd></div><div><dt>Usage pattern</dt><dd>{user.usagePattern}</dd></div></dl><EvidenceBadges ids={[user.userSegmentId, ...user.sourceIds]} /></article>)}</div>
            <div><h3>Buyer profiles</h3>{gtm.buyerProfiles.map((buyer) => <article key={buyer.buyerId}><div className="additive-card-heading"><span>{buyer.budgetOwnership} budget</span><strong>{buyer.label}</strong></div><p>{buyer.role}</p><dl><div><dt>Approval path</dt><dd>{buyer.approvalPath}</dd></div><div><dt>Purchase criteria</dt><dd>{buyer.purchaseCriteria.join(" · ")}</dd></div><div><dt>Objections</dt><dd>{buyer.objections.join(" · ")}</dd></div></dl><EvidenceBadges ids={[buyer.buyerId, ...buyer.sourceIds]} /></article>)}</div>
          </div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="03" kicker="Route to revenue" title="The GTM motions" detail="Each motion traces an entry point through conversion, sales help, packaging, and a measurable outcome." />
          <div className="gtm-motion-flow">
            {gtm.motions.map((motion) => <article key={motion.motionId}>
              <header><span>{motion.motionId}</span><h3>{motion.label}</h3></header>
              <div><span>Entry</span><p>{motion.entryPoint}</p></div><i>→</i><div><span>Conversion</span><p>{motion.conversionPath}</p></div><i>→</i><div><span>Sales help</span><p>{motion.salesAssistance}</p></div><i>→</i><div><span>Success</span><p>{motion.successMeasure}</p></div>
              <footer><strong>Packaging:</strong> {motion.pricingPackaging}<EvidenceBadges ids={[...motion.businessDriverIds, ...motion.sourceIds]} /></footer>
            </article>)}
          </div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="04" kicker="Market research" title="Category size, structure, and alternatives" detail="Market size is published only when the evidence supports a reported or triangulated estimate." />
          <div className="market-research-grid">
            <article className="market-definition"><span>Category definition</span><h3>{gtm.marketResearch.categoryDefinition}</h3><StatusPill value={readable(gtm.marketResearch.sizingStatus)} /><EvidenceBadges ids={gtm.marketResearch.sourceIds} /></article>
            {gtm.marketResearch.sizing.map((item) => <article key={item.sizingId}><span>{item.label}</span><strong>{item.value.toLocaleString("en-US")} {item.unit}</strong><p>{item.period} · {item.method}</p><StatusPill value={item.evidenceClass} /><EvidenceBadges ids={item.sourceIds} /></article>)}
          </div>
          <div className="category-dynamics">{gtm.marketResearch.categoryDynamics.map((item) => <article key={item.dynamicId}><span>{item.dynamicId}</span><strong>{item.observation}</strong><p>{item.implication}</p><EvidenceBadges ids={item.sourceIds} /></article>)}</div>
          <div className="alternative-table" role="region" aria-label="Competitive alternatives" tabIndex={0}><table><thead><tr><th>Alternative</th><th>Why customers choose it</th><th>Company advantage</th><th>Company weakness</th><th>Monitor</th></tr></thead><tbody>{gtm.competitiveAlternatives.map((item) => <tr key={item.alternativeId}><th>{item.label}<small>{readable(item.type)}</small><EvidenceBadges ids={item.sourceIds} /></th><td>{item.whyChosen}</td><td>{item.companyAdvantage}</td><td>{item.companyWeakness}</td><td>{item.monitor}</td></tr>)}</tbody></table></div>
        </section>

        <section className="additive-section">
          <AdditiveSectionHeader number="05" kicker="Sentiment" title="What the sampled market is saying" detail="Sentiment is a directional input with a declared sample and limitations, not a substitute for customer or financial evidence." />
          <div className="sentiment-method"><div><span>Method</span><p>{gtm.sentiment.methodology}</p></div><div><span>Sample</span><p>{gtm.sentiment.sampleDescription}</p></div><div><span>Limits</span><p>{gtm.sentiment.limitations.join(" · ")}</p></div></div>
          <div className="sentiment-grid">{gtm.sentiment.observations.map((item) => <article key={item.signalId}><div><span>{item.channel} / {item.cohort}</span><StatusPill value={item.direction} /></div><p>{item.signal}</p><small>{item.weight} evidence weight</small><EvidenceBadges ids={item.sourceIds} /></article>)}</div>
        </section>

        <section className="additive-section additive-conclusion">
          <AdditiveSectionHeader number="06" kicker="Investment handoff" title="What the GTM evidence changes" />
          <div className="takeaway-grid">{gtm.integratedTakeaways.map((item) => <article key={item.takeawayId}><span>{item.takeawayId}</span><h3>{item.headline}</h3><p>{item.finding}</p><strong>{item.investmentImplication}</strong><EvidenceBadges ids={[...item.contextClaimIds, ...item.businessDriverIds, ...item.decisionBridgeIds, ...item.sourceIds]} /></article>)}</div>
          <div className="additive-monitoring">{gtm.monitoring.map((item) => <article key={item.itemId}><span>{item.itemId}</span><strong>{item.observable}</strong><p>{item.threshold}</p><small>{item.investmentImpact}</small></article>)}</div>
        </section>
      </main>
    </div>
  );
}
