import Link from "next/link";
import {
  ArrowDownRight, ArrowRight, ArrowUpRight, BookOpen, Check, ChevronRight,
  CircleDot, FileStack, Files, Fingerprint, GitCompareArrows, Layers,
  ListChecks, Search, Shield, Workflow,
} from "lucide-react";
import { Brand } from "../components/brand";

const useCases = [
  [Search, "Find the governing policy", "Search authorized policies and inspect the exact passage, version, and source behind each answer."],
  [GitCompareArrows, "Investigate policy conflicts", "Compare incompatible requirements side by side, with scope and effective dates visible for review."],
  [ListChecks, "Prepare an evidence checklist", "Trace control requirements to available records, assign missing evidence, and export an audit preparation report."],
] as const;

export default function Landing() {
  return (
    <div className="site">
      <header className="site-header">
        <nav className="site-container site-nav" aria-label="Main navigation">
          <Brand />
          <div className="site-nav-links">
            <a href="#capabilities">Capabilities</a>
            <Link href="/demo?view=architecture">Architecture</Link>
            <Link href="/demo?view=evaluation">Evaluations</Link>
          </div>
          <Link className="btn primary" href="/demo">Launch demo <ArrowUpRight size={16} /></Link>
        </nav>
      </header>

      <main>
        <section className="site-hero">
          <div className="site-container hero-grid">
            <div>
              <div className="eyebrow landing-kicker"><i /> Enterprise compliance intelligence</div>
              <h1>Turn enterprise knowledge into actionable compliance intelligence.</h1>
              <p>Evidence-backed enterprise AI that identifies policy gaps, reduces audit preparation work and makes critical organizational knowledge accessible to authorized teams.</p>
              <div className="hero-actions">
                <Link href="/demo" className="btn primary">Launch Interactive Demo <ArrowRight size={17} /></Link>
                <Link href="/demo?view=architecture" className="btn outline-light">Explore RAG Architecture</Link>
              </div>
              <div className="hero-note"><CircleDot size={15} /> Functional portfolio prototype · Synthetic documents only</div>
            </div>
            <div className="hero-art" aria-label="Diagram showing enterprise documents moving through authorized retrieval to verified citations and human review">
              <div className="hero-art-head"><span><i /><i /><i /></span><span>CONTROL WORKFLOW</span><Workflow size={16} /></div>
              <div className="hero-art-content">
                <div className="flow-box"><span className="flow-icon"><Files size={23} /></span><span><small>SOURCE MATERIAL</small><strong>Policies &amp; evidence</strong></span><ArrowDownRight size={18} /></div>
                <div className="flow-line" />
                <div className="flow-box flow-active"><span className="flow-icon"><Fingerprint size={23} /></span><span><small>ACCESS BOUNDARY</small><strong>Authorized retrieval</strong></span><ArrowDownRight size={18} /></div>
                <div className="flow-line" />
                <div className="flow-box"><span className="flow-icon"><BookOpen size={23} /></span><span><small>TRACEABLE OUTPUT</small><strong>Verified source citations</strong></span><ArrowDownRight size={18} /></div>
                <div className="flow-foot"><Check size={15} /> Findings stay subject to human review.</div>
              </div>
            </div>
          </div>
        </section>

        <section id="capabilities" className="site-container site-section">
          <div className="eyebrow">From fragmented records to reviewable evidence</div>
          <h2>Know what you have.<br />See what&rsquo;s missing.</h2>
          <p className="section-lead">When policies live in separate drives and evidence is collected by hand, teams spend time finding records and still miss overdue reviews or conflicting requirements.</p>
          <div className="use-grid">
            {useCases.map(([Icon, title, description]) => (
              <article className="use-card" key={title}>
                <span className="feature-icon"><Icon size={22} /></span>
                <h3>{title}</h3><p>{description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="site-soft">
          <div className="site-container site-section detail-grid">
            <article>
              <Shield className="section-icon" size={25} />
              <h2>Govern retrieval at the source.</h2>
              <p>Document-level permissions constrain retrieval. Citations include excerpts and version metadata, and the demo records review decisions and execution traces.</p>
              <Link className="text-link" href="/demo?view=evaluation">View Evaluation Results <ChevronRight size={16} /></Link>
            </article>
            <article>
              <Layers className="section-icon" size={25} />
              <h2>Estimate time your team could recover.</h2>
              <p>Model document search, review, and audit preparation hours with your own assumptions. The calculator shows recovered labor capacity and an illustrative payback period.</p>
              <Link className="text-link" href="/demo?view=impact">Open the Business Impact calculator <ChevronRight size={16} /></Link>
            </article>
          </div>
        </section>

        <section className="site-container site-section">
          <div className="site-cta"><FileStack size={32} /><div>
            <h2>Build around your policies and evidence.</h2>
            <p>Explore a scoped implementation for your team&rsquo;s control framework, document sources, and approval workflows.</p>
          </div><a href="https://valeriauehara.com/" className="btn primary">Discuss Your Implementation <ArrowUpRight size={17} /></a></div>
        </section>
      </main>
      <footer className="site-footer"><div className="site-container"><Brand /><a href="https://valeriauehara.com/">Valeria Uehara <ArrowUpRight size={14} /></a></div></footer>
    </div>
  );
}
