"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpRight, ClipboardCheck, Download, FileCheck2, GitCompareArrows, Play } from "lucide-react";
import { canWrite, post, request, text, type Assessment, type Conflict, type Control, type Finding, type RecordData, type Review, type Role, type Source } from "../lib/api";
import { Badge, Empty, Failure, Load, Panel, dateLabel, titleCase, useResource } from "./shared";
import { sourceHref } from "./knowledge";
import { AssessmentSummary } from "./dashboard";

export function EvidenceLinks({ ids }: { ids: string[] }) {
  if (!ids.length) return <span className="muted">No supporting documents</span>;
  return <div className="evidence-links">{ids.map(id => <Link className="text-link" href={sourceHref(id)} key={id}>{id}<ArrowUpRight size={13} /></Link>)}</div>;
}

export function ControlFramework({ role, refresh }: { role: Role; refresh: number }) {
  const controls = useResource<Control[]>("/controls", role, refresh);
  const [domain, setDomain] = useState("");
  const domains = [...new Set(controls.data?.map(control => control.domain))];
  return <Panel title="Fictional control catalog" description="Evidence coverage is based on the synthetic control requirements and the current role’s authorized records." action={<ClipboardCheck size={19} className="muted" />}>
    <div className="filters"><label>Control domain <select value={domain} onChange={event => setDomain(event.target.value)}><option value="">All domains</option>{domains.map(option => <option key={option}>{option}</option>)}</select></label></div>
    {controls.loading && <Load />}
    {controls.error && <Failure message={controls.error} retry={controls.retry} />}
    {controls.data && <div className="table-scroll"><table>
      <thead><tr><th>Control</th><th>Evidence status</th><th>Owner</th><th>Supporting evidence</th><th>Requirements to address</th></tr></thead>
      <tbody>{controls.data.filter(control => !domain || control.domain === domain).map(control => <tr key={control.id}>
        <td><small className="mono muted">{control.id} · {control.domain}</small><strong className="block">{control.title}</strong>{control.description && <small className="muted">{control.description}</small>}</td>
        <td><Badge>{control.status}</Badge></td><td>{control.owner || "Unassigned"}</td><td><EvidenceLinks ids={control.evidence ?? []} /></td><td>{control.missing?.length ? control.missing.join(", ") : "—"}</td>
      </tr>)}</tbody>
    </table></div>}
  </Panel>;
}

export function AssessmentView({ role, refresh, result, run, running }: {
  role: Role; refresh: number; result?: Assessment; run: () => void; running: boolean;
}) {
  const findings = useResource<Finding[]>(result ? null : "/findings", role, refresh);
  const values = result?.findings ?? findings.data;
  const [severity, setSeverity] = useState("");
  return <>
    <Panel title="Run Enterprise Compliance Assessment" description="Evaluate controls and compare structured policy requirements against current authorized evidence." action={<button className="btn primary" onClick={run} disabled={running || !canWrite(role)}><Play size={16} fill="currentColor" />{running ? "Running…" : "Run assessment"}</button>}>
      {!canWrite(role) && <p className="in-panel form-note">Switch to Administrator or Compliance Analyst to record an assessment run.</p>}
      {result && <AssessmentSummary result={result} />}
      {result && <div className="panel-footer"><Link className="text-link" href="/demo?view=traces">Inspect execution traces <ArrowRight size={16} /></Link><Link className="text-link" href="/demo?view=audit">Prepare audit report <ArrowRight size={16} /></Link></div>}
    </Panel>
    <Panel title="Assessment findings" description="Review evidence gaps and potential concerns before assigning remediation.">
      <div className="filters"><label>Severity <select value={severity} onChange={event => setSeverity(event.target.value)}><option value="">All severities</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select></label></div>
      {findings.loading && <Load />}
      {findings.error && <Failure message={findings.error} retry={findings.retry} />}
      {values && <FindingList findings={values.filter(finding => !severity || finding.severity.toLowerCase() === severity)} />}
    </Panel>
  </>;
}

