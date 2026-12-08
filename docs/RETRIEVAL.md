# Retrieval

```mermaid
flowchart LR
    Query[Query and metadata filters] --> ACL[Authorization and quarantine]
    Files[Versioned document chunks] --> ACL
    ACL --> BM25[BM25 term ranking]
    ACL --> Dense[MiniLM cosine ranking]
    BM25 --> RRF[Reciprocal rank fusion]
    Dense --> RRF
    RRF --> Relevance[Optional deterministic reranking]
    Relevance --> Results[Ranked passages with provenance]
    BM25 -. lexical mode .-> Results
    Dense -. semantic mode .-> Results
```

The lexical ranker uses BM25 with positive IDF, k1 = 1.5, and b = 0.75. The tokenizer applies Unicode normalization, lowercasing, stop-word handling, limited plural normalization, and a small set of normalized terms. The search representation combines document title, section, and extracted chunk text. BM25 statistics are computed over the authorized, eligible candidate set so restricted documents cannot influence ranked scores.

Semantic mode compares unit-normalized chunk and query vectors by dot product. This gives cosine similarity. Candidates below 0.30 cosine similarity are omitted. Hybrid mode combines the two rank lists using reciprocal rank fusion, summing `1 / (60 + rank)` for each candidate that appears in each list. Rank fusion avoids comparing raw BM25 and cosine magnitudes.

The deterministic reranker considers the original rank, query coverage across the passage and metadata, query coverage in the body, document authority, active status, and effective-date recency. It considers up to the higher of 35 or three times the requested top-k, with stable identifiers for tie-breaking. Scores are ranking heuristics. The interface can compare lexical, semantic, hybrid, and reranked results. Hybrid and semantic requests fall back to lexical with an explicit reason if the configured provider is unavailable or cannot execute.

## Access, filters, and version resolution

```mermaid
flowchart LR
    Input[Document records and request role] --> DocRole[Check document role]
    DocRole --> Metadata[Apply exact filters and lifecycle rules]
    Metadata --> ChunkRole[Check chunk role]
    ChunkRole --> Safe[Exclude flagged instruction-like passages]
    Safe --> Index[Lexical statistics and vector matching]
    Index --> Select[Verify citation permission again]
```

Retrieval accepts document ID, department, document type, owner, confidentiality, policy key, version, status, historical mode, and an ISO as-of date. Most categorical filters accept one value or a list of exact values. Default results include active, effective documents only. As-of mode resolves the latest applicable effective date within each policy family and includes active or superseded entries. Documents effective on the same day remain eligible for review. Expired artifact status affects control assessment and evidence-artifact selection. The source remains accessible to users with permissions when relevant.

Quarantined content is available to authorized document reviewers and excluded before either ranker. Responses include filtered eligible counts and no count of rejected unauthorized passages. Each invocation processes at most 4,000 eligible chunks and returns at most 20 top results. The prototype uses exact in-process computation. Larger deployments need tenant-aware candidate indexes and integration checks that enforce ACLs before scoring and source projection.

Increasing top-k improves recall at the cost of a noisier result set and longer context. The evaluation suite measures document-level ranking per labeled query and reports nDCG, recall, precision, MRR, and latency. The benchmark retains cases with shortcuts present because they represent a deliberately small synthetic corpus. Measured performance establishes a reproducible baseline for this corpus.
