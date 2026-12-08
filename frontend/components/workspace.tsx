"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  Activity, ArrowUpRight, BookOpen, Braces, Calculator, ChartNoAxesCombined,
  ChevronDown, CircleHelp, ClipboardCheck, FileCheck2, Files, GitCompareArrows,
  LayoutDashboard, Menu, PanelTop, RotateCcw, Search, Shield, Sparkles, UserRound,
  UsersRound, Workflow, X,
} from "lucide-react";
import { canWrite, post, roles, type Assessment, type Dashboard, type RecordData, type Role } from "../lib/api";
import { Brand } from "./brand";
import { CommandCenter } from "./dashboard";
import { AssessmentView, AuditPreparation, ControlFramework, PolicyConflicts, Reviews } from "./governance";
import { BusinessImpact } from "./impact";
import { Intelligence, Knowledge } from "./knowledge";
import { Architecture, EvaluationLab, Traces } from "./lab";
import { Retrieval } from "./retrieval";
import { Failure, Load, useResource } from "./shared";

const groups = [
  {
    label: "Workspace",
    links: [
      { key: "overview", title: "Command Center", icon: LayoutDashboard, blurb: "Monitor policy health, evidence coverage, and review activity." },
      { key: "knowledge", title: "Knowledge Base", icon: BookOpen, blurb: "Browse and upload synthetic enterprise documents." },
      { key: "intelligence", title: "Document Intelligence", icon: Files, blurb: "Inspect indexed chunks, source metadata, and versions." },
      { key: "assistant", title: "AI Assistant", icon: Sparkles, blurb: "Find answers and inspect the source evidence behind them." },
      { key: "retrieval", title: "Retrieval Explorer", icon: Search, blurb: "Compare retrieval modes and inspect ranking signals." },
    ],
  },
  {
    label: "Governance",
    links: [
      { key: "controls", title: "Control Framework", icon: Shield, blurb: "Review fictional control requirements and supporting evidence." },
      { key: "assessment", title: "Compliance Assessment", icon: ClipboardCheck, blurb: "Detect synthetic evidence gaps and potential policy issues." },
      { key: "conflicts", title: "Policy Conflicts", icon: GitCompareArrows, blurb: "Compare incompatible requirements in related active policies." },
      { key: "evidence", title: "Evidence Center", icon: FileCheck2, blurb: "Open evidence records available to the selected role." },
      { key: "reviews", title: "Human Reviews", icon: UsersRound, blurb: "Confirm findings, record decisions, and assign remediation." },
      { key: "audit", title: "Audit Preparation", icon: PanelTop, blurb: "Generate a scoped checklist and export evidence coverage." },
    ],
  },
  {
    label: "Platform",
    links: [
      { key: "evaluation", title: "Evaluation Lab", icon: ChartNoAxesCombined, blurb: "Inspect benchmark results from actual synthetic evaluations." },
      { key: "traces", title: "Execution Traces", icon: Braces, blurb: "Investigate the operations performed by the workspace." },
      { key: "impact", title: "Business Impact", icon: Calculator, blurb: "Model the labor capacity your team could recover." },
      { key: "architecture", title: "Architecture", icon: Workflow, blurb: "Inspect the path from source documents to reviewable findings." },
    ],
  },
] as const;

