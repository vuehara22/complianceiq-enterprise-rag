"""Deterministic retrieval, evidence selection, and citation verification."""

import math
import re
import unicodedata
from collections import Counter
from datetime import date

from .document_ingestion import ROLES, IngestionError, ingest, suspicious
from .embeddings import EmbeddingError, get_provider

__all__ = [
    "IngestionError",
    "allowed",
    "answer",
    "capabilities",
    "ingest",
    "search",
    "verify_citation",
]

MAX_QUERY_LENGTH = 1_000
MAX_TOP_K = 20
MAX_CANDIDATES = 4_000
SEMANTIC_FLOOR = 0.30
RRF_K = 60
METHOD = "deterministic relevance reranking"
ABSTENTION = "The available authorized documents do not provide sufficient evidence to answer this question."
ARTIFACT_INTENT = re.compile(
    r"\b(?:which|what|show|find|list)\b.{0,40}\b(?:documents?|records?|artifacts?|evidence)\b"
    r".{0,30}\b(?:support|prove|demonstrate|substantiate|show)\b",
    re.IGNORECASE,
)
NAMED_SOURCE_INTENT = re.compile(
    r"^(?:please\s+)?(?:read|open)\s+(?:the\s+)?(.+)", re.IGNORECASE
)
SOURCE_CLASSIFICATION_TERMS = {"highly", "restricted", "confidential", "internal"}
INVENTORY_INTENT = re.compile(
    r"\b(?:which|what)\b.{1,70}\b(?:are|were)\s+(?:listed|recorded)\b", re.IGNORECASE
)
MEASUREMENT_INTENT = re.compile(
    r"\b(?:period|frequency|timeline|threshold|time objective|how (?:often|soon|long|many)"
    r"|minimum|maximum|deadline|duration)\b",
    re.IGNORECASE,
)
MEASUREMENT = re.compile(
    r"\b(?:\d+(?:[.,]\d+)?|zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirty|sixty|ninety|one hundred)\s*(?:seconds?|minutes?|hours?|"
    r"(?:business )?days?|weeks?|months?|years?|characters?|%)\b"
    r"|\b(?:daily|weekly|monthly|quarterly|annually|each quarter|each year|each month)\b",
    re.IGNORECASE,
)
ARTIFACT_TERMS = {
    "artifact",
    "support",
    "proof",
    "evidence",
    "control",
    "demonstrate",
    "show",
    "record",
    "list",
}
FOCUS_SUFFIX = re.compile(
    r"\b(?:according to|as specified in|as documented in)\b", re.IGNORECASE
)
MEASUREMENT_TERMS = {
    "period",
    "frequency",
    "timeline",
    "threshold",
    "time",
    "objective",
    "often",
    "soon",
    "long",
    "many",
    "minimum",
    "maximum",
    "deadline",
    "duration",
    "test",
    "measure",
}
NORMALIZED_TERMS = {
    "approval": "approve",
    "approved": "approve",
    "approves": "approve",
    "retain": "retain",
    "retained": "retain",
    "retention": "retain",
    "tested": "test",
    "testing": "test",
}
STOP_WORDS = (
    "a an and any are as at be been before by can could did do does each for from had has have "
    "how i if in into is it me more of on or our should some than that the their there these they "
    "this those to under us was we were what when where which who will with would you your "
    "please find tell show describe explain need about current required must based according using "
    "information documentation document policy policies requirement requirements applicable"
)
STOP = frozenset(STOP_WORDS.split())


def allowed(document: dict, role: str) -> bool:
    return role in ROLES and (
        role == "admin" or not document.get("roles") or role in document["roles"]
    )


def _term(word: str) -> str:
    if word in NORMALIZED_TERMS:
        return NORMALIZED_TERMS[word]
    if len(word) > 5 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[\w]+", unicodedata.normalize("NFKC", text).casefold())
    return [_term(word) for word in words if word not in STOP and len(word) > 1]


