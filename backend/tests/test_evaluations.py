import json

import pytest
from app.evaluations import DATASET, ranking_metrics


def test_ranking_metrics_discount_and_document_deduplication():
    result = ranking_metrics(["unrelated", "B", "B", "A"], {"A": 2, "B": 1}, 3)
    assert result["recall_at_k"] == 1
    assert result["precision_at_k"] == pytest.approx(2 / 3)
    assert result["mrr"] == 0.5
    assert 0 < result["ndcg_at_k"] < 1


def test_benchmark_labels_have_coverage_and_distinct_ids():
    dataset = json.loads(DATASET.read_text())
    rows = dataset["queries"]
    assert len({case["id"] for case in rows}) == len(rows) >= 50
    assert {
        "factual",
        "multi-document",
        "unauthorized",
        "citation",
        "injection",
        "ambiguous",
        "historical",
        "conflict",
        "insufficient",
    } <= {case["category"] for case in rows}
    assert len(dataset["compliance"]["controls"]) >= 10
