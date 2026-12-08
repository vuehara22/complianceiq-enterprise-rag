# Embedding providers

ComplianceIQ supports a local pinned sentence-embedding model, an explicitly configured OpenAI-compatible embedding endpoint, and a lexical-only fallback. The local demo sends no documents or queries to a model service.

## Local model

The model is `sentence-transformers/all-MiniLM-L6-v2` at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The setup script downloads a 23 MB quantized CPU ONNX model and tokenizer, then validates both SHA-256 hashes. Inference uses ONNX Runtime on CPU, batches up to 32 examples, truncates to 256 wordpiece tokens, attention-mask mean-pools token vectors, and L2-normalizes 384-dimensional results. The provider verifies each batch's output dimensions and rejects invalid values. The demonstrated build used the pinned AVX2 artifact on x86-64; a platform that cannot initialize the artifact defaults to BM25.

From the repository root:

```sh
python -m pip install -r backend/requirements-embeddings.txt
python backend/scripts/download_embeddings.py
```

The server locates artifacts in `backend/.models/minilm` or in `COMPLIANCEIQ_MODEL_DIR`. `COMPLIANCEIQ_EMBEDDINGS=off` explicitly disables semantic retrieval. Restart after changing provider configuration or installing the model. Inspect `GET /api/v1/capabilities` to verify the available modes and identifier. The default model and tokenizer are open model artifacts distributed separately by their upstream project. Their weights are excluded from the repository and the lexical-default container.

The prototype assembles an authorized vector matrix on demand and uses NumPy exact cosine search. Its bounded 4,096-entry process-local cache is keyed by SHA-256 of the model input and holds vectors, not raw input strings. Cache contents and scores are scoped to each model instance, and the index version identifies the pinned model, artifact family, pooling, context limit, and normalization. The API exposes the index version for search executions. The index is rebuilt from current authorized chunks, so stale cached values are never eligible after a source is superseded or removed from the candidate set. No persistent vector store is required for the synthetic corpus. Embeddings can encode source information and need the same data-retention and access controls as their source in production.

## Opt-in external embeddings

Set the following server environment variables to configure an external provider:

| Variable | Meaning |
|---|---|
| `COMPLIANCEIQ_EMBEDDINGS=external` | Enables the alternate provider |
| `COMPLIANCEIQ_EMBEDDING_ENDPOINT` | Full HTTPS embeddings endpoint URL, such as the provider’s `/v1/embeddings` route |
| `COMPLIANCEIQ_EMBEDDING_MODEL` | Provider-side embedding model identifier |
| `COMPLIANCEIQ_EMBEDDING_DIMENSION` | Expected output width, 1 through 4,096 |
| `COMPLIANCEIQ_EMBEDDING_API_KEY` | Server-side secret injected by the deployment environment |

An external provider receives the normalized query plus authorized document text. It receives no document from outside the eligible candidate set. The client disables redirects, bounds timeouts and corpus size, and checks indexes, vector shape, finite values, and nonzero norms before ranking. Configuration is disabled by default and the benchmark uses the local model. Provider-specific terms, retention behavior, availability, and cost are deployment decisions. The live external route requires independent verification with the selected account and model.

For a larger corpus, a persistent vector deployment should store a content hash, chunk revision, model identifier and version, vector dimension, tenant ID, authorization scope, and indexing status. Use separate namespaces for incompatible model versions. Reindex and reevaluate with the new model before switching live queries. Coordinate model swaps and source deletion across the lexical and vector stores. PostgreSQL with pgvector is one production option.
