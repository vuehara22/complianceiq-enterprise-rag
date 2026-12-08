"""ComplianceIQ synthetic-corpus MCP server over stdio."""

import os
from datetime import UTC, datetime
from functools import lru_cache
from threading import Lock
from typing import Annotated, Generic, Literal, TypeVar
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field, StringConstraints

from app.compliance import assess, controls, report, seed_documents
from app.document_ingestion import ROLES
from app.knowledge import allowed, answer, search

mcp = FastMCP("ComplianceIQ")
Mode = Literal["lexical", "semantic", "hybrid"]
Query = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
]
Identifier = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)
]
TopK = Annotated[int, Field(ge=1, le=20)]
ROLE = os.environ.get("COMPLIANCEIQ_MCP_ROLE", "employee")
if ROLE not in ROLES:
    raise ValueError("Invalid COMPLIANCEIQ_MCP_ROLE")


class ToolError(BaseModel):
    code: str
    message: str


Data = TypeVar("Data")


class ToolResponse(BaseModel, Generic[Data]):
    data: Data | None = None
    error: ToolError | None = None


class DocumentMetadata(BaseModel, extra="allow"):
    id: str
    title: str
    version: str
    status: str
    filename: str
    effective_date: str | None
    review_date: str | None


class SearchHit(BaseModel, extra="allow"):
    chunk_id: str
    document_id: str
    title: str
    text: str
    section: str
    page: int | None
    version: str
    rank: int


class Citation(SearchHit):
    quote: str


class SearchResults(BaseModel, extra="allow"):
    hits: list[SearchHit]
    mode: Mode
    reranking: str


class AnswerResults(SearchResults):
    answer: str
    citations: list[Citation]
    sufficient: bool
    generation_mode: str
    limitations: list[str]


class Control(BaseModel, extra="allow"):
    id: str
    title: str
    domain: str
    owner: str | None
    severity: str


class ControlAssessment(Control):
    status: str
    evidence: list[str]
    missing: list[str]


class Finding(BaseModel, extra="allow"):
    id: str
    control_id: str | None
    title: str
    category: str
    severity: str
    evidence: list[str]


class PolicyConflict(BaseModel, extra="allow"):
    id: str
    title: str
    scope: str
    policy_a: str
    policy_b: str
    excerpt_a: str
    excerpt_b: str


class ReviewRequest(BaseModel):
    id: str
    finding_id: str
    reason: str
    status: str
    created_at: str


class ChecklistItem(BaseModel, extra="allow"):
    control_id: str
    evidence_type: str
    status: str
    document_ids: list[str]


class EvidenceChecklist(BaseModel, extra="allow"):
    title: str
    as_of: str
    checklist: list[ChecklistItem]
    findings: list[Finding]


def _ok(data: Data) -> ToolResponse[Data]:
    return ToolResponse(data=data)


def _error(code: str, message: str) -> ToolResponse:
    return ToolResponse(error=ToolError(code=code, message=message))


@lru_cache(maxsize=1)
def _visible() -> list[dict]:
    return [document for document in seed_documents() if allowed(document, ROLE)]


def _assessment() -> dict:
    return assess(_visible())


def _metadata(document: dict) -> dict:
    excluded = {"chunks", "requirements", "roles"}
    return {key: value for key, value in document.items() if key not in excluded}


@mcp.tool()
def search_enterprise_documents(
    query: Query, mode: Mode = "lexical", top_k: TopK = 8
) -> ToolResponse[SearchResults]:
    """Rank authorized evidence for a synthetic enterprise query."""
    try:
        return _ok(search(_visible(), query, ROLE, mode, top_k))
    except ValueError as exc:
        return _error("RETRIEVAL_UNAVAILABLE", str(exc))


@mcp.tool()
def retrieve_policy_evidence(
    query: Query, mode: Mode = "lexical", top_k: TopK = 8
) -> ToolResponse[AnswerResults]:
    """Return an evidence summary and verified citations from authorized documents."""
    try:
        return _ok(answer(_visible(), query, ROLE, mode, top_k))
    except ValueError as exc:
        return _error("RETRIEVAL_UNAVAILABLE", str(exc))


