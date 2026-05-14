"""Anthropic + Voyage pricing constants and cost-calc helpers.

Pricing as of 2026-05 (verify against current docs before publishing portfolio
memos that quote these numbers). USD per 1M tokens.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPricing:
    input_per_1m: float
    output_per_1m: float
    cache_read_per_1m: float
    cache_write_per_1m: float


CLAUDE_PRICING: dict[str, ModelPricing] = {
    "claude-haiku-4-5": ModelPricing(1.00, 5.00, 0.10, 1.25),
    "claude-sonnet-4-6": ModelPricing(3.00, 15.00, 0.30, 3.75),
    "claude-opus-4-7": ModelPricing(15.00, 75.00, 1.50, 18.75),
}

VOYAGE_3_LITE_PER_1M = 0.02


def cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int,
    cache_creation_tokens: int,
) -> float:
    if model not in CLAUDE_PRICING:
        raise KeyError(f"unknown model {model!r} (known: {sorted(CLAUDE_PRICING)})")
    p = CLAUDE_PRICING[model]
    # input_tokens from the SDK is the *uncached* input; cache_read and
    # cache_creation are billed separately.
    total = (
        input_tokens * p.input_per_1m
        + output_tokens * p.output_per_1m
        + cache_read_tokens * p.cache_read_per_1m
        + cache_creation_tokens * p.cache_write_per_1m
    ) / 1_000_000
    return round(total, 6)