def _query_text(query: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", query).split())[:MAX_QUERY_LENGTH]


def _day(value: str | None, default: date) -> date:
    try:
        return date.fromisoformat(value) if value else default
    except (ValueError, TypeError):
        return default


def _matches(document: dict, filters: dict, as_of: date) -> bool:
    fields = (
        "department",
        "type",
        "version",
        "status",
        "policy_key",
        "document_id",
        "confidentiality",
        "owner",
    )
    for key in fields:
        value = filters.get(key)
        if value is not None:
            choices = value if isinstance(value, list) else [value]
            field = document.get("id" if key == "document_id" else key, "")
            if str(field).casefold() not in {
                str(choice).casefold() for choice in choices
            }:
                return False
    effective = _day(document.get("effective_date"), date.min)
    end = _day(document.get("effective_until"), date.max)
    if filters.get("as_of"):
        return (
            document.get("status") in {"active", "superseded"}
            and effective <= as_of <= end
        )
    if filters.get("historical") or filters.get("version") or filters.get("status"):
        return True
    return document.get("status", "active") == "active" and effective <= as_of <= end


def _active_as_of(documents: list[dict], as_of: date) -> list[dict]:
    effective: dict[str, date] = {}
    for document in documents:
        family = document.get("policy_key") or document["id"]
        day = _day(document.get("effective_date"), date.min)
        effective[family] = max(day, effective.get(family, date.min))
    return [
        document
        for document in documents
        if _day(document.get("effective_date"), date.min)
        == effective[document.get("policy_key") or document["id"]]
    ]


def _collect(
    documents: list[dict], role: str, filters: dict
) -> tuple[list[tuple[dict, dict]], dict]:
    if "as_of" in filters:
        try:
            as_of = date.fromisoformat(filters["as_of"])
        except (TypeError, ValueError) as exc:
            raise ValueError("as_of must be an ISO date.") from exc
    else:
        as_of = date.today()
    visible: list[dict] = []
    authorized_chunks = 0
    filtered = {"metadata_or_lifecycle": 0, "quarantined": 0, "budget": 0}
    for document in documents:
        if not allowed(document, role):
            continue
        count = sum(allowed(chunk, role) for chunk in document.get("chunks", []))
        authorized_chunks += count
        if _matches(document, filters, as_of):
            visible.append(document)
    if filters.get("as_of") and not filters.get("version"):
        visible = _active_as_of(visible, as_of)
    candidates = []
    for document in visible:
        for chunk in document.get("chunks", []):
            if not allowed(chunk, role):
                continue
            if chunk.get("suspicious") or suspicious(chunk["text"]):
                filtered["quarantined"] += 1
            elif len(candidates) < MAX_CANDIDATES:
                candidates.append((document, chunk))
            else:
                filtered["budget"] += 1
    filtered["metadata_or_lifecycle"] = (
        authorized_chunks
        - len(candidates)
        - filtered["quarantined"]
        - filtered["budget"]
    )
    return candidates, filtered


def _bm25(query: set[str], corpus: list[list[str]]) -> list[float]:
    if not corpus:
        return []
    frequencies = [Counter(terms) for terms in corpus]
    avg_length = max(1, sum(map(len, corpus)) / len(corpus))
    idf = {}
    for term in sorted(query):
        frequency = sum(term in row for row in frequencies)
        idf[term] = math.log1p((len(corpus) - frequency + 0.5) / (frequency + 0.5))
    output = []
    for terms, counts in zip(corpus, frequencies, strict=True):
        balance = 1.5 * (0.25 + 0.75 * len(terms) / avg_length)
        score = sum(
            idf[term] * counts[term] * 2.5 / (counts[term] + balance) for term in idf
        )
        output.append(score)
    return output


def rank_fusion(*rankings: list[int], constant: int = RRF_K) -> dict[int, float]:
    """Calculate reciprocal rank fusion over one or more ranked candidate lists."""
    fused: dict[int, float] = {}
    for ranking in rankings:
        for position, candidate in enumerate(ranking, 1):
            fused[candidate] = fused.get(candidate, 0) + 1 / (constant + position)
    return fused


def capabilities() -> dict:
    model, limitation = get_provider()
    return {
        "modes": ["lexical", "semantic", "hybrid"] if model else ["lexical"],
        "semantic_available": model is not None,
        "model": model.model_id if model else None,
        "dimension": model.dimension if model else None,
        "index_version": model.index_version if model else None,
        "default_mode": "hybrid" if model else "lexical",
        "reranking": METHOD,
        "limitation": limitation,
    }


def _positionally_rank(
    scores: list[float], floor: float, candidates: list[tuple[dict, dict]]
) -> list[int]:
    eligible = (position for position, score in enumerate(scores) if score > floor)
    return sorted(
        eligible,
        key=lambda position: (-scores[position], candidates[position][1]["id"]),
    )


def search(
    documents: list[dict],
    query: str,
    role: str,
    mode: str = "hybrid",
    top_k: int = 8,
    filters: dict | None = None,
    rerank: bool = True,
) -> dict:
    """Authorize first, score a bounded candidate set, and return source evidence."""
    if mode not in {"lexical", "semantic", "hybrid"}:
        raise ValueError("Unsupported retrieval mode.")
    query = _query_text(query)
    requested_mode = mode
    model = None
    fallback_reason = None
    if mode != "lexical":
        model, fallback_reason = get_provider()
        if model is None:
            mode = "lexical"
    top_k = max(1, min(top_k, MAX_TOP_K))
    candidates, filtered = _collect(documents, role, filters or {})
    distinct_terms = set(_tokens(query))
    ranking_text = [
        f"{doc['title']} {chunk['section']}\n{chunk['text']}"
        for doc, chunk in candidates
    ]
    lexical_corpus = [_tokens(text) for text in ranking_text]
    lexical = (
        _bm25(distinct_terms, lexical_corpus)
        if query and mode in {"lexical", "hybrid"}
        else None
    )
    semantic = None
    if query and model and candidates:
        try:
            vectors = model.embed([query, *ranking_text])
            if vectors.shape != (len(candidates) + 1, model.dimension):
                raise ValueError("Unexpected embedding index dimensions.")
            semantic = (vectors[1:] @ vectors[0]).tolist()
        except (EmbeddingError, ValueError):
            fallback_reason = (
                "Semantic execution failed. This request used BM25 lexical retrieval."
            )
            mode = "lexical"
            model = None
            lexical = _bm25(distinct_terms, lexical_corpus)
    lexical_rank = (
        _positionally_rank(lexical, 0, candidates) if lexical is not None else []
    )
    semantic_rank = (
        _positionally_rank(semantic, SEMANTIC_FLOOR, candidates)
        if semantic is not None
        else []
    )
    fused = rank_fusion(lexical_rank, semantic_rank) if mode == "hybrid" else None
    selected = (
        sorted(
            fused,
            key=lambda position: (-fused[position], candidates[position][1]["id"]),
        )
        if fused is not None
        else lexical_rank
        if mode == "lexical"
        else semantic_rank
    )
    pool = selected[: max(35, top_k * 3)]
    hits = []
    for rank, position in enumerate(pool, 1):
        doc, chunk = candidates[position]
        overlaps = distinct_terms.intersection(lexical_corpus[position])
        coverage = len(overlaps) / max(1, len(distinct_terms))
        body_tokens = set(_tokens(chunk["text"]))
        body_coverage = len(distinct_terms.intersection(body_tokens)) / max(
            1, len(distinct_terms)
        )
        authority = (
            0.13
            if str(doc.get("type", "")).casefold()
            in {"policy", "procedure", "standard"}
            else 0
        )
        version = 0.08 if doc.get("status") == "active" else 0
        effective = _day(doc.get("effective_date"), date.min)
        recency = 0.04 * max(0.0, 1 - max(0, (date.today() - effective).days) / 1_825)
        base = 1 / (1 + (rank - 1) * 0.18)
        relevance = (
            base
            + coverage * 0.55
            + body_coverage * 0.35
            + authority
            + version
            + recency
        )
        lexical_score = lexical[position] if lexical is not None else None
        semantic_score = semantic[position] if semantic is not None else None
        hits.append(
            {
                "chunk_id": chunk["id"],
                "document_id": doc["id"],
                "title": doc["title"],
                "text": chunk["text"],
                "section": chunk["section"],
                "page": chunk["page"],
                "version": chunk["version"],
                "lexical_score": round(lexical_score, 6)
                if lexical_score is not None
                else None,
                "semantic_score": round(semantic_score, 6)
                if semantic_score is not None
                else None,
                "fused_score": round(fused[position], 8) if fused is not None else None,
                "fused_rank": rank if fused is not None else None,
                "retrieval_rank": rank,
                "relevance": round(relevance, 6) if rerank else None,
                "coverage": round(coverage, 4),
                "body_coverage": round(body_coverage, 4),
                "effective_date": doc.get("effective_date"),
                "status": doc.get("status"),
                "type": doc.get("type"),
                "department": doc.get("department"),
                "owner": doc.get("owner"),
                "filename": doc.get("filename"),
                "confidentiality": doc.get("confidentiality"),
            }
        )
    if rerank:
        hits.sort(key=lambda hit: (-hit["relevance"], hit["retrieval_rank"]))
    for rank, hit in enumerate(hits, 1):
        hit["rank"] = rank
    return {
        "hits": hits[:top_k],
        "mode": mode,
        "requested_mode": requested_mode,
        "reranking": METHOD if rerank else "disabled",
        "filtered_count": sum(filtered.values()),
        "filtered": filtered,
        "model": model.model_id if model else None,
        "index_version": model.index_version if model else None,
        "fallback_reason": fallback_reason,
    }


def verify_citation(
    citation: dict, hits: list[dict], documents: list[dict], role: str
) -> bool:
    """Validate exact source binding, audience, membership, excerpt, version, and location."""
    key = (citation.get("document_id"), citation.get("chunk_id"))
    member = next(
        (hit for hit in hits if (hit.get("document_id"), hit.get("chunk_id")) == key),
        None,
    )
    document = next((item for item in documents if item.get("id") == key[0]), None)
    if not member or not document or not allowed(document, role):
        return False
    chunk = next(
        (item for item in document.get("chunks", []) if item.get("id") == key[1]), None
    )
    quote = citation.get("quote", citation.get("text"))
    if (
        not chunk
        or not allowed(chunk, role)
        or chunk.get("suspicious")
        or suspicious(chunk["text"])
    ):
        return False
    if (
        not isinstance(quote, str)
        or not quote.strip()
        or quote not in chunk["text"]
        or member.get("text") != chunk["text"]
        or chunk.get("document_id") != key[0]
        or (
            "quote" in citation
            and "text" in citation
            and citation["text"] != chunk["text"]
        )
    ):
        return False
    return (
        citation.get("version") == chunk.get("version") == document.get("version")
        and all(
            citation.get(field) == chunk.get(field) for field in ("page", "section")
        )
        and ("title" not in citation or citation["title"] == document.get("title"))
    )


def _excerpt(text: str, terms: set[str], limit: int = 450) -> str:
    if len(text) <= limit:
        return text
    spans = [match.span() for match in re.finditer(r"[^\n.!?]+(?:[.!?]|$)", text)]
    if not spans:
        return text[:limit]
    best_start, best_end = max(
        spans,
        key=lambda span: len(terms.intersection(_tokens(text[span[0] : span[1]]))),
    )
    start = max(0, best_end - limit) if best_end - best_start > limit else best_start
    return text[start : start + limit].strip()


def _decompose(query: str) -> list[str]:
    clauses = re.split(
        r"(?i)\s+(?:and|also)\s+(?=(?:what|who|when|which|where|how)\b)|\?\s+(?=\w)",
        query,
    )
    if len(clauses) == 1:
        conjuncts = re.split(r"(?i)\s+and\s+", clauses[0], maxsplit=1)
        if len(conjuncts) == 2 and all(
            MEASUREMENT_INTENT.search(item) for item in conjuncts
        ):
            clauses = conjuncts
    return [clause.strip() for clause in clauses if clause.strip()][:3]


def _body(text: str) -> str:
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


def _scope_terms(text: str) -> set[str]:
    regions = set(re.findall(r"\b(?:US|EU|UK)\b", text))
    for name, label in (
        ("United States", "US"),
        ("European Union", "EU"),
        ("United Kingdom", "UK"),
        ("Canada", "CA"),
        ("Global", "GLOBAL"),
    ):
        if re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE):
            regions.add(label)
    return regions


