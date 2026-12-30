from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .protocol import McpServerBase, McpTool, ToolKind


class CiMcpServer(McpServerBase):
    server_name = "ci-mcp"

    def __init__(self, fixture_root: Path | None = None, results: dict[str, Any] | None = None) -> None:
        super().__init__()
        if results is not None:
            self.results = results
        elif fixture_root is not None:
            self.results = json.loads((fixture_root / "ci_results.json").read_text(encoding="utf-8"))
        else:
            self.results = {
                "pr_id": "unknown",
                "tests": {"status": "unknown", "passed": 0, "failed": 0, "failures": []},
                "scans": {"status": "unknown", "tool": "none", "issues": []},
            }
        self.register(
            McpTool(
                name="get_test_results",
                kind=ToolKind.READ,
                description="Return CI unit/integration test results for the PR",
                handler=self.get_test_results,
            )
        )
        self.register(
            McpTool(
                name="get_scan_results",
                kind=ToolKind.READ,
                description="Return static security scan findings for the PR",
                handler=self.get_scan_results,
            )
        )

    @classmethod
    def empty(cls, pr_id: str = "unknown") -> "CiMcpServer":
        return cls(
            results={
                "pr_id": pr_id,
                "tests": {"status": "unknown", "passed": 0, "failed": 0, "failures": []},
                "scans": {"status": "unknown", "tool": "none", "issues": []},
            }
        )

    def get_test_results(self, pr_id: str | None = None) -> dict[str, Any]:
        return {"pr_id": pr_id or self.results["pr_id"], **self.results["tests"]}

    def get_scan_results(self, pr_id: str | None = None) -> dict[str, Any]:
        return {"pr_id": pr_id or self.results["pr_id"], **self.results["scans"]}