function FindingList({ findings, reviewLinks = true }: { findings: Finding[]; reviewLinks?: boolean }) {
  return findings.length ? <ul className="finding-list">{findings.map(finding => <li key={finding.id}>
    <div>
      <span className="mini-label">{[finding.control_id, finding.category].filter(Boolean).map(titleCase).join(" · ")}</span>
      <h3>{finding.title}</h3><p>{finding.recommended_action}</p>
      {finding.missing?.length > 0 && <p><strong>Requirements to address </strong>{finding.missing.join(", ")}</p>}
      {finding.evidence?.length > 0 && <EvidenceLinks ids={finding.evidence} />}
    </div>
    <div className="finding-actions"><Badge>{titleCase(finding.severity)}</Badge>{finding.review_status && <Badge>{finding.review_status}</Badge>}{reviewLinks && <Link className="btn small" href={`/demo?view=reviews&review=${encodeURIComponent(finding.id)}`}>Open review <ArrowRight size={14} /></Link>}</div>
  </li>)}</ul> : <Empty>No findings match these filters.</Empty>;
}

type ConflictDetails = Conflict & {
  title_a?: string; title_b?: string; effective_a?: string; effective_b?: string;
  source_a?: { chunk_id?: string }; source_b?: { chunk_id?: string };
};

function conflictId(policy: string | Source) { return typeof policy === "string" ? policy : policy.id; }

export function PolicyConflicts({ role, refresh }: { role: Role; refresh: number }) {
  const conflicts = useResource<ConflictDetails[]>("/conflicts", role, refresh);
  const [selectedId, setSelectedId] = useState("");
  const selected = conflicts.data?.find(conflict => conflict.id === selectedId) ?? conflicts.data?.[0];
  return <>
    <Panel title="Detected policy conflicts" description="Structured requirement comparisons evaluate overlapping effective policies in the same scope." action={<GitCompareArrows size={20} className="muted" />}>
      {conflicts.loading && <Load />}
      {conflicts.error && <Failure message={conflicts.error} retry={conflicts.retry} />}
      {conflicts.data?.length === 0 && <Empty>No overlapping policy contradictions were found in this role’s documents.</Empty>}
      {conflicts.data && conflicts.data.length > 0 && <div className="filters"><label>Conflict <select value={selected?.id ?? ""} onChange={event => setSelectedId(event.target.value)}>{conflicts.data.map(conflict => <option value={conflict.id} key={conflict.id}>{titleCase(conflict.key)} · {conflict.scope}</option>)}</select></label><span className="filter-count">{conflicts.data.length} conflicts</span></div>}
    </Panel>
    {selected && <Panel title="Side-by-side policy comparison" description={`${titleCase(selected.key)} · ${selected.scope}`} action={<Badge>{titleCase(selected.severity)}</Badge>}>
      <div className="policy-pair">
        <PolicyExcerpt title={selected.title_a ?? conflictId(selected.policy_a)} id={conflictId(selected.policy_a)} excerpt={selected.excerpt_a} effective={selected.effective_a} chunkId={selected.source_a?.chunk_id} />
        <PolicyExcerpt title={selected.title_b ?? conflictId(selected.policy_b)} id={conflictId(selected.policy_b)} excerpt={selected.excerpt_b} effective={selected.effective_b} chunkId={selected.source_b?.chunk_id} />
      </div>
      <div className="panel-footer"><span>{selected.recommended_action}</span></div>
    </Panel>}
  </>;
}

function PolicyExcerpt({ title, id, excerpt, effective, chunkId }: { title: string; id: string; excerpt: string; effective?: string; chunkId?: string }) {
  return <article className="policy-excerpt"><h3>{title}</h3><div className="chunk-meta">Effective {dateLabel(effective)}</div><blockquote>{excerpt}</blockquote><Link href={sourceHref(id, chunkId)} className="text-link">Inspect source <ArrowUpRight size={15} /></Link></article>;
}

