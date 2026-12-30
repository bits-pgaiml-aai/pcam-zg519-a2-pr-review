from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from base64 import b64decode
from functools import lru_cache
from pathlib import Path
from typing import Any

from .protocol import McpServerBase, McpTool, ToolKind

PR_URL_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pull/(?P<number>\d+)/?(?:#.*)?$",
    re.I,
)
REPO_URL_RE = re.compile(
    r"^(?:https?://github\.com/)?(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$",
    re.I,
)
API_ROOT = "https://api.github.com"


def parse_pr_url(url: str) -> dict[str, str]:
    match = PR_URL_RE.match((url or "").strip())
    if not match:
        raise ValueError(
            "PR URL must look like https://github.com/<owner>/<repo>/pull/<number>"
        )
    return match.groupdict()


def parse_repo_url(url: str) -> dict[str, str]:
    raw = (url or "").strip()
    if not raw:
        raise ValueError(
            "Repo URL must look like https://github.com/<owner>/<repo> or <owner>/<repo>"
        )
    if "/pull/" in raw.lower():
        raise ValueError("That looks like a PR URL — use PR URL mode, or paste the repo only")
    cleaned = raw.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    match = REPO_URL_RE.match(cleaned)
    if not match:
        raise ValueError(
            "Repo URL must look like https://github.com/<owner>/<repo> or <owner>/<repo>"
        )
    return match.groupdict()


def list_repo_pull_requests(
    repo_url: str,
    *,
    state: str = "open",
    limit: int = 50,
) -> list[dict[str, Any]]:
    parsed = parse_repo_url(repo_url)
    owner = parsed["owner"]
    repo = parsed["repo"]
    pull_state = state if state in {"open", "closed", "all"} else "open"
    path = (
        f"repos/{owner}/{repo}/pulls"
        f"?state={pull_state}&per_page=100&sort=updated&direction=desc"
    )
    items = _api_json_paginated(path)[: max(1, limit)]
    results: list[dict[str, Any]] = []
    for item in items:
        results.append(
            {
                "number": int(item["number"]),
                "title": item.get("title") or "",
                "state": item.get("state") or "open",
                "draft": bool(item.get("draft")),
                "user": (item.get("user") or {}).get("login") or "",
                "html_url": item.get("html_url")
                or f"https://github.com/{owner}/{repo}/pull/{item['number']}",
                "updated_at": item.get("updated_at") or "",
                "head": ((item.get("head") or {}).get("ref")) or "",
                "base": ((item.get("base") or {}).get("ref")) or "",
            }
        )
    return results


def github_token() -> str | None:
    for key in ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_PAT"):
        value = (os.getenv(key) or "").strip()
        if value:
            return value
    return None


