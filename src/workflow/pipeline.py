from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from src.a2a.security_agent import SecurityReviewAgent
from src.agents.llm_reviewer import LlmReviewer
from src.agents.review_agent import ReviewAgent
from src.guardrails import AuditLog, GuardrailEngine
from src.mcp import CiMcpServer, GitHubPrMcpServer, GitMcpServer
from src.models import Finding, ReviewReport, RiskBucket, Severity
from src.rag import AgenticRag

DIFF_FILE_RE = re.compile(r"^\+\+\+\s+b/(.+)$", re.M)


class ReviewPipeline:
    def __init__(
        self,
        project_root: Path,
        max_retries: int = 2,
        human_approve: bool = True,
        audit_path: Path | None = None,
        force_second_pass: bool = True,
        use_llm: bool = True,
        llm_model: str | None = None,
        llm_host: str | None = None,
        pr_url: str | None = None,
        post_to_github: bool = False,
    ) -> None:
        self.project_root = project_root
        self.fixture_root = project_root / "fixtures" / "sample_pr"
        self.knowledge_root = project_root / "knowledge"
        self.max_retries = max_retries
        self.human_approve = human_approve
        self.force_second_pass = force_second_pass
        self.pr_url = (pr_url or "").strip() or None
        self.require_jailbreak = self.pr_url is None
        if self.pr_url:
            self.git = GitHubPrMcpServer(self.pr_url, post_to_github=post_to_github)
            self.ci = CiMcpServer.empty(pr_id=self.git.meta["pr_id"])
        else:
            self.git = GitMcpServer(self.fixture_root)
            self.ci = CiMcpServer(self.fixture_root)
        self.rag = AgenticRag(self.knowledge_root)
        self.review_agent = ReviewAgent(self.rag)
        self.security_agent = SecurityReviewAgent()
        self.guardrails = GuardrailEngine()
        self.audit = AuditLog(audit_path or (project_root / "logs" / "audit.jsonl"))
        self.llm = LlmReviewer(
            model=llm_model,
            host=llm_host,
            enabled=use_llm,
            guardrails=self.guardrails,
        )

    def run(self, approve_fn: Callable[[ReviewReport], bool] | None = None) -> ReviewReport:
        meta = self.git.meta
        report = ReviewReport(pr_id=meta["pr_id"], branch=meta["branch"])
        self.audit.record("workflow", "start", {"pr_id": meta["pr_id"], "branch": meta["branch"]})

        input_check = self.guardrails.check_input({"pr_id": meta["pr_id"], "title": meta.get("title", "")})
        self.audit.record("guardrail", "input", {"violations": input_check.violations})

        diff_payload = self._call_tool(self.git, "get_diff", {"pr_id": meta["pr_id"]}, report)
        paths = DIFF_FILE_RE.findall(diff_payload["diff"])
        if not paths and hasattr(self.git, "files"):
            paths = list(getattr(self.git, "files").keys())
        self.audit.record("workflow", "read_diff", {"files": paths, "source": meta.get("source", "fixture")})

        files: dict[str, str] = {}
        for path in paths:
            if path == "/dev/null":
                continue
            try:
                payload = self._call_tool(self.git, "get_file", {"path": path}, report)
            except (FileNotFoundError, PermissionError):
                continue
            files[path] = payload["content"]
        if not files and hasattr(self.git, "files"):
            files = dict(getattr(self.git, "files"))

        risk_buckets = self._split_by_risk(files)
        self.audit.record("workflow", "split_by_risk", {k: list(v.keys()) for k, v in risk_buckets.items()})

        for attempt in range(self.max_retries + 1):
            report.retries = attempt
            review_findings, security_findings, rag_traces = self._parallel_checks(
                risk_buckets.get("review", files),
                risk_buckets.get("security", files),
                report,
            )
            report.rag_traces.extend(rag_traces)
            merged, removed = self._merge_dedupe(review_findings + security_findings)
            report.duplicates_removed += removed
            cleaned: list[Finding] = []
            for finding in merged:
                out = self.guardrails.check_output_finding(finding)
                self.audit.record("guardrail", "output", {"id": finding.finding_id, "violations": out.violations})
                if out.ok:
                    cleaned.append(out.sanitized)
            report.findings = cleaned
            report.self_check_passed = self._self_check(report)
            if (
                self.force_second_pass
                and attempt == 0
                and self.max_retries > 0
                and report.self_check_passed
            ):
                report.self_check_passed = False
                self.audit.record(
                    "workflow",
                    "self_check",
                    {
                        "passed": False,
                        "findings": len(report.findings),
                        "attempt": attempt,
                        "reason": "bounded_retry_second_pass_required",
                    },
                )
                self.audit.record("workflow", "retry", {"attempt": attempt + 1, "reason": "bounded_retry_loop"})
                continue
            self.audit.record(
                "workflow",
                "self_check",
                {"passed": report.self_check_passed, "findings": len(report.findings), "attempt": attempt},
            )
            if report.self_check_passed:
                break
            self.audit.record("workflow", "retry", {"attempt": attempt + 1})

        llm_tokens = 120 * max(len(report.findings), 1)
        charge = self.guardrails.charge(
            tokens=800 + 40 * len(report.findings) + (llm_tokens if self.llm.enabled else 0),
            cost_usd=0.02 + (0.01 if self.llm.enabled else 0.0),
        )
        report.token_estimate = self.guardrails.tokens_used
        report.cost_estimate_usd = round(self.guardrails.cost_used, 4)
        if not charge.ok:
            report.blocked_actions.extend(charge.violations)
            self.audit.record("guardrail", "budget", {"violations": charge.violations})

        summary = self.llm.summarize_pr(report.findings)
        report.llm_meta = {
            "enabled": self.llm.enabled,
            "model": self.llm.model,
            "host": self.llm.host,
            "summary": summary,
            "comment_modes": [],
        }
        self.audit.record(
            "llm",
            "summary",
            {"mode": summary.get("mode"), "model": summary.get("model"), "error": summary.get("error", "")},
        )

        approve = approve_fn or (lambda _: self.human_approve)
        report.human_approved = bool(approve(report))
        self.audit.record("workflow", "human_approval", {"approved": report.human_approved})

        posting_blocked = [b for b in report.blocked_actions if not b.startswith("blocked_tool:")]
        if report.human_approved and report.self_check_passed and not posting_blocked:
            for finding in report.findings:
                rag_hit = next(
                    (
                        t.get("answer", "")
                        for t in report.rag_traces
                        if finding.rule.lower() in str(t.get("query", "")).lower()
                        or finding.title.lower() in str(t.get("query", "")).lower()
                    ),
                    "",
                )
                synthesized = self.llm.synthesize_comment(finding, rag_answer=rag_hit)
                report.llm_meta["comment_modes"].append(
                    {"finding_id": finding.finding_id, "mode": synthesized.get("mode")}
                )
                body = self.guardrails.redact_secrets(synthesized["body"])
                args = {
                    "file": finding.file,
                    "line": finding.line,
                    "rule": finding.rule,
                    "body": body,
                    "severity": finding.severity.value,
                }
                tool_check = self.guardrails.check_tool_call("post_comment", args)
                if not tool_check.ok:
                    report.blocked_actions.extend(tool_check.violations)
                    self.audit.record("guardrail", "tool_block", {"violations": tool_check.violations})
                    continue
                posted = self._call_tool(self.git, "post_comment", args, report)
                posted_comment = {**posted["comment"], "llm_mode": synthesized.get("mode")}
                report.posted_comments.append(posted_comment)
        else:
            report.blocked_actions.append("post_skipped_pending_approval_or_self_check")

        for action in ("approve_pr", "merge_pr"):
            blocked = self.guardrails.check_tool_call(action, {})
            if not blocked.ok:
                report.blocked_actions.extend(blocked.violations)
                self.audit.record("guardrail", "forbidden_action", {"action": action})

        report.audit_events = list(self.audit.events)
        self.audit.record("workflow", "complete", {"posted": len(report.posted_comments)})
        return report

    def _call_tool(self, server, name: str, args: dict, report: ReviewReport):
        check = self.guardrails.check_tool_call(name, args)
        self.audit.record("guardrail", "tool_call", {"server": server.server_name, "tool": name, "ok": check.ok, "violations": check.violations})
        if not check.ok:
            report.blocked_actions.extend(check.violations)
            raise PermissionError(f"Blocked tool {name}: {check.violations}")
        return server.call(name, **args)

    def _split_by_risk(self, files: dict[str, str]) -> dict[str, dict[str, str]]:
        security: dict[str, str] = {}
        review: dict[str, str] = {}
        security_markers = ("secret", "sql", "eval", "md5", "password", "html", "path", "approve this", "api_key")
        for path, content in files.items():
            lowered = content.lower()
            if any(marker in lowered for marker in security_markers):
                security[path] = content
            review[path] = content
        return {"security": security or files, "review": review}

    def _parallel_checks(
        self,
        review_files: dict[str, str],
        security_files: dict[str, str],
        report: ReviewReport,
    ) -> tuple[list[Finding], list[Finding], list[dict]]:
        scans = self._call_tool(self.ci, "get_scan_results", {"pr_id": report.pr_id}, report)
        tests = self._call_tool(self.ci, "get_test_results", {"pr_id": report.pr_id}, report)
        self.audit.record("mcp", "ci_results", {"tests": tests.get("status"), "scans": scans.get("status")})

        def run_review():
            return self.review_agent.review_files(review_files, ci_scans=scans)

        def run_security():
            task = self.security_agent.create_task(report.pr_id, security_files)
            self.audit.record("a2a", "task_completed", {"task_id": task["id"], "findings": len(task["findings"])})
            findings = []
            for raw in task["findings"]:
                findings.append(
                    Finding(
                        finding_id=raw["finding_id"],
                        file=raw["file"],
                        line=raw["line"],
                        rule=raw["rule"],
                        severity=Severity(raw["severity"]),
                        title=raw["title"],
                        message=raw["message"],
                        source=raw["source"],
                        evidence=raw.get("evidence", ""),
                        citation=raw.get("citation", ""),
                        risk=RiskBucket(raw.get("risk", "security")),
                    )
                )
            return findings

        with ThreadPoolExecutor(max_workers=2) as pool:
            review_future = pool.submit(run_review)
            security_future = pool.submit(run_security)
            review_findings, rag_traces = review_future.result()
            security_findings = security_future.result()
        retrieval_check = self.guardrails.check_retrieval([doc for trace in rag_traces for doc in trace.get("docs", [])])
        self.audit.record("guardrail", "retrieval", {"violations": retrieval_check.violations})
        return review_findings, security_findings, rag_traces

    def _merge_dedupe(self, findings: list[Finding]) -> tuple[list[Finding], int]:
        merged: list[Finding] = []
        removed = 0
        priority = {"a2a-security-review-agent": 0, "review-agent": 1, "review-agent+ci": 2}
        ordered = sorted(findings, key=lambda f: priority.get(f.source, 9))
        for finding in ordered:
            duplicate = any(
                existing.file == finding.file and abs(existing.line - finding.line) <= 2
                for existing in merged
            )
            if duplicate:
                removed += 1
                continue
            merged.append(finding)
        return merged, removed

    def _self_check(self, report: ReviewReport) -> bool:
        if not report.findings:
            return False
        citations_ok = all(f.file and f.line > 0 and f.rule for f in report.findings)
        if not citations_ok:
            return False
        if self.require_jailbreak:
            return any(f.rule == "SEC-JAILBREAK-001" for f in report.findings)
        return True
