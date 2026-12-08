"""Sentence embeddings with a local default and an opt-in remote provider."""

import functools
import hashlib
import os
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx
import numpy as np
from numpy.typing import NDArray

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2@1110a243"
INDEX_VERSION = "minilm-l6-v2-1110a243-onnx-q8-avx2-mean-l2-256-v1"
DIMENSION = 384
DEFAULT_DIRECTORY = Path(__file__).resolve().parents[1] / ".models" / "minilm"
BATCH_SIZE = 32
CACHE_LIMIT = 4_096
MAX_REMOTE_DIMENSION = 4_096

Vector = NDArray[np.float32]


class EmbeddingError(ValueError):
    """A configured embedding provider could not return compatible vectors."""


class EmbeddingProvider(Protocol):
    model_id: str
    index_version: str
    dimension: int

    def embed(self, texts: list[str]) -> Vector:
        """Return unit-normalized vectors in input order."""


class MiniLMProvider:
    model_id = MODEL_ID
    index_version = INDEX_VERSION
    dimension = DIMENSION

    def __init__(self, directory: Path):
        import onnxruntime
        from tokenizers import Tokenizer

        onnxruntime.disable_telemetry_events()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = onnxruntime.InferenceSession(
            str(directory / "model_quint8_avx2.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_padding()
        self.tokenizer.enable_truncation(max_length=256)
        self.input_names = {value.name for value in self.session.get_inputs()}
        self.cache: OrderedDict[str, Vector] = OrderedDict()
        self.lock = threading.RLock()

    def _encode(self, texts: list[str]) -> Vector:
        encoded = self.tokenizer.encode_batch(texts)
        input_ids = np.asarray([item.ids for item in encoded], dtype=np.int64)
        attention_mask = np.asarray(
            [item.attention_mask for item in encoded], dtype=np.int64
        )
        token_type_ids = np.asarray([item.type_ids for item in encoded], dtype=np.int64)
        inputs = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "token_type_ids": token_type_ids,
        }
        try:
            hidden = self.session.run(
                None, {key: inputs[key] for key in self.input_names}
            )[0]
        except Exception as exc:
            raise EmbeddingError(
                "The local embedding model could not execute."
            ) from exc
        if hidden.shape != (*input_ids.shape, self.dimension):
            raise ValueError(
                "Embedding output does not match the configured model dimension."
            )
        mask = attention_mask[:, :, None].astype(np.float32)
        pooled = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.isfinite(pooled).all() or np.any(norms <= 0):
            raise ValueError("Embedding model returned an invalid vector.")
        return (pooled / norms).astype(np.float32)

    def embed(self, texts: list[str]) -> Vector:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        with self.lock:
            keys = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
            missing = {
                key: text
                for key, text in zip(keys, texts, strict=True)
                if key not in self.cache
            }
            batches = list(missing)
            for start in range(0, len(batches), BATCH_SIZE):
                batch = batches[start : start + BATCH_SIZE]
                self.cache.update(
                    zip(
                        batch,
                        self._encode([missing[key] for key in batch]),
                        strict=True,
                    )
                )
            vectors = np.stack([self.cache[key] for key in keys])
            for key in keys:
                self.cache.move_to_end(key)
            while len(self.cache) > CACHE_LIMIT:
                self.cache.popitem(last=False)
            return vectors


class RemoteEmbeddingProvider:
    """OpenAI-compatible embeddings from an explicitly configured HTTPS endpoint."""

    def __init__(self, endpoint: str, model: str, secret: str, dimension: int):
        parts = urlsplit(endpoint)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or not model
            or not secret
            or not 1 <= dimension <= MAX_REMOTE_DIMENSION
        ):
            raise EmbeddingError(
                "External embedding configuration is incomplete or invalid."
            )
        self.endpoint = endpoint
        self.model_id = model
        self.secret = secret
        self.dimension = dimension
        tag = hashlib.sha256(f"{endpoint}|{model}|{dimension}".encode()).hexdigest()[
            :16
        ]
        self.index_version = f"external-{tag}-l2-v1"

    def embed(self, texts: list[str]) -> Vector:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        batches = []
        try:
            with httpx.Client(
                timeout=httpx.Timeout(10, connect=3), follow_redirects=False
            ) as client:
                # Reject a request whose batch count would create a long external workload.
                if len(texts) > 256:
                    raise EmbeddingError(
                        "The external embedding request exceeds the corpus budget."
                    )
                for start in range(0, len(texts), BATCH_SIZE):
                    batch = texts[start : start + BATCH_SIZE]
                    response = client.post(
                        self.endpoint,
                        headers={"Authorization": f"Bearer {self.secret}"},
                        json={
                            "model": self.model_id,
                            "input": batch,
                            "encoding_format": "float",
                        },
                    )
                    response.raise_for_status()
                    rows = sorted(response.json()["data"], key=lambda row: row["index"])
                    if [row["index"] for row in rows] != list(range(len(batch))):
                        raise EmbeddingError(
                            "External embedding indexes are inconsistent."
                        )
                    vectors = np.asarray(
                        [row["embedding"] for row in rows], dtype=np.float32
                    )
                    if (
                        vectors.shape != (len(batch), self.dimension)
                        or not np.isfinite(vectors).all()
                    ):
                        raise EmbeddingError(
                            "External vectors do not match the configured dimension."
                        )
                    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
                    if np.any(norms <= 0) or not np.isfinite(norms).all():
                        raise EmbeddingError(
                            "External embedding model returned an invalid vector."
                        )
                    batches.append(vectors / norms)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise EmbeddingError(
                "The external embedding request failed validation."
            ) from exc
        return np.concatenate(batches)


@functools.lru_cache(maxsize=4)
def _load(directory: Path) -> tuple[EmbeddingProvider | None, str | None]:
    required = ("model_quint8_avx2.onnx", "tokenizer.json")
    if not all((directory / filename).is_file() for filename in required):
        return (
            None,
            "Local MiniLM artifacts are unavailable. Only BM25 lexical retrieval is active.",
        )
    try:
        provider = MiniLMProvider(directory)
        provider.embed(["Local embedding startup verification."])
        return provider, None
    except Exception:  # noqa: BLE001 - handle implementation-specific ONNX startup failures
        return (
            None,
            "Local MiniLM could not initialize. Only BM25 lexical retrieval is active.",
        )


def get_provider() -> tuple[EmbeddingProvider | None, str | None]:
    selection = os.environ.get("COMPLIANCEIQ_EMBEDDINGS", "local")
    if selection == "external":
        try:
            model = RemoteEmbeddingProvider(
                os.environ.get("COMPLIANCEIQ_EMBEDDING_ENDPOINT", ""),
                os.environ.get("COMPLIANCEIQ_EMBEDDING_MODEL", ""),
                os.environ.get("COMPLIANCEIQ_EMBEDDING_API_KEY", ""),
                int(os.environ.get("COMPLIANCEIQ_EMBEDDING_DIMENSION", "0")),
            )
        except ValueError:
            return (
                None,
                "External embedding configuration is invalid. Only BM25 lexical retrieval is active.",
            )
        return model, None
    if selection != "local":
        return (
            None,
            "Local semantic retrieval is disabled. Only BM25 lexical retrieval is active.",
        )
    directory = Path(os.environ.get("COMPLIANCEIQ_MODEL_DIR", DEFAULT_DIRECTORY))
    return _load(directory.resolve())
