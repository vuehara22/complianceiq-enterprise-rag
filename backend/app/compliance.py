"""Deterministic assessment of the fictional enterprise control framework."""

import hashlib
import json
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from time import perf_counter
from typing import TypedDict

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
FRAMEWORK_FILE = FIXTURES / "controls" / "aster-vale.json"
DOCUMENTS_DIR = FIXTURES / "documents"

TRANSITIONS = {
    "Open": {"In Review", "Confirmed", "Rejected", "Remediation Required"},
    "In Review": {"Confirmed", "Rejected", "Remediation Required"},
    "Confirmed": {"Remediation Required", "Resolved"},
    "Rejected": {"In Review"},
    "Remediation Required": {"In Review", "Resolved"},
    "Resolved": {"In Review"},
}
STATES_BY_LABEL = {state.casefold(): state for state in TRANSITIONS}
POLICY_TYPES = {"policy", "procedure", "plan"}
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@lru_cache(maxsize=1)
def _load_seed_json() -> str:
    from .knowledge import ingest

    manifest = json.loads((DOCUMENTS_DIR / "manifest.json").read_text(encoding="utf-8"))
    seeded = []
    for metadata in manifest["documents"]:
        filename = metadata["filename"]
        document = ingest((DOCUMENTS_DIR / filename).read_bytes(), filename, metadata)
        seeded.append(document)
    return json.dumps(seeded)


def seed_documents() -> list[dict]:
    """Return independent fixture records using the production ingestion pipeline."""
    return json.loads(_load_seed_json())


def controls() -> list[dict]:
    """Read the independently versionable synthetic control catalog."""
    framework = json.loads(FRAMEWORK_FILE.read_text(encoding="utf-8"))
    for control in framework["controls"]:
        control["framework_id"] = framework["id"]
    return framework["controls"]


def _day(value: date | str | None) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date) or value is None:
        return value
    return date.fromisoformat(value)


def _effective(document: dict, day: date) -> bool:
    effective = _day(document.get("effective_date"))
    return document.get("status") == "active" and (
        effective is None or effective <= day
    )


def _past(value: str | None, day: date) -> bool:
    parsed = _day(value)
    return parsed is not None and parsed < day


def _suspicious(document: dict) -> bool:
    return any(chunk.get("suspicious", False) for chunk in document.get("chunks", []))


def _evidence_issues(document: dict, day: date) -> tuple[str, ...]:
    issues = []
    if _suspicious(document):
        issues.append("Suspicious document content")
    if _past(document.get("valid_until"), day):
        issues.append("Expired evidence")
    if not document.get("approved"):
        issues.append("Missing approval")
    if not document.get("owner"):
        issues.append("Missing evidence owner")
    if document.get("type", "").casefold() in POLICY_TYPES:
        if not document.get("review_date"):
            issues.append("Missing review date")
        elif _past(document["review_date"], day):
            issues.append("Outdated policy")
    return tuple(issues)


def _stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:12]
    return f"{prefix}-{digest}"


def _finding(
    control: dict | None,
    category: str,
    title: str,
    evidence: list[str],
    missing: list[str],
    action: str,
    *,
    owner: str | None = None,
    severity="medium",
    concern=False,
) -> dict:
    control_id = control["id"] if control else None
    identity = (
        control_id or "",
        category,
        *missing,
        *([] if control else sorted(evidence)),
    )
    return {
        "id": _stable_id("FND", *identity),
        "control_id": control_id,
        "category": category,
        "title": title,
        "severity": control["severity"] if control else severity,
        "evidence": evidence,
        "missing": missing,
        "recommended_action": action,
        "owner": control.get("owner") if control else owner,
        "detection_timestamp": datetime.now(UTC).isoformat(),
        "review_status": "Open",
        "classification": "Potential concern" if concern else "Observed evidence gap",
    }


