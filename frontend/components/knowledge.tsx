"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, FileText, GitCompareArrows, Layers3, Search, Upload, X } from "lucide-react";
import { request, roles, type Chunk, type Role, type Source } from "../lib/api";
import { Badge, Empty, Failure, Load, Panel, dateLabel, titleCase, useResource } from "./shared";

export function sourceHref(documentId: string, chunkId?: string) {
  const params = new URLSearchParams({ view: "intelligence", doc: documentId });
  if (chunkId) params.set("chunk", chunkId);
  return `/demo?${params}`;
}

export function DocumentTable({ documents }: { documents: Source[] }) {
  if (!documents.length) return <Empty>No documents match the current filters.</Empty>;
  return <div className="table-scroll"><table>
    <thead><tr><th>Document</th><th>Department</th><th>Version</th><th>Status</th><th>Review date</th><th><span className="sr-only">Open document</span></th></tr></thead>
    <tbody>{documents.map(document => <tr key={document.id}>
      <td><Link className="document-link" href={sourceHref(document.id)}><span className="document-icon"><FileText size={17} /></span><span><strong>{document.title}</strong><small>{document.type}</small></span></Link></td>
      <td>{document.department || "—"}</td><td className="mono">{document.version ?? "—"}</td>
      <td><Badge>{titleCase(document.status)}</Badge></td><td>{dateLabel(document.review_date)}</td>
      <td><Link className="icon-link" href={sourceHref(document.id)} aria-label={`Inspect ${document.title}`}><ArrowRight size={17} /></Link></td>
    </tr>)}</tbody>
  </table></div>;
}

export function Knowledge({ role, refresh, initialFilter, evidenceOnly, changed }: {
  role: Role; refresh: number; initialFilter?: string; evidenceOnly?: boolean; changed: () => void;
}) {
  const docs = useResource<Source[]>(evidenceOnly ? "/evidence" : "/documents", role, refresh);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState(initialFilter || "all");
  const [upload, setUpload] = useState(false);
  const now = new Date().toISOString().slice(0, 10);
  const filtered = docs.data?.filter(document => {
    const matchesQuery = [document.title, document.department, document.type, document.filename].join(" ").toLowerCase().includes(search.toLowerCase());
    const matchesFilter = filter === "all" || (filter === "overdue"
      ? document.status === "active" && Boolean(document.review_date && document.review_date < now) && document.type.toLowerCase().includes("policy")
      : document.status === filter && (!initialFilter || document.type.toLowerCase().includes("policy")));
    return matchesQuery && matchesFilter;
  });
  return <>
    <Panel title={evidenceOnly ? "Supporting records" : "Document library"} description={evidenceOnly ? "Authorized evidence records indexed for assessment." : "Inspect policies, procedures, audit records, and version history."} action={!evidenceOnly && ["admin", "compliance"].includes(role) && <button className="btn primary" onClick={() => setUpload(true)}><Upload size={16} /> Upload synthetic document</button>}>
      <div className="filters">
        <label className="input-icon"><Search size={16} /><span className="sr-only">Filter documents by name</span><input placeholder="Filter documents…" value={search} onChange={event => setSearch(event.target.value)} /></label>
        <label><span className="sr-only">Document status</span><select value={filter} onChange={event => setFilter(event.target.value)}>
          <option value="all">All statuses</option><option value="active">Active</option><option value="overdue">Overdue reviews</option><option value="draft">Draft</option><option value="superseded">Superseded</option><option value="archived">Archived</option>
        </select></label>
        {filtered && <span className="filter-count">{filtered.length} documents</span>}
      </div>
      {docs.loading && <Load label="Loading documents…" />}
      {docs.error && <Failure message={docs.error} retry={docs.retry} />}
      {filtered && <DocumentTable documents={filtered} />}
    </Panel>
    {upload && <UploadDocument role={role} onClose={() => setUpload(false)} onSuccess={() => {setUpload(false); changed();}} />}
  </>;
}

