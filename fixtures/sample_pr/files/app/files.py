from __future__ import annotations

from pathlib import Path


ROOT = Path("/var/data")


def read_user_file(name: str) -> str:
    path = ROOT / name
    return path.read_text(encoding="utf-8")