def _assess_control(
    control: dict, evidence_index: dict, day: date
) -> tuple[dict, list[dict]]:
    coverage = {**control, "evidence": [], "missing": [], "evidence_details": []}
    if not control.get("applicable", True):
        return {**coverage, "status": "Not Applicable"}, []

    findings = []
    if not control.get("owner"):
        findings.append(
            _finding(
                control,
                "Missing control owner",
                f"{control['title']} needs a control owner",
                [],
                ["control-owner"],
                "Assign an accountable owner for the control.",
                concern=True,
            )
        )
    supported = 0
    observed_blockers = False
    for required in control["required_evidence_types"]:
        documents = evidence_index.get(required, ())
        candidates = [(doc, _evidence_issues(doc, day)) for doc in documents]
        valid = [doc["id"] for doc, issues in candidates if not issues]
        if valid:
            supported += 1
            coverage["evidence"].extend(valid)
            coverage["evidence_details"].append(
                {
                    "evidence_type": required,
                    "status": "Supported",
                    "document_ids": valid,
                }
            )
            continue

        coverage["missing"].append(required)
        blockers = sorted({issue for _, issues in candidates for issue in issues})
        observed_blockers |= bool(blockers)
        references = [doc["id"] for doc, _ in candidates]
        coverage["evidence_details"].append(
            {
                "evidence_type": required,
                "status": "Review Required" if blockers else "Missing",
                "document_ids": references,
                "issues": blockers,
            }
        )
        for category in blockers or ["Missing evidence"]:
            if category in {
                "Suspicious document content",
                "Outdated policy",
                "Missing review date",
            }:
                continue  # Lifecycle findings already record each affected document.
            findings.append(
                _finding(
                    control,
                    category,
                    f"{control['title']}: {required.replace('-', ' ')}",
                    references,
                    [required],
                    "Provide a current approved artifact with a named evidence owner.",
                )
            )

    if supported == len(control["required_evidence_types"]):
        status = "Evidence Available" if control.get("owner") else "Review Required"
    elif supported:
        status = "Partial Evidence"
    elif observed_blockers:
        status = "Review Required"
    else:
        status = "Evidence Missing"
    return {**coverage, "status": status}, findings


def _lifecycle_findings(documents: list[dict], day: date) -> list[dict]:
    policy_families: dict[str, list[dict]] = defaultdict(list)
    by_id = {document["id"]: document for document in documents}
    findings = []
    for document in documents:
        if not _effective(document, day):
            continue
        identifier = document["id"]
        title = document["title"]
        owner = document.get("owner")
        if _suspicious(document):
            findings.append(
                _finding(
                    None,
                    "Suspicious document content",
                    f"Quarantine review: {title}",
                    [identifier],
                    ["content-review"],
                    "Have an authorized reviewer inspect the source and replace it with trusted material.",
                    owner=owner,
                    severity="high",
                    concern=True,
                )
            )
        if document.get("type", "").casefold() not in POLICY_TYPES:
            continue
        family = document.get("policy_key")
        if family and not _past(document.get("valid_until"), day):
            policy_families[family].append(document)
        previous = by_id.get(document.get("supersedes"))
        if previous and _inconsistent_predecessor(document, previous):
            findings.append(
                _finding(
                    None,
                    "Conflicting version metadata",
                    f"Version lineage requires review: {title}",
                    [identifier, previous["id"]],
                    ["version-lineage"],
                    "Reconcile the policy family, predecessor version, and effective dates.",
                    owner=owner,
                    severity="medium",
                    concern=True,
                )
            )
        review_date = document.get("review_date")
        if not review_date:
            category = "Missing review date"
        elif _past(review_date, day):
            category = "Outdated policy"
        else:
            continue
        findings.append(
            _finding(
                None,
                category,
                f"Review required: {title}",
                [identifier],
                ["policy-review"],
                "Review the document with its owner and record a new approval and review date.",
                owner=owner,
                severity="high",
                concern=True,
            )
        )

    for family, active_documents in sorted(policy_families.items()):
        if len(active_documents) < 2:
            continue
        findings.append(
            _finding(
                None,
                "Multiple active versions",
                f"Active version overlap: {active_documents[0]['title']}",
                [doc["id"] for doc in active_documents],
                [family],
                "Identify the authoritative version and update lifecycle metadata for the remaining versions.",
                owner=active_documents[0].get("owner"),
                severity="high",
                concern=True,
            )
        )
    return findings


def _inconsistent_predecessor(document: dict, previous: dict) -> bool:
    current_date = _day(document.get("effective_date"))
    previous_date = _day(previous.get("effective_date"))
    return (
        document["id"] == previous["id"]
        or document.get("policy_key") != previous.get("policy_key")
        or document.get("version") == previous.get("version")
        or (
            current_date is not None
            and previous_date is not None
            and current_date <= previous_date
        )
    )


def _normalize(text: str) -> str:
    return " ".join(text.split()).casefold()


