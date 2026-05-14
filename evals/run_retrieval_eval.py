"""Retrieval eval: compare keyword_h2 / keyword_fixed / dense_voyage.

Metrics:
- recall@3       — is the expected policy prefix in the top-3 results?
- MRR            — mean reciprocal rank of the first matching result
- mean_latency   — wall-clock per query
- mean_cost_usd  — embedding cost per query (zero for keyword strategies)

Usage:
    python evals/run_retrieval_eval.py                  # all 3 strategies
    python evals/run_retrieval_eval.py --skip-voyage    # offline: keyword-only
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from agent.pricing import VOYAGE_3_LITE_PER_1M
from agent.retrieval.base import ScoredChunk

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLDEN = PROJECT_ROOT / "evals" / "retrieval_golden.jsonl"
RUNS_DIR = PROJECT_ROOT / "evals" / "runs"


@dataclass
class StrategyResult:
    name: str
    recall_at_3: float = 0.0
    mrr: float = 0.0
    mean_latency_ms: float = 0.0
    mean_cost_usd: float = 0.0
    per_query: list[dict] = field(default_factory=list)


def _load_golden() -> list[dict]:
    return [json.loads(l) for l in GOLDEN.read_text().splitlines() if l.strip()]


def _first_match_rank(
    results: list[ScoredChunk], expected_prefix: str
) -> int | None:
    for i, sc in enumerate(results):
        if sc.chunk.chunk_id.startswith(expected_prefix):
            return i + 1
    return None


def _evaluate_strategy(
    name: str,
    search_fn: Callable[[str, int], list[ScoredChunk]],
    cost_per_query_usd: Callable[[str], float] = lambda q: 0.0,
) -> StrategyResult:
    golden = _load_golden()
    n = len(golden)
    hits_at_3 = 0
    reciprocal_ranks = []
    latencies = []
    costs = []
    per_query = []

    for row in golden:
        query, expected = row["query"], row["expected_prefix"]
        t0 = time.perf_counter()
        results = search_fn(query, 3)
        latency_ms = (time.perf_counter() - t0) * 1000
        rank = _first_match_rank(results, expected)
        hits_at_3 += 1 if rank is not None else 0
        reciprocal_ranks.append(1.0 / rank if rank is not None else 0.0)
        latencies.append(latency_ms)
        cost = cost_per_query_usd(query)
        costs.append(cost)
        per_query.append(
            {
                "query": query,
                "expected": expected,
                "top3": [sc.chunk.chunk_id for sc in results],
                "rank_of_first_match": rank,
                "latency_ms": round(latency_ms, 1),
                "cost_usd": round(cost, 6),
            }
        )

    return StrategyResult(
        name=name,
        recall_at_3=round(hits_at_3 / n, 3),
        mrr=round(sum(reciprocal_ranks) / n, 3),
        mean_latency_ms=round(sum(latencies) / n, 1),
        mean_cost_usd=round(sum(costs) / n, 6),
        per_query=per_query,
    )


def _voyage_cost_estimator(client_factory=None):
    """Estimate USD per query as tokens × $0.02/1M.

    voyage-3-lite charges per input token. Approximation: chars/4 ≈ tokens.
    """
    def cost(query: str) -> float:
        approx_tokens = max(1, len(query) // 4)
        return approx_tokens * VOYAGE_3_LITE_PER_1M / 1_000_000

    return cost


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-voyage", action="store_true")
    args = parser.parse_args(argv)

    from agent.retrieval.keyword_h2 import search as h2_search
    from agent.retrieval.keyword_fixed import search as fixed_search

    strategies: list[StrategyResult] = []
    strategies.append(_evaluate_strategy("keyword_h2", h2_search))
    strategies.append(_evaluate_strategy("keyword_fixed", fixed_search))

    if not args.skip_voyage:
        try:
            from agent.retrieval.dense_voyage import search as voyage_search
            strategies.append(
                _evaluate_strategy(
                    "dense_voyage", voyage_search,
                    cost_per_query_usd=_voyage_cost_estimator(),
                )
            )
        except Exception as exc:
            print(f"# skipping dense_voyage: {exc}\n")

    print("## Retrieval strategy comparison\n")
    print("| strategy | recall@3 | MRR | mean_latency_ms | mean_cost_usd |")
    print("|---|---|---|---|---|")
    for s in strategies:
        print(
            f"| {s.name} | {s.recall_at_3:.2f} | {s.mrr:.3f} | "
            f"{s.mean_latency_ms:.1f} | ${s.mean_cost_usd:.6f} |"
        )

    RUNS_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    path = RUNS_DIR / f"{stamp}-retrieval.json"
    path.write_text(json.dumps([asdict(s) for s in strategies], indent=2))
    print(f"\nRun persisted to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
