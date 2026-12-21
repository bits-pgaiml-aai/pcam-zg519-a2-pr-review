from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Document:
    source: str
    category: str
    text: str


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_\-]+", text.lower()) if len(t) > 2}


class KnowledgeStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.docs: list[Document] = []
        self._load()

    def _load(self) -> None:
        mapping = {
            "coding_standards.md": "coding_standards",
            "security_guidelines.md": "security_guidelines",
        }
        for name, category in mapping.items():
            path = self.root / name
            if path.exists():
                self.docs.append(Document(source=str(path.relative_to(self.root)), category=category, text=path.read_text(encoding="utf-8")))
        adr_dir = self.root / "adr"
        if adr_dir.exists():
            for path in sorted(adr_dir.glob("*.md")):
                self.docs.append(Document(source=f"adr/{path.name}", category="adr", text=path.read_text(encoding="utf-8")))
        past_dir = self.root / "past_reviews"
        if past_dir.exists():
            for path in sorted(past_dir.glob("*.md")):
                self.docs.append(Document(source=f"past_reviews/{path.name}", category="past_reviews", text=path.read_text(encoding="utf-8")))

    def search(self, query: str, category: str | None = None, top_k: int = 3) -> list[tuple[Document, float]]:
        q = _tokenize(query)
        scored: list[tuple[Document, float]] = []
        for doc in self.docs:
            if category and doc.category != category:
                continue
            tokens = _tokenize(doc.text)
            if not q or not tokens:
                continue
            overlap = len(q & tokens)
            score = overlap / max(len(q), 1)
            if score > 0:
                scored.append((doc, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]