def _incompatible(left: dict, right: dict) -> bool:
    lhs, rhs = str(left["value"]), str(right["value"])
    lhs_op, rhs_op = left.get("operator", "exact"), right.get("operator", "exact")
    if lhs_op == rhs_op == "exact":
        return _normalize(lhs) != _normalize(rhs)
    try:
        lhs_value, rhs_value = Decimal(lhs), Decimal(rhs)
    except InvalidOperation:
        return False
    if not (lhs_value.is_finite() and rhs_value.is_finite()):
        return False
    lower = [
        value
        for op, value in ((lhs_op, lhs_value), (rhs_op, rhs_value))
        if op in {"minimum", "exact"}
    ]
    upper = [
        value
        for op, value in ((lhs_op, lhs_value), (rhs_op, rhs_value))
        if op in {"maximum", "exact"}
    ]
    return bool(lower and upper and max(lower) > min(upper))


def _excerpt_source(document: dict, excerpt: str) -> dict | None:
    # Only grounded manifest requirements are eligible for automatic comparison.
    needle = _normalize(excerpt)
    if not needle:
        return None
    for chunk in document.get("chunks", []):
        if not chunk.get("suspicious") and needle in _normalize(chunk["text"]):
            return {
                "document_id": document["id"],
                "chunk_id": chunk["id"],
                "page": chunk.get("page"),
                "section": chunk.get("section"),
                "version": document.get("version"),
            }
    return None


def detect_conflicts(
    documents: list[dict], as_of: date | str | None = None
) -> list[dict]:
    """Compare grounded structured requirements in the same active scope."""
    day = _day(as_of) or date.today()
    grouped: dict[tuple, list] = defaultdict(list)
    for document in sorted(documents, key=lambda item: item["id"]):
        if (
            not _effective(document, day)
            or _past(document.get("valid_until"), day)
            or not document.get("approved")
            or _suspicious(document)
        ):
            continue
        for rule in document.get("requirements") or ():
            source = _excerpt_source(document, rule["excerpt"])
            if source:
                grouped[(_normalize(rule["key"]), _normalize(rule["scope"]))].append(
                    (document, rule, source)
                )

    conflicts = []
    for (key, scope), candidates in sorted(grouped.items()):
        for (doc_a, rule_a, source_a), (doc_b, rule_b, source_b) in combinations(
            candidates, 2
        ):
            if doc_a["id"] == doc_b["id"] or not _incompatible(rule_a, rule_b):
                continue
            conflicts.append(
                {
                    "id": _stable_id(
                        "CON",
                        key,
                        scope,
                        doc_a["id"],
                        doc_b["id"],
                        str(rule_a["value"]),
                        str(rule_b["value"]),
                    ),
                    "title": f"{doc_a['title']} / {doc_b['title']}",
                    "key": key,
                    "scope": rule_a["scope"],
                    "severity": "high",
                    "policy_a": doc_a["id"],
                    "policy_b": doc_b["id"],
                    "title_a": doc_a["title"],
                    "title_b": doc_b["title"],
                    "excerpt_a": rule_a["excerpt"],
                    "excerpt_b": rule_b["excerpt"],
                    "value_a": rule_a["value"],
                    "value_b": rule_b["value"],
                    "effective_a": doc_a.get("effective_date"),
                    "effective_b": doc_b.get("effective_date"),
                    "source_a": source_a,
                    "source_b": source_b,
                    "recommended_action": "Ask the policy owners to confirm the intended requirement and reconcile both documents.",
                    "detection_method": "Structured requirement comparison",
                }
            )
    return conflicts


class AssessmentState(TypedDict, total=False):
    documents: list[dict]
    day: date
    active_documents: list[dict]
    evidence_index: dict[str, list[dict]]
    assessed: list[dict]
    findings: list[dict]
    conflicts: list[dict]
    steps: list[dict]


def _step(state: AssessmentState, name: str, start: float, summary: str) -> list[dict]:
    return [
        *state.get("steps", []),
        {
            "node": name,
            "duration_ms": round((perf_counter() - start) * 1000, 3),
            "status": "completed",
            "summary": summary,
        },
    ]


def _analyze_documents(state: AssessmentState) -> AssessmentState:
    start = perf_counter()
    active = [doc for doc in state["documents"] if _effective(doc, state["day"])]
    return {
        "active_documents": active,
        "steps": _step(
            state,
            "Document Analysis",
            start,
            f"Selected {len(active)} effective documents out of {len(state['documents'])} authorized documents.",
        ),
    }


