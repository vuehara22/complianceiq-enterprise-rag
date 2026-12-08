"""Compare supported chunking strategies on the same lexical relevance labels."""

import json
from statistics import mean

from .compliance import DOCUMENTS_DIR
from .evaluations import DATASET, TOP_K, ranking_metrics
from .knowledge import ingest, search


def compare_strategies() -> dict[str, dict]:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    cases = [case for case in dataset["queries"] if case.get("relevance")]
    fixtures = json.loads((DOCUMENTS_DIR / "manifest.json").read_text(encoding="utf-8"))
    outcomes = {}
    for strategy in ("fixed", "paragraph", "heading"):
        corpus = [
            ingest(
                (DOCUMENTS_DIR / entry["filename"]).read_bytes(),
                entry["filename"],
                entry,
                strategy,
            )
            for entry in fixtures["documents"]
        ]
        rows = []
        for case in cases:
            result = search(
                corpus,
                case["query"],
                case.get("role", "employee"),
                "lexical",
                TOP_K,
                case.get("filters"),
                rerank=False,
            )
            rows.append(
                ranking_metrics(
                    [item["document_id"] for item in result["hits"]],
                    case["relevance"],
                    TOP_K,
                )
            )
        outcomes[strategy] = {
            "chunks": sum(len(document["chunks"]) for document in corpus),
            "ranked_cases": len(rows),
            **{metric: round(mean(row[metric] for row in rows), 4) for metric in rows[0]},
        }
    return outcomes


if __name__ == "__main__":
    print(json.dumps(compare_strategies(), indent=2))
