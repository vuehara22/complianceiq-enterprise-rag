# MCP integration

ComplianceIQ exposes ten structured tools through the official MCP Python SDK over stdio. The server uses the same knowledge and compliance functions as REST and ingests the original synthetic fixture corpus once per process. The web application calls those internal services directly. Its workspace, uploads, and persisted reviews live in the REST application.

From `backend`, using the project virtual environment:

```text
python -m app.mcp_server
python -m pytest tests/test_mcp.py
```

Configure a client with a command pointing to the virtual environment's Python executable and arguments `-m app.mcp_server`. Set the client working directory to `backend`, or add that directory to the client process's `PYTHONPATH`. Optionally set `COMPLIANCEIQ_MCP_ROLE` before starting the process. The default is `employee`. The role is fixed at startup and excluded from client tool inputs. Run this local demo server with synthetic data.

| Tool | Purpose |
| --- | --- |
| `search_enterprise_documents` | Rank role-authorized synthetic chunks. |
| `retrieve_policy_evidence` | Return an evidence summary and source citations. |
| `get_document_metadata` | Read one visible document's metadata. |
| `get_active_policy_version` | Resolve an effective policy version, or report ambiguity. |
| `list_compliance_controls` | List the fictional control catalog. |
| `assess_control_evidence` | Assess one control in the caller's authorized scope. |
| `detect_policy_conflicts` | Report contradictions involving authorized policies. |
| `list_compliance_findings` | List role-scoped findings. |
| `create_review_request` | Queue an open review for authorized privileged roles. |
| `generate_evidence_checklist` | Generate role-scoped audit preparation materials. |

All tools return a Pydantic output envelope with either typed `data` or an `error` containing a code and message. The official SDK advertises tool-specific schemas for hits, citations, policy metadata, controls, findings, conflicts, review requests, and evidence checklists. Input schemas restrict query and identifier lengths, retrieval mode, result count, and review text. An inaccessible document shares the response for an absent document. Review requests are deduplicated and scoped to one process, with a queue ceiling of 100. They expire when that MCP process exits.

A production MCP integration would use a separately authenticated transport, trusted identity and workspace claims, object-level checks against current data, durable review mutations and centralized audit logging.
