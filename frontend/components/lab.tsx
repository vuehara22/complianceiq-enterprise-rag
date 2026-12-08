"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowDown, ArrowRight, Braces, ChartNoAxesCombined, Database, FileStack, Fingerprint, GitCompareArrows, ShieldCheck, Workflow } from "lucide-react";
import { canWrite, post, text, type RecordData, type Role } from "../lib/api";
import { Badge, Empty, Failure, Load, Panel, dateLabel, percentage, titleCase, useResource } from "./shared";

interface Evaluation {
  id?: string;
  dataset?: string;
  case_count: number;
  executed_at: string;
  configuration: RecordData;
  modes: (RecordData & { mode: string; rerank: boolean })[];
  behavior: RecordData;
  compliance: RecordData;
  chunking?: (RecordData & { strategy: string })[];
  limitations: string[];
}

const rankMetrics = [
  ["recall_at_k", "Recall@k"], ["precision_at_k", "Precision@k"], ["mrr", "MRR"], ["ndcg_at_k", "nDCG@k"],
] as const;

const behaviorMetrics = [
  ["citation_validity", "Citation validity"], ["invalid_citation_rejection", "Invalid citation rejection"],
  ["abstention_accuracy", "Abstention accuracy"], ["unauthorized_disclosure_rate", "Unauthorized disclosure"],
  ["injection_pass_rate", "Prompt injection cases passed"], ["exact_evidence_support", "Verbatim evidence support"],
  ["structured_output_validity", "Structured output validity"],
] as const;

export function EvaluationLab({ role, refresh, changed }: { role: Role; refresh: number; changed: () => void }) {
  const runs = useResource<Evaluation[]>(canWrite(role) ? "/evaluations" : null, role, refresh);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selection, setSelection] = useState("");
  const run = runs.data?.find(item => (item.id ?? item.executed_at) === selection) ?? runs.data?.[0];

  async function execute() {
    setError(""); setBusy(true);
    try {
      const result = await post<Evaluation>("/evaluations/run", role);
      setSelection(result.id ?? result.executed_at);
      changed();
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }

  return <>
    <Panel title="Run the synthetic benchmark" description="Measure retrieval rankings, citation integrity, response behavior, and control assessment against labeled fixtures." action={<button className="btn primary" disabled={busy || !canWrite(role)} onClick={execute}><ChartNoAxesCombined size={17} />{busy ? "Evaluating…" : "Run evaluation"}</button>}>
      {!canWrite(role) && <p className="in-panel form-note">Administrator and Compliance Analyst roles can access evaluation runs.</p>}
      {runs.loading && <Load label="Loading evaluation history…" />}
      {runs.error && <Failure message={runs.error} retry={runs.retry} />}
      {busy && <Load label="Executing benchmark cases against the synthetic corpus…" />}
      {error && <Failure message={error} />}
      {runs.data?.length === 0 && !busy && <Empty>Run an evaluation to populate measured results.</Empty>}
      {run && <div className="filters"><label>Evaluation run<select value={run.id ?? run.executed_at} onChange={event => setSelection(event.target.value)}>{runs.data?.map(item => <option key={item.id ?? item.executed_at} value={item.id ?? item.executed_at}>{new Date(item.executed_at).toLocaleString("en-US")} · {item.case_count} cases</option>)}</select></label>
        <span className="filter-count">{run.dataset ?? "Synthetic benchmark"}</span></div>}
    </Panel>
    {run && <>
      <Panel title="Retrieval performance" description="Document-level relevance is measured against the labeled source documents.">
        <div className="table-scroll"><table><thead><tr><th>Retrieval mode</th><th>Rerank</th>{rankMetrics.map(([, name]) => <th key={name}>{name}</th>)}<th>p50 latency</th><th>p95 latency</th></tr></thead>
          <tbody>{run.modes.map(mode => <tr key={`${mode.mode}:${mode.rerank}`}><td><strong>{titleCase(mode.mode)}</strong></td><td>{mode.rerank ? "On" : "Off"}</td>{rankMetrics.map(([key]) => <td key={key}>{percentage(mode[key])}</td>)}<td>{latency(mode.latency_p50_ms)}</td><td>{latency(mode.latency_p95_ms)}</td></tr>)}</tbody></table></div>
        <div className="panel-footer"><span>Model {text(run.configuration.model, "Lexical fallback")}</span><span>Top k {text(run.configuration.top_k)}</span><span>Executed {dateLabel(run.executed_at)}</span></div>
      </Panel>
      <div className="dashboard-middle">
        <Panel title="Evidence response behavior" description="Measured deterministic evidence retrieval.">
          <div className="key-values">{behaviorMetrics.map(([key, label]) => <div key={key}><span>{label}</span><strong>{percentage(run.behavior[key])}</strong></div>)}</div>
        </Panel>
        <Panel title="Compliance engine" description="Comparison with labeled synthetic findings and control statuses.">
          <div className="key-values">
            {[["finding_precision", "Finding precision"], ["finding_recall", "Finding recall"], ["control_accuracy", "Control evidence accuracy"], ["conflict_pair_precision", "Conflict precision"], ["conflict_pair_recall", "Conflict recall"]].map(([key, title]) => <div key={key}><span>{title}</span><strong>{percentage(run.compliance[key])}</strong></div>)}
            <div><span>False positives</span><strong>{text(run.compliance.false_positives)}</strong></div>
            <div><span>False negatives</span><strong>{text(run.compliance.false_negatives)}</strong></div>
          </div>
        </Panel>
      </div>
      {Boolean(run.chunking?.length) && <Panel title="Chunking comparison" description="Rerunning the labeled queries with each supported chunking strategy.">
        <div className="table-scroll"><table><thead><tr><th>Strategy</th>{rankMetrics.map(([, label]) => <th key={label}>{label}</th>)}</tr></thead>
          <tbody>{run.chunking?.map(result => <tr key={result.strategy}><td>{titleCase(result.strategy)}</td>{rankMetrics.map(([key]) => <td key={key}>{percentage(result[key])}</td>)}</tr>)}</tbody></table></div>
      </Panel>}
      <Panel title="Methodology and limitations"><ul className="limitation-list">{run.limitations.map(item => <li key={item}>{item}</li>)}</ul></Panel>
    </>}
  </>;
}

