"""Dense-embedding retrieval over H2 chunks using Voyage AI.

Embeds every chunk once at init (cached on disk), then cosine-scores queries
at lookup time. Stays under the same `search(query, top_k) -> list[ScoredChunk]`
interface as the keyword strategies so the retrieval eval can swap them freely.

Requires VOYAGE_API_KEY. The voyageai SDK is imported lazily so tests that
don't touch this module don't need the package installed.
"""
from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from agent.retrieval.base import Chunk, ScoredChunk
from agent.retrieval.chunking import load_all_chunks_h2

VOYAGE_MODEL = "voyage-3-lite"
_CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache" / "voyage"


def _voyage_client():
    """Lazy import so test environments without voyageai still work."""
    import voyageai  # noqa: PLC0415

    return voyageai.Client()


def _chunk_corpus_hash(chunks: list[Chunk]) -> str:
    h = hashlib.sha256()
    for c in chunks:
        h.update(c.chunk_id.encode())
        h.update(b"\n")
        h.update(c.content.encode())
        h.update(b"\n--\n")
    return h.hexdigest()[:16]


def _embed_documents(texts: list[str], client: Any | None = None) -> list[list[float]]:
    client = client or _voyage_client()
    result = client.embed(texts, model=VOYAGE_MODEL, input_type="document")
    return list(result.embeddings)


def _embed_query(text: str, client: Any | None = None) -> list[float]:
    client = client or _voyage_client()
    result = client.embed([text], model=VOYAGE_MODEL, input_type="query")
    return list(result.embeddings[0])


def _cosine(a: list[float], b: list[float]) -> float:
    import math

    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


@lru_cache(maxsize=1)
def _indexed(corpus_hash: str | None = None) -> tuple[list[Chunk], list[list[float]]]:
    """Embed all chunks once. Persisted to .cache/voyage/<hash>.json across runs."""
    chunks = load_all_chunks_h2()
    h = corpus_hash or _chunk_corpus_hash(chunks)
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = _CACHE_DIR / f"{h}.json"
    if cache_path.exists():
        embeddings = json.loads(cache_path.read_text())
    else:
        if not os.environ.get("VOYAGE_API_KEY"):
            raise RuntimeError(
                "VOYAGE_API_KEY not set — needed to embed the policy corpus on first run."
            )
        embeddings = _embed_documents([c.content for c in chunks])
        cache_path.write_text(json.dumps(embeddings))
    return chunks, embeddings


def search(query: str, top_k: int = 3, client: Any | None = None) -> list[ScoredChunk]:
    chunks, embeddings = _indexed()
    qvec = _embed_query(query, client=client)
    scored = [
        ScoredChunk(chunk=c, score=_cosine(qvec, ev))
        for c, ev in zip(chunks, embeddings)
    ]
    scored.sort(key=lambda s: s.score, reverse=True)
    return scored[:top_k]