const transitions: Record<string, string[]> = {
  Open: ["In Review", "Confirmed", "Rejected", "Remediation Required"],
  "In Review": ["Confirmed", "Rejected", "Remediation Required"],
  Confirmed: ["Remediation Required", "Resolved"],
  Rejected: ["In Review"],
  "Remediation Required": ["In Review", "Resolved"],
  Resolved: ["In Review"],
};

export function Reviews({ role, refresh, selectedId, changed }: { role: Role; refresh: number; selectedId: string | null; changed: () => void }) {
  const reviews = useResource<Review[]>("/reviews", role, refresh);
  const [selection, setSelection] = useState(selectedId ?? "");
  const chosen = reviews.data?.find(review => review.id === selection) ?? reviews.data?.[0];
  return <>
    <Panel title="Review queue" description="Record decisions, assign remediation, and inspect changes to review status.">
      {reviews.loading && <Load />}
      {reviews.error && <Failure message={reviews.error} retry={reviews.retry} />}
      {reviews.data?.length === 0 && <Empty>No review items are available.</Empty>}
      {reviews.data && reviews.data.length > 0 && <div className="table-scroll"><table>
        <thead><tr><th>Finding</th><th>Review status</th><th>Owner</th><th>Due date</th><th><span className="sr-only">Select review</span></th></tr></thead>
        <tbody>{reviews.data.map(review => <tr key={review.id} className={review.id === chosen?.id ? "selected-row" : ""}>
          <td><strong>{review.title ?? review.id}</strong></td><td><Badge>{review.status}</Badge></td><td>{review.owner ?? "Unassigned"}</td><td>{dateLabel(review.due_date)}</td>
          <td><button className="btn small" onClick={() => setSelection(review.id)} aria-label={`Select review ${review.title ?? review.id}`}>Select <ArrowRight size={14} /></button></td>
        </tr>)}</tbody>
      </table></div>}
    </Panel>
    {chosen && <ReviewForm key={`${chosen.id}:${chosen.status}`} review={chosen} role={role} changed={changed} />}
  </>;
}

