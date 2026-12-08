"""Public REST response models for the primary evidence and assessment paths."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class Resource(BaseModel):
    model_config = ConfigDict(extra="allow")


class DocumentMetadata(Resource):
    id: str
    title: str
    type: str
    department: str | None
    owner: str | None
    version: str
    status: Literal["draft", "active", "superseded", "archived"]
    effective_date: date | None
    review_date: date | None
    roles: list[str]
    filename: str
    content_hash: str
    confidentiality: str | None


class Chunk(Resource):
    id: str
    document_id: str
    text: str
    page: int | None
    section: str
    start: int
    end: int
    version: str
    roles: list[str]
    suspicious: bool


class EvidenceHit(Resource):
    chunk_id: str
    document_id: str
    title: str
    text: str
    section: str
    page: int | None
    version: str
    lexical_score: float | None
    semantic_score: float | None
    rank: int
    retrieval_rank: int
    relevance: float | None


class RetrievalResult(Resource):
    hits: list[EvidenceHit]
    mode: Literal["lexical", "semantic", "hybrid"]
    filtered_count: int
    reranking: str
    trace_id: str


class AssistantResult(RetrievalResult):
    answer: str
    sufficient: bool
    citations: list[EvidenceHit]
    generation_mode: str
    limitations: list[str]


class Control(Resource):
    id: str
    title: str
    domain: str
    owner: str | None
    severity: str
    status: str
    evidence: list[str]
    missing: list[str]


class Finding(Resource):
    id: str
    control_id: str | None
    title: str
    category: str
    severity: str
    evidence: list[str]
    recommended_action: str
    owner: str | None


class Conflict(Resource):
    id: str
    title: str
    key: str
    scope: str
    severity: str
    policy_a: str
    policy_b: str
    excerpt_a: str
    excerpt_b: str


class Assessment(Resource):
    id: str
    trace_id: str
    as_of: date
    controls: list[Control]
    findings: list[Finding]
    conflicts: list[Conflict]
    steps: list[dict[str, Any]]


class DashboardMetrics(BaseModel):
    documents: int
    active: int
    superseded: int
    overdue: int
    supported: int
    missing: int
    review_required: int
    gaps: int
    conflicts: int
    pending: int


class Dashboard(Resource):
    metrics: DashboardMetrics
    recent: list[dict[str, Any]]
    retrieval: dict[str, Any]
    citation_verification: dict[str, int]
    scope: str
