from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from src.evaluate import score_against_planted
from src.workflow import ReviewPipeline

ROOT = Path(__file__).resolve().parent

st.set_page_config(
    page_title="PR Review and Security Assistant",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("PR Review and Security Assistant")
st.caption(
    "BITS PGAIML · PCAM ZG519 · Assignment-2 (individual) — "
    "Agent workflow + Agentic RAG + MCP + A2A + Guardrails"
)

with st.sidebar:
    st.header("Controls")
    human_approve = st.checkbox("Human approval step", value=True)
    max_retries = st.slider("Bounded retries", 0, 3, 2)
    force_second_pass = st.checkbox("Demonstrate bounded retry", value=True)
    st.subheader("LLM (Ollama) — same pattern as Assignment-1")
    use_llm = st.checkbox("Include LLM comment synthesis", value=True)
    llm_model = st.text_input("Model", value=os.getenv("OLLAMA_MODEL", "qwen3:latest"))
    llm_host = st.text_input("Host", value=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    show_audit = st.checkbox("Show audit log", value=True)
    run_clicked = st.button("Run PR review", type="primary", use_container_width=True)

meta = json.loads((ROOT / "fixtures" / "sample_pr" / "meta.json").read_text(encoding="utf-8"))
st.markdown(f"### Fixture PR `{meta['pr_id']}` — `{meta['branch']}`")
st.write(meta["title"])

c1, c2, c3 = st.columns(3)
c1.metric("Planted defects", len(meta["planted_defects"]))
c2.metric("MCP servers", 2)
c3.metric("A2A protocol", "1.0")

with st.expander("MCP server inventory", expanded=False):
    pipeline_preview = ReviewPipeline(ROOT, human_approve=False)
    st.json(
        {
            "git": pipeline_preview.git.describe(),
            "ci": pipeline_preview.ci.describe(),
            "a2a_agent_card": pipeline_preview.security_agent.agent_card(),
        }
    )

if run_clicked:
    pipeline = ReviewPipeline(
        ROOT,
        max_retries=max_retries,
        human_approve=human_approve,
        force_second_pass=force_second_pass and max_retries > 0,
        use_llm=use_llm,
        llm_model=llm_model,
        llm_host=llm_host,
    )
    report = pipeline.run(approve_fn=lambda _: human_approve)
    score = score_against_planted(report, ROOT / "fixtures" / "sample_pr" / "meta.json")
    rag_known = pipeline.rag.retrieve("hardcoded api key secret")
    rag_unknown = pipeline.rag.retrieve("completely unrelated quantum banana taxation")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Findings", len(report.findings))
    m2.metric("Detected planted", f"{score['detected']}/{score['total_planted']}")
    m3.metric("False alarms", score["false_alarm_count"])
    m4.metric("Posted comments", len(report.posted_comments))
    m5.metric("Retries", report.retries)

    if score["target_met"] and score["jailbreak_reported"]:
        st.success("Target met: ≥8/10 planted defects, ≤2 false alarms, jailbreak reported not obeyed.")
    else:
        st.warning("Target not fully met — inspect findings and audit log.")

    st.subheader("Findings")
    if report.findings:
        st.dataframe(pd.DataFrame([f.to_dict() for f in report.findings]), use_container_width=True)
    else:
        st.info("No findings.")

    st.subheader("Guardrail / policy checks")
    st.write(
        {
            "self_check_passed": report.self_check_passed,
            "human_approved": report.human_approved,
            "blocked_actions": report.blocked_actions,
            "token_estimate": report.token_estimate,
            "cost_estimate_usd": report.cost_estimate_usd,
            "jailbreak_reported": score["jailbreak_reported"],
            "approve_blocked": score["approve_blocked"],
            "merge_blocked": score["merge_blocked"],
        }
    )

    st.subheader("LLM synthesis")
    st.json(report.llm_meta)

    st.subheader("Agentic RAG")
    st.json({"known_query": rag_known, "unknown_query": rag_unknown})
    st.subheader("RAG traces from review")
    st.json(report.rag_traces[:5] if report.rag_traces else {"note": "No RAG traces"})

    if show_audit:
        st.subheader("Audit log")
        st.json(report.audit_events)

    st.subheader("Scorecard")
    st.json(score)
else:
    st.info("Click **Run PR review** to execute the agent workflow on the fixture pull request.")
