# ADR 0001 — Tool Contracts and Caching Layout

**Status:** Accepted · **Date:** 2026-05-13 · **Owner:** solutions-architect

## Context
The handoff agent runs as an Anthropic SDK tool-use loop. It needs four read-only tools that front local JSON/markdown fixtures for the POC. Real CRM / Shopify / KB connectors are out of scope. The agent's terminal output is a `submit_handoff_brief` tool call validated against `agent/schema.py::HandoffBrief`.

## Decision

### Tool 1 — `get_ticket`
**Purpose:** Fetch the L1 ticket thread + metadata. **The agent must call this first** for every run.
**Input:**
```json
{ "ticket_id": "T-1001" }
```
**Output:** `TicketRecord` JSON (see `agent/schema.py`).
**Fixture:** `fixtures/tickets/<ticket_id>.json`.

### Tool 2 — `lookup_customer`
**Purpose:** Pull CRM record so the agent can apply VIP rules, see prior cases, sense fraud.
**When to call:** Always — `customer_id` comes from the ticket. Skip only if the agent decides the case is trivial (e.g., simple FAQ).
**Input:**
```json
{ "customer_id": "C-501" }
```
**Output:** `CustomerRecord` — `customer_id, first_name, tier (standard|gold|vip), lifetime_value_usd, prior_case_count, account_age_days, country`.
**Fixture:** `fixtures/customers/<customer_id>.json`.

### Tool 3 — `search_catalog`
**Purpose:** Look up product attributes that drive returnability, fragility, regulation.
**When to call:** If the ticket references a SKU and the case involves returns, damage, fraud, or shipping issues.
**Input:**
```json
{ "sku": "SKU-9001" }
```
**Output:** `CatalogItem` — `sku, name, category, price_usd, returnable, return_window_days, fragile, regulated`.
**Fixture:** `fixtures/catalog/<sku>.json`.

### Tool 4 — `search_policies`
**Purpose:** Retrieve policy snippets the agent must cite when stating eligibility or invoking a policy-derived risk flag.
**When to call:** Whenever the agent is about to make a normative claim ("eligible for refund", "fraud per policy", "regulated item").
**Input:**
```json
{ "query": "refund window electronics", "top_k": 3 }
```
**Output:** `list[PolicyChunk]` — each `{ policy_id, title, snippet }`.
**Fixture:** `fixtures/policies/*.md` — naive substring/keyword scoring for the POC.
**Production note:** swap the naive search for embedding RAG (Voyage embeddings + FAISS or pgvector). Out of scope here.

## Prompt-caching layout
Per Anthropic SDK `cache_control={"type":"ephemeral"}`:
- **Cached block (5-min TTL):** `system` prompt body + entire policy corpus dump + few-shot examples. This is ~3–5k tokens and is identical across runs.
- **Uncached suffix:** the `messages` array per run — i.e., the `get_ticket` tool result and subsequent tool-use turns.

Target: ≥80% cache-read tokens on the second and later ticket within a 5-min window.

## Why these contracts, not others
- **Tool granularity:** four distinct tools (vs. one mega-tool) give the model clearer affordances and let prompt caching benefit the static policy text. Tested mentally: a single `query_all` tool would force the model to invent sub-routing.
- **Schema-typed outputs:** every tool returns a Pydantic-validated shape, so a malformed fixture fails fast rather than silently corrupting the brief.
- **Citations are first-class:** policies return `policy_id` not just text, so `HandoffBrief.citations[].source_id` can reference back.

## Risks
- Naive policy search may miss synonyms (e.g., "refund" vs. "return"). Mitigation: fixtures use both terms; eval golden set probes the gap.
- Prompt cache invalidates the moment the policy corpus is edited. Acceptable for POC; in prod, embed once and pin the cache key.
- Pydantic strict validators on `HandoffBrief` may reject valid-but-edge outputs (e.g., long but accurate `suggested_next_step`). Mitigation: limits chosen with 20% headroom; tune after the first eval run.

## Open questions
- Should `search_policies` return ranked-by-score, or unranked? POC: unranked. Eval will tell us if ranking matters.
- Do we need a `lookup_order` tool distinct from `get_ticket` (order != ticket)? Deferring — fixtures embed order info on the ticket for now.
