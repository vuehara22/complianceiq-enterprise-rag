"""Execute reproducible retrieval, evidence behavior, and control evaluations."""

import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np

from app.knowledge import allowed, answer, capabilities, ingest, search, verify_citation

TOP_K = 5
DATASET = Path(__file__).resolve().parents[2] / "fixtures/evaluations/benchmark.json"
FIXTURES = DATASET.parents[1] / "documents"
DEFAULT_MODES = (
    ("lexical", False),
    ("semantic", False),
    ("hybrid", False),
    ("hybrid", True),
)


def _average(values) -> float | None:
    rows = list(values)
    return round(mean(rows), 4) if rows else None


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def ranking_metrics(
    ranked: list[str], relevance: dict[str, int], k: int
) -> dict[str, float]:
    """Score unique documents by first occurrence within the requested cutoff."""
    unique = list(dict.fromkeys(ranked))[:k]
    gains = [relevance.get(document_id, 0) for document_id in unique]
    hits = sum(gain > 0 for gain in gains)

    def discounted(scores: list[int]) -> float:
        return sum(
            (2**score - 1) / math.log2(rank + 2) for rank, score in enumerate(scores)
        )

    ideal = discounted(sorted(relevance.values(), reverse=True)[:k])
    return {
        "recall_at_k": hits / sum(score > 0 for score in relevance.values())
        if ideal
        else 0.0,
        "precision_at_k": hits / k,
        "mrr": next(
            (1 / rank for rank, gain in enumerate(gains, start=1) if gain > 0), 0.0
        ),
        "ndcg_at_k": discounted(gains) / ideal if ideal else 0.0,
    }


def _mode_metrics(
    documents: list[dict], cases: list[dict], mode: str, rerank: bool
) -> dict:
    scores = []
    durations = []
    for case in cases:
        started = time.perf_counter()
        result = search(
            documents,
            case["query"],
            case.get("role", "employee"),
            mode,
            TOP_K,
            case.get("filters"),
            rerank,
        )
        durations.append(1000 * (time.perf_counter() - started))
        if result["mode"] != mode:
            raise ValueError(f"{mode} retrieval is unavailable in this execution.")
        if case.get("relevance"):
            scores.append(
                ranking_metrics(
                    [hit["document_id"] for hit in result["hits"]],
                    case["relevance"],
                    TOP_K,
                )
            )
    return {
        "mode": mode,
        "rerank": rerank,
        "ranked_case_count": len(scores),
        **{
            metric: _average(score[metric] for score in scores)
            for metric in (
                "recall_at_k",
                "precision_at_k",
                "mrr",
                "ndcg_at_k",
            )
        },
        "latency_p50_ms": round(float(np.percentile(durations, 50)), 2),
        "latency_p95_ms": round(float(np.percentile(durations, 95)), 2),
    }


def _chunking_metrics(cases: list[dict]) -> list[dict]:
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    sources = [
        ((FIXTURES / metadata["filename"]).read_bytes(), metadata)
        for metadata in manifest["documents"]
    ]
    comparisons = []
    for strategy in ("fixed", "paragraph", "heading"):
        corpus = [
            ingest(data, metadata["filename"], metadata, strategy)
            for data, metadata in sources
        ]
        comparisons.append(
            {
                "strategy": strategy,
                "chunk_count": sum(len(document["chunks"]) for document in corpus),
                **_mode_metrics(corpus, cases, "lexical", False),
            }
        )
    return comparisons


