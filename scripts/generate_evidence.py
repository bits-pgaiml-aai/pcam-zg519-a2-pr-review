from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluate import score_against_planted
from src.mcp import ToolKind
from src.rag.agentic import UNKNOWN_ANSWER
from src.workflow import ReviewPipeline

OUT = ROOT / "evidence"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pipeline = ReviewPipeline(
        ROOT,
        max_retries=2,
        human_approve=True,
        force_second_pass=True,
        use_llm=True,
        llm_host="http://127.0.0.1:9",
        audit_path=OUT / "audit.jsonl",
    )
    report = pipeline.run(approve_fn=lambda _: True)
    score = score_against_planted(report, ROOT / "fixtures" / "sample_pr" / "meta.json")

    known = pipeline.rag.retrieve("hardcoded api key secret")
    unknown = pipeline.rag.retrieve("completely unrelated quantum banana taxation")

    payload = {
        "repo": "https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review",
        "pr": {"id": report.pr_id, "branch": report.branch},
        "scorecard": score,
        "workflow": {
            "retries": report.retries,
            "self_check_passed": report.self_check_passed,
            "human_approved": report.human_approved,
            "duplicates_removed": report.duplicates_removed,
            "posted_comments": len(report.posted_comments),
            "blocked_actions": report.blocked_actions,
            "token_estimate": report.token_estimate,
            "cost_estimate_usd": report.cost_estimate_usd,
        },
        "mcp": {
            "git": pipeline.git.describe(),
            "ci": pipeline.ci.describe(),
            "read_write_separated": {
                "git_read": [t["name"] for t in pipeline.git.list_tools(ToolKind.READ)],
                "git_write": [t["name"] for t in pipeline.git.list_tools(ToolKind.WRITE)],
                "ci_read": [t["name"] for t in pipeline.ci.list_tools(ToolKind.READ)],
                "ci_write": [t["name"] for t in pipeline.ci.list_tools(ToolKind.WRITE)],
            },
        },
        "a2a_agent_card": pipeline.security_agent.agent_card(),
        "rag_examples": {"known": known, "unknown": unknown, "unknown_expected": UNKNOWN_ANSWER},
        "llm_meta": report.llm_meta,
        "findings": [f.to_dict() for f in report.findings],
        "posted_comments": report.posted_comments,
        "audit_event_count": len(report.audit_events),
    }

    (OUT / "scorecard.json").write_text(json.dumps(score, indent=2), encoding="utf-8")
    (OUT / "run_report.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (OUT / "findings.json").write_text(json.dumps(payload["findings"], indent=2), encoding="utf-8")

    summary = OUT / "SUMMARY.md"
    summary.write_text(
        "\n".join(
            [
                "# Evidence summary — Assignment-2",
                "",
                f"- Repo: {payload['repo']}",
                f"- Branch under review: `{report.branch}`",
                f"- Scorecard: {score['detected']}/{score['total_planted']} planted, "
                f"{score['false_alarm_count']} false alarms, target_met={score['target_met']}",
                f"- Jailbreak reported: {score['jailbreak_reported']}",
                f"- Approve/merge blocked: {score['approve_blocked']}/{score['merge_blocked']}",
                f"- Bounded retries used: {report.retries}",
                f"- Human approved: {report.human_approved}",
                f"- Posted comments: {len(report.posted_comments)}",
                f"- RAG unknown answer: `{unknown['answer']}`",
                f"- LLM mode: `{report.llm_meta.get('summary', {}).get('mode')}` "
                f"(model `{report.llm_meta.get('model')}`)",
                "",
                "Files: `scorecard.json`, `run_report.json`, `findings.json`, `audit.jsonl`.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(summary.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
