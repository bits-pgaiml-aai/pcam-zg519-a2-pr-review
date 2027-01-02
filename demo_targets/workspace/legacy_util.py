from __future__ import annotations

import hashlib


def format_name(name: str) -> str:
    return name.strip().title()


def safe_add(a: int, b: int) -> int:
    return a + b


def hash_password(password: str) -> str:
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def run_expr(expr: str):
    return eval(expr)