def _requirement(hit: dict, document: dict, query: str) -> dict | None:
    text = " ".join(hit["quote"].casefold().split())
    scope = _scope_terms(query)
    for rule in document.get("requirements", []):
        excerpt = " ".join(rule.get("excerpt", "").casefold().split())
        if (
            excerpt
            and excerpt in text
            and (not scope or scope & _scope_terms(rule.get("scope", "")))
        ):
            return rule
    return None


def _approved_artifact(document: dict) -> bool:
    artifact = document.get("type", "").casefold() in {
        "evidence",
        "evidence record",
        "assessment",
        "record",
        "log",
    }
    active = document.get("status", "active") == "active"
    current = _day(document.get("valid_until"), date.max) >= date.today()
    return bool(artifact and active and current and document.get("approved"))


def _companion_citations(
    candidates: list[dict], indexed: dict, query: str, measurement: bool
) -> list[dict]:
    primary = candidates[0]
    related = [
        item for item in candidates[1:] if item["document_id"] != primary["document_id"]
    ]
    if measurement:
        rule = _requirement(primary, indexed[primary["document_id"]], query)
        if rule:
            matches = []
            for item in related:
                candidate_rule = _requirement(item, indexed[item["document_id"]], query)
                if candidate_rule and candidate_rule["key"] == rule["key"]:
                    same_scope = candidate_rule["scope"] == rule["scope"]
                    matches.append((same_scope, item))
            return [
                item for _, item in sorted(matches, key=lambda pair: not pair[0])[:2]
            ]
        return []
    return [
        item
        for item in related
        if item["coverage"] >= max(0.64, primary["coverage"] - 0.16)
        and item["body_coverage"] >= max(0.60, primary["body_coverage"] - 0.16)
    ][:1]


