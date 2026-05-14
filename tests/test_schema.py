import pytest
from pydantic import ValidationError

from agent.schema import Citation, HandoffBrief


def _base_brief(**overrides):
    data = {
        "customer_summary": "Owen on order #ORD-****7781",
        "intent": "Refund for late delivery",
        "attempts_so_far": ["Verified tracking shows 6 business days late"],
        "sentiment": "frustrated",
        "open_question": None,
        "risk_flags": [],
        "eligibility_verdict": "eligible",
        "suggested_next_step": "Issue 15% courtesy credit per late-delivery policy.",
        "citations": [
            Citation(
                source_id="refunds#5",
                source_type="policy",
                quote="courtesy credit of 15% of the order value",
            )
        ],
    }
    data.update(overrides)
    return data


def test_brief_happy_path():
    brief = HandoffBrief(**_base_brief())
    assert brief.eligibility_verdict == "eligible"
    assert brief.citations[0].source_id == "refunds#5"


def test_brief_rejects_raw_order_id_in_summary():
    with pytest.raises(ValidationError) as exc:
        HandoffBrief(**_base_brief(customer_summary="Owen on order 7781234567"))
    assert "raw order/account id" in str(exc.value)


def test_brief_allows_masked_order_id_in_summary():
    HandoffBrief(**_base_brief(customer_summary="Owen on order #ORD-****1234"))


def test_brief_requires_citation_for_eligible_verdict():
    with pytest.raises(ValidationError):
        HandoffBrief(**_base_brief(citations=[]))


def test_brief_allows_no_citation_when_verdict_not_applicable():
    HandoffBrief(
        **_base_brief(
            eligibility_verdict="not_applicable",
            citations=[],
        )
    )


def test_brief_requires_citation_for_policy_derivable_risk():
    with pytest.raises(ValidationError):
        HandoffBrief(
            **_base_brief(
                eligibility_verdict="not_applicable",
                risk_flags=["fraud_signal"],
                citations=[],
            )
        )


def test_brief_allows_no_citation_for_non_policy_risk():
    HandoffBrief(
        **_base_brief(
            eligibility_verdict="not_applicable",
            risk_flags=["social_escalation_risk"],
            citations=[],
        )
    )


def test_brief_rejects_invalid_sentiment():
    with pytest.raises(ValidationError):
        HandoffBrief(**_base_brief(sentiment="happy"))


def test_brief_rejects_overlong_attempt():
    with pytest.raises(ValidationError):
        HandoffBrief(**_base_brief(attempts_so_far=["x" * 301]))