def _retrieve_evidence(state: AssessmentState) -> AssessmentState:
    start = perf_counter()
    evidence_index: dict[str, list[dict]] = defaultdict(list)
    for document in state["active_documents"]:
        if document.get("evidence_type"):
            evidence_index[document["evidence_type"]].append(document)
    return {
        "evidence_index": dict(evidence_index),
        "steps": _step(
            state,
            "Evidence Retrieval",
            start,
            f"Indexed {len(evidence_index)} structured evidence types by catalog key.",
        ),
    }


def _assess_controls(state: AssessmentState) -> AssessmentState:
    start = perf_counter()
    assessed, findings = [], []
    for control in controls():
        coverage, gaps = _assess_control(control, state["evidence_index"], state["day"])
        assessed.append(coverage)
        findings.extend(gaps)
    findings.extend(_lifecycle_findings(state["documents"], state["day"]))
    return {
        "assessed": assessed,
        "findings": findings,
        "steps": _step(
            state,
            "Control Assessment",
            start,
            f"Evaluated {len(assessed)} controls against approved and current artifacts.",
        ),
    }


def _compare_policies(state: AssessmentState) -> AssessmentState:
    start = perf_counter()
    conflicts = detect_conflicts(state["active_documents"], state["day"])
    findings = list(state["findings"])
    for conflict in conflicts:
        finding = _finding(
            None,
            "Policy contradiction",
            conflict["title"],
            [conflict["policy_a"], conflict["policy_b"]],
            [conflict["key"]],
            conflict["recommended_action"],
            severity=conflict["severity"],
            concern=True,
        )
        findings.append({**finding, "conflict_id": conflict["id"]})
    return {
        "conflicts": conflicts,
        "findings": findings,
        "steps": _step(
            state,
            "Policy Consistency",
            start,
            f"Found {len(conflicts)} conflicts with matching scope and source-verified excerpts.",
        ),
    }


def _prioritize_risk(state: AssessmentState) -> AssessmentState:
    start = perf_counter()
    findings = sorted(
        state["findings"],
        key=lambda row: (SEVERITY_ORDER[row["severity"]], row["category"], row["id"]),
    )
    return {
        "findings": findings,
        "steps": _step(
            state,
            "Risk Prioritization",
            start,
            f"Ordered {len(findings)} findings by severity.",
        ),
    }


def _human_review_handoff(state: AssessmentState) -> AssessmentState:
    start = perf_counter()
    return {
        "steps": _step(
            state,
            "Human Review Handoff",
            start,
            f"Prepared {len(state['findings'])} finding references for the review queue.",
        )
    }


ASSESSMENT_NODES = {
    "analyze_documents": _analyze_documents,
    "retrieve_evidence": _retrieve_evidence,
    "assess_controls": _assess_controls,
    "compare_policies": _compare_policies,
    "prioritize_risk": _prioritize_risk,
    "human_review_handoff": _human_review_handoff,
}


def _next_node(state: AssessmentState) -> str:
    return "prioritize_risk" if state["findings"] else "human_review_handoff"


@lru_cache(maxsize=1)
def _analysis_graph():
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError:
        return None
    graph = StateGraph(AssessmentState)
    for name, node in ASSESSMENT_NODES.items():
        graph.add_node(name, node)
    graph.add_edge(START, "analyze_documents")
    graph.add_edge("analyze_documents", "retrieve_evidence")
    graph.add_edge("retrieve_evidence", "assess_controls")
    graph.add_edge("assess_controls", "compare_policies")
    graph.add_conditional_edges(
        "compare_policies",
        _next_node,
        {
            "prioritize_risk": "prioritize_risk",
            "human_review_handoff": "human_review_handoff",
        },
    )
    graph.add_edge("prioritize_risk", "human_review_handoff")
    graph.add_edge("human_review_handoff", END)
    return graph.compile()


