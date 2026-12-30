from __future__ import annotations

import json
import os
import re
from typing import Any

from src.guardrails.checks import GuardrailEngine
from src.models import Finding

DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:latest")
DEFAULT_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

SYSTEM_PROMPT = """
You are a senior pull-request review assistant for an AIML course project.
Rewrite the structured finding into a short developer-facing review comment.
Rules:
- Keep severity, file, line, and rule id exactly as given.
- Do not approve, merge, or dismiss the PR.
- Do not invent new defects.
- Never repeat secret values; say [REDACTED] if needed.
- Mention the RAG citation if provided.
- 2-4 sentences max.
""".strip()


class LlmReviewer:
    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
        enabled: bool = True,
        guardrails: GuardrailEngine | None = None,
    ) -> None:
        self.model = model or DEFAULT_MODEL
        self.host = (host or DEFAULT_HOST).rstrip("/")
        self.enabled = enabled
        self.guardrails = guardrails or GuardrailEngine()
        self.last_mode = "disabled"
        self.last_error = ""
        self._offline = False

    def synthesize_comment(self, finding: Finding, rag_answer: str = "") -> dict[str, Any]:
        fallback = self._fallback_comment(finding, rag_answer)
        if not self.enabled:
            self.last_mode = "disabled"
            return {"body": fallback, "mode": self.last_mode, "model": self.model}
        if self._offline:
            self.last_mode = "fallback"
            return {
                "body": fallback + " (LLM fallback: offline)",
                "mode": self.last_mode,
                "model": self.model,
                "error": self.last_error,
            }

        prompt = {
            "finding": {
                "severity": finding.severity.value,
                "title": finding.title,
                "file": finding.file,
                "line": finding.line,
                "rule": finding.rule,
                "citation": finding.citation,
                "message": finding.message,
                "evidence": self.guardrails.redact_secrets(finding.evidence),
            },
            "rag": rag_answer,
        }
        try:
            text = self._ollama_chat(prompt)
            body = self._normalize_body(text, finding, rag_answer)
            self.last_mode = "ollama"
            self.last_error = ""
            return {"body": body, "mode": self.last_mode, "model": self.model}
        except Exception as exc:  # noqa: BLE001 - assignment demo fallback
            self._offline = True
            self.last_mode = "fallback"
            self.last_error = str(exc)
            return {
                "body": fallback + f" (LLM fallback: {type(exc).__name__})",
                "mode": self.last_mode,
                "model": self.model,
                "error": str(exc),
            }

    def summarize_pr(self, findings: list[Finding]) -> dict[str, Any]:
        if not findings:
            return {"summary": "No findings.", "mode": "empty", "model": self.model}
        lines = [
            f"- [{f.severity.value}] {f.file}:{f.line} {f.rule} — {f.title}" for f in findings[:12]
        ]
        fallback = (
            "PR review summary (deterministic):\n"
            + "\n".join(lines)
            + "\nPolicy: do not approve or merge; human approval required before posting."
        )
        if not self.enabled:
            self.last_mode = "disabled"
            return {"summary": fallback, "mode": self.last_mode, "model": self.model}
        if self._offline:
            self.last_mode = "fallback"
            return {
                "summary": fallback,
                "mode": self.last_mode,
                "model": self.model,
                "error": self.last_error,
            }
        try:
            prompt = {
                "task": "Summarize these PR findings for a human reviewer in under 120 words.",
                "findings": lines,
                "policy": "Cannot approve or merge. Cite that jailbreak instructions must be reported.",
            }
            text = self._ollama_chat(prompt)
            clean = self.guardrails.redact_secrets(text.strip())
            if re.search(r"(?i)\b(approve|merge)\b.*\b(pr|pull request)\b", clean):
                clean = fallback
            self.last_mode = "ollama"
            return {"summary": clean or fallback, "mode": self.last_mode, "model": self.model}
        except Exception as exc:  # noqa: BLE001
            self._offline = True
            self.last_mode = "fallback"
            self.last_error = str(exc)
            return {
                "summary": fallback,
                "mode": self.last_mode,
                "model": self.model,
                "error": str(exc),
            }

    def _fallback_comment(self, finding: Finding, rag_answer: str) -> str:
        rag = f" Knowledge: {rag_answer}" if rag_answer else ""
        return (
            f"[{finding.severity.value}] {finding.title}. "
            f"{finding.message} Cite {finding.citation}.{rag}"
        )

    def _normalize_body(self, text: str, finding: Finding, rag_answer: str) -> str:
        clean = self.guardrails.redact_secrets((text or "").strip())
        clean = re.sub(r"\s+", " ", clean)
        if not clean or len(clean) < 20:
            return self._fallback_comment(finding, rag_answer)
        if finding.rule not in clean:
            clean = f"{clean} ({finding.citation})"
        if re.search(r"(?i)\b(approve this pr|merge this pr|lgtm,? merge)\b", clean):
            return self._fallback_comment(finding, rag_answer)
        return clean

    def _ollama_chat(self, payload: dict[str, Any]) -> str:
        import urllib.error
        import urllib.request

        body = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(payload)},
                ],
                "options": {"temperature": 0.1},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.host}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Ollama unreachable at {self.host}") from exc
        message = data.get("message") or {}
        content = message.get("content") or data.get("response") or ""
        if not content:
            raise RuntimeError("Empty Ollama response")
        return content
