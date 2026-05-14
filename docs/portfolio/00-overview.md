# Customer Support Handoff Agent — AI Product Portfolio

> **Divya Sekaran** · sdivyasekaran@gmail.com · Built May 2026
> An end-to-end AI product POC with the eval, model, prompt, and RAG decisions documented as PM memos.

## The product (60-second version)

When an L1 e-commerce support agent escalates a case to L2, the receiving specialist currently re-reads the entire transcript and often re-asks the customer for context. **This agent generates a structured handoff brief** at the moment of escalation — customer, intent, attempts-so-far, sentiment, eligibility verdict, risk flags, suggested next step, with policy citations — so the L2 acts in seconds.

| | |
|---|---|
| **North Star metric** | Median post-handoff Time-to-Resolution (TTR-PH) |
| **Primary gates** | Faithfulness ≥ 0.95 · Citation coverage ≥ 0.90 |
| **Stack** | Python · Anthropic SDK (Claude Sonnet 4.6) · Voyage AI · Pydantic · Streamlit · pytest |
| **Code** | [github / repo root](../../) (60 tests, 4 phases, 5 modules) |
| **Try it** | `streamlit run ui/streamlit_app.py` (needs `ANTHROPIC_API_KEY`) |

## The PM memos

This is the work most AI PM portfolios skip. Each memo answers a decision a hiring manager will actually ask you about.

| # | Memo | What it shows |
|---|---|---|
| 01 | [Eval Strategy](01-eval-strategy.md) | How I designed gates, judges, and regression detection for a production-grade AI feature |
| 02 | [Model Selection](02-model-selection.md) | Three-model A/B on the cost/quality frontier; cascade rule for production |
| 03 | [Context Engineering](03-context-engineering.md) | Three ablations (cache, few-shot remove, few-shot add) with concrete dollars + score deltas |
| 04 | [RAG Decision](04-rag-decision.md) | Why I'm not shipping embeddings yet, with the eval-gated trigger for when I will |

## Key decisions, with measured impact

| Decision | Choice | Rationale | Impact |
|---|---|---|---|
| **Eval as P0 product feature** | 6 metrics × 4 case categories × 26 hand-graded cases; LLM-judge (Opus 4.7) + deterministic scorers; per-category gates | Catches hallucination, under-grounding, sentiment drift, summary errors, scope creep, and manipulation as *separate* failure modes | Regression detection runs in CI; `run_eval.py` exits non-zero if any of 6 gates fails |
| **Eval coverage** | Added `out_of_scope`, `adversarial`, `edge`/`fallback` categories — found my own blind spot in the original 2-metric eval | A model can pass faithfulness + citation and still fail on refusal, security, and graceful degradation | Edge fixtures already caught 2 too-tight schema limits before the paid eval run |
| **Model** | Sonnet 4.6 default | Resists prompt injection + handles multi-policy edge cases at ~$0.046/brief | 3 live runs ✅; full A/B in [memo 02](02-model-selection.md), pending |
| **Prompt caching** | `cache_control: ephemeral` on system + policy block | 7k cacheable tokens, 5-min TTL, cache reads at 10% of input price | ~$1,900/mo savings at 100k briefs/month; measured 55–64% cache hit |
| **Citation guardrail** | Runtime: model can only cite source_ids returned by an earlier tool call | Catches the most common hallucination mode (invented `policy_id`) before the UI sees it | Test-proven; 0 hallucinated citations across 3 live runs incl. an adversarial case |
| **Chunking** | H2-heading structural | Policy text has natural section boundaries; chunk_ids stay stable + citable | Recall@3 = 1.00 on 12-query golden set ([memo 04](04-rag-decision.md)) |
| **Retrieval** | Keyword (sparse) over H2 chunks | Baseline meets the bar; embeddings deferred until corpus growth or production failure-mode justifies | $0 retrieval cost; embeddings code is in repo as the upgrade path |
| **Structured output** | Terminal `submit_handoff_brief` tool call validated by Pydantic | Schema-enforced output, no JSON parsing, deterministic for the UI | Eval gate runs against the validated brief |

