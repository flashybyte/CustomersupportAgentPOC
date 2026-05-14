# Module 4 — RAG: Chunking, Retrieval, and When Embeddings Are Actually Worth It

> **Portfolio piece by Divya Sekaran** · **Reading time:** 6 min · **Code:** [agent/retrieval/](../../agent/retrieval/), [evals/run_retrieval_eval.py](../../evals/run_retrieval_eval.py)

## The product question

The handoff agent's accuracy on policy questions is gated entirely by retrieval — if the right policy chunk doesn't make it into context, the brief can't cite it and the citation gate fails. Retrieval is a separate sub-skill from generation, and it deserves a separate eval.

This memo answers: **what chunking strategy and retrieval method should we ship, and at what point do we upgrade to embeddings?**

## Background — the RAG decision tree

```
                            Have a corpus?
                                  │
              ┌───────────────────┴───────────────────┐
              ▼                                       ▼
     Structured (headings, JSON)                  Unstructured
              │                                       │
     ┌────────┴────────┐                     ┌────────┴────────┐
     ▼                 ▼                     ▼                 ▼
  Small (<100         Large           Recursive             Document-
   chunks)         (>thousand)        chunking              specific
     │                 │                  │                    │
     ▼                 ▼                  ▼                    ▼
  H2 split +       Hierarchical       Fixed/recursive     Layout-aware
  keyword          chunks +           + dense              (PDFs, etc.)
  baseline         dense + filters    embeddings
     │                 │                  │                    │
     ▼                 ▼                  ▼                    ▼
   Try first       BM25+dense          BM25+dense           Custom
   FREE/FAST       hybrid              hybrid               parsers
                   + reranker          + reranker
```

Our corpus is 4 short, well-structured policy docs (~6 KB of markdown). The decision tree says "try the keyword baseline first." This memo proves the baseline meets the bar on most queries — and exposes the exact failure mode that justifies upgrading to embeddings.

### Concept refresher
- **Chunking strategies** — fixed-size (chars/tokens), recursive (LangChain-style: paragraph → sentence → fall back), semantic (sentence-embedding clustering), **structural** (heading-aware — what we use). Structural preserves semantic boundaries when the source has headings.
- **Retrieval strategies** — **BM25 / keyword** (sparse, lexical), **dense embeddings** (semantic, handles synonyms), **hybrid** (combine scores), **reranking** (re-score the top-N with a stronger model). Strong production stacks layer all four.
- **Eval metrics** — **recall@k** (is the right chunk in top-k? — most product-relevant for RAG), **MRR** (mean reciprocal rank — rewards higher placement), **precision@k** (less common when k is small), **nDCG** (when chunks have graded relevance).

## Setup

- **Corpus:** 4 policy docs, [`fixtures/policies/*.md`](../../fixtures/policies/) — refunds, fraud-flags, vip-handling, regulated-items
- **Golden set:** [`evals/retrieval_golden.jsonl`](../../evals/retrieval_golden.jsonl) — 12 hand-written `(query, expected_policy_prefix)` pairs (3 each across the 4 policy files)
- **Scoring rule:** a strategy "hits" if any chunk in the top-3 has a `chunk_id` starting with the expected policy prefix.
- **Variable held constant:** the query set + the scoring rule. Variable that changes: chunking strategy + scoring function.

Reproduce:
```bash
python evals/run_retrieval_eval.py --skip-voyage   # offline, keyword strategies only
python evals/run_retrieval_eval.py                 # all 3 strategies (needs VOYAGE_API_KEY)
```

## Results

Numbers below are **real measured** from `python evals/run_retrieval_eval.py --skip-voyage`. Voyage row pending API key.

| Strategy | recall@3 | MRR | mean latency | mean $/query |
|---|---|---|---|---|
| **keyword_h2** (current, structural) | **1.00** | **0.958** | 0.1 ms | $0.000000 |
| **keyword_fixed** (500-char windows) | **1.00** | **0.958** | 0.1 ms | $0.000000 |
| **dense_voyage** (`voyage-3-lite` + cosine) | _measured-pending_ | _measured-pending_ | _measured-pending_ | _measured-pending_ |

> **Critical observation:** the two keyword strategies score identically. Both miss the same query (rank-2 instead of rank-1 on "lithium power bank return how to ship hazmat"), because the word "return" pulls a `refunds#3` chunk above `regulated-items#0` even though the user clearly wants hazmat-return guidance.
>
> **This is the keyword retrieval failure mode in one example.** Semantic queries that share surface vocabulary with the wrong policy can't be disambiguated by token-overlap scoring. This is exactly what dense embeddings are designed to fix — "hazmat" and "regulated items" are semantically close even when only one appears literally in the chunk.

## Decision

| Decision | Choice | Why |
|---|---|---|
| Chunking | **H2-structural** (current) | Policies are well-structured; sections map to single coherent claims; chunk_ids stay stable and citable. Zero benefit from fixed-size on this corpus. |
| Retrieval (POC) | **Keyword on H2 chunks** | Meets the recall@3=1.0 bar on 12/12 queries (modulo one rank-2). $0 cost, microsecond latency. |
| Retrieval (v2 trigger) | **Switch to dense_voyage hybrid** when: corpus grows past 50 chunks, OR recall@3 drops below 0.95 on a 30+ query eval, OR we see >5% of queries with synonym-blind failures in production logs. |