function latency(value: unknown) { return typeof value === "number" ? `${value.toFixed(1)} ms` : "—"; }

export function Traces({ role, refresh, selected }: { role: Role; refresh: number; selected: string | null }) {
  const traces = useResource<RecordData[]>("/traces", role, refresh);
  const [chosen, setChosen] = useState(selected ?? "");
  const selectedId = chosen || text(traces.data?.[0]?.id, "");
  const trace = useResource<RecordData>(selectedId ? `/traces/${encodeURIComponent(selectedId)}` : null, role, refresh);
  return <>
    <Panel title="Recorded executions" description="Inspect request identifiers, elapsed time, retrieved chunks, and assessment steps." action={<Braces size={20} className="muted" />}>
      {traces.loading && <Load />}
      {traces.error && <Failure message={traces.error} retry={traces.retry} />}
      {traces.data?.length === 0 && <Empty>Run a query or an assessment to record a trace.</Empty>}
      {Boolean(traces.data?.length) && <div className="filters"><label>Execution<select value={selectedId} onChange={event => setChosen(event.target.value)}>{traces.data?.map(item => <option key={text(item.id)} value={text(item.id)}>{text(item.event)} · {new Date(text(item.timestamp)).toLocaleString("en-US")}</option>)}</select></label></div>}
    </Panel>
    {trace.loading && <Load label="Loading execution trace…" />}
    {trace.error && <Failure message={trace.error} retry={trace.retry} />}
    {trace.data && <Panel title={text(trace.data.event)} action={<Badge tone="blue">{latency(trace.data.duration_ms)}</Badge>}>
      {Array.isArray(trace.data.steps) && <ol className="trace-steps">{trace.data.steps.map((step: RecordData, index) => <li key={index}><strong>{text(step.node ?? step.name ?? step.step, `Step ${index + 1}`)}</strong><span>{text(step.summary ?? step.decision, "")}</span><small>{latency(step.duration_ms)}</small></li>)}</ol>}
      <details className="trace-details"><summary>Inspect structured execution record</summary><pre>{JSON.stringify(trace.data, null, 2)}</pre></details>
    </Panel>}
  </>;
}

