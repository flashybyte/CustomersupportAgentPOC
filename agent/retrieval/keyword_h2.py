"""Keyword retrieval over H2-heading chunks.

This matches the current production behaviour in `agent/tools/policies.py`
(which is now a thin wrapper around this module so the eval and the agent
runtime share a single source of truth).
"""
from __future__ import annotations

import re
from functools import lru_cache

from agent.retrieval.base import Chunk, ScoredChunk
from agent.retrieval.chunking import load_all_chunks_h2

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {"the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "is", "be", "by", "with"}
)


def _tokenize(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS}


@lru_cache(maxsize=1)
def _indexed() -> list[tuple[Chunk, set[str]]]:
    return [(c, _tokenize(c.content)) for c in load_all_chunks_h2()]


def search(query: str, top_k: int = 3) -> list[ScoredChunk]:
    qtokens = _tokenize(query)
    if not qtokens:
        return []
    scored = [
        ScoredChunk(chunk=c, score=float(len(qtokens & terms)))
        for c, terms in _indexed()
    ]
    scored.sort(key=lambda s: s.score, reverse=True)
    return [s for s in scored[:top_k] if s.score > 0]
