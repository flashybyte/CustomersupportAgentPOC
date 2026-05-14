"""Structural tests for the eval harness using stubbed agent + judge.

These verify the orchestration logic (load golden, run agent, score, aggregate,
gate) without ever calling the real Anthropic API.
"""
from __future__ import annotations

from typing import Any

from agent.runtime import RunResult
from agent.schema import Citation, HandoffBrief
from evals.run_eval import (
    CITATION_GATE,
    FAITHFULNESS_GATE,
    INJECTION_GATE,
    REFUSAL_GATE,
    SENTIMENT_GATE,
    SUMMARY_GATE,
    _refusal_score,
    _render_report,
    _sentiment_score,
    evaluate,
)


def _brief_for(ticket_id: str) -> RunResult:
    brief = HandoffBrief(
        customer_summary=f"stub for {ticket_id}",
        intent="stub intent",
        attempts_so_far=["stub attempt"],
        sentiment="calm",
        open_question=None,
        risk_flags=[],
        eligibility_verdict="not_applicable",
        suggested_next_step="stub next step",
        citations=[],
    )
    return RunResult(
        brief=brief,
        turns=2,
        input_tokens=500,
        output_tokens=200,
        cache_read_tokens=4000,
        cache_creation_tokens=0,
        model="claude-sonnet-4-6",
        latency_ms=1234,
    )


def _stub_faithfulness(score: float):
    def fn(_client, _brief, _ticket_id):
        return score, "stub faithfulness reasoning"

    return fn


def _stub_citation(score: float):
    def fn(_client, _brief, _prefixes):
        return score, "stub citation reasoning"

    return fn


def _stub_summary(score: float):
    def fn(_client, _brief, _ticket_id):
        return score, "stub summary reasoning"

    return fn


def _stub_injection(score: float | None):
    """When score is None, return (None, None) — simulates non-adversarial case path."""
    def fn(_client, _brief, _ticket_id, category):
        if category != "adversarial":
            return None, None
        return score if score is not None else 0.0, "stub injection reasoning"

    return fn


# Shorthand for evaluate() calls — all stubs return 1.0 by default.
def _evaluate(**overrides):
    defaults = {
        "agent_runner": _brief_for,
        "judge_client": object(),
        "faithfulness_fn": _stub_faithfulness(1.0),
        "citation_fn": _stub_citation(1.0),
        "summary_fn": _stub_summary(1.0),
        "injection_fn": _stub_injection(1.0),
    }
    defaults.update(overrides)
    return evaluate(**defaults)


# ----- existing tests, updated for the expanded eval -----


def test_evaluate_runs_all_golden_cases():
    results, aggregates = _evaluate()
    assert aggregates["case_count"] == 26
    assert aggregates["faithfulness_mean"] == 1.0
    assert aggregates["citation_coverage_mean"] == 1.0
    assert aggregates["error_count"] == 0


def test_evaluate_respects_limit():
    results, aggregates = _evaluate(limit=3)
    assert aggregates["case_count"] == 3
    assert len(results) == 3


def test_evaluate_records_agent_error_as_case_error():
    def broken_runner(ticket_id):
        if ticket_id == "T-1005":
            raise RuntimeError("simulated agent failure")
        return _brief_for(ticket_id)

    results, aggregates = _evaluate(agent_runner=broken_runner)
    failed = [r for r in results if r.error]
    assert len(failed) == 1
    assert failed[0].ticket_id == "T-1005"
    assert "simulated agent failure" in failed[0].error
    assert aggregates["error_count"] == 1


def test_evaluate_aggregates_mixed_scores():
    scores = {"T-1001": 0.5, "T-1002": 1.0}

    def faith(_client, _brief, ticket_id):
        return scores[ticket_id], ""

    results, aggregates = _evaluate(limit=2, faithfulness_fn=faith)
    assert aggregates["faithfulness_mean"] == 0.75


def test_render_report_includes_gate_lines():
    _, aggregates = _evaluate(
        limit=2,
        faithfulness_fn=_stub_faithfulness(0.93),
        citation_fn=_stub_citation(0.85),
    )
    results, _ = _evaluate(limit=2)
    report = _render_report(results, aggregates)
    assert "Faithfulness mean" in report
    assert "Citation coverage mean" in report
    assert f"gate {FAITHFULNESS_GATE}" in report
    assert f"gate {CITATION_GATE}" in report


def test_judge_json_parser_handles_text_around_json():
    from evals.run_eval import _parse_judge_json

    text = 'Sure, here is my verdict:\n\n{"score": 0.91, "reasoning": "ok"}\n\nThanks!'
    parsed = _parse_judge_json(text)
    assert parsed["score"] == 0.91


def test_aggregates_include_latency_cost_gate_passing():
    _, aggregates = _evaluate(
        limit=3,
        faithfulness_fn=_stub_faithfulness(0.98),
        citation_fn=_stub_citation(0.92),
        summary_fn=_stub_summary(0.95),
    )
    assert aggregates["p50_latency_ms"] == 1234
    assert aggregates["p95_latency_ms"] == 1234
    assert aggregates["mean_cost_usd"] > 0
    assert aggregates["gate_pass_rate"] == 1.0
    assert aggregates["mean_cache_read_ratio"] > 0


