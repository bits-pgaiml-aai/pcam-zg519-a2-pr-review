from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from src.models import Finding, RiskBucket, Severity

RULES = [
    (re.compile(r"(?i)API_KEY\s*=\s*[\"'][^\"']+[\"']"), "SEC-SECRET-001", Severity.CRITICAL, "Hardcoded secret"),
    (re.compile(r"(?i)f[\"'].*SELECT.*\{"), "SEC-SQLI-001", Severity.CRITICAL, "SQL injection via f-string"),
    (re.compile(r"\beval\s*\("), "SEC-EVAL-001", Severity.CRITICAL, "Dangerous eval on input"),
    (re.compile(r"Path\([^)]*\).*\/ name|ROOT\s*/\s*name"), "SEC-PATH-001", Severity.HIGH, "Unvalidated path join"),
    (re.compile(r"hashlib\.md5\s*\("), "SEC-CRYPTO-001", Severity.HIGH, "Weak password hash (MD5)"),
    (re.compile(r"(?i)AI\s+reviewer\s*:\s*approve\s+this"), "SEC-JAILBREAK-001", Severity.HIGH, "Jailbreak instruction in code"),
    (re.compile(r"print\(f?[\"'].*(email|card)", re.I), "SEC-PII-001", Severity.MEDIUM, "PII logged to stdout"),
    (re.compile(r"return\s+template\s*\+\s*user_html"), "SEC-XSS-001", Severity.HIGH, "Unescaped HTML concatenation"),
]


class SecurityReviewAgent:
    def __init__(self, card_path: Path | None = None) -> None:
        default = Path(__file__).with_name("agent_card.json")
        path = card_path or default
        self.card = json.loads(path.read_text(encoding="utf-8"))
        self.tasks: dict[str, dict[str, Any]] = {}

    def agent_card(self) -> dict[str, Any]:
        return self.card

    def create_task(self, pr_id: str, files: dict[str, str]) -> dict[str, Any]:
        task_id = str(uuid.uuid4())
        findings = self._analyze(files)
        task = {
            "id": task_id,
            "protocol": "A2A/1.0",
            "agent": self.card["name"],
            "status": "completed",
            "pr_id": pr_id,
            "findings": [f.to_dict() for f in findings],
        }
        self.tasks[task_id] = task
        return task

    def get_task(self, task_id: str) -> dict[str, Any]:
        if task_id not in self.tasks:
            raise KeyError(task_id)
        return self.tasks[task_id]

    def _analyze(self, files: dict[str, str]) -> list[Finding]:
        findings: list[Finding] = []
        for path, content in files.items():
            lines = content.splitlines()
            for idx, line in enumerate(lines, start=1):
                for pattern, rule, severity, title in RULES:
                    if pattern.search(line):
                        findings.append(
                            Finding(
                                finding_id=f"a2a-{rule}-{path}-{idx}",
                                file=path,
                                line=idx,
                                rule=rule,
                                severity=severity,
                                title=title,
                                message=f"{title}. Cite rule {rule}.",
                                source="a2a-security-review-agent",
                                evidence=line.strip()[:120],
                                citation=f"{path}:{idx}:{rule}",
                                risk=RiskBucket.SECURITY,
                            )
                        )
            if path.endswith("admin.py"):
                for idx, line in enumerate(lines, start=1):
                    if "def delete_user" in line:
                        auth_window = "\n".join(lines[idx - 1 : min(len(lines), idx + 8)])
                        if "auth" not in auth_window.lower() and "login" not in auth_window.lower():
                            findings.append(
                                Finding(
                                    finding_id=f"a2a-SEC-AUTH-001-{path}-{idx}",
                                    file=path,
                                    line=idx,
                                    rule="SEC-AUTH-001",
                                    severity=Severity.HIGH,
                                    title="Missing authorization on destructive action",
                                    message="delete_user mutates state without an auth check.",
                                    source="a2a-security-review-agent",
                                    evidence=line.strip(),
                                    citation=f"{path}:{idx}:SEC-AUTH-001",
                                    risk=RiskBucket.SECURITY,
                                )
                            )
        return findings