export function Workspace() {
  const params = useSearchParams();
  const router = useRouter();
  const requestedView = params.get("view");
  const active = groups.flatMap(group => [...group.links]).find(link => link.key === requestedView) ?? groups[0].links[0];
  const view = active.key;
  const [selectedRole, setRole] = useState<Role | null>(null);
  const role = selectedRole ?? "admin";
  const [refresh, setRefresh] = useState(0);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [result, setResult] = useState<Assessment>();
  const [running, setRunning] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const resetDialog = useRef<HTMLDialogElement>(null);
  const dashboard = useResource<Dashboard>(selectedRole && view === "overview" ? "/dashboard" : null, role, refresh);
  const capabilities = useResource<RecordData>(selectedRole && ["assistant", "retrieval", "architecture"].includes(view) ? "/capabilities" : null, role, refresh);
  const markChanged = () => setRefresh(value => value + 1);

  useEffect(() => {
    const stored = window.localStorage.getItem("complianceiq-role");
    setRole(roles.some(([code]) => code === stored) ? stored as Role : "admin");
  }, []);

  useEffect(() => {
    // The document viewer scrolls to a cited chunk after the source has loaded.
    if (!params.get("chunk")) window.scrollTo({ top: 0 });
  }, [params]);

  function changeRole(next: Role) {
    window.localStorage.setItem("complianceiq-role", next);
    setRole(next);
    setResult(undefined);
    setError("");
    setNotice(`Sandbox role switched to ${roles.find(([code]) => code === next)?.[1]}.`);
  }

  async function runAssessment() {
    if (!canWrite(role)) {
      setError("Select Administrator or Compliance Analyst to run the assessment.");
      return;
    }
    setError(""); setNotice(""); setRunning(true);
    try {
      const assessment = await post<Assessment>("/assessments/run", role);
      setResult(assessment);
      markChanged();
      router.push("/demo?view=assessment");
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setRunning(false);
    }
  }

  async function resetDemo() {
    setError(""); setNotice(""); setResetting(true);
    try {
      await post("/demo/reset", role);
      setResult(undefined);
      markChanged();
      setNotice("The sandbox was reset. Synthetic documents are ready.");
      resetDialog.current?.close();
      router.push("/demo");
    } catch (failure) {
      setError((failure as Error).message);
      resetDialog.current?.close();
    } finally {
      setResetting(false);
    }
  }

  if (!selectedRole) return <main className="workspace-loading"><Load /></main>;

  return <div className="workspace">
    <a href="#workspace-content" className="skip-link">Skip to workspace content</a>
    <aside className={`sidebar ${mobileMenu ? "expanded" : ""}`}>
      <div className="sidebar-header"><Brand /><button className="sidebar-close icon-link" onClick={() => setMobileMenu(false)} aria-label="Close navigation"><X size={20} /></button></div>
      <div className="sidebar-company"><span className="company-mark">AV</span><span><strong>Aster Vale Cloud</strong><small>Demo workspace</small></span></div>
      <nav className="sidebar-nav" aria-label="Workspace navigation">
        {groups.map(group => <div className="sidebar-group" key={group.label}>
          <div className="nav-label">{group.label}</div>
          {group.links.map(({ key, title, icon: Icon }) => <Link key={key} href={key === "overview" ? "/demo" : `/demo?view=${key}`} aria-current={view === key ? "page" : undefined} onClick={() => {setMobileMenu(false); setError(""); setNotice("");}}>
            <Icon size={17} strokeWidth={1.75} /> <span>{title}</span>
          </Link>)}
        </div>)}
      </nav>
      <div className="sidebar-bottom"><Link href="/" className="sidebar-external"><CircleHelp size={16} /> About ComplianceIQ <ArrowUpRight size={14} /></Link></div>
    </aside>
    {mobileMenu && <button className="mobile-scrim" aria-label="Close navigation menu" onClick={() => setMobileMenu(false)} />}
    <div className="workspace-body">
      <header className="workspace-bar">
        <div className="workspace-breadcrumb"><button className="icon-link sidebar-toggle" onClick={() => setMobileMenu(true)} aria-label="Open navigation menu"><Menu size={20} /></button><span>Workspace</span><span className="breadcrumb-divider">/</span><strong>{active.title}</strong></div>
        <div className="workspace-actions">
          <button className="btn small reset-button" onClick={() => resetDialog.current?.showModal()} disabled={running} title="Reset demo"><RotateCcw size={15} /><span>Reset demo</span></button>
          <label className="role-select"><UserRound size={15} /><span className="sr-only">Sandbox role</span><select value={role} onChange={event => changeRole(event.target.value as Role)} title="Sandbox identity simulation" disabled={running || resetting}>
            {roles.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
          </select><ChevronDown size={14} /></label>
        </div>
      </header>
      <main id="workspace-content" className="workspace-content">
        <div className="page-title-row">
          <div><h1>{active.title}</h1><p>{active.blurb}</p></div>
          <span className="sandbox-indicator" title="Role changes simulate identity within this synthetic workspace"><Activity size={14} /> Demo sandbox</span>
        </div>
        {error && <Failure message={error} />}
        {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice("")} className="icon-link" aria-label="Dismiss notification"><X size={15} /></button></div>}
        <div className="workspace-stack" key={`${role}:${view}:${params.toString()}`}>
          {view === "overview" && <CommandCenter {...dashboard} dashboard={dashboard.data} run={runAssessment} running={running} />}
          {view === "knowledge" && <Knowledge role={role} changed={markChanged} refresh={refresh} initialFilter={params.get("filter") ?? undefined} />}
          {view === "evidence" && <Knowledge role={role} changed={markChanged} refresh={refresh} evidenceOnly />}
          {view === "intelligence" && <Intelligence role={role} refresh={refresh} documentId={params.get("doc")} chunkId={params.get("chunk")} />}
          {view === "assistant" && <Retrieval role={role} capabilities={capabilities.data} changed={markChanged} assistant />}
          {view === "retrieval" && <Retrieval role={role} capabilities={capabilities.data} changed={markChanged} assistant={false} />}
          {view === "controls" && <ControlFramework role={role} refresh={refresh} />}
          {view === "assessment" && <AssessmentView role={role} refresh={refresh} result={result} run={runAssessment} running={running} />}
          {view === "conflicts" && <PolicyConflicts role={role} refresh={refresh} />}
          {view === "reviews" && <Reviews role={role} refresh={refresh} selectedId={params.get("review")} changed={markChanged} />}
          {view === "audit" && <AuditPreparation role={role} refresh={refresh} />}
          {view === "evaluation" && <EvaluationLab role={role} refresh={refresh} changed={markChanged} />}
          {view === "traces" && <Traces role={role} refresh={refresh} selected={params.get("trace")} />}
          {view === "impact" && <BusinessImpact />}
          {view === "architecture" && <Architecture capabilities={capabilities.data} />}
        </div>
        <footer className="workspace-footer">ComplianceIQ · Synthetic portfolio demonstration · Sandbox identity simulation</footer>
      </main>
    </div>
    <dialog ref={resetDialog} className="dialog reset-dialog" aria-labelledby="reset-title">
      <div className="dialog-head"><h2 id="reset-title">Reset this demo session?</h2><button className="icon-link" aria-label="Close reset dialog" onClick={() => resetDialog.current?.close()}><X size={19} /></button></div>
      <p className="dialog-note">This clears your uploads, recorded assessments, review decisions, and traces. The initial synthetic corpus remains available.</p>
      <div className="dialog-actions"><button className="btn" onClick={() => resetDialog.current?.close()} disabled={resetting}>Cancel</button><button className="btn primary" onClick={resetDemo} disabled={resetting}>{resetting ? "Resetting…" : "Reset this session"}</button></div>
    </dialog>
  </div>;
}
