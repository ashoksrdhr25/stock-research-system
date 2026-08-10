"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import type { BusinessDriversModelV1, StockResearchSnapshot } from "../lib/report-types";
import { StatusPill } from "./report-visuals";
import { ReportModeSwitch } from "./report-mode-switch";
import { BusinessDriversReportV2 } from "./business-drivers-report-v2";

const baseSections = [
  ["drivers-overview", "Model frame"],
  ["drivers-architecture", "Driver architecture"],
  ["drivers-forecast", "Base forecast"],
  ["drivers-unit-economics", "Unit economics"],
  ["drivers-scenarios", "Scenario range"],
  ["drivers-assumptions", "Assumption ledger"],
  ["drivers-monitoring", "Investment handoff"],
] as const;

const detailedSections = [
  ["drivers-overview", "Model frame"],
  ["drivers-architecture", "Driver architecture"],
  ["drivers-kpis", "Operating KPI stack"],
  ["drivers-forecast", "Base forecast"],
  ["drivers-backtest", "Forecast backtest"],
  ["drivers-unit-economics", "Unit economics"],
  ["drivers-scenarios", "Scenario range"],
  ["drivers-assumptions", "Assumption ledger"],
  ["drivers-monitoring", "Investment handoff"],
] as const;

const readable = (value: string) => value.replaceAll("_", " ");
const billions = (value: number) => `$${(value / 1000).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 2 })}bn`;
const metricValue = (value: number, unit: string) => {
  if (unit === "x") return `${value.toFixed(2)}x`;
  if (unit === "months") return `${value.toFixed(1)} months`;
  if (unit === "%") return `${(value * 100).toFixed(1)}%`;
  if (unit === "$" || unit === "$/logo" || unit === "$/customer") return `$${value.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
  if (unit === "$mm/PE") return `$${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}mm / PE`;
  if (unit.startsWith("$mm")) return `$${value.toLocaleString("en-US", { maximumFractionDigits: 2 })}mm`;
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${unit}`.trim();
};
const signedPercent = (value: number, digits = 1) => `${value >= 0 ? "+" : ""}${(value * 100).toFixed(digits)}%`;

function DriverBadges({ ids, label }: { ids: string[]; label: string }) {
  return (
    <div className="driver-reference-row">
      <span>{label}</span>
      <div>{ids.map((id) => <code key={id}>{id}</code>)}</div>
    </div>
  );
}

function DriversSectionHeader({ number, kicker, title, detail }: { number: string; kicker: string; title: string; detail: string }) {
  return (
    <header className="context-section-header drivers-section-header">
      <span>{number}</span>
      <div><small>{kicker}</small><h2>{title}</h2><p>{detail}</p></div>
    </header>
  );
}

function findMetric(model: BusinessDriversModelV1, metricId: string) {
  return model.unitEconomics.metrics.find((metric) => metric.metricId === metricId);
}

export function BusinessDriversReport({ report }: { report: StockResearchSnapshot }) {
  const model = report.businessDrivers!;
  if (model.modelVersion === "business-drivers-v2") return <BusinessDriversReportV2 report={report} model={model} />;
  return <BusinessDriversReportV1 report={report} model={model} />;
}

