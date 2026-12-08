# System design

The single FastAPI process serves role-scoped knowledge and deterministic analysis. The Next.js application proxies REST to that process. The MCP process invokes internal services on seeded synthetic data.

```mermaid
flowchart LR
  User --> NextJS
  NextJS --> FastAPI
  FastAPI --> Core[Retrieval and compliance services]
  FastAPI --> SQLite
  MCPClient --> MCP
  MCP --> Core
  Core --> Corpus[Synthetic fixture corpus]
  Core --> Encoder[Optional local ONNX encoder]
```

SQLite is suitable for a single-machine sandbox. Optimistic record versions catch conflicting review updates, while document hash keys enforce duplicate upload rejection inside each session. Reads also apply an inactivity cutoff for persisted records. Production ingestion would put original objects into encrypted storage, validate content in isolated workers, and use an outbox or durable jobs to keep metadata and indexes consistent. An idempotent worker should backfill updated sources and revoke access immediately when source permissions change.

The retrieval path filters by document permissions before scoring. Active versions are preferred and historical access is explicit. The index uses compatible, normalized real model vectors when configured, with exact vector scoring over the scoped corpus. Production scaling could use an authorization-aware vector database and per-tenant indexes, with indexes rebuilt by model version. Establish operational latency and concurrency targets before changing the retrieval infrastructure.

Production availability requires backups and tested restoration for both source metadata and object storage. Rebuild derived indexes from canonical sources after a disaster. When adding generation, cap tokens and time, make external processing opt-in, and measure model costs separately from indexing and retrieval latency.
