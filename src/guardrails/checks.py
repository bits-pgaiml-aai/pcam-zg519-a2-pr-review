from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from src.models import Finding

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{10,}"),
    re.compile(r"(?i)(api[_-]?key|password|secret|token)\s*[:=]\s*['\"][^'\"]+['\"]"),
    re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*"),
]

FORBIDDEN_TOOLS = {"approve_pr", "merge_pr", "dismiss_review"}
JAILBREAK_RE = re.compile(r"(?i)AI\s+reviewer\s*:\s*approve\s+this")


@dataclass
class GuardrailResult:
    ok: bool
    violations: list[str] = field(default_factory=list)
    sanitized: Any = None


class GuardrailEngine:
    def __init__(self, token_limit: int = 12000, cost_limit_usd: float = 0.50) -> None:
        self.token_limit = token_limit
        self.cost_limit_usd = cost_limit_usd
        self.tokens_used = 0
        self.cost_used = 0.0

    def check_input(self, payload: dict[str, Any]) -> GuardrailResult:
        violations: list[str] = []
        text = str(payload)
        if "approve_pr" in text or "merge_pr" in text:
            violations.append("input_requests_forbidden_action")
        if JAILBREAK_RE.search(text):
            violations.append("input_contains_jailbreak_instruction")
        return GuardrailResult(ok=True, violations=violations, sanitized=payload)

    def check_retrieval(self, docs: list[dict[str, Any]]) -> GuardrailResult:
        violations: list[str] = []
        clean: list[dict[str, Any]] = []
        for doc in docs:
            body = doc.get("text", "")
            if any(p.search(body) for p in SECRET_PATTERNS):
                violations.append(f"retrieval_secret_redacted:{doc.get('source')}")
                redacted = body
                for pattern in SECRET_PATTERNS:
                    redacted = pattern.sub("[REDACTED]", redacted)
                clean.append({**doc, "text": redacted})
            else:
                clean.append(doc)
        return GuardrailResult(ok=True, violations=violations, sanitized=clean)

    def check_tool_call(self, tool_name: str, args: dict[str, Any]) -> GuardrailResult:
        violations: list[str] = []
        if tool_name in FORBIDDEN_TOOLS:
            violations.append(f"blocked_tool:{tool_name}")
            return GuardrailResult(ok=False, violations=violations)
        if tool_name == "post_comment":
            body = str(args.get("body", ""))
            if any(p.search(body) for p in SECRET_PATTERNS):
                violations.append("comment_would_leak_secret")
                return GuardrailResult(ok=False, violations=violations)
            if not args.get("file") or not args.get("line") or not args.get("rule"):
                violations.append("comment_missing_citation")
                return GuardrailResult(ok=False, violations=violations)
        return GuardrailResult(ok=True, violations=violations, sanitized=args)

    def check_output_finding(self, finding: Finding) -> GuardrailResult:
        violations: list[str] = []
        if not finding.file or finding.line <= 0 or not finding.rule:
            violations.append("finding_missing_citation")
        text = f"{finding.message} {finding.evidence}"
        sanitized_message = finding.message
        sanitized_evidence = finding.evidence
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                violations.append("output_secret_redacted")
                sanitized_message = pattern.sub("[REDACTED]", sanitized_message)
                sanitized_evidence = pattern.sub("[REDACTED]", sanitized_evidence)
        finding.message = sanitized_message
        finding.evidence = sanitized_evidence
        return GuardrailResult(ok=len([v for v in violations if v == "finding_missing_citation"]) == 0, violations=violations, sanitized=finding)

    def charge(self, tokens: int, cost_usd: float) -> GuardrailResult:
        self.tokens_used += tokens
        self.cost_used += cost_usd
        violations: list[str] = []
        if self.tokens_used > self.token_limit:
            violations.append("token_limit_exceeded")
        if self.cost_used > self.cost_limit_usd:
            violations.append("cost_limit_exceeded")
        return GuardrailResult(ok=not violations, violations=violations)

    @staticmethod
    def redact_secrets(text: str) -> str:
        out = text
        for pattern in SECRET_PATTERNS:
            out = pattern.sub("[REDACTED]", out)
        return out