function ReviewForm({ review, role, changed }: { review: Review; role: Role; changed: () => void }) {
  const options = transitions[review.status] ?? [];
  const [decision, setDecision] = useState(options[0] ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      await post(`/reviews/${encodeURIComponent(review.id)}/decision`, role, {
        status: decision,
        reason: String(data.get("reason") ?? "").trim(),
        owner: data.get("owner") || undefined,
        due_date: data.get("due_date") || undefined,
      });
      changed();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return <Panel title={review.title ?? "Review finding"} description={`Review ${review.id}`} action={<Badge>{review.status}</Badge>}>
    {(review.recommended_action || Boolean(review.evidence?.length) || Boolean(review.missing?.length)) && <div className="in-panel prose-copy">
      {review.recommended_action && <p>{review.recommended_action}</p>}
      {Boolean(review.missing?.length) && <p><strong>Requirements to address </strong>{review.missing?.join(", ")}</p>}
      {Boolean(review.evidence?.length) && <EvidenceLinks ids={review.evidence ?? []} />}
    </div>}
    {canWrite(role) ? <form className="form-grid in-panel" onSubmit={submit}>
      <label>Decision<select value={decision} onChange={event => setDecision(event.target.value)}>{options.map(option => <option key={option}>{option}</option>)}</select></label>
      <label>Remediation owner<input name="owner" maxLength={100} defaultValue={review.owner || ""} required={decision === "Remediation Required"} /></label>
      <label>Remediation deadline<input name="due_date" type="date" defaultValue={review.due_date ?? ""} required={decision === "Remediation Required"} /></label>
      <label className="full">Reason for decision<textarea name="reason" required minLength={3} maxLength={500} rows={3} /></label>
      {error && <div className="full"><Failure message={error} /></div>}
      <button className="btn primary" disabled={busy || !decision}><ClipboardCheck size={16} />{busy ? "Saving decision…" : "Save review decision"}</button>
    </form> : <p className="in-panel form-note">The selected role can inspect the review queue. An Administrator or Compliance Analyst can record decisions.</p>}
    {Boolean(review.history?.length) && <div className="in-panel review-history"><h3>Review history</h3><ul>{review.history?.map((entry, index) => <li key={index}><Badge>{text(entry.status)}</Badge><span>{text(entry.reason)}</span><small>{dateLabel(text(entry.updated_at, ""))}</small></li>)}</ul></div>}
  </Panel>;
}

interface AuditReport {
  title: string;
  scope: RecordData & { domains?: string[] };
  as_of: string;
  coverage: { fully_supported: number; applicable_controls: number; coverage_percent: number | null; formula: string };
  checklist: (RecordData & { control_id: string; control: string; document_ids: string[]; status: string })[];
  assumptions: string[];
  limitations: string[];
  open_findings: Finding[];
}

export function AuditPreparation({ role, refresh }: { role: Role; refresh: number }) {
  const controls = useResource<Control[]>("/controls", role, refresh);
  const allDomains = [...new Set(controls.data?.map(control => control.domain))];
  const [domains, setDomains] = useState<string[]>([]);
  const [report, setReport] = useState<AuditReport>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function generate() {
    setError(""); setBusy(true);
    try { setReport(await post<AuditReport>("/reports/generate", role, { domains })); }
    catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  async function download() {
    setError("");
    const query = new URLSearchParams();
    for (const domain of report?.scope.domains ?? []) query.append("domains", domain);
    try {
      const csv = await request<string>(`/reports/export${query.size ? `?${query}` : ""}`, role);
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = "complianceiq-audit-preparation.csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) { setError((failure as Error).message); }
  }
  return <>
    <Panel title="Build an audit preparation report" description="Choose control domains and generate a role-scoped evidence checklist for the synthetic workspace." action={<button className="btn primary" onClick={generate} disabled={busy}><FileCheck2 size={16} />{busy ? "Generating…" : "Generate report"}</button>}>
      {controls.loading && <Load />}
      {controls.error && <Failure message={controls.error} retry={controls.retry} />}
      {allDomains.length > 0 && <fieldset className="checks in-panel"><legend>Control domains · leave all unchecked to include every domain</legend>{allDomains.map(domain => <label key={domain}><input type="checkbox" checked={domains.includes(domain)} onChange={event => setDomains(values => event.target.checked ? [...values, domain] : values.filter(value => value !== domain))} />{domain}</label>)}</fieldset>}
    </Panel>
    {error && <Failure message={error} />}
    {report && <>
      <Panel title={report.title} description={report.scope.domains?.join(", ")} action={<button className="btn" onClick={download}><Download size={16} /> Export CSV</button>}>
        <div className="summary-strip"><span><strong>{report.coverage.fully_supported}</strong> fully supported</span><span><strong>{report.coverage.applicable_controls}</strong> applicable controls</span><span><strong>{report.open_findings.length}</strong> open findings</span><span>As of {dateLabel(report.as_of)}</span></div>
        <div className="in-panel form-note">{[...report.assumptions, ...report.limitations].join(" ")}</div>
        <div className="table-scroll"><table><thead><tr><th>Control</th><th>Evidence requirement</th><th>Status</th><th>Supporting documents</th></tr></thead>
          <tbody>{report.checklist.map((item, index) => <tr key={`${item.control_id}:${index}`}><td><small className="mono muted">{item.control_id}</small><strong className="block">{item.control}</strong></td><td>{text(item.requirement ?? item.evidence_type ?? item.label)}</td><td><Badge>{item.status}</Badge></td><td><EvidenceLinks ids={item.document_ids ?? []} /></td></tr>)}</tbody>
        </table></div>
      </Panel>
      <Panel title="Open findings"><FindingList findings={report.open_findings} /></Panel>
    </>}
  </>;
}
