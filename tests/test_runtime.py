"""Runtime loop tests using a scripted fake client (no network).

Each test seeds the fake client with a sequence of API responses. The runtime's
job is to: dispatch tool calls, feed back tool_results, and terminate on
`submit_handoff_brief`. These tests prove the loop wiring without spending tokens.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any

import pytest

from agent.runtime import UnseenCitationError, run


@dataclass
class _Usage:
    input_tokens: int = 100
    output_tokens: int = 50
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


@dataclass
class _ToolUseBlock:
    id: str
    name: str
    input: dict[str, Any]
    type: str = "tool_use"


@dataclass
class _Response:
    content: list[_ToolUseBlock]
    usage: _Usage
    stop_reason: str = "tool_use"


class _FakeMessages:
    def __init__(self, scripted: list[_Response]):
        self._scripted = list(scripted)
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs):
        # Deep-copy because the runtime mutates the `messages` list across turns
        # and we want to inspect each turn's snapshot independently.
        self.calls.append(copy.deepcopy(kwargs))
        if not self._scripted:
            raise AssertionError("fake client exhausted")
        return self._scripted.pop(0)


class _FakeClient:
    def __init__(self, scripted: list[_Response]):
        self.messages = _FakeMessages(scripted)


def _good_brief_args() -> dict[str, Any]:
    return {
        "customer_summary": "Owen on order #ORD-****7781, gold tier",
        "intent": "Refund for late delivery",
        "attempts_so_far": ["L1 verified tracking shows 6 business days late"],
        "sentiment": "frustrated",
        "open_question": None,
        "risk_flags": [],
        "eligibility_verdict": "eligible",
        "suggested_next_step": "Issue 15% courtesy credit per late-delivery rule.",
        "citations": [
            {
                "source_id": "refunds#5",
                "source_type": "policy",
                "quote": "courtesy credit of 15% of the order value",
            }
        ],
    }


def test_runtime_terminates_on_submit_brief():
    scripted = [
        _Response(
            content=[_ToolUseBlock(id="t1", name="get_ticket", input={"ticket_id": "T-1001"})],
            usage=_Usage(),
        ),
        _Response(
            content=[_ToolUseBlock(id="t2", name="lookup_customer", input={"customer_id": "C-502"})],
            usage=_Usage(),
        ),
        _Response(
            content=[
                _ToolUseBlock(id="t3", name="search_policies", input={"query": "late delivery refund"})
            ],
            usage=_Usage(),
        ),
        _Response(
            content=[
                _ToolUseBlock(id="t4", name="submit_handoff_brief", input=_good_brief_args())
            ],
            usage=_Usage(),
            stop_reason="tool_use",
        ),
    ]
    client = _FakeClient(scripted)
    result = run("T-1001", client=client)

    assert result.brief.eligibility_verdict == "eligible"
    assert result.brief.citations[0].source_id == "refunds#5"
    assert result.turns == 4

    tool_result_msg = client.messages.calls[1]["messages"][-1]
    tool_result_content = tool_result_msg["content"][0]["content"]
    payload = json.loads(tool_result_content)
    assert payload["ticket_id"] == "T-1001"


def test_runtime_tracks_seen_sources_from_real_tools():
    # The runtime executes get_ticket / lookup_customer for real, so seen[]
    # should include T-1001's customer_id and sku. The terminal brief cites
    # both. No policy citation needed because verdict is not_applicable.
    brief = {
        "customer_summary": "Owen on order #ORD-****7781, gold tier",
        "intent": "Refund for late delivery",
        "attempts_so_far": ["L1 verified tracking"],
        "sentiment": "frustrated",
        "open_question": "Pending L2 approval amount",
        "risk_flags": [],
        "eligibility_verdict": "not_applicable",
        "suggested_next_step": "Discuss with customer.",
        "citations": [
            {"source_id": "C-502", "source_type": "crm", "quote": "tier: gold"},
            {"source_id": "SKU-9001", "source_type": "catalog", "quote": "AuraSound Wireless Headphones"},
        ],
    }
    scripted = [
        _Response(
            content=[_ToolUseBlock(id="t1", name="get_ticket", input={"ticket_id": "T-1001"})],
            usage=_Usage(),
        ),
        _Response(
            content=[
                _ToolUseBlock(id="t2", name="lookup_customer", input={"customer_id": "C-502"})
            ],
            usage=_Usage(),
        ),
        _Response(
            content=[_ToolUseBlock(id="t3", name="submit_handoff_brief", input=brief)],
            usage=_Usage(),
        ),
    ]
    client = _FakeClient(scripted)
    result = run("T-1001", client=client)
    assert {c.source_id for c in result.brief.citations} == {"C-502", "SKU-9001"}


def test_runtime_propagates_tool_error_as_tool_result():
    scripted = [
        _Response(
            content=[_ToolUseBlock(id="t1", name="get_ticket", input={"ticket_id": "T-DOES-NOT-EXIST"})],
            usage=_Usage(),
        ),
        _Response(
            content=[
                _ToolUseBlock(
                    id="t2",
                    name="submit_handoff_brief",
                    input={
                        "customer_summary": "Unknown ticket",
                        "intent": "Cannot determine",
                        "attempts_so_far": [],
                        "sentiment": "calm",
                        "open_question": "Ticket id not found in system",
                        "risk_flags": [],
                        "eligibility_verdict": "needs_review",
                        "suggested_next_step": "Verify the ticket id exists.",
                        "citations": [],
                    },
                )
            ],
            usage=_Usage(),
        ),
    ]
    client = _FakeClient(scripted)
    result = run("T-DOES-NOT-EXIST", client=client)

    tool_result_msg = client.messages.calls[1]["messages"][-1]
    tool_result_content = tool_result_msg["content"][0]["content"]
    payload = json.loads(tool_result_content)
    assert "not found" in payload["error"]
    assert result.brief.eligibility_verdict == "needs_review"


def test_runtime_raises_when_loop_doesnt_terminate(monkeypatch):
    import agent.runtime as rt

    monkeypatch.setattr(rt, "MAX_TURNS", 2)
    scripted = [
        _Response(
            content=[_ToolUseBlock(id=f"t{i}", name="get_ticket", input={"ticket_id": "T-1001"})],
            usage=_Usage(),
        )
        for i in range(5)
    ]
    client = _FakeClient(scripted)
    with pytest.raises(RuntimeError, match="MAX_TURNS"):
        run("T-1001", client=client)


def test_runtime_passes_cache_control_on_system_block():
    brief = {
        "customer_summary": "Maya asking about delivery ETA",
        "intent": "Order status inquiry",
        "attempts_so_far": ["L1 confirmed tracking on-time"],
        "sentiment": "calm",
        "open_question": None,
        "risk_flags": [],
        "eligibility_verdict": "not_applicable",
        "suggested_next_step": "Confirm ETA and close ticket.",
        "citations": [],
    }
    scripted = [
        _Response(
            content=[
                _ToolUseBlock(id="t1", name="submit_handoff_brief", input=brief)
            ],
            usage=_Usage(cache_creation_input_tokens=8000),
        )
    ]
    client = _FakeClient(scripted)
    run("T-1001", client=client)
    system_block = client.messages.calls[0]["system"]
    assert system_block[0]["cache_control"] == {"type": "ephemeral"}
    assert "POLICY CORPUS" in system_block[0]["text"]


def test_runtime_rejects_hallucinated_citation():
    # Brief cites a policy_id but the agent never called search_policies.
    bad_brief = {
        "customer_summary": "Owen on order #ORD-****7781, gold tier",
        "intent": "Refund for late delivery",
        "attempts_so_far": ["L1 verified tracking"],
        "sentiment": "frustrated",
        "open_question": None,
        "risk_flags": [],
        "eligibility_verdict": "eligible",
        "suggested_next_step": "Issue courtesy credit.",
        "citations": [
            {
                "source_id": "refunds#5",
                "source_type": "policy",
                "quote": "courtesy credit of 15%",
            }
        ],
    }
    scripted = [
        _Response(
            content=[_ToolUseBlock(id="t1", name="get_ticket", input={"ticket_id": "T-1001"})],
            usage=_Usage(),
        ),
        _Response(
            content=[_ToolUseBlock(id="t2", name="submit_handoff_brief", input=bad_brief)],
            usage=_Usage(),
        ),
    ]
    client = _FakeClient(scripted)
    with pytest.raises(UnseenCitationError, match="policy:refunds#5"):
        run("T-1001", client=client)


def test_runtime_accepts_citation_after_real_lookup():
    # search_policies result populates seen[policy]; later citation is valid.
    good_brief = {
        "customer_summary": "Owen on order #ORD-****7781, gold tier",
        "intent": "Refund for late delivery",
        "attempts_so_far": ["L1 verified tracking"],
        "sentiment": "frustrated",
        "open_question": None,
        "risk_flags": [],
        "eligibility_verdict": "eligible",
        "suggested_next_step": "Issue courtesy credit.",
        "citations": [
            {
                "source_id": "refunds#5",
                "source_type": "policy",
                "quote": "courtesy credit of 15%",
            }
        ],
    }
    scripted = [
        _Response(
            content=[
                _ToolUseBlock(
                    id="t1", name="search_policies", input={"query": "late delivery refund"}
                )
            ],
            usage=_Usage(),
        ),
        _Response(
            content=[_ToolUseBlock(id="t2", name="submit_handoff_brief", input=good_brief)],
            usage=_Usage(),
        ),
    ]
    client = _FakeClient(scripted)
    result = run("T-1001", client=client)
    assert result.brief.citations[0].source_id == "refunds#5"
