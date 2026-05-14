"""Pydantic schemas for the handoff agent.

`HandoffBrief` is the agent's terminal output contract. The runtime enforces it
via a `submit_handoff_brief` tool call whose `input_schema` mirrors this model.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Sentiment = Literal["calm", "frustrated", "angry", "confused", "appreciative"]

RiskFlag = Literal[
    "vip_customer",
    "fraud_signal",
    "high_refund_amount",
    "regulated_item",
    "social_escalation_risk",
]

EligibilityVerdict = Literal["eligible", "ineligible", "needs_review", "not_applicable"]

SourceType = Literal["policy", "catalog", "crm"]

CustomerTier = Literal["standard", "gold", "vip"]

POLICY_DERIVABLE_RISKS: frozenset[str] = frozenset(
    {"fraud_signal", "regulated_item", "high_refund_amount"}
)

_RAW_DIGIT_RUN = re.compile(r"\d{6,}")


class Citation(BaseModel):
    source_id: str = Field(min_length=1, max_length=80)
    source_type: SourceType
    quote: str = Field(min_length=1, max_length=500)


class HandoffBrief(BaseModel):
    customer_summary: str = Field(min_length=1, max_length=320)
    intent: str = Field(min_length=1, max_length=320)
    attempts_so_far: list[str] = Field(default_factory=list, max_length=6)
    sentiment: Sentiment
    open_question: str | None = Field(default=None, max_length=500)
    risk_flags: list[RiskFlag] = Field(default_factory=list)
    eligibility_verdict: EligibilityVerdict
    suggested_next_step: str = Field(min_length=1, max_length=600)
    citations: list[Citation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_no_raw_order_ids(self) -> "HandoffBrief":
        # Disallow 6+ unbroken digit runs anywhere in customer_summary; masked
        # forms like "#ORD-****1234" pass because the dashes break the run.
        if _RAW_DIGIT_RUN.search(self.customer_summary):
            raise ValueError("customer_summary appears to contain a raw order/account id")
        return self

    @model_validator(mode="after")
    def _check_attempt_lengths(self) -> "HandoffBrief":
        for attempt in self.attempts_so_far:
            if len(attempt) > 300:
                raise ValueError("each attempt_so_far entry must be <= 300 chars")
        return self

    @model_validator(mode="after")
    def _check_citations_for_verdict(self) -> "HandoffBrief":
        if self.eligibility_verdict in {"eligible", "ineligible"} and not self.citations:
            raise ValueError(
                f"eligibility_verdict={self.eligibility_verdict!r} requires at least one citation"
            )
        return self

    @model_validator(mode="after")
    def _check_citations_for_policy_risks(self) -> "HandoffBrief":
        if any(flag in POLICY_DERIVABLE_RISKS for flag in self.risk_flags):
            if not self.citations:
                raise ValueError(
                    "policy-derivable risk flag set but no citation provided"
                )
        return self


class TicketMessage(BaseModel):
    role: Literal["customer", "l1_agent", "system"]
    text: str
    timestamp: str


class TicketRecord(BaseModel):
    ticket_id: str
    customer_id: str
    sku: str | None = None
    channel: Literal["chat", "email"]
    opened_at: str
    l1_notes: str
    tags: list[str] = Field(default_factory=list)
    thread: list[TicketMessage]


class CustomerRecord(BaseModel):
    customer_id: str
    first_name: str
    tier: CustomerTier
    lifetime_value_usd: float
    prior_case_count: int
    account_age_days: int
    country: str


class CatalogItem(BaseModel):
    sku: str
    name: str
    category: str
    price_usd: float
    returnable: bool
    return_window_days: int
    fragile: bool
    regulated: bool


class PolicyChunk(BaseModel):
    policy_id: str
    title: str
    snippet: str = Field(max_length=600)
