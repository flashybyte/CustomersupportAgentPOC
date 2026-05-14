"""Agent SDK runtime: tool-use loop that produces a validated HandoffBrief."""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from anthropic import Anthropic
from anthropic.types import Message
from dotenv import load_dotenv

from agent.paths import POLICIES_DIR

load_dotenv()
try:
    import local_settings  # noqa: F401  -- gitignored file that sets os.environ
except ImportError:
    pass
from agent.pricing import cost_usd
from agent.schema import HandoffBrief
from agent.tools import get_ticket, lookup_customer, search_catalog, search_policies

DEFAULT_MODEL = "claude-sonnet-4-6"
MAX_TURNS = 12
MAX_TOKENS = 2048

_THIS_DIR = Path(__file__).parent
DEFAULT_SYSTEM_PROMPT_PATH = _THIS_DIR / "prompts" / "system.md"


@dataclass(frozen=True)
class RunResult:
    brief: HandoffBrief
    turns: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_creation_tokens: int
    model: str
    latency_ms: int

    @property
    def cost_usd(self) -> float:
        return cost_usd(
            self.model,
            self.input_tokens,
            self.output_tokens,
            self.cache_read_tokens,
            self.cache_creation_tokens,
        )

    @property
    def cache_read_ratio(self) -> float:
        total_input = self.input_tokens + self.cache_read_tokens + self.cache_creation_tokens
        return round(self.cache_read_tokens / max(1, total_input), 3)


def _build_system_block(
    prompt_path: Path = DEFAULT_SYSTEM_PROMPT_PATH,
    disable_cache: bool = False,
) -> list[dict[str, Any]]:
    prompt = prompt_path.read_text()
    policy_dump_parts = ["\n\n=== POLICY CORPUS (verbatim) ==="]
    for md in sorted(POLICIES_DIR.glob("*.md")):
        policy_dump_parts.append(f"\n\n--- file: {md.stem} ---\n{md.read_text()}")
    block: dict[str, Any] = {
        "type": "text",
        "text": prompt + "".join(policy_dump_parts),
    }
    if not disable_cache:
        block["cache_control"] = {"type": "ephemeral"}
    return [block]


TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_ticket",
        "description": "MUST be called first. Returns the L1 ticket: thread, l1_notes, channel, customer_id, sku (may be null), tags. Use the customer_id and sku from the result to drive subsequent lookups.",
        "input_schema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "string"}},
            "required": ["ticket_id"],
        },
    },
    {
        "name": "lookup_customer",
        "description": "Fetch the CRM record for a customer_id. Returns tier (standard|gold|vip), lifetime_value_usd, prior_case_count, account_age_days, country, first_name. Always call unless the case is a trivial status inquiry.",
        "input_schema": {
            "type": "object",
            "properties": {"customer_id": {"type": "string"}},
            "required": ["customer_id"],
        },
    },
    {
        "name": "search_catalog",
        "description": "Fetch product attributes for a SKU. Returns name, category, price_usd, returnable, return_window_days, fragile, regulated. Returns {'error': ...} if the SKU is unknown (treat as needs_review in that case).",
        "input_schema": {
            "type": "object",
            "properties": {"sku": {"type": "string"}},
            "required": ["sku"],
        },
    },
    {
        "name": "search_policies",
        "description": "Keyword search over policy markdown. Returns up to top_k PolicyChunk objects (policy_id, title, snippet). Call this whenever you are about to state an eligibility verdict OR set a fraud/regulated/high-value risk flag. Use 2-4 word queries; you may call more than once with different queries.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 3, "minimum": 1, "maximum": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "submit_handoff_brief",
        "description": "TERMINAL tool. Submit the final structured handoff brief. Every citation.source_id MUST have been returned by an earlier tool call in this conversation. After this call you are done.",
        "input_schema": HandoffBrief.model_json_schema(),
    },
]


class UnseenCitationError(RuntimeError):
    """Raised when the brief cites a source_id the agent never actually looked up."""


def _execute_tool(
    name: str, args: dict[str, Any], seen: dict[str, set[str]]
) -> str:
    try:
        if name == "get_ticket":
            ticket = get_ticket(args["ticket_id"])
            seen["crm"].add(ticket.customer_id)
            if ticket.sku:
                seen["catalog"].add(ticket.sku)
            return ticket.model_dump_json()
        if name == "lookup_customer":
            customer = lookup_customer(args["customer_id"])
            seen["crm"].add(customer.customer_id)
            return customer.model_dump_json()
        if name == "search_catalog":
            item = search_catalog(args["sku"])
            seen["catalog"].add(item.sku)
            return item.model_dump_json()
        if name == "search_policies":
            chunks = search_policies(args["query"], int(args.get("top_k", 3)))
            for c in chunks:
                seen["policy"].add(c.policy_id)
            return json.dumps([c.model_dump() for c in chunks])
        return json.dumps({"error": f"unknown tool {name!r}"})
    except LookupError as exc:
        return json.dumps({"error": str(exc)})


def _verify_citations(brief: HandoffBrief, seen: dict[str, set[str]]) -> None:
    unseen = [
        (c.source_type, c.source_id)
        for c in brief.citations
        if c.source_id not in seen.get(c.source_type, set())
    ]
    if unseen:
        raise UnseenCitationError(
            "brief cites source_ids never returned by any tool call: "
            + ", ".join(f"{t}:{i}" for t, i in unseen)
        )


def run(
    ticket_id: str,
    client: Anthropic | None = None,
    model: str = DEFAULT_MODEL,
    prompt_path: Path = DEFAULT_SYSTEM_PROMPT_PATH,
    disable_cache: bool = False,
) -> RunResult:
    if client is None:
        client = Anthropic()
    system_block = _build_system_block(prompt_path=prompt_path, disable_cache=disable_cache)
    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": f"Generate the handoff brief for ticket {ticket_id}.",
        }
    ]
    seen: dict[str, set[str]] = defaultdict(set)

    totals = {"input": 0, "output": 0, "cache_read": 0, "cache_create": 0}
    start = time.perf_counter()

    for turn in range(1, MAX_TURNS + 1):
        response: Message = client.messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            system=system_block,
            tools=TOOLS,
            messages=messages,
        )
        u = response.usage
        totals["input"] += u.input_tokens
        totals["output"] += u.output_tokens
        totals["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
        totals["cache_create"] += getattr(u, "cache_creation_input_tokens", 0) or 0

        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if not tool_uses:
            raise RuntimeError(
                f"agent stopped without calling submit_handoff_brief (stop_reason={response.stop_reason})"
            )

        for tu in tool_uses:
            if tu.name == "submit_handoff_brief":
                brief = HandoffBrief.model_validate(tu.input)
                _verify_citations(brief, seen)
                latency_ms = int((time.perf_counter() - start) * 1000)
                return RunResult(
                    brief=brief,
                    turns=turn,
                    input_tokens=totals["input"],
                    output_tokens=totals["output"],
                    cache_read_tokens=totals["cache_read"],
                    cache_creation_tokens=totals["cache_create"],
                    model=model,
                    latency_ms=latency_ms,
                )

        messages.append({"role": "assistant", "content": response.content})
        messages.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": tu.id,
                        "content": _execute_tool(tu.name, tu.input, seen),
                    }
                    for tu in tool_uses
                ],
            }
        )

    raise RuntimeError(f"agent exceeded MAX_TURNS={MAX_TURNS} without terminating")


def require_api_key() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit(
            "ANTHROPIC_API_KEY env var is not set. Export it before running the agent."
        )
