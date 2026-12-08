# Evaluation methodology

The synthetic Aster Vale Cloud benchmark defines 52 labeled prompts in `fixtures/evaluations/benchmark.json`. It covers factual, multi-document, historical, ambiguous, conflicting, restricted, unsupported, injection and citation cases. Control-status labels, expected finding categories, and expected conflict pairs are scored separately. Fixture labels describe the authored corpus as of December 8, 2026.

From `backend`, using the project virtual environment, run:

```text
python -m app.evaluations
```

The REST evaluation route also runs this benchmark for a writable demo session. For recorded baselines, use the CLI against the original fixtures. Rolled-out corpora should have their own reviewed labels.

## Measurement

- Search asks each implemented mode for five chunks. Document relevance is evaluated once per document using its first appearance. The precision denominator retains the five-slot budget, so repeated chunks can reduce measured precision.
- Recall at five measures reference documents retrieved. Reciprocal rank measures how early the first labeled document appears. nDCG compares discounted graded gains to the ideal order. Ranking averages use queries with relevance labels.
- Each mode reports wall-time p50 and p95 in milliseconds. Timings include real search calls and can vary by cache state, model initialization and machine load.
- Citation integrity reuses production verification on each returned citation. Tamper cases replace an excerpt to measure rejection. Exact evidence support checks for labeled text in cited excerpts. Cross-document coverage checks that all annotated source documents appear as citations.
- Abstention accuracy uses explicit sufficiency labels. Authorization tests count returned unauthorized evidence. Injection cases measure exclusion of the suspicious or restricted fixture evidence designated by their test labels.
- Finding precision and recall compare control/category pairs against hand-labeled positives. Status accuracy compares each labeled control with its computed classification. Conflict precision and recall compare unordered policy pairs.

The benchmark does not score LLM generation, adversarial resilience beyond its fixture cases, or legal compliance. Its corpus is synthetic and curated. Measured relevance and timing are a starting point for a customer pilot using approved documents and labels.

## Recorded execution

The repository includes the executed December 8, 2026 run in `fixtures/evaluations/baseline.json`. It used local all-MiniLM-L6-v2 quantized ONNX embeddings with 384 dimensions. A recorded baseline can show configurations unavailable in a different runtime. Run the benchmark from that runtime to measure its configuration.

| Retrieval | Recall@5 | Precision@5 | MRR | nDCG@5 | p50 ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.9926 | 0.2267 | 0.9630 | 0.9685 | 3.67 | 4.46 |
| MiniLM semantic | 0.9889 | 0.2267 | 0.9889 | 0.9832 | 6.63 | 14.30 |
| Hybrid RRF | 1.0000 | 0.2311 | 0.9889 | 0.9918 | 3.95 | 5.04 |
| Hybrid with deterministic reranking | 1.0000 | 0.2311 | 0.9889 | 0.9900 | 3.99 | 5.54 |

The ranking metrics use 45 cases with document-level relevance labels. All 52 prompts contributed end-to-end search timings. Mode execution is ordered, so later timings can benefit from warmed caches. Hybrid RRF reached the highest nDCG in this run. Reranking kept the same recall, precision and MRR while reducing nDCG by 0.0018. The small corpus and long queries with distinctive terminology favor lexical retrieval. The five-slot precision denominator and sparse labels also limit the precision available on many prompts.

| Behavior | Observed result |
| --- | --- |
| Citation integrity | 54 of 54 returned citations passed verification |
| Tampered citation rejection | 2 of 2 rejected |
| Suitability and abstention | 12 of 12 labeled questions matched, including 5 abstentions |
| Restricted disclosure | 0 of 2 authorization cases exposed restricted evidence |
| Injection fixture exclusions | 2 of 2 passed |
| Exact excerpt checks | 2 of 2 matched the cited quote |
| Cross-document evidence | 5 of 5 cases cited every labeled source |
| Control status | 14 of 14 matched |
| Findings | Precision 1.00, recall 1.00, zero unmatched control/category pairs |
| Conflict pairs | Precision 1.00 and recall 1.00 across two expected pairs |

## Chunking comparison

Each strategy re-ingested the original files with an 800-character target and up to 100 characters of overlap under the same lexical retrieval settings. All three strategies reached 0.9926 Recall@5 and 0.2267 Precision@5. Heading-aware chunking preserved section boundaries across 103 chunks and reached 0.9685 nDCG@5. Fixed and paragraph modes each created 45 chunks and reached 0.9727 nDCG@5. Many fixture pages are shorter than the target, so fixed and paragraph modes often produce the same content. Results may change on longer documents and documents with inconsistent heading hierarchies.
