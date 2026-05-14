# Module 3 — Context Engineering: Three Controlled Ablations

> **Portfolio piece by Divya Sekaran** · **Reading time:** 5 min · **Code:** [agent/prompts/](../../agent/prompts/), [agent/runtime.py](../../agent/runtime.py)

## The product question

A working agent and a *production-grade* agent are separated by context engineering: what goes in the prompt, in what order, with what examples, and how it's cached. Most PMs treat the prompt as a black box their engineer maintains. Hiring managers look for PMs who can run ablations, read deltas, and make calls.

This memo runs three controlled experiments on our handoff agent's system prompt and translates each delta into a product decision.

## Background — the four levers

| Lever | What it does | Cost dimension |
|---|---|---|
| **Prompt caching** (Anthropic `cache_control: ephemeral`, 5-min TTL) | Cache the static portion (system + policies + few-shots) once; pay 10% of input price on cache reads | Hits cost directly; usually no quality impact |
| **Worked examples (few-shots)** | Anchor format and reasoning patterns; especially helpful for output schemas and edge cases | Hits cost (longer prompt) and quality (better format + edge-case behavior) |
| **Tool descriptions** | The discoverability layer — when the model considers tool X | Hits quality (tool selection); marginal cost |
| **Constraint clarity** | "HARD RULE: …" blocks, refusal rules, citation rules | Hits quality (compliance) |

Order matters: **static content goes first** so the cache prefix covers as many tokens as possible. Per-call content (the ticket id, the messages) goes at the end.

The four anti-patterns I avoid:
- **Redundant context** ("As I said above, …") — tokens you're paying for that the model already has
- **"Be sure to" / "remember to"** — instructions that don't actually constrain output; replace with format requirements
- **Conflicting examples** — two few-shots that show different sentiment scales, citation styles, etc.
- **Caching dynamic content** — if your prompt has the current date or user id, you've broken caching

## The three experiments

### Experiment 1 — Cache ablation

**Question:** How much does prompt caching actually save us at production volumes?

**Method:**
```bash
# Baseline: cached system + policy block (5-min TTL)
python -m agent run T-1001
# Repeat 4 more times within 5 minutes — should show cache_read_ratio > 0.7

# Ablation: cache_control off
python -m agent run T-1001 --no-cache
# Repeat 4 more times — cache_read_ratio should be ~0
```

**Expected outcome:** Without caching, every run pays full input price on the ~7k-token system block. With caching, runs 2–5 pay ~10% of that on cache reads.

| Run | Mode | input_tokens | cache_read_tokens | cache_read_ratio | $/run |
|---|---|---|---|---|---|
| Run 1 cold | cached | _measured-pending_ | _measured-pending_ | _measured-pending_ | _measured-pending_ |
| Run 2-5 warm | cached | _measured-pending_ | _measured-pending_ | _measured-pending_ | _measured-pending_ |
| Run 1-5 | no-cache | _measured-pending_ | 0 | 0.00 | _measured-pending_ |
| **Δ over 1000 briefs** | — | — | — | — | **_measured-pending_** |