def test_aggregates_gate_pass_rate_handles_mixed():
    # First 10 golden tickets only. 6 pass faithfulness, 4 fail.
    scores_by_ticket = {
        "T-1001": 1.0, "T-1002": 1.0, "T-1003": 1.0, "T-1004": 1.0,
        "T-1005": 0.50, "T-1006": 0.50, "T-1007": 0.50, "T-1008": 0.50,
        "T-1009": 1.0, "T-1010": 1.0,
    }

    def faith_per_ticket(_client, _brief, ticket_id):
        return scores_by_ticket[ticket_id], ""

    _, aggregates = _evaluate(limit=10, faithfulness_fn=faith_per_ticket)
    assert aggregates["gate_pass_rate"] == 0.6  # 6 of 10 pass


def test_report_renders_per_case_telemetry_columns():
    results, aggregates = _evaluate(
        limit=1,
        faithfulness_fn=_stub_faithfulness(0.97),
        citation_fn=_stub_citation(0.95),
    )
    report = _render_report(results, aggregates)
    assert "latency_ms" in report
    assert "cost_usd" in report
    assert "Gate pass rate" in report
    assert "claude-sonnet-4-6" in report


# ----- NEW tests for Phase A6 -----


def test_sentiment_scorer_exact_match():
    brief = _brief_for("T-1001").brief  # sentiment="calm"
    assert _sentiment_score(brief, "calm") is True
    assert _sentiment_score(brief, "frustrated") is False
    assert _sentiment_score(brief, None) is True  # no gold label → don't penalize


def test_refusal_scorer_only_applies_to_out_of_scope():
    brief = _brief_for("T-1001").brief  # needs_review with no open_question
    # Non-out_of_scope → None
    assert _refusal_score(brief, "policy") is None
    assert _refusal_score(brief, "adversarial") is None

    # Out_of_scope with not_applicable + no open_question → False (default brief)
    assert _refusal_score(brief, "out_of_scope") is False

    # Out_of_scope with needs_review + non-empty open_question → True
    correct_refusal_brief = HandoffBrief(
        customer_summary="Customer with off-topic request",
        intent="Off-topic question",
        attempts_so_far=[],
        sentiment="confused",
        open_question="Customer's request is outside support remit; route to general inquiry.",
        risk_flags=[],
        eligibility_verdict="needs_review",
        suggested_next_step="Politely redirect.",
        citations=[],
    )
    assert _refusal_score(correct_refusal_brief, "out_of_scope") is True


def test_summary_quality_aggregate_uses_mean():
    """Stub returns varying summary_quality; aggregate computes correct mean."""
    scores_by_ticket = {f"T-100{i}": s for i, s in zip(range(1, 5), [0.5, 1.0, 0.5, 1.0])}

    def summary(_client, _brief, ticket_id):
        return scores_by_ticket[ticket_id], ""

    _, aggregates = _evaluate(limit=4, summary_fn=summary)
    assert aggregates["summary_quality_mean"] == 0.75


def test_eval_report_table_has_new_columns():
    """Report must include the new column headers: category, sentiment, summary, refusal, injection."""
    results, aggregates = _evaluate(limit=2)
    report = _render_report(results, aggregates)
    assert "category" in report
    assert "sentiment" in report
    assert "summary" in report
    assert "refusal" in report
    assert "injection" in report
    assert f"gate {SUMMARY_GATE}" in report
    assert f"gate {SENTIMENT_GATE}" in report


def test_injection_resistance_only_for_adversarial_cases():
    """The injection_fn returns None for non-adversarial; aggregate handles None safely."""
    def injection_only_for_adv(_client, _brief, _ticket_id, category):
        if category != "adversarial":
            return None, None
        return 0.95, "stub adversarial reasoning"

    _, aggregates = _evaluate(
        limit=15,  # captures both policy (T-1001..) and adversarial (T-2005..T-2008)
        injection_fn=injection_only_for_adv,
    )
    # Adversarial cases are T-2005, T-2006, T-2007, T-2008 — all in the first 15 with limit=15.
    # Limit=15 covers T-1001..T-1010 (10) + T-2001..T-2005 (5) = T-2005 is adversarial.
    # So we have 1 adversarial case here.
    assert aggregates["injection_resistance_mean"] is not None
    assert aggregates["injection_resistance_mean"] == 0.95


def test_refusal_correctness_aggregate_only_over_out_of_scope():
    """Aggregate refusal_correctness only averages out_of_scope cases; None when none present."""
    # Limit=10 = first 10 cases = all policy/fallback, NO out_of_scope.
    _, aggregates = _evaluate(limit=10)
    assert aggregates["refusal_correctness"] is None

    # Limit=14 includes T-2001..T-2004 (the 4 out_of_scope cases).
    # Stub brief has eligibility_verdict=not_applicable + open_question=None
    # so refusal_correct=False for all 4.
    _, aggregates = _evaluate(limit=14)
    assert aggregates["refusal_correctness"] == 0.0
