"use client";

import Link from "next/link";
import {
  Activity, ArrowRight, ArrowUpRight, CalendarClock, CircleCheck, FileStack,
  GitCompareArrows, ListChecks, Play, ShieldAlert, ShieldCheck,
} from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";
import type { Assessment, Dashboard, RecordData } from "../lib/api";
import { text } from "../lib/api";
import { Badge, Empty, Failure, Load, Panel, dateLabel, percentage, titleCase } from "./shared";

const metricCards = [
  { key: "documents", label: "Indexed documents", subtitle: "In the knowledge base", icon: FileStack, tone: "blue", href: "knowledge" },
  { key: "overdue", label: "Overdue policy reviews", subtitle: "Active policy reviews due", icon: CalendarClock, tone: "amber", href: "knowledge&filter=overdue" },
  { key: "gaps", label: "Potential control gaps", subtitle: "Rule-based findings", icon: ShieldAlert, tone: "red", href: "assessment" },
  { key: "conflicts", label: "Policy conflicts", subtitle: "Overlapping requirements", icon: GitCompareArrows, tone: "purple", href: "conflicts" },
] as const;

export function CommandCenter({ dashboard, loading, error, retry, run, running }: {
  dashboard?: Dashboard; loading: boolean; error?: string; retry: () => void;
  run: () => void; running: boolean;
}) {
  const metrics = dashboard?.metrics;
  const coverage = metrics ? [
    { name: "Evidence available", value: metrics.supported, color: "#168768" },
    { name: "Evidence missing or incomplete", value: metrics.missing, color: "#e3a549" },
    ...(metrics.review_required ? [{ name: "Review required", value: metrics.review_required, color: "#7b8dae" }] : []),
  ] : [];
  const total = coverage.reduce((sum, item) => sum + item.value, 0);
  const cover = total ? Number((coverage[0].value / total * 100).toFixed(1)) : 0;
  const benchmark = dashboard?.retrieval?.evaluation as {
    modes?: RecordData[];
    behavior?: RecordData;
    configuration?: RecordData;
  } | null | undefined;
  const preferred = benchmark?.modes?.find(item => item.mode === dashboard?.retrieval?.default_mode && item.rerank)
    ?? benchmark?.modes?.find(item => item.mode === dashboard?.retrieval?.default_mode)
    ?? benchmark?.modes?.[0];
  const citations = dashboard?.citation_verification;

  return <>
    <section className="dashboard-hero">
      <div>
        <div className="hero-workspace-label"><ShieldCheck size={15} /> SYNTHETIC WORKSPACE</div>
        <h2>Enterprise Compliance Assessment</h2>
        <p>Check policies for conflicting requirements and identify evidence gaps before your internal review.</p>
        <button className="btn hero-button" onClick={run} disabled={running}><Play size={16} fill="currentColor" />{running ? "Running assessment…" : "Run Enterprise Compliance Assessment"}</button>
      </div>
      <div className="dashboard-shield" aria-hidden="true">
        <div className="dash-ring ring-one" /><div className="dash-ring ring-two" /><div className="dash-ring ring-three" />
        <ShieldCheck size={99} strokeWidth={1} />
      </div>
    </section>

    {loading && <Load />}
    {error && <Failure message={error} retry={retry} />}
    {metrics && <>
      <div className="metric-grid">
        {metricCards.map(({ key, label, subtitle, icon: Icon, tone, href }) => (
          <Link className="metric-card" key={key} href={`/demo?view=${href}`}>
            <div className="metric-top"><span className={`metric-icon ${tone}`}><Icon size={18} /></span><ArrowUpRight size={15} /></div>
            <div className="metric-value">{metrics[key]}</div>
            <div className="metric-label">{label}</div><div className="metric-sub">{subtitle}</div>
          </Link>
        ))}
      </div>

      <div className="dashboard-middle">
        <Panel title="Control evidence coverage" description="Evidence status across the fictional control framework." action={<Link className="icon-link" aria-label="Open control framework" href="/demo?view=controls"><ArrowUpRight size={17} /></Link>}>
          {total > 0 ? <div className="coverage-body">
            <div className="coverage-chart" aria-label={`${cover}% of assessed controls have evidence`}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart><Pie data={coverage} dataKey="value" cx="50%" cy="50%" innerRadius={55} outerRadius={70} paddingAngle={3} startAngle={90} endAngle={-270} stroke="none" isAnimationActive={false}>
                  {coverage.map(item => <Cell key={item.name} fill={item.color} />)}
                </Pie></PieChart>
              </ResponsiveContainer>
              <div className="coverage-label"><strong>{cover}%</strong><span>Covered</span></div>
            </div>
            <div className="coverage-legend">{coverage.map(item => <div key={item.name}><i style={{ background: item.color }} /><span>{item.name}</span><strong>{item.value}</strong></div>)}</div>
          </div> : <Empty>No control evidence counts are available.</Empty>}
          <div className="panel-footer"><span>Supported controls ÷ controls included in this chart.</span></div>
        </Panel>

        <Panel title="Review priorities" description="Open the policies and records behind these counts." action={<ListChecks size={19} className="muted" />}>
          <div className="priority-list">
            <Link href="/demo?view=reviews"><span className="priority-icon amber"><Activity size={17} /></span><span>Pending human reviews<small>Confirm findings and assign remediation</small></span><strong>{metrics.pending}</strong><ArrowRight size={15} /></Link>
            <Link href="/demo?view=knowledge&filter=active"><span className="priority-icon green"><CircleCheck size={17} /></span><span>Active policies<small>Inspect currently effective documents</small></span><strong>{metrics.active}</strong><ArrowRight size={15} /></Link>
            <Link href="/demo?view=knowledge&filter=superseded"><span className="priority-icon blue"><FileStack size={17} /></span><span>Superseded policies<small>Inspect prior versions</small></span><strong>{metrics.superseded}</strong><ArrowRight size={15} /></Link>
          </div>
        </Panel>
      </div>

      <div className="dashboard-middle">
        <Panel title="Recent activity" description="Recorded operations in your synthetic workspace." action={<Link className="icon-link" aria-label="Open execution traces" href="/demo?view=traces"><ArrowUpRight size={17} /></Link>}>
          {dashboard?.recent?.length ? <ul className="activity-list">
            {dashboard.recent.slice(0, 5).map((event, index) => <li key={text(event.id, String(index))}><Activity size={16} /><span>{text(event.title ?? event.operation ?? event.action ?? event.event, "Workspace operation")}</span><small>{dateLabel(text(event.timestamp ?? event.created_at, ""))}</small></li>)}
          </ul> : <Empty>Run an assessment or query to start an activity history.</Empty>}
        </Panel>
        <Panel title="Retrieval quality" description="Measured retrieval and citation integrity." action={<Link className="icon-link" aria-label="Open evaluation lab" href="/demo?view=evaluation"><ArrowUpRight size={17} /></Link>}>
          {preferred || Boolean(citations?.total) ? <div className="key-values compact">
            {preferred && <div><span>Benchmark Recall@{text(benchmark?.configuration?.top_k, "k")} · {titleCase(text(preferred.mode))}</span><strong>{percentage(preferred.recall_at_k)}</strong></div>}
            {preferred && <div><span>Benchmark MRR</span><strong>{percentage(preferred.mrr)}</strong></div>}
            {citations?.total ? <div><span>Verified citations · recent queries</span><strong>{citations.valid} of {citations.total}</strong></div>
              : benchmark?.behavior && <div><span>Benchmark citation validity</span><strong>{percentage(benchmark.behavior.citation_validity)}</strong></div>}
          </div> : <Empty>Run the evaluation lab to populate measured quality results.</Empty>}
        </Panel>
      </div>
      <Panel>
        <details className="trace-details guidance-details">
          <summary>Demo walkthrough</summary>
          <ol>
            <li><Link className="text-link" href="/demo?view=knowledge">Open the Knowledge Base</Link> to select or upload a synthetic document and inspect chunks and versions.</li>
            <li><Link className="text-link" href="/demo?view=assistant">Ask the AI Assistant</Link> about customer data retention, follow a citation, and compare rankings in the Retrieval Explorer.</li>
            <li><Link className="text-link" href="/demo?view=assessment">Run the compliance assessment</Link>, drill into a control gap, and compare the two sources behind a policy conflict.</li>
            <li><Link className="text-link" href="/demo?view=reviews">Assign remediation in Human Reviews</Link>, then generate the audit preparation checklist and inspect an execution trace.</li>
            <li>Switch to General Employee and check the Knowledge Base for the Emergency Privileged Access Register.</li>
          </ol>
        </details>
      </Panel>
    </>}
  </>;
}

export function AssessmentSummary({ result }: { result: Assessment }) {
  return <div className="summary-strip">
    <span><Badge tone="green">Assessment complete</Badge></span>
    <span><strong>{result.controls.length}</strong> controls evaluated</span>
    <span><strong>{result.findings.length}</strong> findings</span>
    <span><strong>{result.conflicts.length}</strong> policy conflicts</span>
  </div>;
}
