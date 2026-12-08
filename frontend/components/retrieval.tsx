"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { ArrowRight, ArrowUpRight, Braces, FileText, Filter, Search, ShieldCheck, Sparkles } from "lucide-react";
import { post, querySchema, type Answer, type Hit, type Mode, type Role } from "../lib/api";
import { sourceHref } from "./knowledge";
import { Badge, Empty, Failure, Load, Panel, titleCase } from "./shared";

const examples = [
  "What is the current data retention period for customer records?",
  "Who must approve a high-risk vendor?",
  "What is the employee offboarding procedure?",
  "What documents support the backup restoration control?",
];

const modeNames: Record<Mode, string> = { lexical: "Lexical", semantic: "Semantic", hybrid: "Hybrid" };

export function Retrieval({
  role, assistant, capabilities, changed,
}: {
  role: Role; assistant: boolean; capabilities?: Record<string, unknown>; changed: () => void;
}) {
  const modes = Array.isArray(capabilities?.modes) ? capabilities.modes.filter((mode): mode is Mode => mode in modeNames) : ["lexical" as const];
  const defaultMode = capabilities?.default_mode === "hybrid" && modes.includes("hybrid") ? "hybrid" : "lexical";
  const [modeChoice, setMode] = useState<Mode | "">("");
  const mode = modeChoice && modes.includes(modeChoice) ? modeChoice : defaultMode;
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(8);
  const [rerank, setRerank] = useState(true);
  const [compare, setCompare] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [department, setDepartment] = useState("");
  const [historic, setHistoric] = useState(false);
  const [asOf, setAsOf] = useState("");
  const [result, setResult] = useState<Answer[]>([]);
  const [executedQuery, setExecutedQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function execute(question: string) {
    const parsed = querySchema.safeParse({
      query: question, mode, top_k: topK,
      filters: {
        department: department.trim() || undefined,
        historical: historic || undefined,
        as_of: asOf || undefined,
      },
      rerank,
    });
    if (!parsed.success) { setError(parsed.error.issues[0]?.message ?? "Check the query settings."); return; }
    setError("");
    setResult([]);
    setBusy(true);
    const activeModes = compare && !assistant ? modes : [mode];
    try {
      const responses = await Promise.all(activeModes.map(selected =>
        post<Answer>(assistant ? "/assistant/query" : "/search", role, { ...parsed.data, mode: selected }),
      ));
      setResult(responses);
      setExecutedQuery(parsed.data.query);
      changed();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void execute(query);
  }

  const answer = result[0];

  return <>
    <Panel className="query-panel" title={assistant ? "Ask about an enterprise policy" : "Compare retrieval results"} description={assistant ? "The assistant returns source excerpts from documents your sandbox role can access." : "Inspect retrieved chunks, original ranks, and signals for the same query."} action={assistant ? <span className="feature-icon"><Sparkles size={20} /></span> : <span className="feature-icon"><Search size={20} /></span>}>
      <form className="query-form" onSubmit={submit}>
        <label className="sr-only" htmlFor="query-field">{assistant ? "Policy question" : "Search query"}</label>
        <textarea id="query-field" maxLength={500} rows={3} placeholder={assistant ? "Ask a question about a policy or evidence record…" : "Search policies, evidence records, or procedures…"} value={query} onChange={event => setQuery(event.target.value)} />
        <div className="query-settings">
          <label>Retrieval mode <select value={mode} onChange={event => setMode(event.target.value as Mode)}>
            {Object.entries(modeNames).map(([key, label]) => <option value={key} key={key} disabled={!modes.includes(key as Mode)}>{label}{!modes.includes(key as Mode) ? " (unavailable)" : ""}</option>)}
          </select></label>
          <button className="btn small" type="button" onClick={() => setShowFilters(!showFilters)} aria-expanded={showFilters}><Filter size={15} /> Filters</button>
          <button className="btn primary query-submit" disabled={busy || !query.trim()}>{assistant ? "Find supporting evidence" : "Run retrieval"}<ArrowRight size={16} /></button>
        </div>
        {!assistant && <div className="query-toggles">
          <label>Top results <input type="number" min={1} max={20} value={topK} onChange={event => setTopK(Number(event.target.value))} /></label>
          <label><input type="checkbox" checked={rerank} onChange={event => setRerank(event.target.checked)} /> Rerank</label>
          <label><input type="checkbox" checked={compare} disabled={modes.length < 2} onChange={event => setCompare(event.target.checked)} /> Compare available modes</label>
        </div>}
        {showFilters && <div className="query-toggles">
          <label>Department <input type="text" value={department} onChange={event => setDepartment(event.target.value)} placeholder="All departments" /></label>
          <label>Effective as of <input type="date" value={asOf} onChange={event => setAsOf(event.target.value)} /></label>
          <label><input type="checkbox" checked={historic} onChange={event => setHistoric(event.target.checked)} /> Include historical versions</label>
        </div>}
        {typeof capabilities?.limitation === "string" && capabilities.limitation && <p className="form-note">{capabilities.limitation}</p>}
      </form>
      <div className="example-queries"><span>Example queries</span>{examples.map(example => <button key={example} type="button" className="example-query" onClick={() => setQuery(example)}>{example}</button>)}</div>
    </Panel>
    {busy && <Load label={assistant ? "Retrieving authorized evidence…" : "Ranking authorized document chunks…"} />}
    {error && <Failure message={error} />}
    {assistant && answer && <Panel title="Evidence response" description={executedQuery} action={<Badge tone={answer.sufficient ? "green" : "amber"}>{answer.sufficient ? "Evidence available" : "Insufficient evidence"}</Badge>}>
      <div className="answer-body">
        {answer.fallback_reason && <p className="form-note">{answer.fallback_reason}</p>}
        <p>{answer.answer}</p>
        <div className="answer-meta"><Badge tone="blue">{titleCase(answer.generation_mode ?? "Evidence retrieval")}</Badge><Badge>{modeNames[answer.mode] ?? answer.mode}</Badge></div>
        {answer.limitations && <div className="form-note">{Array.isArray(answer.limitations) ? answer.limitations.join(" ") : answer.limitations}</div>}
      </div>
      {Boolean(answer.citations?.length) && <div className="citation-list">
        <h3><ShieldCheck size={17} /> Supporting citations</h3>
        {answer.citations?.map((citation, index) => <Citation key={citation.chunk_id} citation={citation} index={index} />)}
      </div>}
      {answer.trace_id && <div className="panel-footer"><Link className="text-link" href={`/demo?view=traces&trace=${answer.trace_id}`}><Braces size={16} /> View query trace <ArrowUpRight size={15} /></Link></div>}
    </Panel>}
    {result.length > 0 && <div className={result.length > 1 ? "retrieval-compare" : ""}>
      {result.map((entry, index) => <Panel key={`${entry.mode}:${index}`} title={assistant ? "Retrieved sources" : `${modeNames[entry.mode] ?? entry.mode} results`} description={`${entry.hits.length} results · ${entry.reranking ? titleCase(entry.reranking) : "Reranking unavailable"}`} action={entry.trace_id && !assistant && <Link className="icon-link" aria-label="Open retrieval trace" href={`/demo?view=traces&trace=${entry.trace_id}`}><Braces size={18} /></Link>}>
        {entry.fallback_reason && !assistant && <p className="form-note in-panel">{entry.fallback_reason}</p>}
        {entry.filtered_count != null && <div className="form-note in-panel">{entry.filtered_count} chunks excluded before ranking</div>}
        {!entry.hits.length ? <Empty>No matching authorized chunks were retrieved.</Empty> : <div className="retrieval-results">{entry.hits.map(hit => <HitCard key={hit.chunk_id} hit={hit} />)}</div>}
      </Panel>)}
    </div>}
  </>;
}

function Citation({ citation, index }: { citation: Hit; index: number }) {
  return <div className="citation">
    <span className="citation-index">{index + 1}</span>
    <div><Link className="source-title" href={sourceHref(citation.document_id, citation.chunk_id)}>{citation.title} <ArrowUpRight size={14} /></Link>
      <div className="chunk-meta">Version {citation.version} · {citation.section || "Document text"}{citation.page != null ? ` · Page ${citation.page}` : ""}</div>
      <blockquote>{citation.quote ?? citation.excerpt ?? citation.text}</blockquote>
    </div>
    <Badge tone={citation.verified === false ? "red" : "green"}>{citation.verified === false ? "Invalid" : "Verified"}</Badge>
  </div>;
}

function HitCard({ hit }: { hit: Hit }) {
  return <article className="hit-card">
    <div className="hit-heading"><FileText size={17} /><Link className="source-title" href={sourceHref(hit.document_id, hit.chunk_id)}>{hit.title} <ArrowUpRight size={14} /></Link></div>
    <div className="chunk-meta">Version {hit.version} · {hit.section || "Document text"}{hit.page != null ? ` · Page ${hit.page}` : ""}</div>
    <p>{hit.text}</p>
    <div className="answer-meta"><Badge>Rank {hit.rank}</Badge><Badge>Original rank {hit.retrieval_rank}</Badge>{hit.fused_rank != null && <Badge>Fused rank {hit.fused_rank}</Badge>}{hit.lexical_score != null && <Badge>BM25 {hit.lexical_score.toFixed(3)}</Badge>}{hit.semantic_score != null && <Badge>Cosine {hit.semantic_score.toFixed(3)}</Badge>}{hit.relevance != null && <Badge>Rerank {hit.relevance.toFixed(3)}</Badge>}</div>
  </article>;
}