@mcp.tool()
def get_document_metadata(document_id: Identifier) -> ToolResponse[DocumentMetadata]:
    """Read metadata for a visible document without exposing its full text."""
    for document in _visible():
        if document["id"] == document_id:
            return _ok(_metadata(document))
    return _error("NOT_FOUND", "Document was not found in the authorized corpus.")


@mcp.tool()
def get_active_policy_version(policy_key: Identifier) -> ToolResponse[DocumentMetadata]:
    """Find the effective active version of an authorized policy family."""
    today = datetime.now(UTC).date().isoformat()
    candidates = [
        document
        for document in _visible()
        if document.get("policy_key") == policy_key
        and document.get("status") == "active"
        and (document.get("effective_date") or "") <= today
        and (document.get("effective_until") or today) >= today
    ]
    if not candidates:
        return _error("NOT_FOUND", "No authorized active version was found.")
    if len(candidates) > 1:
        return _error(
            "AMBIGUOUS_VERSION", "Multiple active versions require human review."
        )
    return _ok(_metadata(candidates[0]))


@mcp.tool()
def list_compliance_controls() -> ToolResponse[list[Control]]:
    """List the fictional enterprise control catalog."""
    return _ok(controls())


@mcp.tool()
def assess_control_evidence(control_id: Identifier) -> ToolResponse[ControlAssessment]:
    """Assess an original synthetic control using authorized evidence."""
    for control in _assessment()["controls"]:
        if control["id"] == control_id:
            return _ok(control)
    return _error("NOT_FOUND", "Control was not found.")


@mcp.tool()
def detect_policy_conflicts() -> ToolResponse[list[PolicyConflict]]:
    """Evaluate scope-matched contradictions in authorized policies."""
    return _ok(_assessment()["conflicts"])


@mcp.tool()
def list_compliance_findings() -> ToolResponse[list[Finding]]:
    """List findings computed from the role-scoped synthetic corpus."""
    return _ok(_assessment()["findings"])


_review_requests: dict[str, dict] = {}
_review_lock = Lock()


@mcp.tool()
def create_review_request(
    finding_id: Identifier,
    reason: Annotated[str, Field(min_length=8, max_length=500)],
) -> ToolResponse[ReviewRequest]:
    """Queue an open review request within this MCP process for a visible finding."""
    if ROLE not in {"admin", "compliance", "security"}:
        return _error("FORBIDDEN", "This role cannot queue review requests.")
    if not any(finding["id"] == finding_id for finding in _assessment()["findings"]):
        return _error("NOT_FOUND", "Finding was not found.")
    reason = reason.strip()
    if len(reason) < 8:
        return _error(
            "INVALID_REASON", "Provide a reason with at least eight characters."
        )
    with _review_lock:
        if finding_id in _review_requests:
            return _ok(_review_requests[finding_id])
        if len(_review_requests) >= 100:
            return _error(
                "QUEUE_FULL", "This MCP process has reached its review request limit."
            )
        review = {
            "id": str(uuid4()),
            "finding_id": finding_id,
            "reason": reason,
            "status": "Open",
            "created_at": datetime.now(UTC).isoformat(),
        }
        _review_requests[finding_id] = review
    return _ok(review)


@mcp.tool()
def generate_evidence_checklist(
    domains: Annotated[list[Identifier], Field(max_length=10)] | None = None,
) -> ToolResponse[EvidenceChecklist]:
    """Build an internal audit preparation checklist with authorized evidence."""
    known = {control["domain"] for control in controls()}
    if set(domains or []) - known:
        return _error(
            "INVALID_SCOPE", "One or more requested control domains do not exist."
        )
    with _review_lock:
        reviews = list(_review_requests.values())
    return _ok(report(_assessment(), reviews, domains))


if __name__ == "__main__":
    mcp.run(transport="stdio")
