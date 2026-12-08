"""ComplianceIQ REST interface and sandbox workflow orchestration."""

import csv
import json
import os
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from io import StringIO
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi import Query as QueryParameter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from starlette.types import ASGIApp, Receive, Scope, Send

from app import compliance, contracts, knowledge
from app.db import Base, SandboxRecord, Session, engine

Base.metadata.create_all(engine)
app = FastAPI(
    title="ComplianceIQ",
    version="0.1.0",
    description="Synthetic compliance intelligence sandbox",
)


class LimitRequestBody:
    """Bound actual bytes before multipart or JSON parsing."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        limit = (
            5 * 1024 * 1024 + 64 * 1024
            if scope["path"].endswith("/upload")
            else 64 * 1024
        )
        buffered = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            buffered.extend(message.get("body", b""))
            if len(buffered) > limit:
                await JSONResponse(
                    {"detail": "Request body is too large."}, status_code=413
                )(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        payload = bytes(buffered)
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(LimitRequestBody)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Demo-Role", "X-Demo-Session"],
)
api = "/api/v1"
Role = Literal["admin", "compliance", "security", "finance", "employee", "auditor"]
ReviewStatus = Literal[
    "Open", "In Review", "Confirmed", "Rejected", "Remediation Required", "Resolved"
]
Strategy = Literal["heading", "paragraph", "fixed"]
DEFAULT_NAMESPACE = "00000000-0000-0000-0000-000000000000"
WRITERS = {"admin", "compliance"}
UPLOAD_LIMIT = 5 * 1024 * 1024
EVALUATION_LOCK = Lock()
RETRIEVAL_SLOTS = BoundedSemaphore(4)
INGESTION_SLOTS = BoundedSemaphore(2)


@dataclass
class Actor:
    namespace: str
    role: Role


def actor(
    x_demo_session: Annotated[UUID | None, Header()] = None,
    x_demo_role: Annotated[Role, Header()] = "compliance",
) -> Actor:
    return Actor(
        str(x_demo_session) if x_demo_session else DEFAULT_NAMESPACE, x_demo_role
    )


Identity = Annotated[Actor, Depends(actor)]


def can_write(who: Actor) -> None:
    if who.role not in WRITERS:
        raise HTTPException(403, "This sandbox role cannot change compliance records.")


def require_session(who: Actor) -> None:
    if who.namespace == DEFAULT_NAMESPACE:
        raise HTTPException(
            400, "Provide a unique X-Demo-Session UUID for sandbox changes."
        )


def persist(session, who, kind, key, payload):
    existing = session.get(SandboxRecord, (who.namespace, kind, key))
    if existing:
        existing.payload = payload
        existing.touched = datetime.now(UTC)
    else:
        session.add(
            SandboxRecord(namespace=who.namespace, kind=kind, key=key, payload=payload)
        )


@app.exception_handler(StaleDataError)
@app.exception_handler(IntegrityError)
async def concurrent_change(_request, _error):
    return JSONResponse(
        {"detail": "A concurrent change occurred. Refresh and retry."}, status_code=409
    )


def records(who, kind, limit=250):
    with Session() as session:
        return list(
            session.scalars(
                select(SandboxRecord.payload)
                .where(
                    SandboxRecord.namespace == who.namespace,
                    SandboxRecord.kind == kind,
                    SandboxRecord.touched >= datetime.now(UTC) - timedelta(days=7),
                )
                .order_by(SandboxRecord.touched.desc())
                .limit(limit)
            )
        )


@lru_cache(maxsize=1)
def seed():
    return tuple(compliance.seed_documents())


def documents(who):
    return [*seed(), *records(who, "document")]


def visible_documents(who):
    return [
        {
            **doc,
            "chunks": [
                chunk for chunk in doc["chunks"] if knowledge.allowed(chunk, who.role)
            ],
        }
        for doc in documents(who)
        if knowledge.allowed(doc, who.role)
    ]


def visible_document(who, identifier):
    for document in visible_documents(who):
        if document["id"] == identifier:
            return document
    raise HTTPException(404, "Document was not found.")


def metadata(document):
    return {
        key: value
        for key, value in document.items()
        if key not in {"chunks", "requirements"}
    }


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Query(StrictInput):
    query: str = Field(min_length=2, max_length=500)
    mode: Literal["lexical", "semantic", "hybrid"] = "hybrid"
    top_k: int = Field(8, ge=1, le=20)
    filters: dict[str, str | bool | list[str]] | None = Field(None, max_length=12)
    rerank: bool = True


class UploadMetadata(StrictInput):
    title: str | None = Field(None, max_length=160)
    type: str | None = Field(None, max_length=64)
    department: str | None = Field(None, max_length=80)
    owner: str | None = Field(None, max_length=100)
    version: str | None = Field(None, max_length=40)
    status: Literal["draft", "active", "superseded", "archived"] = "draft"
    effective_date: date | None = None
    review_date: date | None = None
    confidentiality: str | None = Field(None, max_length=40)
    roles: list[Role] = Field(
        default_factory=lambda: ["admin", "compliance"], max_length=6
    )
    policy_key: str | None = Field(None, max_length=120)


class ReviewInput(StrictInput):
    status: ReviewStatus
    reason: str = Field(min_length=3, max_length=500)
    owner: str | None = Field(None, max_length=100)
    due_date: date | None = None


class ReportInput(StrictInput):
    domains: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=20
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get(api + "/capabilities")
def capabilities():
    return knowledge.capabilities()


@app.get(api + "/documents", response_model=list[contracts.DocumentMetadata])
def list_documents(who: Identity):
    return [metadata(doc) for doc in visible_documents(who)]


@app.get(api + "/documents/{identifier}", response_model=contracts.DocumentMetadata)
def get_document(identifier: str, who: Identity):
    return metadata(visible_document(who, identifier))


@app.get(api + "/documents/{identifier}/chunks", response_model=list[contracts.Chunk])
def get_chunks(identifier: str, who: Identity):
    return visible_document(who, identifier)["chunks"]


@app.get(
    api + "/documents/{identifier}/versions",
    response_model=list[contracts.DocumentMetadata],
)
def get_versions(identifier: str, who: Identity):
    target = visible_document(who, identifier)
    family = target.get("policy_key") or target["id"]
    return sorted(
        [
            metadata(doc)
            for doc in visible_documents(who)
            if (doc.get("policy_key") or doc["id"]) == family
        ],
        key=lambda item: (item.get("effective_date") or "", item["version"]),
        reverse=True,
    )


@app.post(
    api + "/documents/upload",
    status_code=201,
    response_model=contracts.DocumentMetadata,
)
async def upload_document(
    who: Identity,
    file: Annotated[UploadFile, File()],
    metadata_json: Annotated[str, Form(alias="metadata")] = "{}",
    strategy: Annotated[Strategy, Form()] = "heading",
    chunk_size: Annotated[int, Form(ge=80, le=4000)] = 800,
    overlap: Annotated[int | None, Form(ge=0, le=1999)] = None,
):
    from starlette.concurrency import run_in_threadpool

    can_write(who)
    require_session(who)
    data = await file.read(UPLOAD_LIMIT + 1)
    await file.close()
    if len(data) > UPLOAD_LIMIT:
        raise HTTPException(413, "Files must be 5 MB or smaller.")
    if len(metadata_json) > 4096:
        raise HTTPException(422, "Document metadata exceeds the maximum length.")
    if not INGESTION_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Document ingestion is busy. Try again shortly.")
    try:
        values = UploadMetadata.model_validate_json(metadata_json).model_dump(
            mode="json", exclude_none=True
        )
        values["id"] = str(uuid4())
        document = await run_in_threadpool(
            knowledge.ingest,
            data,
            file.filename or "",
            values,
            strategy,
            chunk_size=chunk_size,
            overlap=overlap if overlap is not None else min(100, chunk_size // 4),
        )
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        INGESTION_SLOTS.release()
    with Session.begin() as session:
        uploads = records(who, "document")
        if len(uploads) >= 20:
            raise HTTPException(
                429, "This sandbox can hold up to 20 uploaded documents."
            )
        if any(
            doc.get("content_hash") == document["content_hash"]
            for doc in [*seed(), *uploads]
        ):
            raise HTTPException(409, "This content is already indexed.")
        # Enforce uniqueness for concurrent attempts with the same content.
        session.add(
            SandboxRecord(
                namespace=who.namespace,
                kind="document",
                key=document["content_hash"],
                payload=document,
            )
        )
    return metadata(document)


def make_trace(who, event, elapsed, details):
    return {
        "id": str(uuid4()),
        "request_id": str(uuid4()),
        "event": event,
        "role": who.role,
        "timestamp": datetime.now(UTC).isoformat(),
        "duration_ms": round(elapsed, 2),
        **details,
    }


def store_trace(session, who, trace):
    oldest = session.scalars(
        select(SandboxRecord)
        .where(SandboxRecord.namespace == who.namespace, SandboxRecord.kind == "trace")
        .order_by(SandboxRecord.touched.desc())
        .offset(99)
    )
    for item in oldest:
        session.delete(item)
    persist(session, who, "trace", trace["id"], trace)


def run_query(who, request, assistant):
    if not request.query.strip():
        raise HTTPException(422, "Enter a question or search terms.")
    started = perf_counter()
    corpus = documents(who)
    arguments = (
        corpus,
        request.query,
        who.role,
        request.mode,
        request.top_k,
        request.filters,
    )
    if not RETRIEVAL_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Retrieval is busy. Try again shortly.")
    try:
        result = (
            knowledge.answer(*arguments, rerank=request.rerank)
            if assistant
            else knowledge.search(*arguments, rerank=request.rerank)
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        RETRIEVAL_SLOTS.release()
    citations = result.get("citations", [])
    valid = sum(
        knowledge.verify_citation(cite, result.get("hits", []), corpus, who.role)
        for cite in citations
    )
    if valid != len(citations):
        result.update(
            {
                "answer": "The available authorized documents do not provide sufficient evidence to answer this question.",
                "sufficient": False,
                "citations": [],
                "limitations": [
                    *result.get("limitations", []),
                    "A citation failed source integrity checks.",
                ],
            }
        )
    trace = make_trace(
        who,
        "Assistant query" if assistant else "Document retrieval",
        (perf_counter() - started) * 1000,
        {
            "query_id": str(uuid4()),
            "retrieval_mode": result["mode"],
            "reranking": result.get("reranking"),
            "chunk_ids": [hit["chunk_id"] for hit in result["hits"]],
            "filtered_count": result.get("filtered_count", 0),
            "citations": {"valid": valid, "total": len(citations)},
            "model": result.get("model"),
            "index_version": result.get("index_version"),
            "filtered": result.get("filtered", {}),
        },
    )
    if who.namespace != DEFAULT_NAMESPACE:
        with Session.begin() as session:
            store_trace(session, who, trace)
    return {**result, "trace_id": trace["id"]}


@app.post(api + "/search", response_model=contracts.RetrievalResult)
def search(request: Query, who: Identity):
    return run_query(who, request, False)


@app.post(api + "/assistant/query", response_model=contracts.AssistantResult)
def answer(request: Query, who: Identity):
    return run_query(who, request, True)


def current_assessment(who):
    return compliance.assess(visible_documents(who))


def scoped_reviews(who, assessment=None):
    review_map = (
        {item["id"]: item for item in records(who, "review")}
        if who.role in WRITERS
        else {}
    )
    assessment = assessment if assessment is not None else current_assessment(who)
    return [
        {
            **finding,
            **review_map.get(finding["id"], {}),
            "status": review_map.get(finding["id"], {}).get("status", "Open"),
        }
        for finding in assessment["findings"]
    ]


@app.get(api + "/dashboard", response_model=contracts.Dashboard)
def dashboard(who: Identity):
    corpus = visible_documents(who)
    assessment = compliance.assess(corpus)
    reviews = scoped_reviews(who, assessment)
    traces = [trace for trace in records(who, "trace", 8) if trace["role"] == who.role]
    today = date.today().isoformat()
    benchmark = evaluation_runs(who) if who.role in WRITERS else []
    statuses = Counter(control["status"] for control in assessment["controls"])
    return {
        "metrics": {
            "documents": len(corpus),
            "active": sum(
                doc["status"] == "active" and "policy" in doc["type"].lower()
                for doc in corpus
            ),
            "superseded": sum(
                doc["status"] == "superseded" and "policy" in doc["type"].lower()
                for doc in corpus
            ),
            "overdue": sum(
                doc["status"] == "active"
                and bool(doc.get("review_date"))
                and doc["review_date"] < today
                and "policy" in doc["type"].lower()
                for doc in corpus
            ),
            "supported": statuses["Evidence Available"],
            "missing": statuses["Evidence Missing"] + statuses["Partial Evidence"],
            "review_required": statuses["Review Required"],
            "gaps": sum(
                item["control_id"] is not None for item in assessment["findings"]
            ),
            "conflicts": len(assessment["conflicts"]),
            "pending": sum(
                review["status"] not in {"Resolved", "Rejected"} for review in reviews
            ),
        },
        "recent": traces,
        "retrieval": {
            **knowledge.capabilities(),
            "evaluation": benchmark[0] if benchmark else None,
        },
        "citation_verification": {
            key: sum(trace.get("citations", {}).get(key, 0) for trace in traces)
            for key in ("valid", "total")
        },
        "scope": "Documents visible to the selected sandbox role",
    }


@app.get(api + "/controls", response_model=list[contracts.Control])
def controls(who: Identity):
    return current_assessment(who)["controls"]


@app.get(api + "/findings", response_model=list[contracts.Finding])
def findings(who: Identity):
    return current_assessment(who)["findings"]


@app.get(api + "/conflicts", response_model=list[contracts.Conflict])
def conflicts(who: Identity):
    return current_assessment(who)["conflicts"]


@app.get(api + "/reviews")
def reviews(who: Identity):
    return scoped_reviews(who)


@app.get(api + "/evidence")
def evidence(who: Identity):
    return [metadata(doc) for doc in visible_documents(who) if doc.get("evidence_type")]


@app.post(api + "/assessments/run", response_model=contracts.Assessment)
def assess(who: Identity):
    can_write(who)
    require_session(who)
    started = perf_counter()
    result = compliance.assess(visible_documents(who), use_graph=True)
    identifier = str(uuid4())
    trace = make_trace(
        who,
        "Enterprise compliance assessment",
        (perf_counter() - started) * 1000,
        {
            "steps": result.get("steps", []),
            "workflow": result["workflow"],
            "finding_count": len(result["findings"]),
            "conflict_count": len(result["conflicts"]),
        },
    )
    result.update({"id": identifier, "trace_id": trace["id"]})
    with Session.begin() as session:
        persist(session, who, "assessment", identifier, {"role": who.role, **result})
        store_trace(session, who, trace)
    return result


@app.get(api + "/assessments/{identifier}", response_model=contracts.Assessment)
def assessment(identifier: UUID, who: Identity):
    for item in records(who, "assessment"):
        if item["id"] == str(identifier) and item["role"] == who.role:
            return item
    raise HTTPException(404, "Assessment was not found.")


@app.post(api + "/reviews/{identifier}/decision")
def review(identifier: str, decision: ReviewInput, who: Identity):
    started = perf_counter()
    can_write(who)
    require_session(who)
    finding = next(
        (
            item
            for item in current_assessment(who)["findings"]
            if item["id"] == identifier
        ),
        None,
    )
    if finding is None:
        raise HTTPException(404, "Finding was not found.")
    with Session.begin() as session:
        stored = session.get(SandboxRecord, (who.namespace, "review", identifier))
        current = (
            stored.payload
            if stored
            else {"id": identifier, "status": "Open", "history": []}
        )
        try:
            result = compliance.transition(
                current, decision.model_dump(mode="json", exclude_none=True)
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        persist(session, who, "review", identifier, result)
        trace = make_trace(
            who,
            "Human review decision",
            (perf_counter() - started) * 1000,
            {"finding_id": identifier, "status": result["status"]},
        )
        store_trace(session, who, trace)
    return {**finding, **result}


@app.post(api + "/reports/generate")
def report(who: Identity, request: ReportInput | None = None):
    assessment = current_assessment(who)
    return compliance.report(
        assessment,
        scoped_reviews(who, assessment),
        request.domains if request and request.domains else None,
    )


def spreadsheet_cell(value):
    string = "" if value is None else str(value)
    return "'" + string if string.lstrip().startswith(("=", "+", "-", "@")) else string


@app.get(api + "/reports/export")
def export(
    who: Identity,
    domains: Annotated[
        list[Annotated[str, Field(max_length=80)]] | None, QueryParameter(max_length=20)
    ] = None,
):
    scoped = report(who, ReportInput(domains=domains or []))
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(
        ["Internal audit preparation", "Synthetic, role-scoped evidence coverage"]
    )
    writer.writerow(
        [
            "Control",
            "Domain",
            "Status",
            "Evidence document IDs",
            "Missing evidence",
            "Review status",
        ]
    )
    reviews = scoped["findings"]
    for item in scoped["controls"]:
        review_labels = sorted(
            {
                record["review_status"]
                for record in reviews
                if record["control_id"] == item["id"]
            }
        )
        writer.writerow(
            [
                spreadsheet_cell(value)
                for value in [
                    item["id"],
                    item["domain"],
                    item["status"],
                    ", ".join(item["evidence"]),
                    ", ".join(item["missing"]),
                    ", ".join(review_labels),
                ]
            ]
        )
    writer.writerow([])
    writer.writerow(
        ["Coverage", spreadsheet_cell(scoped["coverage"]["coverage_percent"])]
    )
    writer.writerow(["Scope", spreadsheet_cell(", ".join(scoped["scope"]["domains"]))])
    for note in [*scoped["assumptions"], *scoped["limitations"]]:
        writer.writerow(["Report note", spreadsheet_cell(note)])
    writer.writerow([])
    writer.writerow(["Finding", "Severity", "Owner", "Action", "Review status"])
    for finding in scoped["open_findings"]:
        writer.writerow(
            [
                spreadsheet_cell(finding.get(key))
                for key in (
                    "title",
                    "severity",
                    "owner",
                    "recommended_action",
                    "review_status",
                )
            ]
        )
    return Response(
        output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="complianceiq-audit-preparation.csv"',
        },
    )


@app.get(api + "/traces")
def traces(who: Identity):
    return [item for item in records(who, "trace", 100) if item["role"] == who.role]


@app.get(api + "/traces/{identifier}")
def trace(identifier: UUID, who: Identity):
    for item in traces(who):
        if item["id"] == str(identifier):
            return item
    raise HTTPException(404, "Trace was not found.")


def evaluation_runs(who):
    runs = [
        run for run in records(who, "evaluation", 10) if run.get("role") == who.role
    ]
    if runs:
        return runs
    baseline = Path(
        os.getenv(
            "COMPLIANCEIQ_BASELINE_EVALUATION",
            str(compliance.FIXTURES / "evaluations" / "baseline.json"),
        )
    )
    if baseline.is_file():
        return [
            {
                "id": "recorded-baseline",
                "recorded_baseline": True,
                **json.loads(baseline.read_text(encoding="utf-8")),
            }
        ]
    return []


@app.get(api + "/evaluations")
def evaluations(who: Identity):
    can_write(who)
    return evaluation_runs(who)


@app.post(api + "/evaluations/run")
def run_evaluation(who: Identity):
    from app.evaluations import evaluate

    can_write(who)
    require_session(who)
    if not EVALUATION_LOCK.acquire(blocking=False):
        raise HTTPException(429, "An evaluation is in progress. Try again shortly.")
    started = perf_counter()
    try:
        # Labels target the immutable synthetic fixture corpus.
        corpus = list(seed())
        assessment = compliance.assess(corpus, as_of="2026-12-08")
        result = evaluate(corpus, assessment)
        result.update({"id": str(uuid4()), "role": who.role})
        trace = make_trace(
            who,
            "Synthetic benchmark",
            (perf_counter() - started) * 1000,
            {
                "evaluation_id": result["id"],
                "case_count": result["case_count"],
                "retrieval_modes": [mode["mode"] for mode in result["modes"]],
            },
        )
        with Session.begin() as session:
            persist(session, who, "evaluation", result["id"], result)
            store_trace(session, who, trace)
        return result
    finally:
        EVALUATION_LOCK.release()


@app.post(api + "/demo/reset")
def reset(who: Identity):
    require_session(who)
    with Session.begin() as session:
        session.execute(
            delete(SandboxRecord).where(SandboxRecord.namespace == who.namespace)
        )
    return {"status": "reset"}
