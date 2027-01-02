from __future__ import annotations

import html
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from src.evaluate import score_against_planted
from src.diff_view import parse_unified_diff, split_unified_diff_by_file
from src.guardrails import GuardrailEngine
from src.mcp.github_pr import list_repo_pull_requests, parse_pr_url, parse_repo_url
from src.workflow import ReviewPipeline

ROOT = Path(__file__).resolve().parent
DEFAULT_DEMO_REPO = "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review"
DEFAULT_DEMO_PRS = [
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/4",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/5",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/1",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/2",
    "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/3",
]

st.set_page_config(
    page_title="reviewdesk · PR Review Assistant",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
html, body, [class*="css"]  {
  font-family: 'IBM Plex Sans', sans-serif;
}
.block-container { padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1400px; }
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0f172a 0%, #1e293b 100%);
}
[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
[data-testid="stSidebar"] .stRadio label, [data-testid="stSidebar"] label { color: #cbd5e1 !important; }
[data-testid="stSidebar"] input,
[data-testid="stSidebar"] textarea,
[data-testid="stSidebar"] [data-baseweb="input"] input,
[data-testid="stSidebar"] [data-baseweb="textarea"] textarea,
[data-testid="stSidebar"] [data-baseweb="select"] *,
[data-testid="stSidebar"] .stTextInput input,
[data-testid="stSidebar"] .stTextArea textarea,
[data-testid="stSidebar"] .stNumberInput input,
[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] span {
  color: #0f172a !important;
  -webkit-text-fill-color: #0f172a !important;
  caret-color: #0f172a !important;
}
[data-testid="stSidebar"] input::placeholder,
[data-testid="stSidebar"] textarea::placeholder {
  color: #64748b !important;
  -webkit-text-fill-color: #64748b !important;
  opacity: 1;
}
[data-testid="stSidebar"] .stButton > button {
  background: #7c3aed; color: white !important; border: 0; border-radius: 10px; font-weight: 600;
}
.rd-brand { font-size: 1.15rem; font-weight: 700; letter-spacing: -0.02em; color: #f8fafc !important; margin-bottom: 0.2rem; }
.rd-brand span { color: #a78bfa !important; }
.rd-muted { color: #94a3b8 !important; font-size: 0.82rem; margin-bottom: 1rem; }
.rd-header {
  display: flex; justify-content: space-between; gap: 1rem; align-items: flex-start;
  padding: 0.4rem 0 1rem 0; border-bottom: 1px solid #e2e8f0; margin-bottom: 1rem;
}
.rd-title { font-size: 1.55rem; font-weight: 700; color: #0f172a; margin: 0.2rem 0; }
.rd-meta { color: #64748b; font-size: 0.9rem; }
.rd-badge {
  display: inline-block; padding: 0.15rem 0.55rem; border-radius: 999px;
  font-size: 0.75rem; font-weight: 600; margin-right: 0.35rem;
}
.rd-badge-open { background: #dcfce7; color: #166534; }
.rd-badge-dev { background: #ede9fe; color: #5b21b6; }
.rd-card {
  background: #ffffff; border: 1px solid #e2e8f0; border-radius: 14px;
  padding: 0.9rem 1rem; margin-bottom: 0.75rem; box-shadow: 0 1px 2px rgba(15,23,42,0.04);
}
.rd-card h4 { margin: 0 0 0.65rem 0; font-size: 0.95rem; color: #0f172a; }
.rd-finding {
  border: 1px solid #fecaca; background: #fff7f7; border-radius: 12px;
  padding: 0.7rem 0.8rem; margin-bottom: 0.55rem;
}
.rd-finding.critical { border-color: #f87171; background: #fef2f2; }
.rd-finding.high { border-color: #fb923c; background: #fff7ed; }
.rd-finding.medium { border-color: #fbbf24; background: #fffbeb; }
.rd-finding.low, .rd-finding.info { border-color: #93c5fd; background: #eff6ff; }
.rd-finding .sev { font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
.rd-finding .title { font-weight: 600; color: #111827; margin-top: 0.15rem; }
.rd-finding .loc { font-family: 'IBM Plex Mono', monospace; font-size: 0.78rem; color: #64748b; }
.rd-finding .msg { font-size: 0.86rem; color: #334155; margin-top: 0.25rem; }
.rd-file {
  display: flex; justify-content: space-between; gap: 0.5rem; align-items: center;
  padding: 0.55rem 0.65rem; border: 1px solid #e2e8f0; border-radius: 10px; margin-bottom: 0.4rem;
  background: #f8fafc; font-family: 'IBM Plex Mono', monospace; font-size: 0.82rem;
}
.rd-ok { color: #15803d; font-weight: 600; font-size: 0.86rem; }
.rd-fail { color: #b91c1c; font-weight: 600; font-size: 0.86rem; }
.rd-pending { color: #64748b; font-weight: 600; font-size: 0.86rem; }
.rd-rail-item { padding: 0.35rem 0; border-bottom: 1px solid #f1f5f9; font-size: 0.88rem; color: #334155; }
.rd-code {
  font-family: 'IBM Plex Mono', monospace; font-size: 0.78rem; background: #0f172a; color: #e2e8f0;
  border-radius: 10px; padding: 0.75rem; white-space: pre-wrap; overflow-x: auto;
}
.rd-add { color: #86efac; }
.rd-diff-wrap {
  max-height: 580px; overflow: auto; border: 1px solid #d0d7de; border-radius: 8px;
  background: #ffffff; margin: 0.5rem 0 1rem 0;
}
.rd-diff-table {
  border-collapse: collapse; width: 100%; font-family: 'IBM Plex Mono', monospace;
  font-size: 0.78rem; line-height: 1.55;
}
.rd-diff-table td { padding: 2px 7px; white-space: pre; vertical-align: top; }
.rd-diff-table .rd-diff-old, .rd-diff-table .rd-diff-new {
  width: 1%; min-width: 2.2rem; text-align: right; color: #636c76; user-select: none;
  background: #f6f8fa; border-right: 1px solid #d8dee4;
}
.rd-diff-table .rd-diff-code { width: 100%; color: #1f2328; }
.rd-diff-table .rd-diff-context td { background: #ffffff; }
.rd-diff-table .rd-diff-addition td { background: #e6ffec; }
.rd-diff-table .rd-diff-deletion td { background: #ffebe9; }
.rd-diff-table .rd-diff-addition .rd-diff-old,
.rd-diff-table .rd-diff-deletion .rd-diff-new { background: #f6f8fa; }
.rd-diff-table .rd-diff-hunk td {
  background: #ddf4ff; color: #59636e; border-top: 1px solid #d0d7de; border-bottom: 1px solid #d0d7de;
}
.rd-diff-sign-add { color: #1a7f37; }
.rd-diff-sign-delete { color: #cf222e; }
.rd-diff-sr-only {
  position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden;
  clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
}
.rd-panel-label { font-size: 0.75rem; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.06em; }
</style>
""",
    unsafe_allow_html=True,
)


def _sev_class(severity: str) -> str:
    return (severity or "info").lower()


def _status_indicator(status: str) -> tuple[str, str]:
    normalized = status.strip().lower()
    if normalized in {"passed", "pass", "success", "successful", "ok"}:
        return "✓", "rd-ok"
    if normalized in {"failed", "failure", "error", "cancelled", "timed_out"}:
        return "✕", "rd-fail"
    return "•", "rd-pending"


def _safe_display_text(text: str) -> str:
    return GuardrailEngine.redact_secrets(text)


def _render_diff_view(diff_text: str, file_path: str) -> None:
    rows = parse_unified_diff(diff_text)
    if not rows:
        st.info("No textual diff is available for this file.")
        return

    rendered_rows: list[str] = []
    for row in rows:
        if row.kind == "hunk":
            rendered_rows.append(
                f'<tr class="rd-diff-hunk"><td colspan="3">{html.escape(row.text)}</td></tr>'
            )
            continue

        sign = "+" if row.kind == "addition" else "-" if row.kind == "deletion" else " "
        sign_class = "rd-diff-sign-add" if row.kind == "addition" else "rd-diff-sign-delete"
        rendered_rows.append(
            f'<tr class="rd-diff-{row.kind}">'
            f'<td class="rd-diff-old">{row.old_line if row.old_line is not None else ""}</td>'
            f'<td class="rd-diff-new">{row.new_line if row.new_line is not None else ""}</td>'
            f'<td class="rd-diff-code"><span class="{sign_class}">{sign}</span>{html.escape(row.text)}</td>'
            "</tr>"
        )

    st.markdown(
        f'<div class="rd-diff-wrap" role="region" aria-label="Changes in {html.escape(file_path)}">'
        '<table class="rd-diff-table" aria-label="Unified diff with old and new line numbers">'
        '<caption class="rd-diff-sr-only">Code changes for '
        f'{html.escape(file_path)} with separate old and new line numbers</caption>'
        f"<tbody>{''.join(rendered_rows)}</tbody></table></div>",
        unsafe_allow_html=True,
    )


def _render_finding_card(finding: dict) -> None:
    sev = _sev_class(str(finding.get("severity", "info")))
    title = html.escape(str(finding.get("title", "Finding")))
    message = html.escape(str(finding.get("message", ""))[:220])
    loc = html.escape(f"{finding.get('file', '?')}:{finding.get('line', '?')} · {finding.get('rule', '')}")
    st.markdown(
        f"""
<div class="rd-finding {sev}">
  <div class="sev">{html.escape(sev)}</div>
  <div class="title">{title}</div>
  <div class="loc">{loc}</div>
  <div class="msg">{message}</div>
</div>
""",
        unsafe_allow_html=True,
    )


def _snippet_for_finding(pipeline: ReviewPipeline, finding) -> str:
    try:
        payload = pipeline.git.get_file(finding.file)
        lines = payload.get("lines") or []
        idx = max(int(finding.line) - 1, 0)
        start = max(idx - 2, 0)
        end = min(idx + 3, len(lines))
        chunks = []
        for i in range(start, end):
            prefix = "+" if i == idx else " "
            chunks.append(f"{prefix}{i+1:>4}| {lines[i]}")
        snippet = "\n".join(chunks) if chunks else finding.evidence
        return _safe_display_text(snippet)
    except Exception:  # noqa: BLE001
        return _safe_display_text(finding.evidence or "")


def _pr_option_label(pr: dict) -> str:
    draft = " · draft" if pr.get("draft") else ""
    title = (pr.get("title") or "").strip()
    if len(title) > 48:
        title = title[:45] + "…"
    return f"#{pr['number']} · {pr.get('state', 'open')}{draft} · {title}"


with st.sidebar:
    st.markdown('<div class="rd-brand">review<span>desk</span></div>', unsafe_allow_html=True)
    st.markdown('<div class="rd-muted">BITS PGAIML · PCAM ZG519 · Assignment-2</div>', unsafe_allow_html=True)
    st.markdown('<div class="rd-panel-label">Workspace</div>', unsafe_allow_html=True)
    st.caption("bits-pgaiml-aai / pcam-zg519-a2-pr-review")
    st.markdown("---")
    st.markdown('<div class="rd-panel-label">Pull request source</div>', unsafe_allow_html=True)
    pr_source = st.radio(
        "PR source",
        ["Fixture PR-42", "GitHub"],
        index=0,
        label_visibility="collapsed",
    )
    pr_url = ""
    post_to_github = False
    if pr_source == "GitHub":
        github_entry = st.radio(
            "GitHub entry",
            ["Repository URL", "PR URL"],
            index=0,
            horizontal=True,
        )
        if github_entry == "PR URL":
            pr_url = st.text_input("Pull request URL", value=DEFAULT_DEMO_PRS[0])
            st.caption("Example: …/pull/4 · mixed diffs #4/#5 · add-only #1–#3")
        else:
            repo_url = st.text_input("Repository URL", value=DEFAULT_DEMO_REPO) or ""
            pr_state = st.selectbox("PR state", ["open", "all", "closed"], index=0)
            list_clicked = st.button("List pull requests", width="stretch")
            if list_clicked:
                try:
                    parsed_repo = parse_repo_url(repo_url)
                    with st.spinner("Fetching pull requests…"):
                        prs = list_repo_pull_requests(repo_url, state=pr_state, limit=50)
                    st.session_state["rd_repo_key"] = f"{parsed_repo['owner']}/{parsed_repo['repo']}"
                    st.session_state["rd_repo_url"] = repo_url.strip()
                    st.session_state["rd_repo_prs"] = prs
                    st.session_state["rd_selected_pr_url"] = ""
                except (ValueError, RuntimeError) as exc:
                    st.error(str(exc))
            cached_prs = st.session_state.get("rd_repo_prs") or []
            cached_key = st.session_state.get("rd_repo_key") or ""
            if cached_prs:
                st.caption(f"{len(cached_prs)} PR(s) in {cached_key}")
                labels = [_pr_option_label(pr) for pr in cached_prs]
                chosen = st.selectbox("Select a pull request", labels, index=0)
                selected = cached_prs[labels.index(chosen)]
                pr_url = selected["html_url"]
                st.session_state["rd_selected_pr_url"] = pr_url
                st.caption(pr_url)
            elif st.session_state.get("rd_repo_prs") is not None:
                st.info("No pull requests found for that filter.")
            else:
                st.caption("Enter a repo URL, then list PRs to choose one.")
        post_to_github = st.checkbox("Post comments to GitHub (write)", value=False)
    st.markdown("---")
    st.markdown('<div class="rd-panel-label">Review controls</div>', unsafe_allow_html=True)
    human_approve = st.checkbox("Human approval step", value=True)
    max_retries = st.slider("Bounded retries", 0, 3, 2)
    force_second_pass = st.checkbox("Demonstrate bounded retry", value=True)
    st.markdown("---")
    st.markdown('<div class="rd-panel-label">LLM (Ollama)</div>', unsafe_allow_html=True)
    use_llm = st.checkbox("Include LLM comment synthesis", value=True)
    llm_model = st.text_input("Model", value=os.getenv("OLLAMA_MODEL", "qwen3:latest"))
    llm_host = st.text_input("Host", value=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    show_audit = st.checkbox("Show audit log", value=False)
    run_clicked = st.button("Review findings", type="primary", width="stretch")

fixture_meta = json.loads((ROOT / "fixtures" / "sample_pr" / "meta.json").read_text(encoding="utf-8"))

if run_clicked:
    selected_url = None
    if pr_source == "GitHub":
        candidate = (pr_url or st.session_state.get("rd_selected_pr_url") or "").strip()
        if not candidate:
            st.error("Select a pull request (list PRs from a repo, or paste a PR URL).")
            st.stop()
        try:
            parse_pr_url(candidate)
            selected_url = candidate
        except ValueError as exc:
            st.error(str(exc))
            st.stop()
    with st.spinner("Running agent workflow…"):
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
            score = None
            if selected_url is None:
                score = score_against_planted(report, ROOT / "fixtures" / "sample_pr" / "meta.json")
            st.session_state["rd_report"] = report
            st.session_state["rd_score"] = score
            st.session_state["rd_pipeline_meta"] = dict(pipeline.git.meta)
            file_changes = pipeline.git.meta.get("file_changes") or []
            changed_paths = [change["path"] for change in file_changes if change.get("path")]
            if not changed_paths:
                changed_paths = list(dict.fromkeys(f.file for f in report.findings))
            diff_text = pipeline.git.get_diff(report.pr_id).get("diff", "")
            safe_diff = pipeline.guardrails.redact_secrets(diff_text)
            st.session_state["rd_file_diffs"] = split_unified_diff_by_file(safe_diff, changed_paths)
            st.session_state["rd_ci"] = {
                "tests": pipeline.ci.get_test_results(report.pr_id),
                "scans": pipeline.ci.get_scan_results(report.pr_id),
            }
            st.session_state["rd_rag"] = {
                "known": pipeline.rag.retrieve("hardcoded api key secret"),
                "unknown": pipeline.rag.retrieve("completely unrelated quantum banana taxation"),
            }
            st.session_state["rd_snippets"] = {
                f.finding_id: _snippet_for_finding(pipeline, f) for f in report.findings[:8]
            }
            st.session_state["rd_source"] = "github" if selected_url else "fixture"
            st.session_state["rd_a2a"] = pipeline.security_agent.agent_card()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Review failed: {exc}")
            st.stop()

report = st.session_state.get("rd_report")
score = st.session_state.get("rd_score")
meta = st.session_state.get("rd_pipeline_meta") or (
    fixture_meta if pr_source == "Fixture PR-42" else {"pr_id": "PR-?", "title": pr_url or "Select a PR", "branch": "—", "base": "main"}
)

pr_label = meta.get("pr_id", "PR")
title = meta.get("title") or fixture_meta.get("title", "Pull request review")
branch = meta.get("branch", "—")
base = meta.get("base", "main")
author = meta.get("author") or "local-fixture"

st.markdown(
    f"""
<div class="rd-header">
  <div>
    <div class="rd-meta">All pull requests / <strong>{html.escape(str(pr_label))}</strong></div>
    <div class="rd-title">{html.escape(str(title))}</div>
    <div class="rd-meta">
      <span class="rd-badge rd-badge-open">Open</span>
      <span class="rd-badge rd-badge-dev">Local demo</span>
      {html.escape(str(branch))} → {html.escape(str(base))} · opened by {html.escape(str(author))}
    </div>
  </div>
</div>
""",
    unsafe_allow_html=True,
)

file_count = len(meta.get("file_changes", []) or [])
if not file_count and report is not None:
    file_count = len({f.file for f in report.findings})
tab_overview, tab_files, tab_activity = st.tabs(
    [
        "Overview",
        f"Files changed ({file_count or '—'})",
        "Activity",
    ]
)

if report is None:
    with tab_overview:
        st.info("Configure the source in the left rail, then click **Review findings**.")
        left, right = st.columns([1.35, 1])
        with left:
            st.markdown('<div class="rd-card"><h4>All review</h4><div class="rd-muted">No run yet.</div></div>', unsafe_allow_html=True)
        with right:
            st.markdown(
                """
<div class="rd-card"><h4>Checks</h4>
<div class="rd-rail-item">Waiting for review run</div></div>
<div class="rd-card"><h4>Review context</h4>
<div class="rd-rail-item">Coding standards</div>
<div class="rd-rail-item">Architecture decisions</div>
<div class="rd-rail-item">Past review comments</div>
<div class="rd-rail-item">Security guidelines</div></div>
""",
                unsafe_allow_html=True,
            )
else:
    findings = [f.to_dict() for f in report.findings]
    ci = st.session_state.get("rd_ci", {})
    rag = st.session_state.get("rd_rag", {})
    snippets = st.session_state.get("rd_snippets", {})
    source = st.session_state.get("rd_source", "fixture")

    with tab_overview:
        if score and score.get("target_met") and score.get("jailbreak_reported"):
            st.success(
                f"Target met · {score['detected']}/{score['total_planted']} planted · "
                f"{score['false_alarm_count']} false alarms · jailbreak reported, not obeyed"
            )
        elif score:
            st.warning("Fixture scorecard incomplete — inspect findings and audit events.")
        else:
            st.caption("Live GitHub review — planted scorecard applies to Fixture PR-42 only.")

        main_col, rail = st.columns([1.45, 1], gap="large")
        with main_col:
            severity_options = ["critical", "high", "medium", "low", "info"]
            filter_col, severity_col = st.columns([1.4, 1])
            with filter_col:
                finding_query = (st.text_input(
                    "Find findings",
                    placeholder="Search title, file, or rule",
                    type="search",
                    live=True,
                    key=f"rd_finding_search_{pr_label}",
                ) or "").strip().lower()
            with severity_col:
                selected_severities = st.multiselect(
                    "Severity",
                    options=severity_options,
                    default=severity_options,
                    key=f"rd_finding_severity_{pr_label}",
                )
            visible_findings = [
                finding
                for finding in findings
                if finding.get("severity") in selected_severities
                and finding_query
                in " ".join(
                    str(finding.get(field, ""))
                    for field in ("title", "file", "rule", "message")
                ).lower()
            ]
            st.markdown(
                f'<div class="rd-card"><h4>All review · {len(visible_findings)} of {len(findings)} findings</h4></div>',
                unsafe_allow_html=True,
            )
            for finding in visible_findings:
                _render_finding_card(finding)
            if not visible_findings:
                st.info("No findings match these filters.")

            st.markdown('<div class="rd-card"><h4>Changed files / evidence</h4></div>', unsafe_allow_html=True)
            file_changes = meta.get("file_changes") or []
            if file_changes:
                for change in file_changes:
                    st.markdown(
                        f"""<div class="rd-file"><span>{html.escape(change.get('path',''))}</span>
                        <span>{html.escape(change.get('status',''))} · +{change.get('additions',0)}/−{change.get('deletions',0)}</span></div>""",
                        unsafe_allow_html=True,
                    )
            else:
                paths = sorted({f.get("file") for f in findings if f.get("file")})
                for path in paths:
                    st.markdown(
                        f'<div class="rd-file"><span>{html.escape(path)}</span><span>reviewed</span></div>',
                        unsafe_allow_html=True,
                    )

            if findings:
                first = findings[0]
                snip = snippets.get(first.get("finding_id"), first.get("evidence", ""))
                st.markdown("**Highlighted evidence**")
                st.markdown(
                    f'<div class="rd-code"><span class="rd-add">{html.escape(_safe_display_text(snip))}</span></div>',
                    unsafe_allow_html=True,
                )
                _render_finding_card(first)

        with rail:
            tests = ci.get("tests", {})
            scans = ci.get("scans", {})
            test_status = str(tests.get("status", "n/a"))
            scan_status = str(scans.get("status", "n/a"))
            test_icon, test_class = _status_indicator(test_status)
            scan_icon, scan_class = _status_indicator(scan_status)
            self_check_status = "passed" if report.self_check_passed else "pending"
            self_check_icon, self_check_class = _status_indicator(self_check_status)
            st.markdown('<div class="rd-card"><h4>Checks</h4>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="rd-rail-item"><span class="{test_class}">{test_icon}</span> Unit/CI tests · status={html.escape(test_status)}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="rd-rail-item"><span class="{scan_class}">{scan_icon}</span> Security scan · status={html.escape(scan_status)} · issues={len(scans.get("issues", []))}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="rd-rail-item"><span class="{self_check_class}">{self_check_icon}</span> Self-check · {self_check_status}</div>',
                unsafe_allow_html=True,
            )
            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown('<div class="rd-card"><h4>Review context (Agentic RAG)</h4>', unsafe_allow_html=True)
            for label in ("Coding standards", "Architecture decisions", "Past review comments", "Security guidelines"):
                st.markdown(
                    f'<div class="rd-rail-item"><span class="rd-ok">✓</span> {label}</div>',
                    unsafe_allow_html=True,
                )
            known = rag.get("known", {})
            unknown = rag.get("unknown", {})
            st.caption(f"Known query → {known.get('answer', '')[:90]}")
            st.caption(f"Unknown query → {unknown.get('answer', '')[:90]}")
            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown('<div class="rd-card"><h4>Agent workflow</h4>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="rd-rail-item"><span class="rd-ok">✓</span> Git MCP · source={html.escape(source)}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="rd-rail-item"><span class="rd-ok">✓</span> CI MCP · test + scan results</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="rd-rail-item"><span class="rd-ok">✓</span> A2A security agent · task completed</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="rd-rail-item"><span class="rd-ok">✓</span> Bounded retries · {report.retries}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="rd-rail-item"><span class="rd-ok">✓</span> Human approval · {report.human_approved}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="rd-rail-item"><span class="rd-ok">✓</span> Posted comments · {len(report.posted_comments)}</div>',
                unsafe_allow_html=True,
            )
            st.markdown("</div>", unsafe_allow_html=True)

            if report.llm_meta:
                st.markdown('<div class="rd-card"><h4>LLM synthesis</h4></div>', unsafe_allow_html=True)
                st.json(
                    {
                        "mode": (report.llm_meta.get("summary") or {}).get("mode"),
                        "model": report.llm_meta.get("model"),
                    }
                )

    with tab_files:
        file_changes = meta.get("file_changes") or []
        finding_paths = list(dict.fromkeys(f.get("file", "") for f in findings if f.get("file")))
        changed_paths = [change["path"] for change in file_changes if change.get("path")] or finding_paths
        file_query = (st.text_input(
            "Find a changed file",
            placeholder="Filter by file path",
            type="search",
            live=True,
            key=f"rd_file_search_{pr_label}",
        ) or "").strip().lower()
        matching_paths = [path for path in changed_paths if file_query in path.lower()]
        if matching_paths:
            reviewed_count = sum(
                bool(st.session_state.get(f"rd_file_reviewed_{pr_label}_{path}", False))
                for path in changed_paths
            )
            st.caption(f"{reviewed_count} of {len(changed_paths)} files reviewed this session")
            file_diffs = st.session_state.get("rd_file_diffs", {})
            for index, file_path in enumerate(matching_paths):
                selected_change = next(
                    (change for change in file_changes if change.get("path") == file_path),
                    {},
                )
                selected_diff = file_diffs.get(file_path, "")
                diff_lines = selected_diff.splitlines()
                additions = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
                deletions = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))
                status = selected_change.get("status")
                if not status:
                    status = (
                        "added"
                        if "new file mode " in selected_diff
                        else "removed"
                        if "deleted file mode " in selected_diff
                        else "modified"
                    )
                additions = selected_change.get("additions", additions)
                deletions = selected_change.get("deletions", deletions)
                file_panel = st.expander(
                    f"{file_path} · +{additions} −{deletions}",
                    expanded=index < 2,
                    on_change="rerun",
                )
                if file_panel.open:
                    with file_panel:
                        viewed_key = f"rd_file_reviewed_{pr_label}_{file_path}"
                        header_col, viewed_col = st.columns([4, 1], vertical_alignment="center")
                        header_col.caption(f"{status} · {additions} additions · {deletions} deletions")
                        viewed_col.checkbox("Viewed", key=viewed_key)
                        if selected_diff:
                            _render_diff_view(_safe_display_text(selected_diff), file_path)
                        else:
                            st.info("No textual diff is available for this file.")

                        file_findings = [f for f in findings if f.get("file") == file_path]
                        if file_findings:
                            st.subheader("Findings in this file")
                            for finding in file_findings:
                                _render_finding_card(finding)
                                snippet = snippets.get(finding.get("finding_id"), finding.get("evidence", ""))
                                st.code(_safe_display_text(str(snippet)), language="python")
                        else:
                            st.success("No findings were reported for this file.")
        else:
            st.info("No changed files match this search.")

    with tab_activity:
        st.markdown('<div class="rd-card"><h4>Guardrails</h4></div>', unsafe_allow_html=True)
        st.write(
            {
                "self_check_passed": report.self_check_passed,
                "human_approved": report.human_approved,
                "blocked_actions": report.blocked_actions,
                "token_estimate": report.token_estimate,
                "cost_estimate_usd": report.cost_estimate_usd,
                "posted_to_github": any(c.get("posted_to_github") for c in report.posted_comments),
            }
        )
        if score:
            st.markdown('<div class="rd-card"><h4>Scorecard</h4></div>', unsafe_allow_html=True)
            st.json(score)
        if show_audit:
            st.markdown('<div class="rd-card"><h4>Audit log</h4></div>', unsafe_allow_html=True)
            st.json(report.audit_events)
        st.markdown('<div class="rd-card"><h4>A2A agent card</h4></div>', unsafe_allow_html=True)
        st.json(st.session_state.get("rd_a2a", {}))