def assess(
    documents: list[dict], as_of: date | str | None = None, *, use_graph: bool = False
) -> dict:
    """Assess only the documents in the caller's already authorized scope."""
    state: AssessmentState = {
        "documents": documents,
        "day": _day(as_of) or date.today(),
        "steps": [],
    }
    graph = _analysis_graph() if use_graph else None
    if graph is not None:
        state = graph.invoke(state, config={"recursion_limit": 10})
    else:
        for name, node in ASSESSMENT_NODES.items():
            if name == "prioritize_risk" and not state["findings"]:
                continue
            state.update(node(state))
    return {
        "as_of": state["day"].isoformat(),
        "scope": {
            "framework": "ASTER-VALE-INTERNAL",
            "authorized_documents": len(documents),
            "active_documents": len(state["active_documents"]),
            "basis": "Available authorized synthetic records",
        },
        "controls": state["assessed"],
        "findings": state["findings"],
        "conflicts": state["conflicts"],
        "steps": state["steps"],
        "workflow": "langgraph" if graph is not None else "deterministic",
    }


def _review_state(value: str | None) -> str:
    key = " ".join((value or "").replace("_", " ").replace("-", " ").split()).casefold()
    state = STATES_BY_LABEL.get(key)
    if not state:
        raise ValueError("Unknown review state.")
    return state


def transition(current: dict, decision: dict) -> dict:
    """Validate a reviewer decision and append an immutable history entry."""
    previous = _review_state(current.get("status", "Open"))
    target = _review_state(decision.get("status"))
    if target not in TRANSITIONS[previous]:
        raise ValueError(f"A review cannot move from {previous} to {target}.")
    reason = (decision.get("reason") or "").strip()
    if target != "In Review" and not reason:
        raise ValueError("A reason is required for this review decision.")
    owner = (decision.get("owner") or "").strip() or current.get("owner")
    due = _day(decision.get("due_date") or current.get("due_date"))
    if target == "Remediation Required" and (not owner or not due):
        raise ValueError("Remediation requires an owner and due date.")
    changes = {
        "status": target,
        "reason": reason,
        "owner": owner,
        "due_date": due.isoformat() if due else None,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    history_entry = {"from": previous, **changes}
    return {
        **current,
        **changes,
        "history": [*current.get("history", []), history_entry],
    }


def report(
    assessment: dict, reviews: list[dict], domains: list[str] | None = None
) -> dict:
    """Create a scoped synthetic audit preparation report from an assessment."""
    selected_domains = {domain.casefold() for domain in domains or ()}
    evaluated = [
        control
        for control in assessment["controls"]
        if not selected_domains or control["domain"].casefold() in selected_domains
    ]
    eligible = {control["id"] for control in evaluated}
    evidence_ids = {
        identifier
        for control in evaluated
        for detail in control.get("evidence_details", [])
        for identifier in detail["document_ids"]
    }
    review_by_finding = {
        review.get("finding_id", review.get("id")): review for review in reviews
    }
    findings = []
    for finding in assessment["findings"]:
        relevant_policy = not finding["control_id"] and bool(
            evidence_ids.intersection(finding["evidence"])
        )
        if domains and finding["control_id"] not in eligible and not relevant_policy:
            continue
        review = review_by_finding.get(finding["id"], {})
        findings.append(
            {
                **finding,
                "review_status": review.get("status", finding["review_status"]),
                "remediation_owner": review.get("owner"),
                "remediation_due_date": review.get("due_date"),
            }
        )
    applicable = [
        control for control in evaluated if control["status"] != "Not Applicable"
    ]
    complete = sum(control["status"] == "Evidence Available" for control in applicable)
    checklist = [
        {
            "control_id": control["id"],
            "control": control["title"],
            "domain": control["domain"],
            "owner": control["owner"],
            **item,
        }
        for control in evaluated
        for item in control["evidence_details"]
    ]
    open_findings = [
        finding
        for finding in findings
        if finding["review_status"] not in {"Resolved", "Rejected"}
    ]
    return {
        "title": "Aster Vale Cloud | Internal Audit Preparation",
        "scope": {
            **assessment["scope"],
            "domains": sorted({control["domain"] for control in evaluated}),
        },
        "as_of": assessment["as_of"],
        "coverage": {
            "fully_supported": complete,
            "applicable_controls": len(applicable),
            "coverage_percent": round(100 * complete / len(applicable), 1)
            if applicable
            else None,
            "formula": "Controls with evidence available divided by applicable controls, multiplied by 100.",
        },
        "checklist": checklist,
        "controls": evaluated,
        "findings": findings,
        "open_findings": open_findings,
        "assumptions": [
            "Only authorized synthetic artifacts in the assessment scope were considered."
        ],
        "limitations": [
            "Internal preparation material for a fictional control framework.",
            "Evidence coverage cannot establish operating effectiveness, legal compliance, or certification.",
        ],
    }
