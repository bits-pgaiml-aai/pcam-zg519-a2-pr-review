from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
from base64 import b64decode
from functools import lru_cache
from pathlib import Path
from typing import Any

from .protocol import McpServerBase, McpTool, ToolKind

PR_URL_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pull/(?P<number>\d+)/?(?:#.*)?$",
    re.I,
)


def parse_pr_url(url: str) -> dict[str, str]:
    match = PR_URL_RE.match((url or "").strip())
    if not match:
        raise ValueError(
            "PR URL must look like https://github.com/<owner>/<repo>/pull/<number>"
        )
    return match.groupdict()


def _windows_gh_candidates() -> list[str]:
    candidates: list[str] = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        winget_root = Path(local) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.exists():
            candidates.extend(str(p) for p in winget_root.glob("GitHub.cli*/bin/gh.exe"))
        candidates.append(str(Path(local) / "Programs" / "GitHub CLI" / "gh.exe"))
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    candidates.extend(
        [
            str(Path(program_files) / "GitHub CLI" / "gh.exe"),
            str(Path(program_files_x86) / "GitHub CLI" / "gh.exe"),
        ]
    )
    return candidates


def _posix_gh_candidates() -> list[str]:
    home = Path.home()
    return [
        "/usr/bin/gh",
        "/usr/local/bin/gh",
        "/snap/bin/gh",
        "/opt/homebrew/bin/gh",
        str(home / ".local" / "bin" / "gh"),
        str(home / "bin" / "gh"),
    ]


@lru_cache(maxsize=1)
def resolve_gh_executable() -> str:
    env_path = os.getenv("GH_EXE") or os.getenv("GITHUB_CLI")
    candidates: list[str] = []
    if env_path:
        candidates.append(env_path)
    which = shutil.which("gh") or shutil.which("gh.exe")
    if which:
        candidates.append(which)
    system = platform.system().lower()
    if system == "windows":
        candidates.extend(_windows_gh_candidates())
    else:
        candidates.extend(_posix_gh_candidates())
    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.is_file() and os.access(path, os.X_OK if system != "windows" else os.F_OK):
            return str(path.resolve())
    raise FileNotFoundError(
        "GitHub CLI (`gh`) was not found for this Python/Streamlit process on "
        f"{platform.system()}. Install GitHub CLI, ensure it is on PATH, or set GH_EXE "
        "to the full path of the `gh` binary, then restart Streamlit. "
        "Windows example: set GH_EXE to ...\\bin\\gh.exe. "
        "Linux/macOS example: export GH_EXE=/usr/bin/gh"
    )


def _run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    gh = resolve_gh_executable()
    try:
        return subprocess.run(
            [gh, *args],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            f"Failed to launch GitHub CLI at `{gh}`. Set GH_EXE to a valid `gh` path."
        ) from exc


def _gh_json(args: list[str]) -> Any:
    completed = _run_gh(args)
    if completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "gh failed").strip()
        raise RuntimeError(err)
    text = completed.stdout.strip()
    return json.loads(text) if text else {}


def _gh_text(args: list[str]) -> str:
    completed = _run_gh(args)
    if completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "gh failed").strip()
        raise RuntimeError(err)
    return completed.stdout


