import pytest

from agent.pricing import CLAUDE_PRICING, cost_usd


def test_pricing_table_has_three_models():
    assert set(CLAUDE_PRICING) == {
        "claude-haiku-4-5",
        "claude-sonnet-4-6",
        "claude-opus-4-7",
    }


def test_cost_usd_sonnet_simple():
    # 1M input @ $3 + 1M output @ $15 = $18
    assert cost_usd(
        "claude-sonnet-4-6",
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        cache_read_tokens=0,
        cache_creation_tokens=0,
    ) == 18.0


def test_cost_usd_cache_read_is_one_tenth_of_input():
    # cache_read at $0.30/1M vs. input at $3.00/1M
    cost_with_cache = cost_usd(
        "claude-sonnet-4-6",
        input_tokens=0,
        output_tokens=0,
        cache_read_tokens=1_000_000,
        cache_creation_tokens=0,
    )
    cost_no_cache = cost_usd(
        "claude-sonnet-4-6",
        input_tokens=1_000_000,
        output_tokens=0,
        cache_read_tokens=0,
        cache_creation_tokens=0,
    )
    assert cost_with_cache == 0.30
    assert cost_no_cache == 3.00
    assert cost_with_cache == cost_no_cache / 10


def test_cost_usd_haiku_cheaper_than_opus():
    args = dict(
        input_tokens=10_000,
        output_tokens=2_000,
        cache_read_tokens=5_000,
        cache_creation_tokens=0,
    )
    assert cost_usd("claude-haiku-4-5", **args) < cost_usd("claude-sonnet-4-6", **args)
    assert cost_usd("claude-sonnet-4-6", **args) < cost_usd("claude-opus-4-7", **args)


def test_cost_usd_unknown_model_raises():
    with pytest.raises(KeyError, match="unknown model"):
        cost_usd("claude-fake-9-9", input_tokens=10, output_tokens=10,
                 cache_read_tokens=0, cache_creation_tokens=0)


def test_cost_usd_small_run_under_a_cent():
    # Representative warm-cache brief: 500 uncached input, 200 output, 4000 cache_read
    c = cost_usd("claude-sonnet-4-6", 500, 200, 4000, 0)
    assert 0.0 < c < 0.01