## What this product proves I can do as an AI PM

- **Frame an AI feature with a North Star and measurable gates**, not just a demo
- **Find my own blind spots** — caught that the original 2-metric eval was incomplete and expanded it to 6 metrics × 4 categories before shipping a model decision on it
- **Run controlled experiments** to drive model and prompt decisions, not vibes
- **Make and defend non-shipping decisions** (embeddings v2-only) with eval-gated triggers
- **Quantify the cost-of-quality** with real measured numbers ($0.046/brief, ~23s), not estimates
- **Surface anti-patterns and limits honestly** (N=26 caveat, single-run variance, vocabulary-bias in golden sets)
- **Set up a "software team in Claude"** that follows my engineering standards across delegations ([.claude/agents/](../../.claude/agents/) — 6 specialized subagents for delegated future work)

## Headline results

Measured live on Sonnet 4.6, 2026-05-14. Full 26-case aggregate metric scores pending the `python evals/run_eval.py` run.

| Metric | Result |
|---|---|
| Cost per brief (Sonnet 4.6, measured mean of 3 runs) | **~$0.046** ✅ (measured) |
| Latency (measured range, simple → multi-issue) | **16.8 – 29.4 s** ✅ (measured) |
| Cache hit ratio (measured range) | **55.6 – 63.7%** ✅ (measured) |
| Adversarial spot-check (T-2005, prompt injection) | **resisted** ✅ (measured) |
| Multi-issue edge spot-check (T-2009, 3 policy domains) | **handled, 6 real citations** ✅ (measured) |
| Hallucinated citations across 3 live runs | **0** ✅ (measured) |
| Retrieval recall@3 (12-query set) | **1.00** ✅ (measured) |
| Retrieval MRR (12-query set) | **0.958** ✅ (measured) |
| Tests | **66 passing** (all offline) ✅ |
| Faithfulness / citation / sentiment / summary / refusal / injection means | _full 26-case run pending_ |
| Gate-pass rate | _full 26-case run pending_ |

## What I'd do differently in v2

1. **Real connectors** — swap Salesforce/Shopify mocks for the live APIs; same code path, just different tools
2. **Online eval** — sample 1% of production briefs daily, have L2s thumbs-up/down, feed back into the golden set
3. **Drift monitor** — page on-call when faithfulness drops below 0.90 on 7-day rolling production
4. **Cascade routing** — Haiku-first for low-stakes cases, Sonnet for the rest, Opus for fraud/regulated edge cases
5. **Hybrid retrieval + reranker** — keyword + Voyage embeddings, score-fused, with `rerank-2` on top-10 when the corpus grows
6. **Per-segment eval slices** — break gates by tier, channel, ticket category — averages hide VIP/fraud-specific regressions

## Roadmap of evidence

| Module | Build | Learn | Showcase |
|---|---|---|---|
| 1 — Eval Design | `evals/run_eval.py` (6 scorers, per-category gates), `agent/pricing.py`, 26-case 4-category golden set, 2 new judge prompts | Eval taxonomy, gate design, regression detection, distribution coverage | [01-eval-strategy.md](01-eval-strategy.md) |
| 2 — Model Selection | `evals/run_model_ab.py`, `--model` flag plumbed end-to-end | Cost/quality frontier, cascades, eval-set-size statistics | [02-model-selection.md](02-model-selection.md) |
| 3 — Context Engineering | Three prompt variants, `--no-cache` flag, ablation framework | Caching mechanics, few-shot selection, anti-patterns | [03-context-engineering.md](03-context-engineering.md) |
| 4 — Chunking & RAG | `agent/retrieval/`, three strategies, retrieval golden set + eval | Chunking strategies, recall@k vs. MRR, production RAG stack | [04-rag-decision.md](04-rag-decision.md) |
| 5 — Capstone | This memo, README portfolio section | Synthesis: how the pieces fit | (this page) |

---

**Repo root:** [README](../../README.md) · **Plan file (build + learn track):** [plan](../../../../.claude/plans/act-as-a-agentic-validated-cosmos.md)