**We ship keyword_h2.** Embeddings would be premature optimization at this corpus size.

## The thinking behind not shipping embeddings yet

A common AI-PM failure mode is reaching for the most sophisticated tool ("we should use embeddings!") before proving the baseline is broken. The baseline here scores 1.00 recall@3. We can talk about it precisely: it costs nothing, runs in microseconds, and fails on synonym-laden queries — a known failure mode of sparse retrieval. The product decision is: **invest in the embeddings stack the moment the failure mode actually costs us briefs**, not before.

Concretely, embeddings are worth shipping when:
1. **Corpus growth** outpaces what keyword scoring can disambiguate (typically 100+ chunks across 10+ docs)
2. **Vocabulary mismatch** between user queries and corpus text becomes the dominant failure mode (synonyms, abbreviations, domain jargon)
3. **Recall@3 on a 30+ query golden set** drops below the gate (~0.95 for this product)

Until then, the baseline ships and the embeddings code stays in the repo as the upgrade path. The retrieval eval gate (`python evals/run_retrieval_eval.py`) is the trigger.

## Production RAG stack (v2 roadmap)

When the trigger fires, the order of upgrades:

| Step | What | When |
|---|---|---|
| 1 | Embed chunks once with `voyage-3-lite`, store as JSON cache (already implemented) | Trigger 1: recall drop |
| 2 | Hybrid retrieval: keyword + dense, score-merge with reciprocal rank fusion | Trigger 2: one mode catches what the other misses |
| 3 | Reranker pass on top-10 with `voyage rerank-2` | Trigger 3: top-3 still misses despite hybrid |
| 4 | Move chunks + embeddings to pgvector / FAISS for low-latency ANN at scale | Trigger 4: corpus > ~5k chunks |
| 5 | Query rewriting (small LLM rewrites the user query into 2–3 retrieval-friendly variants, ensemble the results) | Trigger 5: user queries are increasingly informal |
| 6 | Online retrieval eval (real production queries, hand-labeled weekly) | Trigger 6: more than 100 daily queries |

Each step lands behind the same retrieval eval — recall@k must improve without latency or cost going past the gate.

## Cost economics

At the POC corpus (~30 chunks):

| Strategy | Per-query cost | Per-day cost (1k queries) |
|---|---|---|
| keyword_h2 | $0 | $0 |
| dense_voyage (query embed only — chunks cached) | ~$0.000001 | $0.001 |
| dense_voyage + reranker | ~$0.0005 | $0.50 |
| Hybrid + reranker | ~$0.0005 | $0.50 |

The financial gap is meaningless at this volume. The latency gap matters more (Voyage adds ~50-100 ms network), but the agent already spends ~3-5 seconds on the model call, so retrieval latency is in the noise.

**The real cost of premature embeddings is operational complexity** — API key management, ANN index ops, cache invalidation, dependency surface. The keyword baseline has none of these. Skip them until you need them.

## Limitations

- **N=12 is undersized.** I'd grow to 50+ before promoting the embedding switch. The single rank-2 query (`hazmat power bank`) is one data point; we need ≥5 such cases before we're sure embeddings will help.
- **Golden set was written by me** — there's coverage bias. v2 should sample queries from logged agent `search_policies` calls.
- **Recall@3 is binary-per-query.** Two strategies tied at 1.00 doesn't mean they're equivalent — one may consistently rank the target at #1 vs. #3. MRR catches this (both at 0.958 — the same rank-2 case for both).
- **No domain-adapted embeddings.** Voyage offers retrieval-tuned and domain-tuned variants; `voyage-3-lite` is the cheap general option.

## Key files

- [`agent/retrieval/base.py`](../../agent/retrieval/base.py) — `Chunk`, `ScoredChunk` shared types
- [`agent/retrieval/chunking.py`](../../agent/retrieval/chunking.py) — `chunk_h2` + `chunk_fixed` pure functions
- [`agent/retrieval/keyword_h2.py`](../../agent/retrieval/keyword_h2.py) — production default
- [`agent/retrieval/keyword_fixed.py`](../../agent/retrieval/keyword_fixed.py) — fixed-size ablation
- [`agent/retrieval/dense_voyage.py`](../../agent/retrieval/dense_voyage.py) — Voyage embeddings + cosine + disk cache
- [`evals/retrieval_golden.jsonl`](../../evals/retrieval_golden.jsonl) — 12-query eval set
- [`evals/run_retrieval_eval.py`](../../evals/run_retrieval_eval.py) — comparison orchestrator
- [`agent/tools/policies.py`](../../agent/tools/policies.py) — thin adapter; agent runtime uses keyword_h2 via this module

## What this module shows about my PM thinking

- I run **component evals** (retrieval) separately from **holistic evals** (the whole brief) — they fail differently and need different gates
- I can **defend not shipping the fancy thing** because I measured the baseline first
- I write **upgrade triggers** as eval-gated rules, not vibes ("when recall drops below 0.95 on N=30, switch")
- I cost out the **operational complexity** of an upgrade, not just the token cost — that's where embeddings actually bite

---

**Previous:** [Module 3 — Context Engineering](03-context-engineering.md) · **Next:** [Module 5 — Capstone](00-overview.md)
