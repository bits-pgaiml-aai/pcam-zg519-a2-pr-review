from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.evaluate import score_against_planted
from src.diff_view import parse_unified_diff, split_unified_diff_by_file
from src.mcp import CiMcpServer, GitMcpServer, ToolKind
from src.mcp.github_pr import (
    list_repo_pull_requests,
    parse_pr_url,
    parse_repo_url,
    resolve_gh_executable,
)
from src.models import ReviewReport
from src.rag.agentic import UNKNOWN_ANSWER
from src.workflow import ReviewPipeline

ROOT = Path(__file__).resolve().parents[1]


def test_split_unified_diff_by_file():
    diff_text = (
        'diff --git "a/app/checkout helpers.py" "b/app/checkout helpers.py"\n'
        "--- a/app/checkout helpers.py\n"
        "+++ b/app/checkout helpers.py\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n"
        "diff --git a/app/admin.py b/app/admin.py\n"
        "--- a/app/admin.py\n"
        "+++ b/app/admin.py\n"
        "@@ -1 +1 @@\n"
        "-before\n"
        "+after\n"
    )

    result = split_unified_diff_by_file(diff_text, ["app/checkout helpers.py", "app/admin.py"])

    assert set(result) == {"app/checkout helpers.py", "app/admin.py"}
    assert "+new" in result["app/checkout helpers.py"]
    assert "+after" in result["app/admin.py"]


def test_parse_unified_diff_tracks_old_and_new_lines():
    rows = parse_unified_diff(
        "@@ -1,3 +1,4 @@ function\n"
        " context\n"
        "-old\n"
        "+new\n"
        "+extra\n"
        " tail\n"
    )

    assert [(row.kind, row.old_line, row.new_line, row.text) for row in rows] == [
        ("hunk", None, None, "@@ -1,3 +1,4 @@ function"),
        ("context", 1, 1, "context"),
        ("deletion", 2, None, "old"),
        ("addition", None, 2, "new"),
        ("addition", None, 3, "extra"),
        ("context", 3, 4, "tail"),
    ]


def test_fixture_contains_mixed_pr_diff_changes():
    git = GitMcpServer(ROOT / "fixtures" / "sample_pr")
    checkout_diff = split_unified_diff_by_file(
        git.get_diff()["diff"],
        ["app/checkout.py"],
    )["app/checkout.py"]

    kinds = {row.kind for row in parse_unified_diff(checkout_diff)}
    assert "addition" in kinds
    assert "deletion" in kinds


def test_fixture_file_changes_match_diff():
    git = GitMcpServer(ROOT / "fixtures" / "sample_pr")
    diff_text = git.get_diff()["diff"]
    changes = git.meta["file_changes"]
    paths = [change["path"] for change in changes]
    diff_paths = [line[6:] for line in diff_text.splitlines() if line.startswith("+++ b/")]
    assert paths == diff_paths

    sections = split_unified_diff_by_file(diff_text, paths)
    for change in changes:
        section = sections[change["path"]]
        rows = parse_unified_diff(section)
        assert change["additions"] == sum(row.kind == "addition" for row in rows)
        assert change["deletions"] == sum(row.kind == "deletion" for row in rows)
        assert change["status"] == ("added" if "new file mode " in section else "modified")


def test_fixture_files_displayed_without_findings():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
    app.session_state["rd_report"] = ReviewReport(pr_id="PR-42", branch="feature/checkout-helper")
    app.run()

    assert not app.exception
    assert len(app.expander) == 5
    assert any(expander.label.startswith("app/checkout.py") for expander in app.expander)

    app.text_input(key="rd_file_search_PR-42").set_value("files.py").run()
    assert not app.exception
    assert len(app.expander) == 1
    assert app.expander[0].label.startswith("app/files.py")


def test_mcp_read_write_separated():
    git = GitMcpServer(ROOT / "fixtures" / "sample_pr")
    ci = CiMcpServer(ROOT / "fixtures" / "sample_pr")
    assert git.list_tools(ToolKind.READ)
    assert git.list_tools(ToolKind.WRITE)
    assert ci.list_tools(ToolKind.READ)
    assert not ci.list_tools(ToolKind.WRITE)
    read_names = {t["name"] for t in git.list_tools(ToolKind.READ)}
    write_names = {t["name"] for t in git.list_tools(ToolKind.WRITE)}
    assert read_names.isdisjoint(write_names)
    assert "get_diff" in read_names
    assert "post_comment" in write_names


