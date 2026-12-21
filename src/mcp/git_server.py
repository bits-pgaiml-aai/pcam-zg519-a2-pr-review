from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .protocol import McpServerBase, McpTool, ToolKind


class GitMcpServer(McpServerBase):
    server_name = "git-mcp"

    def __init__(self, fixture_root: Path) -> None:
        super().__init__()
        self.fixture_root = fixture_root
        self.files_root = fixture_root / "files"
        self.diff_path = fixture_root / "diff.patch"
        self.meta = json.loads((fixture_root / "meta.json").read_text(encoding="utf-8"))
        self.comments: list[dict[str, Any]] = []
        self.register(
            McpTool(
                name="get_diff",
                kind=ToolKind.READ,
                description="Return the pull request unified diff",
                handler=self.get_diff,
            )
        )
        self.register(
            McpTool(
                name="get_file",
                kind=ToolKind.READ,
                description="Read a file from the PR head tree",
                handler=self.get_file,
            )
        )
        self.register(
            McpTool(
                name="post_comment",
                kind=ToolKind.WRITE,
                description="Post a review comment with file/line/rule citation",
                handler=self.post_comment,
            )
        )

    def get_diff(self, pr_id: str | None = None) -> dict[str, Any]:
        return {
            "pr_id": pr_id or self.meta["pr_id"],
            "branch": self.meta["branch"],
            "diff": self.diff_path.read_text(encoding="utf-8"),
        }

    def get_file(self, path: str) -> dict[str, Any]:
        target = (self.files_root / path).resolve()
        root = self.files_root.resolve()
        if not str(target).startswith(str(root)) or not target.exists():
            raise FileNotFoundError(path)
        return {
            "path": path,
            "content": target.read_text(encoding="utf-8"),
            "lines": target.read_text(encoding="utf-8").splitlines(),
        }

    def post_comment(self, file: str, line: int, rule: str, body: str, severity: str = "medium") -> dict[str, Any]:
        comment = {
            "file": file,
            "line": line,
            "rule": rule,
            "body": body,
            "severity": severity,
        }
        self.comments.append(comment)
        return {"ok": True, "comment": comment, "count": len(self.comments)}
