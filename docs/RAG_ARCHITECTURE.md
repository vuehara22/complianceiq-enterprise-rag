# Evidence assistant architecture

The default assistant is extractive. It quotes authorized document passages and returns verified references. It uses a sentence model for retrieval when installed. No language model generates prose, rewrites a query, or chooses a tool. The API reports its executed retrieval and generation modes separately.

```mermaid
sequenceDiagram
    participant U as Analyst
    participant API as Workspace API
    participant K as Knowledge service
    participant I as Authorized candidate set
    participant V as Citation validator
    U->>API: Question, sandbox role, retrieval mode, filters
    API->>K: Document records and validated request
    K->>I: Filter role, lifecycle, metadata, and quarantine
    I-->>K: Eligible passages and provenance
    K->>K: Rank using BM25, MiniLM cosine, or RRF
    K->>K: Select substantive exact excerpts
    K->>V: Candidate excerpts plus retrieval membership
    V-->>K: Verified references
    K-->>API: Excerpts or explicit abstention
    API-->>U: Evidence, source links, and execution trace ID
```

Query normalization applies Unicode NFKC, collapses whitespace, and caps the input. A deterministic splitter handles explicit independent questions and parallel measured clauses. Each clause retrieves a bounded set of candidates. The assistant can include several sources when a question contains multiple clauses or independent sources state requirements for the same measured topic. It does not provide a definitive requirement when verified active excerpts disagree in the same declared scope.

Evidence selection checks body text and query overlap. Measured questions require a stated quantity or recurrence. Requests for supporting artifacts require a current, active, approved evidence or assessment document with matching terms. Editorial text in a policy can define what evidence should exist. Such text does not establish that an artifact was collected. When a requested clause lacks sufficient support, the response abstains and provides no citations.

The default excerpts are limited to 450 characters each and the assistant selects at most one citation per source document. A measurable policy question can retrieve a slightly wider candidate set to find comparable requirements. It includes the cited passages in the returned evidence set, even when a supplemental cited passage appears beyond the initial top-k. Top-k in the dedicated search endpoint remains a strict response limit.

## Citation integrity

```mermaid
flowchart LR
    A[Candidate citation] --> B[Document and chunk IDs resolve]
    B --> C[Source was in the authorized retrieved set]
    C --> D[Exact quote matches source chunk]
    D --> E[Document and chunk versions agree]
    E --> F[Page and section match source provenance]
    F --> G[Verified citation]
    B -. any check fails .-> R[Reject citation]
    C -.-> R
    D -.-> R
    E -.-> R
    F -.-> R
```

The source viewer opens the exact chunk. PDF page numbers refer to the source file. DOCX, Markdown, and text use section references. Citation verification checks integrity and exact textual support. It makes no entailment assessment of content in the source.

A future generative integration would require server-side configuration, a strict context token budget, validated response schemas, citation mapping, abstention, and separate evaluation of supported claims. Current prototype responses have no generation token usage or model-generation cost.
