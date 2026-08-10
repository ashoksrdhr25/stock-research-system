"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import type { BusinessDriversModelV2, StockResearchSnapshot } from "../lib/report-types";
import { StatusPill } from "./report-visuals";
import { ReportModeSwitch } from "./report-mode-switch";

const sections = [
  ["drivers-overview", "Model frame"],
  ["drivers-modules", "Operating modules"],
  ["drivers-kpis", "KPI stack"],
  ["drivers-forecast", "Forecast"],
  ["drivers-scenarios", "Cases & sensitivities"],
  ["drivers-holdout", "Forecast evidence"],
  ["drivers-monitoring", "Investment handoff"],
] as const;

const readable = (value: string) => value.replaceAll("_", " ");

export function formatDriverMetric(value: number, unit: string) {
  if (!Number.isFinite(value)) return "Pending";
  const normalized = unit.trim().toLowerCase();
  if (normalized === "%" || normalized === "percent" || normalized === "ratio_pct") {
    return `${(value * 100).toLocaleString("en-US", { maximumFractionDigits: 1 })}%`;
  }
  if (normalized === "x") return `${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}x`;
  if (normalized.includes("month")) return `${value.toLocaleString("en-US", { maximumFractionDigits: 1 })} months`;
  if (["$mm", "usd mm", "usd_millions"].includes(normalized)) {
    return `$${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}mm`;
  }
  if (["$bn", "usd bn", "usd_billions"].includes(normalized)) {
    return `$${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}bn`;
  }
  if (["$k", "usd k", "usd_thousands"].includes(normalized)) {
    return `$${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}k`;
  }
  if (normalized === "$" || normalized === "usd") {
    return `$${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}`;
  }
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}${unit ? ` ${unit}` : ""}`;
}

function ReferenceBadges({ label, ids }: { label: string; ids: string[] }) {
  if (!ids.length) return null;
  return <div className="driver-reference-row"><span>{label}</span><div>{ids.map((id) => <code key={id}>{id}</code>)}</div></div>;
}

function SectionHeader({ number, kicker, title, detail }: { number: string; kicker: string; title: string; detail: string }) {
  return (
    <header className="context-section-header drivers-section-header">
      <span>{number}</span>
      <div><small>{kicker}</small><h2>{title}</h2><p>{detail}</p></div>
    </header>
  );
}

function HoldoutSummary({ model }: { model: BusinessDriversModelV2 }) {
  const holdout = model.holdout;
  if (["prospective_pending", "not_applicable"].includes(holdout.disposition)) {
    return (
      <div className="drivers-model-banner">
        <div><span>Holdout disposition</span><strong>{readable(holdout.disposition)}</strong></div>
        <p>{holdout.validationClaim}</p>
        {holdout.caveats.length ? <small>{holdout.caveats.join(" ")}</small> : null}
      </div>
    );
  }
  return (
    <>
      <div className="drivers-headline-metrics">
        <article><span>Total forecast error</span><strong>{formatDriverMetric(holdout.metrics?.totalErrorPct ?? Number.NaN, "%")}</strong><small>Aggregate accuracy</small></article>
        <article><span>Component WAPE</span><strong>{formatDriverMetric(holdout.metrics?.componentWape ?? Number.NaN, "%")}</strong><small>Mix-aware accuracy</small></article>
        <article><span>Offsetting-error gap</span><strong>{formatDriverMetric(holdout.metrics?.offsettingErrorGap ?? Number.NaN, "%")}</strong><small>Component error hidden by the total</small></article>
        <article><span>Vintage strength</span><strong>{readable(holdout.disposition)}</strong><small>{holdout.vintageId}</small></article>
      </div>
      <div className="context-table-scroll drivers-table" role="region" aria-label="Forecast holdout" tabIndex={0}>
        <table>
          <thead><tr><th>Metric</th><th>Forecast</th><th>Actual</th><th>Error</th><th>Sources</th></tr></thead>
          <tbody>{holdout.rows.map((row) => (
            <tr key={row.metricId}>
              <th>{row.label}<code>{row.metricId}</code></th>
              <td>{formatDriverMetric(row.forecast, holdout.unit || "")}</td>
              <td>{formatDriverMetric(row.actual, holdout.unit || "")}</td>
              <td>{formatDriverMetric(row.errorPct, "%")}</td>
              <td>{[...row.forecastSourceIds, ...row.actualSourceIds].join(" · ")}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <p className="drivers-summary"><strong>{holdout.validationClaim}</strong> {holdout.caveats.join(" ")}</p>
    </>
  );
}

export function BusinessDriversReportV2({ report, model }: { report: StockResearchSnapshot; model: BusinessDriversModelV2 }) {
  const contextHref = `/research/${report.identity.ticker}${report.executiveSummary ? "?view=context" : ""}`;
  const [activeSection, setActiveSection] = useState("drivers-overview");
  const modeledModules = model.modules.filter((module) => module.status === "modeled");

  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (visible?.target.id) setActiveSection(visible.target.id);
      },
      { rootMargin: "-15% 0px -68% 0px", threshold: [0.05, 0.2, 0.5] },
    );
    sections.forEach(([id]) => {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    });
    return () => observer.disconnect();
  }, []);

  return (
    <div className="research-site context-site drivers-site">
      <header className="topbar">
        <Link className="site-mark" href="/" aria-label="Stock Research Brief library"><span>SR</span><strong>Stock Research Brief</strong></Link>
        <div className="topbar-tools">
          <ReportModeSwitch report={report} view="drivers" />
          <div className="topbar-meta">
            <span>{report.identity.ticker}</span>
            <span>Drivers {model.modelAsOfDate}</span>
            <span className="publication-badge current">{model.decisionIntegration.status === "reconciled_input" ? "Reconciled input" : "Supplemental model"}</span>
            {report.links.driverModel ? <a href={report.links.driverModel} target="_blank" rel="noreferrer">Open driver model</a> : null}
          </div>
        </div>
      </header>

      <div className="report-shell context-shell">
        <aside className="section-nav context-nav" aria-label="Business drivers sections">
          <div className="nav-context">
            <span className="ticker-chip">{report.identity.ticker}</span>
            <div><strong>Business drivers</strong><span>{model.forecastPeriods[0]}–{model.forecastPeriods.at(-1)}</span></div>
          </div>
          <nav>{sections.map(([id, label], index) => (
            <a href={`#${id}`} className={activeSection === id ? "active" : ""} key={id}><span>{String(index + 1).padStart(2, "0")}</span>{label}</a>
          ))}</nav>
          <div className="nav-footer">
            <StatusPill value={model.dataQuality} />
            <small>{model.evidenceBoundary}</small>
          </div>
        </aside>

        <main className="report-main context-main drivers-main">
          <section id="drivers-overview" className="report-section drivers-opening">
            <div className="drivers-model-banner" role="note">
              <div><span>Decision integration</span><strong>{readable(model.decisionIntegration.status)}</strong></div>
              <p>{model.decisionIntegration.explanation}</p>
              <small>{model.decisionIntegration.nextAction}</small>
            </div>
            <div className="drivers-hero">
              <div><span className="context-kicker">Business drivers &amp; projections / {model.modelAsOfDate}</span><h1>{report.identity.company}</h1><p className="context-arc">{model.headline}</p></div>
              <div className="drivers-status-card"><span>Model status</span><strong>{model.modelStatus}</strong><small>{readable(model.archetype.primary)}</small><StatusPill value={model.dataQuality} /></div>
            </div>
            <p className="drivers-summary">{model.summary}</p>
            <div className="drivers-headline-metrics">
              {model.investmentHandoff.headlineMetrics.map((metric) => (
                <article key={metric.metricId}><span>{metric.label}</span><strong>{formatDriverMetric(metric.value, metric.unit)}</strong><small>{metric.period} · {metric.interpretation}</small></article>
              ))}
            </div>
            <div className="cross-lens-flow" aria-label="How the three report views inform one another">
              <Link href={contextHref}><span>01 · Context</span><strong>Why the driver exists</strong><small>Capabilities, constraints and regime changes</small></Link>
              <i aria-hidden="true">→</i>
              <div><span>02 · Drivers</span><strong>What must be true</strong><small>Operating mechanics, evidence and sensitivities</small></div>
              <i aria-hidden="true">→</i>
              <Link href={`/research/${report.identity.ticker}?view=investment`}><span>03 · {report.publication.mode === "research_only" ? "Conclusion" : "Investment"}</span><strong>{report.publication.mode === "research_only" ? "Why valuation is unavailable" : "What changes the action"}</strong><small>{report.publication.mode === "research_only" ? "Policy boundary, evidence and next review" : "Valuation inputs, triggers and falsifiers"}</small></Link>
            </div>
            <div className="drivers-evidence-boundary"><strong>Evidence boundary</strong><p>{model.evidenceBoundary}</p><code>{model.modelSha256}</code></div>
          </section>

          <section id="drivers-modules" className="report-section context-editorial-section">
            <SectionHeader number="01" kicker="Operating architecture" title="Each material lens has an explicit disposition" detail="A missing disclosure stays visible; it is not replaced with a software-style KPI or an invented assumption." />
            <div className="driver-architecture-grid">
              {model.modules.map((module, index) => (
                <article key={module.moduleId}>
                  <div className="driver-card-heading"><span>{String(index + 1).padStart(2, "0")} · {readable(module.lens)}</span><StatusPill value={module.status} /></div>
                  <h3>{module.label}</h3><p>{module.rationale}</p>
                  <ReferenceBadges label="Drivers" ids={module.driverIds} /><ReferenceBadges label="KPIs" ids={module.kpiIds} /><ReferenceBadges label="Sources" ids={module.sourceIds} />
                </article>
              ))}
            </div>
            <div className="driver-architecture-grid">
              {model.drivers.map((driver) => (
                <article key={driver.driverId}>
                  <div className="driver-card-heading"><span>{driver.driverId}</span><StatusPill value={driver.evidenceClass} /></div>
                  <h3>{driver.label}</h3><p>{driver.mechanism}</p>
                  <dl><div><dt>Base case</dt><dd>{driver.baseAssumption}</dd></div><div><dt>Sensitivity</dt><dd>{driver.sensitivity}</dd></div><div><dt>Investment implication</dt><dd>{driver.investmentImplication}</dd></div></dl>
                  <ReferenceBadges label="Context" ids={driver.contextClaimIds} /><ReferenceBadges label="Investment" ids={driver.decisionBridgeIds} />
                </article>
              ))}
            </div>
          </section>

          <section id="drivers-kpis" className="report-section context-editorial-section">
            <SectionHeader number="02" kicker="Operating evidence" title="KPIs follow the business model" detail={`${modeledModules.length} modeled module${modeledModules.length === 1 ? "" : "s"}; definitions and evidence classes remain visible.`} />
            <div className="context-table-scroll drivers-table driver-kpi-table" role="region" aria-label="Operating KPIs" tabIndex={0}>
              <table><thead><tr><th>KPI</th><th>Module</th><th>Period</th><th>Value</th><th>Formula / definition</th><th>Read-through</th></tr></thead>
                <tbody>{model.kpis.map((metric) => (
                  <tr key={metric.metricId}><th>{metric.label}<small>{metric.evidenceClass}</small><code>{metric.metricId}</code></th><td>{metric.moduleId}</td><td>{metric.period}</td><td>{formatDriverMetric(metric.value, metric.unit)}</td><td>{metric.formula}{metric.definition ? <small>{metric.definition}</small> : null}{metric.benchmarkComparability ? <small>{metric.benchmarkComparability}</small> : null}</td><td>{metric.interpretation}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </section>

          <section id="drivers-forecast" className="report-section context-editorial-section">
            <SectionHeader number="03" kicker="Base case" title="Declared outputs and reconciliations" detail="Primary, component, allocation and transfer series are kept distinct so the model cannot double count a migration or channel shift." />
            <div className="context-table-scroll drivers-table" role="region" aria-label="Driver forecast" tabIndex={0}>
              <table><thead><tr><th>Metric</th>{model.forecastPeriods.map((period) => <th key={period}>{period}</th>)}<th>Role</th></tr></thead>
                <tbody>{model.forecastSeries.map((series) => (
                  <tr key={series.metricId}><th>{series.label}<small>{series.evidenceClass}</small><code>{series.metricId}</code></th>{series.values.map((value, index) => <td key={`${series.metricId}-${model.forecastPeriods[index]}`}>{formatDriverMetric(value, series.unit)}</td>)}<td>{readable(series.aggregationRole)}</td></tr>
                ))}</tbody>
              </table>
            </div>
            <div className="driver-assumption-grid">{model.reconciliations.map((row) => (
              <article key={row.groupId}>
                <span className="eyebrow">{readable(row.relationship)}</span><h3>{row.groupId}</h3>
                {row.relationship === "transfer"
                  ? <p><code>{row.transferMetricId}</code> moves from <code>{row.sourceMetricId}</code> to <code>{row.destinationMetricId}</code>; net impact is zero.</p>
                  : <p><code>{row.parentMetricId}</code> ← {(row.componentMetricIds || []).join(" + ")}</p>}
                <small>Tolerance {row.tolerance}</small>
              </article>
            ))}</div>
          </section>

          <section id="drivers-scenarios" className="report-section context-editorial-section">
            <SectionHeader number="04" kicker="Uncertainty" title="Cases and sensitivities are explicit" detail="Cases publish metric vectors; sensitivities explain which assumption moves the result." />
            <div className="driver-scenario-grid">{model.scenarios.map((scenario) => (
              <article key={scenario.id}><div><span>{scenario.id}</span><strong>{scenario.probability === undefined ? "Diagnostic" : formatDriverMetric(scenario.probability, "%")}</strong></div><p>{scenario.interpretation}</p><dl>{scenario.outputs.map((output) => <div key={`${scenario.id}-${output.metricId}-${output.period}`}><dt>{output.metricId} · {output.period}</dt><dd>{formatDriverMetric(output.value, model.forecastSeries.find((series) => series.metricId === output.metricId)?.unit || "")}</dd></div>)}</dl></article>
            ))}</div>
            <div className="driver-assumption-grid">{model.sensitivities.map((row) => (
              <article key={row.sensitivityId}><span className="eyebrow">{row.label}</span><h3>{row.change}</h3><p>{row.impact}</p><ReferenceBadges label="Drivers" ids={row.driverIds} /></article>
            ))}</div>
          </section>

          <section id="drivers-holdout" className="report-section context-editorial-section">
            <SectionHeader number="05" kicker="Forecast evidence" title="Validation strength is stated, not implied" detail="Forecast and actual evidence sets remain separate; component error shows when the total looks right for the wrong reasons." />
            <HoldoutSummary model={model} />
          </section>

          <section id="drivers-monitoring" className="report-section context-editorial-section">
            <SectionHeader number="06" kicker="Cross-view handoff" title="What the operating model changes—and what remains controlled" detail="The driver model can sharpen the thesis and review plan without silently replacing valuation or technical inputs." />
            <div className="driver-integrated-takeaways"><div>{model.integratedTakeaways.map((takeaway) => (
              <article key={takeaway.takeawayId}><div><code>{takeaway.takeawayId}</code><StatusPill value={takeaway.evidenceClass} /></div><h3>{takeaway.headline}</h3><p>{takeaway.finding}</p><strong>{takeaway.investmentImplication}</strong><ReferenceBadges label="Drivers" ids={takeaway.driverIds} /><ReferenceBadges label="Context" ids={takeaway.contextClaimIds} /><ReferenceBadges label="Investment" ids={takeaway.decisionBridgeIds} /></article>
            ))}</div></div>
            <div className="driver-architecture-grid">{model.monitoring.map((item) => (
              <article key={item.itemId}><div className="driver-card-heading"><span>{item.itemId}</span><StatusPill value="monitor" /></div><h3>{item.observable}</h3><p>{item.threshold}</p><strong>{item.investmentImpact}</strong><ReferenceBadges label="Drivers" ids={item.driverIds} /></article>
            ))}</div>
            <div className="investment-driver-boundary">
              <p><strong>{model.investmentHandoff.boundary.headline}</strong> {model.investmentHandoff.boundary.detail}</p>
              <p>{model.investmentHandoff.boundary.investmentImplication}</p>
              <p><strong>Informs:</strong> {model.decisionIntegration.informs.join(" · ")}</p>
              <p><strong>Does not change:</strong> {model.decisionIntegration.doesNotChange.join(" · ")}</p>
              <Link href={`/research/${report.identity.ticker}?view=investment`}>Open {report.publication.mode === "research_only" ? "Research Conclusion" : "Investment Memo"} →</Link>
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}
