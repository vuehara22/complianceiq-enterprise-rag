# Data model

The demo stores mutable aggregates in the SQLAlchemy `sandbox_records` table. The composite primary key is namespace, kind, and key. Each record has a typed service payload, an optimistic revision counter, and a timestamp. Server-side session queries bind the UUID namespace. A sandbox reset deletes its rows in a single transaction. Each assessment, evaluation, and review decision commits its execution trace in the same transaction as its result. Seed documents are read-only.

```mermaid
erDiagram
  SANDBOX_RECORD {
    string namespace PK
    string kind PK
    string key PK
    json payload
    int revision
    datetime touched
  }
```

Document payloads include version, ACL, chunks, and the source content hash. Immutable fixture manifests store structured control requirements, evidence declarations, and expected labels. Assessments hold computed findings, conflicts, and trace references. Reviews retain history and remediation assignments. Trace payloads store IDs and counts. Evaluation runs store the executed configuration and results.

For a production migration, create normalized tenant, document, document version, document permission, chunk, embedding configuration, control framework, control, evidence record, assessment, finding, conflict, review, remediation, retrieval, citation, evaluation dataset/run, and audit event tables. Add tenant-scoped foreign keys, unique indexes for content hashes and version identities, and transactional review/event writes. SQLite JSON aggregates do not enforce these proposed relationships. Use Alembic-managed PostgreSQL migrations and pgvector when appropriate. Backfill normalized tables and compare row counts and scoped query results before switching connections.