const architecture = [
  { title: "Parse and validate", icon: FileStack, pieces: ["PDF, DOCX, Markdown, and text", "Hash, classify, and version"], explanation: "The backend validates the file and extracts text with source metadata. Text-bearing sections become addressable chunks." },
  { title: "Authorize and rank", icon: Fingerprint, pieces: ["Role and lifecycle filters", "BM25, vectors, and rank fusion"], explanation: "Documents are filtered before ranking. When a real model is available, reciprocal rank fusion combines lexical and semantic results. A deterministic reranker can promote exact matches." },
  { title: "Verify evidence", icon: ShieldCheck, pieces: ["Extractive evidence response", "Document, section, and quote validation"], explanation: "The assistant derives its response from authorized evidence and abstains for insufficient support. Citation checks confirm provenance and exact quoted text." },
  { title: "Assess and review", icon: GitCompareArrows, pieces: ["Control rules and policy conflicts", "Human review and audit export"], explanation: "Deterministic rules compare requirements and authorized evidence. A reviewer can confirm a finding, assign remediation, and record a decision." },
] as const;

export function Architecture({ capabilities }: { capabilities?: RecordData }) {
  const [choice, setChoice] = useState(0);
  const selected = architecture[choice];
  return <>
    <Panel title="Evidence and assessment pipeline" description="Inspect the stages used by the synthetic workspace." action={<span className="feature-icon"><Workflow size={20} /></span>}>
      <div className="architecture-pipeline">
        {architecture.map(({ title, icon: Icon, pieces }, index) => <div className="architecture-cell" key={title}>
          <button type="button" className={choice === index ? "architecture-node selected" : "architecture-node"} onClick={() => setChoice(index)} aria-pressed={choice === index}><Icon size={22} /><strong>{title}</strong>{pieces.map(piece => <small key={piece}>{piece}</small>)}</button>
          {index < architecture.length - 1 && <><ArrowRight className="desktop-arrow" size={20} /><ArrowDown className="mobile-arrow" size={20} /></>}
        </div>)}
      </div>
      <div className="architecture-explanation"><strong>{selected.title}</strong><p>{selected.explanation}</p></div>
    </Panel>
    <div className="dashboard-middle">
      <Panel title="Active retrieval configuration" action={<Database className="muted" size={19} />}>
        <div className="key-values"><div><span>Default mode</span><strong>{text(capabilities?.default_mode)}</strong></div><div><span>Embedding model</span><strong>{text(capabilities?.model, "Unavailable")}</strong></div><div><span>Index version</span><strong>{text(capabilities?.index_version)}</strong></div><div><span>Reranking</span><strong>{text(capabilities?.reranking)}</strong></div></div>
        <div className="panel-footer"><Link className="text-link" href="/demo?view=retrieval">Open Retrieval Explorer <ArrowRight size={15} /></Link></div>
      </Panel>
      <Panel title="Measurement and governance" description="Review measured quality and recorded decisions.">
        <div className="in-panel prose-copy"><p>Execution traces capture ranking settings, chunk identifiers, citation verification, and rule execution. The benchmark runs against labeled synthetic cases.</p><p>A production deployment would integrate enterprise identity, tenant-aware storage, managed background ingestion, and operational monitoring.</p></div>
        <div className="panel-footer"><Link className="text-link" href="/demo?view=evaluation">Inspect Evaluation Lab <ArrowRight size={15} /></Link></div>
      </Panel>
    </div>
  </>;
}