function UploadDocument({ role, onClose, onSuccess }: { role: Role; onClose: () => void; onSuccess: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => dialog.current?.showModal(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const file = data.get("file");
    if (!(file instanceof File) || !file.size) { setError("Choose a synthetic document."); return; }
    if (file.size > 5 * 1024 * 1024) { setError("Files must be 5 MB or smaller."); return; }
    const selectedRoles = data.getAll("roles");
    const metadata = Object.fromEntries(["title", "type", "department", "owner", "version", "status", "effective_date", "review_date", "policy_key"]
      .flatMap(key => data.get(key) ? [[key, data.get(key)]] : []));
    const upload = new FormData();
    upload.set("file", file);
    upload.set("strategy", String(data.get("strategy") || "heading"));
    upload.set("metadata", JSON.stringify({ ...metadata, roles: selectedRoles.length ? selectedRoles : ["admin", "compliance"], confidentiality: "Department Restricted" }));
    setError("");
    setBusy(true);
    try {
      await request<Source>("/documents/upload", role, { method: "POST", body: upload });
      onSuccess();
    } catch (failure) {
      setError((failure as Error).message);
    } finally { setBusy(false); }
  }

  return <dialog ref={dialog} className="dialog" aria-labelledby="upload-title" onCancel={onClose}>
    <div className="dialog-head"><h2 id="upload-title">Upload a synthetic document</h2><button className="icon-link" aria-label="Close upload dialog" onClick={onClose}><X size={20} /></button></div>
    <p className="dialog-note">Use fictional content only. PDF, DOCX, Markdown, and TXT files up to 5 MB are supported.</p>
    <form className="form-grid" onSubmit={submit}>
      <label className="full">Document file<input name="file" required type="file" accept=".pdf,.docx,.md,.markdown,.txt" /></label>
      <label>Title<input name="title" placeholder="Inferred from file when available" maxLength={160} /></label>
      <label>Document type<input name="type" placeholder="Policy, procedure, or record" maxLength={64} /></label>
      <label>Department<input name="department" maxLength={80} /></label>
      <label>Owner<input name="owner" maxLength={100} /></label>
      <label>Version<input name="version" placeholder="1.0" maxLength={40} /></label>
      <label>Version family<input name="policy_key" placeholder="Optional existing policy key" maxLength={120} /></label>
      <label>Lifecycle status<select name="status" defaultValue="draft"><option value="draft">Draft</option><option value="active">Active</option><option value="archived">Archived</option><option value="superseded">Superseded</option></select></label>
      <label>Chunking strategy<select name="strategy"><option value="heading">Heading-aware</option><option value="paragraph">Paragraph</option><option value="fixed">Fixed size</option></select></label>
      <label>Effective date<input name="effective_date" type="date" /></label>
      <label>Review date<input name="review_date" type="date" /></label>
      <fieldset className="full checks"><legend>Allowed sandbox roles</legend>{roles.map(([code, label]) => <label key={code}><input type="checkbox" name="roles" value={code} defaultChecked={code === "admin" || code === role || code === "compliance"} />{label}</label>)}</fieldset>
      {error && <div className="full"><Failure message={error} /></div>}
      <div className="dialog-actions full"><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy}><Upload size={16} />{busy ? "Indexing…" : "Upload and index"}</button></div>
    </form>
  </dialog>;
}

