from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path("/var/data")


def hash_password(password: str) -> str:
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def read_user_file(name: str) -> str:
    path = ROOT / name
    return path.read_text(encoding="utf-8")


def render_banner(user_html: str) -> str:
    template = "<div class='banner'>"
    return template + user_html + "</div>"
