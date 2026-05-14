"""Three-model A/B on the golden set.

Runs the full eval against Haiku 4.5, Sonnet 4.6, and Opus 4.7 in sequence,
captures aggregates, persists a comparison JSON to `evals/runs/`, and prints a
markdown table you can paste straight into the portfolio memo.

Usage:
    python evals/run_model_ab.py            # all 10 cases × 3 models (~$2-3)
    python evals/run_model_ab.py --limit 3  # smoke (~$0.40)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from evals.run_eval import RUNS_DIR, evaluate

MODELS = ["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args(argv)

    all_aggregates: dict[str, dict] = {}
    for model in MODELS:
        print(f"\n=== {model} ===")
        _results, agg = evaluate(limit=args.limit, model=model)
        all_aggregates[model] = agg
        print(
            f"  faithfulness={agg['faithfulness_mean']:.3f}  "
            f"citation={agg['citation_coverage_mean']:.3f}  "
            f"gate_pass={agg['gate_pass_rate']:.0%}  "
            f"p50={agg['p50_latency_ms']}ms  "
            f"p95={agg['p95_latency_ms']}ms  "
            f"$/case={agg['mean_cost_usd']:.4f}  "
            f"total=${agg['total_cost_usd']:.2f}"
        )

    print("\n## Model comparison\n")
    print("| model | faithfulness | citation | gate_pass | p50_ms | p95_ms | $/case | total $ |")
    print("|---|---|---|---|---|---|---|---|")
    for model, agg in all_aggregates.items():
        print(
            f"| {model} | {agg['faithfulness_mean']:.3f} | {agg['citation_coverage_mean']:.3f} | "
            f"{agg['gate_pass_rate']:.0%} | {agg['p50_latency_ms']} | {agg['p95_latency_ms']} | "
            f"${agg['mean_cost_usd']:.4f} | ${agg['total_cost_usd']:.2f} |"
        )

    RUNS_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S")
    path = RUNS_DIR / f"{stamp}-model-ab.json"
    path.write_text(json.dumps(all_aggregates, indent=2, default=str))
    print(f"\nA/B persisted to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