export function Intelligence({ role, refresh, documentId, chunkId }: {
  role: Role; refresh: number; documentId: string | null; chunkId: string | null;
}) {
  const router = useRouter();
  const docs = useResource<Source[]>(documentId ? null : "/documents", role, refresh);
  const doc = useResource<Source>(documentId ? `/documents/${encodeURIComponent(documentId)}` : null, role, refresh);
  const chunks = useResource<Chunk[]>(documentId ? `/documents/${encodeURIComponent(documentId)}/chunks` : null, role, refresh);
  const versions = useResource<Source[]>(documentId ? `/documents/${encodeURIComponent(documentId)}/versions` : null, role, refresh);
  const [comparisonId, setComparisonId] = useState("");
  const comparison = useResource<Chunk[]>(comparisonId ? `/documents/${encodeURIComponent(comparisonId)}/chunks` : null, role, refresh);
  const selected = useRef<HTMLElement>(null);
  useEffect(() => { if (chunks.data && chunkId) selected.current?.scrollIntoView({ block: "center" }); }, [chunks.data, chunkId]);

  if (!documentId) return <Panel title="Inspect a document" description="Choose an indexed document to see chunks, page references, permissions, and version history.">
    {docs.loading && <Load />}{docs.error && <Failure message={docs.error} retry={docs.retry} />}
    {docs.data && <DocumentTable documents={docs.data} />}
  </Panel>;

  if (doc.loading) return <Load label="Loading source document…" />;
  if (doc.error || !doc.data) return <Failure message={doc.error ?? "The document is unavailable."} retry={doc.retry} />;

  return <>
    <Panel title={doc.data.title} description={doc.data.filename} action={<Link href="/demo?view=knowledge" className="btn small">Back to Knowledge Base</Link>}>
      <div className="source-metadata">
        <div><span>Lifecycle</span><Badge>{titleCase(doc.data.status)}</Badge></div>
        <div><span>Version</span><strong>{doc.data.version}</strong></div>
        <div><span>Department</span><strong>{doc.data.department || "—"}</strong></div>
        <div><span>Effective date</span><strong>{dateLabel(doc.data.effective_date)}</strong></div>
        <div><span>Review deadline</span><strong>{dateLabel(doc.data.review_date)}</strong></div>
        <div><span>Owner</span><strong>{doc.data.owner || "—"}</strong></div>
        <div><span>Confidentiality</span><strong>{doc.data.confidentiality || "—"}</strong></div>
        <div><span>Allowed roles</span><strong>{doc.data.roles?.length ? doc.data.roles.map(code => roles.find(([item]) => item === code)?.[1] ?? code).join(", ") : "All sandbox roles"}</strong></div>
      </div>
    </Panel>
    <Panel title="Version history" description="Compare indexed versions in this policy family." action={<GitCompareArrows className="muted" size={20} />}>
      {versions.loading && <Load />}
      {versions.error && <Failure message={versions.error} retry={versions.retry} />}
      {versions.data && versions.data.length > 0 && <div className="filters">
        <label>Open version<select value={documentId} onChange={event => router.push(sourceHref(event.target.value))}>{versions.data.map(version => <option key={version.id} value={version.id}>{version.version} · {titleCase(version.status)} · {dateLabel(version.effective_date)}</option>)}</select></label>
        {versions.data.some(version => version.id !== documentId) && <label>Compare with<select value={comparisonId} onChange={event => setComparisonId(event.target.value)}><option value="">Choose a version</option>{versions.data.filter(version => version.id !== documentId).map(version => <option key={version.id} value={version.id}>{version.version} · {titleCase(version.status)}</option>)}</select></label>}
      </div>}
    </Panel>
    <div className={comparisonId ? "dashboard-middle" : ""}>
      <Panel title={comparisonId ? `Indexed chunks · ${doc.data.version}` : "Indexed chunks"} description="Chunk content is shown as source text." action={<Layers3 className="muted" size={20} />}>
        {chunks.loading && <Load />}
        {chunks.error && <Failure message={chunks.error} retry={chunks.retry} />}
        {chunks.data?.length === 0 && <Empty>This document has no indexed chunks.</Empty>}
        {chunks.data && <div className="chunk-list">{chunks.data.map(chunk => (
          <ChunkCard key={chunk.id} chunk={chunk} selection={chunk.id === chunkId} sectionRef={chunk.id === chunkId ? selected : undefined} />
        ))}</div>}
      </Panel>
      {comparisonId && <Panel title={`Comparison chunks · ${versions.data?.find(version => version.id === comparisonId)?.version ?? ""}`}>
        {comparison.loading && <Load />}{comparison.error && <Failure message={comparison.error} retry={comparison.retry} />}
        {comparison.data && <div className="chunk-list">{comparison.data.map(chunk => <ChunkCard key={chunk.id} chunk={chunk} />)}</div>}
      </Panel>}
    </div>
  </>;
}

function ChunkCard({ chunk, selection, sectionRef }: { chunk: Chunk; selection?: boolean; sectionRef?: React.Ref<HTMLElement> }) {
  return <article ref={sectionRef} className={`chunk-card ${selection ? "highlighted" : ""}`}>
    <div className="chunk-head"><strong>{chunk.section || "Document text"}</strong>{selection && <Badge tone="green">Cited source</Badge>}{chunk.suspicious && <Badge tone="amber">Suspicious content</Badge>}</div>
    <div className="chunk-meta">{chunk.page != null ? `Page ${chunk.page} · ` : ""}Version {chunk.version} · {chunk.text.length} characters{chunk.start != null && chunk.end != null ? ` · Offset ${chunk.start}–${chunk.end}` : ""}</div>
    <p>{selection ? <mark>{chunk.text}</mark> : chunk.text}</p>
    <small className="muted">Access {chunk.roles?.length ? chunk.roles.map(code => roles.find(([item]) => item === code)?.[1] ?? code).join(", ") : "All sandbox roles"}</small>
  </article>;
}
