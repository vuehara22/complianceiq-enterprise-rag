# ComplianceIQ

**Turn enterprise knowledge into actionable compliance intelligence.**

ComplianceIQ is a functional enterprise AI portfolio prototype. It helps security, risk, and internal audit teams trace policy answers to authorized sources, detect missing evidence and conflicting requirements, and assign human review.

The interactive demo features **Aster Vale Cloud**, a fictional U.S. B2B SaaS company. All included documents and expected findings are synthetic. Use only synthetic documents in the sandbox. The product supports internal decision-making and audit preparation.

## Interactive demo

Run the application locally using the instructions below. Open the landing page at [localhost:3000](http://localhost:3000) and select **Launch Interactive Demo**. A hosted public URL will be added after deployment approval.

1. Open **Knowledge Base** and inspect a document and its chunks.
2. Ask the assistant, “What is the current retention period for customer records?” Open the source for a cited excerpt.
3. Use **Retrieval Explorer** to compare modes supported by the runtime.
4. Select **Run Enterprise Compliance Assessment**. Drill into an evidence gap and compare the sources of a conflicting requirement.
5. Open **Human Reviews** and assign remediation. Use **Audit Preparation** to export the evidence matrix.
6. Inspect the execution trace. Switch to General Employee and confirm that restricted documents are no longer visible.
7. Use the sandbox reset to clear session changes.

## Screenshots

![ComplianceIQ Command Center](docs/screenshots/command-center.png)

[Landing page](docs/screenshots/landing.png) · [Evidence assistant](docs/screenshots/evidence-assistant.png)

## Capabilities

| Area | Implementation |
| --- | --- |
| Document intelligence | PDF, DOCX, Markdown, and UTF-8 text extraction with hashing, lifecycle metadata, configurable chunking, and source inspection |
| Retrieval | BM25 lexical retrieval, optional local MiniLM embeddings, exact cosine similarity, reciprocal rank fusion, and deterministic reranking |
| Evidence assistant | Authorized excerpts, explicit abstention, and exact quote, identity, source-location, and version verification |
| Compliance analysis | Rule-based evidence coverage and scoped policy contradiction detection against an original fictional control catalog |
| Governance | Role-filtered document access, a simulated identity switcher, human review transitions, remediation assignment, and trace inspection |
| Audit preparation | Scoped evidence checklist and CSV export |
| Evaluation | Reproducible fixture cases, measured retrieval metrics and latency, behavior checks, and compliance labels |
| Interoperability | REST/OpenAPI and a separate official MCP SDK stdio server |

## Retrieval and evidence architecture

The processing path validates and extracts each file, creates chunks with source provenance, then filters documents by the selected role and lifecycle state. BM25 ranks terms in authorized chunks. The optional local all-MiniLM-L6-v2 ONNX encoder produces normalized 384-dimensional embeddings. Hybrid mode combines BM25 and cosine rankings with reciprocal rank fusion. The final deterministic reranker uses rank, term overlap, authority, lifecycle state, and recency. Scores are heuristic.

The assistant selects relevant source excerpts and verifies exact text, retrieved membership, authorization, version, and source location. Citation integrity measures source binding. Semantic support for arbitrary generated claims is outside the verifier's scope. The demo uses deterministic evidence retrieval without an external generation service.

See [architecture](docs/ARCHITECTURE.md), [retrieval](docs/RETRIEVAL.md), and [embedding configuration](docs/EMBEDDINGS.md).

## Getting started

Use Python 3.11+ and Node.js 22+. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r backend/requirements-workflow.txt
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

In a second terminal, from the repository root:

```powershell
Set-Location frontend
npm ci
npm run dev
```

On macOS or Linux, replace PowerShell virtual environment paths with `.venv/bin/python` and use `cd`. Set `BACKEND_URL` before building or starting the frontend when the API uses an alternate origin. The default frontend address is `http://localhost:3000`. The default backend address is `http://localhost:8000` and [OpenAPI documentation](http://localhost:8000/docs) is served by FastAPI.

### Enable local semantic retrieval

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-embeddings.txt
.\.venv\Scripts\python.exe backend/scripts/download_embeddings.py
```

Restart the backend after adding the model. The pinned CPU artifact uses x86 AVX2. Use the lexical fallback on hosts that cannot load it.

For container startup, create `backend/.models/minilm` before the first run on Linux, then run `docker compose up --build` from the repository root. See [deployment](docs/DEPLOYMENT.md).

## Evaluation and tests

The Evaluation Lab runs labeled synthetic cases and displays the tested modes. A run reports available rankings and latency, citation integrity, abstention, restricted disclosure, injection checks, and deterministic assessment quality. Results describe the fixture dataset and configuration. In the recorded 52-prompt benchmark, hybrid search reached 100% Recall@5 and 0.9918 nDCG@5 over 45 ranked cases. All 54 returned citations passed integrity checks. The two restrictive role cases disclosed no restricted evidence, and the two injection fixture checks passed. See [methodology](docs/EVALUATIONS.md).

```sh
cd backend
../.venv/bin/python -m pytest
../.venv/bin/ruff check .
```

```sh
cd frontend
npm run lint
npm run typecheck
npm run build
npx playwright install chromium
npm test
```

The verified Cloud run passed 39 backend tests and five Playwright tests against both the native production frontend and the Docker Compose stack. Ruff, ESLint, TypeScript strict checking, and the Next.js production build passed.

## Assessment workflow

The guided assessment runs a bounded, typed LangGraph when the workflow dependencies are installed. The graph selects effective authorized records, indexes evidence, evaluates controls, checks policy consistency, prioritizes findings, and hands stable findings to human review. Each stage records its duration and result summary. Minimal installs execute the same deterministic nodes locally.

## MCP

Run the SDK server from `backend` with `python -m app.mcp_server`. It supports document search, policy evidence retrieval, metadata and active versions, control assessment, conflict and finding queries, review requests, and evidence checklists. See [MCP integration](docs/MCP_INTEGRATION.md).

## Security and limitations

Document authorization is enforced server-side during retrieval and citation verification. Suspicious instruction-like chunks are excluded from assistant evidence. The role selector simulates identities and is intended for a synthetic demo. A public deployment should serve only synthetic data. Production use requires verified identity and tenant isolation, isolated parsing and background jobs, normalized relational models, permission reconciliation, and an approved retention policy. See [security](docs/SECURITY.md), [data model](docs/DATA_MODEL.md), and [system design](docs/SYSTEM_DESIGN.md).

## Product and implementation

An illustrative custom engagement ranges from USD 10,000 to 40,000, subject to discovery and scope. The [product brief](docs/PRODUCT.md) and [business case](docs/BUSINESS_CASE.md) describe pilot design and hypothetical capacity estimates. No customer outcomes are represented.

**Valeria Uehara — AI Product Engineer**

[Portfolio](https://valeriauehara.com/)