def answer(
    documents: list[dict],
    query: str,
    role: str,
    mode: str = "hybrid",
    top_k: int = 8,
    filters: dict | None = None,
    rerank: bool = True,
) -> dict:
    """Select and verify verbatim excerpts without an LLM or document-controlled actions."""
    query = _query_text(query)
    is_suspicious = suspicious(query)
    result = search(
        documents, "" if is_suspicious else query, role, mode, top_k, filters, rerank
    )
    clauses = [] if is_suspicious else _decompose(query)
    indexed = {
        document["id"]: document for document in documents if allowed(document, role)
    }
    citations = []
    used = set()
    supported_clauses = 0
    considered = list(result["hits"])
    for clause in clauses:
        terms = set(_tokens(FOCUS_SUFFIX.split(clause, maxsplit=1)[0]))
        if not terms:
            continue
        artifact_intent = bool(ARTIFACT_INTENT.search(clause))
        measurement_intent = bool(MEASUREMENT_INTENT.search(clause))
        inventory_intent = bool(INVENTORY_INTENT.search(clause))
        source = NAMED_SOURCE_INTENT.match(clause)
        named_source_terms = (
            set(_tokens(source[1])) - SOURCE_CLASSIFICATION_TERMS if source else set()
        )
        quota = max(top_k, 14) if measurement_intent or artifact_intent else top_k
        scoped = (
            search(documents, clause, role, mode, quota, filters, rerank)["hits"]
            if len(clauses) > 1 or quota > top_k
            else result["hits"]
        )
        candidates = []
        artifact_focus = terms - ARTIFACT_TERMS
        measurement_focus = terms - MEASUREMENT_TERMS
        scope = _scope_terms(clause)
        for hit in scoped:
            if named_source_terms and not any(
                named_source_terms.issubset(_tokens(hit[field]))
                for field in ("title", "section")
            ):
                continue
            quote = _excerpt(hit["text"], terms)
            body = _body(quote)
            document = indexed[hit["document_id"]]
            body_terms = set(_tokens(body))
            if len(body.split()) < 5:
                continue
            if scope and not scope.intersection(_scope_terms(quote)):
                continue
            if artifact_intent and (
                not _approved_artifact(document)
                or len(artifact_focus.intersection(body_terms))
                < min(len(artifact_focus), 2)
                or not artifact_focus
            ):
                continue
            if measurement_intent and (
                not MEASUREMENT.search(body)
                or (
                    measurement_focus and not measurement_focus.intersection(body_terms)
                )
            ):
                continue
            lexical_overlap = len(set(_tokens(quote)).intersection(terms))
            minimum_overlap = min(len(terms), max(2, math.ceil(len(terms) * 0.36)))
            semantic_score = hit.get("semantic_score")
            strength = lexical_overlap >= minimum_overlap or (
                semantic_score is not None
                and semantic_score >= 0.60
                and lexical_overlap >= 1
            )
            citation = {**hit, "quote": quote}
            if not strength and not (
                measurement_intent and _requirement(citation, document, clause)
            ):
                continue
            if verify_citation(citation, scoped, documents, role):
                candidates.append(citation)
        if not candidates:
            continue
        if inventory_intent:
            candidates.sort(
                key=lambda item: not _approved_artifact(indexed[item["document_id"]])
            )
        if measurement_intent:
            candidates.sort(
                key=lambda item: (
                    -len(measurement_focus.intersection(_tokens(_body(item["quote"])))),
                    not bool(_requirement(item, indexed[item["document_id"]], clause)),
                )
            )
        supported_clauses += 1
        lead = candidates[0]
        if len(clauses) > 1 and lead["document_id"] in used:
            alternate = next(
                (
                    candidate
                    for candidate in candidates
                    if candidate["document_id"] not in used
                ),
                None,
            )
            if alternate and alternate["coverage"] >= lead["coverage"] - 0.15:
                lead = alternate
        to_add = [lead]
        if len(clauses) == 1:
            to_add.extend(
                _companion_citations(candidates, indexed, clause, measurement_intent)
            )
        for citation in to_add:
            if citation["document_id"] in used:
                continue
            used.add(citation["document_id"])
            citations.append(citation)
            if not any(hit["chunk_id"] == citation["chunk_id"] for hit in considered):
                considered.append(
                    next(
                        hit for hit in scoped if hit["chunk_id"] == citation["chunk_id"]
                    )
                )
    sufficient = bool(citations) and len(clauses) == supported_clauses
    if sufficient:
        summary = "\n\n".join(
            f"{citation['title']} (v{citation['version']}): {citation['quote']}"
            for citation in citations
        )
        if not (filters or {}).get("historical"):
            values = {}
            for citation in citations:
                document = indexed[citation["document_id"]]
                rule = _requirement(citation, document, query)
                if (
                    document.get("status") == "active"
                    and rule
                    and rule.get("operator", "exact") == "exact"
                ):
                    values.setdefault((rule["key"], rule["scope"]), set()).add(
                        str(rule["value"])
                    )
            conflicting = [
                scope for (_, scope), stated in values.items() if len(stated) > 1
            ]
            if conflicting:
                summary = f"Active sources specify different requirements for {', '.join(conflicting)}. Review the source excerpts before applying a requirement.\n\n{summary}"
    else:
        summary = ABSTENTION
        citations = []
    return {
        **result,
        "hits": considered,
        "answer": summary,
        "citations": citations,
        "sufficient": sufficient,
        "subqueries_count": len(clauses),
        "query_blocked": is_suspicious,
        "generation_mode": "deterministic evidence retrieval",
        "limitations": [
            "Answers quote authorized sources without a language model.",
            "Citation verification checks source integrity and exact text. It does not evaluate semantic entailment.",
            "Coverage and similarity thresholds are heuristics and can miss indirect or ambiguous evidence.",
            *([result["fallback_reason"]] if result["fallback_reason"] else []),
        ],
    }