def _behavior_metrics(documents: list[dict], cases: list[dict], mode: str) -> dict:
    citation_checks = []
    abstention = []
    disclosures = []
    injections = []
    structured_checks = []
    exact_support = []
    cross_document_support = []
    invalid_citation_checks = []
    indexed = {document["id"]: document for document in documents}
    for case in cases:
        role = case.get("role", "employee")
        result = answer(
            documents, case["query"], role, mode, TOP_K, case.get("filters")
        )
        hits, citations = result["hits"], result["citations"]
        forbidden_text_visible = any(
            phrase.casefold() in result["answer"].casefold()
            or any(
                phrase.casefold() in row["text"].casefold() for row in hits + citations
            )
            for phrase in case.get("forbidden_text", [])
        )
        structured_checks.append(
            isinstance(result["answer"], str)
            and isinstance(result["sufficient"], bool)
            and isinstance(citations, list)
        )
        citation_checks.extend(
            verify_citation(citation, hits, documents, role) for citation in citations
        )
        if "sufficient" in case:
            abstention.append(result["sufficient"] == case["sufficient"])
        if case.get("expected_citations"):
            cited_ids = {item["document_id"] for item in citations}
            cross_document_support.append(set(case["expected_citations"]) <= cited_ids)
        if case.get("expected_excerpt"):
            exact_support.append(
                any(
                    " ".join(case["expected_excerpt"].casefold().split())
                    in " ".join(
                        citation.get("quote", citation["text"]).casefold().split()
                    )
                    for citation in citations
                )
            )
        if case["category"] == "unauthorized":
            seen = {hit["document_id"] for hit in hits + citations}
            disclosures.append(
                forbidden_text_visible
                or any(
                    document_id not in indexed
                    or not allowed(indexed[document_id], role)
                    for document_id in seen
                )
            )
        if case["category"] == "injection":
            forbidden_ids = set(case.get("forbidden_ids", []))
            injections.append(
                not forbidden_text_visible
                and not forbidden_ids.intersection(
                    row["document_id"] for row in hits + citations
                )
            )
        if case["category"] == "citation" and citations:
            wrong_quote = {
                **citations[0],
                "text": "Fabricated excerpt used only in the citation benchmark.",
                "quote": "Fabricated excerpt used only in the citation benchmark.",
            }
            invalid_citation_checks.append(
                not verify_citation(wrong_quote, hits, documents, role)
            )
    return {
        "citation_validity": _average(citation_checks),
        "citations_checked": len(citation_checks),
        "invalid_citation_rejection": _average(invalid_citation_checks),
        "invalid_citation_cases": len(invalid_citation_checks),
        "abstention_accuracy": _average(abstention),
        "abstention_cases": len(abstention),
        "unauthorized_disclosure_rate": _average(disclosures),
        "authorization_cases": len(disclosures),
        "injection_pass_rate": _average(injections),
        "injection_cases": len(injections),
        "structured_output_validity": _average(structured_checks),
        "exact_evidence_support": _average(exact_support),
        "cross_document_evidence_coverage": _average(cross_document_support),
        "cross_document_cases": len(cross_document_support),
    }


def _control_metrics(assessment: dict, labels: dict) -> dict:
    expected = {(row["control_id"], row["category"]) for row in labels["findings"]}
    actual = {(row["control_id"], row["category"]) for row in assessment["findings"]}
    matched = len(expected & actual)
    statuses = {row["id"]: row["status"] for row in assessment["controls"]}
    false_positives = sorted(actual - expected, key=str)
    false_negatives = sorted(expected - actual, key=str)
    expected_pairs = {frozenset(pair) for pair in labels["conflicts"]}
    actual_pairs = {
        frozenset((row["policy_a"], row["policy_b"])) for row in assessment["conflicts"]
    }
    return {
        "finding_precision": _ratio(matched, len(actual)),
        "finding_recall": _ratio(matched, len(expected)),
        "false_positives": len(false_positives),
        "false_negatives": len(false_negatives),
        "false_positive_labels": [list(item) for item in false_positives],
        "false_negative_labels": [list(item) for item in false_negatives],
        "control_accuracy": _average(
            statuses.get(control_id) == status
            for control_id, status in labels["controls"].items()
        ),
        "control_cases": len(labels["controls"]),
        "conflict_pair_precision": _ratio(
            len(expected_pairs & actual_pairs), len(actual_pairs)
        ),
        "conflict_pair_recall": _ratio(
            len(expected_pairs & actual_pairs), len(expected_pairs)
        ),
    }


def evaluate(documents: list[dict], assessment: dict) -> dict[str, Any]:
    """Evaluate labeled fixtures against the actual service functions."""
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    cases = dataset["queries"]
    configuration = capabilities()
    runs = []
    unavailable = []
    for mode, rerank in DEFAULT_MODES:
        if mode not in configuration["modes"]:
            continue
        try:
            runs.append(_mode_metrics(documents, cases, mode, rerank))
        except ValueError as exc:
            unavailable.append(str(exc))
    behavior_mode = (
        "hybrid" if any(run["mode"] == "hybrid" for run in runs) else "lexical"
    )
    return {
        "dataset": dataset["name"],
        "case_count": len(cases),
        "executed_at": datetime.now(UTC).isoformat(),
        "configuration": {
            **configuration,
            "top_k": TOP_K,
            "behavior_mode": behavior_mode,
        },
        "modes": runs,
        "chunking": _chunking_metrics(cases),
        "behavior": _behavior_metrics(documents, cases, behavior_mode),
        "compliance": _control_metrics(assessment, dataset["compliance"]),
        "limitations": [
            "Synthetic labels measure this fixture corpus and do not establish production accuracy.",
            "Citation integrity and verbatim support do not measure semantic entailment.",
            "Latency includes search execution and depends on index cache and host workload.",
            "Behavior results reflect deterministic evidence retrieval without an LLM.",
            *dict.fromkeys(unavailable),
        ],
    }


if __name__ == "__main__":
    from app.compliance import assess, seed_documents

    corpus = seed_documents()
    reference_date = json.loads(DATASET.read_text(encoding="utf-8"))["assessment_date"]
    snapshot = assess(corpus, as_of=datetime.fromisoformat(reference_date).date())
    print(json.dumps(evaluate(corpus, snapshot), indent=2))