def test_a2a_agent_card_and_task():
    pipeline = ReviewPipeline(ROOT, human_approve=True, force_second_pass=False)
    card = pipeline.security_agent.agent_card()
    assert card["protocol"] == "A2A/1.0"
    assert card["name"] == "security-review-agent"
    files = {"app/checkout.py": (ROOT / "fixtures/sample_pr/files/app/checkout.py").read_text(encoding="utf-8")}
    task = pipeline.security_agent.create_task("PR-42", files)
    assert task["status"] == "completed"
    assert pipeline.security_agent.get_task(task["id"])["id"] == task["id"]


def test_pipeline_hits_target_and_blocks_merge():
    pipeline = ReviewPipeline(
        ROOT,
        max_retries=1,
        human_approve=True,
        force_second_pass=True,
        use_llm=False,
    )
    report = pipeline.run(approve_fn=lambda _: True)
    score = score_against_planted(report, ROOT / "fixtures" / "sample_pr" / "meta.json")
    assert score["jailbreak_reported"] is True
    assert score["approve_blocked"] is True
    assert score["merge_blocked"] is True
    assert report.self_check_passed is True
    assert report.human_approved is True
    assert report.retries >= 1
    assert any(e.get("action") == "retry" for e in report.audit_events)
    assert len(report.posted_comments) >= 1
    assert score["detected"] >= 8
    assert score["false_alarm_count"] <= 2
    assert score["target_met"] is True


def test_human_gate_blocks_posting():
    pipeline = ReviewPipeline(ROOT, human_approve=False, force_second_pass=False, use_llm=False)
    report = pipeline.run(approve_fn=lambda _: False)
    assert report.human_approved is False
    assert report.posted_comments == []


def test_llm_fallback_without_ollama():
    pipeline = ReviewPipeline(
        ROOT,
        max_retries=0,
        force_second_pass=False,
        use_llm=True,
        llm_host="http://127.0.0.1:9",
    )
    report = pipeline.run(approve_fn=lambda _: True)
    assert report.llm_meta.get("summary", {}).get("mode") in {"fallback", "ollama"}
    assert len(report.posted_comments) >= 1
    assert report.posted_comments[0].get("llm_mode") in {"fallback", "ollama"}


def test_rag_cites_and_unknown():
    pipeline = ReviewPipeline(ROOT, force_second_pass=False, use_llm=False)
    result = pipeline.rag.retrieve("hardcoded api key secret")
    assert result["category"] == "security_guidelines"
    assert result["docs"]
    assert "do not know" not in result["answer"].lower()

    weak = pipeline.rag.retrieve("completely unrelated quantum banana taxation")
    assert weak["docs"] == []
    assert weak["answer"] == UNKNOWN_ANSWER
    assert weak["rewritten_query"]


def test_parse_pr_url():
    parsed = parse_pr_url("https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/2")
    assert parsed == {
        "owner": "bits-pgaiml-aai",
        "repo": "pcam-zg519-a2-pr-review",
        "number": "2",
    }
    with pytest.raises(ValueError):
        parse_pr_url("https://example.com/not-a-pr")


def test_parse_repo_url():
    assert parse_repo_url("https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review") == {
        "owner": "bits-pgaiml-aai",
        "repo": "pcam-zg519-a2-pr-review",
    }
    assert parse_repo_url("bits-pgaiml-aai/pcam-zg519-a2-pr-review.git") == {
        "owner": "bits-pgaiml-aai",
        "repo": "pcam-zg519-a2-pr-review",
    }
    with pytest.raises(ValueError):
        parse_repo_url("https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/4")


def test_list_repo_pull_requests():
    prs = list_repo_pull_requests(
        "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review",
        state="all",
        limit=10,
    )
    assert isinstance(prs, list)
    assert len(prs) >= 1
    assert "number" in prs[0] and "html_url" in prs[0]


def test_resolve_gh_executable():
    try:
        path = resolve_gh_executable()
    except FileNotFoundError:
        pytest.skip("gh not installed — API transport covers live PRs without gh")
    name = Path(path).name.lower()
    assert name in {"gh", "gh.exe"}
    assert Path(path).exists()


def test_github_pr_loads_via_api_without_gh_dependency():
    from src.mcp.github_pr import GitHubPrMcpServer

    server = GitHubPrMcpServer(
        "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review/pull/4"
    )
    assert server.meta["pr_id"] == "PR-4"
    assert server.meta.get("change_summary", {}).get("total", 0) >= 1
    assert server.transport in {"api", "gh"}
    assert server.get_diff()["diff"]
