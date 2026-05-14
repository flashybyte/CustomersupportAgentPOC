"""Streamlit demo for the handoff brief agent.

Run with: streamlit run ui/streamlit_app.py
Requires ANTHROPIC_API_KEY in the environment.
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.runtime import UnseenCitationError, run as run_agent
from agent.tools._paths import TICKETS_DIR

VERDICT_COLOR = {
    "eligible": "green",
    "ineligible": "red",
    "needs_review": "orange",
    "not_applicable": "gray",
}

SENTIMENT_EMOJI = {
    "calm": "🙂",
    "frustrated": "😕",
    "angry": "😠",
    "confused": "🤔",
    "appreciative": "🙏",
}


def _available_ticket_ids() -> list[str]:
    return sorted(p.stem for p in TICKETS_DIR.glob("T-*.json"))


def main() -> None:
    st.set_page_config(page_title="Handoff Brief", layout="wide")
    st.title("L1 → L2 Handoff Brief")
    st.caption("Structured case summary + policy-cited enrichment for the receiving specialist.")

    with st.sidebar:
        st.header("Run")
        ticket_id = st.selectbox("Ticket id", _available_ticket_ids())
        api_key_set = bool(os.environ.get("ANTHROPIC_API_KEY"))
        if not api_key_set:
            st.error("ANTHROPIC_API_KEY is not set in this shell. Export it before running.")
        go = st.button("Generate brief", disabled=not api_key_set, type="primary")
        st.divider()
        st.caption(
            "Model: Sonnet 4.6 with prompt caching on system + policies. "
            "Citations are runtime-verified against tool calls."
        )

    if not go:
        st.info("Pick a ticket id on the left, then click **Generate brief**.")
        return

    start = time.perf_counter()
    with st.status(f"Running agent on {ticket_id}…", expanded=False) as status:
        try:
            result = run_agent(ticket_id)
            status.update(label=f"Brief ready for {ticket_id}", state="complete")
        except UnseenCitationError as exc:
            status.update(label="Citation guardrail tripped", state="error")
            st.error(f"Hallucinated citation rejected at runtime: {exc}")
            return
        except Exception as exc:
            status.update(label="Agent run failed", state="error")
            st.exception(exc)
            st.code(traceback.format_exc())
            return
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    brief = result.brief

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"**Verdict**")
        st.markdown(f":{VERDICT_COLOR.get(brief.eligibility_verdict, 'gray')}[`{brief.eligibility_verdict}`]")
    with col2:
        st.markdown("**Sentiment**")
        st.markdown(f"{SENTIMENT_EMOJI.get(brief.sentiment, '')} `{brief.sentiment}`")
    with col3:
        st.markdown("**Risk flags**")
        if brief.risk_flags:
            st.markdown(" ".join(f"`{f}`" for f in brief.risk_flags))
        else:
            st.markdown("_none_")

    st.divider()

    st.subheader("Customer")
    st.write(brief.customer_summary)

    st.subheader("Intent")
    st.write(brief.intent)

    st.subheader("Attempts so far")
    if brief.attempts_so_far:
        for item in brief.attempts_so_far:
            st.markdown(f"- {item}")
    else:
        st.markdown("_none recorded_")

    st.subheader("Suggested next step")
    st.success(brief.suggested_next_step)

    if brief.open_question:
        st.subheader("Open question for L2")
        st.warning(brief.open_question)

    with st.expander(f"Citations ({len(brief.citations)})", expanded=True):
        if not brief.citations:
            st.caption("No citations — brief did not make policy-derived claims.")
        for c in brief.citations:
            st.markdown(f"**`{c.source_type}` · `{c.source_id}`**")
            st.markdown(f"> {c.quote}")

    st.divider()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Model", result.model.replace("claude-", ""))
    m2.metric("Cost", f"${result.cost_usd:.4f}")
    m3.metric("Latency", f"{result.latency_ms} ms")
    m4.metric("Cache hit", f"{result.cache_read_ratio:.0%}")

    with st.expander("Full telemetry"):
        st.json(
            {
                "model": result.model,
                "turns": result.turns,
                "latency_ms": result.latency_ms,
                "wall_clock_ms": elapsed_ms,
                "cost_usd": result.cost_usd,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "cache_read_tokens": result.cache_read_tokens,
                "cache_creation_tokens": result.cache_creation_tokens,
                "cache_read_ratio": result.cache_read_ratio,
            }
        )

    with st.expander("Raw brief JSON"):
        st.json(brief.model_dump())


if __name__ == "__main__":
    main()
