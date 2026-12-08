# Threat model

## Assets and boundaries

Assets include document content and metadata, citation targets, control findings, review decisions, trace records, evaluation results, and the sandbox database. The browser is an untrusted API client. Files and embedded text remain untrusted through extraction and retrieval. The service owns document authorization, evidence selection, and review transitions. MCP clients can call only the registered tools with the server's startup role.

| Threat | Demo mitigation | Residual exposure and production requirement |
| --- | --- | --- |
| Restricted document retrieval | Filter document access before ranking, citation verification and source viewing. | Simulated roles are caller-selectable in the web sandbox. Integrate verified authentication and test tenant and role boundaries end to end. |
| Indirect prompt injection | Flag suspicious language, exclude suspicious chunks, and use deterministic evidence presentation. | Heuristics miss novel phrasing. Evaluate model-specific control boundaries before adding generation. |
| Citation tampering | Verify document, chunk, authorized retrieval membership, quote, location and version. | Exact provenance does not establish semantic support for inferred claims. |
| Parser resource exhaustion | Limit body bytes, document pages, content size and ZIP expansion. | Malformed formats may still consume resources. Isolate parsing workloads and enforce CPU, memory and runtime limits. |
| Review and report misuse | Validate state changes and note fields, scope workspace writes, and label reports for internal preparation. | Production needs trusted actor attribution and durable governance logs. |
| Namespace or trace disclosure | Scope sandbox records and redact content from execution traces. | Client-managed namespaces and synthetic roles are not a multitenant security boundary. Restrict access to authenticated workspace principals. |
| Fabricated or stale evidence | Assess required artifacts, validity and approvals using transparent deterministic rules. | Uploaded metadata still needs qualified human verification and appropriate attestation. |

```mermaid
flowchart LR
  Browser[Untrusted browser] --> API[Validation and sandbox actor selection]
  Files[Untrusted document bytes] --> Parse[Bounded parsing]
  Parse --> Catalog[Versioned document catalog]
  API --> ACL[Authorize and scope candidates]
  Catalog --> ACL
  ACL --> Ranking[Rank allowed evidence]
  Ranking --> Cite[Verify citation provenance]
  Cite --> Browser
  ACL --> Governance[Assess controls and validate reviews]
  Governance --> Browser
```
