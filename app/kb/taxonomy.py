"""Skill taxonomy: alias normalization and term extraction.

Matching uses longest-alias-first with span masking, so "LLM APIs" maps to
`openai api` only (not also `llm`), and "Django REST Framework" maps to `django`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "skills_taxonomy.json"
_B = r"(?<![A-Za-z0-9_+#])"  # left boundary that also works for terms like "c++"
_E = r"(?![A-Za-z0-9_+#])"

DISPLAY = {
    "python": "Python",
    "sql": "SQL",
    "postgresql": "PostgreSQL",
    "redis": "Redis",
    "django": "Django",
    "fastapi": "FastAPI",
    "rest api": "REST APIs",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "terraform": "Terraform",
    "aws": "AWS",
    "kafka": "Kafka",
    "git": "Git",
    "ci/cd": "CI/CD",
    "linux": "Linux",
    "pytest": "pytest",
    "pandas": "pandas",
    "scikit-learn": "scikit-learn",
    "openai api": "OpenAI API",
    "prompt engineering": "prompt engineering",
    "rag": "RAG",
    "vector database": "vector databases",
    "langchain": "LangChain",
    "langgraph": "LangGraph",
    "llm evaluation": "LLM evaluation",
    "streamlit": "Streamlit",
    "react": "React",
    "javascript": "JavaScript",
    "html/css": "HTML/CSS",
    "llm": "LLMs",
}


@dataclass(frozen=True)
class _Entry:
    name: str
    pattern: re.Pattern[str]
    length: int


class Taxonomy:
    """Loaded taxonomy with fast extraction."""

    def __init__(self, entries: list[dict]):
        self.names: list[str] = [e["name"] for e in entries]
        self.aliases: dict[str, list[str]] = {
            e["name"]: list(e.get("aliases", [])) for e in entries
        }
        self._alias_to_name: dict[str, str] = {}
        patterns: list[_Entry] = []
        for e in entries:
            name = e["name"]
            if e.get("regex"):
                patterns.append(_Entry(name, re.compile(e["regex"], re.I), len(name)))
                continue
            for term in [name, *e.get("aliases", [])]:
                self._alias_to_name[term.lower()] = name
                body = re.escape(term.lower()).replace(r"\ ", r"[\s\-]+")
                patterns.append(_Entry(name, re.compile(_B + body + _E, re.I), len(term)))
        self._patterns = sorted(patterns, key=lambda p: -p.length)

    def normalize(self, term: str) -> str | None:
        t = term.strip().lower()
        if not t:
            return None
        if t in self._alias_to_name:
            return self._alias_to_name[t]
        found = self.extract_terms(t)
        return next(iter(found)) if len(found) == 1 else None

    def find_spans(self, text: str) -> list[tuple[str, int, int]]:
        """Return (canonical, start, end) spans, longest alias first, non-overlapping."""
        taken: list[tuple[int, int]] = []
        out: list[tuple[str, int, int]] = []
        for p in self._patterns:
            for m in p.pattern.finditer(text):
                s, e = m.start(), m.end()
                if any(s < te and e > ts for ts, te in taken):
                    continue
                taken.append((s, e))
                out.append((p.name, s, e))
        return sorted(out, key=lambda x: x[1])

    def extract_terms(self, text: str) -> set[str]:
        return {name for name, _, _ in self.find_spans(text)}

    def ordered_terms(self, text: str) -> list[str]:
        """Canonical terms in order of first appearance."""
        seen: list[str] = []
        for name, _, _ in self.find_spans(text):
            if name not in seen:
                seen.append(name)
        return seen

    def expand(self, query: str) -> str:
        """Append canonical names and aliases for any terms found in the query."""
        extra: list[str] = []
        for name in self.ordered_terms(query):
            extra.append(name)
            extra.extend(self.aliases.get(name, [])[:4])
        return (query + " " + " ".join(extra)).strip()

    @staticmethod
    def display(name: str) -> str:
        return DISPLAY.get(name, name)


@lru_cache
def load_taxonomy(path: str | None = None) -> Taxonomy:
    p = Path(path) if path else _DEFAULT_PATH
    return Taxonomy(json.loads(p.read_text(encoding="utf-8")))


def normalize(term: str) -> str | None:
    return load_taxonomy().normalize(term)


def extract_terms(text: str) -> set[str]:
    return load_taxonomy().extract_terms(text)
