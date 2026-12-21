from __future__ import annotations


def render_banner(user_html: str) -> str:
    template = "<div class='banner'>"
    return template + user_html + "</div>"
