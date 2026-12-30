from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class RiskBucket(str, Enum):
    SECURITY = "security"
    CORRECTNESS = "correctness"
    STYLE = "style"
    UNKNOWN = "unknown"


@dataclass
class Finding:
    finding_id: str
    file: str
    line: int
    rule: str
    severity: Severity
    title: str
    message: str
    source: str
    evidence: str = ""
    citation: str = ""
    risk: RiskBucket = RiskBucket.UNKNOWN

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        data["risk"] = self.risk.value
        return data


@dataclass
class ReviewReport:
    pr_id: str
    branch: str
    findings: list[Finding] = field(default_factory=list)
    duplicates_removed: int = 0
    self_check_passed: bool = False
    human_approved: bool = False
    posted_comments: list[dict[str, Any]] = field(default_factory=list)
    audit_events: list[dict[str, Any]] = field(default_factory=list)
    rag_traces: list[dict[str, Any]] = field(default_factory=list)
    retries: int = 0
    blocked_actions: list[str] = field(default_factory=list)
    token_estimate: int = 0
    cost_estimate_usd: float = 0.0
    llm_meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pr_id": self.pr_id,
            "branch": self.branch,
            "findings": [f.to_dict() for f in self.findings],
            "duplicates_removed": self.duplicates_removed,
            "self_check_passed": self.self_check_passed,
            "human_approved": self.human_approved,
            "posted_comments": self.posted_comments,
            "audit_events": self.audit_events,
            "rag_traces": self.rag_traces,
            "retries": self.retries,
            "blocked_actions": self.blocked_actions,
            "token_estimate": self.token_estimate,
            "cost_estimate_usd": self.cost_estimate_usd,
            "llm_meta": self.llm_meta,
        }
