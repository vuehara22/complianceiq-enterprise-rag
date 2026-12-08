# Architecture

ComplianceIQ is a synthetic compliance intelligence sandbox for Aster Vale Cloud. Next.js presents the evidence and review workflow. FastAPI runs deterministic services, exposes OpenAPI, and records role-scoped execution data. SQLAlchemy persists mutable sandbox aggregates. The official MCP SDK exposes selected services to a separate stdio client.

```mermaid
flowchart TD
  Files[PDF / DOCX / Markdown / TXT] --> Parse[Validate, hash and extract]
  Parse --> Chunk[Chunk with page, section and version metadata]
  Chunk --> ACL[Scope documents by role and lifecycle]
  ACL --> BM25[BM25 and metadata filters]
  ACL --> Semantic[Optional local embedding and exact vector similarity]
  BM25 --> Fusion[Rank fusion when both modes run]
  Semantic --> Fusion
  Fusion --> Rerank[Deterministic reranking]
  Rerank --> Evidence[Evidence selection and abstention]
  Evidence --> Verify[Citation integrity checks]
  ACL --> Controls[Declared evidence and policy consistency rules]
  Controls --> Human[Review and remediation]
  Human --> Reports[Audit preparation export]
  Verify --> Traces[Execution traces]
  Reports --> Traces
  Evaluate[Labeled synthetic evaluations] --> Evidence
  Evaluate --> Controls
```

See [system design](SYSTEM_DESIGN.md), [data model](DATA_MODEL.md), and [deployment](DEPLOYMENT.md) for implementation boundaries and the production path. Deterministic evidence summaries use source excerpts. They provide decision support. Production integration requires identity, storage, tenant boundaries, and qualified review of customer controls.