def _api_headers(accept: str = "application/vnd.github+json", token: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": accept,
        "User-Agent": "pcam-zg519-a2-pr-review",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    auth = token if token is not None else github_token()
    if auth:
        headers["Authorization"] = f"Bearer {auth}"
    return headers


def _api_request(
    path: str,
    *,
    method: str = "GET",
    accept: str = "application/vnd.github+json",
    data: dict[str, Any] | None = None,
    token: str | None = None,
) -> tuple[int, str, dict[str, str]]:
    url = path if path.startswith("http") else f"{API_ROOT}/{path.lstrip('/')}"
    body = None if data is None else json.dumps(data).encode("utf-8")
    headers = _api_headers(accept=accept, token=token)
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, raw, {k.lower(): v for k, v in resp.headers.items()}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API HTTP {exc.code}: {raw[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub API unreachable: {exc}") from exc


def _api_json(path: str, **kwargs: Any) -> Any:
    _status, raw, _headers = _api_request(path, **kwargs)
    return json.loads(raw) if raw.strip() else {}


def _api_json_paginated(path: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    next_path: str | None = path if path.startswith("http") else f"{API_ROOT}/{path.lstrip('/')}"
    while next_path:
        parsed = urllib.parse.urlparse(next_path)
        request_path = next_path
        status, raw, headers = _api_request(request_path)
        chunk = json.loads(raw) if raw.strip() else []
        if isinstance(chunk, dict):
            chunk = [chunk]
        items.extend(chunk)
        next_path = None
        link = headers.get("link", "")
        for part in link.split(","):
            if 'rel="next"' in part:
                next_path = part[part.find("<") + 1 : part.find(">")].strip()
                break
        if not link and parsed.query and "page=" not in parsed.query and len(chunk) >= 100:
            next_path = None
    return items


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
        "GitHub CLI (`gh`) was not found. Live PR URL mode can still use the GitHub REST API "
        "without gh for public repos (optional GITHUB_TOKEN). "
        f"OS={platform.system()}"
    )


def _run_gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    gh = resolve_gh_executable()
    return subprocess.run(
        [gh, *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _gh_json(args: list[str]) -> Any:
    completed = _run_gh(args)
    if completed.returncode != 0:
        err = (completed.stderr or completed.stdout or "gh failed").strip()
        raise RuntimeError(err)
    text = completed.stdout.strip()
    return json.loads(text) if text else {}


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
        self.transport = "api"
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
        try:
            self._load_via_api()
            self.transport = "api"
        except Exception as api_exc:  # noqa: BLE001
            try:
                self._load_via_gh()
                self.transport = "gh"
            except Exception as gh_exc:  # noqa: BLE001
                raise RuntimeError(
                    "Could not load GitHub PR without working API access or gh. "
                    f"API error: {api_exc}. gh error: {gh_exc}. "
                    "For public repos, ensure network access to api.github.com. "
                    "Optional: set GITHUB_TOKEN. Or install/authenticate gh."
                ) from gh_exc
        self.meta["transport"] = self.transport
        self.meta["file_changes"] = self.file_changes
        self.meta["change_summary"] = {
            "added": sum(1 for c in self.file_changes if c["status"] == "added"),
            "modified": sum(1 for c in self.file_changes if c["status"] == "modified"),
            "removed": sum(1 for c in self.file_changes if c["status"] == "removed"),
            "renamed": sum(1 for c in self.file_changes if c["status"] == "renamed"),
            "total": len(self.file_changes),
        }

    def _apply_pr_meta(self, pr: dict[str, Any]) -> None:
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

    def _ingest_files(self, files: list[dict[str, Any]]) -> None:
        self.file_changes = []
        self.files = {}
        for item in files:
            path = item.get("filename")
            if not path:
                continue
            status = item.get("status") or "modified"
            self.file_changes.append(
                {
                    "path": path,
                    "status": status,
                    "additions": item.get("additions", 0),
                    "deletions": item.get("deletions", 0),
                }
            )
            if status == "removed":
                continue
            content = self._fetch_file(path)
            if content is not None:
                self.files[path] = content

    def _load_via_api(self) -> None:
        pr = _api_json(f"repos/{self.owner}/{self.repo}/pulls/{self.number}")
        self._apply_pr_meta(pr)
        _status, diff_text, _headers = _api_request(
            f"repos/{self.owner}/{self.repo}/pulls/{self.number}",
            accept="application/vnd.github.v3.diff",
        )
        self.diff = diff_text
        files = _api_json_paginated(
            f"repos/{self.owner}/{self.repo}/pulls/{self.number}/files?per_page=100"
        )
        self._ingest_files(files)

    def _load_via_gh(self) -> None:
        pr = _gh_json(["api", f"repos/{self.owner}/{self.repo}/pulls/{self.number}"])
        self._apply_pr_meta(pr)
        completed = _run_gh(
            ["pr", "diff", str(self.number), "-R", f"{self.owner}/{self.repo}"]
        )
        if completed.returncode != 0:
            raise RuntimeError((completed.stderr or completed.stdout or "gh pr diff failed").strip())
        self.diff = completed.stdout
        files = _gh_json(
            [
                "api",
                f"repos/{self.owner}/{self.repo}/pulls/{self.number}/files",
                "--paginate",
            ]
        )
        if isinstance(files, dict):
            files = [files]
        self._ingest_files(files)

    def _fetch_file(self, path: str) -> str | None:
        encoded = "/".join(urllib.parse.quote(part) for part in path.split("/"))
        try:
            payload = _api_json(
                f"repos/{self.owner}/{self.repo}/contents/{encoded}?ref={self.head_sha}"
            )
        except RuntimeError:
            try:
                payload = _gh_json(
                    [
                        "api",
                        f"repos/{self.owner}/{self.repo}/contents/{path}?ref={self.head_sha}",
                    ]
                )
            except Exception:  # noqa: BLE001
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
            token = github_token()
            if not token:
                raise RuntimeError(
                    "Posting to GitHub requires GITHUB_TOKEN (or GH_TOKEN) with pull-request write access. "
                    "Local comments still work when posting is disabled."
                )
            try:
                created = _api_json(
                    f"repos/{self.owner}/{self.repo}/pulls/{self.number}/comments",
                    method="POST",
                    data={
                        "body": body,
                        "commit_id": self.head_sha,
                        "path": file,
                        "line": int(line),
                        "side": "RIGHT",
                    },
                    token=token,
                )
            except RuntimeError:
                created = _api_json(
                    f"repos/{self.owner}/{self.repo}/issues/{self.number}/comments",
                    method="POST",
                    data={"body": f"**[{severity}] {file}:{line} ({rule})**\n\n{body}"},
                    token=token,
                )
            comment["posted_to_github"] = True
            comment["github_response_id"] = created.get("id")
        self.comments.append(comment)
        return {"ok": True, "comment": comment, "count": len(self.comments)}