function BusinessDriversReportV1({ report, model }: { report: StockResearchSnapshot; model: BusinessDriversModelV1 }) {
  const contextHref = `/research/${report.identity.ticker}${report.executiveSummary ? "?view=context" : ""}`;
  const hasDetail = model.driverDetailVersion === "driver-detail-v2"
    && Boolean(model.driverKpiSections?.length)
    && Boolean(model.backtest)
    && Boolean(model.integratedTakeaways?.length);
  const sections = hasDetail ? detailedSections : baseSections;
  const [activeSection, setActiveSection] = useState("drivers-overview");
  const rows = useMemo(() => new Map(model.revenueForecast.rows.map((row) => [row.metricId, row])), [model.revenueForecast.rows]);
  const totalRevenue = rows.get("revenue_total")!;
  const cloudRevenue = rows.get("revenue_cloud")!;
  const dataCenterRevenue = rows.get("revenue_data_center")!;
  const marketplaceRevenue = rows.get("revenue_marketplace_other")!;
  const maxRevenue = Math.max(...totalRevenue.values);
  const base = model.scenarios.find((scenario) => scenario.id === "base")!;
  const ltvCac = findMetric(model, "ltv_cac");
  const payback = findMetric(model, "payback_months");
  const cac = findMetric(model, "cac");
  const backtest = model.backtest;
  const cloudBacktest = backtest?.rows.find((row) => row.metricId.toLowerCase().includes("cloud")) ?? backtest?.rows[0];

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
  }, [sections]);

  return (
    <div className="research-site context-site drivers-site">
      <header className="topbar">
        <Link className="site-mark" href="/" aria-label="Stock Research Brief library"><span>SR</span><strong>Stock Research Brief</strong></Link>
        <div className="topbar-tools">
          <ReportModeSwitch report={report} view="drivers" />
          <div className="topbar-meta">
            <span>{report.identity.ticker}</span>
            <span>Drivers {model.modelAsOfDate}</span>
            <span className="publication-badge current">Supplemental model</span>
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
            <small>Context selects the causal drivers. This model tests the operating path. Only a reconciled canonical rerun may change valuation or the controlled investment decision.</small>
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
              <div>
                <span className="context-kicker">Business drivers & projections / {model.modelAsOfDate}</span>
                <h1>{report.identity.company}</h1>
                <p className="context-arc">{model.headline}</p>
              </div>
              <div className="drivers-status-card">
                <span>Model status</span><strong>{model.modelStatus}</strong><StatusPill value={model.dataQuality} />
              </div>
            </div>
            <p className="drivers-summary">{model.summary}</p>
            <div className="drivers-headline-metrics">
              <article><span>FY31 base revenue</span><strong>{billions(base.revenueFY31)}</strong><small>{(base.cagrFY26ToFY31 * 100).toFixed(1)}% FY26–31 CAGR</small></article>
              {backtest ? <article><span>FY25 holdout total miss</span><strong>{signedPercent(backtest.metrics.totalErrorPct, 2)}</strong><small>Reconstructed after the fact</small></article> : <article><span>FY31 Cloud mix</span><strong>{((cloudRevenue.values.at(-1)! / totalRevenue.values.at(-1)!) * 100).toFixed(1)}%</strong><small>Data Center runoff is nearly complete</small></article>}
              {backtest ? <article><span>FY25 component WAPE</span><strong>{(backtest.metrics.componentWape * 100).toFixed(2)}%</strong><small>Cloud, Data Center and Marketplace</small></article> : <article><span>FY27 self-serve CAC</span><strong>{cac ? metricValue(cac.value, cac.unit) : "—"}</strong><small>Allocated, not reported</small></article>}
              <article><span>FY27 LTV / CAC</span><strong>{ltvCac ? metricValue(ltvCac.value, ltvCac.unit) : "—"}</strong><small>{payback ? `${metricValue(payback.value, payback.unit)} payback` : ""}</small></article>
            </div>
            {model.integratedTakeaways?.length ? (
              <div className="driver-integrated-takeaways">
                <div className="driver-integrated-heading"><span>Cross-view synthesis</span><h2>What the richer model changes</h2><p>The operating schedules now inform the headline read-through without silently changing the frozen investment decision.</p></div>
                <div>{model.integratedTakeaways.map((takeaway) => (
                  <article key={takeaway.takeawayId}>
                    <div><code>{takeaway.takeawayId}</code><StatusPill value={takeaway.evidenceClass} /></div>
                    <h3>{takeaway.headline}</h3>
                    <p>{takeaway.finding}</p>
                    <strong>{takeaway.investmentImplication}</strong>
                    <DriverBadges label="Drivers" ids={takeaway.driverIds} />
                    <DriverBadges label="Context" ids={takeaway.contextClaimIds} />
                    <DriverBadges label="Investment" ids={takeaway.decisionBridgeIds} />
                  </article>
                ))}</div>
              </div>
            ) : null}
            <div className="cross-lens-flow" aria-label="How the three report views inform one another">
              <Link href={contextHref}><span>01 · Context</span><strong>Why the driver exists</strong><small>Capabilities, constraints, regime changes</small></Link>
              <i aria-hidden="true">→</i>
              <div><span>02 · Drivers</span><strong>What must be true</strong><small>Assumptions, formulas, cases, sensitivities</small></div>
              <i aria-hidden="true">→</i>
              <Link href={`/research/${report.identity.ticker}?view=investment`}><span>03 · {report.publication.mode === "research_only" ? "Conclusion" : "Investment"}</span><strong>{report.publication.mode === "research_only" ? "Why valuation is unavailable" : "What changes the action"}</strong><small>{report.publication.mode === "research_only" ? "Policy boundary, evidence and next review" : "Valuation, triggers, falsifiers, entry"}</small></Link>
            </div>
            <div className="drivers-evidence-boundary"><strong>Evidence boundary</strong><p>{model.evidenceBoundary}</p><code>{model.modelSha256}</code></div>
          </section>

          <section id="drivers-architecture" className="report-section context-editorial-section">
            <DriversSectionHeader number="01" kicker="Causal operating map" title="Five linked engines, one revenue bridge" detail="Each engine starts with a Context claim, exposes its modeled mechanism, and names the exact Investment Memo bridge it can support or falsify." />
            <div className="driver-architecture-grid">
              {model.drivers.map((driver, index) => (
                <article key={driver.driverId}>
                  <div className="driver-card-heading"><span>{String(index + 1).padStart(2, "0")} · {readable(driver.category)}</span><StatusPill value={driver.evidenceClass} /></div>
                  <h3>{driver.label}</h3><p>{driver.mechanism}</p>
                  <dl><div><dt>Base case</dt><dd>{driver.baseAssumption}</dd></div><div><dt>Sensitivity</dt><dd>{driver.sensitivity}</dd></div><div><dt>Investment implication</dt><dd>{driver.investmentImplication}</dd></div></dl>
                  <DriverBadges label="Context" ids={driver.contextClaimIds} />
                  <DriverBadges label="Investment" ids={driver.decisionBridgeIds} />
                </article>
              ))}
            </div>
          </section>

          {model.driverKpiSections?.length ? (
            <section id="drivers-kpis" className="report-section context-editorial-section">
              <DriversSectionHeader number="02" kicker="Three operating lenses" title="The workbook mechanics, exposed" detail="Self-serve demand, enterprise capacity and product adoption are shown at the KPI-and-formula level. Reported floors and control totals stay distinct from editable analyst assumptions." />
              <div className="driver-kpi-sections">{model.driverKpiSections.map((section) => (
                <article key={section.sectionId}>
                  <header><div><span>{section.sectionId}</span><h3>{section.title}</h3></div><p>{section.summary}</p></header>
                  <DriverBadges label="Drivers" ids={section.driverIds} />
                  <div className="context-table-scroll drivers-table driver-kpi-table" role="region" aria-label={section.title} tabIndex={0}>
                    <table>
                      <thead><tr><th>Operating KPI</th><th>Period</th><th>Model value</th><th>Formula / bridge</th><th>Read-through</th></tr></thead>
                      <tbody>{section.metrics.map((metric) => (
                        <tr key={metric.metricId}>
                          <th>{metric.label}<small>{metric.evidenceClass}</small><code>{metric.metricId}</code></th>
                          <td>{metric.endPeriod ? `${metric.period} → ${metric.endPeriod}` : metric.period}</td>
                          <td><strong>{metricValue(metric.value, metric.unit)}{metric.endValue !== undefined ? ` → ${metricValue(metric.endValue, metric.unit)}` : ""}</strong></td>
                          <td>{metric.formula}</td>
                          <td>{metric.interpretation}<small>{metric.sourceIds.join(" · ")}</small></td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                </article>
              ))}</div>
            </section>
          ) : null}

          <section id="drivers-forecast" className="report-section context-editorial-section">
            <DriversSectionHeader number={hasDetail ? "03" : "02"} kicker="Base-case operating bridge" title="Cloud growth absorbs the Data Center sunset" detail="Deployment categories reconcile to total revenue. Solution verticals are an analytical allocation of Cloud revenue, not company-reported product segments." />
            <div className="drivers-revenue-bars" role="img" aria-label="Base revenue forecast by deployment">
              {model.forecastPeriods.map((period, index) => (
                <article key={period}>
                  <div><span>{period}</span><strong>{billions(totalRevenue.values[index])}</strong></div>
                  <div className="drivers-bar-track"><i className="drivers-bar-cloud" style={{ width: `${(cloudRevenue.values[index] / maxRevenue) * 100}%` }} /><i className="drivers-bar-dc" style={{ width: `${(dataCenterRevenue.values[index] / maxRevenue) * 100}%` }} /><i className="drivers-bar-marketplace" style={{ width: `${(marketplaceRevenue.values[index] / maxRevenue) * 100}%` }} /></div>
                  <small>Cloud {billions(cloudRevenue.values[index])} · DC {billions(dataCenterRevenue.values[index])}</small>
                </article>
              ))}
            </div>
            <div className="driver-legend"><span><i className="drivers-bar-cloud" />Cloud</span><span><i className="drivers-bar-dc" />Data Center</span><span><i className="drivers-bar-marketplace" />Marketplace / other</span></div>
            <div className="context-table-scroll drivers-table" role="region" aria-label="Base revenue forecast" tabIndex={0}>
              <table><thead><tr><th>Revenue bridge ($mm)</th>{model.forecastPeriods.map((period) => <th key={period}>{period}</th>)}</tr></thead>
                <tbody>{model.revenueForecast.rows.map((row) => <tr key={row.metricId}><th>{row.label}<small>{row.evidenceClass}</small></th>{row.values.map((value, index) => <td key={`${row.metricId}-${model.forecastPeriods[index]}`}>{value.toLocaleString("en-US", { maximumFractionDigits: 0 })}</td>)}</tr>)}</tbody>
              </table>
            </div>
            <h3 className="drivers-subheading">Solution vertical view</h3>
            <div className="context-table-scroll drivers-table" role="region" aria-label="Solution vertical forecast" tabIndex={0}>
              <table><thead><tr><th>Cloud solution allocation ($mm)</th>{model.forecastPeriods.map((period) => <th key={period}>{period}</th>)}</tr></thead>
                <tbody>{model.solutionVerticals.rows.map((row) => <tr key={row.metricId}><th>{row.label}<small>{row.evidenceClass}</small></th>{row.values.map((value, index) => <td key={`${row.metricId}-${model.forecastPeriods[index]}`}>{value.toLocaleString("en-US", { maximumFractionDigits: 0 })}</td>)}</tr>)}</tbody>
              </table>
            </div>
          </section>

          {backtest ? (
            <section id="drivers-backtest" className="report-section context-editorial-section">
              <DriversSectionHeader number="04" kicker={`${backtest.forecastPeriod} holdout / cutoff ${backtest.cutoffDate}`} title="One promising result, not full bottom-up validation" detail="The scorecard separates deployment accuracy from driver validation and makes the reconstruction limits explicit." />
              <div className="driver-backtest-verdict">
                <div><span>Verdict</span><strong>{readable(backtest.status)}</strong></div>
                <p>{backtest.verdict}</p>
                <small>{backtest.reconstruction}</small>
              </div>
              <div className="driver-backtest-metrics">
                <article><span>Total-revenue error</span><strong>{signedPercent(backtest.metrics.totalErrorPct, 2)}</strong><small>{billions(backtest.metrics.totalForecast)} forecast vs {billions(backtest.metrics.totalActual)} actual</small></article>
                <article><span>Component WAPE</span><strong>{(backtest.metrics.componentWape * 100).toFixed(2)}%</strong><small>Penalizes offsetting errors</small></article>
                <article><span>Cloud error</span><strong>{cloudBacktest ? signedPercent(cloudBacktest.errorPct, 2) : "—"}</strong><small>Driver reconstruction vs actual</small></article>
                <article><span>Subscription GTM cross-check</span><strong>{signedPercent(backtest.metrics.subscriptionGtmErrorPct, 2)}</strong><small>{billions(backtest.metrics.subscriptionGtmForecast)} vs {billions(backtest.metrics.subscriptionGtmActual)}</small></article>
              </div>
              <div className="context-table-scroll drivers-table driver-backtest-table" role="region" aria-label="Forecast holdout scorecard" tabIndex={0}>
                <table>
                  <thead><tr><th>Deployment revenue ($mm)</th><th>Forecast</th><th>Actual</th><th>Error</th><th>Method available at cutoff</th></tr></thead>
                  <tbody>{backtest.rows.map((row) => (
                    <tr key={row.metricId}>
                      <th>{row.label}<small>{row.metricId}</small></th>
                      <td>{row.forecast.toLocaleString("en-US", { maximumFractionDigits: 1 })}</td>
                      <td>{row.actual.toLocaleString("en-US", { maximumFractionDigits: 1 })}</td>
                      <td className={row.errorPct >= 0 ? "driver-error-positive" : "driver-error-negative"}>{signedPercent(row.errorPct, 2)}</td>
                      <td>{row.method}<small>{row.sourceIds.join(" · ")}</small></td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              <div className="driver-backtest-notes">
                <article><span>Leakage controls</span>{backtest.leakageControls.map((item) => <p key={item}>{item}</p>)}</article>
                <article><span>What this still does not prove</span>{backtest.caveats.map((item) => <p key={item}>{item}</p>)}</article>
              </div>
            </section>
          ) : null}

          <section id="drivers-unit-economics" className="report-section context-editorial-section">
            <DriversSectionHeader number={hasDetail ? "05" : "03"} kicker="Self-serve economics" title="Good payback; assumption-sensitive LTV / CAC" detail="The displayed ratio is a finite modeled LTV/CAC output. It is not a reported issuer KPI, and payback remains a separate modeled result." />
            <div className="unit-economics-grid">{model.unitEconomics.metrics.map((metric) => (
              <article key={metric.metricId}><span>{metric.label}</span><strong>{metricValue(metric.value, metric.unit)}</strong><StatusPill value={metric.evidenceClass} /><p>{metric.interpretation}</p></article>
            ))}</div>
            <div className="benchmark-grid">
              <article><span className="eyebrow">External benchmarks</span><h3>Healthy broadly; below the hybrid LTV/CAC median</h3>{model.unitEconomics.benchmarks.map((benchmark) => <div key={benchmark.label}><span>{benchmark.label}</span><strong>{metricValue(benchmark.value, benchmark.unit)}</strong><small>{benchmark.comparison}</small></div>)}</article>
              <article><span className="eyebrow">Allocation sensitivity</span><h3>The CAC answer moves with one unreported split</h3>{model.unitEconomics.allocationSensitivity.map((row) => <div key={row.allocation}><span>{(row.allocation * 100).toFixed(0)}% of acquisition S&amp;M to self-serve</span><strong>{row.ltvCac.toFixed(2)}x</strong><small>{row.paybackMonths.toFixed(1)} months</small></div>)}</article>
            </div>
          </section>

          <section id="drivers-scenarios" className="report-section context-editorial-section">
            <DriversSectionHeader number={hasDetail ? "06" : "04"} kicker="Nonlinear stress tests" title="The cases are diagnostic, not confidence bands" detail="Bear and Bull change the full funnel, retention, rep, product, and migration systems together. Their width is a warning about input uncertainty." />
            <div className="driver-scenario-grid">{model.scenarios.map((scenario) => (
              <article className={`driver-scenario-${scenario.id}`} key={scenario.id}>
                <div><span>{scenario.id}</span><strong>{billions(scenario.revenueFY31)}</strong></div>
                <p>{scenario.interpretation}</p>
                <dl><div><dt>FY27 revenue</dt><dd>{billions(scenario.revenueFY27)}</dd></div><div><dt>FY26–31 CAGR</dt><dd>{(scenario.cagrFY26ToFY31 * 100).toFixed(1)}%</dd></div><div><dt>FY27 LTV/CAC</dt><dd>{scenario.ltvCacFY27.toFixed(2)}x</dd></div><div><dt>FY27 productive reps</dt><dd>{scenario.productiveRepsFY27.toFixed(0)}</dd></div></dl>
              </article>
            ))}</div>
          </section>

          <section id="drivers-assumptions" className="report-section context-editorial-section">
            <DriversSectionHeader number={hasDetail ? "07" : "05"} kicker="Epistemic discipline" title="What is known, inferred, and assumed" detail="No modeled funnel, rep, retention, or product-allocation input is presented as company-reported. The stable IDs keep every assumption tied to Context and Investment consequences." />
            <div className="driver-assumption-ledger">{model.drivers.map((driver) => (
              <article key={driver.driverId}><div><code>{driver.driverId}</code><StatusPill value={driver.evidenceClass} /></div><h3>{driver.label}</h3><p><strong>Assumption:</strong> {driver.baseAssumption}</p><p><strong>What moves it:</strong> {driver.sensitivity}</p><DriverBadges label="Sources" ids={driver.sourceIds} /></article>
            ))}</div>
          </section>

          <section id="drivers-monitoring" className="report-section context-editorial-section">
            <DriversSectionHeader number={hasDetail ? "08" : "06"} kicker="Close the loop" title="Observables that can change the investment call" detail="These are the operating facts to refresh before the driver model is allowed to alter the canonical valuation or recommendation." />
            <div className="driver-monitoring-grid">{model.monitoring.map((item) => (
              <article key={item.itemId}><span>{item.itemId}</span><h3>{item.observable}</h3><p>{item.threshold}</p><strong>{item.investmentImpact}</strong><DriverBadges label="Drivers" ids={item.driverIds} /></article>
            ))}</div>
            <div className="drivers-checks"><span>Model controls</span>{model.checks.map((check) => <div key={check.check}><StatusPill value={check.status} /><strong>{check.check}</strong><small>{check.detail}</small></div>)}</div>
            <footer className="drivers-footer">
              <p>The driver workbook is formula-bearing and editable. It remains supplemental until its forecast inputs are reconciled into a new hash-bound research run.</p>
              <div><Link href={contextHref}>Review Context</Link><Link href={`/research/${report.identity.ticker}?view=investment`}>Review {report.publication.mode === "research_only" ? "Research Conclusion" : "Investment Memo"}</Link>{report.links.driverModel ? <a href={report.links.driverModel} target="_blank" rel="noreferrer">Open formula model</a> : null}</div>
            </footer>
          </section>
        </main>
      </div>
    </div>
  );
}
