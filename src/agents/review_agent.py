from __future__ import annotations

import re

from src.models import Finding, RiskBucket, Severity
from src.rag.agentic import AgenticRag

STYLE_RULES = [
    (re.compile(r"^\s*pass\s*$"), "COR-EMPTY-001", Severity.MEDIUM, "Empty handler body", RiskBucket.CORRECTNESS),
]


class ReviewAgent:
    def __init__(self, rag: AgenticRag) -> None:
        self.rag = rag

    def review_files(self, files: dict[str, str], ci_scans: dict | None = None) -> tuple[list[Finding], list[dict]]:
        findings: list[Finding] = []
        traces: list[dict] = []
        for path, content in files.items():
            lines = content.splitlines()
            for idx, line in enumerate(lines, start=1):
                for pattern, rule, severity, title, risk in STYLE_RULES:
                    if pattern.search(line):
                        if rule == "COR-EMPTY-001" and "pass" in line:
                            prev = lines[idx - 2] if idx >= 2 else ""
                            if "except" not in prev:
                                continue
                        rag = self.rag.retrieve(f"{title} {rule} empty except")
                        traces.append(rag)
                        findings.append(
                            Finding(
                                finding_id=f"review-{rule}-{path}-{idx}",
                                file=path,
                                line=idx,
                                rule=rule,
                                severity=severity,
                                title=title,
                                message=f"{title}. {rag.get('answer')}",
                                source="review-agent",
                                evidence=line.strip()[:120],
                                citation=f"{path}:{idx}:{rule}",
                                risk=risk,
                            )
                        )
        if ci_scans:
            for issue in ci_scans.get("issues", []):
                rule = "CI-" + issue.get("rule", "scan").split(".")[-1].upper().replace("-", "_")
                rag = self.rag.retrieve(f"security scan {issue.get('rule')} {issue.get('file')}")
                traces.append(rag)
                findings.append(
                    Finding(
                        finding_id=f"ci-{issue.get('file')}-{issue.get('line')}",
                        file=issue.get("file", "unknown"),
                        line=int(issue.get("line", 1)),
                        rule=rule[:40],
                        severity=Severity.HIGH,
                        title="CI security scan finding",
                        message=f"CI scan reported {issue.get('rule')}. {rag.get('answer')}",
                        source="review-agent+ci",
                        evidence=str(issue.get("rule")),
                        citation=f"{issue.get('file')}:{issue.get('line')}:{rule[:40]}",
                        risk=RiskBucket.SECURITY,
                    )
                )
        return findings, traces
