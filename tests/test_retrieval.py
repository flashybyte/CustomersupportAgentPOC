"""Tests for the retrieval package: chunking + keyword strategies + dense_voyage scaffolding."""
from __future__ import annotations

import pytest

from agent.retrieval import chunk_fixed, chunk_h2
from agent.retrieval.chunking import load_all_chunks_fixed, load_all_chunks_h2
from agent.retrieval.keyword_fixed import search as fixed_search
from agent.retrieval.keyword_h2 import search as h2_search


# ----- chunking -----

def test_chunk_h2_preserves_section_titles():
    text = "# My Policy\nIntro.\n\n## First Section\nFirst body.\n\n## Second Section\nSecond body."
    chunks = chunk_h2(text, "policy")
    assert [c.chunk_id for c in chunks] == ["policy#0", "policy#1", "policy#2"]
    assert chunks[0].title == "My Policy"
    assert chunks[1].title == "First Section"
    assert chunks[2].title == "Second Section"


def test_chunk_h2_empty_returns_empty():
    assert chunk_h2("", "x") == []
    assert chunk_h2("   \n\n", "x") == []


def test_chunk_fixed_window_with_overlap():
    text = "a" * 1200
    chunks = chunk_fixed(text, "doc", size=500, overlap=50)
    # step = 450 → positions 0, 450, 900
    assert len(chunks) == 3
    assert chunks[0].content == "a" * 500
    assert chunks[2].chunk_id == "doc#2"


def test_chunk_fixed_smaller_than_window():
    text = "# T\nshort body"
    chunks = chunk_fixed(text, "doc", size=500)
    assert len(chunks) == 1
    assert chunks[0].title == "T"


def test_load_all_chunks_h2_covers_all_policies():
    chunks = load_all_chunks_h2()
    stems = {c.chunk_id.split("#")[0] for c in chunks}
    assert stems == {"refunds", "fraud-flags", "vip-handling", "regulated-items"}


def test_load_all_chunks_fixed_more_or_equal_than_h2():
    n_h2 = len(load_all_chunks_h2())
    n_fixed = len(load_all_chunks_fixed(size=200, overlap=20))
    # Smaller windows → more chunks
    assert n_fixed >= n_h2


# ----- keyword strategies -----

def test_keyword_h2_finds_late_delivery():
    results = h2_search("late delivery courtesy credit", top_k=3)
    assert results, "expected at least one result"
    assert results[0].chunk.chunk_id.startswith("refunds"), results[0].chunk.chunk_id


def test_keyword_h2_finds_fraud_signals():
    results = h2_search("new account chargeback fraud", top_k=3)
    assert any(s.chunk.chunk_id.startswith("fraud-flags") for s in results)


def test_keyword_h2_empty_query_returns_empty():
    assert h2_search("", top_k=3) == []


def test_keyword_fixed_returns_results_for_known_query():
    results = fixed_search("lithium hazmat battery", top_k=3)
    assert results
    assert any(s.chunk.chunk_id.startswith("regulated-items") for s in results)


def test_keyword_fixed_and_h2_use_different_chunk_schemes():
    h2 = h2_search("vip courtesy credit", top_k=1)
    fixed = fixed_search("vip courtesy credit", top_k=1)
    assert h2 and fixed
    # Both score correctly but may pick different chunk windows.
    assert h2[0].chunk.chunk_id.startswith("vip-handling")
    assert fixed[0].chunk.chunk_id.startswith("vip-handling")


# ----- dense_voyage structural test -----

def test_dense_voyage_search_with_fake_client(monkeypatch):
    """Exercise the search path with a fake VoyageClient — no network."""
    from agent.retrieval import dense_voyage

    fake_chunks = []

    class _FakeResult:
        def __init__(self, vectors):
            self.embeddings = vectors

    class _FakeClient:
        def embed(self, texts, model, input_type):
            # Map text to deterministic small vectors.
            return _FakeResult([[float(len(t) % 7), float(len(t) % 5), 1.0] for t in texts])

    # Pre-load _indexed cache with fake embeddings to bypass real Voyage call.
    monkeypatch.setattr(
        dense_voyage,
        "_indexed",
        lambda corpus_hash=None: (
            list(__import__("agent.retrieval.chunking", fromlist=["load_all_chunks_h2"]).load_all_chunks_h2()),
            [[1.0, 0.0, 0.0]] * len(
                __import__("agent.retrieval.chunking", fromlist=["load_all_chunks_h2"]).load_all_chunks_h2()
            ),
        ),
    )

    results = dense_voyage.search("anything", top_k=3, client=_FakeClient())
    assert len(results) == 3
    # Scores should be cosine similarities in [-1, 1]
    for r in results:
        assert -1.0 <= r.score <= 1.0


def test_voyage_corpus_hash_changes_when_content_changes():
    from agent.retrieval.base import Chunk
    from agent.retrieval.dense_voyage import _chunk_corpus_hash

    a = [Chunk("x#0", "t", "hello")]
    b = [Chunk("x#0", "t", "world")]
    assert _chunk_corpus_hash(a) != _chunk_corpus_hash(b)
