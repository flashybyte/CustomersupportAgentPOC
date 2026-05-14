"""Policy search — thin adapter over `agent.retrieval.keyword_h2`.

This module exists for back-compat with the agent runtime: it returns the
public `PolicyChunk` Pydantic model, while the underlying retrieval lives in
`agent/retrieval/` where multiple strategies (keyword/fixed/dense) coexist
behind a shared interface.
"""
from agent.retrieval.keyword_h2 import search as _h2_search
from agent.schema import PolicyChunk


def search_policies(query: str, top_k: int = 3) -> list[PolicyChunk]:
    return [
        PolicyChunk(
            policy_id=s.chunk.chunk_id,
            title=s.chunk.title,
            snippet=s.chunk.content[:600],
        )
        for s in _h2_search(query, top_k=top_k)
    ]
