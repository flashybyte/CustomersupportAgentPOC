"""Structural test for the retrieval eval orchestrator (no network)."""
from __future__ import annotations

from agent.retrieval.base import Chunk, ScoredChunk
from evals.run_retrieval_eval import _evaluate_strategy, _first_match_rank


def test_first_match_rank_returns_one_indexed_position():
    results = [
        ScoredChunk(Chunk("vip-handling#1", "t", "x"), 0.9),
        ScoredChunk(Chunk("refunds#5", "t", "x"), 0.7),
    ]
    assert _first_match_rank(results, "refunds") == 2


def test_first_match_rank_returns_none_when_missing():
    results = [
        ScoredChunk(Chunk("vip-handling#1", "t", "x"), 0.5),
    ]
    assert _first_match_rank(results, "refunds") is None


def test_evaluate_strategy_scores_recall_and_mrr():
    """Use a fake search_fn that always returns refunds#5 in position 1.

    Against our 12-query golden, only the 4 'refunds' queries should hit.
    """
    canned = [ScoredChunk(Chunk("refunds#5", "Late delivery", "snippet"), 1.0)]

    def fake_search(query: str, top_k: int) -> list[ScoredChunk]:
        return canned

    result = _evaluate_strategy("fake", fake_search)
    assert result.recall_at_3 == round(4 / 12, 3)
    # MRR = (4 hits × 1/1) / 12
    assert result.mrr == round(4 / 12, 3)
    assert len(result.per_query) == 12


def test_evaluate_strategy_handles_no_results():
    def empty(query: str, top_k: int) -> list[ScoredChunk]:
        return []

    result = _evaluate_strategy("empty", empty)
    assert result.recall_at_3 == 0.0
    assert result.mrr == 0.0
