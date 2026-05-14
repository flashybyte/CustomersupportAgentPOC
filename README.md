# Customer Support Handoff Agent (POC)

An e-commerce support agent that produces a structured **handoff brief** when an L1 agent escalates to L2 — summarizing the case and enriching it with CRM, product-catalog, and policy lookups.

Built on the Anthropic SDK (Claude Sonnet 4.6 for the agent, Claude Opus 4.7 for offline LLM-judge evaluation). POC uses mocked JSON/markdown fixtures for all data sources.

## Why
L2 specialists currently lose 2–5 minutes per escalation re-reading transcripts and asking customers to repeat themselves. This agent generates a structured brief (Customer · Intent · Attempts-so-far · Sentiment · Eligibility · Risk flags · Suggested next step) with policy citations, so the receiving agent can act in seconds.

**North Star metric:** median post-handoff Time-to-Resolution (TTR-PH).
Full PRD: see [the plan file](../../.claude/plans/act-as-a-agentic-validated-cosmos.md).

## Stack
- Python 3.13 (3.11+ supported), `uv` or `venv`
- `anthropic` SDK with tool use + prompt caching
- `pydantic` v2 for the `HandoffBrief` schema
- `pytest` for tests
- `streamlit` for the demo UI

## Layout
```
agent/
  runtime.py       # tool-use loop, prompt-cache config, citation guardrail
  schema.py        # Pydantic v2 models, validators
  prompts/system.md
  tools/           # ticket, crm, catalog, policies (front fixtures)
  __main__.py      # CLI entry
fixtures/          # 10 tickets, 5 customers, 6 SKUs, 4 policy docs
evals/
  golden.jsonl     # 10 hand-graded cases
  judge_prompts/   # faithfulness + citation LLM-judge prompts
  run_eval.py      # orchestrator, exits non-zero on gate failure
ui/streamlit_app.py
tests/             # 34 tests, network-free
docs/adr/0001-tool-contracts.md
.claude/agents/    # 6 subagent definitions for the dev team
```

## The Claude Code "software team"
Six specialized subagents in [.claude/agents/](.claude/agents/) for future development sessions:

| Agent | Role | Model |
|---|---|---|
| `ai-pm` | PRD, ACs, metric tree | sonnet |
| `solutions-architect` | Components, schemas, ADRs | sonnet |
| `python-engineer` | Agent SDK code + tests | sonnet |
| `prompt-engineer` | System prompt, few-shots, output contract | sonnet |
| `eval-engineer` | Golden set, LLM-judge, scoring | sonnet |
| `qa-reviewer` | PR-style review gate (read-only) | opus |

In a fresh Claude Code session, invoke any of them by name, e.g.:
> "Use the prompt-engineer subagent to add a fraud-case few-shot to the system prompt."

## Setup
```bash
# Requires Python 3.11+; on macOS via Homebrew: brew install python@3.13
/opt/homebrew/bin/python3.13 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
export ANTHROPIC_API_KEY=sk-ant-...
```

## Run the agent
```bash
python -m agent run T-1001
# Prints HandoffBrief JSON + telemetry (token counts, cache hit ratio, turns)
```

## Run the demo UI
```bash
streamlit run ui/streamlit_app.py
# Open http://localhost:8501 — pick a ticket, click Generate brief
```

## Run the eval
```bash
python evals/run_eval.py --limit 3   # smoke first
python evals/run_eval.py             # full 10-case run
# Gates: faithfulness ≥ 0.95, citation coverage ≥ 0.90
# Persists each run to evals/runs/<timestamp>.json
```

## Run the tests
```bash
pytest -q
# 34 tests, all network-free. Includes schema validators, tool fixtures,
# runtime loop (with scripted fake client), citation guardrail, and eval harness.
```

## Key design choices
- **Prompt caching** — system prompt + entire policy corpus go in a single cached block (`cache_control: ephemeral`). Per-ticket payload is uncached. Target ≥80% cache-read on warm runs (see `cache_read_ratio` in telemetry).
- **Tool-use, not retrieval-only** — the model decides when to look up. Keeps cost down on trivial tickets (e.g., T-1009 should resolve with 1 tool call).
- **Citation guardrail** — the runtime tracks every `source_id` returned by tools. When the agent submits the brief, any cited `source_id` not in the seen set raises `UnseenCitationError`. Catches the most common hallucination mode before it reaches the UI.
- **Structured output via tool call** — terminal `submit_handoff_brief` tool's input_schema is `HandoffBrief.model_json_schema()`. Pydantic validation runs on every brief.
- **Sonnet for the agent, Opus for the judge** — speed/cost where it doesn't matter (the loop), quality where it does (grading).

## What's mocked vs. real
| Component | POC | Production direction |
|---|---|---|
| CRM lookup | JSON fixture | Salesforce / Zendesk API connector |
| Product catalog | JSON fixture | Shopify / Commerce API |
| Policy KB | Markdown + naive keyword | Voyage embeddings + pgvector / FAISS RAG |
| Ticket store | JSON fixture | Zendesk / Intercom webhook |
| Trigger | CLI invocation | "Escalate" button in support console |

## Status
All 6 build phases complete + 5 AI-PM showcase modules. **60 tests passing**. End-to-end live verification (agent CLI + eval gates + Streamlit) requires `ANTHROPIC_API_KEY` to be set; the Voyage RAG comparison requires `VOYAGE_API_KEY`.

## Portfolio

Five PM-style decision memos under [docs/portfolio/](docs/portfolio/) that explain the eval, model, prompt, and RAG choices behind this POC. Designed to be read by a recruiter in 5 minutes and audited by a tech lead in 15.

| Memo | What it shows |
|---|---|
| [Overview](docs/portfolio/00-overview.md) — hero | Synthesis: problem, key decisions, results, v2 roadmap |
| [01 — Eval Strategy](docs/portfolio/01-eval-strategy.md) | Eval design, gates, judge selection, regression detection |
| [02 — Model Selection](docs/portfolio/02-model-selection.md) | Three-model A/B on the cost/quality frontier; cascade rule |
| [03 — Context Engineering](docs/portfolio/03-context-engineering.md) | Three controlled prompt ablations with score + dollar deltas |
| [04 — RAG Decision](docs/portfolio/04-rag-decision.md) | Why I'm not shipping embeddings yet, with the eval-gated upgrade trigger |

## Extended commands (for the portfolio runs)

```bash
# Module 2 — three-model A/B
python evals/run_model_ab.py                       # ~$2-3 in tokens
python evals/run_model_ab.py --limit 3             # smoke, ~$0.40

# Module 3 — context-engineering ablations
python evals/run_eval.py --prompt agent/prompts/system_no_fewshot.md
python evals/run_eval.py --prompt agent/prompts/system_plus_fraud.md
python -m agent run T-1001 --no-cache              # cache-off single ticket

# Module 4 — retrieval strategy comparison
python evals/run_retrieval_eval.py --skip-voyage   # keyword strategies (offline)
python evals/run_retrieval_eval.py                 # all 3 (needs VOYAGE_API_KEY)
```
