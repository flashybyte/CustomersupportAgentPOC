"""Retrieval strategies for policy lookup.

Three strategies expose a common interface (`search(query, top_k) -> list[ScoredChunk]`):
- keyword_h2:    structural H2-heading chunks + keyword overlap (production default)
- keyword_fixed: fixed-size 500-char chunks + keyword overlap (ablation baseline)
- dense_voyage:  H2 chunks + Voyage embeddings + cosine (cost/quality candidate)
"""
from agent.retrieval.base import Chunk, ScoredChunk
from agent.retrieval.chunking import chunk_h2, chunk_fixed

__all__ = ["Chunk", "ScoredChunk", "chunk_h2", "chunk_fixed"]
