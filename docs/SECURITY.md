# Security and AI governance

The application is a synthetic portfolio sandbox. The demo identity headers let visitors explore simulated access roles. A random workspace UUID scopes uploads and mutations for normal demo use. This UUID is a sandbox namespace rather than an authenticated credential. Keep confidential customer material out of the demo.

## Technical boundaries

- Server-side access checks filter documents before retrieval and protected source lookup. Citations are validated against the authorized candidate set and original text. Assessment and reporting operate on the role-visible corpus.
- The ingestion path limits request and extracted content size, validates file formats and extensions, and bounds PDF and Word parsing. Uploaded content is parsed as data. The demo requires digital text for document extraction.
- The default assistant selects and presents evidence deterministically. Suspicious instruction-like chunks are flagged and excluded from the retrieval path. Document text has no access to an execution engine or privileged mutation tools.
- Review state changes require an authorized sandbox role, accepted transitions, and attributable review notes in stored history. Reports preserve review status and assessment scope.
- CORS has a configured origin allowlist. For public deployment, apply platform rate limits, body size limits, CPU and memory isolation, and explicit HTTPS routing. Enforce upload and evaluation quotas.
- Traces store event identifiers, role, mode, candidate identifiers, timings, and citation counts. Production handling should evaluate the sensitivity of those identifiers and enforce role-scoped trace retention.
- Embeddings run locally. The model setup script downloads pinned model artifacts. That step sends no uploaded evidence to a model provider.
- The API reads runtime values from environment variables. Keep production secrets in the deployment platform's secret store and separate client-visible environment values from backend credentials.

## Verification completed on December 8, 2026

The backend uses test cases for restricted source and citation access, validated request bodies, sandbox isolation, and review mutations. The synthetic evaluation measures instruction exclusion and restricted evidence disclosures with labeled cases. The installed Python dependency snapshot returned no known vulnerabilities in a `pip-audit` run. A working-tree scan for common API key, private key and GitHub token signatures returned no matches. Recheck dependencies and scan Git history after the initial commit and before external publication.

## Production gates

Integrate a verified identity provider and map server-verified claims to workspace memberships and fine-grained policy. Replace client-selected roles with trusted roles, bind sandbox-like namespaces to authenticated principals, and apply access checks to source objects, indexes, citations, reports, and cached results. Move uploads to tenant-scoped encrypted object storage, parse through a sandboxed queue with quarantine and malware scanning, test dependency updates, and configure backup, delete, and restore policies. Use field-level redaction where the sensitivity model requires it. Keep authorization tests in CI and include ACL change propagation in integration tests.

Before serving external model traffic, obtain approval for the vendor and data-processing purposes, define the allowed scope for outbound evidence, and test that retrieved text has no control over system instructions or tool capabilities. The deterministic demo does not model regulatory compliance or independently certify controls.
