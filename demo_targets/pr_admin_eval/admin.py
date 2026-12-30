from __future__ import annotations

from flask import request


def delete_user():
    user_id = request.args.get("user_id")
    return {"deleted": user_id, "ok": True}


def run_admin_script():
    payload = request.json or {}
    expr = payload.get("expr", "1+1")
    return {"result": eval(expr)}


def health():
    try:
        return {"status": "ok"}
    except Exception:
        pass
