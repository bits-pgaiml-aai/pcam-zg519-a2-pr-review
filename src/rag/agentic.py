from __future__ import annotations

from pathlib import Path
from typing import Any

from .store import KnowledgeStore, tokenize


SOURCE_HINTS = {
    "secret": "security_guidelines",
    "sql": "security_guidelines",
    "auth": "security_guidelines",
    "eval": "security_guidelines",
    "path": "security_guidelines",
    "md5": "security_guidelines",
    "xss": "security_guidelines",
    "pii": "security_guidelines",
    "jailbreak": "security_guidelines",
    "approve": "adr",
    "merge": "adr",
    "except": "coding_standards",
    "empty": "coding_standards",
    "review": "past_reviews",
}

MIN_GRADE = 0.4
UNKNOWN_ANSWER = "I do not know — no matching knowledge source graded above threshold."


class AgenticRag:
    def __init__(self, knowledge_root: Path) -> None:
        self.store = KnowledgeStore(knowledge_root)
        self.min_grade = MIN_GRADE

    def choose_source(self, query: str) -> str:
        lowered = query.lower()
        for hint, category in SOURCE_HINTS.items():
            if hint in lowered:
                return category
        return "security_guidelines"

    def grade(self, query: str, hits: list[tuple[Any, float]]) -> float:
        if not hits:
            return 0.0
        best = hits[0][1]
        coverage = min(1.0, len(hits) / 2.0)
        return round(0.7 * best + 0.3 * coverage, 3)

    def rewrite_query(self, query: str, category: str) -> str:
        extras = {
            "security_guidelines": "rule severity security cite file line",
            "coding_standards": "exception handling coding rule",
            "adr": "approve merge policy decision",
            "past_reviews": "previous finding citation rule id",
        }
        return f"{query} {extras.get(category, '')}".strip()

    def _score_against_query(self, query: str, docs: list[Any]) -> list[tuple[Any, float]]:
        q = tokenize(query)
        if not q:
            return []
        scored: list[tuple[Any, float]] = []
        for doc in docs:
            tokens = tokenize(doc.text)
            overlap = len(q & tokens)
            score = overlap / max(len(q), 1)
            if score > 0:
                scored.append((doc, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:3]

    def retrieve(self, query: str) -> dict[str, Any]:
        category = self.choose_source(query)
        first = self.store.search(query, category=category, top_k=3)
        grade = self.grade(query, first)
        rewritten = None
        hits = first

        if grade < self.min_grade:
            rewritten = self.rewrite_query(query, category)
            second = self.store.search(rewritten, category=category, top_k=5)
            rescored = self._score_against_query(query, [doc for doc, _ in second])
            grade2 = self.grade(query, rescored)
            if grade2 > grade:
                hits = rescored
                grade = grade2

        if grade < self.min_grade or not hits:
            return {
                "query": query,
                "category": category,
                "rewritten_query": rewritten,
                "grade": grade,
                "docs": [],
                "answer": UNKNOWN_ANSWER,
            }

        docs = [
            {
                "source": doc.source,
                "category": doc.category,
                "score": score,
                "text": doc.text[:600],
            }
            for doc, score in hits
        ]
        citations = ", ".join(d["source"] for d in docs)
        return {
            "query": query,
            "category": category,
            "rewritten_query": rewritten,
            "grade": grade,
            "docs": docs,
            "answer": f"Retrieved guidance from {citations}",
        }