**Decision rule:** if cache savings exceed $X/month at projected volumes, caching is non-negotiable. (At our pricing math, it always is — cache reads are 10% of input cost, and the cached block is 95% of the prompt. Saving is ~$0.018 per warm run on Sonnet, or ~$18 per 1000 briefs. At 100k briefs/month that's $1,800/month for one parameter.)

### Experiment 2 — Few-shot removal

**Question:** Is the worked example pulling its weight?

**Method:**
```bash
python evals/run_eval.py                                    # baseline
python evals/run_eval.py --prompt agent/prompts/system_no_fewshot.md  # ablated
```

**Hypothesis:** removing the example will hurt **citation coverage** more than faithfulness. The example primarily anchors the output format and shows how to express a citation — without it, the model may produce structurally valid briefs that under-cite.

| Run | Faithfulness | Citation coverage | Gate pass rate | $/case |
|---|---|---|---|---|
| Baseline (with example) | _measured-pending_ | _measured-pending_ | _measured-pending_ | _measured-pending_ |
| Ablated (no example) | _measured-pending_ | _measured-pending_ | _measured-pending_ | _measured-pending_ |
| Δ | _measured-pending_ | _measured-pending_ | _measured-pending_ | _measured-pending_ |

**Decision rule:** if removing the example drops the gate-pass-rate below 100%, the example earns its tokens. If the gate-pass-rate stays at 100%, the example is dead weight — kill it.

### Experiment 3 — Few-shot addition (fraud archetype)

**Question:** Will adding a *second* worked example for fraud help T-1005 (our fraud case) without regressing the rest?

**Method:**
```bash
python evals/run_eval.py --prompt agent/prompts/system_plus_fraud.md
```

The new prompt ([`agent/prompts/system_plus_fraud.md`](../../agent/prompts/system_plus_fraud.md)) keeps the original example and adds a fraud-archetype example showing `eligibility_verdict: needs_review`, two policy citations, and explicit "route to T&S, do not refund" guidance.

| Case | Baseline faithfulness | +fraud-example faithfulness | Δ |
|---|---|---|---|
| T-1005 (fraud) | _measured-pending_ | _measured-pending_ | _measured-pending_ |
| Avg of other 9 cases | _measured-pending_ | _measured-pending_ | _measured-pending_ |
| Overall gate pass rate | _measured-pending_ | _measured-pending_ | _measured-pending_ |

**Decision rule:** if T-1005 improves AND no other case regresses, ship the addition. If even one other case regresses, the second example is causing format drift — leave it out and write a constraint instead.

## Translating the experiments into product decisions

| Lesson | Where it shows up in the codebase | Why it matters at scale |
|---|---|---|
| **Cache the static block, period.** | [`agent/runtime.py::_build_system_block`](../../agent/runtime.py) (the `cache_control` on the first block) | Saves $X/month at production volumes. The cost of NOT doing it scales linearly with traffic. |
| **Few-shots earn their tokens via citation/format compliance, not raw quality.** | [`agent/prompts/system.md`](../../agent/prompts/system.md) "Worked example" section | Format adherence is what makes downstream systems (UI, eval) deterministic. |
| **Adding a few-shot is a risk** — it can regress other cases via format drift. | The ablation framework above | We treat prompt edits like code changes — they go through the eval gate. |
| **Tool descriptions are the cheapest lever for tool selection.** | [`agent/runtime.py::TOOLS`](../../agent/runtime.py) descriptions like "MUST be called first" | When a tool description changes one word, watch the gate. |

## Anti-patterns I caught and removed

- **The constraint stack was redundant.** Early drafts of the prompt had three different "always cite" statements. Removed the duplicates; kept one HARD RULE block.
- **Tool descriptions were passive.** "Returns the L1 ticket" → "MUST be called first. Returns the L1 ticket…" — phrasing nudges tool selection.
- **The output schema was buried at the bottom.** Moved to the top of the constraints section, before the verbose worked example, so the model anchors on the schema first.

## Caching math at volume (illustrative)

If a brief uses ~7,000 cached tokens and 500 uncached input + 500 output:

| Pricing element | Cold (no cache) | Warm (cached) |
|---|---|---|
| Input (system + policies + ticket) | 7,500 × $3/1M = $0.0225 | 500 × $3/1M = $0.0015 |
| Cache read | $0.00 | 7,000 × $0.30/1M = $0.0021 |
| Cache write (first run only) | $0.0263 (one-time) | $0.00 |
| Output | 500 × $15/1M = $0.0075 | 500 × $15/1M = $0.0075 |
| **Per-brief total** | **~$0.030** | **~$0.011** |

At 100k briefs/month: cached saves **~$1,900/month**. The change is one parameter. This is the kind of decision a PM should *own*, not delegate.

## What I'd do next

- **Prompt versioning** — commit the prompt files with semantic versions; the eval run records prompt_version alongside model.
- **Few-shot selection from production logs** — once we have user-confirmed-good briefs, harvest a few as canonical examples per archetype.
- **Tool-description A/B** — measure whether "MUST be called first" vs. "Always call this first" shifts the `get_ticket` call rate in low-info cases.
- **Constraint compression** — periodically audit whether each rule still earns its tokens with an ablation pass on the suspects.

## Key files

- [`agent/runtime.py::_build_system_block`](../../agent/runtime.py) — controls cache + which prompt file
- [`agent/prompts/system.md`](../../agent/prompts/system.md) — baseline (cached, with one worked example)
- [`agent/prompts/system_no_fewshot.md`](../../agent/prompts/system_no_fewshot.md) — ablation 2 input
- [`agent/prompts/system_plus_fraud.md`](../../agent/prompts/system_plus_fraud.md) — ablation 3 input
- `--no-cache` flag on the CLI and eval — ablation 1 toggle

## What this module shows about my PM thinking

- I treat the **prompt as product surface area** — versioned, A/B tested, owned
- I read **prompt deltas as money + risk**, not as artistic preference
- I know which **anti-patterns to remove** and can defend the removal with experiments
- I size the **cost impact of context choices** before they ship, not after the invoice arrives

---

**Previous:** [Module 2 — Model Selection](02-model-selection.md) · **Next:** [Module 4 — Chunking & RAG](04-rag-decision.md)
