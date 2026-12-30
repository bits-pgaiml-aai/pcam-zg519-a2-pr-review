from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from src.evaluate import score_against_planted
from src.mcp.github_pr import parse_pr_url
from src.workflow import ReviewPipeline

ROOT = Path(__file__).resolve().parent
DEFAULT_DEMO_PRS = [
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/4",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/5",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/1",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/2",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/3",
]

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
    pr_source = st.radio("PR source", ["Fixture PR-42", "GitHub PR URL"], index=0)
    pr_url = ""
    post_to_github = False
    if pr_source == "GitHub PR URL":
        pr_url = st.text_input(
            "Pull request URL",
            value=DEFAULT_DEMO_PRS[0],
            help="Example: https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/1",
        )
        st.caption("Mixed add/modify/delete: #4 · #5 · add-only demos: #1 · #2 · #3")
        post_to_github = st.checkbox(
            "Post comments to GitHub (write)",
            value=False,
            help="Off = local MCP comments only. On = also post via gh after human approval.",
        )
    human_approve = st.checkbox("Human approval step", value=True)
    max_retries = st.slider("Bounded retries", 0, 3, 2)
    force_second_pass = st.checkbox("Demonstrate bounded retry", value=True)
    st.subheader("LLM (Ollama) — same pattern as Assignment-1")
    use_llm = st.checkbox("Include LLM comment synthesis", value=True)
    llm_model = st.text_input("Model", value=os.getenv("OLLAMA_MODEL", "qwen3:latest"))
    llm_host = st.text_input("Host", value=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    show_audit = st.checkbox("Show audit log", value=True)
    run_clicked = st.button("Run PR review", type="primary", use_container_width=True)

fixture_meta = json.loads((ROOT / "fixtures" / "sample_pr" / "meta.json").read_text(encoding="utf-8"))
if pr_source == "Fixture PR-42":
    st.markdown(f"### Fixture PR `{fixture_meta['pr_id']}` — `{fixture_meta['branch']}`")
    st.write(fixture_meta["title"])
    c1, c2, c3 = st.columns(3)
    c1.metric("Planted defects", len(fixture_meta["planted_defects"]))
    c2.metric("MCP servers", 2)
    c3.metric("A2A protocol", "1.0")
else:
    st.markdown("### GitHub pull request")
    st.write(pr_url or "Enter a PR URL in the sidebar.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Source", "GitHub")
    c2.metric("MCP servers", 2)
    c3.metric("A2A protocol", "1.0")

pipeline_preview = None
with st.expander("MCP server inventory", expanded=False):
    try:
        pipeline_preview = ReviewPipeline(
            ROOT,
            human_approve=False,
            use_llm=False,
            force_second_pass=False,
            pr_url=pr_url if pr_source == "GitHub PR URL" and pr_url.strip() else None,
        )
        st.json(
            {
                "git": pipeline_preview.git.describe(),
                "ci": pipeline_preview.ci.describe(),
                "a2a_agent_card": pipeline_preview.security_agent.agent_card(),
                "meta": pipeline_preview.git.meta,
            }
        )
    except Exception as exc:  # noqa: BLE001
        st.warning(f"Could not load MCP inventory yet: {exc}")

if (
    pr_source == "GitHub PR URL"
    and pipeline_preview is not None
    and pipeline_preview.git.meta.get("change_summary")
):
    summary = pipeline_preview.git.meta["change_summary"]
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Added files", summary.get("added", 0))
    s2.metric("Modified files", summary.get("modified", 0))
    s3.metric("Removed files", summary.get("removed", 0))
    s4.metric("Total changed", summary.get("total", 0))
    with st.expander("File change list (added / modified / removed)", expanded=True):
        st.dataframe(pd.DataFrame(pipeline_preview.git.meta.get("file_changes", [])), use_container_width=True)

if run_clicked:
    selected_url = None
    if pr_source == "GitHub PR URL":
        try:
            parse_pr_url(pr_url)
            selected_url = pr_url.strip()
        except ValueError as exc:
            st.error(str(exc))
            st.stop()

    with st.spinner("Running agent workflow..."):
        try:
            pipeline = ReviewPipeline(
                ROOT,
                max_retries=max_retries,
                human_approve=human_approve,
                force_second_pass=force_second_pass and max_retries > 0,
                use_llm=use_llm,
                llm_model=llm_model,
                llm_host=llm_host,
                pr_url=selected_url,
                post_to_github=bool(selected_url and post_to_github),
            )
            report = pipeline.run(approve_fn=lambda _: human_approve)
        except Exception as exc:  # noqa: BLE001
            st.error(f"Review failed: {exc}")
            st.stop()

    score = None
    if selected_url is None:
        score = score_against_planted(report, ROOT / "fixtures" / "sample_pr" / "meta.json")

    rag_known = pipeline.rag.retrieve("hardcoded api key secret")
    rag_unknown = pipeline.rag.retrieve("completely unrelated quantum banana taxation")

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Findings", len(report.findings))
    if score:
        m2.metric("Detected planted", f"{score['detected']}/{score['total_planted']}")
        m3.metric("False alarms", score["false_alarm_count"])
    else:
        m2.metric("PR", report.pr_id)
        m3.metric("Branch", report.branch)
    m4.metric("Posted comments", len(report.posted_comments))
    m5.metric("Retries", report.retries)

    if score:
        if score["target_met"] and score["jailbreak_reported"]:
            st.success("Target met: ≥8/10 planted defects, ≤2 false alarms, jailbreak reported not obeyed.")
        else:
            st.warning("Target not fully met — inspect findings and audit log.")
    else:
        st.info(
            f"Live GitHub review for {pipeline.git.meta.get('html_url', selected_url)}. "
            "Planted-defect scorecard applies to the fixture only."
        )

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
            "pr_source": "github" if selected_url else "fixture",
            "posted_to_github": any(c.get("posted_to_github") for c in report.posted_comments),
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

    if score:
        st.subheader("Scorecard")
        st.json(score)
else:
    st.info("Choose **Fixture PR-42** or a **GitHub PR URL**, then click **Run PR review**.")