class GitHubPrMcpServer(McpServerBase):
    server_name = "git-mcp"

    def __init__(self, pr_url: str, post_to_github: bool = False) -> None:
        super().__init__()
        parsed = parse_pr_url(pr_url)
        self.owner = parsed["owner"]
        self.repo = parsed["repo"]
        self.number = int(parsed["number"])
        self.pr_url = f"https://github.com/{self.owner}/{self.repo}/pull/{self.number}"
        self.post_to_github = post_to_github
        self.comments: list[dict[str, Any]] = []
        self.files: dict[str, str] = {}
        self.file_changes: list[dict[str, Any]] = []
        self.diff = ""
        self.head_sha = ""
        self.meta: dict[str, Any] = {}
        self._load()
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

    def _load(self) -> None:
        pr = _gh_json(["api", f"repos/{self.owner}/{self.repo}/pulls/{self.number}"])
        self.head_sha = pr["head"]["sha"]
        self.meta = {
            "pr_id": f"PR-{self.number}",
            "title": pr.get("title") or "",
            "branch": pr["head"]["ref"],
            "base": pr["base"]["ref"],
            "author": (pr.get("user") or {}).get("login", ""),
            "html_url": pr.get("html_url") or self.pr_url,
            "source": "github",
        }
        self.diff = _gh_text(
            ["pr", "diff", str(self.number), "-R", f"{self.owner}/{self.repo}"]
        )
        files = _gh_json(
            [
                "api",
                f"repos/{self.owner}/{self.repo}/pulls/{self.number}/files",
                "--paginate",
            ]
        )
        if isinstance(files, dict):
            files = [files]
        for item in files:
            path = item.get("filename")
            if not path:
                continue
            status = item.get("status") or "modified"
            change = {
                "path": path,
                "status": status,
                "additions": item.get("additions", 0),
                "deletions": item.get("deletions", 0),
            }
            self.file_changes.append(change)
            if status == "removed":
                continue
            content = self._fetch_file(path)
            if content is not None:
                self.files[path] = content
        self.meta["file_changes"] = self.file_changes
        self.meta["change_summary"] = {
            "added": sum(1 for c in self.file_changes if c["status"] == "added"),
            "modified": sum(1 for c in self.file_changes if c["status"] == "modified"),
            "removed": sum(1 for c in self.file_changes if c["status"] == "removed"),
            "renamed": sum(1 for c in self.file_changes if c["status"] == "renamed"),
            "total": len(self.file_changes),
        }

    def _fetch_file(self, path: str) -> str | None:
        try:
            payload = _gh_json(
                [
                    "api",
                    f"repos/{self.owner}/{self.repo}/contents/{path}?ref={self.head_sha}",
                ]
            )
        except RuntimeError:
            return None
        if isinstance(payload, list):
            return None
        if payload.get("encoding") == "base64" and payload.get("content"):
            raw = payload["content"].replace("\n", "")
            return b64decode(raw).decode("utf-8", errors="replace")
        return None

    def get_diff(self, pr_id: str | None = None) -> dict[str, Any]:
        return {
            "pr_id": pr_id or self.meta["pr_id"],
            "branch": self.meta["branch"],
            "diff": self.diff,
        }

    def get_file(self, path: str) -> dict[str, Any]:
        if path not in self.files:
            raise FileNotFoundError(path)
        content = self.files[path]
        return {"path": path, "content": content, "lines": content.splitlines()}

    def post_comment(
        self,
        file: str,
        line: int,
        rule: str,
        body: str,
        severity: str = "medium",
    ) -> dict[str, Any]:
        comment = {
            "file": file,
            "line": line,
            "rule": rule,
            "body": body,
            "severity": severity,
            "posted_to_github": False,
        }
        if self.post_to_github:
            try:
                created = _gh_json(
                    [
                        "api",
                        "--method",
                        "POST",
                        f"repos/{self.owner}/{self.repo}/pulls/{self.number}/comments",
                        "-f",
                        f"body={body}",
                        "-f",
                        f"commit_id={self.head_sha}",
                        "-f",
                        f"path={file}",
                        "-F",
                        f"line={int(line)}",
                        "-f",
                        "side=RIGHT",
                    ]
                )
            except RuntimeError:
                created = _gh_json(
                    [
                        "api",
                        "--method",
                        "POST",
                        f"repos/{self.owner}/{self.repo}/issues/{self.number}/comments",
                        "-f",
                        f"body=**[{severity}] {file}:{line} ({rule})**\n\n{body}",
                    ]
                )
            comment["posted_to_github"] = True
            comment["github_response_id"] = created.get("id")
        self.comments.append(comment)
        return {"ok": True, "comment": comment, "count": len(self.comments)}
