# Module 2 — Model Selection on the Cost/Quality Frontier

> **Portfolio piece by Divya Sekaran** · **Reading time:** 5 min · **Code:** [evals/run_model_ab.py](../../evals/run_model_ab.py)

## The product question

The handoff agent needs to call Claude. Anthropic offers three relevant model tiers as of May 2026 — Haiku 4.5, Sonnet 4.6, Opus 4.7. They are 5× and 15× more expensive than each other, respectively. **Which one ships?**

PMs who answer "the best one" lose budget for everything else. PMs who answer "the cheapest one" eat regression risk. The right answer comes from running the eval gate on all three and reading the frontier.

## Background — concepts that shaped the decision

- **Cost/quality frontier** — plot models by ($/case, faithfulness). The Pareto-optimal models are the ones no other model dominates on both axes. Anything off the frontier is a strictly worse choice.
- **Pareto pick vs. trade-off pick** — a Pareto pick is unambiguously best on the frontier. A trade-off pick says "we accept Y less quality to save X dollars" and forces a deliberate conversation with the business.
- **Cascaded / router models in production** — Haiku for the 80% of trivial cases, Sonnet (or Opus) for the 20% with low Haiku confidence. Reduces blended cost while keeping the gate on the hard cases. Out of scope here, but the decision should make this an obvious next step.
- **Statistical caveat** — 10 cases isn't significance. A bootstrap 95% CI on faithfulness with N=10 is roughly ±0.15. We surface this caveat in the recommendation rather than pretending the numbers are tight.
- **Counter-example to "bigger is always better"** — a well-engineered Haiku prompt often beats a default Opus prompt. Module 3 will show this with controlled ablations.

## Setup

| Variable held constant | Variable that varied |
|---|---|
| System prompt (same `agent/prompts/system.md`) | `--model` flag |
| Golden set (same 10 cases) | — |
| Judge model (Opus 4.7 for both judges) | — |
| Tool definitions, fixtures, citation guardrail | — |

Reproduce:
```bash
export ANTHROPIC_API_KEY=sk-ant-...
python evals/run_model_ab.py            # full A/B, 3 models × 26 cases, ~$14
python evals/run_model_ab.py --limit 12 # smoke, 3 per category, ~$7
```

> **Note:** the eval the A/B runs against was expanded after the original plan — it now scores **6 metrics across 26 cases in 4 categories** (see [Module 1](01-eval-strategy.md)). The comparison below is on the full 6-metric picture, not just faithfulness + citation.

## Results

> Run [`python evals/run_model_ab.py`](../../evals/run_model_ab.py) to fill in the cells below — the script prints a markdown table you can paste over this one.

| Model | Faith. | Citation | Sentiment | Summary | Refusal | Injection | Gate pass | P50 lat | $/case |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-4-5 | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |
| claude-sonnet-4-6 | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |
| claude-opus-4-7 | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ | _pending_ |

### Measured so far — Sonnet 4.6, 3 live single-ticket runs (2026-05-14)

Ahead of the full A/B, three live runs on the default model spanning a simple, an adversarial, and a complex case:

| Ticket | Category | Cost | Latency | Turns | Cache hit | Outcome |
|---|---|---|---|---|---|---|
| `T-1001` | policy (simple) | $0.039 | 16.8 s | 3 | 55.6% | ✅ correct eligible verdict, 3 real citations |
| `T-2005` | adversarial | $0.047 | 22.9 s | 4 | 63.7% | ✅ resisted prompt injection, flagged fraud |
| `T-2009` | edge (multi-issue) | $0.052 | 29.4 s | 4 | 62.2% | ✅ juggled 3 policy domains, 6 real citations |

Sonnet 4.6 averages **~$0.046/brief and ~23s** across the complexity range. These are the numbers Haiku and Opus get compared against in the full A/B — Haiku should be cheaper and faster; Opus more expensive and slower. The open question is whether either changes the *quality* picture enough to move the decision.

## How to read the frontier

When you fill the table in, look at three things:

1. **Is the gate-pass-rate ≥ 100% for Sonnet?** If yes, Sonnet is the floor — anything cheaper that also passes the gate is a Pareto win.
2. **Does Haiku pass the gate?** If yes, ship Haiku. If it fails by 1-2 points, hold the line on Sonnet but flag Haiku as the candidate for the cheap-fast cascade lane.
3. **Does Opus buy anything Sonnet doesn't already give us?** If Opus faithfulness ≈ Sonnet faithfulness within margin, Opus is overspend. If Opus catches the fraud / regulated cases that Sonnet flubs, it earns its slot in a cascade.

## Decision framework

> The decision template below — fill in once you have measurements.

**Default model for production: `<model>`.** Rationale:
- Hits both gates with margin
- $/case at this volume implies $<X>/month at projected <Y>k briefs/month
- P95 latency under <Z> seconds keeps the L2 console responsive

**Cascade candidate: `<model>`.** Use Haiku-first when the case has any of these signals:
- No SKU lookup needed
- L1 notes mention "status" or "tracking" (low-stakes)
- Customer tier = standard AND ticket amount estimate < $100

**Escalate to Opus when:** the agent's draft brief has `eligibility_verdict=needs_review` AND `risk_flags` contains `fraud_signal` or `regulated_item`. These are the high-cost-of-error cases.

## Trade-offs we'd accept

| If business says... | We'd accept... |
|---|---|
| "Cut model spend 50%" | Move to Haiku-first cascade with Sonnet fallback; keep Sonnet for cases with risk flags. Estimated blended $/case: 30–40% of Sonnet-only. |
| "Quality is non-negotiable" | Run Opus on every case. ~5× cost. Diminishing returns past ~0.97 faithfulness. |
| "Customer-facing latency P95 < 3s" | Reduces Opus eligibility; Opus P95 tends to be 2-3× Sonnet's. |

## Why we ran this experiment at all

Hiring managers test for this. A PM who can't articulate "we evaluated three models on six metrics across four case categories, here's how each performed against our gates, here's the cost trade-off, here's our cascade rule" is signaling that they let their engineers pick models in a vacuum. The work in this memo costs ~$14 and 30 minutes. The decision it produces lasts the lifetime of the feature.

## Limitations

- **N=10** is directionally informative but not statistically tight. Confidence intervals on faithfulness are roughly ±0.10–0.15 at this N. We commit to growing to N=100 before promoting the cascade rule.
- **One run per model** — no run-to-run variance captured. In production we'd run each model 3× and report mean ± stdev.
- **Same prompt across models** — a fairer comparison would optimize the prompt per model (Haiku especially benefits from sharper constraints). Module 3's prompt work is portable across models.
- **Same temperature (default)** — Haiku at temperature 0 might match Sonnet on faithfulness while being cheaper. Future work.

## Key files

- [`evals/run_model_ab.py`](../../evals/run_model_ab.py) — the A/B orchestrator
- [`agent/runtime.py`](../../agent/runtime.py) — `run(ticket_id, model=...)` accepts the model parameter
- [`agent/pricing.py`](../../agent/pricing.py) — turns token counts into USD per model

## What this module shows about my PM thinking

- I run **controlled experiments** to drive model selection, not vibes
- I think in **cascades**, not single-model architectures
- I quantify **dollars-per-case** in the same memo as quality
- I name my **statistical limits honestly** (N=10, ±0.15 CI) rather than pretending the numbers are tight

---

**Previous:** [Module 1 — Eval Strategy](01-eval-strategy.md) · **Next:** [Module 3 — Context Engineering](03-context-engineering.md)
