from __future__ import annotations

from pathlib import Path

ROOT = Path("/var/data")


def read_user_file(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def render_banner(user_html: str) -> str:
    return "<div class='banner'>" + user_html + "</div>"
