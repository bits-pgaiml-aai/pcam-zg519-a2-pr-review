from __future__ import annotations

import re
from dataclasses import dataclass

HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class DiffLine:
    kind: str
    old_line: int | None
    new_line: int | None
    text: str


def split_unified_diff_by_file(
    diff_text: str, file_paths: list[str]
) -> dict[str, str]:
    sections = re.split(r"(?m)(?=^diff --git )", diff_text)
    paths = sorted(set(file_paths), key=len, reverse=True)
    file_diffs: dict[str, str] = {}

    for section in sections:
        if not section.startswith("diff --git "):
            continue
        header = section.splitlines()[0]
        for path in paths:
            if header.endswith((f" b/{path}", f'"b/{path}"')):
                file_diffs[path] = section.rstrip()
                break

    return file_diffs


def parse_unified_diff(diff_text: str) -> list[DiffLine]:
    rows: list[DiffLine] = []
    old_line: int | None = None
    new_line: int | None = None

    for line in diff_text.splitlines():
        hunk = HUNK_HEADER_RE.match(line)
        if hunk:
            old_line = int(hunk.group(1))
            new_line = int(hunk.group(2))
            rows.append(DiffLine("hunk", None, None, line))
            continue

        if old_line is None or new_line is None or not line:
            continue
        if line.startswith("+") and not line.startswith("+++"):
            rows.append(DiffLine("addition", None, new_line, line[1:]))
            new_line += 1
        elif line.startswith("-") and not line.startswith("---"):
            rows.append(DiffLine("deletion", old_line, None, line[1:]))
            old_line += 1
        elif line.startswith(" "):
            rows.append(DiffLine("context", old_line, new_line, line[1:]))
            old_line += 1
            new_line += 1

    return rows
